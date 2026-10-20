// One user-assigned managed identity per workload, so each can be granted least privilege separately.
// The agent identity never receives approval or execution rights; only the execution adapter may call the execution APIM.
targetScope = 'resourceGroup'

param location string
param tags object

var workloads = [
  'agents'
  'control-api'
  'policy-engine'
  'execution-adapter'
  'reconciliation'
  'regulatory-validator'
  'workflow'
]

resource identities 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = [
  for workload in workloads: {
    name: 'id-treasury-${workload}-pov-swc'
    location: location
    tags: union(tags, { workload: workload })
  }
]

output identities array = [
  for (workload, i) in workloads: {
    workload: workload
    id: identities[i].id
    principalId: identities[i].properties.principalId
    clientId: identities[i].properties.clientId
  }
]
