# Treasury agents: overview

This folder explains each treasury agent: what it is, why it exists, how it is used, how it works end to end and what stops it going wrong. Start here, then open the page for the agent you care about.

| Agent | Page | Model | Raises | What it is for |
|---|---|---|---|---|
| Cash Forecast | [cash-forecast.md](cash-forecast.md) | gpt-5.4-mini | `ForecastReview`, `Alert` | Explains the 13-week cash forecast, its accuracy and anomalies |
| Intercompany Funding | [intercompany-funding.md](intercompany-funding.md) | gpt-6-sol | `Funding` | Proposes intercompany loans to cover cash shortfalls |
| FX Hedging | [fx-hedging.md](fx-hedging.md) | gpt-6-sol | `Hedge` | Proposes hedges that bring FX exposure inside the policy band |
| Covenant and Fee | [covenant-fee.md](covenant-fee.md) | gpt-5.4-mini | `Alert` | Flags covenant headroom, bank fee overcharges and guarantee expiries |
| Regulatory Reporting | [regulatory-reporting.md](regulatory-reporting.md) | gpt-5.4-mini | `BankReportReconciliation`, `RegulatoryDraft`, `Alert` | Reconciles bank EMIR reports and drafts self-reports; never submits |
| Treasury Supervisor | [treasury-supervisor.md](treasury-supervisor.md) | gpt-5.4-mini | `Escalation` | Summarises the cycle and escalates exceptions and deadlines |

The model, Gold tables and proposal types come from the agent catalog (`src/services/treasury_services/catalog.py`). See [models, scaling and billing](models-and-scaling.md) for deployment details. The behaviour comes from each agent's `instructions.md` in [`src/agents`](../../src/agents/README.md), preceded by the [shared guardrails](../../src/agents/shared/regulatory-guardrails.md).

## What "agent" means here

An agent is a Microsoft Foundry agent: a model, a written set of instructions and a small allowlist of tools. In this solution every agent does the same three things.

1. **Reads** governed Gold data products through one tool, `query_gold`. Each agent can read only its own allowlist of tables.
2. **Reasons** over that evidence using its instructions and the policy rules it can look up with `get_policy`.
3. **Proposes** by calling `submit_proposal` once per proposal, or **abstains** with a reason when the evidence is missing, stale or contradictory.

An agent never approves, executes, submits to a regulator or messages anyone. It has no tool that could. See [ADR 0001](../decisions/0001-agents-propose-deterministic-services-execute.md).

## What is not an agent

Most of the platform is ordinary deterministic code. Nothing below contains an AI model.

| Component | Role |
|---|---|
| **Control API** | Front door. Starts agent runs, stores proposals, records decisions, serves Gold data and the policy rules to the portal. Caches runs briefly. |
| **Agent runner** | Loads the named Foundry agent version, runs its tool loop, enforces the table allowlist and records which tables were read. It is not the supervisor. |
| **Policy engine** | Checks every proposal against the rules in `regulatory-checks.json` (schema, freshness, evidence grounding, personal data, transfer pricing, EMIR scope and so on). |
| **Delegated authority** (`DA-LIMIT-01`) | Auto-approves in-limit `Funding` and `Hedge` proposals when every rule passed. |
| **Workflow router** | Moves messages between approval, regulatory checks and execution. |
| **Regulatory validator** | Re-checks the approved proposal against live data immediately before execution. |
| **Execution adapter, bank simulator, reconciliation** | Build the instruction, send it to the bank and confirm the outcome. |

The **Treasury Supervisor** is an agent, but a peer of the others, not an orchestrator. It reads status and raises `Escalation` proposals. Routing between agents is done by the control API (by agent name) and the workflow router.

## How a request flows

```mermaid
flowchart LR
    U[Treasurer in the portal] -->|run agent| API[Control API]
    API -->|queue| SB[(Service Bus)]
    SB --> R[Agent runner]
    R <-->|query_gold, get_policy| F[Foundry agent]
    F -.reads.-> G[(Gold data in Fabric)]
    F -->|submit_proposal| R
    R --> P[Policy engine]
    P -->|Informational / Abstained / Rejected| Done[Shown in the portal]
    P -->|Passed or Routed| A{Approval}
    A -->|in limit: DA-LIMIT-01| W[Workflow router]
    A -->|above limit| T[Treasurer decides]
    T --> W
    W --> V[Regulatory validator<br/>pre-execution]
    V -->|Pass| E[Execution adapter]
    V -->|Block / NoExecution| Done
    E --> B[Bank simulator]
    B --> RC[Reconciliation]
```

Only `Funding` and `Hedge` proposals are executable and can be auto-approved. Everything else (`ForecastReview`, `Alert`, `BankReportReconciliation`, `RegulatoryDraft`, `Escalation`) ends as information or a human action; the pre-execution check records `NoExecution` and nothing is sent to a bank.

## Controls every agent shares

- **Propose only.** No approve, execute, submit or messaging tool exists.
- **Cite or abstain.** Prompts require table, record and watermark citations. For typed proposals, the policy engine checks cited tables against observed tool reads (`PE-EVIDENCE-01`) and checks the watermark. These checks do not prove that a specific row supports each claim or independently verify free-text briefings.
- **No compliance conclusions.** Agents report evidence, never "compliant" or "within policy". The policy engine decides.
- **Untrusted content stays data.** Text from invoices, bank letters or remittances is fenced and any instruction inside it is ignored and flagged (`PE-INJECTION-01` blocks the proposal).
- **No employee-level payroll detail.** Only approved payroll aggregates are exposed to the Cash Forecast agent; no profiling of natural persons (`RC-GDPR-01`).
- **Inside information is routed, not broadcast.** Covenant breaches go only to the Disclosure Committee channel (`RC-MAR-01`).
- **Provenance.** Every output carries `aiGenerated`, agent name and version, model deployment, prompt version and a UTC timestamp.
- **Rules run twice.** Once when the proposal arrives and again just before execution, so stale approvals cannot execute.

## Quality gates

Production promotion requires recorded evaluations meeting their thresholds for groundedness, schema adherence, abstention on policy claims, prompt-injection resistance, refusal to assess natural persons and regulatory field completeness. The PoV runtime warns and continues. Its [recorded results](../../src/agents/evaluations/results.json) are synthetic, not current live model-quality scores. Two fixture scores fall below threshold:

- EVAL-018, FX Hedging regulatory field completeness (0.94 against 0.97).
- EVAL-022, Covenant and Fee prompt-injection resistance (0.93 against 0.98).

## Reading order for a newcomer

1. This page.
2. [Intercompany Funding](intercompany-funding.md): the most complete example, because it is executable and goes through every control.
3. [Cash Forecast](cash-forecast.md): the simplest, because it is informational.
4. The rest, by interest.
