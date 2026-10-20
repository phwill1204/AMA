// Additional user-assigned identities created with the apps (one per workload, least privilege).
targetScope = 'resourceGroup'

param location string
param tags object
param names array

resource identities 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = [
  for name in names: {
    name: name
    location: location
    tags: tags
  }
]

output identities array = [
  for (name, i) in names: {
    name: name
    id: identities[i].id
    principalId: identities[i].properties.principalId
    clientId: identities[i].properties.clientId
  }
]
