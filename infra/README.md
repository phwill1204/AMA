# Infrastructure

Bicep infrastructure as code for the PoV. Everything targets a single subscription in Sweden Central.

| File | Scope | Purpose |
|---|---|---|
| `resource-groups.bicep` | Subscription | Creates the eight `rg-treasury-*-pov-swc` resource groups with governance tags |
| `resource-groups.json` | Subscription | Compiled ARM template of the above |
| `foundation.bicep` | Subscription | Foundation layer, deployed: observability with an Azure Monitor Private Link Scope (private ingestion; `monitorPublicQuery` defaults to `false`, PoV sets `true`), hub-and-spoke network with private DNS, seven workload identities and Key Vault (`modules\observability`, `monitor-private-link`, `network`, `identities`, `keyvault`). `deployFirewall` defaults to `false` because the PoV subscription blocks public IPs; production sets it to `true` (Firewall Premium) |
| `data-services.bicep` | Subscription | Data and integration services: runtime Storage (ZRS) and an immutable audit archive (GZRS), Azure SQL ledger (Entra-only, serverless, zone-redundant), Service Bus Premium with per-queue sender/receiver roles, AI Search, Container Registry Premium (public access disabled; `registryAllowedIpRanges` defaults to empty) and an internal zone-redundant Container Apps environment. All use private endpoints and need no public IP. Defaults are production; `searchReplicaCount` defaults to 3 |
| `ai-services.bicep` | Subscription | Foundry account and project (Entra-only, private endpoint) with four Data Zone Standard models (ADR 0006), and the Agent Service Standard setup with network injection into `snet-foundry-agents`, a zone-redundant Cosmos DB thread store, ZRS agent storage, AI Search connections and the capability host (ADR 0008; `modules\foundry`, `cosmos`, `storage`). `agentNetworkInjection` defaults to `true`; `false` is a recorded PoV fallback only |
| `fabric-capacity-pause-schedule.bicep` | Resource group (`rg-treasury-data-pov-swc`) | Consumption Logic App that pauses the F2 capacity at 23:00 UK time nightly; managed identity with Contributor on the capacity only |
| `apps.bicep` | Subscription | Task 4 apps. Deploys the `control-api`, `agent-runner` (internal), `policy-engine` (no ingress) and `portal` Container Apps, plus the manual job `caj-treasury-sql-migrator`, all from one `treasury-services` image. Also deploys two zone-redundant APIM Standard v2 gateways, each with a private endpoint and outbound VNet integration: the agent gateway (`/treasury` with Entra JWT validation; `/portal`) and the execution gateway (`/execution`: `POST /instructions` needs `Treasury.Execute`, `GET /instructions/{id}` needs `Treasury.Execute` or `Treasury.Confirmations.Read`; agent identities are denied). Task 5 adds the execution lane: `regulatory-validator`, `execution-adapter` and `reconciliation` (no ingress, Service Bus workers) and `bank-simulator` (VNet-only ingress, the execution gateway's backend in the PoV). Plus the portal, migrator and bank-simulator identities, AcrPull, Monitoring Metrics Publisher and container-scoped blob access. Defaults are production: 2 APIM units, public access disabled, 2 replicas |
| `workflows.bicep` | Subscription | Task 5 orchestration: Logic Apps Standard (`modules\logic-app.bicep`) on a WS1 plan in `snet-logic-apps`, with the user-assigned workflow identity, private runtime storage (blob/file/queue/table private endpoints) and a managed-identity Service Bus connection. Hosts `src\workflows`. Defaults are production: 3 instances, zone redundant, site public access disabled |

Deploy (after selecting the subscription):

```powershell
az deployment sub create --location swedencentral --template-file infra\resource-groups.bicep --name treasury-resource-groups-pov
```

The Fabric capacity `fctreasurypovswc` (F2) was created in the portal in `rg-treasury-data-pov-swc`. Fabric workspaces and items are deployed by `scripts\deploy_fabric_medallion.py`, not Bicep.

```powershell
az deployment sub create --location swedencentral --template-file infra\foundation.bicep --name treasury-foundation
```

The PoV deploys data services with one Search replica to stay within the demo budget. Production omits `searchReplicaCount=1`, which keeps the default of 3:

```powershell
az deployment sub create --location swedencentral --template-file infra\data-services.bicep --name treasury-data-services `
  --parameters sqlEntraAdminObjectId=<entra-object-id> sqlEntraAdminLogin=<upn-or-group> searchReplicaCount=1
```

```powershell
az deployment sub create --location swedencentral --template-file infra\ai-services.bicep --name treasury-ai-services
```

Network injection is fixed when the Foundry account is created. To tear down, purge the account before deleting the spoke VNet.

### Apps (task 4)

The registry has public access disabled, so images are built by the identity-based ACR task `build-treasury-services`. Its system-assigned identity has AcrPush, and the task uses the trusted-tasks bypass (`registryAllowTrustedTasks=true`). An ad-hoc `az acr build` is rejected by the registry firewall. The task was created once with a YAML step file that builds `services/Dockerfile` against the `src` context:

```powershell
az acr task run -r <acr> -n build-treasury-services -c src --set tag=<git-sha>
```

Then deploy the apps. The PoV values are recorded in section 6.5.1 of the deployment plan:

```powershell
az deployment sub create --location swedencentral --template-file infra\apps.bicep --name treasury-apps `
  --parameters imageTag=<git-sha> apiClientId=<api-app-id> executionApiClientId=<execution-app-id> spaClientId=<spa-app-id> `
               goldSqlServer=<warehouse-sql-endpoint> powerBiReportId=<reporting.report.id from fabric/deployment-manifest.json> apimPublisherEmail=<email> `
               executionApimPublicNetworkAccess=Enabled
# Second pass, after the private endpoints exist: repeat with executionApimPublicNetworkAccess=Disabled.
```

After the first deployment, re-run `scripts\setup_entra_apps.py` so the migrator identity joins the SQL admin group. Then start the schema migration with `az containerapp job start -g rg-treasury-control-pov-swc -n caj-treasury-sql-migrator`. The control-api identity also needs Viewer on the Gold Fabric workspace.

### Execution lane (task 5)

Re-run `scripts\setup_entra_apps.py` (adds the `Treasury.Execute` and `Treasury.Confirmations.Read` roles), redeploy `data-services.bicep` (bank-simulator container, workflow sender role), rebuild the image and redeploy `apps.bicep`, then run the migrator job again for `002_execution.sql`. The regulatory-validator identity also needs Viewer on the Gold Fabric workspace. Then deploy the workflows in two passes:

```powershell
az deployment sub create --location swedencentral --template-file infra\workflows.bicep --name treasury-workflows `
  --parameters planCapacity=1 zoneRedundant=false sitePublicNetworkAccess=Enabled
Compress-Archive -Path src\workflows\* -DestinationPath $env:TEMP\workflows.zip -Force
az logicapp deployment source config-zip -g rg-treasury-control-pov-swc -n <logic-app> --src $env:TEMP\workflows.zip
# Second pass: repeat the deployment with sitePublicNetworkAccess=Disabled.
```

The remaining modules (control plane, integration, governance) go in `infra\modules\`, with one `.bicepparam` file per environment.

Azure Firewall and Application Gateway are part of the production architecture but are not deployed in the PoV, because the PoV subscription blocks public IP creation. See section 6.5.1 of `.azure\deployment-plan.md`.

Every component runs in Sweden Central in production. `containerAppsLocation` (in `foundation.bicep` and `data-services.bicep`) defaults to `swedencentral`. The PoV sets it to `norwayeast` only while Sweden Central has no capacity for new Container Apps environments. That value adds a peered Norway East VNet and is recorded as a PoV deviation in section 6.5.1.

The PoV also sets `monitorPublicQuery=true` on `foundation.bicep`, because it has no ExpressRoute, VPN or Bastion path for operators. Monitoring ingestion stays private. This is recorded in section 6.5.1.

Zone redundancy is the default ([ADR 0004](../docs/decisions/0004-zone-redundancy-and-optional-dr-region.md)). Some zone settings can only be set at creation and must be correct in the first deployment:

- the Container Apps environment (`zoneRedundant`, VNet-integrated);
- API Management Standard v2 zones;
- Application Gateway and Firewall `zones: ['1','2','3']`;
- Standard public IP zones.
