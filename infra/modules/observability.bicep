// Log Analytics workspace and workspace-based Application Insights. Ingestion is private only, through the Azure Monitor
// Private Link Scope (monitor-private-link.bicep). Production also makes queries private (operators reach them over the
// corporate ExpressRoute/VPN); the PoV keeps queries public with Entra ID because it has no private operator path (6.5.1).
// Local (key-based) auth is disabled on both. Resource logs from diagnostic settings use the Azure backbone and are unaffected.
targetScope = 'resourceGroup'

param location string
param tags object
param workspaceName string
param appInsightsName string

@description('Interactive retention in days. Production uses 90; the PoV uses 30 because long-term evidence goes to the immutable archive.')
@minValue(30)
@maxValue(730)
param retentionInDays int = 90

@description('Public ingestion. Disabled: telemetry from the VNets arrives through the AMPLS private endpoint.')
@allowed([
  'Enabled'
  'Disabled'
])
param publicIngestion string = 'Disabled'

@description('Public query (Entra ID only). Production: Disabled, queried over the corporate private network. PoV only: Enabled (deployment plan 6.5.1).')
@allowed([
  'Enabled'
  'Disabled'
])
param publicQuery string = 'Disabled'

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: workspaceName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: retentionInDays
    features: {
      enableLogAccessUsingOnlyResourcePermissions: true
      disableLocalAuth: true
    }
    publicNetworkAccessForIngestion: publicIngestion
    publicNetworkAccessForQuery: publicQuery
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: workspace.id
    DisableLocalAuth: true
    IngestionMode: 'LogAnalytics'
    publicNetworkAccessForIngestion: publicIngestion
    publicNetworkAccessForQuery: publicQuery
  }
}

output workspaceId string = workspace.id
output appInsightsId string = appInsights.id
output appInsightsConnectionString string = appInsights.properties.ConnectionString
