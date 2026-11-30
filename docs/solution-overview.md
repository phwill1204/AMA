# Solution overview

A short tour of the agents, data platform and treasury cycle. The table describes the [production design](architecture/treasury-agent-azure-architecture.md); the [reviewer guide](reviewer-guide.md) distinguishes it from the synthetic PoV.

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
| Regulatory Reporting | EMIR preparation and exceptions | Drafts | The PoV exports eligible, schema-validated simulator fills; it does not file |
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
2. The Treasury Supervisor coordinates the target cycle. In the PoV, portal users can run specialists, which read allowlisted Gold and policy tools through the Control API.
3. The agents emit typed proposals with evidence references, a data watermark and a rationale.
4. The policy engine ignores any claim by the agent to be within policy, independently recalculates limits and records the result in the workflow ledger.
5. Eligible proposals within delegated limits can be auto-approved. Eligible proposals above the thresholds require a Treasurer to approve the exact version; hard policy blocks cannot be overridden.
6. After a final check, the execution adapter sends the approved instruction through the execution gateway to the PoV bank simulator. Reconciliation records the outcome and its audit evidence. If required Gold data is unavailable, no instruction is sent.
