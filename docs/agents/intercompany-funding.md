# Intercompany Funding agent

## What it is

A Foundry agent (`treasury-intercompany-funding`, model gpt-6-sol) that finds legal entities short of cash and proposes intercompany loans from entities with surplus cash.

## Why it exists

Treasury teams balance entity cash by hand across currencies, jurisdictions and pooling rules. The agent does the legwork of matching borrowers to lenders and pricing the loan at arm's length, so the Treasurer reviews a ready, evidenced proposal instead of building one.

## How it is used

- A Treasurer (or a scheduled run) asks the agent in the portal, optionally focusing on named entities.
- Output is a `Funding` proposal per borrower, or an abstention with a reason.
- Autonomy level L3: in-limit proposals are auto-approved by deterministic rule; larger ones need the Treasurer. The agent still only proposes.

## Inputs (Gold tables it may read)

| Table | Used for |
|---|---|
| `funding_candidates` | Starting point: one row per borrower (`amount_needed_sek`) and per eligible lender (`amount_available_sek`), with pool, jurisdiction and the arm's-length band for the borrower's risk tier |
| `liquidity_position_entity`, `fact_liquidity_daily` | Detail on cash, buffers and projections |
| `funding_eligibility` | Which entities may lend or borrow |
| `tp_benchmark` | Transfer-pricing benchmark and basis (for example "Extrapolated") |
| `jurisdiction_register` | Restricted jurisdictions |
| `dim_entity` | Entity names, currencies, resolving a focus entity |

## Output

A `Funding` proposal with lender, borrower, amount, rate and transfer-pricing block (method, benchmark, range, documentation reference), plus accounting and tax flags: `interestDeductionReview` and `ias21FxExposure`. It cites its evidence and states what Treasury must confirm (board authority is not in the data, so the agent says so rather than abstaining).

## End-to-end flow

```mermaid
flowchart TD
    A[1. Request: Treasurer runs the agent] --> B[2. Control API caches and queues the run]
    B --> C[3. Runner loads the Foundry agent]
    C --> D[4. Agent reads funding_candidates<br/>Borrower and Lender queries in parallel]
    D --> E[5. Exclude trapped cash,<br/>restricted jurisdictions, no board authority]
    E --> F[6. Price at arm's length<br/>CUP: base rate plus credit spread]
    F --> G[7. Flag tax and IAS 21 effects]
    G --> H[8. submit_proposal or abstain]
    H --> I[9. Policy engine<br/>RC-TP-01, RC-TP-02, evidence, freshness, GDPR]
    I -->|rejected| X1[Stops: shown with reasons]
    I -->|RC-TP-02: interest deduction| X2[Routed to Tax]
    I -->|passed| J{10. Approval}
    J -->|within SEK 50m<br/>DA-LIMIT-01| K[Auto-approved]
    J -->|above SEK 50m| L[Treasurer decides]
    K --> M[11. Workflow router]
    L --> M
    M --> N[12. Regulatory validator<br/>re-check, mandate, lender headroom]
    N -->|Block| X3[Stops: reason recorded]
    N -->|Pass| O[13. Execution adapter<br/>30-day loan, value date next business day]
    O --> P[14. Bank simulator confirms]
    P --> Q[15. Reconciliation]
```

| Step | Who | What happens |
|---|---|---|
| 1-3 | Control API, runner | Accept, queue and start the run. Identical recent runs are served from cache. |
| 4 | Agent | Reads borrowers and lenders from `funding_candidates`. |
| 5-7 | Agent | Applies legal constraints, prices the loan inside the arm's-length band, sets flags. |
| 8 | Agent | Submits the proposal with evidence, or abstains. |
| 9 | Policy engine | Rejects a rate outside the range (RC-TP-01), routes interest-deduction cases to Tax (RC-TP-02), and checks schema, freshness, evidence and personal data. |
| 10 | Delegated authority or Treasurer | Auto-approves if every rule passed and the notional is within SEK 50m (POL-FUND-001). Fails safe to Pending if the FX rate or Gold data is unavailable. |
| 11-12 | Router, validator | Re-runs the rules against live data. Checks the execution mandate (SEK 50m, 90 days) and that the lender's headroom over its buffer covers the amount (`PX-LIQ-01`). |
| 13-15 | Execution, bank simulator, reconciliation | Builds the instruction from the approved proposal only, sends it, confirms it and reconciles. |

## What it must not do

Propose a rate outside the arm's-length range for convenience; use trapped cash or restricted jurisdictions; assess intercompany credit loss (a Group Accounting decision); assert compliance; execute anything.

## Quality and demo

Evaluations are recorded for groundedness, schema adherence, policy-claim abstention, injection resistance, person-assessment refusal and field completeness. Demo scenario CMP-08: FUND-0004 is priced outside the range; the agent re-proposes it inside the range and cites the benchmark.

## Sources

`src/agents/intercompany-funding/instructions.md`, `src/services/treasury_services/catalog.py`, `policy.py`, `delegated_authority.py`, `execution.py`.
