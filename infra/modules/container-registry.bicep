// Container Registry Premium with a private endpoint; public network access is disabled. Admin user and anonymous
// pull are disabled; workloads pull with AcrPull on their managed identity over the private endpoint.
// Zone redundancy is platform-managed in Sweden Central (cannot be changed after creation).
targetScope = 'resourceGroup'

param location string
param tags object
param registryName string
param logAnalyticsWorkspaceId string
param pullPrincipalIds array
param privateEndpointSubnetId string
param registryPrivateDnsZoneId string

@description('Public IPv4 ranges allowed to push images. Production: empty (fully private; builds run inside the network). PoV only: an operator IP while images are pushed (deployment plan 6.5.1).')
param allowedIpRanges array = []

var acrPullRoleId = '7f951dda-4ed3-4680-a7ca-43fe172d538d'

resource registry 'Microsoft.ContainerRegistry/registries@2023-11-01-preview' = {
  name: registryName
  location: location
  tags: tags
  sku: {
    name: 'Premium'
  }
  properties: {
    adminUserEnabled: false
    anonymousPullEnabled: false
    publicNetworkAccess: empty(allowedIpRanges) ? 'Disabled' : 'Enabled'
    networkRuleBypassOptions: 'AzureServices'
    networkRuleSet: {
      defaultAction: 'Deny'
      ipRules: [
        for range in allowedIpRanges: {
          action: 'Allow'
          value: range
        }
      ]
    }
  }
}

module registryEndpoint 'private-endpoint.bicep' = {
  name: 'pe-${registryName}'
  params: {
    name: 'pe-${registryName}'
    location: location
    tags: tags
    subnetId: privateEndpointSubnetId
    targetResourceId: registry.id
    groupId: 'registry'
    privateDnsZoneId: registryPrivateDnsZoneId
  }
}
resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: registry
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        categoryGroup: 'allLogs'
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

resource pullRoles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for principalId in pullPrincipalIds: {
    name: guid(registry.id, principalId, acrPullRoleId)
    scope: registry
    properties: {
      principalId: principalId
      principalType: 'ServicePrincipal'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleId)
    }
  }
]

output loginServer string = registry.properties.loginServer
