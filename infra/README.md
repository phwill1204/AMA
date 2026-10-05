# Infrastructure

Bicep infrastructure as code for the PoV. Everything targets a single subscription in Sweden Central.

| File | Scope | Purpose |
|---|---|---|
| `resource-groups.bicep` | Subscription | Creates the eight `rg-treasury-*-pov-swc` resource groups with governance tags |
| `resource-groups.json` | Subscription | Compiled ARM template of the above |
| `foundation.bicep` | Subscription | Foundation layer, deployed: observability, hub-and-spoke network with private DNS, seven workload identities and Key Vault (`modules\observability`, `network`, `identities`, `keyvault`). `deployFirewall` defaults to `false` because the PoV subscription blocks public IPs; production sets it to `true` (Firewall Premium) |
| `fabric-capacity-pause-schedule.bicep` | Resource group (`rg-treasury-data-pov-swc`) | Consumption Logic App that pauses the F2 capacity at 23:00 UK time nightly; managed identity with Contributor on the capacity only |

Deploy (after selecting the subscription):

```powershell
az deployment sub create --location swedencentral --template-file infra\resource-groups.bicep --name treasury-resource-groups-pov
```

The Fabric capacity `fctreasurypovswc` (F2) was created in the portal in `rg-treasury-data-pov-swc`. Fabric workspaces and items are deployed by `scripts\deploy_fabric_medallion.py`, not Bicep.

```powershell
az deployment sub create --location swedencentral --template-file infra\foundation.bicep --name treasury-foundation
```

The remaining modules (data and integration services, AI, control plane, integration, governance) go in `infra\modules\`, with one `.bicepparam` file per environment.

Azure Firewall and Application Gateway are part of the production architecture but are not deployed in the PoV, because the PoV subscription blocks public IP creation. See section 6.5.1 of `.azure\deployment-plan.md`.

Zone redundancy is the default ([ADR 0004](../docs/decisions/0004-zone-redundancy-and-optional-dr-region.md)). Some zone settings can only be set at creation and must be correct in the first deployment:

- the Container Apps environment (`zoneRedundant`, VNet-integrated);
- API Management Standard v2 zones;
- Application Gateway and Firewall `zones: ['1','2','3']`;
- Standard public IP zones.
