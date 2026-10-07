// Apps (execution-sequence step 7): the treasury services on the internal Container Apps environment, the SQL
// migrator job and the two API Management gateways. Builds on foundation.bicep, data-services.bicep and ai-services.bicep.
//
//   Treasurer browser --> agent APIM /portal  --> ca-treasury-portal       (static SPA, MSAL sign-in)
//                     --> agent APIM /treasury --> ca-treasury-control-api (JWT + roles, Gold, proposals, approvals)
//   control-api --> ca-treasury-agent-runner (internal) --> Foundry agents; tools call back through agent APIM /treasury
//   agent-runner --> Service Bus agent-proposals --> ca-treasury-policy-engine --> ledger + approval-requests
//   Execution APIM /execution accepts only tokens with Treasury.Execute (execution adapter, task 5); agents are refused.
//
// The APIMs live in Sweden Central; the Container Apps environment region follows data-services.bicep.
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

@description('Container Apps environment region; must match data-services.bicep. Production: swedencentral. PoV only: norwayeast (deployment plan 6.5.1).')
@allowed([
  'swedencentral'
  'norwayeast'
])
param containerAppsLocation string = 'swedencentral'

@description('Image tag of treasury-services in the private registry.')
param imageTag string

@description('Entra app registrations created by scripts/setup_entra_apps.py.')
param apiClientId string
param executionApiClientId string
param spaClientId string

@description('Fabric Gold warehouse SQL endpoint (host name) read by the control API.')
param goldSqlServer string

@description('Power BI report embedded in the portal (optional).')
param powerBiReportId string = ''

param apimPublisherEmail string

@description('APIM units. Production: 2 (spread across zones). PoV: 1 (a single Standard v2 unit still spans two zones).')
@minValue(1)
param apimCapacity int = 2

@description('APIM zone redundancy (Standard v2, creation-time only). Production: true.')
param apimZoneRedundant bool = true

@description('Agent APIM public network access. Production: Disabled (treasurers reach it over the corporate private network). PoV only: Enabled with an IP allow-list, because there is no private operator path (deployment plan 6.5.1).')
@allowed([
  'Enabled'
  'Disabled'
])
param agentApimPublicNetworkAccess string = 'Disabled'

@description('Execution APIM public network access. Always Disabled once deployed; Standard v2 must be created with Enabled, so the first deployment passes Enabled and a second pass disables it (deployment plan 6.5.1).')
@allowed([
  'Enabled'
  'Disabled'
])
param executionApimPublicNetworkAccess string = 'Disabled'

@description('Public client IPv4 addresses allowed through the agent APIM when public access is Enabled. Production: empty.')
param apimAllowedClientIps array = []

@description('Apply the caller IP filter on the agent APIM. Production: true. PoV: false, because Global Secure Access egress IPs rotate; Entra JWT validation still gates the treasury API (deployment plan 6.5.1).')
param agentApimIpFilterEnabled bool = true

@description('Minimum replicas per service. Production: 2 (zone-redundant environment). PoV: 1 (deployment plan 6.5.1).')
@minValue(1)
param minReplicas int = 2

@description('Data freshness gate in hours (0 disables it). Production: 36. PoV: 0, because the synthetic Gold data is static (deployment plan 6.5.1).')
param maxDataAgeHours int = 36

@description('Four-eyes: the requester of an agent run may not approve its proposal. Production: true. PoV: false so one tester can run and approve (deployment plan 6.5.1).')
param requireDistinctApprover bool = true

param environmentLabel string = 'PoV'

var suffix = take(uniqueString(subscription().id, 'treasury-pov'), 8)
var remoteContainerApps = containerAppsLocation != location
var containerAppsRegionCode = remoteContainerApps ? 'noe' : 'swc'

