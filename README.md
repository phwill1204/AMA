# Agentic Treasury and Cash Forecasting on Azure

A reference implementation of an agentic group treasury platform on Microsoft Azure and Microsoft Fabric. AI agents forecast cash, propose intercompany funding and FX hedges, and monitor covenants, bank fees, guarantees and regulatory reporting. Deterministic services enforce policy, obtain treasurer approval, execute through the treasury management system (TMS) and banks, and reconcile every outcome.

> ⚠️ The data in this repository is **synthetic and fictional**. It must not be used for trading, reporting or financial decisions.

## Purpose

### The problem

The solution is built for a Swedish industrial group with **60 subsidiaries, 40 banks and 25 currencies** across Europe, the Middle East and Africa (MEA), and Asia. Its treasury operation is manual and fragmented:

- **No same-day view of group liquidity.** Balances and flows sit in dozens of ERPs, bank portals and spreadsheets, so the treasurer decides on data that is days old.
- **Inaccurate cash forecasts.** Subsidiary forecasts are compiled by hand, are inconsistent and are rarely reconciled against actuals.
- **Idle and trapped cash.** Without reliable visibility, some entities hold excess buffers while others borrow externally.
- **Costly, reactive FX hedging.** Exposures are aggregated late, leading to over- or under-hedging and poor execution pricing.
- **Missed obligations.** Covenant headroom, bank fee overcharges, expiring guarantees and EMIR derivative reporting are tracked manually.

### Target outcomes

| Outcome | How it is measured |
|---|---|
| Cash forecast accuracy **+30 points** | Weighted accuracy at 1, 4, 8 and 13 weeks against a frozen legacy baseline |
| Idle cash reduced by **hundreds of millions** | Average unrestricted cash above approved buffers |
| Hedging cost **down 15%** | All-in spread, slippage and over/under-hedge cost against a benchmark |
| **Same-day** group liquidity | Share of accounts and entities loaded and reconciled by the cut-off |
| **Safe autonomy** | Policy denials, approvals, overrides and duplicates prevented |

### Why agents, and why it is safe

Treasury is a good fit for agents. The work is continuous and data-heavy, and much of it is explaining exceptions and drafting well-evidenced proposals. It is also high-risk, because mistakes move real money. The core design principle is therefore:

> **Agents analyse evidence and propose actions. Deterministic services validate policy, auto-approve and execute what is within delegated limits, route anything above them to the Treasurer, and reconcile every outcome.**

See [ADR 0001](docs/decisions/0001-agents-propose-deterministic-services-execute.md).

## Architecture

```mermaid
flowchart LR
    S["ERP, banks, TMS, market data"] --> B["Fabric Bronze"]
    B --> SV["Silver - cleansed and quarantine"]
    SV --> R{"Reconciliation gate"}
    R -->|pass| ML["Fabric Cash Forecast ML<br/>monthly train / daily model reuse<br/>recursive 13-week backtest"]
    ML --> MA[("Versioned model artifact<br/>and model registry")]
    ML --> G["Gold data products<br/>lower / central / upper forecast"]
    G --> A["Foundry treasury agents"]
    G --> BI["Warehouse / Direct Lake / Power BI / portal"]
    K["Policy and regulation in AI Search"] --> A
    A -.->|"explains evidence; does not calculate forecast"| BI
    A --> P["Typed proposal"]
    P --> D["Deterministic policy engine"]
    D --> H{"Approval needed"}
    H -->|yes| T["Treasurer approval"]
    H -->|no| E["Execution gateway"]
    T --> E
    E --> X["TMS, bank, SWIFT"]
    D --> L[("Workflow ledger and audit")]
```

