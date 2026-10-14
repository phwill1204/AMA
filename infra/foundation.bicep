// Foundation layer (execution-sequence step 4): observability with its Azure Monitor Private Link Scope, hub-and-spoke
// network, workload identities and Key Vault.
// Deploys into the eight existing resource groups created by resource-groups.bicep.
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

@description('Deploy Azure Firewall Basic for controlled egress (production control). Off for the PoV: the PoV subscription blocks public IP creation (Microsoft.Network/AllowBringYourOwnPublicIpAddress not registered).')
param deployFirewall bool = false

@description('Container Apps environment region. Production: swedencentral. PoV only: norwayeast while Sweden Central rejects new environments with AKSCapacityHeavyUsage (deployment plan 6.5.1).')
@allowed([
  'swedencentral'
  'norwayeast'
])
param containerAppsLocation string = 'swedencentral'

@description('Allow Log Analytics and Application Insights queries from outside the private network (Entra ID still required). Production: false (operators query over ExpressRoute/VPN). PoV only: true, because the PoV has no private operator path (deployment plan 6.5.1).')
param monitorPublicQuery bool = false

@description('Log Analytics interactive retention. Production: 90 days. PoV: 30 days; immutable business evidence is retained separately.')
@minValue(30)
@maxValue(730)
param observabilityRetentionInDays int = 90

var keyVaultName = 'kv-trsy-pov-${take(uniqueString(subscription().id, 'treasury-pov'), 8)}'

resource rgNetwork 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-network-pov-swc'
}

resource rgSecurity 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-security-pov-swc'
}

resource rgObservability 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-observability-pov-swc'
}

module observability 'modules/observability.bicep' = {
  name: 'treasury-observability'
  scope: rgObservability
  params: {
    location: location
    tags: tags
    workspaceName: 'law-treasury-pov-swc'
    appInsightsName: 'appi-treasury-pov-swc'
    retentionInDays: observabilityRetentionInDays
    publicQuery: monitorPublicQuery ? 'Enabled' : 'Disabled'
  }
}

module network 'modules/network.bicep' = {
  name: 'treasury-network'
  scope: rgNetwork
  params: {
    location: location
    tags: tags
    logAnalyticsWorkspaceId: observability.outputs.workspaceId
    deployFirewall: deployFirewall
    containerAppsLocation: containerAppsLocation
  }
}

module monitorPrivateLink 'modules/monitor-private-link.bicep' = {
  name: 'treasury-monitor-private-link'
  scope: rgObservability
  params: {
    location: location
    tags: tags
    scopeName: 'ampls-treasury-pov-swc'
    workspaceId: observability.outputs.workspaceId
    appInsightsId: observability.outputs.appInsightsId
    privateEndpointSubnetId: network.outputs.privateEndpointSubnetId
    privateDnsZoneIds: network.outputs.privateDnsZoneIds
    publicQuery: monitorPublicQuery
  }
}

module identities 'modules/identities.bicep' = {
  name: 'treasury-identities'
  scope: rgSecurity
  params: {
    location: location
    tags: tags
  }
}

module keyVault 'modules/keyvault.bicep' = {
  name: 'treasury-keyvault'
  scope: rgSecurity
  params: {
    location: location
    tags: tags
    keyVaultName: keyVaultName
    privateEndpointSubnetId: network.outputs.privateEndpointSubnetId
    privateDnsZoneId: network.outputs.privateDnsZoneIds['privatelink.vaultcore.azure.net']
    logAnalyticsWorkspaceId: observability.outputs.workspaceId
    secretReaderPrincipalIds: [
      identities.outputs.identities[3].principalId // execution-adapter
      identities.outputs.identities[6].principalId // workflow
    ]
  }
}

output logAnalyticsWorkspaceId string = observability.outputs.workspaceId
output appInsightsId string = observability.outputs.appInsightsId
output spokeVnetId string = network.outputs.spokeVnetId
output privateEndpointSubnetId string = network.outputs.privateEndpointSubnetId
output containerAppsSubnetId string = network.outputs.containerAppsSubnetId
output logicAppsSubnetId string = network.outputs.logicAppsSubnetId
output apimAgentSubnetId string = network.outputs.apimAgentSubnetId
output apimExecutionSubnetId string = network.outputs.apimExecutionSubnetId
output foundryAgentSubnetId string = network.outputs.foundryAgentSubnetId
output appGatewaySubnetId string = network.outputs.appGatewaySubnetId
output privateDnsZoneIds object = network.outputs.privateDnsZoneIds
output identities array = identities.outputs.identities
output keyVaultName string = keyVaultName
output keyVaultUri string = keyVault.outputs.keyVaultUri
