// Apps (execution-sequence step 7): the treasury services on the internal Container Apps environment, the SQL
// migrator job and the two API Management gateways. Builds on foundation.bicep, data-services.bicep and ai-services.bicep.
//
//   Treasurer browser --> agent APIM /portal  --> ca-treasury-portal       (static SPA, MSAL sign-in)
//                     --> agent APIM /treasury --> ca-treasury-control-api (JWT + roles, Gold, proposals, approvals)
//   control-api --> ca-treasury-agent-runner (internal) --> Foundry agents; tools call back through agent APIM /treasury
//   agent-runner --> Service Bus agent-proposals --> ca-treasury-policy-engine --> ledger + approval-requests
//   Execution lane (task 5), started only by a human approval:
//     approval-requests --> ca-treasury-workflow-router --> regulatory-checks --> ca-treasury-regulatory-validator
//     regulatory-results --> workflow-router (Pass only) --> execution-requests --> ca-treasury-execution-adapter
//     adapter --> execution APIM /execution (Treasury.Execute) --> ca-treasury-bank-simulator (stands in for the bank/TMS)
//     execution-results --> ca-treasury-reconciliation --> execution APIM (Confirmations.Read) --> reconciliation-events
//     reconciliation-events --> workflow-router (scheduled re-check until confirmed or broken). Agents never reach this lane.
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

@description('Production uses Standard v2. The PoV uses Developer to retain policies, Entra authentication and VNet access without production SLA cost.')
@allowed([
  'StandardV2'
  'Developer'
])
param apimSkuName string = 'StandardV2'

@description('Agent gateway resource name. Use a new name for staged tier migration.')
param agentApimName string = 'apim-treasury-agent-dev-pov-swc'

@description('Execution gateway resource name. Use a new name for staged tier migration.')
param executionApimName string = 'apim-treasury-execution-dev-pov-swc'

@description('APIM zone redundancy (Standard v2, creation-time only). Production: true.')
param apimZoneRedundant bool = true

@description('Agent APIM public network access. Production: Disabled (treasurers reach it over the corporate private network). PoV only: Enabled with an IP allow-list, because there is no private operator path (deployment plan 6.5.1).')
@allowed([
  'Enabled'
  'Disabled'
])
param agentApimPublicNetworkAccess string = 'Disabled'

@description('Execution APIM public network access. Standard v2 is disabled after its private endpoint exists. Developer Internal mode keeps this Enabled for the APIM control plane while its gateway remains private.')
@allowed([
  'Enabled'
  'Disabled'
])
param executionApimPublicNetworkAccess string = 'Disabled'

@description('Public client IPv4 addresses allowed through the agent APIM when public access is Enabled. Production: empty.')
param apimAllowedClientIps array = []

@description('Public client IPv4 ranges allowed through the agent APIM when public access is Enabled. Each item requires from and to addresses. Production: empty.')
param apimAllowedClientIpRanges array = []

@description('Apply the caller IP filter to the browser-facing portal API. The treasury API remains gated by Entra JWT validation so the managed agent identity can call it.')
param agentApimIpFilterEnabled bool = true

@description('Minimum replicas per service. Production: 2 (zone-redundant environment). PoV: 1 (deployment plan 6.5.1).')
@minValue(1)
param minReplicas int = 2

@description('Data freshness gate in hours (0 disables it). Production: 36. PoV: 0, because the synthetic Gold data is static (deployment plan 6.5.1).')
param maxDataAgeHours int = 36

@description('Four-eyes: the requester of an agent run may not approve its proposal. Production: true. PoV: false so one tester can run and approve (deployment plan 6.5.1).')
param requireDistinctApprover bool = true

@allowed([
  'production'
  'pov'
])
@description('production makes the services refuse to start with four-eyes or the data-age check disabled. The PoV deployment passes pov.')
param treasuryProfile string = 'production'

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
var runtimeStorageName = 'sttrsyrt${suffix}'
var runtimeBlobEndpoint = 'https://${runtimeStorageName}.blob.${environment().suffixes.storage}/'
var foundryProjectEndpoint = 'https://aif-treasury-pov-${suffix}.services.ai.azure.com/api/projects/proj-treasury-agents'
var logAnalyticsWorkspaceId = resourceId(subscription().subscriptionId, 'rg-treasury-observability-pov-swc', 'Microsoft.OperationalInsights/workspaces', 'law-treasury-pov-swc')

