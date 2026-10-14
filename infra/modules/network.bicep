// Hub-and-spoke network for the PoV: zone-redundant Azure Firewall Basic in the hub, workload subnets in the spoke,
// forced egress from compute subnets through the firewall, and the private DNS zones used by later private endpoints.
targetScope = 'resourceGroup'

param location string
param tags object
param logAnalyticsWorkspaceId string

@description('Deploy Azure Firewall Basic (about USD 290/month plus data). When false, the hub and route table are still created, but no default route is added.')
param deployFirewall bool = true

param hubAddressSpace string = '10.40.0.0/22'
param spokeAddressSpace string = '10.41.0.0/20'

@description('Region for the Container Apps environment. Production: the same region as everything else. A different region creates a dedicated VNet there, peered to the hub and spoke (PoV capacity workaround, deployment plan 6.5.1).')
param containerAppsLocation string = location

@description('Address space of the remote Container Apps VNet (used only when containerAppsLocation differs from location).')
param remoteContainerAppsAddressSpace string = '10.42.0.0/23'

var remoteContainerApps = containerAppsLocation != location
var remoteRegionCode = containerAppsLocation == 'norwayeast' ? 'noe' : take(containerAppsLocation, 6)
var containerAppsPrefix = remoteContainerApps ? remoteContainerAppsAddressSpace : subnets.containerApps

var zones = [
  '1'
  '2'
  '3'
]

var loginHost = replace(replace(environment().authentication.loginEndpoint, 'https://', ''), '/', '')
var armHost = replace(replace(environment().resourceManager, 'https://', ''), '/', '')

var subnets = {
  appGateway: '10.41.0.0/24'
  apimAgent: '10.41.1.0/27'
  apimExecution: '10.41.1.32/27'
  apimAgentDeveloper: '10.41.7.0/27'
  apimExecutionDeveloper: '10.41.7.32/27'
  containerApps: '10.41.2.0/23'
  logicApps: '10.41.4.0/24'
  privateEndpoints: '10.41.5.0/24'
  foundryAgents: '10.41.6.0/24'
}

// Zones for every private endpoint the later steps create (Key Vault, Storage, SQL, Service Bus, Search, ACR, Foundry,
// APIM, Purview, Cosmos DB) and the Azure Monitor Private Link Scope (monitor, oms, ods, agentsvc plus blob).
var privateDnsZoneNames = [
  'privatelink.vaultcore.azure.net'
  'privatelink.blob.${environment().suffixes.storage}'
  'privatelink.file.${environment().suffixes.storage}'
  'privatelink.queue.${environment().suffixes.storage}'
  'privatelink.table.${environment().suffixes.storage}'
  'privatelink${environment().suffixes.sqlServerHostname}'
  'privatelink.servicebus.windows.net'
  'privatelink.search.windows.net'
  'privatelink.azurecr.io'
  'privatelink.cognitiveservices.azure.com'
  'privatelink.openai.azure.com'
  'privatelink.services.ai.azure.com'
  'privatelink.azure-api.net'
  'privatelink.purview.azure.com'
  'privatelink.purviewstudio.azure.com'
  'privatelink.documents.azure.com'
  'privatelink.monitor.azure.com'
  'privatelink.oms.opinsights.azure.com'
  'privatelink.ods.opinsights.azure.com'
  'privatelink.agentsvc.azure-automation.net'
]

// ---------- NSGs ----------

resource nsgAppGateway 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: 'nsg-treasury-appgw-pov-swc'
  location: location
  tags: tags
  properties: {
    securityRules: [
      {
        name: 'Allow-GatewayManager'
        properties: {
          priority: 100
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourceAddressPrefix: 'GatewayManager'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '65200-65535'
        }
      }
      {
        name: 'Allow-AzureLoadBalancer'
        properties: {
          priority: 110
          direction: 'Inbound'
          access: 'Allow'
          protocol: '*'
          sourceAddressPrefix: 'AzureLoadBalancer'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '*'
        }
      }
      {
        name: 'Allow-Https-Inbound'
        properties: {
          priority: 120
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourceAddressPrefix: 'Internet'
          sourcePortRange: '*'
          destinationAddressPrefix: subnets.appGateway
          destinationPortRange: '443'
        }
      }
    ]
  }
}

