# Solution overview

A short tour of the agents, the data platform and one treasury cycle. For the full design see the [architecture reference](architecture/treasury-agent-azure-architecture.md).

## Architecture planes

| Plane | Responsibility | Azure services | Resource group |
|---|---|---|---|
| Data and insight | Ingest, reconcile, standardise, forecast and publish liquidity views | Microsoft Fabric F16 planning baseline (Data Factory, OneLake lakehouses, Warehouse, Data Science); portal-native charts, no production Power BI dependency | `rg-treasury-data-*` |
| Agent intelligence | Interpret evidence, retrieve policy, draft proposals and reports | Microsoft Foundry, Azure AI Search | `rg-treasury-ai-*` |
| Deterministic control | Validate proposals, enforce policy, manage approvals, idempotency and state | Container Apps (workflow router), Azure SQL, Service Bus | `rg-treasury-control-*` |
| Integration and execution | Narrow, allowlisted interfaces to the TMS, banks, SWIFT and trade repositories | Separate agent-tool and execution API Management gateways | `rg-treasury-integration-*` |
| Security | Secrets, certificates, identities and images | Key Vault, managed identities, Container Registry | `rg-treasury-security-*` |
| Network | Private connectivity and controlled egress | Hub and spoke VNets, Azure Firewall, Application Gateway WAF, Private Link | `rg-treasury-network-*` |
| Governance | Data catalogue, classification and lineage | Microsoft Purview (production only) | `rg-treasury-governance-*` |
| Observability | Monitoring, tracing and alerting | Log Analytics, Application Insights, Azure Monitor | `rg-treasury-observability-*` |

## Agents

| Agent | Output | Autonomy | Deterministic guardrail |
|---|---|---|---|
| Cash Forecast | Forecast explanation, confidence and anomalies | Analysis only | Forecasts are produced and evaluated in Fabric; the agent cannot alter actuals |
| Intercompany Funding | Loan or sweep proposal | Within policy | Policy engine recalculates amount, tenor, entities, currency and limits |
| FX Hedging | Hedge proposal (instrument, notional, tenor, rationale) | Under policy thresholds | Policy engine recomputes exposure and coverage; the execution adapter enforces an allowlist and idempotency |
| Covenant and Fee | Covenant, fee and guarantee alerts with evidence | Alerts | Covenant formulas and contract comparisons are deterministic and versioned |
| Regulatory Reporting | Validated EMIR drafts and exceptions | Drafts | Schema validation and reconciliation must pass before submission |
| Treasury Supervisor | Coordinates the treasury cycle and escalates | No execution | The workflow router and the SQL ledger own the durable cycle and state transitions |

## Data platform

| Layer | Contents |
|---|---|
| **Bronze** | Raw source payloads, as received, in date-stamped landing folders with lineage columns |
| **Silver** | Typed, de-duplicated canonical treasury model. Rows that fail data-quality rules are quarantined, not deleted |
| **Governance** | Reconciliation against group control totals. Gold publishes only if it passes ([ADR 0002](decisions/0002-fabric-medallion-with-reconciliation-gate.md)) |
| **Gold** | Agent-ready products: daily liquidity, the governed 13-week ML cash forecast with backtest evidence, net FX exposure, hedge coverage, covenant headroom and fee variance, exposed as `treasury.*` views |

## How a treasury cycle works

1. Bank, ERP and TMS feeds land in Bronze on a regional schedule, then flow through Silver and the reconciliation gate into Gold.
2. The Treasury Supervisor starts the cycle. Each specialist agent reads the Gold products and the policy knowledge base.
3. The agents emit typed proposals with evidence references, a data watermark and a rationale.
4. The policy engine ignores any claim by the agent to be within policy and recalculates the limits itself. It rejects stale data and records everything in the workflow ledger.
5. Proposals within autonomous limits proceed. Anything above the thresholds goes to a treasurer, who approves the exact version.
6. The control plane sends the command through the execution gateway to the TMS or bank. The result is reconciled back into the ledger and OneLake.
