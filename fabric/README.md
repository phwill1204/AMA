# Treasury Fabric medallion architecture (PoV)

All workspaces run on Fabric capacity **`fctreasurypovswc`** (F2, Sweden Central, ID `6cd78c58-bde0-4c24-a2a9-7aeeb98ea6e6`) in `rg-treasury-data-pov-swc`. Item IDs are in [`deployment-manifest.json`](deployment-manifest.json).

> **Status:** the structure is deployed, the synthetic data is loaded, and the medallion has run through to Gold (25/25 reconciliation checks passed). The `treasury.*` Warehouse views, the Direct Lake semantic model `sm_treasury_gold` and the report `rpt_treasury_control_tower` are published.

```mermaid
flowchart LR
  subgraph BZ["Treasury-Bronze-PoV"]
    L["Files/landing/Europe, MEA, Asia"] --> NB1["nb_bronze_ingest"]
    NB1 --> BT[("lh_treasury_bronze<br/>raw bronze Delta tables")]
  end
  subgraph SL["Treasury-Silver-PoV"]
    NB2["nb_silver_transform"] --> ST[("lh_treasury_silver<br/>silver tables and quarantine")]
  end
  subgraph GV["Treasury-Governance-PoV"]
    REF["Files/reference/group_wide"] --> NB4["nb_governance_reconciliation"]
    NB4 --> GT[("lh_treasury_governance<br/>dq_rule_results, recon_results, pipeline_run_audit")]
    ORCH["pl_treasury_medallion_orchestrator"]
  end
  subgraph AU["Treasury-Gold-PoV"]
    HIST["104 weeks of reconciled history"] --> ML["nb_cash_forecast_ml<br/>monthly train / daily model reuse<br/>recursive 13-week backtest"]
    ML --> MODEL[("Versioned model artifact<br/>and model registry")]
    ML --> GL[("lh_treasury_gold<br/>lower / central / upper forecast<br/>accuracy, drivers and agent-ready products")]
    NB3["nb_gold_products"] --> GL
    GL --> WH[("wh_treasury_gold<br/>treasury schema views")]
    WH --> DL["Direct Lake semantic model"]
    DL --> BI["Power BI and Treasurer portal"]
    WH --> AG["Cash Forecast Agent<br/>explanation and review only"]
  end
  BT --> NB2
  NB2 --> NB4
  NB4 -->|gate passed| HIST
  ML --> NB3
  NB2 -.->|DQ metrics| GT
```

## Layers

| Layer | Item | What happens |
|---|---|---|
| Bronze | `lh_treasury_bronze`, `nb_bronze_ingest`, `pl_bronze_ingest` | Each region's CSVs are loaded **as received**, as all-string, append-only `bronze_{table}` Delta tables with no trimming or typing. The delimiter and encoding come from the landing `manifest.json`. Each row gets `_source_region`, `_source_file`, `_load_date`, `_batch_id`, `_ingested_at_utc` and `_row_hash`. Row counts are checked against the manifest and logged in `bronze_ingestion_log`. |
| Silver | `lh_treasury_silver`, `nb_silver_transform`, `pl_silver_transform` | Reads the latest batch per region and applies the cleansing contract in [`config/silver_cleansing_rules.json`](config/silver_cleansing_rules.json), which the deployer injects into the notebook. The contract covers: collapsing whitespace, line breaks and null tokens; upper-casing IDs and currencies; mapping coded values and Y/N synonyms to canonical domains; normalising locale numbers (decimal comma, thousands separators, trailing-minus and parenthesised negatives, currency codes, scientific notation); parsing regional dates and timestamps (offsets converted to UTC); and applying the column contract. Re-extracted duplicates are removed (`EXACT_DUPLICATE_REMOVED`). Master data is published first, so orphan references fail `REFERENTIAL_INTEGRITY`. Hard failures go to `silver_quarantine`. Soft rules are flagged in the `dq_warnings` column. Rule metrics go to Governance `dq_rule_results`. |
| Governance | `lh_treasury_governance`, `nb_governance_reconciliation` | **Quality gate:** Silver rows plus quarantined rows must equal the Group_Wide control totals. When the reference CSVs are present, SEK amounts are also checked. Results go to `recon_results` and `pipeline_run_audit`. The run fails before Gold if any check fails. |
| Gold | `lh_treasury_gold`, `wh_treasury_gold`, `nb_cash_forecast_ml`, `nb_gold_products`, `pl_gold_publish` | Trains or reuses the approved cash model, scores the 13-week horizon, then publishes the remaining agent-ready products. Once data exists, the Warehouse serves them as `treasury.*` views ([`sql/wh_treasury_gold_views.sql`](sql/wh_treasury_gold_views.sql)). |

## Data-quality rules (tied to the demo scenarios)

