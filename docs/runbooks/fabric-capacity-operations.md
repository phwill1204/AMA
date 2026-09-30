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

## Verify the Fabric deployment

Resume the capacity first, then:

```powershell
python scripts\deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid> --verify-only
```

## First data load

See [fabric/README.md](../../fabric/README.md) for the upload paths, orchestrator run and warehouse view steps.
