# Scripts

Run all scripts from the repository root.

| Script | Purpose |
|---|---|
| `generate_treasury_synthetic_data.py` | Regenerates the deterministic synthetic dataset in `data\synthetic_treasury\` |
| `generate_compliance_evidence.py` | Derives the regulatory evidence package in `data\synthetic_treasury\Compliance_Evidence\` from `Group_Wide` (run after the dataset generator) |
| `generate_regulatory_classification.py` | Builds the regulatory data classification workbook |
| `generate_layered_architecture_diagram.py` | Generates the layered architecture diagram in `docs\architecture\` |
| `generate_pov_deployment_architecture.py` | Generates the single-subscription PoV deployment diagram |
| `upload_raw_landing.py` | Uploads the raw landing extracts and control files to OneLake; `--compliance-only` uploads just the Compliance_Evidence package to Bronze. Never runs pipelines |
| `deploy_fabric_medallion.py` | Idempotently deploys the Fabric workspaces, lakehouses, warehouse, notebooks and pipelines. Uses `--verify-only` to check without changing anything. Never moves data |

```powershell
pip install -r requirements.txt
az login
python scripts\deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid> --verify-only
```