- Full architecture: [docs/treasury-agent-azure-architecture.md](docs/treasury-agent-azure-architecture.md)
- Trade-offs, technology choices and discounted alternatives: [docs/architecture-trade-offs.md](docs/architecture-trade-offs.md)
- Agent models, scaling constraints and PAYG vs PTU: [docs/agent-architecture.md](docs/agent-architecture.md)
- Production zone-resilience gaps, costs and backup design: [docs/production-zone-resilience-assessment.md](docs/production-zone-resilience-assessment.md)
- Diagrams: [docs/architecture/](docs/architecture/)
- Deployment plan and proof: [.azure/deployment-plan.md](.azure/deployment-plan.md)

### Architecture planes

| Plane | Responsibility | Azure services | Resource group |
|---|---|---|---|
| Data and insight | Ingest, reconcile, standardise, forecast and publish liquidity views | Microsoft Fabric (Data Factory, OneLake lakehouses, Warehouse, Data Science, Power BI) | `rg-treasury-data-*` |
| Agent intelligence | Interpret evidence, retrieve policy, draft proposals and reports | Microsoft Foundry, Azure AI Search | `rg-treasury-ai-*` |
| Deterministic control | Validate proposals, enforce policy, manage approvals, idempotency and state | Container Apps (workflow router), Azure SQL, Service Bus | `rg-treasury-control-*` |
| Integration and execution | Narrow, allowlisted interfaces to the TMS, banks, SWIFT and trade repositories | Separate agent-tool and execution API Management gateways | `rg-treasury-integration-*` |
| Security | Secrets, certificates, identities and images | Key Vault, managed identities, Container Registry | `rg-treasury-security-*` |
| Network | Private connectivity and controlled egress | Hub and spoke VNets, Azure Firewall, Application Gateway WAF, Private Link | `rg-treasury-network-*` |
| Governance | Data catalogue, classification and lineage | Microsoft Purview | `rg-treasury-governance-*` |
| Observability | Monitoring, tracing and alerting | Log Analytics, Application Insights, Azure Monitor | `rg-treasury-observability-*` |

### Agents

| Agent | Output | Autonomy | Deterministic guardrail |
|---|---|---|---|
| Cash Forecast | Forecast explanation, confidence and anomalies | Analysis only | Forecasts are produced and evaluated in Fabric; the agent cannot alter actuals |
| Intercompany Funding | Loan or sweep proposal | Within policy | Policy engine recalculates amount, tenor, entities, currency and limits |
| FX Hedging | Hedge proposal (instrument, notional, tenor, rationale) | Under policy thresholds | Policy engine recomputes exposure and coverage; the execution adapter enforces an allowlist and idempotency |
| Covenant and Fee | Covenant, fee and guarantee alerts with evidence | Alerts | Covenant formulas and contract comparisons are deterministic and versioned |
| Regulatory Reporting | Validated EMIR drafts and exceptions | Drafts | Schema validation and reconciliation must pass before submission |
| Treasury Supervisor | Coordinates the treasury cycle and escalates | No execution | The workflow router and the SQL ledger own the durable cycle and state transitions |

### Data platform

A Fabric medallion architecture turns source data into agent-ready data products:

| Layer | Contents |
|---|---|
| **Bronze** | Raw source payloads, as received, in date-stamped landing folders with lineage columns |
| **Silver** | Typed, de-duplicated canonical treasury model. Rows that fail data-quality rules are quarantined, not deleted |
| **Governance** | Reconciliation against group control totals. Gold publishes only if it passes ([ADR 0002](docs/decisions/0002-fabric-medallion-with-reconciliation-gate.md)) |
| **Gold** | Agent-ready products including daily liquidity, the governed 13-week Fabric ML cash forecast and backtest evidence, net FX exposure, hedge coverage, covenant headroom and fee variance. A warehouse exposes them as `treasury.*` views |

### How a treasury cycle works

