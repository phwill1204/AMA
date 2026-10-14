// Microsoft Foundry: one AIServices account (Entra-only, private endpoint only) with one project and the
// Data Zone Standard model deployments chosen per agent in ADR 0006. Data Zone routing keeps inference in the EU.
targetScope = 'resourceGroup'

param location string
param tags object
param accountName string
param projectName string
param privateEndpointSubnetId string

@description('Private DNS zone IDs for privatelink.cognitiveservices.azure.com, privatelink.openai.azure.com and privatelink.services.ai.azure.com.')
param privateDnsZoneIds array

param logAnalyticsWorkspaceId string

@description('Array of { name, format, version, sku, capacity }.')
param modelDeployments array

@description('Array of { principalId, roleDefinitionId } assigned at account scope.')
param roleAssignments array = []

@description('AI Search service (same resource group) the project reads policy indexes from.')
param searchServiceName string

@description('Whether the Foundry project uses AI Search.')
param deploySearch bool = true

@description('Production default: Foundry Agent Service Standard setup with network injection into agentSubnetId (ADR 0008). False is the recorded PoV fallback: no agent capability host; tool calls run from the Container Apps agent runner. Can only be set when the account is created.')
param agentNetworkInjection bool = true

@description('Deploy the project capability host and its customer-owned state connections.')
param deployAgentCapabilityHost bool = agentNetworkInjection

@description('Subnet delegated to Microsoft.App/environments, dedicated to this account. Same region as the account.')
param agentSubnetId string = ''

@description('Cosmos DB account (same resource group) for agent thread storage.')
param cosmosAccountName string = ''

@description('Storage account (same resource group) for agent files.')
param agentStorageAccountName string = ''

var searchIndexReader = '1407120a-92aa-4202-b7e9-c0e197c71c8f'
var searchIndexDataContributor = '8ebe5a00-799e-43f5-93ac-243d3dce84a7'
var searchServiceContributor = '7ca78c08-252a-4471-8644-bb5ff32d4ba0'
var cosmosDbOperator = '230815da-be43-4aae-9cb4-875f7bd000aa'
var blobDataContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
var blobDataOwner = 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
var cosmosBuiltInDataContributor = '00000000-0000-0000-0000-000000000002'

#disable-next-line BCP081
resource account 'Microsoft.CognitiveServices/accounts@2025-04-01-preview' = {
  name: accountName
  location: location
  tags: tags
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    customSubDomainName: accountName
    allowProjectManagement: true
    publicNetworkAccess: 'Disabled'
    disableLocalAuth: true
    networkAcls: {
      defaultAction: 'Deny'
      bypass: 'AzureServices'
    }
    networkInjections: agentNetworkInjection
      ? [
          {
            scenario: 'agent'
            subnetArmId: agentSubnetId
            useMicrosoftManagedNetwork: false
          }
        ]
      : null
  }
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-04-01-preview' = {
  parent: account
  name: projectName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    displayName: 'Treasury agents'
    description: 'Valeron Group treasury agents (forecast, funding, FX, covenant/fee, regulatory, supervisor).'
  }
}

// Deployments on one account must be created one at a time.
@batchSize(1)
resource deployments 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = [
  for d in modelDeployments: {
    parent: account
    name: d.name
    sku: {
      name: d.sku
      capacity: d.capacity
    }
    properties: {
      model: {
        format: d.format
        name: d.name
        version: d.version
      }
      versionUpgradeOption: 'NoAutoUpgrade'
      raiPolicyName: 'Microsoft.DefaultV2'
    }
    dependsOn: [
      project
    ]
  }
]

resource privateEndpoint 'Microsoft.Network/privateEndpoints@2024-05-01' = {
  name: 'pe-${accountName}'
  location: location
  tags: tags
  properties: {
    subnet: {
      id: privateEndpointSubnetId
    }
    privateLinkServiceConnections: [
      {
        name: 'account'
        properties: {
          privateLinkServiceId: account.id
          groupIds: [
            'account'
          ]
        }
      }
    ]
  }
}

resource privateDnsGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-05-01' = {
  parent: privateEndpoint
  name: 'default'
  properties: {
    privateDnsZoneConfigs: [
      for (zoneId, i) in privateDnsZoneIds: {
        name: 'zone-${i}'
        properties: {
          privateDnsZoneId: zoneId
        }
      }
    ]
  }
}

resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: account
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
    name: guid(account.id, ra.principalId, ra.roleDefinitionId)
    scope: account
    properties: {
      principalId: ra.principalId
      principalType: 'ServicePrincipal'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', ra.roleDefinitionId)
    }
  }
]

resource search 'Microsoft.Search/searchServices@2024-06-01-preview' existing = if (deploySearch) {
  name: searchServiceName
}

resource projectSearchReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deploySearch) {
  name: guid(search!.id, project.id, searchIndexReader)
  scope: search!
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', searchIndexReader)
  }
}

// ---------- Agent Service Standard setup (network-injected) ----------

resource cosmos 'Microsoft.DocumentDB/databaseAccounts@2024-11-15' existing = if (deployAgentCapabilityHost) {
  name: cosmosAccountName
}

resource agentStorage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = if (deployAgentCapabilityHost) {
  name: agentStorageAccountName
}