var workloadSubnetKeys = [
  'apimAgent'
  'apimExecution'
  'apimAgentDeveloper'
  'apimExecutionDeveloper'
  'containerApps'
  'logicApps'
  'privateEndpoints'
  'foundryAgents'
]

resource workloadNsgs 'Microsoft.Network/networkSecurityGroups@2024-05-01' = [
  for key in workloadSubnetKeys: {
    name: 'nsg-treasury-${toLower(key)}-pov-swc'
    location: location
    tags: tags
    properties: {
      securityRules: contains(key, 'Developer')
        ? concat([
            {
              name: 'Allow-ApiManagement-ControlPlane'
              properties: {
                priority: 100
                direction: 'Inbound'
                access: 'Allow'
                protocol: 'Tcp'
                sourceAddressPrefix: 'ApiManagement'
                sourcePortRange: '*'
                destinationAddressPrefix: '*'
                destinationPortRange: '3443'
              }
            }
            {
              name: 'Allow-AzureLoadBalancer'
              properties: {
                priority: 110
                direction: 'Inbound'
                access: 'Allow'
                protocol: 'Tcp'
                sourceAddressPrefix: 'AzureLoadBalancer'
                sourcePortRange: '*'
                destinationAddressPrefix: '*'
                destinationPortRanges: [
                  '6390'
                  '443'
                ]
              }
            }
          ], key == 'apimAgentDeveloper'
            ? [
                {
                  name: 'Allow-Public-Gateway'
                  properties: {
                    priority: 120
                    direction: 'Inbound'
                    access: 'Allow'
                    protocol: 'Tcp'
                    sourceAddressPrefix: 'Internet'
                    sourcePortRange: '*'
                    destinationAddressPrefix: subnets.apimAgentDeveloper
                    destinationPortRanges: [
                      '80'
                      '443'
                    ]
                  }
                }
                {
                  name: 'Allow-AzureTrafficManager'
                  properties: {
                    priority: 130
                    direction: 'Inbound'
                    access: 'Allow'
                    protocol: 'Tcp'
                    sourceAddressPrefix: 'AzureTrafficManager'
                    sourcePortRange: '*'
                    destinationAddressPrefix: subnets.apimAgentDeveloper
                    destinationPortRange: '443'
                  }
                }
              ]
            : [
                {
                  name: 'Allow-Private-Gateway'
                  properties: {
                    priority: 120
                    direction: 'Inbound'
                    access: 'Allow'
                    protocol: 'Tcp'
                    sourceAddressPrefix: 'VirtualNetwork'
                    sourcePortRange: '*'
                    destinationAddressPrefix: subnets.apimExecutionDeveloper
                    destinationPortRange: '443'
                  }
                }
              ])
        : key == 'privateEndpoints'
        ? [
            {
              name: 'Allow-Spoke-Inbound'
              properties: {
                priority: 100
                direction: 'Inbound'
                access: 'Allow'
                protocol: 'Tcp'
                sourceAddressPrefixes: remoteContainerApps
                  ? [
                      spokeAddressSpace
                      remoteContainerAppsAddressSpace
                    ]
                  : [
                      spokeAddressSpace
                    ]
                sourcePortRange: '*'
                destinationAddressPrefix: subnets.privateEndpoints
                destinationPortRanges: [
                  '443'
                  '1433'
                  '5671'
                  '5672'
                ]
              }
            }
            {
              name: 'Deny-All-Other-Inbound'
              properties: {
                priority: 4000
                direction: 'Inbound'
                access: 'Deny'
                protocol: '*'
                sourceAddressPrefix: '*'
                sourcePortRange: '*'
                destinationAddressPrefix: '*'
                destinationPortRange: '*'
              }
            }
          ]
        : []
    }
  }
]

