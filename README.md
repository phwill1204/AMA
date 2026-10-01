# Agentic Treasury and Cash Forecasting on Azure

A proof of value (PoV) showing how AI agents on Microsoft Azure and Microsoft Fabric can run group treasury for a multinational: forecasting cash, moving funding between subsidiaries, hedging FX risk and monitoring covenants and fees. Every action stays inside policy, under human control and fully auditable.

> ⚠️ All data in this repository is **synthetic and fictional**. It must not be used for trading, reporting or financial decisions.

## The problem

The case study is a Swedish industrial group with **60 subsidiaries, 40 banks and 25 currencies** across Europe, the Middle East and Africa (MEA), and Asia. Treasury today is largely manual and fragmented:

- **No same-day view of group liquidity.** Balances and flows sit in dozens of ERPs, bank portals and spreadsheets, so the treasurer decides on data that is days old.
- **Inaccurate cash forecasts.** Subsidiary forecasts are compiled by hand, are inconsistent and are rarely reconciled against actuals.
- **Idle and trapped cash.** Without reliable visibility, entities hold excess buffers while others borrow externally.
- **Costly, reactive FX hedging.** Exposures are aggregated late, leading to over- or under-hedging and poor execution pricing.
- **Missed obligations.** Covenant headroom, bank fee overcharges, expiring guarantees and EMIR derivative reporting are tracked manually.

## Target outcomes

| Outcome | How it is measured |
|---|---|
| Cash forecast accuracy **+30 points** | Weighted accuracy at 1/4/8/13 weeks against a frozen legacy baseline |
| Idle cash reduced by **hundreds of millions** | Average unrestricted cash above approved buffers |
| Hedging cost **down 15%** | All-in spread, slippage and over/under-hedge cost against a benchmark |
| **Same-day** group liquidity | Share of accounts and entities loaded and reconciled by the cut-off |
| **Safe autonomy** | Policy denials, approvals, overrides and duplicates prevented |

## Why an agentic approach, and why it is safe

Treasury is a good fit for agents. The work is continuous and data-heavy, and much of it is explaining exceptions and drafting well-evidenced proposals. It is also high-risk, because mistakes move real money. The core design principle is therefore:

> **Agents analyse evidence and propose actions. Deterministic services validate policy, obtain approval, execute and reconcile.**

| Agent | What it does | Autonomy |
|---|---|---|
| Cash Forecast | Explains forecasts, confidence and anomalies | Analysis only |
| Intercompany Funding | Proposes loans and sweeps between entities | Within policy |
| FX Hedging | Proposes hedges against net exposure | Under policy thresholds |
| Covenant and Fee | Flags covenant breaches, fee overcharges and expiring guarantees | Alerts |
| Regulatory Reporting | Drafts and validates EMIR reports | Drafts |
| Treasury Supervisor | Coordinates the treasury cycle and escalates | No execution |

A policy engine recalculates every proposal independently. Anything above policy thresholds goes to a treasurer for approval. Only the control plane can reach the treasury management system (TMS) or the banks. See [ADR 0001](docs/decisions/0001-agents-propose-deterministic-services-execute.md).

## Architecture

```mermaid
flowchart LR
    S[ERP / banks / TMS / market data] --> B[Fabric Bronze]
    B --> SV[Silver: cleansed + quarantine]
    SV --> R{Reconciliation gate}
    R -- pass --> G[Gold data products]
    G --> A[Foundry treasury agents]
    K[Policy and regulation in AI Search] --> A
    A --> P[Typed proposal]
    P --> D[Deterministic policy engine]
    D --> H{Approval needed?}
    H -- yes --> T[Treasurer approval]
    H -- no --> E[Execution gateway]
    T --> E
    E --> X[TMS / bank / SWIFT]
    D --> L[(Workflow ledger + audit)]
```