var agentGatewayUrl = 'https://${agentApimName}.azure-api.net'
var defaultDomain = containerAppsEnv.properties.defaultDomain
var controlApiUrl = 'https://ca-treasury-control-api.${defaultDomain}'
var portalUrl = 'https://ca-treasury-portal.${defaultDomain}'
var bankSimulatorUrl = 'https://ca-treasury-bank-simulator.${defaultDomain}'
var executionGatewayUrl = 'https://${executionApimName}.azure-api.net/execution'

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

resource rgData 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-data-pov-swc'
}

resource rgNetwork 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: 'rg-treasury-network-pov-swc'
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

resource idRegulatoryValidator 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-regulatory-validator-pov-swc'
}

resource idExecutionAdapter 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-execution-adapter-pov-swc'
}

resource idReconciliation 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-reconciliation-pov-swc'
}

resource idWorkflow 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  scope: rgSecurity
  name: 'id-treasury-workflow-pov-swc'
}

// Portal host, SQL migrator and bank simulator get their own identities: none may act as another service.
module appIdentities 'modules/user-identities.bicep' = {
  name: 'treasury-app-identities'
  scope: rgSecurity
  params: {
    location: location
    tags: tags
    names: [
      'id-treasury-portal-pov-swc'
      'id-treasury-migrator-pov-swc'
      'id-treasury-bank-simulator-pov-swc'
    ]
  }
}

var idPortal = appIdentities.outputs.identities[0]
var idMigrator = appIdentities.outputs.identities[1]
var idBankSimulator = appIdentities.outputs.identities[2]

module registryPull 'modules/app-role-assignments.bicep' = {
  name: 'treasury-app-acrpull'
  scope: rgSecurity
  params: {
    target: 'registry'
    resourceName: registryName
    principalIds: [
      idPortal.principalId
      idMigrator.principalId
      idBankSimulator.principalId
      idWorkflow.properties.principalId
    ]
  }
}

// The simulator keeps the instructions it has received in one runtime-storage container; it can touch nothing else.
module simulatorStore 'modules/app-role-assignments.bicep' = {
  name: 'treasury-app-simulator-store'
  scope: rgData
  params: {
    target: 'blobContainer'
    resourceName: '${runtimeStorageName}/bank-simulator'
    principalIds: [
      idBankSimulator.principalId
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
      idRegulatoryValidator.properties.principalId
      idExecutionAdapter.properties.principalId
      idReconciliation.properties.principalId
      idBankSimulator.principalId
      idWorkflow.properties.principalId
    ]
  }
}

