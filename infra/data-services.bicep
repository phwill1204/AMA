// Data and integration services (execution-sequence step 5): Storage, Azure SQL, Service Bus, AI Search,
// Container Registry and the Container Apps environment. Builds on the deployed foundation.bicep resources
// (spoke subnets, private DNS zones, Log Analytics and the seven workload identities).
// Nothing here needs a public IP: data services use private endpoints and the Container Apps environment is internal.
targetScope = 'subscription'

@allowed([
  'swedencentral'
])
param location string = 'swedencentral'

param tags object = {
  solution: 'treasury-agent'
  environment: 'pov'
  dataClassification: 'synthetic'
  owner: 'phwill'
  managedBy: 'bicep'
}

@description('Object ID of the Entra principal set as SQL administrator.')
param sqlEntraAdminObjectId string

@description('Display login (UPN or group name) of the SQL administrator.')
param sqlEntraAdminLogin string

@allowed([
  'User'
  'Group'
])
param sqlEntraAdminPrincipalType string = 'User'

@description('AI Search replicas. Three gives one per zone and the read/write SLA.')
@minValue(1)
param searchReplicaCount int = 3

@description('Deploy AI Search for the production Foundry capability host. False for the Container Apps runner PoV.')
param deploySearch bool = true

@description('Container Apps environment zone redundancy (creation-time only). Production: true.')
param containerAppsZoneRedundant bool = true

@description('Container Apps environment region; must match the foundation deployment. Production: swedencentral. PoV only: norwayeast (deployment plan 6.5.1).')
@allowed([
  'swedencentral'
  'norwayeast'
])
param containerAppsLocation string = 'swedencentral'

@description('Public IPv4 ranges allowed to push to Container Registry. Production: empty (fully private). PoV only: an operator IP while images are pushed (deployment plan 6.5.1).')
param registryAllowedIpRanges array = []

@description('Allow ACR Tasks (az acr build) through the trusted-services path. Production: false. PoV only: true (deployment plan 6.5.1).')
param registryAllowTrustedTasks bool = false

var remoteContainerApps = containerAppsLocation != location
var containerAppsRegionCode = remoteContainerApps ? 'noe' : 'swc'

var suffix = take(uniqueString(subscription().id, 'treasury-pov'), 8)
var networkRgName = 'rg-treasury-network-pov-swc'
var spokeVnetName = 'vnet-treasury-spoke-pov-swc'
var hubVnetName = 'vnet-treasury-hub-pov-swc'

var privateEndpointSubnetId = resourceId(subscription().subscriptionId, networkRgName, 'Microsoft.Network/virtualNetworks/subnets', spokeVnetName, 'snet-private-endpoints')
var remoteContainerAppsVnetName = 'vnet-treasury-aca-pov-${containerAppsRegionCode}'
var containerAppsSubnetId = remoteContainerApps
  ? resourceId(subscription().subscriptionId, networkRgName, 'Microsoft.Network/virtualNetworks/subnets', remoteContainerAppsVnetName, 'snet-container-apps')
  : resourceId(subscription().subscriptionId, networkRgName, 'Microsoft.Network/virtualNetworks/subnets', spokeVnetName, 'snet-container-apps')
var logAnalyticsWorkspaceId = resourceId(subscription().subscriptionId, 'rg-treasury-observability-pov-swc', 'Microsoft.OperationalInsights/workspaces', 'law-treasury-pov-swc')

func dnsZoneId(zone string) string => resourceId(subscription().subscriptionId, 'rg-treasury-network-pov-swc', 'Microsoft.Network/privateDnsZones', zone)

// Role definition IDs
var blobContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
var blobReader = '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1'
var searchIndexReader = '1407120a-92aa-4202-b7e9-c0e197c71c8f'
var searchIndexContributor = '8ebe5a00-799e-43f5-93ac-243d3dce84a7'

resource rgData 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-data-pov-swc'
}

resource rgControl 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-control-pov-swc'
}

resource rgAi 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-ai-pov-swc'
}

resource rgSecurity 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-security-pov-swc'
}

resource rgNetwork 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: networkRgName
}

resource idAgents 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-agents-pov-swc'
}

resource idControlApi 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-control-api-pov-swc'
}

resource idPolicyEngine 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-policy-engine-pov-swc'
}

resource idExecutionAdapter 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-execution-adapter-pov-swc'
}

resource idReconciliation 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-reconciliation-pov-swc'
}

resource idRegulatoryValidator 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-regulatory-validator-pov-swc'
}

resource idWorkflow 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-workflow-pov-swc'
}

