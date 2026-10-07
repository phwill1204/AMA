// API Management Standard v2 gateway: outbound VNet integration into a delegated spoke subnet (to reach the internal
// Container Apps environment) and an inbound private endpoint (groupId Gateway). Zone redundancy is creation-time only.
// Public network access must be Enabled when the instance is first created; disable it on a second pass once the
// private endpoint exists (deployment plan 6.5.1).
targetScope = 'resourceGroup'

param name string
param location string
param tags object

@minValue(1)
param capacity int = 2

@description('Zone redundancy (Standard v2, creation-time only). Production: true.')
param zoneRedundant bool = true

@description('Delegated (Microsoft.Web/serverFarms) subnet for outbound VNet integration.')
param integrationSubnetId string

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
    name: 'StandardV2'
    capacity: capacity
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    publisherEmail: publisherEmail
    publisherName: publisherName
    publicNetworkAccess: publicNetworkAccess
    virtualNetworkType: 'External'
    virtualNetworkConfiguration: {
      subnetResourceId: integrationSubnetId
    }
    zoneRedundant: zoneRedundant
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

module gatewayEndpoint 'private-endpoint.bicep' = {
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
