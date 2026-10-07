// Logic Apps Standard host for the execution-lane workflows (src/workflows). Single-tenant runtime on a WS1 plan with
// VNet integration (all outbound through the spoke) and a private storage account; the workflows talk to Service Bus
// with the user-assigned workflow identity. No HTTP triggers: nothing needs to reach the site except deployments.
targetScope = 'resourceGroup'

param location string
param tags object
param planName string
param siteName string
param storageAccountName string
param workflowIdentityId string
param workflowIdentityClientId string
param integrationSubnetId string
param privateEndpointSubnetId string
param serviceBusFqdn string
param appInsightsConnectionString string
param logAnalyticsWorkspaceId string

@description('Private DNS zone IDs for the storage sub-resources: { blob, file, queue, table }.')
param storageDnsZoneIds object

@description('Site public network access. Pass 1: Enabled so the workflows can be zip-deployed; pass 2: Disabled.')
@allowed([
  'Enabled'
  'Disabled'
])
param sitePublicNetworkAccess string = 'Disabled'

@description('Plan instances. Production: 3 with zone redundancy. PoV: 1.')
@minValue(1)
param planCapacity int = 3

param zoneRedundant bool = true

var contentShare = toLower(take(siteName, 63))

// The Logic Apps runtime needs a storage connection string for its content share (managed identity is not supported for
// Azure Files content); the account itself is private-endpoint only. Deviation recorded in deployment plan 6.5.1.
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  tags: tags
  sku: {
    name: zoneRedundant ? 'Standard_ZRS' : 'Standard_LRS'
  }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: true
    supportsHttpsTrafficOnly: true
    publicNetworkAccess: 'Disabled'
    networkAcls: {
      defaultAction: 'Deny'
      bypass: 'None'
    }
  }
}

resource fileService 'Microsoft.Storage/storageAccounts/fileServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

// Pre-created through the control plane because the runtime cannot create it once public access is off.
resource share 'Microsoft.Storage/storageAccounts/fileServices/shares@2023-05-01' = {
  parent: fileService
  name: contentShare
  properties: {
    shareQuota: 100
  }
}

module storageEndpoints 'private-endpoint.bicep' = [
  for sub in ['blob', 'file', 'queue', 'table']: {
    name: 'pe-${storageAccountName}-${sub}'
    params: {
      name: 'pe-${storageAccountName}-${sub}'
      location: location
      tags: tags
      subnetId: privateEndpointSubnetId
      targetResourceId: storage.id
      groupId: sub
      privateDnsZoneId: storageDnsZoneIds[sub]
    }
  }
]

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: planName
  location: location
  tags: tags
  sku: {
    name: 'WS1'
    tier: 'WorkflowStandard'
    capacity: planCapacity
  }
  kind: 'elastic'
  properties: {
    zoneRedundant: zoneRedundant
    maximumElasticWorkerCount: max(planCapacity, 3)
  }
}

var storageConnection = 'DefaultEndpointsProtocol=https;AccountName=${storage.name};AccountKey=${storage.listKeys().keys[0].value};EndpointSuffix=${environment().suffixes.storage}'

resource site 'Microsoft.Web/sites@2024-04-01' = {
  name: siteName
  location: location
  tags: tags
  kind: 'functionapp,workflowapp'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${workflowIdentityId}': {}
    }
  }
  dependsOn: [
    storageEndpoints
    share
  ]
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    publicNetworkAccess: sitePublicNetworkAccess
    virtualNetworkSubnetId: integrationSubnetId
    vnetRouteAllEnabled: true
    vnetContentShareEnabled: true
    siteConfig: {
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      scmMinTlsVersion: '1.2'
      use32BitWorkerProcess: false
      netFrameworkVersion: 'v6.0'
      functionsRuntimeScaleMonitoringEnabled: false
      appSettings: [
        { name: 'APP_KIND', value: 'workflowApp' }
        { name: 'FUNCTIONS_EXTENSION_VERSION', value: '~4' }
        { name: 'FUNCTIONS_WORKER_RUNTIME', value: 'dotnet' }
        { name: 'AzureFunctionsJobHost__extensionBundle__id', value: 'Microsoft.Azure.Functions.ExtensionBundle.Workflows' }
        { name: 'AzureFunctionsJobHost__extensionBundle__version', value: '[1.*, 2.0.0)' }
        { name: 'AzureWebJobsStorage', value: storageConnection }
        { name: 'WEBSITE_CONTENTAZUREFILECONNECTIONSTRING', value: storageConnection }
        { name: 'WEBSITE_CONTENTSHARE', value: contentShare }
        { name: 'WEBSITE_CONTENTOVERVNET', value: '1' }
        { name: 'WEBSITE_NODE_DEFAULT_VERSION', value: '~18' }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsightsConnectionString }
        { name: 'APPLICATIONINSIGHTS_AUTHENTICATION_STRING', value: 'Authorization=AAD;ClientId=${workflowIdentityClientId}' }
        { name: 'serviceBus_fullyQualifiedNamespace', value: serviceBusFqdn }
        { name: 'WORKFLOW_IDENTITY_CLIENT_ID', value: workflowIdentityClientId }
      ]
    }
  }
}

// Basic-auth publishing stays off; deployments use Entra tokens (az logicapp deployment source config-zip).
resource ftpPolicy 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: site
  name: 'ftp'
  properties: {
    allow: false
  }
}

resource scmPolicy 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: site
  name: 'scm'
  properties: {
    allow: false
  }
}

resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: site
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        category: 'WorkflowRuntime'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'AllMetrics'
        enabled: true
      }
    ]
  }
}

output siteName string = site.name
output defaultHostName string = site.properties.defaultHostName