| Rule | Type | Catches |
|---|---|---|
| `TYPE_CONVERSION`, `BUSINESS_KEY_PRESENT`, `BUSINESS_KEY_UNIQUE` | Quarantine | Contract violations (for example `#VALUE!`, `#REF!`, `2026-02-30`, a missing `transaction_id`) |
| `REFERENTIAL_INTEGRITY` | Quarantine | Orphan `entity_id` / `account_id` values (`ENT999`, `ACC999-9`) |
| `EXACT_DUPLICATE_REMOVED` | Info | Rows re-extracted with different formatting; removed rather than quarantined |
| `AP_POTENTIAL_DUPLICATE` | Quarantine | The three `-DUP` payables (SCN Duplicate payable) |
| `STALE_BANK_FEED` | Warning | Missing feeds on ACC043-1, ACC020-1 and ACC027-1 (SCN Missing bank feed) |
| `COVENANT_NOT_COMPLIANT`, `FEE_EXCEPTION`, `GUARANTEE_EXPIRING`, `OUTSIDE_POLICY`, `DISPUTED_RECEIVABLE`, `PO_MATCH_EXCEPTION`, `RATE_NOT_VALIDATED` | Warning | Covenant, fee, guarantee and funding exceptions |

## Gold data products

- **Dimensions:** `dim_entity` and `dim_bank`.
- **Liquidity:**
  - `fact_liquidity_daily`
  - `liquidity_position_entity`: cash, plus expected AR (excluding disputes), minus AP due within the horizon, compared with the minimum buffer, with a confidence flag when a feed is stale.
- **Forecasting:**
  - `fact_cash_forecast_13_week`: approved Fabric ML central, lower and upper estimates by location, category and week.
  - `fact_cash_forecast_accuracy` and `agg_forecast_model_accuracy`: recursive 13-week backtest evidence, with
    SEK-normalised WAPE, MAPE and bias for the legacy spreadsheet and Fabric ML.
  - `cash_forecast_model_registry` and `cash_forecast_model_driver`: active model artifact, training cutoff, performance
    and global feature importance. The registry also retains rejected candidates, common holdout dates, incumbent
    WAPE and the promotion reason; rejected candidates do not replace the active artifact or its feature drivers.

### Cash forecast model promotion

The notebook evaluates a candidate and the active model on the same **13 consecutive actual weeks strictly after
the active model's training cut-off**. Both predict recursively from information before that window; neither receives
actuals from within it. If 13 unseen weeks are not yet available (including for an older model trained on all history),
evaluation is deferred and the active model continues scoring. `force_retrain` does not bypass this holdout or the gate.

Promotion requires **strictly lower portfolio WAPE than the incumbent**, calculated as total absolute error in SEK
divided by total absolute actual flow in SEK, over identical entity/category/week coverage. Equal or worse candidates
are recorded as `Rejected`; the incumbent is retained and its latest evaluation is recorded. Without an incumbent,
the initial candidate must beat the legacy spreadsheet baseline; otherwise the notebook fails with no active model.
Missing/duplicate evidence, inconsistent actuals, invalid FX rates or non-finite scores fail closed, as does an unloadable
active artifact. The **30-percentage-point uplift over legacy is reported separately as a business target**, not a
per-promotion hurdle or a claimed customer outcome.

Only the evaluated artifact is activated: there is **no post-test refit on the holdout**. This leaves the training
cut-off behind the latest actuals, but keeps promotion evidence independent of training. The next evaluation is due
28 days after the active model's latest evaluation cut-off, not its training cut-off. The Gold registry retains model
decisions and scores; detailed accuracy tables represent the latest evaluation window. The portal headline uses the
active model's portfolio WAPE, identifies candidate status, and labels the weekly MAPE chart separately.