func subnetId(name string) string => resourceId(subscription().subscriptionId, 'rg-treasury-network-pov-swc', 'Microsoft.Network/virtualNetworks/subnets', 'vnet-treasury-spoke-pov-swc', name)
func dnsZoneId(zone string) string => resourceId(subscription().subscriptionId, 'rg-treasury-network-pov-swc', 'Microsoft.Network/privateDnsZones', zone)

var tenantId = tenant().tenantId
var registryName = 'crtreasurypov${suffix}'
var registryLoginServer = '${registryName}.azurecr.io'
var image = '${registryLoginServer}/treasury-services:${imageTag}'
var sqlServerFqdn = 'sql-treasury-pov-${suffix}${environment().suffixes.sqlServerHostname}'
var sqlDatabase = 'sqldb-treasury-ledger'
var serviceBusFqdn = 'sb-treasury-pov-${suffix}.servicebus.windows.net'
var auditBlobEndpoint = 'https://sttrsyaud${suffix}.blob.${environment().suffixes.storage}/'
var foundryProjectEndpoint = 'https://aif-treasury-pov-${suffix}.services.ai.azure.com/api/projects/proj-treasury-agents'
var logAnalyticsWorkspaceId = resourceId(subscription().subscriptionId, 'rg-treasury-observability-pov-swc', 'Microsoft.OperationalInsights/workspaces', 'law-treasury-pov-swc')

var agentApimName = 'apim-treasury-agent-pov-swc'
var executionApimName = 'apim-treasury-execution-pov-swc'
var agentGatewayUrl = 'https://${agentApimName}.azure-api.net'
var defaultDomain = containerAppsEnv.properties.defaultDomain
var controlApiUrl = 'https://ca-treasury-control-api.${defaultDomain}'
var portalUrl = 'https://ca-treasury-portal.${defaultDomain}'
var agentRunnerUrl = 'https://ca-treasury-agent-runner.internal.${defaultDomain}'

resource rgControl 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-control-pov-swc'
}

resource rgSecurity 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-security-pov-swc'
}

resource rgIntegration 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-integration-pov-swc'
}

resource rgObservability 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-observability-pov-swc'
}

resource containerAppsEnv 'Microsoft.App/managedEnvironments@2025-07-01' existing = {
  scope: rgControl
  name: 'cae-treasury-pov-${containerAppsRegionCode}'
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' existing = {
  scope: rgObservability
  name: 'appi-treasury-pov-swc'
}

resource idAgents 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-agents-pov-swc'
}

resource idControlApi 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-control-api-pov-swc'
}

resource idPolicyEngine 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-policy-engine-pov-swc'
}

// Portal host and SQL migrator get their own identities: neither may act as another service.
module appIdentities 'modules/user-identities.bicep' = {
  name: 'treasury-app-identities'
  scope: rgSecurity
  params: {
    location: location
    tags: tags
    names: [
      'id-treasury-portal-pov-swc'
      'id-treasury-migrator-pov-swc'
    ]
  }
}

var idPortal = appIdentities.outputs.identities[0]
var idMigrator = appIdentities.outputs.identities[1]

module registryPull 'modules/app-role-assignments.bicep' = {
  name: 'treasury-app-acrpull'
  scope: rgSecurity
  params: {
    target: 'registry'
    resourceName: registryName
    principalIds: [
      idPortal.principalId
      idMigrator.principalId
    ]
  }
}

module telemetryPublishers 'modules/app-role-assignments.bicep' = {
  name: 'treasury-app-telemetry'
  scope: rgObservability
  params: {
    target: 'appInsights'
    resourceName: appInsights.name
    principalIds: [
      idAgents.properties.principalId
      idControlApi.properties.principalId
      idPolicyEngine.properties.principalId
      idPortal.principalId
      idMigrator.principalId
    ]
  }
}