var commonEnv = [
  { name: 'TENANT_ID', value: tenantId }
  { name: 'API_CLIENT_ID', value: apiClientId }
  { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
  { name: 'TREASURY_ENV', value: treasuryProfile }
  { name: 'EVALUATION_GATE_MODE', value: treasuryProfile == 'production' ? 'enforce' : 'warn' }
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
      { name: 'AGENT_RUNNER_CLIENT_ID', value: idAgents.properties.clientId }
      { name: 'SQL_SERVER', value: sqlServerFqdn }
      { name: 'SQL_DATABASE', value: sqlDatabase }
      { name: 'GOLD_SQL_SERVER', value: goldSqlServer }
      { name: 'SERVICEBUS_FQDN', value: serviceBusFqdn }
      { name: 'AUDIT_BLOB_ENDPOINT', value: auditBlobEndpoint }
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
      { name: 'GOLD_SQL_SERVER', value: goldSqlServer }
      { name: 'AUTO_APPROVE_ENABLED', value: 'true' }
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

// ---------- Execution lane (task 5) ----------

// Re-checks an approved proposal against current Gold data and builds the instruction. Reads Gold (Fabric workspace
// Viewer, granted by scripts) and the ledger; never calls the bank.
module regulatoryValidator 'modules/container-app.bicep' = {
  name: 'treasury-ca-regulatory-validator'
  scope: rgControl
  dependsOn: [telemetryPublishers]
  params: {
    name: 'ca-treasury-regulatory-validator'
    location: containerAppsLocation
    tags: union(tags, { workload: 'regulatory-validator' })
    environmentId: containerAppsEnv.id
    identityId: idRegulatoryValidator.id
    registryLoginServer: registryLoginServer
    image: image
    ingressMode: 'none'
    minReplicas: minReplicas
    env: concat(commonEnv, [
      { name: 'SERVICE', value: 'regulatory_validator' }
      { name: 'AZURE_CLIENT_ID', value: idRegulatoryValidator.properties.clientId }
      { name: 'SQL_SERVER', value: sqlServerFqdn }
      { name: 'SQL_DATABASE', value: sqlDatabase }
      { name: 'GOLD_SQL_SERVER', value: goldSqlServer }
      { name: 'SERVICEBUS_FQDN', value: serviceBusFqdn }
      { name: 'AUDIT_BLOB_ENDPOINT', value: auditBlobEndpoint }
      { name: 'MAX_DATA_AGE_HOURS', value: string(maxDataAgeHours) }
      { name: 'REQUIRE_DISTINCT_APPROVER', value: string(requireDistinctApprover) }
    ])
  }
}

// The only identity holding Treasury.Execute. Sends the validated instruction (and nothing else) to the execution APIM.
module executionAdapter 'modules/container-app.bicep' = {
  name: 'treasury-ca-execution-adapter'
  scope: rgControl
  dependsOn: [telemetryPublishers]
  params: {
    name: 'ca-treasury-execution-adapter'
    location: containerAppsLocation
    tags: union(tags, { workload: 'execution-adapter' })
    environmentId: containerAppsEnv.id
    identityId: idExecutionAdapter.id
    registryLoginServer: registryLoginServer
    image: image
    ingressMode: 'none'
    minReplicas: minReplicas
    env: concat(commonEnv, [
      { name: 'SERVICE', value: 'execution_adapter' }
      { name: 'AZURE_CLIENT_ID', value: idExecutionAdapter.properties.clientId }
      { name: 'SQL_SERVER', value: sqlServerFqdn }
      { name: 'SQL_DATABASE', value: sqlDatabase }
      { name: 'SERVICEBUS_FQDN', value: serviceBusFqdn }
      { name: 'AUDIT_BLOB_ENDPOINT', value: auditBlobEndpoint }
      { name: 'EXECUTION_GATEWAY_URL', value: executionGatewayUrl }
      { name: 'EXECUTION_API_CLIENT_ID', value: executionApiClientId }
    ])
  }
}

// Reads bank confirmations (Treasury.Confirmations.Read) and matches them three ways against the ledger.
module reconciliation 'modules/container-app.bicep' = {
  name: 'treasury-ca-reconciliation'
  scope: rgControl
  dependsOn: [telemetryPublishers]
  params: {
    name: 'ca-treasury-reconciliation'
    location: containerAppsLocation
    tags: union(tags, { workload: 'reconciliation' })
    environmentId: containerAppsEnv.id
    identityId: idReconciliation.id
    registryLoginServer: registryLoginServer
    image: image
    ingressMode: 'none'
    minReplicas: minReplicas
    env: concat(commonEnv, [
      { name: 'SERVICE', value: 'reconciliation' }
      { name: 'AZURE_CLIENT_ID', value: idReconciliation.properties.clientId }
      { name: 'SQL_SERVER', value: sqlServerFqdn }
      { name: 'SQL_DATABASE', value: sqlDatabase }
      { name: 'SERVICEBUS_FQDN', value: serviceBusFqdn }
      { name: 'AUDIT_BLOB_ENDPOINT', value: auditBlobEndpoint }
      { name: 'EXECUTION_GATEWAY_URL', value: executionGatewayUrl }
      { name: 'EXECUTION_API_CLIENT_ID', value: executionApiClientId }
    ])
  }
}

// The three queue hand-offs of the execution lane (approval -> validation -> execution, and confirmation re-checks).
// Keyless: Service Bus through the workflow identity only; no storage account, no HTTP ingress, no money movement.
module workflowRouter 'modules/container-app.bicep' = {
  name: 'treasury-ca-workflow-router'
  scope: rgControl
  dependsOn: [registryPull, telemetryPublishers]
  params: {
    name: 'ca-treasury-workflow-router'
    location: containerAppsLocation
    tags: union(tags, { workload: 'workflow-router' })
    environmentId: containerAppsEnv.id
    identityId: idWorkflow.id
    registryLoginServer: registryLoginServer
    image: image
    ingressMode: 'none'
    minReplicas: minReplicas
    cpu: '0.25'
    memory: '0.5Gi'
    env: concat(commonEnv, [
      { name: 'SERVICE', value: 'workflow_router' }
      { name: 'AZURE_CLIENT_ID', value: idWorkflow.properties.clientId }
      { name: 'SERVICEBUS_FQDN', value: serviceBusFqdn }
      { name: 'RECHECK_DELAY_SECONDS', value: '60' }
    ])
  }
}

// Stands in for the bank/TMS. Reached only through the execution APIM (vnet ingress, no public endpoint); it validates
// tokens for the execution API itself, so API_CLIENT_ID is the execution app registration.
module bankSimulator 'modules/container-app.bicep' = {
  name: 'treasury-ca-bank-simulator'
  scope: rgControl
  dependsOn: [registryPull, telemetryPublishers, simulatorStore]
  params: {
    name: 'ca-treasury-bank-simulator'
    location: containerAppsLocation
    tags: union(tags, { workload: 'bank-simulator' })
    environmentId: containerAppsEnv.id
    identityId: idBankSimulator.id
    registryLoginServer: registryLoginServer
    image: image
    ingressMode: 'vnet'
    minReplicas: minReplicas
    cpu: '0.25'
    memory: '0.5Gi'
    env: [
      { name: 'TENANT_ID', value: tenantId }
      { name: 'API_CLIENT_ID', value: executionApiClientId }
      { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsights.properties.ConnectionString }
      { name: 'SERVICE', value: 'bank_simulator' }
      { name: 'AZURE_CLIENT_ID', value: idBankSimulator.clientId }
      { name: 'RUNTIME_BLOB_ENDPOINT', value: runtimeBlobEndpoint }
    ]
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
        value: 'id-treasury-control-api-pov-swc|${idControlApi.properties.clientId}|treasury_control_api;id-treasury-policy-engine-pov-swc|${idPolicyEngine.properties.clientId}|treasury_policy_engine;id-treasury-regulatory-validator-pov-swc|${idRegulatoryValidator.properties.clientId}|treasury_regulatory_validator;id-treasury-execution-adapter-pov-swc|${idExecutionAdapter.properties.clientId}|treasury_execution_adapter;id-treasury-reconciliation-pov-swc|${idReconciliation.properties.clientId}|treasury_reconciliation'
      }
    ])
  }
}

