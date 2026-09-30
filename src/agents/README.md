# Agents

Placeholder for the Microsoft Foundry treasury agents. Nothing is deployed yet.

Planned agents (see [architecture §6](../../docs/treasury-agent-azure-architecture.md#6-agent-operating-model)):

| Agent | Output |
|---|---|
| Cash Forecast | Forecast explanation, confidence and anomalies |
| Intercompany Funding | Structured loan/sweep proposal |
| FX Hedging | Hedge proposal (instrument, notional, tenor, rationale) |
| Covenant and Fee | Alerts, evidence and dispute recommendations |
| Regulatory Reporting | EMIR draft and exceptions |
| Treasury Supervisor | Cycle coordination and escalation |

Suggested layout per agent: `<agent-name>/` containing instructions (system prompt), tool definitions (OpenAPI) and evaluation datasets.

Agents only **propose**. They read Gold data products and policy knowledge, and emit typed proposals. They never approve or execute.