var commonEnv = [
  { name: 'TENANT_ID', value: tenantId }
  { name: 'API_CLIENT_ID', value: apiClientId }
  { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
]

module controlApi 'modules/container-app.bicep' = {
  name: 'treasury-ca-control-api'
  scope: rgControl
  dependsOn: [telemetryPublishers]
  params: {
    name: 'ca-treasury-control-api'
    location: containerAppsLocation
    tags: union(tags, { workload: 'control-api' })
    environmentId: containerAppsEnv.id
    identityId: idControlApi.id
    registryLoginServer: registryLoginServer
    image: image
    ingressMode: 'vnet'
    minReplicas: minReplicas
    env: concat(commonEnv, [
      { name: 'SERVICE', value: 'control_api' }
      { name: 'AZURE_CLIENT_ID', value: idControlApi.properties.clientId }
      { name: 'SQL_SERVER', value: sqlServerFqdn }
      { name: 'SQL_DATABASE', value: sqlDatabase }
      { name: 'GOLD_SQL_SERVER', value: goldSqlServer }
      { name: 'SERVICEBUS_FQDN', value: serviceBusFqdn }
      { name: 'AUDIT_BLOB_ENDPOINT', value: auditBlobEndpoint }
      { name: 'AGENT_RUNNER_URL', value: agentRunnerUrl }
      { name: 'MAX_DATA_AGE_HOURS', value: string(maxDataAgeHours) }
      { name: 'REQUIRE_DISTINCT_APPROVER', value: string(requireDistinctApprover) }
    ])
  }
}

module agentRunner 'modules/container-app.bicep' = {
  name: 'treasury-ca-agent-runner'
  scope: rgControl
  dependsOn: [telemetryPublishers]
  params: {
    name: 'ca-treasury-agent-runner'
    location: containerAppsLocation
    tags: union(tags, { workload: 'agents' })
    environmentId: containerAppsEnv.id
    identityId: idAgents.id
    registryLoginServer: registryLoginServer
    image: image
    ingressMode: 'internal'
    minReplicas: minReplicas
    memory: '1Gi'
    env: concat(commonEnv, [
      { name: 'SERVICE', value: 'agent_runner' }
      { name: 'AZURE_CLIENT_ID', value: idAgents.properties.clientId }
      { name: 'CONTROL_API_IDENTITY_CLIENT_ID', value: idControlApi.properties.clientId }
      { name: 'AGENT_GATEWAY_URL', value: '${agentGatewayUrl}/treasury' }
      { name: 'FOUNDRY_PROJECT_ENDPOINT', value: foundryProjectEndpoint }
      { name: 'SERVICEBUS_FQDN', value: serviceBusFqdn }
    ])
  }
}

module policyEngine 'modules/container-app.bicep' = {
  name: 'treasury-ca-policy-engine'
  scope: rgControl
  dependsOn: [telemetryPublishers]
  params: {
    name: 'ca-treasury-policy-engine'
    location: containerAppsLocation
    tags: union(tags, { workload: 'policy-engine' })
    environmentId: containerAppsEnv.id
    identityId: idPolicyEngine.id
    registryLoginServer: registryLoginServer
    image: image
    ingressMode: 'none'
    minReplicas: minReplicas
    env: concat(commonEnv, [
      { name: 'SERVICE', value: 'policy_engine' }
      { name: 'AZURE_CLIENT_ID', value: idPolicyEngine.properties.clientId }
      { name: 'SQL_SERVER', value: sqlServerFqdn }
      { name: 'SQL_DATABASE', value: sqlDatabase }
      { name: 'SERVICEBUS_FQDN', value: serviceBusFqdn }
      { name: 'AUDIT_BLOB_ENDPOINT', value: auditBlobEndpoint }
      { name: 'MAX_DATA_AGE_HOURS', value: string(maxDataAgeHours) }
    ])
  }
}

module portal 'modules/container-app.bicep' = {
  name: 'treasury-ca-portal'
  scope: rgControl
  dependsOn: [registryPull, telemetryPublishers]
  params: {
    name: 'ca-treasury-portal'
    location: containerAppsLocation
    tags: union(tags, { workload: 'portal' })
    environmentId: containerAppsEnv.id
    identityId: idPortal.id
    registryLoginServer: registryLoginServer
    image: image
    ingressMode: 'vnet'
    minReplicas: minReplicas
    cpu: '0.25'
    memory: '0.5Gi'
    env: concat(commonEnv, [
      { name: 'SERVICE', value: 'portal_app' }
      { name: 'AZURE_CLIENT_ID', value: idPortal.clientId }
      { name: 'SPA_CLIENT_ID', value: spaClientId }
      { name: 'PORTAL_REDIRECT_URI', value: '${agentGatewayUrl}/portal/' }
      { name: 'API_BASE_URL', value: '${agentGatewayUrl}/treasury' }
      { name: 'POWERBI_REPORT_ID', value: powerBiReportId }
      { name: 'ENVIRONMENT_LABEL', value: environmentLabel }
    ])
  }
}

// Applies sql/001_ledger.sql and creates the contained users for the service identities. The migrator identity must be
// a member of the SQL administrators group (scripts/setup_entra_apps.py). Start it manually after each schema change.
module migratorJob 'modules/container-app-job.bicep' = {
  name: 'treasury-caj-sql-migrator'
  scope: rgControl
  dependsOn: [registryPull, telemetryPublishers]
  params: {
    name: 'caj-treasury-sql-migrator'
    location: containerAppsLocation
    tags: union(tags, { workload: 'migrator' })
    environmentId: containerAppsEnv.id
    identityId: idMigrator.id
    registryLoginServer: registryLoginServer
    image: image
    command: [
      'python'
      '-m'
      'treasury_services.migrate'
    ]
    env: concat(commonEnv, [
      { name: 'AZURE_CLIENT_ID', value: idMigrator.clientId }
      { name: 'SQL_SERVER', value: sqlServerFqdn }
      { name: 'SQL_DATABASE', value: sqlDatabase }
      {
        name: 'SQL_USERS'
        value: 'id-treasury-control-api-pov-swc|${idControlApi.properties.clientId}|treasury_control_api;id-treasury-policy-engine-pov-swc|${idPolicyEngine.properties.clientId}|treasury_policy_engine'
      }
    ])
  }
}

// ---------- API Management ----------

// Private-network callers (APIM private endpoints, peered VNets) are always allowed; public callers only if listed.
var privateRange = '<address-range from="10.0.0.0" to="10.255.255.255" />'
var publicAddresses = join(map(apimAllowedClientIps, ip => '<address>${ip}</address>'), '')
var agentIpFilter = agentApimIpFilterEnabled ? '<ip-filter action="allow">${privateRange}${publicAddresses}</ip-filter>' : ''
var ipFilterServicePolicy = '<policies><inbound>${agentIpFilter}</inbound><backend><forward-request /></backend><outbound /><on-error /></policies>'

func aadTokenPolicy(tenant string, clientId string, requiredRole string) string => '<validate-azure-ad-token tenant-id="${tenant}" header-name="Authorization" failed-validation-httpcode="401" failed-validation-error-message="Unauthorized"><audiences><audience>api://${clientId}</audience><audience>${clientId}</audience></audiences>${empty(requiredRole) ? '' : '<required-claims><claim name="roles" match="any"><value>${requiredRole}</value></claim></required-claims>'}</validate-azure-ad-token>'

module agentApim 'modules/apim.bicep' = {
  name: 'treasury-apim-agent'
  scope: rgIntegration
  params: {
    name: agentApimName
    location: location
    tags: union(tags, { workload: 'agent-gateway' })
    capacity: apimCapacity
    zoneRedundant: apimZoneRedundant
    integrationSubnetId: subnetId('snet-apim-agent')
    publicNetworkAccess: agentApimPublicNetworkAccess
    privateEndpointSubnetId: subnetId('snet-private-endpoints')
    apimPrivateDnsZoneId: dnsZoneId('privatelink.azure-api.net')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    publisherEmail: apimPublisherEmail
    servicePolicyXml: ipFilterServicePolicy
  }
}

// Every call to the control API carries an Entra token for the treasury API (user or agent identity); the control API
// re-validates it and enforces the app roles. Agent runs can take up to ~4 minutes.
module treasuryApi 'modules/apim-api.bicep' = {
  name: 'treasury-apim-agent-treasury-api'
  scope: rgIntegration
  params: {
    apimName: agentApim.outputs.name
    apiName: 'treasury'
    displayName: 'Treasury control API'
    path: 'treasury'
    serviceUrl: controlApiUrl
    policyXml: '<policies><inbound><base />${aadTokenPolicy(tenantId, apiClientId, '')}<rate-limit-by-key calls="300" renewal-period="60" counter-key="@(context.Request.IpAddress)" /></inbound><backend><forward-request timeout="240" /></backend><outbound><base /></outbound><on-error><base /></on-error></policies>'
  }
}

// Static portal files are public by design (no secrets; sign-in happens in the browser against Entra ID).
module portalApi 'modules/apim-api.bicep' = {
  name: 'treasury-apim-agent-portal-api'
  scope: rgIntegration
  params: {
    apimName: agentApim.outputs.name
    apiName: 'portal'
    displayName: 'Treasurer portal'
    path: 'portal'
    serviceUrl: portalUrl
    methods: [
      'GET'
    ]
    policyXml: '<policies><inbound><base /></inbound><backend><base /></backend><outbound><base /></outbound><on-error><base /></on-error></policies>'
  }
}

module executionApim 'modules/apim.bicep' = {
  name: 'treasury-apim-execution'
  scope: rgIntegration
  params: {
    name: executionApimName
    location: location
    tags: union(tags, { workload: 'execution-gateway' })
    capacity: apimCapacity
    zoneRedundant: apimZoneRedundant
    integrationSubnetId: subnetId('snet-apim-execution')
    publicNetworkAccess: executionApimPublicNetworkAccess
    privateEndpointSubnetId: subnetId('snet-private-endpoints')
    apimPrivateDnsZoneId: dnsZoneId('privatelink.azure-api.net')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    publisherEmail: apimPublisherEmail
    servicePolicyXml: '<policies><inbound><ip-filter action="allow">${privateRange}</ip-filter></inbound><backend><forward-request /></backend><outbound /><on-error /></policies>'
  }
}

// Only Treasury.Execute (the execution adapter identity) gets past the token check. The bank/TMS simulator arrives in
// task 5; until then an authorised call gets 503, and any other token (including the agents identity) gets 401.
module executionApi 'modules/apim-api.bicep' = {
  name: 'treasury-apim-execution-api'
  scope: rgIntegration
  params: {
    apimName: executionApim.outputs.name
    apiName: 'execution'
    displayName: 'Treasury execution'
    path: 'execution'
    policyXml: '<policies><inbound><base />${aadTokenPolicy(tenantId, executionApiClientId, 'Treasury.Execute')}<return-response><set-status code="503" reason="Service Unavailable" /><set-header name="Content-Type" exists-action="override"><value>application/json</value></set-header><set-body>{"error":"execution simulator not deployed (task 5)"}</set-body></return-response></inbound><backend><base /></backend><outbound><base /></outbound><on-error><base /></on-error></policies>'
  }
}

output portalUrl string = '${agentGatewayUrl}/portal/'
output treasuryApiUrl string = '${agentGatewayUrl}/treasury'
output executionGatewayUrl string = 'https://${executionApimName}.azure-api.net/execution'
output controlApiFqdn string = controlApi.outputs.fqdn
output agentRunnerFqdn string = agentRunner.outputs.fqdn
output portalFqdn string = portal.outputs.fqdn
output policyEngineName string = 'ca-treasury-policy-engine'
output migratorJobName string = 'caj-treasury-sql-migrator'
output migratorIdentityPrincipalId string = idMigrator.principalId
output portalIdentityPrincipalId string = idPortal.principalId
