// One treasury service on the internal Container Apps environment. Every service runs the same image; SERVICE picks
// the FastAPI app. The image is pulled from the private registry with the app's own user-assigned identity.
targetScope = 'resourceGroup'

param name string
param location string
param tags object
param environmentId string
param identityId string
param registryLoginServer string
param image string

@description('none = worker (no ingress); internal = environment only; vnet = reachable from peered VNets (e.g. APIM).')
@allowed([
  'none'
  'internal'
  'vnet'
])
param ingressMode string

@description('Minimum replicas. Production: 2 (spread across zones). PoV: 1 (deployment plan 6.5.1).')
@minValue(0)
param minReplicas int = 2

param maxReplicas int = 3
param cpu string = '0.5'
param memory string = '1Gi'

@description('Plain environment variables: [{ name, value }].')
param env array

resource app 'Microsoft.App/containerApps@2025-07-01' = {
  name: name
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identityId}': {}
    }
  }
  properties: {
    environmentId: environmentId
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: ingressMode == 'none'
        ? null
        : {
            external: ingressMode == 'vnet'
            targetPort: 8080
            transport: 'auto'
            allowInsecure: false
          }
      registries: [
        {
          server: registryLoginServer
          identity: identityId
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'app'
          image: image
          resources: {
            cpu: json(cpu)
            memory: memory
          }
          env: env
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/health'
                port: 8080
              }
              initialDelaySeconds: 10
              periodSeconds: 30
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/health'
                port: 8080
              }
              initialDelaySeconds: 5
              periodSeconds: 15
            }
          ]
        }
      ]
      scale: {
        minReplicas: minReplicas
        maxReplicas: maxReplicas
      }
    }
  }
}

output fqdn string = ingressMode == 'none' ? '' : app.properties.configuration.ingress.fqdn
