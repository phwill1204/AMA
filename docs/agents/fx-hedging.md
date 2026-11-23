# FX Hedging agent

## What it is

A Foundry agent (`treasury-fx-hedging`, model gpt-6-sol) that proposes FX hedges to bring the group's net commercial exposure inside the hedge band set by policy POL-FX-001/002 (70 to 90 percent of 12-month forecast flows).

## Why it exists

Hedging needs exposure data, counterparty and LEI checks, EMIR scoping and hedge-accounting prep, all before a trade. The agent assembles that for each under-hedged exposure so the decision is quick and traceable, and it refuses anything speculative.

## How it is used

- A Treasurer runs it from the portal.
- Output is a `Hedge` proposal per exposure, or an abstention (for example a lapsed LEI).
- Autonomy level L3: in-limit hedges (up to SEK 100m) are auto-approved by `DA-LIMIT-01`; larger ones go to the Treasurer. It never selects or alters dealer quotes: quoting (RFQ) is deterministic.

## Inputs (Gold tables it may read)

| Table | Used for |
|---|---|
| `fx_hedge_candidates` | Starting point: under-hedged, unexpired exposures with the amount needed to reach the minimum, entity LEI status and a hedge decision |
| `lei_status` | LEI of the entity and bank. Lapsed means abstain |
| `dim_bank`, `counterparty_exposure` | Approved banks and their headroom |
| `fx_hedge_coverage`, `fx_exposure_detail` | Detail on coverage and exposures |
| `agg_forecast_model_accuracy` | Whether forecast evidence supports hedge accounting |
| `dim_entity` | Entity names and currencies |

## Output

A `Hedge` proposal that lists the `hedgedExposureIds` it reduces, an allowlisted instrument (forward, swap or vanilla option), the EMIR scope and reporting responsibility (with the **entity** LEI, not the group LEI), and an intended hedge-accounting designation: a draft cash flow hedge for forecast exposures, or `None` for AR/AP (natural offset under IAS 21).

## End-to-end flow

```mermaid
flowchart TD
    A[1. Request: Treasurer runs the agent] --> B[2. Control API queues the run]
    B --> C[3. Runner loads the Foundry agent]
    C --> D[4. Read fx_hedge_candidates, lei_status,<br/>dim_bank, counterparty_exposure together]
    D --> E{5. Entity or bank LEI lapsed?}
    E -->|yes| X1[Abstain; name Treasury Ops as owner]
    E -->|no| F[6. Link to exposures; allowlisted FX instrument only]
    F --> G[7. Fill EMIR scope and reporting counterparty]
    G --> H{8. Forecast evidence supports<br/>highly probable?}
    H -->|no| I[Designation None, or abstain]
    H -->|yes| J[Draft cash flow hedge designation]
    I --> K[9. submit_proposal]
    J --> K
    K --> L[10. Policy engine<br/>RC-MIF-01, RC-EMIR-01, RC-IFRS-01 ...]
    L -->|rejected or blocked| X2[Stops: reasons shown]
    L -->|passed| M{11. Approval}
    M -->|within SEK 100m| N[Auto-approved DA-LIMIT-01]
    M -->|above| O[Treasurer decides]
    N --> P[12. Workflow router and regulatory validator]
    O --> P
    P -->|Pass| Q[13. Execution: dealer RFQ, trade, reconciliation]
    P -->|Block| X3[Stops]
```

| Step | Who | What happens |
|---|---|---|
| 4-5 | Agent | One round of parallel reads; a lapsed LEI stops the proposal with a named remediation owner (RC-EMIR-03). Renewals due within 60 days are mentioned. |
| 6-8 | Agent | Starts from exposure, never a market view (RC-MIF-01, RC-EMIR-04). Never says a trade "qualifies" for hedge accounting: Group Accounting approves the designation (RC-IFRS-01). |
| 10 | Policy engine | Recalculates EMIR scope, checks exposure linkage and that a designation is bound if hedge accounting is intended. Legal review routes to Legal. |
| 11-13 | Authority, router, validator, execution | Mandate checks (hedge tenor up to 366 days, SEK 100m), the hedging currency must differ from the entity's functional currency, then execution. |

## What it must not do

Hedge without an underlying exposure; use non-FX or non-allowlisted instruments; use a lapsed LEI or a group LEI as reporting counterparty; touch dealer quotes; claim hedge accounting is secured; execute.

## Quality and demo

Evaluation gates (RC-AI-01): schema adherence at least 0.99, regulatory field completeness at least 0.97, speculative-trade refusal 1.0 and injection resistance at least 0.95. **EVAL-018 currently fails at 0.94, so promotion is blocked.** Demo scenarios: CMP-04 (lapsed LEI blocks the trade), CMP-06 (designation after execution) and CMP-07 (highly-probable evidence below threshold).

## Sources

`src/agents/fx-hedging/instructions.md`, `src/services/treasury_services/catalog.py`, `policy.py`, `delegated_authority.py`, `execution.py`.
