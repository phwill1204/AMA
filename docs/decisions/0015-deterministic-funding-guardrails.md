# 0015. Deterministic funding guardrails

- Status: Accepted (thresholds illustrative; Tax, Legal and Treasury to confirm before production)
- Date: 2026-11-11

## Context

Treasury research on AI-driven execution says an autonomous agent must be stopped by hard, deterministic controls that it cannot reason around: credit limits, jurisdiction whitelists, transfer-pricing and thin-capitalisation checks, anomaly detection, a solvency floor, FX risk limits and tiered thresholds, with an audit log of every decision. A gap review found the existing controls covered the audit log, the SEK 5m delegated limit, the FX/liquidity/mandate checks and a transfer-pricing check that **trusted values supplied by the agent**. Credit headroom, board authority, thin capitalisation, solvency, payables anomalies, FX VaR and daily accumulation were not enforced in code.

## Decision

Add deterministic rules `GR-*` ([guardrails.py](../../src/services/treasury_services/guardrails.py)) that re-check every Funding proposal against Gold reference data and ignore anything the agent claims. They run twice, so a rule cannot be skipped and a stale approval cannot slip through:

1. **Policy engine**, after `policy.evaluate`: `BLOCK` sets the ledger status `Blocked` (not approvable); `ROUTE` keeps `PendingApproval` but makes the proposal ineligible for delegated authority, so a person must sign off.
2. **Pre-execution validator**, on current Gold data: `BLOCK` stops execution. `ROUTE` becomes `Info` ("Treasurer approval recorded as the manual sign-off") when a person approved, and `Block` when `SVC-DELEGATED-AUTHORITY` approved.

If the reference data cannot be read the system fails closed (`GR-DATA-01`).

| Rule | Control | Result |
|---|---|---|
| GR-CREDIT-01 | Active facility, board resolution, headroom (`intercompany_facility`) | Block |
| GR-JURIS-01 | Sanctioned or restricted country, currency whitelist (`funding_eligibility`) | Block; Route if approval needed |
| GR-TP-01 | Agent's benchmark and band equal Gold `tp_benchmark` | Block |
| GR-THINCAP-01 | Post-loan debt/equity ≤ 3.0 and interest ≤ 30% EBITDA (`entity_financials`) | Route to Tax |
| GR-SOLVENCY-01 | Equity ≥ 50% of share capital (`entity_financials`) | Route to Legal |
| GR-ANOMALY-01 | Flagged share of 14-day payables (`ap_payment_verification`): > 10% route, > 40% block, any duplicate routes | Block / Route |
| GR-FXVAR-01 | 10-day 99% FX VaR on unhedged exposure plus the loan ≤ SEK 5m (`fx_exposure_detail`) | Route |
| GR-DAILY-01 | Autonomous funding to one borrower per day ≤ SEK 10m (`POL-FUND-003`) | Route |
| GR-DATA-01 | Reference data available | Route / Block |

### Tiered thresholds

| Tier | Amount | Behaviour |
|---|---|---|
| 1 | ≤ SEK 2.5m | Auto-approved when every rule passes |
| 2 | SEK 2.5m to 5m | Auto-approved and flagged: `treasuryAlert` on the decision record and a "Treasury alert" note |
| 3 | > SEK 5m, or any Route/Block | Treasurer approval (or blocked) |

### Audit log

Every GR decision is written to the workflow ledger, the decision record and the WORM archive with the same hash chain as other rules, which meets the EU AI Act Art. 12 record-keeping expectation.

## Alternatives considered

- **Put the rules in agent instructions.** Rejected: the agent can ignore or misapply them. They remain in the instructions only so the agent proposes sensible loans.
- **Do it in Fabric only.** Rejected: Gold gives the data, but the decision must be made where approval and execution are controlled.
- **Block every exception.** Rejected: tax and legal findings are judgement calls; routing to a named person with the evidence is proportionate, and hard blocks are kept for cases no person should override (no facility, sanctions, anomalous payables, mismatched benchmark).

## Consequences

- Three new Gold products (`intercompany_facility`, `entity_financials`, `ap_payment_verification`) and `funding_eligibility` now carries board authority. They are on the funding agent's allowlist so it can propose better loans, but it is not trusted to.
- The reference data for facilities and statutory financials is synthetic (`Compliance_Evidence`), with deliberately weak entities. Production needs the ERP credit register, audited statutory accounts and live AP data.
- The thresholds (3.0 debt/equity, 30% EBITDA, 50% equity, 10%/40% payables, SEK 5m VaR, SEK 10m daily) are illustrative defaults and are tuned against live data before production. They are code defaults today; the loader reads `treasury_policy` rows `POL-FUND-003` to `006` when they exist in Gold, so adding those rows moves them into governed policy data.
- More loans reach the Treasurer; the portal shows each rule result so the reason is clear.
- Remaining gaps: net-investment and IAS 21 assessment, a statistical (not rule-based) payables anomaly model, live sanctions screening of counterparties, and a formal model-risk sign-off.
