// Nightly auto-pause for the PoV Fabric capacity.
// Consumption Logic App with a system-assigned identity that holds Contributor on the capacity only.
targetScope = 'resourceGroup'

param location string = resourceGroup().location
param capacityName string = 'fctreasurypovswc'
param logicAppName string = 'logic-treasury-fabricpause-pov-swc'
@description('Windows time zone ID for the schedule.')
param timeZone string = 'GMT Standard Time'
param pauseHour int = 18

param tags object = {
  solution: 'treasury-agent'
  environment: 'pov'
  dataClassification: 'synthetic'
  owner: 'phwill'
  managedBy: 'azd-bicep'
}

resource capacity 'Microsoft.Fabric/capacities@2023-11-01' existing = {
  name: capacityName
}

var capacityUrl = '${environment().resourceManager}${substring(capacity.id, 1)}'
var apiVersion = '2023-11-01'
var msiAuth = {
  type: 'ManagedServiceIdentity'
  audience: environment().resourceManager
}

resource pauseWorkflow 'Microsoft.Logic/workflows@2019-05-01' = {
  name: logicAppName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    state: 'Enabled'
    definition: {
      '$schema': 'https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#'
      contentVersion: '1.0.0.0'
      triggers: {
        Nightly: {
          type: 'Recurrence'
          recurrence: {
            frequency: 'Day'
            interval: 1
            timeZone: timeZone
            schedule: {
              hours: [pauseHour]
              minutes: [0]
            }
          }
        }
      }
      actions: {
        Get_capacity: {
          type: 'Http'
          inputs: {
            method: 'GET'
            uri: '${capacityUrl}?api-version=${apiVersion}'
            authentication: msiAuth
          }
        }
        If_active: {
          type: 'If'
          runAfter: {
            Get_capacity: ['Succeeded']
          }
          expression: {
            and: [
              {
                equals: ['@body(\'Get_capacity\')?[\'properties\']?[\'state\']', 'Active']
              }
            ]
          }
          actions: {
            Suspend_capacity: {
              type: 'Http'
              inputs: {
                method: 'POST'
                uri: '${capacityUrl}/suspend?api-version=${apiVersion}'
                authentication: msiAuth
              }
            }
          }
          else: {
            actions: {}
          }
        }
      }
    }
  }
}

// Contributor, scoped to the capacity only.
resource pauseRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(capacity.id, pauseWorkflow.id, 'contributor')
  scope: capacity
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'b24988ac-6180-42a0-ab88-20f7382dd24c')
    principalId: pauseWorkflow.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

output logicAppId string = pauseWorkflow.id
output principalId string = pauseWorkflow.identity.principalId