// ---------- API Management ----------

// Private-network callers (APIM private endpoints, peered VNets) are always allowed; public callers only if listed.
var privateRange = '<address-range from="10.0.0.0" to="10.255.255.255" />'
var publicAddresses = join(map(apimAllowedClientIps, ip => '<address>${ip}</address>'), '')
var publicRanges = join(map(apimAllowedClientIpRanges, ipRange => '<address-range from="${ipRange.from}" to="${ipRange.to}" />'), '')
var agentIpFilter = agentApimIpFilterEnabled ? '<ip-filter action="allow">${privateRange}${publicAddresses}${publicRanges}</ip-filter>' : ''
var defaultServicePolicy = '<policies><inbound /><backend><forward-request /></backend><outbound /><on-error /></policies>'

var anyRole = []
var executionRoles = [
  'Treasury.Execute'
  'Treasury.Confirmations.Read'
]

func aadTokenPolicy(tenant string, clientId string, requiredRoles string[]) string => '<validate-azure-ad-token tenant-id="${tenant}" header-name="Authorization" failed-validation-httpcode="401" failed-validation-error-message="Unauthorized"><audiences><audience>api://${clientId}</audience><audience>${clientId}</audience></audiences>${empty(requiredRoles) ? '' : '<required-claims><claim name="roles" match="any">${join(map(requiredRoles, r => '<value>${r}</value>'), '')}</claim></required-claims>'}</validate-azure-ad-token>'

module agentApim 'modules/apim.bicep' = {
  name: 'treasury-apim-agent'
  scope: rgIntegration
  params: {
    name: agentApimName
    location: location
    tags: union(tags, { workload: 'agent-gateway' })
    capacity: apimCapacity
    skuName: apimSkuName
    zoneRedundant: apimZoneRedundant
    integrationSubnetId: subnetId(apimSkuName == 'Developer' ? 'snet-apim-agent-developer' : 'snet-apim-agent')
    virtualNetworkType: 'External'
    publicNetworkAccess: agentApimPublicNetworkAccess
    privateEndpointSubnetId: subnetId('snet-private-endpoints')
    apimPrivateDnsZoneId: dnsZoneId('privatelink.azure-api.net')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    publisherEmail: apimPublisherEmail
    servicePolicyXml: defaultServicePolicy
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
    policyXml: '<policies><inbound><base />${aadTokenPolicy(tenantId, apiClientId, anyRole)}<rate-limit-by-key calls="300" renewal-period="60" counter-key="@(context.Request.IpAddress)" /></inbound><backend><forward-request timeout="240" /></backend><outbound><base /></outbound><on-error><base /></on-error></policies>'
  }
}

