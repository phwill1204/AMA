// AI services (execution-sequence step 6): Foundry account and project with the four quota-verified
// Data Zone Standard model deployments (ADR 0006), and the network-injected Agent Service Standard setup with its
// own Cosmos DB thread store and agent file storage (ADR 0008). Requires foundation.bicep and data-services.bicep (AI Search).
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

@description('Capacity units (thousands of TPM) per deployment. Production sizes; reduce for a PoV only through parameters.')
param gpt6SolCapacity int = 50
param gpt54MiniCapacity int = 100
param mistralDocumentAiCapacity int = 10
param embeddingCapacity int = 10

@description('Production default true: Agent Service Standard setup injected into snet-foundry-agents (ADR 0008). False only as a recorded PoV fallback (deployment plan 6.5.1). Fixed at account creation.')
param agentNetworkInjection bool = true

@description('Production default true. False only as a recorded PoV deviation when the region has no Cosmos DB AZ capacity.')
param cosmosZoneRedundant bool = true

@description('Deploy the Foundry capability host and its customer-owned Cosmos/Storage state. Can be false while retaining the account network-injection setting fixed at account creation.')
param deployAgentCapabilityHost bool = agentNetworkInjection

@description('Deploy and connect AI Search. Required by the production capability host; omitted by the Container Apps runner PoV.')
param deploySearch bool = deployAgentCapabilityHost

var suffix = take(uniqueString(subscription().id, 'treasury-pov'), 8)
var networkRgName = 'rg-treasury-network-pov-swc'
var privateEndpointSubnetId = resourceId(subscription().subscriptionId, networkRgName, 'Microsoft.Network/virtualNetworks/subnets', 'vnet-treasury-spoke-pov-swc', 'snet-private-endpoints')
var agentSubnetId = resourceId(subscription().subscriptionId, networkRgName, 'Microsoft.Network/virtualNetworks/subnets', 'vnet-treasury-spoke-pov-swc', 'snet-foundry-agents')
var cosmosAccountName = 'cosmos-treasury-pov-${suffix}'
var agentStorageAccountName = 'sttrsyagt${suffix}'
var logAnalyticsWorkspaceId = resourceId(subscription().subscriptionId, 'rg-treasury-observability-pov-swc', 'Microsoft.OperationalInsights/workspaces', 'law-treasury-pov-swc')

func dnsZoneId(zone string) string => resourceId(subscription().subscriptionId, 'rg-treasury-network-pov-swc', 'Microsoft.Network/privateDnsZones', zone)

var azureAiUser = '53ca6127-db72-4b80-b1b0-d745d6d5456d'

resource rgAi 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-ai-pov-swc'
}

resource rgSecurity 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-security-pov-swc'
}

resource idAgents 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-agents-pov-swc'
}

module cosmos 'modules/cosmos.bicep' = if (deployAgentCapabilityHost) {
  name: 'treasury-agent-cosmos'
  scope: rgAi
  params: {
    location: location
    tags: tags
    accountName: cosmosAccountName
    zoneRedundant: cosmosZoneRedundant
    privateEndpointSubnetId: privateEndpointSubnetId
    privateDnsZoneId: dnsZoneId('privatelink.documents.azure.com')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
  }
}

// Agent Service file storage; the service creates its own per-project containers.
module agentStorage 'modules/storage.bicep' = if (deployAgentCapabilityHost) {
  name: 'treasury-agent-storage'
  scope: rgAi
  params: {
    location: location
    tags: tags
    storageAccountName: agentStorageAccountName
    skuName: 'Standard_ZRS'
    containerNames: []
    privateEndpointSubnetId: privateEndpointSubnetId
    blobPrivateDnsZoneId: dnsZoneId('privatelink.blob.${environment().suffixes.storage}')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
  }
}

module foundry 'modules/foundry.bicep' = {
  name: 'treasury-foundry'
  scope: rgAi
  params: {
    location: location
    tags: tags
    accountName: 'aif-treasury-pov-${suffix}'
    projectName: 'proj-treasury-agents'
    privateEndpointSubnetId: privateEndpointSubnetId
    privateDnsZoneIds: [
      dnsZoneId('privatelink.cognitiveservices.azure.com')
      dnsZoneId('privatelink.openai.azure.com')
      dnsZoneId('privatelink.services.ai.azure.com')
    ]
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    searchServiceName: 'srch-treasury-pov-${suffix}'
    deploySearch: deploySearch
    agentNetworkInjection: agentNetworkInjection
    deployAgentCapabilityHost: deployAgentCapabilityHost
    agentSubnetId: agentNetworkInjection ? agentSubnetId : ''
    cosmosAccountName: deployAgentCapabilityHost ? cosmos!.outputs.accountName : ''
    agentStorageAccountName: deployAgentCapabilityHost ? agentStorageAccountName : ''
    modelDeployments: [
      { name: 'gpt-6-sol', format: 'OpenAI', version: '2026-09-22', sku: 'DataZoneStandard', capacity: gpt6SolCapacity }
      { name: 'gpt-5.4-mini', format: 'OpenAI', version: '2026-03-17', sku: 'DataZoneStandard', capacity: gpt54MiniCapacity }
      { name: 'mistral-document-ai-2512', format: 'Mistral AI', version: '1', sku: 'DataZoneStandard', capacity: mistralDocumentAiCapacity }
      { name: 'text-embedding-3-small', format: 'OpenAI', version: '1', sku: 'DataZoneStandard', capacity: embeddingCapacity }
    ]
    // Only the agent runtime identity can call the project; control-plane identities have no model access.
    roleAssignments: [
      { principalId: idAgents.properties.principalId, roleDefinitionId: azureAiUser }
    ]
  }
}

output foundryAccountEndpoint string = foundry.outputs.accountEndpoint
output foundryProjectEndpoint string = foundry.outputs.projectEndpoint
output modelDeployments array = foundry.outputs.deploymentNames
output agentCapabilityHost string = foundry.outputs.agentCapabilityHost
