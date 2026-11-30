# Getting started

## Validate offline

```powershell
python -m pip install -r requirements.txt -r src/services/requirements.txt
python -m unittest discover -s tests -v
```

Use Python 3.12 and Node.js 22 to match CI. No Azure credentials or Fabric capacity are required. The optional official-schema integration test needs the [ESMA schema package](../src/services/README.md#tests).

## Azure and Fabric prerequisites

- An Azure subscription with Owner or Contributor and User Access Administrator rights
- A Microsoft Fabric capacity (F2 or larger) and Fabric admin permission to create workspaces
- Azure CLI with Bicep
- Model quota in Microsoft Foundry for the chosen region

## Deploy

```powershell
az login
az account set --subscription <subscription-id>

# 1. Create the resource groups
az deployment sub create --location swedencentral --template-file infra\resource-groups.bicep --name treasury-resource-groups

# 2. Deploy the Fabric medallion architecture onto your capacity
python scripts\deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid>
python scripts\deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid> --verify-only
```

Then:

3. **Load data.** Run `python scripts\upload_raw_landing.py`. It lands the raw regional extracts in `lh_treasury_bronze/Files/landing/{region}/{yyyy-MM-dd}/` and the Group_Wide control files in `lh_treasury_governance/Files/reference/group_wide/`. It copies files only.
4. **Run the medallion.** Run `pl_treasury_medallion_orchestrator`, then `python scripts\apply_gold_warehouse_views.py` to apply [the Gold SQL views](../fabric/sql/wh_treasury_gold_views.sql) to `wh_treasury_gold`. The optional [PoV Power BI reporting setup](../fabric/README.md#report-only-workspace-for-business-users) is not part of the production design.
5. **Deploy the agent, control and integration layers.** Follow the [PoV infrastructure sequence](../infra/README.md), including the manual Entra and Fabric permissions.
6. **Operate.** Pause the Fabric capacity when idle; see [Fabric capacity operations](runbooks/fabric-capacity-operations.md).

Full Fabric details: [fabric/README.md](../fabric/README.md). The full deployment record is in [.azure/deployment-plan.md](../.azure/deployment-plan.md).

## Synthetic data

`data/synthetic_treasury/` is a deterministic, linked dataset covering the full agent journey: entities, banks, balances and transactions, AR/AP, forecasts and actuals, FX, policy, proposals, covenants, fees, guarantees, approvals, EMIR drafts and audit events. The `Compliance_Evidence` package adds LEIs, EMIR, IFRS 9, transfer-pricing, MAR, NIS2, GDPR and AI Act evidence.

- The Europe, MEA and Asia packages feed the medallion pipelines.
- **Group_Wide** provides the control totals for reconciliation.
- Each region's `demo_scenarios` table indexes scripted demo moments such as data-quality failures, duplicate payables, approval-gated hedges, covenant exceptions and fee overcharges.

See [data/synthetic_treasury/README.md](../data/synthetic_treasury/README.md).

`data/raw_landing/` holds the same facts as they would arrive from regional ERPs, bank portals and spreadsheets: regional delimiters, decimal commas, local date formats, inconsistent casing, placeholder nulls, re-extracted duplicates and a few unrecoverable records. Bronze stores them as received, Silver cleanses them using [silver_cleansing_rules.json](../fabric/config/silver_cleansing_rules.json), and offline tests prove the result matches the golden dataset. See [data/raw_landing/README.md](../data/raw_landing/README.md).

## Conventions

- Resource names follow `<type>-treasury-<workload>-<env>-<region>`, for example `rg-treasury-data-pov-swc`.
- Tags: `solution=treasury-agent`, `environment`, `dataClassification`, `owner`, `managedBy`.
- Design changes are recorded as ADRs in `docs/decisions/`.
- No secrets are stored in the repository. Use managed identities and Key Vault.
