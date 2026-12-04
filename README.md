![Treasury Pulse logo with a red heartbeat line](docs/assets/treasury-pulse-banner.png)

# Agentic Treasury and Cash Forecasting on Azure

Treasury Pulse is a group treasury proof of value built on Microsoft Azure and Microsoft Fabric. Fabric calculates the cash forecast; agents explain it, propose intercompany funding and FX hedges, and watch covenants, fees and regulatory reporting. Independent services check proposals against policy, enforce approval and execution rules, and reconcile simulated bank outcomes.

> ⚠️ All data in this repository is **synthetic and fictional**. Do not use it for trading, reporting or financial decisions.

**Reviewing the submission?** Start with the [reviewer guide and evidence index](docs/reviewer-guide.md) for what is implemented, what is simulated, and how to verify the controls.

## The business problem

The scenario is a Swedish industrial group with **60 subsidiaries, 40 banks and 25 currencies** across Europe, the Middle East and Africa, and Asia. Treasury is manual and fragmented:

| Pain today | Consequence |
|---|---|
| No same-day view of group liquidity | The treasurer decides on data that is days old |
| Hand-compiled, unreconciled cash forecasts | Poor forecast accuracy |
| Excess cash in some entities while others borrow | Idle and trapped cash |
| FX exposures aggregated late | Over- or under-hedging and poor pricing |
| Covenants, bank fees, guarantees and EMIR reporting tracked by hand | Missed obligations |

## The value of solving it

Treasury decisions are only as good as the data behind them. Fixing the data first, then adding agents, targets five levers:

| Lever | Why it matters | How it will be measured |
|---|---|---|
| Forecast accuracy | Better liquidity planning and fewer surprises | Accuracy uplift against a frozen legacy baseline at 1, 4, 8 and 13 weeks |
| Idle and trapped cash | Cash sitting in one entity while another borrows costs interest | Average unrestricted cash above approved buffers, against baseline |
| Hedging cost | Late exposure data leads to over- or under-hedging and poor pricing | All-in spread, slippage and avoidable over- or under-hedge cost, against a benchmark |
| Same-day liquidity | The treasurer acts on today's position, not last week's | Share of expected accounts loaded and reconciled by cutoff, and data age |
| Obligations and effort | Covenants, fees, guarantees and EMIR reports are not missed, and less time goes on manual compilation | Breaches caught, manual touches and cycle time |

Every benefit needs an agreed pre-production baseline and a finance-approved calculation. Agent activity counts are not a benefit.

## A day in the life

| | Today | With Treasury Pulse |
|---|---|---|
| Group liquidity | Compiled by hand from bank and ERP extracts, days old | Reconciled same-day view across all entities |
| Forecast | Spreadsheet consolidation, unreconciled | Governed 13-week forecast with backtests and an explanation |
| Funding and hedging | Found by manual review | Agents propose, with evidence; the policy engine checks each one |
| Decision | Treasurer works from raw data | Treasurer approves or rejects reviewed proposals; in-limit actions follow written policy |
| Obligations | Tracked by hand | Deterministic covenant, fee, guarantee and EMIR checks with an audit trail |

## How the solution solves it

Agents do the continuous, data-heavy analysis. Rules and people make the decisions.

```mermaid
flowchart LR
    D["Trusted data<br/>Fabric medallion,<br/>reconciled daily"] --> A["AI agents<br/>analyse and propose"]
    A --> P["Policy engine<br/>checks against the rules"]
    P -->|fail| X["Blocked"]
    P -->|pass| T["Treasurer approves<br/>(or auto-approved<br/>inside set limits)"]
    T --> E["Final recheck, bank simulator,<br/>then reconciliation"]
```

| Problem | How it is addressed |
|---|---|
| No same-day view | Bank, ERP and TMS feeds flow through a Fabric Bronze, Silver and Gold pipeline. Gold only publishes if it reconciles to group control totals |
| Inaccurate forecasts | A governed 13-week ML forecast in Fabric, backtested against actuals. Agents explain it and never calculate it |
| Idle cash and hedging | Agents propose funding and hedges from the unified data. The policy engine recomputes the limits itself |
| Missed obligations | Covenant, fee, guarantee and EMIR checks are deterministic and versioned. Agents add the evidence and explanation |
| Risk of AI moving money | **Agents propose and never execute.** In-limit actions can be auto-approved under written policy; other eligible actions need a Treasurer. Hard blocks cannot be approved away |

**Business targets, not measured outcomes:** forecast accuracy **+30 percentage points**, hedging cost **-15%**, idle cash reduced, and **same-day** group liquidity. See the [measurement plan](docs/architecture/treasury-agent-azure-architecture.md#13-outcome-measurement) and [approval design](docs/decisions/0001-agents-propose-deterministic-services-execute.md).

## Outcome

| Status | What it means |
|---|---|
| **Demonstrated in the PoV** | Reconciled Bronze, Silver and Gold data; agent proposals; fail-closed policy checks; approval; simulated execution and reconciliation |
| **Business targets, not yet measured** | The value levers above. They need real data and a frozen baseline |
| **Needed before production** | Disaster-recovery drills, data protection impact assessment, real bank and TMS integration. See [known limitations](docs/known-limitations.md) |

The production design costs about **$7,300 to $16,800 a month** in the primary region (about $10,800 on the expected case), before non-production environments. See the [production cost forecast](docs/production/production-cost-forecast.md) to compare that with the value levers once they are baselined.

## Architecture at a glance

| Layer | What it does | Main Azure services |
|---|---|---|
| Data | Ingest, reconcile, forecast, publish | Microsoft Fabric |
| Agents | Analyse evidence, draft proposals | Microsoft Foundry; Azure AI Search is a production design component, not in the PoV |
| Control | Policy, approvals, state, audit | Container Apps, Azure SQL, Service Bus, API Management |
| Execution | Narrow, allow-listed execution path; simulated bank in the PoV | API Management, execution adapter |
| Security and network | Identity, secrets, private connectivity | Entra ID, Key Vault and Private Link; Azure Firewall is production-only |

![Treasury Pulse production architecture showing data flowing through Microsoft Fabric to treasury agents, policy checks, approvals, and controlled bank execution](docs/architecture/treasury-agent-platform-layered.svg)

The diagram shows the production target, not the deployed proof of value.

Start with the [architecture diagrams](docs/architecture/README.md) and [reference design](docs/architecture/treasury-agent-azure-architecture.md).

## App Overview

The **Liquidity Cockpit** gives Treasury a single view of group cash, regional balances, and projected liquidity against the minimum cash buffer. It also shows forecast accuracy, exceptions, agent status, and pending approvals so the Treasurer can see what needs attention. The screenshot uses synthetic proof-of-value data.

![Treasury Pulse Liquidity Cockpit showing actual and projected group cash, regional balances, alerts, agent status, and pending approvals](docs/assets/treasury-pulse-liquidity-cockpit.png)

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

Use Python 3.12 and Node.js 22 to match CI. The offline suite needs neither an Azure subscription nor Fabric capacity.

```powershell
python -m pip install -r requirements.txt -r src/services/requirements.txt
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
