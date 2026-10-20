// Azure AI Search for policy retrieval: S1 with three replicas (one per zone), Entra-only (API keys disabled),
// private endpoint only. A system-assigned identity lets indexers read the policy corpus from Storage.
targetScope = 'resourceGroup'

param location string
param tags object
param searchServiceName string
param replicaCount int = 3
param privateEndpointSubnetId string
param searchPrivateDnsZoneId string
param logAnalyticsWorkspaceId string

@description('Array of { principalId, roleDefinitionId } assigned at service scope.')
param roleAssignments array = []

resource search 'Microsoft.Search/searchServices@2024-06-01-preview' = {
  name: searchServiceName
  location: location
  tags: tags
  sku: {
    name: 'standard'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    replicaCount: replicaCount
    partitionCount: 1
    hostingMode: 'default'
    publicNetworkAccess: 'disabled'
    disableLocalAuth: true
    semanticSearch: 'free'
  }
}

module searchEndpoint 'private-endpoint.bicep' = {
  name: 'pe-${searchServiceName}'
  params: {
    name: 'pe-${searchServiceName}'
    location: location
    tags: tags
    subnetId: privateEndpointSubnetId
    targetResourceId: search.id
    groupId: 'searchService'
    privateDnsZoneId: searchPrivateDnsZoneId
  }
}

resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: search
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

resource roles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for ra in roleAssignments: {
    name: guid(search.id, ra.principalId, ra.roleDefinitionId)
    scope: search
    properties: {
      principalId: ra.principalId
      principalType: 'ServicePrincipal'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', ra.roleDefinitionId)
    }
  }
]

output searchEndpoint string = 'https://${search.name}.search.windows.net'
output searchPrincipalId string = search.identity.principalId
