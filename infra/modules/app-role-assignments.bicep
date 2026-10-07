// Role assignments on existing resources for the app identities: AcrPull on the registry and Monitoring Metrics Publisher
// on Application Insights (local auth is disabled, so telemetry is sent with an Entra token).
targetScope = 'resourceGroup'

@description('Which kind of resource receives the assignments.')
@allowed([
  'registry'
  'appInsights'
])
param target string

param resourceName string
param principalIds array

var acrPullRoleId = '7f951dda-4ed3-4680-a7ca-43fe172d538d'
var metricsPublisherRoleId = '3913510d-42f4-4e42-8a64-420c390055eb'

resource registry 'Microsoft.ContainerRegistry/registries@2023-11-01-preview' existing = if (target == 'registry') {
  name: resourceName
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' existing = if (target == 'appInsights') {
  name: resourceName
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for principalId in (target == 'registry' ? principalIds : []): {
    name: guid(registry.id, principalId, acrPullRoleId)
    scope: registry
    properties: {
      principalId: principalId
      principalType: 'ServicePrincipal'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleId)
    }
  }
]

resource metricsPublisher 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for principalId in (target == 'appInsights' ? principalIds : []): {
    name: guid(appInsights.id, principalId, metricsPublisherRoleId)
    scope: appInsights
    properties: {
      principalId: principalId
      principalType: 'ServicePrincipal'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', metricsPublisherRoleId)
    }
  }
]