// ---------- Hub ----------

resource hubVnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: 'vnet-treasury-hub-pov-swc'
  location: location
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [
        hubAddressSpace
      ]
    }
    subnets: [
      {
        name: 'AzureFirewallSubnet'
        properties: {
          addressPrefix: cidrSubnet(hubAddressSpace, 26, 0)
        }
      }
      {
        name: 'AzureFirewallManagementSubnet'
        properties: {
          addressPrefix: cidrSubnet(hubAddressSpace, 26, 1)
        }
      }
    ]
  }
}

resource firewallPip 'Microsoft.Network/publicIPAddresses@2024-05-01' = if (deployFirewall) {
  name: 'pip-treasury-fw-pov-swc'
  location: location
  tags: tags
  sku: {
    name: 'Standard'
    tier: 'Regional'
  }
  zones: zones
  properties: {
    publicIPAllocationMethod: 'Static'
    publicIPAddressVersion: 'IPv4'
  }
}

resource firewallMgmtPip 'Microsoft.Network/publicIPAddresses@2024-05-01' = if (deployFirewall) {
  name: 'pip-treasury-fwmgmt-pov-swc'
  location: location
  tags: tags
  sku: {
    name: 'Standard'
    tier: 'Regional'
  }
  zones: zones
  properties: {
    publicIPAllocationMethod: 'Static'
    publicIPAddressVersion: 'IPv4'
  }
}

resource firewallPolicy 'Microsoft.Network/firewallPolicies@2024-05-01' = if (deployFirewall) {
  name: 'afwp-treasury-pov-swc'
  location: location
  tags: tags
  properties: {
    sku: {
      tier: 'Basic'
    }
    threatIntelMode: 'Alert'
  }
}

// Egress allow-list: platform dependencies of Container Apps (workload profiles), Entra ID and Azure Monitor. snet-logic-apps is reserved (unused since the workflow router replaced Logic Apps; ADR 0009).
// Treasury data services are reached over private endpoints, so they need no firewall rule. Everything else is denied.
resource firewallRules 'Microsoft.Network/firewallPolicies/ruleCollectionGroups@2024-05-01' = if (deployFirewall) {
  parent: firewallPolicy
  name: 'rcg-treasury-platform-egress'
  properties: {
    priority: 200
    ruleCollections: [
      {
        ruleCollectionType: 'FirewallPolicyFilterRuleCollection'
        name: 'net-platform-service-tags'
        priority: 200
        action: {
          type: 'Allow'
        }
        rules: [
          {
            ruleType: 'NetworkRule'
            name: 'azure-platform-443'
            ipProtocols: [
              'TCP'
            ]
            sourceAddresses: [
              containerAppsPrefix
              subnets.logicApps
              subnets.foundryAgents
            ]
            destinationAddresses: [
              'MicrosoftContainerRegistry'
              'AzureFrontDoor.FirstParty'
              'AzureActiveDirectory'
              'AzureMonitor'
              'AzureResourceManager'
            ]
            destinationPorts: [
              '443'
            ]
          }
        ]
      }
      {
        ruleCollectionType: 'FirewallPolicyFilterRuleCollection'
        name: 'app-platform-fqdns'
        priority: 300
        action: {
          type: 'Allow'
        }
        rules: [
          {
            ruleType: 'ApplicationRule'
            name: 'container-apps-dependencies'
            protocols: [
              {
                protocolType: 'Https'
                port: 443
              }
            ]
            sourceAddresses: [
              containerAppsPrefix
              subnets.logicApps
              subnets.foundryAgents
            ]
            targetFqdns: [
              'mcr.microsoft.com'
              '*.data.mcr.microsoft.com'
              'packages.aks.azure.com'
              'acs-mirror.azureedge.net'
              loginHost
              '*.login.microsoft.com'
              '*.identity.azure.net'
              armHost
              '*.azurecr.io'
              '*.blob.${environment().suffixes.storage}'
            ]
          }
        ]
      }
    ]
  }
}

