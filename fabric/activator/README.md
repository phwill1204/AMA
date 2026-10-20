# Bronze landing trigger (Fabric Activator)

`act_treasury_bronze_landing` rebuilds Gold automatically when a new regional extract lands in Bronze. It lives in `Treasury-Governance-PoV`, next to the orchestrator it starts.

| Part | Setting |
|---|---|
| Source | OneLake events on `lh_treasury_bronze` (workspace `Treasury-Bronze-PoV`) |
| Event | `Microsoft.Fabric.OneLake.FileCreated` |
| Filter | Subject contains `/Files/landing/_control/` |
| Action | Run pipeline `pl_treasury_medallion_orchestrator` with default parameters |

## Why it watches a control file

An upload writes about 75 CSV and manifest files. Firing on each one would start 75 orchestrator runs. Instead, `scripts/upload_raw_landing.py` writes a single `Files/landing/_control/upload_complete_<UTC>.json` **after** every file is verified, so one upload starts one run. The Bronze notebook only reads `Files/landing/{Europe,MEA,Asia}`, so it ignores `_control`. With an empty `load_date`, the orchestrator takes the latest batch folder in each region. Bronze → Silver → the 25-check reconciliation gate → Gold then runs unchanged. The gate still blocks Gold if control totals disagree.

## Creating it (one-off, in the Fabric UI)

OneLake-event sources must be created through the Real-Time hub subscription flow. Fabric rejects hand-written source definitions, so this step is done in the UI and then exported.

1. Resume F2 first (see `.github/copilot-instructions.md`).
2. Open `Treasury-Governance-PoV` → `pl_treasury_medallion_orchestrator` → **Add trigger** (Home ribbon).
3. **Monitor / Source → Select events → OneLake events**:
   - Event types: tick only `Microsoft.Fabric.OneLake.FileCreated`.
   - Source: `Treasury-Bronze-PoV` → `lh_treasury_bronze` → folder `Files/landing/_control`. If folder selection is not offered, select the lakehouse and add the filter `subject` *string contains* `/Files/landing/_control/`.
4. **Action:** run `pl_treasury_medallion_orchestrator` (already selected), with no parameters.
5. **Save location:** workspace `Treasury-Governance-PoV`; new item `act_treasury_bronze_landing`. Create it, and confirm the rule is **Started**.
6. Export the definition into this folder and record its ID in `fabric/deployment-manifest.json`:

   ```powershell
   python scripts\export_activator.py
   ```

## Testing it

```powershell
python scripts\upload_raw_landing.py --compliance-only --refresh
```

The upload writes the control file. `--refresh` then runs `scripts/refresh_gold.py --join-window 180`, which waits up to 3 minutes for the Activator-started run and joins it (it reports the run's invoke type). If no run appears, it starts one itself.

## Limits (PoV)

- **Events are lost while F2 is paused.** Activator runs on the capacity. If data lands while it is paused, the trigger never fires. Run `python scripts\refresh_gold.py --resume` to catch up.
- Activator adds a small, continuous CU load while its rule is Started (event ingestion and evaluation). On F2, it is small next to a medallion run, and nothing runs while F2 is paused.
- The trigger runs the full orchestrator (about 30 minutes on F2, mostly Silver), not an incremental load. That suits a few uploads a week; a production design would move to incremental Silver/Gold merges.