1. Bank, ERP and TMS feeds land in Bronze on a regional schedule, then flow through Silver and the reconciliation gate into Gold.
2. The Treasury Supervisor starts the cycle. Each specialist agent reads the Gold products and the policy knowledge base.
3. The agents emit typed proposals with evidence references, a data watermark and a rationale.
4. The policy engine ignores any claim by the agent to be within policy and recalculates the limits itself. It rejects stale data and records everything in the workflow ledger.
5. Proposals within autonomous limits proceed. Anything above the thresholds goes to a treasurer, who approves the exact version.
6. The control plane sends the command through the execution gateway to the TMS or bank. The result is then reconciled back into the ledger and OneLake.

Full design: [docs/treasury-agent-azure-architecture.md](docs/treasury-agent-azure-architecture.md). Diagrams: [docs/architecture/](docs/architecture/).

## Repository structure

```text
.
├── .azure/                    Deployment plan and deployment evidence
├── .github/                   CI workflow and pull request template
├── data/
│   ├── synthetic_treasury/    Clean "golden" dataset: regional packages, Group_Wide control totals, regulatory classification, Compliance_Evidence
│   └── raw_landing/           Degraded regional extracts as they land in Bronze, plus the defect register
├── docs/
│   ├── architecture/          Architecture diagrams
│   ├── compliance/            Regulatory and accounting assessment
│   ├── decisions/              Architecture decision records (ADRs)
│   ├── runbooks/              Operational runbooks
│   └── treasury-agent-azure-architecture.md
├── fabric/                    Medallion notebooks, pipelines and warehouse SQL
├── infra/                     Bicep infrastructure as code
├── scripts/                   Data generators and the Fabric deployer
├── src/
│   ├── agents/                Agent instructions, shared regulatory guardrails, proposal schema
│   ├── control-plane/         Policy engine (incl. regulatory checks), workflow ledger and orchestration
│   └── integration/           API gateways and execution adapters
└── tests/                     Offline validation of data, Fabric and infrastructure artefacts
```

## Synthetic data

`data/synthetic_treasury/` contains a deterministic, linked dataset covering the full agent journey. It includes entities, banks, balances and transactions, AR/AP, cash forecasts and actuals, FX rates and exposures, policy, funding and hedge proposals, covenants, fees, guarantees, approvals, EMIR drafts and audit events. The `Compliance_Evidence` package adds LEIs, EMIR reporting responsibility and bank-report reconciliation, IFRS 9 designations, transfer-pricing, MAR, NIS2, GDPR and AI Act evidence, with scripted compliance scenarios.

- The Europe, MEA and Asia packages feed the medallion pipelines.
- **Group_Wide** provides the control totals for reconciliation.
- Each region's `demo_scenarios` table indexes scripted demo moments. Examples include data-quality failures, duplicate payables, approval-gated FX hedges, covenant exceptions and fee overcharges.

See [data/synthetic_treasury/README.md](data/synthetic_treasury/README.md).

Real source extracts are never that tidy. `data/raw_landing/` holds the same facts as they would actually arrive from regional ERPs, bank portals and spreadsheets. The files use regional delimiters, decimal commas, local date formats and time offsets, and contain inconsistent casing, placeholder nulls, re-extracted duplicates and a small set of unrecoverable records. Bronze stores these files as received. Silver cleanses them using [fabric/config/silver_cleansing_rules.json](fabric/config/silver_cleansing_rules.json), and offline tests prove that the cleansed output matches the golden dataset exactly. See [data/raw_landing/README.md](data/raw_landing/README.md).

## Setup

### Prerequisites

- An Azure subscription with Owner or Contributor and User Access Administrator rights
- A Microsoft Fabric capacity (F2 or larger) and Fabric admin permission to create workspaces
- Azure CLI with Bicep, and Python 3.11 or later
- Model quota in Microsoft Foundry for the chosen region

### Deploy

```powershell
pip install -r requirements.txt
az login
az account set --subscription <subscription-id>

# 1. Validate the repository offline
python -m unittest discover -s tests -v

# 2. Create the resource groups
az deployment sub create --location swedencentral --template-file infra\resource-groups.bicep --name treasury-resource-groups

# 3. Deploy the Fabric medallion architecture onto your capacity
python scripts\deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid>
python scripts\deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid> --verify-only
```

