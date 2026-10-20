// API Management gateway. Production uses Standard v2 with outbound VNet integration and an inbound private endpoint.
// The PoV uses classic Developer: External mode for the browser-facing agent gateway and Internal mode for execution.
// Azure does not allow a private endpoint on a VNet-injected classic service.
targetScope = 'resourceGroup'

param name string
param location string
param tags object

@minValue(1)
param capacity int = 2

@allowed([
  'StandardV2'
  'Developer'
])
param skuName string = 'StandardV2'

@description('Zone redundancy (Standard v2, creation-time only). Production: true.')
param zoneRedundant bool = true

@description('Standard v2: delegated Microsoft.Web/serverFarms subnet. Developer: dedicated, non-delegated APIM subnet.')
param integrationSubnetId string

@description('Developer gateway exposure. External is browser-facing; Internal exposes the gateway only on its VNet private VIP.')
@allowed([
  'External'
  'Internal'
])
param virtualNetworkType string = 'External'

@allowed([
  'Enabled'
  'Disabled'
])
param publicNetworkAccess string = 'Disabled'

param privateEndpointSubnetId string
param apimPrivateDnsZoneId string
param logAnalyticsWorkspaceId string
param publisherEmail string
param publisherName string = 'Valeron Group Treasury'

@description('Service-scope policy XML (applies to every API).')
param servicePolicyXml string

resource apim 'Microsoft.ApiManagement/service@2025-03-01-preview' = {
  name: name
  location: location
  tags: tags
  sku: {
    name: skuName
    capacity: capacity
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    publisherEmail: publisherEmail
    publisherName: publisherName
    publicNetworkAccess: publicNetworkAccess
    virtualNetworkType: virtualNetworkType
    virtualNetworkConfiguration: {
      subnetResourceId: integrationSubnetId
    }
    zoneRedundant: skuName == 'StandardV2' ? zoneRedundant : null
    customProperties: {
      'Microsoft.WindowsAzure.ApiManagement.Gateway.Security.Protocols.Tls10': 'False'
      'Microsoft.WindowsAzure.ApiManagement.Gateway.Security.Protocols.Tls11': 'False'
      'Microsoft.WindowsAzure.ApiManagement.Gateway.Security.Backend.Protocols.Tls10': 'False'
      'Microsoft.WindowsAzure.ApiManagement.Gateway.Security.Backend.Protocols.Tls11': 'False'
      'Microsoft.WindowsAzure.ApiManagement.Gateway.Security.Backend.Protocols.Ssl30': 'False'
    }
  }
}

resource servicePolicy 'Microsoft.ApiManagement/service/policies@2024-05-01' = {
  parent: apim
  name: 'policy'
  properties: {
    format: 'rawxml'
    value: servicePolicyXml
  }
}

module gatewayEndpoint 'private-endpoint.bicep' = if (skuName == 'StandardV2') {
  name: 'pe-${name}'
  params: {
    name: 'pe-${name}'
    location: location
    tags: tags
    subnetId: privateEndpointSubnetId
    targetResourceId: apim.id
    groupId: 'Gateway'
    privateDnsZoneId: apimPrivateDnsZoneId
  }
}

resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: apim
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logAnalyticsDestinationType: 'Dedicated'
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

output name string = apim.name
output gatewayUrl string = apim.properties.gatewayUrl
output gatewayIpAddress string = skuName != 'Developer'
  ? ''
  : virtualNetworkType == 'Internal'
    ? apim.properties.privateIPAddresses[0]
    : apim.properties.publicIPAddresses[0]
