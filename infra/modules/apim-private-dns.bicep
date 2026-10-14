targetScope = 'resourceGroup'

param tags object
param vnetIds array
param records array

resource zone 'Microsoft.Network/privateDnsZones@2024-06-01' = {
  name: 'azure-api.net'
  location: 'global'
  tags: tags
}

resource links 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = [
  for link in vnetIds: {
    parent: zone
    name: link.name
    location: 'global'
    properties: {
      registrationEnabled: false
      virtualNetwork: {
        id: link.vnetId
      }
    }
  }
]

resource addressRecords 'Microsoft.Network/privateDnsZones/A@2024-06-01' = [
  for record in records: {
    parent: zone
    name: record.name
    properties: {
      ttl: 60
      aRecords: [
        {
          ipv4Address: record.address
        }
      ]
    }
  }
]
