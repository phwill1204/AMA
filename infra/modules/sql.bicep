// Azure SQL workflow ledger: Entra-only authentication (no SQL admin login or password), no public network access,
// General Purpose serverless, zone-redundant with zone-redundant backups, auditing to Log Analytics.
targetScope = 'resourceGroup'

param location string
param tags object
param serverName string
param databaseName string

@description('Entra principal set as SQL administrator (creates contained users for the workload identities).')
param entraAdminObjectId string
param entraAdminLogin string

@allowed([
  'User'
  'Group'
  'Application'
])
param entraAdminPrincipalType string = 'User'

param privateEndpointSubnetId string
param sqlPrivateDnsZoneId string
param logAnalyticsWorkspaceId string

resource server 'Microsoft.Sql/servers@2023-08-01-preview' = {
  name: serverName
  location: location
  tags: tags
  properties: {
    minimalTlsVersion: '1.2'
    publicNetworkAccess: 'Disabled'
    restrictOutboundNetworkAccess: 'Enabled'
    administrators: {
      administratorType: 'ActiveDirectory'
      azureADOnlyAuthentication: true
      login: entraAdminLogin
      sid: entraAdminObjectId
      tenantId: tenant().tenantId
      principalType: entraAdminPrincipalType
    }
  }
}

resource database 'Microsoft.Sql/servers/databases@2023-08-01-preview' = {
  parent: server
  name: databaseName
  location: location
  tags: tags
  sku: {
    name: 'GP_S_Gen5'
    tier: 'GeneralPurpose'
    family: 'Gen5'
    capacity: 2
  }
  properties: {
    autoPauseDelay: 60
    minCapacity: json('0.5')
    zoneRedundant: true
    requestedBackupStorageRedundancy: 'Zone'
    collation: 'SQL_Latin1_General_CP1_CI_AS'
  }
}

resource auditing 'Microsoft.Sql/servers/auditingSettings@2023-08-01-preview' = {
  parent: server
  name: 'default'
  properties: {
    state: 'Enabled'
    isAzureMonitorTargetEnabled: true
  }
}

resource masterDb 'Microsoft.Sql/servers/databases@2023-08-01-preview' existing = {
  parent: server
  name: 'master'
}

resource auditDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-law'
  scope: masterDb
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        category: 'SQLSecurityAuditEvents'
        enabled: true
      }
    ]
  }
  dependsOn: [
    auditing
  ]
}

module sqlEndpoint 'private-endpoint.bicep' = {
  name: 'pe-${serverName}'
  params: {
    name: 'pe-${serverName}'
    location: location
    tags: tags
    subnetId: privateEndpointSubnetId
    targetResourceId: server.id
    groupId: 'sqlServer'
    privateDnsZoneId: sqlPrivateDnsZoneId
  }
}

output serverFqdn string = server.properties.fullyQualifiedDomainName
output databaseName string = database.name
