# Runbook: Fabric capacity operations

The PoV runs on the F2 capacity `fctreasurypovswc` in `rg-treasury-data-pov-swc`. It is billed while running, so pause it when idle.

## Pause and resume

```powershell
az resource invoke-action --action suspend --resource-group rg-treasury-data-pov-swc --resource-type Microsoft.Fabric/capacities --name fctreasurypovswc
az resource invoke-action --action resume  --resource-group rg-treasury-data-pov-swc --resource-type Microsoft.Fabric/capacities --name fctreasurypovswc
```

Check the state:

```powershell
az resource show --resource-group rg-treasury-data-pov-swc --resource-type Microsoft.Fabric/capacities --name fctreasurypovswc --query properties.state -o tsv
```

While paused, workspaces and OneLake data remain, but notebooks, pipelines, SQL endpoints and reports cannot run.

## Nightly auto-pause

The Logic App `logic-treasury-fabricpause-pov-swc` (in `rg-treasury-data-pov-swc`) runs every day at **23:00 UK time** (`GMT Standard Time`, so it follows BST). It reads the capacity state and calls `suspend` only if the capacity is `Active`. It uses a system-assigned managed identity that has Contributor on the capacity only. It never resumes the capacity.

Deploy or update it with:

```powershell
az deployment group create -g rg-treasury-data-pov-swc --template-file infra\fabric-capacity-pause-schedule.bicep --name fabric-pause-schedule
```

To skip one night, disable the Logic App; re-enable it afterwards:

```powershell
az resource update -g rg-treasury-data-pov-swc -n logic-treasury-fabricpause-pov-swc --resource-type Microsoft.Logic/workflows --set properties.state=Disabled
```

Run history is in the portal under the Logic App's **Runs history**.

## Verify the Fabric deployment

Resume the capacity first, then:

```powershell
python scripts\deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid> --verify-only
```

## First data load

See [fabric/README.md](../../fabric/README.md) for the upload paths, orchestrator run and warehouse view steps.