- Full architecture: [docs/treasury-agent-azure-architecture.md](docs/treasury-agent-azure-architecture.md)
- Trade-offs, technology choices and discounted alternatives: [docs/architecture-trade-offs.md](docs/architecture-trade-offs.md)
- Diagrams: [docs/architecture/](docs/architecture/)
- Deployment plan and proof: [.azure/deployment-plan.md](.azure/deployment-plan.md)

## What is built so far

| Component | Status |
|---|---|
| Synthetic dataset (Group_Wide, Europe, MEA, Asia) and regulatory classification | ✅ Complete |
| Architecture document and diagrams | ✅ Complete |
| Eight resource groups in Sweden Central (single subscription) | ✅ Deployed |
| Fabric F2 capacity `fctreasurypovswc` | ✅ Created |
| Fabric medallion structure: 4 workspaces, lakehouses, Gold warehouse, notebooks and pipelines | ✅ Deployed, no data loaded yet |
| First data load and Gold warehouse views | ⏳ Next |
| Foundry agents, AI Search knowledge store | ⏳ Planned |
| Control plane (policy engine, SQL ledger, approvals) and execution gateway | ⏳ Planned |

## Synthetic data

`data/synthetic_treasury/` contains a deterministic, linked dataset covering the full agent journey: entities, banks, balances and transactions, AR/AP, cash forecasts and actuals, FX rates and exposures, policy, funding and hedge proposals, covenants, fees, guarantees, approvals, EMIR drafts and audit events.

- The regional packages feed the medallion pipelines.
- **Group_Wide** is the control total used for reconciliation.
- Each region's `demo_scenarios` table indexes scripted demo moments. Examples include data-quality failures, duplicate payables, approval-gated FX hedges, covenant exceptions and fee overcharges.

See [data/synthetic_treasury/README.md](data/synthetic_treasury/README.md).

## Repository structure

```text
.
├── .azure/                    Deployment plan, validation and deployment proof
├── .github/                   CI workflow and pull request template
├── data/synthetic_treasury/   Synthetic dataset (CSV, Excel, manifests)
├── docs/
│   ├── architecture/          Architecture diagrams (Excalidraw / SVG)
│   ├── decisions/             Architecture decision records (ADRs)
│   ├── runbooks/              Operational runbooks
│   └── treasury-agent-azure-architecture.md
├── fabric/                    Medallion notebooks, pipelines, warehouse SQL, deployment manifest
├── infra/                     Bicep infrastructure as code
├── scripts/                   Data generators, diagram generators, Fabric deployer
├── src/
│   ├── agents/                Foundry agent definitions (planned)
│   ├── control-plane/         Policy engine, workflow ledger, orchestration (planned)
│   └── integration/           API gateways and execution adapters (planned)
└── tests/                     Offline validation of data, Fabric and infra artefacts
```

## Getting started

Prerequisites: Python 3.11+, Azure CLI with Bicep, and access to the target subscription and a Fabric capacity.

```powershell
pip install -r requirements.txt

# Validate everything offline
python -m unittest discover -s tests -v

# Regenerate the synthetic data (optional; output is deterministic)
python scripts\generate_treasury_synthetic_data.py

# Deploy the resource groups
az login
az deployment sub create --location swedencentral --template-file infra\resource-groups.bicep --name treasury-resource-groups-pov

# Deploy or verify the Fabric medallion structure (no data is moved)
python scripts\deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid>
python scripts\deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid> --verify-only
```

Next, load data and run the pipelines using [fabric/README.md](fabric/README.md). Pause the capacity when idle; see [docs/runbooks/fabric-capacity-operations.md](docs/runbooks/fabric-capacity-operations.md).

## Conventions

- Resource names follow `<type>-treasury-<workload>-<env>-<region>`, for example `rg-treasury-data-pov-swc`.
- Tags: `solution=treasury-agent`, `environment=pov`, `dataClassification=synthetic`, `owner`, `managedBy`.
- Design changes are recorded as ADRs in `docs/decisions/`.
- No secrets in the repository. Use managed identities and Key Vault.