module search 'modules/search.bicep' = if (deploySearch) {
  name: 'treasury-search'
  scope: rgAi
  params: {
    location: location
    tags: tags
    searchServiceName: 'srch-treasury-pov-${suffix}'
    replicaCount: searchReplicaCount
    privateEndpointSubnetId: privateEndpointSubnetId
    searchPrivateDnsZoneId: dnsZoneId('privatelink.search.windows.net')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    roleAssignments: [
      { principalId: idAgents.properties.principalId, roleDefinitionId: searchIndexReader }
      { principalId: idRegulatoryValidator.properties.principalId, roleDefinitionId: searchIndexReader }
      { principalId: idWorkflow.properties.principalId, roleDefinitionId: searchIndexContributor }
    ]
  }
}

// Runtime/staging data: policy corpus, staged inputs, agent artefacts and the bank/TMS simulator's instruction store.
// Agents can read, not write.
module runtimeStorage 'modules/storage.bicep' = {
  name: 'treasury-storage-runtime'
  scope: rgData
  params: {
    location: location
    tags: tags
    storageAccountName: 'sttrsyrt${suffix}'
    skuName: 'Standard_ZRS'
    containerNames: [
      'policy-corpus'
      'staging'
      'agent-artefacts'
      'bank-simulator'
    ]
    privateEndpointSubnetId: privateEndpointSubnetId
    blobPrivateDnsZoneId: dnsZoneId('privatelink.blob.${environment().suffixes.storage}')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    enableResourceLogs: false
    roleAssignments: concat(
      [
        { principalId: idAgents.properties.principalId, roleDefinitionId: blobReader }
        { principalId: idWorkflow.properties.principalId, roleDefinitionId: blobContributor }
        { principalId: idReconciliation.properties.principalId, roleDefinitionId: blobContributor }
      ],
      deploySearch
        ? [
            { principalId: search!.outputs.searchPrincipalId, roleDefinitionId: blobReader }
          ]
        : []
    )
  }
}

// Audit/evidence archive: GZRS (secondary in Sweden South) with version-level immutability.
// Only control-plane identities write evidence; agent identities have no access.
module auditStorage 'modules/storage.bicep' = {
  name: 'treasury-storage-audit'
  scope: rgData
  params: {
    location: location
    tags: tags
    storageAccountName: 'sttrsyaud${suffix}'
    skuName: 'Standard_GZRS'
    immutable: true
    containerNames: [
      'decision-records'
      'execution-evidence'
      'regulatory-evidence'
    ]
    privateEndpointSubnetId: privateEndpointSubnetId
    blobPrivateDnsZoneId: dnsZoneId('privatelink.blob.${environment().suffixes.storage}')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    roleAssignments: [
      { principalId: idControlApi.properties.principalId, roleDefinitionId: blobContributor }
      { principalId: idPolicyEngine.properties.principalId, roleDefinitionId: blobContributor }
      { principalId: idExecutionAdapter.properties.principalId, roleDefinitionId: blobContributor }
      { principalId: idReconciliation.properties.principalId, roleDefinitionId: blobContributor }
      { principalId: idRegulatoryValidator.properties.principalId, roleDefinitionId: blobContributor }
      { principalId: idWorkflow.properties.principalId, roleDefinitionId: blobContributor }
    ]
  }
}

module sql 'modules/sql.bicep' = {
  name: 'treasury-sql'
  scope: rgControl
  params: {
    location: location
    tags: tags
    serverName: 'sql-treasury-pov-${suffix}'
    databaseName: 'sqldb-treasury-ledger'
    entraAdminObjectId: sqlEntraAdminObjectId
    entraAdminLogin: sqlEntraAdminLogin
    entraAdminPrincipalType: sqlEntraAdminPrincipalType
    privateEndpointSubnetId: privateEndpointSubnetId
    sqlPrivateDnsZoneId: dnsZoneId('privatelink${environment().suffixes.sqlServerHostname}')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
  }
}