The synthetic spreadsheet history contains one-week-ahead forecasts, whereas ML is tested recursively across 13 weeks.
Its legacy uplift is therefore a PoV comparator, not a horizon-matched proof of Valeron's business target. Production
also needs frozen, horizon-matched legacy snapshots, model-risk approval, entity-level degradation limits and calibrated
uncertainty checks; this numerical gate alone does not implement those controls.
- **Risk:** `fx_hedge_coverage`, measured against the POL-FX-001/002 band, `fx_exposure_detail` (the individual exposures a hedge must cite), `lei_status` (entity and bank LEIs, embedded from the compliance evidence at deployment), `funding_eligibility` and `tp_benchmark` (intercompany funding constraints, embedded from the jurisdiction register and TP evidence), the pre-joined one-read products `funding_candidates` (borrowers, eligible lenders, pool status and arm's-length band) and `fx_hedge_candidates` (under-hedged exposures with the amount needed and LEI check), which cut agent round trips, and `counterparty_exposure`, measured against the bank limit and POL-CP-001.
- **Controls:** `covenant_headroom`, `bank_fee_exceptions`, `guarantee_expiry` and `emir_submission_status` (T+1).

Policy thresholds are read from `silver_treasury_policy` rather than hard-coded.
Counterparty utilisation is published only for positive bank limits. Missing, zero and negative limits are
flagged as `Invalid limit` and cannot provide capacity for an FX trade.

- **Funding guardrails:** `intercompany_facility` (limit, drawn, remaining headroom, facility status), `entity_financials` (equity, share capital, debt, EBITDA, interest, debt/equity) and `ap_payment_verification` (14-day payables verified, exceptions, duplicates, holds, spikes). With `funding_eligibility` (now carrying board authority), `tp_benchmark` and `fx_exposure_detail` they feed the deterministic `GR-*` rules ([ADR 0015](../docs/decisions/0015-deterministic-funding-guardrails.md)). Facility and statutory data are synthetic (`Compliance_Evidence`).

## Running it

1. `python scripts\upload_raw_landing.py` lands `data/raw_landing/{Europe|MEA|Asia}/{yyyy-MM-dd}/` (the degraded CSVs plus `manifest.json`) in `lh_treasury_bronze` → `Files/landing/{region}/{yyyy-MM-dd}/`. It also lands the Group_Wide `manifest.json` and the amount-check CSVs in `lh_treasury_governance` → `Files/reference/group_wide/`. **Do not** land Group_Wide in Bronze, because it would double-count. After verifying every file, it writes one `Files/landing/_control/upload_complete_<UTC>.json`, which fires the Activator `act_treasury_bronze_landing` ([activator/README.md](activator/README.md)).
2. `pl_treasury_medallion_orchestrator` in Treasury-Governance-PoV then runs automatically from the Activator. Regions are processed sequentially to suit F2. After reconciliation succeeds, `nb_cash_forecast_ml` scores 13 weeks using the active model and evaluates a candidate when at least 28 days of actuals have advanced since its last evaluation (or no active model exists), subject to the unseen holdout and promotion gate above; `nb_gold_products` then publishes the remaining products. To run it by hand, or to catch up after data landed while F2 was paused, use `python scripts\refresh_gold.py [--resume]`: it runs or joins the orchestrator, then verifies the Gold views. `upload_raw_landing.py --refresh` chains both steps. For each end-to-end test, `python scripts\land_daily_batch.py` generates a fresh dated batch (`Files/landing/{region}/{as_of}/`) and runs this whole flow. Bronze picks the latest load-date folder, Silver keeps the latest batch per region, and Gold's `as_of_date` becomes the new date.
3. `python scripts\apply_gold_warehouse_views.py` applies `sql/wh_treasury_gold_views.sql` to `wh_treasury_gold` and checks the row counts. Only needed when the view SQL changes (`refresh_gold.py --views`). New Gold rows appear in the existing views without it.
4. `python scripts\deploy_fabric_semantic_layer.py` deploys the Direct Lake semantic model `sm_treasury_gold` and the report `rpt_treasury_control_tower` (pages: Liquidity, FX and counterparty, Controls, Forecast accuracy).
5. `python scripts\deploy_fabric_reporting.py --viewer <upn> ...` publishes the report-only workspace that the portal embeds (see below).
6. Pause `fctreasurypovswc` when you are not demoing.

## Report-only workspace for business users

Portal users such as the Treasurer (Anna, `Treasury.Approver`) and read-only viewers (Erik, `Treasury.Viewer`) must see the control tower but must not query Gold. A Fabric workspace role applies to every item in the workspace, and a Direct Lake model reads Gold with each viewer's own identity. Giving those users Viewer on Treasury-Gold-PoV would therefore also give them SQL endpoint read access to every Gold table. So the portal embeds a copy in a separate workspace:

| Item | Detail |
|---|---|
| Workspace `Treasury-Reporting-PoV` | On `fctreasurypovswc`. Its only role assignment for users is Viewer to the Entra group `sg-treasury-report-viewers-pov` (Anna and Erik). |
| `sm_treasury_reporting` | An Import-mode copy of `sm_treasury_gold` with the same tables, relationships and measures. Viewers query the imported copy, never Gold. |
| `conn-treasury-gold-sql-reporting-pov` | A shareable cloud SQL connection to the `lh_treasury_gold` SQL endpoint, authenticated as the **workspace identity** of Treasury-Reporting-PoV. That identity, not any person, holds Viewer on Treasury-Gold-PoV. |
| `rpt_treasury_control_tower` | The same four-page report, bound to the import model. Its ID is `reporting.report.id` in `deployment-manifest.json`, and that ID is the portal's `powerBiReportId`. |

Licensing: F2 is below F64, so each report viewer needs Power BI Pro. In the PoV tenant, Anna and Erik have Microsoft 365 E5 with only the Power BI Pro plan (`BI_AZURE_P2`) enabled. On F64 or larger, users with only a free licence can view.

Refresh: Gold is a static synthetic snapshot, so the script runs one full refresh. In production, the Gold pipeline triggers a refresh of `sm_treasury_reporting` after each publish. Row-level security on the import model (for example by region) is the next tightening step.

## Redeploying

```powershell
python scripts\deploy_fabric_medallion.py --capacity-id 6cd78c58-bde0-4c24-a2a9-7aeeb98ea6e6   # idempotent: updates definitions
python scripts\deploy_fabric_medallion.py --capacity-id 6cd78c58-bde0-4c24-a2a9-7aeeb98ea6e6 --verify-only
```

Edit the sources in `notebooks/*.py` (cells are marked with `# %%`) and `pipelines/*.json`. The deployer injects the schema, business keys and item IDs, converts the notebooks to ipynb and binds each one to its default lakehouse.
