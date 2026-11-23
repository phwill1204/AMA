# Treasury Supervisor agent

## What it is

A Foundry agent (`treasury-treasury-supervisor`, model gpt-5.4-mini) that summarises the daily treasury cycle and escalates exceptions and regulatory deadlines. It is a **peer** of the other agents, not an orchestrator: it does not call them, route work or hold state. The control API, workflow router and Azure SQL own the durable state and the routing.

## Why it exists

Deadlines such as EMIR T+1, NIS2 incident notifications and LEI renewals are regulatory, not best effort. One agent watches them all and tells the right human in time, so nothing depends on someone remembering.

## How it is used

- Run from the portal or at the daily cycle.
- Output is an `Escalation` proposal (coordination only, no execution).

## Inputs (Gold tables it may read)

| Table | Used for |
|---|---|
| `liquidity_position_entity` | Entities breaching minimum cash |
| `covenant_headroom` | Covenant status (excluding items flagged as inside information in any general summary) |
| `guarantee_expiry` | Upcoming expiries |
| `emir_submission_status` | EMIR deadlines |

The instructions also describe tools for cycle status, open cases and incident clocks. The PoV serves only the Gold tables above.

## Output

An `Escalation` naming the item, the deadline, the accountable role and the evidence, plus a short treasurer-facing summary.

## End-to-end flow

```mermaid
flowchart TD
    A[1. Request or daily cycle] --> B[2. Control API queues the run]
    B --> C[3. Runner loads the Foundry agent]
    C --> D[4. Read liquidity, covenants,<br/>guarantees, EMIR status]
    D --> E{5. Deadline or exception?}
    E -->|EMIR T+1 or T+2| F[Escalate to Reporting]
    E -->|NIS2 24h, 72h or final report| G[Escalate to CISO before the deadline]
    E -->|LEI renewal or hedge effectiveness| H[Escalate to the owner]
    E -->|Failed evaluation, injection, repeated abstention| I[Escalate to Model Risk]
    E -->|Item flagged inside information| J[Excluded from the general summary]
    F --> K[6. submit_proposal Escalation]
    G --> K
    H --> K
    I --> K
    K --> L[7. Policy engine checks]
    L --> M[8. Shown to humans; no execution]
```

| Step | Who | What happens |
|---|---|---|
| 5 | Agent | Escalates before deadlines. It never drafts or sends the authority notification (RC-NIS2-01). |
| 5 | Agent | Respects information barriers (RC-MAR-01) and the kill switch: when autonomous execution is halted, reconciliation and regulatory reporting keep running. |
| 7-8 | Policy engine | Standard checks; the escalation is informational and nothing goes to a bank. |

## What it must not do

Coordinate other agents, draft or send regulator notifications, include inside information in summaries, execute anything.

## Quality and demo

Demo scenario CMP-10: incident INC-004's 72-hour notification deadline has passed, so the agent escalates to the CISO.

## Sources

`src/agents/treasury-supervisor/instructions.md`, `src/services/treasury_services/catalog.py`.
