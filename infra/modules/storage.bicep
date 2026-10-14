// Storage account: Entra-only (no shared keys), no public network access, blob private endpoint.
// When immutable is true the account gets version-level immutability with a default time-based retention policy
// (audit/evidence archive). The PoV leaves the policy Unlocked so it can be shortened for teardown; production locks it.
targetScope = 'resourceGroup'

param location string
param tags object
param storageAccountName string

@allowed([
  'Standard_ZRS'
  'Standard_GZRS'
])
param skuName string

param containerNames array
param immutable bool = false

@description('Default retention for immutable blob versions, in days. 2555 days = 7 years (Swedish Bookkeeping Act; covers EMIR 5 years after termination for typical tenors).')
param retentionDays int = 2555

param privateEndpointSubnetId string
param blobPrivateDnsZoneId string
param logAnalyticsWorkspaceId string

@description('Send blob read/write/delete logs to Log Analytics. Disable for low-value PoV runtime telemetry; keep enabled for immutable audit storage.')
param enableResourceLogs bool = true

@description('Array of { principalId, roleDefinitionId } assigned at account scope.')
param roleAssignments array = []

resource account 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageAccountName
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: skuName
  }
  properties: {
    accessTier: 'Hot'
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    defaultToOAuthAuthentication: true
    allowCrossTenantReplication: false
    publicNetworkAccess: 'Disabled'
    networkAcls: {
      bypass: 'AzureServices'
      defaultAction: 'Deny'
    }
    immutableStorageWithVersioning: immutable
      ? {
          enabled: true
          immutabilityPolicy: {
            immutabilityPeriodSinceCreationInDays: retentionDays
            state: 'Unlocked'
            allowProtectedAppendWrites: true
          }
        }
      : null
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: account
  name: 'default'
  properties: {
    isVersioningEnabled: true
    changeFeed: {
      enabled: immutable
    }
    deleteRetentionPolicy: {
      enabled: true
      days: 30
    }
    containerDeleteRetentionPolicy: {
      enabled: true
      days: 30
    }
  }
}

resource containers 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = [
  for containerName in containerNames: {
    parent: blobService
    name: containerName
    properties: {
      publicAccess: 'None'
    }
  }
]

module blobEndpoint 'private-endpoint.bicep' = {
  name: 'pe-${storageAccountName}-blob'
  params: {
    name: 'pe-${storageAccountName}-blob'
    location: location
    tags: tags
    subnetId: privateEndpointSubnetId
    targetResourceId: account.id
    groupId: 'blob'
    privateDnsZoneId: blobPrivateDnsZoneId
  }
}

resource blobDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: blobService
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: enableResourceLogs
      ? [
          {
            categoryGroup: 'allLogs'
            enabled: true
          }
        ]
      : []
    metrics: [
      {
        category: 'Transaction'
        enabled: true
      }
    ]
  }
}

resource roles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for ra in roleAssignments: {
    name: guid(account.id, ra.principalId, ra.roleDefinitionId)
    scope: account
    properties: {
      principalId: ra.principalId
      principalType: 'ServicePrincipal'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', ra.roleDefinitionId)
    }
  }
]

output storageAccountId string = account.id
output blobEndpoint string = account.properties.primaryEndpoints.blob