resource firewall 'Microsoft.Network/azureFirewalls@2024-05-01' = if (deployFirewall) {
  name: 'afw-treasury-pov-swc'
  location: location
  tags: tags
  zones: zones
  dependsOn: [
    firewallRules
  ]
  properties: {
    sku: {
      name: 'AZFW_VNet'
      tier: 'Basic'
    }
    firewallPolicy: {
      id: firewallPolicy.id
    }
    ipConfigurations: [
      {
        name: 'ipconfig'
        properties: {
          subnet: {
            id: '${hubVnet.id}/subnets/AzureFirewallSubnet'
          }
          publicIPAddress: {
            id: firewallPip.id
          }
        }
      }
    ]
    managementIpConfiguration: {
      name: 'mgmt-ipconfig'
      properties: {
        subnet: {
          id: '${hubVnet.id}/subnets/AzureFirewallManagementSubnet'
        }
        publicIPAddress: {
          id: firewallMgmtPip.id
        }
      }
    }
  }
}

resource firewallDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = if (deployFirewall) {
  name: 'to-law'
  scope: firewall
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logAnalyticsDestinationType: 'Dedicated'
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

// ---------- Spoke ----------

resource egressRoutes 'Microsoft.Network/routeTables@2024-05-01' = {
  name: 'rt-treasury-egress-pov-swc'
  location: location
  tags: tags
  properties: {
    disableBgpRoutePropagation: true
    routes: deployFirewall
      ? [
          {
            name: 'default-via-firewall'
            properties: {
              addressPrefix: '0.0.0.0/0'
              nextHopType: 'VirtualAppliance'
              nextHopIpAddress: firewall!.properties.ipConfigurations[0].properties.privateIPAddress
            }
          }
        ]
      : []
  }
}

resource spokeVnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: 'vnet-treasury-spoke-pov-swc'
  location: location
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [
        spokeAddressSpace
      ]
    }
    subnets: [
      {
        name: 'snet-appgw'
        properties: {
          addressPrefix: subnets.appGateway
          networkSecurityGroup: {
            id: nsgAppGateway.id
          }
        }
      }
      {
        name: 'snet-apim-agent'
        properties: {
          addressPrefix: subnets.apimAgent
          networkSecurityGroup: {
            id: workloadNsgs[0].id
          }
          delegations: [
            {
              name: 'apim'
              properties: {
                serviceName: 'Microsoft.Web/serverFarms'
              }
            }
          ]
        }
      }
      {
        name: 'snet-apim-execution'
        properties: {
          addressPrefix: subnets.apimExecution
          networkSecurityGroup: {
            id: workloadNsgs[1].id
          }
          delegations: [
            {
              name: 'apim'
              properties: {
                serviceName: 'Microsoft.Web/serverFarms'
              }
            }
          ]
        }
      }
      {
        name: 'snet-apim-agent-developer'
        properties: {
          addressPrefix: subnets.apimAgentDeveloper
          networkSecurityGroup: {
            id: workloadNsgs[2].id
          }
        }
      }
      {
        name: 'snet-apim-execution-developer'
        properties: {
          addressPrefix: subnets.apimExecutionDeveloper
          networkSecurityGroup: {
            id: workloadNsgs[3].id
          }
        }
      }
      {
        name: 'snet-container-apps'
        properties: {
          addressPrefix: subnets.containerApps
          networkSecurityGroup: {
            id: workloadNsgs[4].id
          }
          routeTable: {
            id: egressRoutes.id
          }
          delegations: [
            {
              name: 'aca'
              properties: {
                serviceName: 'Microsoft.App/environments'
              }
            }
          ]
        }
      }
      {
        name: 'snet-logic-apps'
        properties: {
          addressPrefix: subnets.logicApps
          networkSecurityGroup: {
            id: workloadNsgs[5].id
          }
          routeTable: {
            id: egressRoutes.id
          }
          delegations: [
            {
              name: 'logicapps'
              properties: {
                serviceName: 'Microsoft.Web/serverFarms'
              }
            }
          ]
        }
      }
      {
        name: 'snet-private-endpoints'
        properties: {
          addressPrefix: subnets.privateEndpoints
          networkSecurityGroup: {
            id: workloadNsgs[6].id
          }
          privateEndpointNetworkPolicies: 'Enabled'
        }
      }
      {
        // Foundry Agent Service network injection (Standard setup). One dedicated subnet per Foundry account.
        name: 'snet-foundry-agents'
        properties: {
          addressPrefix: subnets.foundryAgents
          networkSecurityGroup: {
            id: workloadNsgs[7].id
          }
          routeTable: {
            id: egressRoutes.id
          }
          delegations: [
            {
              name: 'foundry-agents'
              properties: {
                serviceName: 'Microsoft.App/environments'
              }
            }
          ]
        }
      }
    ]
  }
}

