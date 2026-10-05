// Container Apps environment: workload-profiles (Consumption), VNet-integrated, internal-only (no public IP),
// zone-redundant. Logs go to Log Analytics through Azure Monitor diagnostic settings (no shared workspace key).
targetScope = 'resourceGroup'

param location string
param tags object
param environmentName string
param infrastructureSubnetId string
param logAnalyticsWorkspaceId string

@description('Zone redundancy (creation-time only). Production: true.')
param zoneRedundant bool = true

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: environmentName
  location: location
  tags: tags
  properties: {
    zoneRedundant: zoneRedundant
    vnetConfiguration: {
      infrastructureSubnetId: infrastructureSubnetId
      internal: true
    }
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
    appLogsConfiguration: {
      destination: 'azure-monitor'
    }
    infrastructureResourceGroup: 'ME_${environmentName}'
  }
}

resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: environment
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

output environmentId string = environment.id
output defaultDomain string = environment.properties.defaultDomain
output staticIp string = environment.properties.staticIp
