# Infrastructure

Bicep infrastructure as code for the single-subscription PoV. Core services target Sweden Central; the deployed Container Apps environment is in Norway East.

These are not production-ready templates. `deployFirewall=true` provisions Firewall Basic, the default app scale is two replicas, and the simulator is included. The [production design](../docs/architecture/README.md#component-alignment-and-deliberate-differences) requires Firewall Standard, WAF, three minimum replicas across the eight application roles, no simulator, and additional identity, monitoring and release controls.

| File | Scope | Purpose |
|---|---|---|
| `resource-groups.bicep` | Subscription | Creates the eight `rg-treasury-*-pov-swc` resource groups with governance tags |
| `resource-groups.json` | Subscription | Compiled ARM template of the above |
| `foundation.bicep` | Subscription | Observability with private ingestion through Azure Monitor Private Link Scope, hub-and-spoke networking, private DNS, workload identities and Key Vault. The PoV uses `monitorPublicQuery=true`, `observabilityRetentionInDays=30` and `deployFirewall=false`. |
| `data-services.bicep` | Subscription | Data and integration services: runtime Storage (ZRS) and an immutable audit archive (GZRS), Azure SQL ledger (Entra-only, serverless, zone-redundant), Service Bus Premium with per-queue sender/receiver roles, optional AI Search, Container Registry Premium and an internal zone-redundant Container Apps environment. Production defaults to Search enabled; the Container Apps runner PoV passes `deploySearch=false`. Runtime Storage and ACR retain metrics but omit verbose resource logs; immutable audit Storage keeps full logs. |
| `ai-services.bicep` | Subscription | Foundry account and project (Entra-only, private endpoint) with four Data Zone Standard models (ADR 0006), and an optional Agent Service Standard capability-host setup with Cosmos DB, ZRS agent storage and AI Search (ADR 0008). Production enables all components. The current PoV preserves `agentNetworkInjection=true`, which is fixed on the live account, but passes `deployAgentCapabilityHost=false deploySearch=false` and uses the Container Apps runner. |
| `fabric-capacity-pause-schedule.bicep` | Resource group (`rg-treasury-data-pov-swc`) | Consumption Logic App that pauses the F2 capacity at 18:00 UK time daily; managed identity with Contributor on the capacity only |
| `apps.bicep` | Subscription | Deploys the portal and treasury services plus two isolated APIM gateways. Production defaults to zone-redundant Standard v2 with private endpoints. The PoV passes `apimSkuName=Developer` and replacement names; dedicated non-delegated subnets provide classic VNet injection, and a linked private `azure-api.net` zone resolves each gateway hostname to its private VIP because Azure does not allow Private Link on VNet-injected classic APIM. Entra policies, rate limits and the agent/execution trust boundary remain. |
| `workflows.bicep` (retired) | — | Removed. Task 5 orchestration now runs as the `ca-treasury-workflow-router` Container App in `apps.bicep`, because Logic Apps Standard needs shared-key host storage, which the tenant forbids |

Deploy (after selecting the subscription):

```powershell
az deployment sub create --location swedencentral --template-file infra\resource-groups.bicep --name treasury-resource-groups-pov
```

The Fabric capacity `fctreasurypovswc` (F2) was created in the portal in `rg-treasury-data-pov-swc`. Fabric workspaces and items are deployed by `scripts\deploy_fabric_medallion.py`, not Bicep.

```powershell
az deployment sub create --location swedencentral --template-file infra\foundation.bicep --name treasury-foundation `
  --parameters observabilityRetentionInDays=30 monitorPublicQuery=true containerAppsLocation=norwayeast
```

The current PoV omits unused AI Search:

```powershell
az deployment sub create --location swedencentral --template-file infra\data-services.bicep --name treasury-data-services `
  --parameters sqlEntraAdminObjectId=<entra-object-id> sqlEntraAdminLogin=<upn-or-group> deploySearch=false containerAppsLocation=norwayeast
```

```powershell
az deployment sub create --location swedencentral --template-file infra\ai-services.bicep --name treasury-ai-services `
  --parameters agentNetworkInjection=true deployAgentCapabilityHost=false deploySearch=false
```

Network injection is fixed when the Foundry account is created. To tear down, purge the account before deleting the spoke VNet.

### Apps (task 4)

Keep all nine apps on one `treasury-services` image tag. For a new release on the existing PoV, use `scripts\deploy_image.ps1` only after approval: it temporarily opens the private registry for the build and restores access restrictions afterwards. For initial provisioning, have the image available in ACR before deploying the apps. Use the same `imageTag` in Bicep.

Then deploy the apps. The PoV values are recorded in section 6.5.1 of the deployment plan:

```powershell
az deployment sub create --location swedencentral --template-file infra\apps.bicep --name treasury-apps `
  --parameters imageTag=<git-sha> apiClientId=<api-app-id> executionApiClientId=<execution-app-id> spaClientId=<spa-app-id> `
               goldSqlServer=<warehouse-sql-endpoint> powerBiReportId=<reporting.report.id from fabric/deployment-manifest.json> apimPublisherEmail=<email> `
               apimSkuName=Developer apimCapacity=1 apimZoneRedundant=false `
               agentApimName=apim-treasury-agent-dev-pov-swc executionApimName=apim-treasury-execution-dev-pov-swc `
               containerAppsLocation=norwayeast minReplicas=1 treasuryProfile=pov maxDataAgeHours=0 requireDistinctApprover=false `
               executionApimPublicNetworkAccess=Enabled
# Second pass, after the private endpoints exist: repeat with executionApimPublicNetworkAccess=Disabled.
```

After the first deployment, re-run `scripts\setup_entra_apps.py` so the migrator identity joins the SQL admin group. Then start the schema migration with `az containerapp job start -g rg-treasury-control-pov-swc -n caj-treasury-sql-migrator`. The control-api identity also needs Viewer on the Gold Fabric workspace.

### Execution lane (task 5)

Re-run `scripts\setup_entra_apps.py` (adds the `Treasury.Execute` and `Treasury.Confirmations.Read` roles), redeploy `data-services.bicep` (bank-simulator container, workflow sender role), rebuild the image and redeploy `apps.bicep`, then run the migrator job again for `002_execution.sql`. The regulatory-validator identity also needs Viewer on the Gold Fabric workspace.

`apps.bicep` also deploys `ca-treasury-workflow-router`, which routes approval → pre-execution check → execution and schedules reconciliation re-checks. It replaces the earlier Logic Apps Standard design: the Logic Apps runtime needs shared-key access to its host storage account, and the tenant enforces `allowSharedKeyAccess=false`. The router uses only the workflow managed identity on Service Bus, so there is no storage account, no keys and no WS1 plan. `snet-logic-apps` is kept but unused.

The remaining modules (control plane, integration, governance) go in `infra\modules\`, with one `.bicepparam` file per environment.

Azure Firewall and Application Gateway are part of the production architecture but are not deployed in the PoV, because the PoV subscription blocks public IP creation. See section 6.5.1 of `.azure\deployment-plan.md`.

Every component runs in Sweden Central in production. `containerAppsLocation` (in `foundation.bicep` and `data-services.bicep`) defaults to `swedencentral`. The PoV sets it to `norwayeast` only while Sweden Central has no capacity for new Container Apps environments. That value adds a peered Norway East VNet and is recorded as a PoV deviation in section 6.5.1.

The PoV also sets `monitorPublicQuery=true` on `foundation.bicep`, because it has no ExpressRoute, VPN or Bastion path for operators. Monitoring ingestion stays private. This is recorded in section 6.5.1.

Zone redundancy is the default ([ADR 0004](../docs/decisions/0004-zone-redundancy-and-optional-dr-region.md)). Some zone settings can only be set at creation and must be correct in the first deployment:

- the Container Apps environment (`zoneRedundant`, VNet-integrated);
- API Management Standard v2 zones;
- Application Gateway and Firewall `zones: ['1','2','3']`;
- Standard public IP zones.