resource hubToSpoke 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = {
  parent: hubVnet
  name: 'hub-to-spoke'
  properties: {
    remoteVirtualNetwork: {
      id: spokeVnet.id
    }
    allowVirtualNetworkAccess: true
    allowForwardedTraffic: true
  }
}

resource spokeToHub 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = {
  parent: spokeVnet
  name: 'spoke-to-hub'
  properties: {
    remoteVirtualNetwork: {
      id: hubVnet.id
    }
    allowVirtualNetworkAccess: true
    allowForwardedTraffic: true
  }
}

// ---------- Remote Container Apps VNet (only when containerAppsLocation differs) ----------

resource remoteNsg 'Microsoft.Network/networkSecurityGroups@2024-05-01' = if (remoteContainerApps) {
  name: 'nsg-treasury-containerapps-pov-${remoteRegionCode}'
  location: containerAppsLocation
  tags: tags
  properties: {
    securityRules: []
  }
}

// Same egress posture as the spoke: a default route to the hub firewall when it is deployed.
resource remoteEgressRoutes 'Microsoft.Network/routeTables@2024-05-01' = if (remoteContainerApps) {
  name: 'rt-treasury-egress-pov-${remoteRegionCode}'
  location: containerAppsLocation
  tags: tags
  properties: {
    disableBgpRoutePropagation: true
    routes: deployFirewall
      ? [
          {
            name: 'default-via-firewall'
            properties: {
              addressPrefix: '0.0.0.0/0'
              nextHopType: 'VirtualAppliance'
              nextHopIpAddress: firewall!.properties.ipConfigurations[0].properties.privateIPAddress
            }
          }
        ]
      : []
  }
}

resource remoteVnet 'Microsoft.Network/virtualNetworks@2024-05-01' = if (remoteContainerApps) {
  name: 'vnet-treasury-aca-pov-${remoteRegionCode}'
  location: containerAppsLocation
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [
        remoteContainerAppsAddressSpace
      ]
    }
    subnets: [
      {
        name: 'snet-container-apps'
        properties: {
          addressPrefix: remoteContainerAppsAddressSpace
          networkSecurityGroup: {
            id: remoteNsg.id
          }
          routeTable: {
            id: remoteEgressRoutes.id
          }
          delegations: [
            {
              name: 'aca'
              properties: {
                serviceName: 'Microsoft.App/environments'
              }
            }
          ]
        }
      }
    ]
  }
}

// Peered to the hub (egress) and directly to the spoke (private endpoints, APIM), because peering is not transitive.
var remotePeerTargets = [
  {
    name: 'hub'
    id: hubVnet.id
  }
  {
    name: 'spoke'
    id: spokeVnet.id
  }
]

