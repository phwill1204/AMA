// Azure Monitor Private Link Scope (AMPLS): Log Analytics and Application Insights ingestion over a private endpoint in
// the spoke. Ingestion is always PrivateOnly. Query access is PrivateOnly in production and Open (Entra ID only) in the PoV.
// The private DNS zones are linked to every workload VNet, so all Azure Monitor traffic from them resolves privately.
targetScope = 'resourceGroup'

param location string
param tags object
param scopeName string
param workspaceId string
param appInsightsId string
param privateEndpointSubnetId string

@description('Allow queries from outside the private network (Entra ID still required). Production: false. PoV only: true.')
param publicQuery bool = false

@description('Private DNS zone IDs keyed by zone name (network.bicep output privateDnsZoneIds).')
param privateDnsZoneIds object

var monitorZones = [
  'privatelink.monitor.azure.com'
  'privatelink.oms.opinsights.azure.com'
  'privatelink.ods.opinsights.azure.com'
  'privatelink.agentsvc.azure-automation.net'
  'privatelink.blob.${environment().suffixes.storage}'
]

resource scope 'Microsoft.Insights/privateLinkScopes@2021-07-01-preview' = {
  name: scopeName
  location: 'global'
  tags: tags
  properties: {
    accessModeSettings: {
      ingestionAccessMode: 'PrivateOnly'
      queryAccessMode: publicQuery ? 'Open' : 'PrivateOnly'
    }
  }
}

resource workspaceLink 'Microsoft.Insights/privateLinkScopes/scopedResources@2021-07-01-preview' = {
  parent: scope
  name: 'law'
  properties: {
    linkedResourceId: workspaceId
  }
}

resource appInsightsLink 'Microsoft.Insights/privateLinkScopes/scopedResources@2021-07-01-preview' = {
  parent: scope
  name: 'appi'
  properties: {
    linkedResourceId: appInsightsId
  }
}

resource privateEndpoint 'Microsoft.Network/privateEndpoints@2024-05-01' = {
  name: 'pe-${scopeName}'
  location: location
  tags: tags
  properties: {
    subnet: {
      id: privateEndpointSubnetId
    }
    privateLinkServiceConnections: [
      {
        name: 'azuremonitor'
        properties: {
          privateLinkServiceId: scope.id
          groupIds: [
            'azuremonitor'
          ]
        }
      }
    ]
  }
  dependsOn: [
    workspaceLink
    appInsightsLink
  ]
}

resource privateDnsGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-05-01' = {
  parent: privateEndpoint
  name: 'default'
  properties: {
    privateDnsZoneConfigs: [
      for zone in monitorZones: {
        name: replace(zone, '.', '-')
        properties: {
          privateDnsZoneId: privateDnsZoneIds[zone]
        }
      }
    ]
  }
}

output scopeId string = scope.id