Then:

4. **Load data.** Run `python scripts\upload_raw_landing.py`. It lands the raw regional extracts in `lh_treasury_bronze/Files/landing/{region}/{yyyy-MM-dd}/` and the Group_Wide control files in `lh_treasury_governance/Files/reference/group_wide/`. It copies files only.
5. **Run the medallion.** Run `pl_treasury_medallion_orchestrator`, then run `python scripts\apply_gold_warehouse_views.py` to apply [fabric/sql/wh_treasury_gold_views.sql](fabric/sql/wh_treasury_gold_views.sql) to `wh_treasury_gold`, and `python scripts\deploy_fabric_semantic_layer.py` to publish the Direct Lake semantic model and report.
6. **Deploy the agent, control and integration layers.** See the READMEs in [src/agents](src/agents/README.md), [src/control-plane](src/control-plane/README.md) and [src/integration](src/integration/README.md).
7. **Operate.** Pause the Fabric capacity when idle; see [docs/runbooks/fabric-capacity-operations.md](docs/runbooks/fabric-capacity-operations.md).

Full Fabric details: [fabric/README.md](fabric/README.md).

## Known limitations

**By design**
- **Agents never execute.** Every action passes through the deterministic policy engine and, above the thresholds, a treasurer. This adds latency compared with a fully autonomous design.
- **Agent confidence is not a control.** It is shown as context only and never gates approval or execution.
- **Gold is only as current as its sources.** Group liquidity is same-day, not real-time. It depends on bank and ERP feed schedules, and a failed reconciliation deliberately blocks Gold.

**Data and forecasting**
- The repository ships with synthetic data only. Real ERP, TMS and bank formats need source-specific ingestion and mapping.
- Forecast accuracy depends on history. Entities with sparse or volatile cash flows fall back to simpler models, and the +30-point target requires an agreed baseline and backtesting before it can be claimed.
- The regulatory data classification is illustrative and is not legal or compliance advice. The [regulatory and accounting assessment](docs/compliance/regulatory-assessment.md) covers EMIR, MiFID II, DORA, NIS2, GDPR, Swedish accounting, IFRS 9 and the EU AI Act, and lists the gaps to close before pilot and production. [ADR 0005](docs/decisions/0005-regulatory-controls-by-design.md) records how agent guardrails and deterministic regulatory checks respond to them.

**Execution and integration**
- The execution adapters in this repository simulate the TMS, bank and SWIFT interfaces. Live execution requires bank onboarding, certificates and TMS integration testing.
- EMIR reports are drafted and validated. Submission to a trade repository is outside the scope of this repository.

**Platform**
- The reference deployment uses a single subscription in Sweden Central, zone-redundant across its three availability zones wherever the service supports it. Surviving the loss of the whole region needs the optional standby DR region ([ADR 0004](docs/decisions/0004-zone-redundancy-and-optional-dr-region.md)). Production requires separate dev, test and prod environments. Countries with data-residency restrictions may need regional landing zones.
- The Fabric layout uses one workspace per medallion layer. For larger estates, consider a single schema-enabled lakehouse per environment ([ADR 0003](docs/decisions/0003-fabric-workspace-layout.md)).
- An F2 capacity suits demonstration volumes only. Size the capacity to real data volumes and refresh frequency.
- The Fabric deployer authenticates with the signed-in user's Azure CLI token. Automated CI/CD should use a service principal or workload identity.

## Conventions

- Resource names follow `<type>-treasury-<workload>-<env>-<region>`, for example `rg-treasury-data-pov-swc`.
- Tags: `solution=treasury-agent`, `environment`, `dataClassification`, `owner`, `managedBy`.
- Design changes are recorded as ADRs in `docs/decisions/`.
- No secrets are stored in the repository. Use managed identities and Key Vault.
