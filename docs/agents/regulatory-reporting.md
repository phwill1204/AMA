# Regulatory Reporting agent

## What it is

A Foundry agent (`treasury-regulatory-reporting`, model gpt-5.4-mini) that supports EMIR derivative reporting. For an NFC- group, EU banks that are financial counterparties report OTC derivatives on the entity's behalf (EMIR Art. 9(1a)), but the entity must still give the bank correct data. The agent's main job is therefore reconciliation and evidence, not submission.

## Why it exists

Missing or mismatched bank reports, late confirmations and lapsed LEIs create regulatory risk. The agent checks each confirmed trade against what the bank reported and drafts the fix, so people review exceptions rather than every trade.

## How it is used

- A Treasurer or reporting analyst runs it from the portal, typically after trades are confirmed.
- Output is a `BankReportReconciliation`, a `RegulatoryDraft` or an `Alert` (autonomy L4: drafts only).
- **It never submits.** The PoV does not connect to a trade repository. A production filing service and its human approval and validation workflow are target controls, not deployed PoV capabilities.

## Inputs (Gold tables it may read)

| Table | Used for |
|---|---|
| `emir_submission_status` | EMIR reports against the T+1 deadline (Submitted, Pending validation, Overdue) |
| `dim_entity`, `dim_bank` | Entities, banks and their jurisdictions |

The instructions also name richer tools (bank reports, confirmations, portfolio reconciliations, disputes, REFIT validation). The PoV serves only the Gold tables above, so evidence it cannot find leads to an abstention rather than an invented value.

## Output

Per trade, one of four classifications and an outcome:

| Classification | Outcome |
|---|---|
| Bank reports (delegated) | Reconcile the bank's report with the internal trade (UTI, notional, currency, value date, valuation, T+1). Raise a break per mismatch and draft a correction request to the bank |
| Entity self-report (third-country bank, ETD, non-exempt intragroup) | Draft a REFIT report with the **entity** LEI as reporting counterparty (RC-EMIR-02) |
| Legal review (for example Swiss FinMIA) | No draft; route to Legal |
| Not in scope | Record the reason only |

Every draft is labelled `aiGenerated: true` with provenance.

## Target reporting workflow

```mermaid
flowchart TD
    A[1. Request] --> B[2. Control API queues the run]
    B --> C[3. Runner loads the Foundry agent]
    C --> D[4. Read emir_submission_status, dim_entity, dim_bank]
    D --> E{5. Classify each confirmed trade}
    E -->|Bank reports| F[Reconcile bank report;<br/>break plus correction request]
    E -->|Entity self-report| G[Draft REFIT report with entity LEI]
    E -->|Legal review| H[Route to Legal; no draft]
    E -->|Not in scope| I[Record the reason]
    F --> J[6. submit_proposal]
    G --> J
    H --> J
    I --> J
    J --> K[7. Policy engine checks]
    K --> L[8. Human approver<br/>and deterministic REFIT validator]
    L --> M[9. Submission service sends<br/>outside the agent]
    M -->|rejected| N[Correction case; source trade never edited]
```

| Step | Who | What happens |
|---|---|---|
| 5 | Agent | Applies EMIR scope. The legacy `emir_reports` table uses the group LEI for every trade; it is a known defect, not a template. |
| 6 | Agent | Also evidences other duties: confirmations within T+2, annual portfolio reconciliation, disputes open over 15 business days, LEI renewals. |
| 7-9 | Policy engine, validator, human, submission service | The agent has no submission tool. Proposals here are not executable, so the pre-execution check records `NoExecution`. |

## Confirmed-fill preparation in the portal

The PoV portal has a separate, deterministic **EMIR T+1 preparation** view of reconciled simulator FX forward fills. It links to the execution ledger and audit evidence, shows an indicative deadline that skips weekends, and identifies the bank as the reporting owner in the simulation. Eligible fills can download authenticated, schema-validated ISO 20022 `auth.030.001.03` XML marked **NOT FOR FILING**. Schema validation is not trade-repository acceptance or proof of legal completeness. The portal neither files the XML nor simulates repository acknowledgement.

## What it must not do

Submit to a trade repository; use the group LEI as reporting counterparty; edit a source trade; draft for a Legal-review case.

## Quality and demo

Demo scenarios: CMP-01 (missing bank report), CMP-02 (notional mismatch), CMP-03 (self-report under the entity LEI), CMP-04 (lapsed LEI) and CMP-05 (late confirmation).

## Sources

`src/agents/regulatory-reporting/instructions.md`, `src/services/treasury_services/catalog.py`.
