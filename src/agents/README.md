# Agents

Instructions and contracts for the Microsoft Foundry treasury agents. For what each agent is for, with a flow diagram each, see [docs/agents](../../docs/agents/README.md). The model and scaling view is in [docs/agent-architecture.md](../../docs/agent-architecture.md). See [architecture §6](../../docs/treasury-agent-azure-architecture.md#6-agent-operating-model) and [ADR 0005](../../docs/decisions/0005-regulatory-controls-by-design.md).

| Folder | Agent | Output |
|---|---|---|
| `cash-forecast/` | Cash Forecast | Forecast explanation, confidence, anomalies and accuracy evidence for IFRS 9 |
| `intercompany-funding/` | Intercompany Funding | Loan or sweep proposal with arm's-length benchmark |
| `fx-hedging/` | FX Hedging | Exposure-linked hedge proposal with designation intent |
| `covenant-fee/` | Covenant and Fee | Alerts and dispute recommendations; possible inside information routed to the Disclosure Committee |
| `regulatory-reporting/` | Regulatory Reporting | **Reconciles** bank EMIR reports and drafts self-reports; never submits |
| `treasury-supervisor/` | Treasury Supervisor | Cycle coordination and escalation |
| `shared/regulatory-guardrails.md` | All | Rules every agent must follow |
| `schemas/proposal.schema.json` | All | Proposal contract validated by the policy engine (RC-SCHEMA-01) |

Each agent folder holds `instructions.md` (system prompt), including its target model; see [ADR 0006](../../docs/decisions/0006-per-agent-model-selection.md) for the reasoning and promotion gates. Tool definitions (OpenAPI) and evaluation datasets will sit alongside it.

Agents only **propose**. They read Gold data products and policy knowledge, cite their evidence or abstain, and never assert compliance, approve or execute. The control plane re-runs every regulatory check independently. In-limit funding and hedge proposals are then auto-approved by a deterministic delegated-authority rule (`DA-LIMIT-01`) and executed by services; larger ones go to the Treasurer.