@batchSize(1)
resource remoteToPeers 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = [
  for p in remotePeerTargets: if (remoteContainerApps) {
    parent: remoteVnet
    name: 'aca-to-${p.name}'
    properties: {
      remoteVirtualNetwork: {
        id: p.id
      }
      allowVirtualNetworkAccess: true
      allowForwardedTraffic: true
    }
  }
]

resource hubToRemote 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = if (remoteContainerApps) {
  parent: hubVnet
  name: 'hub-to-aca-${remoteRegionCode}'
  dependsOn: [
    hubToSpoke
  ]
  properties: {
    remoteVirtualNetwork: {
      id: remoteVnet.id
    }
    allowVirtualNetworkAccess: true
    allowForwardedTraffic: true
  }
}

resource spokeToRemote 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = if (remoteContainerApps) {
  parent: spokeVnet
  name: 'spoke-to-aca-${remoteRegionCode}'
  dependsOn: [
    spokeToHub
  ]
  properties: {
    remoteVirtualNetwork: {
      id: remoteVnet.id
    }
    allowVirtualNetworkAccess: true
    allowForwardedTraffic: true
  }
}

// ---------- Private DNS ----------

resource privateDnsZones 'Microsoft.Network/privateDnsZones@2024-06-01' = [
  for zoneName in privateDnsZoneNames: {
    name: zoneName
    location: 'global'
    tags: tags
  }
]

resource privateDnsLinks 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = [
  for (zoneName, i) in privateDnsZoneNames: {
    parent: privateDnsZones[i]
    name: 'link-spoke'
    location: 'global'
    tags: tags
    properties: {
      registrationEnabled: false
      virtualNetwork: {
        id: spokeVnet.id
      }
    }
  }
]

// Container Apps in the remote VNet resolve the same private endpoints.
resource remoteDnsLinks 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = [
  for (zoneName, i) in privateDnsZoneNames: if (remoteContainerApps) {
    parent: privateDnsZones[i]
    name: 'link-aca-${remoteRegionCode}'
    location: 'global'
    tags: tags
    properties: {
      registrationEnabled: false
      virtualNetwork: {
        id: remoteVnet.id
      }
    }
  }
]

output hubVnetId string = hubVnet.id
output spokeVnetId string = spokeVnet.id
output remoteContainerAppsVnetId string = remoteContainerApps ? remoteVnet.id : ''
output privateEndpointSubnetId string = '${spokeVnet.id}/subnets/snet-private-endpoints'
output containerAppsSubnetId string = remoteContainerApps
  ? '${remoteVnet.id}/subnets/snet-container-apps'
  : '${spokeVnet.id}/subnets/snet-container-apps'
output logicAppsSubnetId string = '${spokeVnet.id}/subnets/snet-logic-apps'
output apimAgentSubnetId string = '${spokeVnet.id}/subnets/snet-apim-agent'
output apimExecutionSubnetId string = '${spokeVnet.id}/subnets/snet-apim-execution'
output apimAgentDeveloperSubnetId string = '${spokeVnet.id}/subnets/snet-apim-agent-developer'
output apimExecutionDeveloperSubnetId string = '${spokeVnet.id}/subnets/snet-apim-execution-developer'
output foundryAgentSubnetId string = '${spokeVnet.id}/subnets/snet-foundry-agents'
output appGatewaySubnetId string = '${spokeVnet.id}/subnets/snet-appgw'
output firewallPrivateIp string = deployFirewall ? firewall!.properties.ipConfigurations[0].properties.privateIPAddress : ''
output privateDnsZoneIds object = toObject(
  range(0, length(privateDnsZoneNames)),
  i => privateDnsZoneNames[i],
  i => resourceId('Microsoft.Network/privateDnsZones', privateDnsZoneNames[i])
)
