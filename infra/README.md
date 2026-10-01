# Infrastructure

Bicep infrastructure as code for the PoV. Everything targets a single subscription in Sweden Central.

| File | Scope | Purpose |
|---|---|---|
| `resource-groups.bicep` | Subscription | Creates the eight `rg-treasury-*-pov-swc` resource groups with governance tags |
| `resource-groups.json` | Subscription | Compiled ARM template of the above |

Deploy (after selecting the subscription):

```powershell
az deployment sub create --location swedencentral --template-file infra\resource-groups.bicep --name treasury-resource-groups-pov
```

The Fabric capacity `fctreasurypovswc` (F2) was created in the portal in `rg-treasury-data-pov-swc`. Fabric workspaces and items are deployed by `scripts\deploy_fabric_medallion.py`, not Bicep.

Future modules (AI, control plane, integration, security, network, governance, observability) should go in `infra\modules\` and be composed from a `main.bicep`, with one `.bicepparam` file per environment.

Zone redundancy is the default ([ADR 0004](../docs/decisions/0004-zone-redundancy-and-optional-dr-region.md)). Some zone settings can only be set at creation and must be correct in the first deployment:

- the Container Apps environment (`zoneRedundant`, VNet-integrated);
- API Management Standard v2 zones;
- Application Gateway and Firewall `zones: ['1','2','3']`;
- Standard public IP zones.
