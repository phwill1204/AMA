// Workflows (execution-sequence step 8, task 5): the Logic Apps Standard host that runs src/workflows. Builds on
// foundation.bicep (snet-logic-apps, storage private DNS zones, workflow identity), data-services.bicep (Service Bus
// queues and their sender/receiver roles) and apps.bicep (telemetry role for the workflow identity).
//
// Two passes: deploy with sitePublicNetworkAccess=Enabled, zip-deploy src/workflows, then redeploy with Disabled.
targetScope = 'subscription'

@allowed([
  'swedencentral'
])
param location string = 'swedencentral'

param tags object = {
  solution: 'treasury-agent'
  environment: 'pov'
  dataClassification: 'synthetic'
  owner: 'phwill'
  managedBy: 'bicep'
}

@allowed([
  'Enabled'
  'Disabled'
])
param sitePublicNetworkAccess string = 'Disabled'

@description('Workflow plan instances. Production: 3 (zone redundant). PoV: 1 (deployment plan 6.5.1).')
@minValue(1)
param planCapacity int = 3

@description('Zone redundancy for the plan and its storage. Production: true. PoV: false (deployment plan 6.5.1).')
param zoneRedundant bool = true

var suffix = take(uniqueString(subscription().id, 'treasury-pov'), 8)
var networkRgName = 'rg-treasury-network-pov-swc'
var spokeVnetName = 'vnet-treasury-spoke-pov-swc'

func subnetId(name string) string => resourceId(subscription().subscriptionId, networkRgName, 'Microsoft.Network/virtualNetworks/subnets', spokeVnetName, name)
func dnsZoneId(zone string) string => resourceId(subscription().subscriptionId, networkRgName, 'Microsoft.Network/privateDnsZones', zone)

resource rgControl 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-control-pov-swc'
}

resource rgSecurity 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-security-pov-swc'
}

resource rgObservability 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-observability-pov-swc'
}

resource idWorkflow 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-workflow-pov-swc'
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' existing = {
  scope: rgObservability
  name: 'appi-treasury-pov-swc'
}

module logicApp 'modules/logic-app.bicep' = {
  name: 'treasury-logic-app'
  scope: rgControl
  params: {
    location: location
    tags: union(tags, { workload: 'workflows' })
    planName: 'asp-treasury-workflow-pov-swc'
    siteName: 'logic-treasury-workflow-pov-${suffix}'
    storageAccountName: 'sttrsywf${suffix}'
    workflowIdentityId: idWorkflow.id
    workflowIdentityClientId: idWorkflow.properties.clientId
    integrationSubnetId: subnetId('snet-logic-apps')
    privateEndpointSubnetId: subnetId('snet-private-endpoints')
    serviceBusFqdn: 'sb-treasury-pov-${suffix}.servicebus.windows.net'
    appInsightsConnectionString: appInsights.properties.ConnectionString
    logAnalyticsWorkspaceId: resourceId(subscription().subscriptionId, 'rg-treasury-observability-pov-swc', 'Microsoft.OperationalInsights/workspaces', 'law-treasury-pov-swc')
    storageDnsZoneIds: {
      blob: dnsZoneId('privatelink.blob.${environment().suffixes.storage}')
      file: dnsZoneId('privatelink.file.${environment().suffixes.storage}')
      queue: dnsZoneId('privatelink.queue.${environment().suffixes.storage}')
      table: dnsZoneId('privatelink.table.${environment().suffixes.storage}')
    }
    sitePublicNetworkAccess: sitePublicNetworkAccess
    planCapacity: planCapacity
    zoneRedundant: zoneRedundant
  }
}

output logicAppName string = logicApp.outputs.siteName
output logicAppResourceGroup string = rgControl.name