// Static portal files contain no secrets, but the PoV limits browser ingress to the approved client IPs.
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
    policyXml: '<policies><inbound><base />${agentIpFilter}</inbound><backend><base /></backend><outbound><base /></outbound><on-error><base /></on-error></policies>'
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
    skuName: apimSkuName
    zoneRedundant: apimZoneRedundant
    integrationSubnetId: subnetId(apimSkuName == 'Developer' ? 'snet-apim-execution-developer' : 'snet-apim-execution')
    virtualNetworkType: apimSkuName == 'Developer' ? 'Internal' : 'External'
    publicNetworkAccess: executionApimPublicNetworkAccess
    privateEndpointSubnetId: subnetId('snet-private-endpoints')
    apimPrivateDnsZoneId: dnsZoneId('privatelink.azure-api.net')
    logAnalyticsWorkspaceId: logAnalyticsWorkspaceId
    publisherEmail: apimPublisherEmail
    servicePolicyXml: '<policies><inbound><ip-filter action="allow">${privateRange}</ip-filter></inbound><backend><forward-request /></backend><outbound /><on-error /></policies>'
  }
}

// The azure-api.net private zone is required for the Internal execution VIP. It shadows public Azure DNS inside linked
// VNets, so it must also contain the agent gateway's public address for managed-agent callbacks.
module developerApimDns 'modules/apim-private-dns.bicep' = if (apimSkuName == 'Developer') {
  name: 'treasury-apim-private-dns'
  scope: rgNetwork
  params: {
    tags: tags
    vnetIds: concat(
      [
        {
          name: 'link-spoke'
          vnetId: resourceId(subscription().subscriptionId, rgNetwork.name, 'Microsoft.Network/virtualNetworks', 'vnet-treasury-spoke-pov-swc')
        }
      ],
      remoteContainerApps
        ? [
            {
              name: 'link-aca-${containerAppsRegionCode}'
              vnetId: resourceId(subscription().subscriptionId, rgNetwork.name, 'Microsoft.Network/virtualNetworks', 'vnet-treasury-aca-pov-${containerAppsRegionCode}')
            }
          ]
        : []
    )
    records: [
      {
        name: agentApimName
        address: agentApim.outputs.gatewayIpAddress
      }
      {
        name: executionApimName
        address: executionApim.outputs.gatewayIpAddress
      }
    ]
  }
}

// Only the execution adapter (Treasury.Execute) and reconciliation (Treasury.Confirmations.Read) get past the token
// check; any other token, including the agents identity, gets 401. The simulator re-checks the role per operation, so
// a confirmations reader cannot submit an instruction. In production the backend is the bank/TMS connectivity endpoint.
module executionApi 'modules/apim-api.bicep' = {
  name: 'treasury-apim-execution-api'
  scope: rgIntegration
  params: {
    apimName: executionApim.outputs.name
    apiName: 'execution'
    displayName: 'Treasury execution'
    path: 'execution'
    serviceUrl: bankSimulatorUrl
    policyXml: '<policies><inbound><base />${aadTokenPolicy(tenantId, executionApiClientId, executionRoles)}<rate-limit-by-key calls="120" renewal-period="60" counter-key="@(context.Request.IpAddress)" /></inbound><backend><forward-request timeout="60" /></backend><outbound><base /></outbound><on-error><base /></on-error></policies>'
  }
}

output portalUrl string = '${agentGatewayUrl}/portal/'
output treasuryApiUrl string = '${agentGatewayUrl}/treasury'
output executionGatewayUrl string = executionGatewayUrl
output bankSimulatorFqdn string = bankSimulator.outputs.fqdn
output workflowIdentityClientId string = idWorkflow.properties.clientId
output workflowRouterName string = 'ca-treasury-workflow-router'
output controlApiFqdn string = controlApi.outputs.fqdn
output agentRunnerFqdn string = agentRunner.outputs.fqdn
output portalFqdn string = portal.outputs.fqdn
output policyEngineName string = 'ca-treasury-policy-engine'
output migratorJobName string = 'caj-treasury-sql-migrator'
output migratorIdentityPrincipalId string = idMigrator.principalId
output portalIdentityPrincipalId string = idPortal.principalId
