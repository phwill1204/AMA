# Scripts

Run all scripts from the repository root.

| Script | Purpose |
|---|---|
| `generate_treasury_synthetic_data.py` | Regenerates the deterministic synthetic dataset in `data\synthetic_treasury\` |
| `generate_compliance_evidence.py` | Derives the regulatory evidence package in `data\synthetic_treasury\Compliance_Evidence\` from `Group_Wide` (run after the dataset generator) |
| `generate_regulatory_classification.py` | Builds the regulatory data classification workbook |
| `generate_layered_architecture_diagram.py` | Generates the layered architecture diagram in `docs\architecture\` |
| `generate_pov_deployment_architecture.py` | Generates the single-subscription PoV deployment diagram |
| `upload_raw_landing.py` | Uploads the raw landing extracts and control files to OneLake; `--compliance-only` uploads just the Compliance_Evidence package to Bronze. After verification it writes one `Files/landing/_control/upload_complete_<UTC>.json`, which fires the Bronze landing Activator (`--no-trigger` skips it). `--refresh` then runs `refresh_gold.py` and joins the triggered run |
| `refresh_gold.py` | One-command Gold rebuild: checks F2 is Active (`--resume` resumes it), optionally redeploys code (`--redeploy`), runs or joins `pl_treasury_medallion_orchestrator`, and verifies the `treasury.*` views (`--views` reapplies them). Use it to catch up when data landed while F2 was paused |
| `land_daily_batch.py` | One command per end-to-end test: resumes F2, generates a fresh synthetic day (`--as-of`, default today; weekends roll back to Friday) into git-ignored `data/daily_batches/{as_of}/`, degrades it into raw regional extracts, then uploads them with `upload_raw_landing.py --batch-root ... --refresh` so Bronze → Silver → Gold rebuilds for the new date. `--dry-run` generates and previews the upload only. The generators also take `--as-of`/`--out` and `--source`/`--out` respectively; their defaults reproduce the committed 2026-09-18 baseline byte-for-byte |
| `export_activator.py` | Exports the UI-created Activator `act_treasury_bronze_landing` to `fabric\activator\` and records its ID in the deployment manifest |
| `deploy_fabric_medallion.py` | Idempotently deploys the Fabric workspaces, lakehouses, warehouse, notebooks and pipelines. Uses `--verify-only` to check without changing anything. Never moves data |
| `apply_gold_warehouse_views.py` | Refreshes the Gold SQL endpoint metadata, applies `fabric\sql\wh_treasury_gold_views.sql` to `wh_treasury_gold` and checks each view's row count against its Gold table. Use `--verify-only` to check without changing anything. Requires `mssql-python` |
| `deploy_fabric_semantic_layer.py` | Idempotently deploys the Direct Lake semantic model `sm_treasury_gold` and the four-page report `rpt_treasury_control_tower`, refreshes the model and checks that every measure returns a value |
| `deploy_fabric_reporting.py` | Publishes the report-only workspace `Treasury-Reporting-PoV`: an Import copy of the model refreshed through a workspace-identity cloud connection, the same report, and Viewer for `sg-treasury-report-viewers-pov` (members come from `--viewer`). Business users see the report without Gold access. |

```powershell
pip install -r requirements.txt
az login
python scripts\deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid> --verify-only
```
