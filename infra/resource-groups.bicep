targetScope = 'subscription'

@description('Azure region recorded on each resource group.')
@allowed([
  'swedencentral'
])
param location string = 'swedencentral'

@description('Common governance tags applied to each resource group.')
param tags object = {
  solution: 'treasury-agent'
  environment: 'pov'
  dataClassification: 'synthetic'
  owner: 'phwill'
  managedBy: 'bicep'
}

var resourceGroupNames = [
  'rg-treasury-data-pov-swc'
  'rg-treasury-ai-pov-swc'
  'rg-treasury-control-pov-swc'
  'rg-treasury-integration-pov-swc'
  'rg-treasury-security-pov-swc'
  'rg-treasury-network-pov-swc'
  'rg-treasury-governance-pov-swc'
  'rg-treasury-observability-pov-swc'
]

resource resourceGroups 'Microsoft.Resources/resourceGroups@2024-03-01' = [
  for resourceGroupName in resourceGroupNames: {
    name: resourceGroupName
    location: location
    tags: tags
  }
]

output resourceGroupNames array = resourceGroupNames
