# Agentic Treasury and Cash Forecasting on Azure

AI agents forecast cash, propose intercompany funding and FX hedges, and watch covenants, fees and regulatory reporting for a group treasury. Deterministic services check every proposal against policy, a named treasurer approves anything above delegated limits, and every outcome is reconciled and audited. Built on Microsoft Azure and Microsoft Fabric.

> ⚠️ All data in this repository is **synthetic and fictional**. Do not use it for trading, reporting or financial decisions.

## The business problem

The scenario is a Swedish industrial group with **60 subsidiaries, 40 banks and 25 currencies** across Europe, the Middle East and Africa, and Asia. Treasury is manual and fragmented:

| Pain today | Consequence |
|---|---|
| No same-day view of group liquidity | The treasurer decides on data that is days old |
| Hand-compiled, unreconciled cash forecasts | Poor forecast accuracy |
| Excess cash in some entities while others borrow | Idle and trapped cash |
| FX exposures aggregated late | Over- or under-hedging and poor pricing |
| Covenants, bank fees, guarantees and EMIR reporting tracked by hand | Missed obligations |

## How the solution solves it

Agents do the continuous, data-heavy analysis. Rules and people make the decisions.

```mermaid
flowchart LR
    D["Trusted data<br/>Fabric medallion,<br/>reconciled daily"] --> A["AI agents<br/>analyse and propose"]
    A --> P["Policy engine<br/>checks against the rules"]
    P -->|fail| X["Blocked"]
    P -->|pass| T["Treasurer approves<br/>(or auto-approved<br/>inside set limits)"]
    T --> E["Execution to TMS and bank,<br/>then reconciliation"]
```

| Problem | How it is addressed |
|---|---|
| No same-day view | Bank, ERP and TMS feeds flow through a Fabric Bronze, Silver and Gold pipeline. Gold only publishes if it reconciles to group control totals |
| Inaccurate forecasts | A governed 13-week ML forecast in Fabric, backtested against actuals. Agents explain it and never calculate it |
| Idle cash and hedging | Agents propose funding and hedges from the unified data. The policy engine recomputes the limits itself |
| Missed obligations | Covenant, fee, guarantee and EMIR checks are deterministic and versioned. Agents add the evidence and explanation |
| Risk of AI moving money | **Agents propose and never execute.** Policy checks are code, approvals are by named people, and everything is logged |

Target outcomes (against a frozen baseline): forecast accuracy **+30 points**, hedging cost **-15%**, idle cash down by hundreds of millions, and a **same-day** group liquidity view. See [ADR 0001](docs/decisions/0001-agents-propose-deterministic-services-execute.md) for the core principle.

## Architecture at a glance

| Layer | What it does | Main Azure services |
|---|---|---|
| Data | Ingest, reconcile, forecast, publish | Microsoft Fabric |
| Agents | Analyse evidence, draft proposals | Microsoft Foundry, Azure AI Search |
| Control | Policy, approvals, state, audit | Container Apps, Azure SQL, Service Bus, API Management |
| Execution | Narrow, allow-listed bank and TMS access | API Management, execution adapters |
| Security and network | Identity, secrets, private connectivity | Entra ID, Key Vault, Private Link, Firewall |

Start with the [architecture diagrams](docs/architecture/README.md) and [reference design](docs/architecture/treasury-agent-azure-architecture.md).

## Documentation

See the [documentation index](docs/README.md) for the full reading guide.

| If you want to know | Read |
|---|---|
| Why these technologies, and what was rejected | [Architecture trade-offs](docs/architecture/architecture-trade-offs.md) |
| How the agents are sized and billed | [Agent models and scaling](docs/agents/models-and-scaling.md) |
| What each agent is for, with a flow diagram each | [Agent guides](docs/agents/README.md) |
| What production costs | [Production cost forecast](docs/production/production-cost-forecast.md) |
| How resilient it is | [Zone-resilience assessment](docs/production/production-zone-resilience-assessment.md) |
| Decisions and their reasons | [ADRs](docs/decisions/) |
| Regulatory position (EMIR, DORA, NIS2, GDPR, AI Act) | [Regulatory assessment](docs/compliance/regulatory-assessment.md) |
| What the solution does not do | [Known limitations](docs/known-limitations.md) |
| Agents, data platform and treasury cycle in detail | [Solution overview](docs/solution-overview.md) |

## Quick start

Prerequisites: an Azure subscription, a Fabric capacity (F2 or larger), Azure CLI with Bicep, and Python 3.11 or later.

```powershell
pip install -r requirements.txt
python -m unittest discover -s tests -q    # offline validation, no Azure needed
```

Deployment, data loading and synthetic data details are in [docs/getting-started.md](docs/getting-started.md).

## Repository layout

| Path | Contents |
|---|---|
| [`docs/`](docs/README.md) | Architecture, ADRs, runbooks, compliance and cost |
| `src/` | Agents, control plane and integration code |
| `fabric/` | Medallion notebooks, pipelines and warehouse SQL |
| `infra/` | Bicep infrastructure as code |
| `data/` | Synthetic datasets and raw landing extracts |
| `scripts/` | Data generators and deployers |
| `tests/` | Offline validation |

## Contributing

Record design changes as ADRs in `docs/decisions/`. Never commit secrets. Naming and tagging conventions are in [docs/getting-started.md](docs/getting-started.md#conventions).
