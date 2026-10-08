// One API on an existing API Management instance: wildcard GET/POST operations and an API-scope policy.
targetScope = 'resourceGroup'

param apimName string
param apiName string
param displayName string
param path string

@description('Backend base URL; empty when the policy returns its own response.')
param serviceUrl string = ''

param policyXml string

@description('HTTP methods exposed as wildcard operations.')
param methods array = [
  'GET'
  'POST'
]

resource apim 'Microsoft.ApiManagement/service@2025-03-01-preview' existing = {
  name: apimName
}

resource api 'Microsoft.ApiManagement/service/apis@2024-05-01' = {
  parent: apim
  name: apiName
  properties: {
    displayName: displayName
    path: path
    protocols: [
      'https'
    ]
    serviceUrl: empty(serviceUrl) ? null : serviceUrl
    subscriptionRequired: false
    apiType: 'http'
  }
}

resource rootOperations 'Microsoft.ApiManagement/service/apis/operations@2024-05-01' = [
  for method in methods: {
    parent: api
    name: '${toLower(method)}-root'
    properties: {
      displayName: '${method} /'
      method: method
      urlTemplate: '/'
    }
  }
]

resource wildcardOperations 'Microsoft.ApiManagement/service/apis/operations@2024-05-01' = [
  for method in methods: {
    parent: api
    name: '${toLower(method)}-wildcard'
    properties: {
      displayName: '${method} /*'
      method: method
      urlTemplate: '/*'
    }
  }
]

resource apiPolicy 'Microsoft.ApiManagement/service/apis/policies@2024-05-01' = {
  parent: api
  name: 'policy'
  properties: {
    format: 'rawxml'
    value: policyXml
  }
}