resource cosmosConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-04-01-preview' = if (deployAgentCapabilityHost) {
  parent: project
  name: cosmosAccountName
  properties: {
    category: 'CosmosDB'
    target: cosmos!.properties.documentEndpoint
    authType: 'AAD'
    metadata: {
      ApiType: 'Azure'
      ResourceId: cosmos.id
      location: location
    }
  }
}

resource storageConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-04-01-preview' = if (deployAgentCapabilityHost) {
  parent: project
  name: agentStorageAccountName
  properties: {
    category: 'AzureStorageAccount'
    target: agentStorage!.properties.primaryEndpoints.blob
    authType: 'AAD'
    metadata: {
      ApiType: 'Azure'
      ResourceId: agentStorage.id
      location: location
    }
  }
}

resource searchConnection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-04-01-preview' = if (deployAgentCapabilityHost && deploySearch) {
  parent: project
  name: searchServiceName
  properties: {
    category: 'CognitiveSearch'
    target: 'https://${searchServiceName}.search.windows.net'
    authType: 'AAD'
    metadata: {
      ApiType: 'Azure'
      ResourceId: search!.id
      location: location
    }
  }
}

// Roles the project identity needs before the capability host is created.
resource preCapHostCosmosRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployAgentCapabilityHost) {
  name: guid(cosmosAccountName, project.id, cosmosDbOperator)
  scope: cosmos
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', cosmosDbOperator)
  }
}

resource preCapHostStorageRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployAgentCapabilityHost) {
  name: guid(agentStorageAccountName, project.id, blobDataContributor)
  scope: agentStorage
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', blobDataContributor)
  }
}

resource preCapHostSearchRoles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for roleId in (deployAgentCapabilityHost && deploySearch ? [searchIndexDataContributor, searchServiceContributor] : []): {
    name: guid(search!.id, project.id, roleId)
    scope: search!
    properties: {
      principalId: project.identity.principalId
      principalType: 'ServicePrincipal'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleId)
    }
  }
]

// The account capability host (<account>@aml_aiagentservice) is created by the platform when networkInjections is set.
resource projectCapabilityHost 'Microsoft.CognitiveServices/accounts/projects/capabilityHosts@2025-04-01-preview' = if (deployAgentCapabilityHost) {
  parent: project
  name: 'caphostproj'
  properties: {
    #disable-next-line BCP037
    capabilityHostKind: 'Agents'
    vectorStoreConnections: deploySearch ? [searchConnection!.name] : []
    storageConnections: [
      storageConnection.name
    ]
    threadStorageConnections: [
      cosmosConnection.name
    ]
  }
  dependsOn: [
    preCapHostCosmosRole
    preCapHostStorageRole
    preCapHostSearchRoles
    deployments
  ]
}

#disable-next-line BCP053
var projectInternalId = string(project.properties.internalId)
var workspaceId = '${substring(projectInternalId, 0, 8)}-${substring(projectInternalId, 8, 4)}-${substring(projectInternalId, 12, 4)}-${substring(projectInternalId, 16, 4)}-${substring(projectInternalId, 20, 12)}'

// Blob Data Owner limited to the Agent Service containers of this project only.
resource postCapHostStorageOwner 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployAgentCapabilityHost) {
  name: guid(agentStorageAccountName, project.id, blobDataOwner, 'agent-containers')
  scope: agentStorage
  properties: {
    principalId: project.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', blobDataOwner)
    conditionVersion: '2.0'
    condition: '((!(ActionMatches{\'Microsoft.Storage/storageAccounts/blobServices/containers/blobs/tags/read\'}) AND !(ActionMatches{\'Microsoft.Storage/storageAccounts/blobServices/containers/blobs/filter/action\'}) AND !(ActionMatches{\'Microsoft.Storage/storageAccounts/blobServices/containers/blobs/tags/write\'})) OR (@Resource[Microsoft.Storage/storageAccounts/blobServices/containers:name] StringStartsWithIgnoreCase \'${workspaceId}\' AND @Resource[Microsoft.Storage/storageAccounts/blobServices/containers:name] StringLikeIgnoreCase \'*-azureml-agent\'))'
  }
  dependsOn: [
    projectCapabilityHost
  ]
}

// Cosmos DB data-plane role on the enterprise_memory database the capability host creates.
resource postCapHostCosmosData 'Microsoft.DocumentDB/databaseAccounts/sqlRoleAssignments@2024-11-15' = if (deployAgentCapabilityHost) {
  parent: cosmos
  name: guid(cosmosAccountName, project.id, cosmosBuiltInDataContributor, 'enterprise_memory')
  properties: {
    principalId: project.identity.principalId
    roleDefinitionId: '${cosmos.id}/sqlRoleDefinitions/${cosmosBuiltInDataContributor}'
    scope: '${cosmos.id}/dbs/enterprise_memory'
  }
  dependsOn: [
    projectCapabilityHost
  ]
}

output accountEndpoint string = account.properties.endpoint
output projectEndpoint string = 'https://${accountName}.services.ai.azure.com/api/projects/${projectName}'
output projectPrincipalId string = project.identity.principalId
output deploymentNames array = [for d in modelDeployments: d.name]
output agentCapabilityHost string = deployAgentCapabilityHost ? projectCapabilityHost!.name : ''