// Queue topology follows the control-plane flow: agent proposal -> policy engine -> approval workflow
// -> execution adapter -> reconciliation, with the regulatory validator called by policy engine and workflow.
module serviceBus 'modules/servicebus.bicep' = {
  name: 'treasury-servicebus'
  scope: rgControl
  params: {
    location: location
    tags: tags
    namespaceName: 'sb-treasury-pov-${suffix}'
    privateEndpointSubnetId: privateEndpointSubnetId
    serviceBusPrivateDnsZoneId: dnsZoneId('privatelink.servicebus.windows.net')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    queues: [
      {
        name: 'agent-run-requests'
        senders: [idControlApi.properties.principalId]
        receivers: [idAgents.properties.principalId]
        lockDuration: 'PT5M'
        defaultMessageTimeToLive: 'PT10M'
      }
      {
        name: 'agent-run-results'
        senders: [idAgents.properties.principalId]
        receivers: [idControlApi.properties.principalId]
        requiresSession: true
        defaultMessageTimeToLive: 'PT10M'
      }
      {
        name: 'agent-proposals'
        senders: [idAgents.properties.principalId]
        receivers: [idPolicyEngine.properties.principalId]
      }
      {
        name: 'approval-requests'
        senders: [idPolicyEngine.properties.principalId, idControlApi.properties.principalId]
        receivers: [idWorkflow.properties.principalId]
      }
      {
        name: 'execution-requests'
        senders: [idWorkflow.properties.principalId]
        receivers: [idExecutionAdapter.properties.principalId]
      }
      {
        name: 'execution-results'
        // The workflow re-schedules confirmation checks while the bank has not yet confirmed.
        senders: [idExecutionAdapter.properties.principalId, idWorkflow.properties.principalId]
        receivers: [idReconciliation.properties.principalId]
      }
      {
        name: 'reconciliation-events'
        senders: [idReconciliation.properties.principalId]
        receivers: [idWorkflow.properties.principalId]
      }
      {
        name: 'regulatory-checks'
        senders: [idPolicyEngine.properties.principalId, idWorkflow.properties.principalId]
        receivers: [idRegulatoryValidator.properties.principalId]
      }
      {
        name: 'regulatory-results'
        senders: [idRegulatoryValidator.properties.principalId]
        receivers: [idPolicyEngine.properties.principalId, idWorkflow.properties.principalId]
      }
    ]
  }
}

module registry 'modules/container-registry.bicep' = {
  name: 'treasury-registry'
  scope: rgSecurity
  params: {
    location: location
    tags: tags
    registryName: 'crtreasurypov${suffix}'
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    privateEndpointSubnetId: privateEndpointSubnetId
    registryPrivateDnsZoneId: dnsZoneId('privatelink.azurecr.io')
    allowedIpRanges: registryAllowedIpRanges
    allowTrustedTasks: registryAllowTrustedTasks
    enableResourceLogs: false
    pullPrincipalIds: [
      idAgents.properties.principalId
      idControlApi.properties.principalId
      idPolicyEngine.properties.principalId
      idExecutionAdapter.properties.principalId
      idReconciliation.properties.principalId
      idRegulatoryValidator.properties.principalId
    ]
  }
}

module containerAppsEnv 'modules/container-apps-env.bicep' = {
  name: 'treasury-container-apps-env'
  scope: rgControl
  params: {
    location: containerAppsLocation
    tags: tags
    environmentName: 'cae-treasury-pov-${containerAppsRegionCode}'
    infrastructureSubnetId: containerAppsSubnetId
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    zoneRedundant: containerAppsZoneRedundant
  }
}

module containerAppsDns 'modules/container-apps-dns.bicep' = {
  name: 'treasury-container-apps-dns'
  scope: rgNetwork
  params: {
    tags: tags
    defaultDomain: containerAppsEnv.outputs.defaultDomain
    staticIp: containerAppsEnv.outputs.staticIp
    vnetIds: concat(
      [
        resourceId(subscription().subscriptionId, networkRgName, 'Microsoft.Network/virtualNetworks', spokeVnetName)
        resourceId(subscription().subscriptionId, networkRgName, 'Microsoft.Network/virtualNetworks', hubVnetName)
      ],
      remoteContainerApps
        ? [
            resourceId(subscription().subscriptionId, networkRgName, 'Microsoft.Network/virtualNetworks', remoteContainerAppsVnetName)
          ]
        : []
    )
  }
}

output searchEndpoint string = deploySearch ? search!.outputs.searchEndpoint : ''
output runtimeBlobEndpoint string = runtimeStorage.outputs.blobEndpoint
output auditBlobEndpoint string = auditStorage.outputs.blobEndpoint
output sqlServerFqdn string = sql.outputs.serverFqdn
output sqlDatabaseName string = sql.outputs.databaseName
output serviceBusFqdn string = serviceBus.outputs.namespaceFqdn
output registryLoginServer string = registry.outputs.loginServer
output containerAppsEnvironmentId string = containerAppsEnv.outputs.environmentId
output containerAppsDefaultDomain string = containerAppsEnv.outputs.defaultDomain
