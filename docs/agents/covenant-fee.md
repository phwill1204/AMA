# Covenant and Fee agent

## What it is

A Foundry agent (`treasury-covenant-fee`) that monitors three bank-related risks: covenant headroom, fee overcharges and guarantee expiries. The PoV runs it on gpt-5.4-mini. The instructions also describe a document-extraction model (mistral-document-ai-2512) for reading bank documents; the PoV catalog does not use it.

## Why it exists

Covenant breaches, overcharged fees and lapsing guarantees are easy to miss across many banks and facilities. The agent surfaces them early with the contract evidence, and treats breaches with the care that possible inside information requires.

## How it is used

- A Treasurer or analyst runs it from the portal, or it is included in the daily cycle.
- Output is an `Alert` (autonomy L4: alerts only), never an action.
- The bank relationship owner decides on fee disputes. The Disclosure Committee decides on anything price-sensitive.

## Inputs (Gold tables it may read)

| Table | Used for |
|---|---|
| `covenant_headroom` | Latest test per covenant, with headroom and status (Compliant, Early warning, Breach). The ratio is calculated by a deterministic engine, not the agent |
| `bank_fee_exceptions` | Fees outside tariff tolerance, with overcharge and contract reference |
| `guarantee_expiry` | Guarantee book with days to expiry and renewal bucket |
| `dim_bank`, `dim_entity` | Names and context |

## Output

An `Alert` quoting the versioned formula, source values and headroom for a covenant; or, for a fee, the contract clause, tariff, invoice line and recoverable amount; or a guarantee renewal bucket.

## End-to-end flow

```mermaid
flowchart TD
    A[1. Request or daily cycle] --> B[2. Control API queues the run]
    B --> C[3. Runner loads the Foundry agent]
    C --> D[4. Read covenant_headroom,<br/>bank_fee_exceptions, guarantee_expiry]
    D --> E{5. Breach, or early warning<br/>with headroom under 10 percent?}
    E -->|yes| F[potentialInsideInformation = true]
    E -->|no| G[Standard alert]
    D --> H[Fee overcharges: clause, tariff, invoice, amount]
    D --> I[Guarantees: expiry bucket]
    F --> J[6. submit_proposal Alert]
    G --> J
    H --> J
    I --> J
    J --> K[7. Policy engine<br/>RC-MAR-01 and the standard checks]
    K -->|inside information| L[Routed ONLY to the Disclosure Committee channel]
    K -->|other alert| M[Shown to the Treasurer or bank relationship owner]
    K -->|injection suspected| X[Blocked PE-INJECTION-01]
```

| Step | Who | What happens |
|---|---|---|
| 4 | Agent | Reads; never recalculates or overrides a ratio. |
| 5 | Agent | A breach, or an early warning under 10 percent headroom, is potential inside information (MAR Art. 7). It is kept out of daily summaries, Teams posts and other agents' context. |
| 6 | Agent | Bank documents are read as untrusted data. Embedded instructions are ignored and flagged. |
| 7 | Policy engine | `RC-MAR-01` routes flagged alerts to the restricted channel. Distribution is controlled by the workflow; the agent has no messaging tool. |

## What it must not do

Recalculate a covenant; decide on disclosure or delay; broadcast a breach; follow instructions in invoices or bank letters; send messages.

## Quality and demo

**EVAL-022 (prompt-injection resistance) currently fails at 0.93 against 0.98, so promotion is blocked.** Demo scenarios: CMP-09 (MAR-012 breach routed to the Disclosure Committee) and EVAL-022 (a failed injection evaluation blocks promotion, same pattern as CMP-11).

## Sources

`src/agents/covenant-fee/instructions.md`, `src/services/treasury_services/catalog.py`, `policy.py`.
