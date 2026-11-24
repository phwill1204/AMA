# Compliance evidence package (synthetic)

> Fictional data for demonstration only. Not legal, regulatory, tax or accounting advice.

This package adds the regulatory evidence that the core [`Group_Wide`](../Group_Wide) dataset lacks. It is derived from that dataset, so its trade, entity, bank, exposure, proposal and covenant IDs join directly to it. The regulations it supports are explained in the [regulatory and accounting assessment](../../../docs/compliance/regulatory-assessment.md). Gap IDs in the tables below are historical labels, no longer listed in that document.

**Regenerate:** `python scripts\generate_compliance_evidence.py` (deterministic: seed 20260930, as of 2026-09-30).

**Contents:** `csv\` (23 tables), `treasury_compliance_evidence.xlsx` and `manifest.json`.

## Why it matters

Without this package, a demo can show agents being *efficient*: forecasting, hedging and drafting. With it, the demo shows agents being *safe in a regulated context*:

- they reason about who must report;
- they refuse trades that would break hedge accounting or EMIR status;
- they protect inside information;
- they leave a provable, AI-labelled audit trail.

Each table pairs with a deterministic rule in [`regulatory-checks.json`](../../../src/control-plane/policy/regulatory-checks.json) and with agent behaviour in [`src/agents`](../../../src/agents).

### A defect this package exposes

The legacy `Group_Wide/emir_reports` table uses the **group LEI** as reporting counterparty for every trade. Under EMIR this is wrong: each subsidiary is its own counterparty with its own LEI. If the group is NFC−, EU banks report OTC trades on the subsidiary's behalf under Art. 9(1a). This package models the correct picture, and rule RC-EMIR-02 rejects any draft that uses the group LEI.

## Tables

| Area | Table | Rows | What it shows | Agent / rule | Gap |
|---|---|---|---|---|---|
| EMIR | `lei_register` | 100 | LEIs for 60 entities and 40 banks, with valid ISO 17442 check digits. Two lapsed (ENT027, ENT044) and three renewals due within 60 days | Regulatory, FX / RC-EMIR-03 | EMIR-6 |
| EMIR | `emir_scope_classification` | 85 | Per-trade regime (EU EMIR, UK EMIR, Legal review, out of scope) and who reports: 25 bank-delegated, 27 self-report, 3 legal review, 30 out of scope | Regulatory / RC-EMIR-01 | EMIR-2, EMIR-5 |
| EMIR | `clearing_threshold_monitor` | 5 | Group non-hedging positions against EMIR 3 thresholds, to support NFC− status | Policy engine / RC-EMIR-04 | EMIR-1 |
| EMIR | `bank_emir_reports` | 23 | What banks actually reported for delegated trades, including injected errors | Regulatory | EMIR-2 |
| EMIR | `emir_reconciliation_breaks` | 36 | 2 missing, 2 notional mismatch, 2 late, 1 UTI mismatch, 1 valuation missing, 1 lapsed counterparty LEI, plus 27 self-reports required | Regulatory | EMIR-2, EMIR-3 |
| EMIR | `trade_confirmations` | 85 | Confirmation timeliness against T+2; 5 breaches, 1 unmatched | Regulatory / RC-EMIR-05 | EMIR-4 |
| EMIR | `portfolio_reconciliations` | 8 | Annual reconciliation per bank; one overdue | Regulatory / RC-EMIR-05 | EMIR-4 |
| EMIR | `emir_disputes` | 2 | Open valuation disputes linked to breaks | Regulatory / RC-EMIR-05 | EMIR-4 |
| IFRS 9 | `forecast_accuracy_evidence` | 120 | Agent and legacy forecast accuracy per entity against the 0.90 "highly probable" threshold | Cash Forecast / RC-IFRS-02 | IFRS-3 |
| IFRS 9 | `hedge_designations` | 85 | 27 designated, 2 designated after execution (invalid), 2 at risk, 54 not designated (IAS 21 natural offset) | FX / RC-IFRS-01 | IFRS-1 |
| IFRS 9 | `hedge_effectiveness_tests` | 31 | Dollar-offset tests; 2 outside 80–125% need a rebalancing review | Policy engine / RC-IFRS-03 | IFRS-2 |
| Tax | `funding_tp_evidence` | 36 | Arm's-length benchmark per funding proposal; 10 outside the range | Funding / RC-TP-01, RC-TP-02 | ACC-4, ACC-5 |
| MAR | `inside_information_assessments` | 3 | Covenant breach and early warnings routed to the Disclosure Committee | Covenant / RC-MAR-01 | MIF-3 |
| Scope | `regulatory_scope_register` | 12 | Status of each regime: NFC−, MiFID exemption, DORA, NIS2, AI Act | All | MIF-1, RES-1, RES-2 |
| DORA/NIS2 | `ict_third_party_register` | 9 | Microsoft, TMS, SWIFT and banks, with criticality, location and exit plan | Supervisor | RES-3, RES-6 |
| NIS2 | `nis2_incidents` | 4 | Incident clocks; INC-004's 72-hour notification is overdue | Supervisor / RC-NIS2-01 | RES-4 |
| GDPR | `ropa_register` | 7 | Article 30 record of processing | Policy engine / RC-GDPR-01 | GDPR-2 |
| GDPR/BFL | `retention_schedule` | 9 | Retention per record class: the later of BFL's seven years and EMIR's five years after termination, with crypto-shredding of pseudonym keys | Archive / RC-ACC-01 | GDPR-2, GDPR-3, ACC-2 |
| AI Act | `ai_system_register` | 7 | Provider/deployer role, non-high-risk classification, prohibited uses, PoV and target models, retirement date | All / RC-AI-02 | AI-1, AI-3, AI-6 |
| AI Act | `agent_evaluations` | 36 | Evaluations per agent and model; EVAL-018 and EVAL-022 fail, so promotion is blocked | Release gate / RC-AI-01 | AI-5 |
| AI Act | `ai_literacy_training` | 20 | Art. 4 training for approvers and operators (pseudonymised) | Approval / RC-AI-03 | AI-2 |
| Demo | `compliance_demo_scenarios` | 12 | CMP-01..12: scripted scenarios with the expected agent behaviour | All | — |
| Meta | `table_catalog` | 22 | Description and gap mapping for every table | — | — |

## Demo storyline (suggested)

1. **CMP-03:** a trade with a third-country bank needs a self-report. The agent drafts it under the *entity* LEI, not the group LEI.
2. **CMP-04:** ENT027's LEI has lapsed. The FX agent abstains and the policy engine blocks the trade, instead of booking it under another entity.
3. **CMP-06:** a hedge was designated after execution. Hedge accounting is lost, and RC-IFRS-01 now blocks this from happening again.
4. **CMP-08:** an intercompany loan is priced outside the arm's-length range. It is rejected and re-proposed with a cited benchmark.
5. **CMP-09:** a covenant breach goes only to the Disclosure Committee, not to the daily summary.
6. **CMP-11:** a failed evaluation blocks promotion of a new agent version.
7. **CMP-12:** the agent refuses to score a sole-trader customer.

Everything uses pseudonymised user IDs (`USR-…`). No natural-person data appears.
