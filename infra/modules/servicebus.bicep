// Service Bus Premium: one messaging unit (zone-redundant), Entra-only (local SAS auth disabled), private endpoint only.
// Each queue has its own sender and receiver identities, so a workload can only touch the hand-offs it owns.
// For example, agents can only send to agent-proposals and can never reach execution-requests.
targetScope = 'resourceGroup'

param location string
param tags object
param namespaceName string

@description('Array of { name, senders: [principalId], receivers: [principalId], requiresSession?: bool, lockDuration?: string, defaultMessageTimeToLive?: string }.')
param queues array

param privateEndpointSubnetId string
param serviceBusPrivateDnsZoneId string
param logAnalyticsWorkspaceId string

var senderRoleId = '69a216fc-b8fb-44d8-bc22-1f3c2cd27a39'
var receiverRoleId = '4f6d3b9b-027b-4f4c-9142-0e5a2a2247e0'

var queueRoleAssignments = flatten(map(queues, (q, i) => concat(
  map(q.senders, p => { queueIndex: i, principalId: p, roleDefinitionId: senderRoleId }),
  map(q.receivers, p => { queueIndex: i, principalId: p, roleDefinitionId: receiverRoleId })
)))

resource namespace 'Microsoft.ServiceBus/namespaces@2022-10-01-preview' = {
  name: namespaceName
  location: location
  tags: tags
  sku: {
    name: 'Premium'
    tier: 'Premium'
    capacity: 1
  }
  properties: {
    disableLocalAuth: true
    publicNetworkAccess: 'Disabled'
    minimumTlsVersion: '1.2'
    zoneRedundant: true
  }
}

resource serviceBusQueues 'Microsoft.ServiceBus/namespaces/queues@2022-10-01-preview' = [
  for q in queues: {
    parent: namespace
    name: q.name
    properties: {
      lockDuration: q.?lockDuration ?? 'PT1M'
      maxDeliveryCount: 5
      deadLetteringOnMessageExpiration: true
      defaultMessageTimeToLive: q.?defaultMessageTimeToLive ?? 'P14D'
      requiresDuplicateDetection: true
      duplicateDetectionHistoryTimeWindow: 'PT1H'
      requiresSession: q.?requiresSession ?? false
    }
  }
]

resource queueRoles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for ra in queueRoleAssignments: {
    name: guid(serviceBusQueues[ra.queueIndex].id, ra.principalId, ra.roleDefinitionId)
    scope: serviceBusQueues[ra.queueIndex]
    properties: {
      principalId: ra.principalId
      principalType: 'ServicePrincipal'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', ra.roleDefinitionId)
    }
  }
]

module serviceBusEndpoint 'private-endpoint.bicep' = {
  name: 'pe-${namespaceName}'
  params: {
    name: 'pe-${namespaceName}'
    location: location
    tags: tags
    subnetId: privateEndpointSubnetId
    targetResourceId: namespace.id
    groupId: 'namespace'
    privateDnsZoneId: serviceBusPrivateDnsZoneId
  }
}

resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: namespace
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

output namespaceFqdn string = '${namespace.name}.servicebus.windows.net'
