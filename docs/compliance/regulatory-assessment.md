# Regulatory and accounting assessment

> ⚠️ This is a design-level gap assessment. It is **not legal, regulatory, tax, accounting or privacy advice**. Group Legal, Group Accounting, the Data Protection Officer (DPO), the CISO and external advisers must confirm scope and sign off each conclusion before production use. Status as at **2 October 2026**.

## 1. Purpose and scope

This document tests the treasury agent platform against the regulations named in the case study, plus two that the assessment found to be material:

| Regime | Instrument | Why it matters to this solution |
|---|---|---|
| EMIR (incl. REFIT and EMIR 3) | Regulation (EU) 648/2012, as amended by 2019/834 and 2024/2987 | The group trades OTC FX forwards and swaps with banks |
| MiFID II / MiFIR | Directive 2014/65/EU, Regulation (EU) 600/2014 | The group deals in financial instruments through bank RFQs |
| DORA | Regulation (EU) 2022/2554 | ICT resilience of financial entities and their providers |
| GDPR | Regulation (EU) 2016/679, Swedish Data Protection Act (2018:218) | Approver identities, audit logs, payee data and AI prompts |
| Swedish accounting | Bokföringslagen (1999:1078), Årsredovisningslagen (1995:1554), BFN and RFR guidance | Treasury events are bookkeeping events for Swedish entities |
| IFRS 9 (and IFRS 7, IFRS 13, IAS 21) | IFRS as adopted by the EU | Hedge accounting, intercompany loans and disclosures |
| **EU AI Act** *(added)* | Regulation (EU) 2024/1689, as amended by the 2026 Digital Omnibus on AI | The platform is an AI system built and put into service by the group |
| **NIS2 / Cybersäkerhetslagen** *(added)* | Directive (EU) 2022/2555, Swedish Cybersecurity Act (2025:1506) | Applies to medium and large manufacturers from 15 January 2026; it, not DORA, is the likely binding ICT-resilience regime |

The assessment assumes a Swedish-headquartered, listed industrial group (a non-financial counterparty) with 60 subsidiaries across Europe, MEA and Asia. Each section records its scope assumption so that Legal can confirm or overturn it.

### How to read each section

1. **Applicability**: does the regime bind the group, and through which entity?
2. **Key requirements**: the obligations that touch treasury data, agents or execution.
3. **How the design responds**: controls already in [the architecture](../treasury-agent-azure-architecture.md).
4. **Synthetic-data evidence**: what the PoV dataset can demonstrate today.
5. **Gaps and actions**: what must change before production.

## 2. Applicability summary

| Regime | Likely status | Binding on | Confidence | Key determinant to confirm |
|---|---|---|---|---|
| EMIR | **Applies** | Every EU entity that enters into derivatives | High | NFC− / NFC+ status from the group clearing-threshold calculation |
| MiFID II | **Indirect** (likely exempt) | Banks that execute the group's trades | Medium | No group entity provides investment services, is a venue member or uses the commodity ancillary-activity test |
| DORA | **Indirect** unless a regulated subsidiary exists | Banks, any captive insurer or licensed payment entity | Medium | Inventory of licensed entities in the group |
| NIS2 (SE) | **Likely applies** | Swedish manufacturing entities above size thresholds | Medium | Sector classification and size of each Swedish entity |
| GDPR | **Applies** | Every EU entity, and non-EU entities that process EU data | High | Which tables contain personal data |
| Swedish accounting | **Applies** | Swedish legal entities | High | Which system is the book of record for each treasury event |
| IFRS 9 | **Applies** (group consolidation) | Group reporting; parent under RFR 2 | High | Whether hedge accounting is elected per hedge programme |
| EU AI Act | **Applies** (minimal or limited risk) | Group as provider and deployer of an internal AI system | Medium-high | That no agent assesses natural persons (credit, employment) |

```mermaid
flowchart LR
    A[Treasury event] --> B{Derivative?}
    B -- Yes --> C[EMIR reporting and risk mitigation]
    B -- Yes --> D[IFRS 9 hedge designation]
    B -- Yes --> E[MiFID II: bank obligations; group exemption evidence]
    A --> F[Bokföringslagen voucher in ERP/TMS]
    A --> G{Personal data?}
    G -- Yes --> H[GDPR controls]
    A --> I{Agent involved?}
    I -- Yes --> J[AI Act transparency, literacy, oversight]
    K[Platform ICT] --> L[NIS2 risk management and incident reporting]
    K --> M[DORA only via regulated subsidiaries or banks]
```

## 3. EMIR

### Applicability

The group is a **non-financial counterparty (NFC)**. It is NFC+ only if its group-wide, non-hedging OTC derivative positions exceed a clearing threshold. For FX, the threshold has been EUR 3 billion gross notional. EMIR 3 changes the calculation: only positions not cleared at an authorised or recognised CCP count, and ESMA is recalibrating the thresholds. **Verify the current thresholds.** Because the group's FX forwards are hedges, they are excluded from the calculation, so **NFC− is the likely status**.

Physically settled FX forwards are derivatives unless they are spot (within the standard settlement period) or **means-of-payment contracts**. The means-of-payment exclusion covers forwards entered into to pay for identifiable goods or services (Commission Delegated Regulation (EU) 2017/565, Article 10). Some commercial hedges may therefore fall outside EMIR. Each hedge programme needs a classification.

### Key requirements

| Area | Requirement | Reference |
|---|---|---|
| Reporting | Report every derivative concluded, modified or terminated to a trade repository by T+1 working day | Art. 9(1) |
| Reporting responsibility | For OTC trades between an FC and an NFC−, the **FC is solely responsible and legally liable** for reporting both sides. The NFC− must supply details the FC cannot reasonably hold. The NFC− may elect to report itself | Art. 9(1a)–(1b) |
| ETDs | Exchange-traded derivatives are not delegated; each counterparty reports or delegates its own | Art. 9(1) |
| Intragroup | EMIR 3 exempts intragroup derivatives involving an NFC from reporting, subject to conditions. Third-country group entities must not be on EU AML, tax or high-risk lists | Art. 9(1), as amended by 2024/2987 |
| Data standard | REFIT: 203 fields, ISO 20022 XML, mandatory LEI, UTI and UPI, lifecycle events (`NEWT`, `MODI`, `CORR`, `TERM`, `EROR`, `REVI`, `VALU`, `MARU`, `POSC`), live since 29 April 2024 | Delegated Reg. (EU) 2022/1855; Implementing Reg. (EU) 2022/1860 |
| Timely confirmation | NFC−: confirm non-cleared OTC trades by the end of the second business day | Art. 11(1)(a); Delegated Reg. (EU) 149/2013 Art. 12 |
| Portfolio reconciliation | NFC−: quarterly if more than 100 outstanding trades with a counterparty, otherwise annually | Delegated Reg. 149/2013 Art. 13 |
| Dispute resolution | Documented procedures to identify, record and monitor disputes | Delegated Reg. 149/2013 Art. 15 |
| Compression | Analyse compression twice a year if 500 or more non-cleared trades with one counterparty | Delegated Reg. 149/2013 Art. 14 |
| Valuation and margin | Daily mark-to-market and margin exchange apply to FC and NFC+ only | Art. 11(2)–(3) |
| Active account | Applies to FC and NFC+ above thresholds for specified classes, not to NFC− | Art. 7a (EMIR 3) |
| LEI | Every counterparty needs a valid, renewed LEI | Art. 9; REFIT |
| Record keeping | Keep records of every derivative for at least five years after termination | Art. 9(2) |

### Implication for the design

This finding changes the design. As NFC−, the group **does not normally submit OTC reports**. The banks do. The Regulatory Reporting Agent's main job is therefore to:

1. Provide the NFC-only fields to each bank (for example, the "directly linked to commercial activity or treasury financing" flag).
2. **Reconcile the banks' reports against the group's own trade records**, using TR access or bank-provided extracts, and raise break cases.
3. Draft and validate reports only where the group itself is responsible: ETDs, non-exempt intragroup trades, or an opt-out from delegated reporting.
4. Evidence timely confirmation, portfolio reconciliation and dispute resolution.

### How the design responds

- The deterministic EMIR validator checks schema and completeness ([deployment plan §6.2](../../.azure/deployment-plan.md)).
- The `Draft → Validated → Approved → Submitted → Acknowledged/Reconciled` state machine handles rejections as correction cases, not silent changes (architecture §9).
- Only confirmed and reconciled trades feed regulatory output.
- Immutable storage keeps trade payload hashes, acknowledgements and EMIR outputs (`.azure/infrastructure-plan.json`).

### Synthetic-data evidence

`emir_reports.csv` holds 17 illustrative fields per trade (UTI, LEIs, action and event type, notional, valuation, validation status), linked to `fx_trades` and `hedge_proposals`. This demonstrates lineage from exposure → proposal → trade → report, but not REFIT completeness.

### Gaps and actions

| ID | Gap | Action | Owner | Phase |
|---|---|---|---|---|
| EMIR-1 | Counterparty status (NFC−/NFC+) not calculated | Add a deterministic group clearing-threshold calculation, excluding hedges, with annual evidence | Treasury, Legal | Pilot |
| EMIR-2 | Agent designed to *submit* reports | Reframe the agent as bank-report **reconciliation** plus self-reporting only for ETDs and non-exempt intragroup trades | Architecture | Pilot |
| EMIR-3 | 17 of 203 REFIT fields modelled | Extend the synthetic schema and validator to the REFIT field set, UPI and lifecycle events | Platform | Pilot |
| EMIR-4 | No confirmation, portfolio reconciliation or dispute data | Add `trade_confirmations`, `portfolio_reconciliations` and `emir_disputes` tables and controls | Treasury Ops | Pilot |
| EMIR-5 | No means-of-payment or intragroup classification | Add `emir_scope_classification` per trade with rationale and approver | Legal | Pilot |
| EMIR-6 | LEI lifecycle not tracked | Add LEI and renewal date to `entities`; alert 60 days before lapse | Treasury Ops | PoV |

## 4. MiFID II / MiFIR

### Applicability

MiFID II regulates firms that provide investment services. The group is likely **exempt**:

- **Article 2(1)(d)**: persons dealing on own account in non-commodity financial instruments, unless they are market makers, venue members, high-frequency traders or execute client orders.
- **Article 2(1)(b)**: investment services provided only to group companies.
- **Article 2(1)(j)**: the ancillary-activity exemption, **only relevant if the group also trades commodity derivatives** (for example, metals or power hedges in an industrial group). This needs a separate annual test.

The group is still affected indirectly. It is a **per se professional client** of its banks (MiFID II Annex II: two of balance sheet ≥ EUR 20 m, turnover ≥ EUR 40 m, own funds ≥ EUR 2 m). Banks owe it best execution where it legitimately relies on them, report transactions under MiFIR Art. 26, and record communications. Banks need the group's LEI to trade ("no LEI, no trade").

### Key requirements touching the solution

| Area | Requirement | Applies to group? |
|---|---|---|
| Exemption evidence | Documented, periodically reviewed legal determination of the exemption | Yes (good governance) |
| Best execution | Art. 27; evidence of quotes and execution quality | Banks; group policy evidence is good practice |
| Record keeping and recording | Art. 16(6)–(7) order, decision and communication records | Banks; group only if not exempt |
| Clock synchronisation | RTS 25 traceable UTC timestamps | Banks; adopt as good practice |
| Transaction reporting | MiFIR Art. 26 | Banks |
| Market abuse (adjacent) | MAR Art. 17 public disclosure of inside information by listed issuers | **Yes, if listed.** A covenant breach can be inside information |

### How the design responds

- The deterministic RFQ service requests and timestamps quotes from approved banks. **The agent cannot select or alter dealer responses** (architecture §7.2).
- The Treasurer sees the complete quote set, an independent mid benchmark and a spread estimate before approval, which is strong execution-quality evidence.
- Approval is bound to the exact quote ID, amount and expiry.
- An execution kill switch exists.

### Gaps and actions

| ID | Gap | Action | Owner | Phase |
|---|---|---|---|---|
| MIF-1 | Exemption not formally determined | Legal memo per trading entity; annual review; record it in `regulatory_scope_register` | Legal | Pilot |
| MIF-2 | Commodity hedging out of scope of the PoV | Confirm whether commodity derivatives exist; if so, run the ancillary-activity test | Legal, Treasury | Pilot |
| MIF-3 | Covenant alerts not linked to disclosure | Route covenant breaches and material early warnings to the disclosure committee for MAR assessment | Treasury, IR | Pilot |
| MIF-4 | Timestamps are not specified as UTC-traceable | Require NTP-synchronised UTC timestamps on RFQ, approval and execution events | Platform | PoV |

## 5. DORA, with NIS2 as the binding resilience regime

### Applicability

DORA (in force since 17 January 2025) applies to **financial entities** (Art. 2): banks, investment firms, insurers, payment and e-money institutions, and others. An industrial group's treasury is **not in scope**, unless the group owns a regulated subsidiary such as a **captive (re)insurer**, a payment institution or a licensed in-house bank. Each such entity would have to run its ICT risk framework, register of information, incident reporting and resilience testing for any function that uses this platform.

Two indirect effects remain:

1. **Banks are in scope.** Their DORA controls shape bank API onboarding, certificates, incident communication and connectivity testing.
2. **Microsoft Ireland Operations Limited was designated a critical ICT third-party provider (CTPP) by the ESAs on 18 November 2025.** This brings Microsoft under direct ESA oversight. It is useful assurance, but it does not transfer the group's own obligations.

**NIS2 is the likelier binding regime.** Sweden's Cybersecurity Act (2025:1506) has applied since **15 January 2026**. Manufacturing (NIS2 Annex II) is covered for medium and large entities. The treasury platform is part of the entity's network and information systems.

### Key requirements

| Area | NIS2 / Cybersäkerhetslagen | DORA equivalent (benchmark) |
|---|---|---|
| Governance | Management body approves and oversees cyber risk measures; personal accountability and training (Art. 20) | Art. 5 |
| Risk management | Art. 21 measures: risk analysis, incident handling, business continuity and backup, supply-chain security, secure development, access control, MFA, cryptography | Arts. 6–16 |
| Incident reporting | 24-hour early warning, 72-hour notification, final report within one month (Art. 23) | Arts. 17–23 |
| Supply chain | Assess supplier security and contractual controls | Arts. 28–30, register of information |
| Testing | Assess effectiveness of measures | Arts. 24–27 |
| Registration | Register with the competent authority (portal opened 2 February 2026) | n/a |

### How the design responds

- Zone-redundant deployment, an optional standby DR region, and documented RTO/RPO per component ([ADR 0004](../decisions/0004-zone-redundancy-and-optional-dr-region.md)).
- Private endpoints, Entra ID with PIM, MFA and Conditional Access, managed identities, Key Vault with purge protection, Sentinel and Defender (architecture §10).
- Immutable, dual-region evidence storage.
- An execution kill switch and `UnknownExecutionState` reconciliation that prevents blind retries.

### Gaps and actions

| ID | Gap | Action | Owner | Phase |
|---|---|---|---|---|
| RES-1 | Licensed-entity inventory unknown | Confirm whether any group entity is a DORA financial entity | Legal | Pilot |
| RES-2 | NIS2 scope not assessed | Classify Swedish entities; register if in scope; include the platform in the NIS2 risk register | CISO | Pilot |
| RES-3 | No ICT third-party register | Add `ict_third_party_register` (provider, service, function, criticality, location, subcontractors, exit plan) covering Microsoft, banks, TMS and SWIFT bureau | CISO, Procurement | Pilot |
| RES-4 | Incident clock not wired | Map Sentinel incidents to the 24/72-hour reporting workflow, with a treasury-specific playbook | CISO | Production |
| RES-5 | Recovery not tested | Run and evidence restore, zone-failure and region-failover drills; record results | Platform | Production |
| RES-6 | No exit plan | Document Fabric, Foundry and Azure exit and data-portability strategy | Architecture | Production |

## 6. GDPR

### Applicability

Treasury data is mostly corporate, but personal data is present:

| Data | Personal data | Example in synthetic data |
|---|---|---|
| Approver, requester and operator identities | Yes | `approvals.requested_by`, `audit_log.actor` |
| Bank account signatories and mandates | Yes | Not modelled |
| Payee and payer names in bank transactions | Sometimes (sole traders, employees, payroll) | `bank_transactions.counterparty`, `reference` |
| Supplier and customer IDs | Sometimes (sole traders) | `ap_open_items.supplier_id`, `ar_open_items.customer_id` |
| Agent prompts, completions and telemetry | Can contain any of the above | Not modelled |
| Guarantee beneficiaries | Rarely | `guarantees.beneficiary` |

Agents do **not** make decisions with legal or similarly significant effects on individuals, so Art. 22 (automated decision-making) does not apply. That must stay true; see AI-3.

### Key requirements

| Area | Requirement | Reference |
|---|---|---|
| Principles | Purpose limitation, minimisation, accuracy, storage limitation, integrity and accountability | Art. 5 |
| Lawful basis | Legal obligation (accounting, EMIR retention); legitimate interests (treasury operations, security logging) with a balancing test | Art. 6(1)(c), (f) |
| Transparency | Inform employees and approvers how their actions are logged and used | Arts. 13–14 |
| Privacy by design | Minimise personal data reaching agents and logs | Art. 25 |
| Processors | Microsoft Products and Services DPA; bank and TMS agreements | Art. 28 |
| Records of processing | Article 30 record for the platform | Art. 30 |
| Security and breach | Appropriate security; notify IMY within 72 hours | Arts. 32–34 |
| DPIA | Required where high risk. "Innovative technology" (AI) is one EDPB criterion; screening needed | Art. 35; IMY DPIA list |
| Transfers | EU Data Boundary and Data Zone keep processing in the EU; any support access or non-EU subsidiary access needs Chapter V mechanisms (EU–US Data Privacy Framework, SCCs) | Arts. 44–49 |
| Erasure | The legal-obligation exemption supports retention of audit evidence | Art. 17(3)(b) |

### How the design responds

- Agents receive governed Gold views, not raw finance tables (CTL-03).
- Logs exclude account numbers, payment payloads and prompts (architecture §10).
- Data Zone Standard model deployments only; Global deployments excluded for restricted data.
- External narrative fields (remittance text, invoice descriptions) are fenced before grounding, which also limits personal data exposure.
- IBANs are masked (`bank_accounts.iban_masked`).

### Gaps and actions

| ID | Gap | Action | Owner | Phase |
|---|---|---|---|---|
| GDPR-1 | No DPIA | Run a DPIA screening; complete a full DPIA if payroll or employee data flows through bank transactions | DPO | Pilot |
| GDPR-2 | No Article 30 record or retention schedule | Add `ropa_register` and `retention_schedule` tables; tag Purview classifications | DPO | Pilot |
| GDPR-3 | Immutable store vs minimisation | **Pseudonymise** identities in immutable evidence (store a keyed hash). Keep the identity mapping in a mutable, access-controlled table that can be crypto-shredded when retention ends | Architecture | Pilot |
| GDPR-4 | Payroll lines reach Silver/Gold | Classify salary transactions in Silver; aggregate or exclude them from agent-visible views | Platform | Pilot |
| GDPR-5 | Foundry abuse monitoring can retain prompts for up to 30 days | Apply for **modified abuse monitoring**; confirm storage geography | Platform | Pilot |
| GDPR-6 | Non-EU subsidiaries exporting data to Sweden | Complete the country assessments already flagged in the jurisdiction register (GAP-07), e.g. China PIPL | Legal | Pilot |

## 7. Swedish accounting

### Applicability

Every Swedish legal entity must keep accounts under **Bokföringslagen (BFL)**. Treasury events are bookkeeping events (*affärshändelser*): FX trades, intercompany loans, interest, fees and guarantees. The group's consolidated accounts follow IFRS (with RFR 1), the parent follows RFR 2, and Swedish subsidiaries typically follow K3 (BFNAR 2012:1).

### Key requirements

| Area | Requirement | Reference |
|---|---|---|
| Book of record | Bookkeeping events must be recorded in a system that meets BFL. **The platform is not the book of record.** The ERP or TMS is | BFL ch. 4–5 |
| Vouchers | Each event needs a voucher showing date, what it concerns, amount and counterparty | BFL ch. 5 §§6–7 |
| Corrections | Corrections must show who made them and when; no overwriting | BFL ch. 5 §5 |
| System documentation | Document the system and keep a processing history (*systemdokumentation*, *behandlingshistorik*) | BFL ch. 5 §11 |
| Retention | Keep accounting information for **seven years** after the end of the calendar year in which the financial year ended | BFL ch. 7 §2 |
| Form and location | Since 1 July 2024, information may be kept electronic-only once securely transferred. **Main rule: archive in Sweden.** Storage abroad is allowed only under conditions | BFL ch. 7, as amended in 2024 |
| Annual reports | ÅRL governs Swedish annual reports | ÅRL |
| Transfer pricing *(adjacent)* | Intercompany loans must be on arm's-length terms; interest deduction limits apply (EBITDA rule and targeted intragroup debt rules) | Inkomstskattelagen ch. 14 §19, ch. 24; OECD TPG ch. X |

### How the design responds

- The architecture keeps authoritative vouchers in the approved ERP/TMS archive. Fabric is analytical, not statutory (architecture §9).
- Only TMS-confirmed actions update Fabric; corrections create cases, never in-place edits.
- Immutable evidence and the workflow ledger provide the processing history for agent-originated events: prompt template, model version, grounding references, tool calls and output hash.
- Primary hosting in **Sweden Central** keeps archives in Sweden.

### Gaps and actions

| ID | Gap | Action | Owner | Phase |
|---|---|---|---|---|
| ACC-1 | **DR region may sit outside Sweden** | If the optional DR region is adopted, prefer **Sweden South**. Otherwise confirm the BFL conditions for storing accounting information abroad ([ADR 0004](../decisions/0004-zone-redundancy-and-optional-dr-region.md)) | Group Accounting | Pilot |
| ACC-2 | Retention not set on evidence stores | Set immutability retention of at least seven years plus the calendar-year tail; align it with EMIR's five years after termination (the longer applies) | Platform | Pilot |
| ACC-3 | No system documentation for agent-originated postings | Publish system documentation describing how a proposal becomes a TMS voucher | Architecture | Production |
| ACC-4 | Funding proposals lack transfer-pricing evidence | Add `tp_benchmark_rate`, `tp_method` and `tp_documentation_ref` to `funding_proposals`; the policy engine rejects non-arm's-length rates | Tax, Treasury | Pilot |
| ACC-5 | Interest-deduction impact not modelled | Flag proposals that push Swedish entities' net interest above deductible limits. Partly closed by `GR-THINCAP-01` (debt/equity and EBITDA-interest checks against Gold `entity_financials`, thresholds illustrative) ([ADR 0015](../decisions/0015-deterministic-funding-guardrails.md)) | Tax | Production |

### Funding guardrails (GR-*)

Beyond RC-TP-01 and RC-TP-02, nine deterministic funding guardrails (credit headroom, sanctions and jurisdiction, Gold-backed transfer pricing, thin capitalisation, solvency floor, payables anomalies, FX VaR, daily cap and fail-closed data) are enforced in the policy engine and again before execution. See [ADR 0015](../decisions/0015-deterministic-funding-guardrails.md) and [regulatory-checks.json](../../src/control-plane/policy/regulatory-checks.json). Gap IDs GR-1 to GR-8 are mapped there. Thresholds are illustrative and need Tax, Legal and Treasury confirmation; the facility and statutory data are synthetic.

| Gap | Finding | Required action | Owner | Phase |
|---|---|---|---|---|
| GR-1 | Credit headroom and board authority were not enforced | `GR-CREDIT-01` checks an Active facility and remaining headroom from Gold `intercompany_facility`; replace synthetic data with the ERP credit register | Treasury | Pilot |
| GR-2 | No sanctions or currency whitelist on funding | `GR-JURIS-01` blocks sanctioned and restricted jurisdictions and non-whitelisted currencies; add live sanctions screening | Legal, Compliance | Production |
| GR-3 | Transfer pricing trusted agent values; thin capitalisation not modelled | `GR-TP-01` cross-checks Gold `tp_benchmark`; `GR-THINCAP-01` tests debt/equity and EBITDA interest | Tax | Pilot |
| GR-4 | No solvency floor on borrowers | `GR-SOLVENCY-01` routes borrowers below 50% equity to share capital (Companies Act ch. 25); needs audited statutory accounts | Legal, Group Accounting | Production |
| GR-5 | No fraud or anomaly check on the funding need | `GR-ANOMALY-01` tests payables due in 14 days for exceptions, duplicates, holds and spikes; production adds a statistical model and live AP | Treasury, Internal Control | Production |
| GR-6 | FX risk of foreign-currency loans not limited | `GR-FXVAR-01` limits 10-day 99% parametric VaR on unhedged exposure | Treasury | Pilot |
| GR-7 | Small loans could be chained under the delegated limit | `GR-DAILY-01` caps autonomous funding per borrower per day; Tier 2 alert above SEK 2.5m | Treasury | Pilot |
| GR-8 | Missing reference data could be treated as a pass | `GR-DATA-01` fails closed in the policy engine and pre-execution | Platform | Pilot |

## 8. IFRS 9 (with IFRS 7, IFRS 13 and IAS 21)

### Applicability

The consolidated accounts apply IFRS 9 in full. Hedge accounting (chapter 6) is **elective, per hedge relationship**, but any relationship designated must meet the qualifying criteria from inception.

### Key requirements

| Area | Requirement | Reference |
|---|---|---|
| Qualifying criteria | Eligible items and instruments; **formal designation and documentation at inception**; effectiveness requirements | IFRS 9 6.4.1 |
| Documentation content | Risk management objective and strategy, hedged item, hedging instrument, risk hedged, effectiveness method, sources of ineffectiveness, hedge ratio | 6.4.1(b) |
| Effectiveness | Economic relationship; credit risk does not dominate; hedge ratio matches the quantities actually used | 6.4.1(c) |
| Forecast transactions | Must be **highly probable** | 6.3.3 |
| Intragroup items | Generally not eligible in consolidated accounts. Exceptions: FX risk on intragroup monetary items not fully eliminated, and highly probable forecast intragroup transactions in a foreign currency that affect consolidated profit or loss | 6.3.5–6.3.6 |
| Hedge types | Cash flow (OCI reserve), fair value, **net investment in foreign operations** | 6.5.2, 6.5.11, 6.5.13 |
| Forward points | Option to account for the forward element as a cost of hedging | 6.5.16 |
| Rebalancing and discontinuation | Rebalance to keep the hedge ratio; no voluntary de-designation while the objective is unchanged | 6.5.5–6.5.6 |
| Intercompany loans (separate accounts) | Classification (SPPI, business model) and expected credit loss | Ch. 4, 5.5; RFR 2 exemptions |
| Fair value | FX forwards are typically Level 2 | IFRS 13 |
| Disclosures | Hedge accounting, liquidity and market-risk sensitivity | IFRS 7 21A–24G, 39–40 |
| FX translation | Monetary items and foreign operations across 25 currencies | IAS 21 |

### Why this matters to the agents

- **The Cash Forecast Agent supports the "highly probable" assertion.** Forecast accuracy evidence from Fabric ML backtesting (architecture §5.2) is direct audit evidence for cash flow hedges. A history of forecast transactions failing to occur undermines future designations.
- **The FX Hedging Agent should propose the hedge accounting treatment** (hedge type, hedged item reference, risk component, hedge ratio), not just the trade. A deterministic hedge accounting engine, typically in the TMS, performs effectiveness testing and journal entries.
- **The Intercompany Funding Agent creates IAS 21 exposures.** Foreign-currency intragroup loans give FX differences that survive consolidation. They can be hedged items under 6.3.6, or form part of a net investment.
- Internal derivatives between the treasury centre and subsidiaries are eliminated on consolidation. Group-level designation must reference the **external** bank trade.

### How the design responds

- The architecture lists the designation, effectiveness, rebalancing and discontinuation evidence to be stored (architecture §9).
- Every hedge proposal carries the underlying exposure, the policy band and the rationale, and the deterministic engine recalculates hedge ratios.
- `hedge_proposals.target_hedge_ratio` and `rationale`, linked to `fx_exposures` and `fx_trades`, give the start of a designation trail.

### Gaps and actions

| ID | Gap | Action | Owner | Phase |
|---|---|---|---|---|
| IFRS-1 | No designation record | Add `hedge_designations` (relationship ID, type, hedged item, instrument, risk component, ratio, method, designation timestamp, approver) created **before or at** trade date | Group Accounting | Pilot |
| IFRS-2 | No effectiveness or ineffectiveness evidence | Add `hedge_effectiveness_tests` with method, result and ineffectiveness amounts per period | Group Accounting | Pilot |
| IFRS-3 | "Highly probable" not evidenced | Publish forecast-accuracy-by-horizon from Fabric ML as a governed Gold product, linked to each designation | Treasury, Data | Pilot |
| IFRS-4 | No OCI or journal evidence | Integrate the TMS hedge accounting module; Fabric stores the evidence, not the journals | Group Accounting | Production |
| IFRS-5 | Net investment hedging not modelled | Decide whether net investment hedges are in scope for the 25 currencies | Group Accounting | Pilot |
| IFRS-6 | Intercompany loan expected credit loss not modelled | Confirm the RFR 2 policy; add an ECL stage to intercompany loans if required | Group Accounting | Production |

## 9. EU AI Act

### Applicability

The group **develops and puts into service an AI system under its own name for internal use**, which makes it a **provider** (Art. 3(3)). It is also a **deployer** (Art. 3(4)). OpenAI and Mistral, via Microsoft, are providers of the underlying general-purpose AI (GPAI) models and carry the GPAI obligations, which have applied since 2 August 2025.

**Risk classification:** corporate treasury is not an Annex III use case. Annex III covers, among others, the creditworthiness of **natural persons**, employment decisions and access to essential services. The platform is therefore **not high-risk**, provided agents never assess individuals.

**Timeline:**

| Date | Obligation |
|---|---|
| 2 February 2025 | Prohibited practices (Art. 5) and **AI literacy (Art. 4)** apply |
| 2 August 2025 | GPAI model obligations apply to model providers |
| 2 August 2026 | **Transparency obligations (Art. 50) apply** |
| 2 December 2027 | Annex III high-risk obligations (deferred from August 2026 by the 2026 Digital Omnibus on AI) |

### Key requirements

| Area | Requirement | Reference |
|---|---|---|
| AI literacy | Staff who operate or rely on the system have sufficient AI literacy | Art. 4 |
| Transparency | People interacting with an AI system are told so, unless it is obvious. Providers of generative systems mark outputs in a machine-readable way | Art. 50(1)–(2) |
| Prohibited practices | None relevant, but confirm | Art. 5 |
| Voluntary codes | High-risk-style controls may be applied voluntarily | Art. 95 |

### How the design responds

The design already exceeds what a non-high-risk system requires, which positions it well if scope ever changes:

- **Human oversight by design:** agents propose; deterministic services execute; treasurer approval above thresholds ([ADR 0001](../decisions/0001-agents-propose-deterministic-services-execute.md)).
- **Logging and traceability:** prompt template, model, grounding references, tool calls and output hash.
- **Robustness:** JSON-schema tool validation, prompt-injection fencing, tool allowlists, a kill switch.
- **Data governance:** governed Gold views and a reconciliation gate before Gold ([ADR 0002](../decisions/0002-fabric-medallion-with-reconciliation-gate.md)).
- **Model governance:** pinned model versions on EU Data Zone deployments.

### Gaps and actions

| ID | Gap | Action | Owner | Phase |
|---|---|---|---|---|
| AI-1 | No formal classification record | Record the provider/deployer role, the non-high-risk classification and its rationale in an `ai_system_register` | Legal, Model Risk | PoV |
| AI-2 | AI literacy not evidenced | Train treasurers, approvers and operators; record completion | Treasury, HR | Pilot |
| AI-3 | Scope-creep risk | Add a design guardrail: no agent may score, rank or decide on natural persons (for example, sole-trader customers' credit in AR). Any such change triggers reclassification | Architecture | PoV |
| AI-4 | Art. 50 transparency | Label agent-generated content in the Treasurer portal, reports and EMIR drafts; add machine-readable provenance metadata | Platform | Pilot |
| AI-5 | No model evaluation evidence | Run and retain evaluations per agent and model version (groundedness, schema adherence, policy adherence, refusal behaviour) before promotion | Model Risk | Pilot |
| AI-6 | Model retirement | Track model retirement dates; re-evaluate before each forced upgrade (earliest: `gpt-5.4-mini` retires 21 September 2027; `gpt-6-sol` 11 March 2028) | Platform | Pilot |

## 10. Cross-cutting conflicts and how the design resolves them

| Tension | Resolution |
|---|---|
| GDPR minimisation and erasure **vs** BFL seven-year and EMIR five-year retention | Retention is lawful under Art. 6(1)(c) and 17(3)(b). Pseudonymise identities in immutable stores and crypto-shred the mapping at end of retention (GDPR-3) |
| Immutable evidence **vs** BFL corrections | Corrections are new, linked records; nothing is overwritten. This satisfies both regimes |
| DR region for resilience **vs** BFL archiving in Sweden **vs** GDPR transfers | Prefer Sweden South for DR; any other EU region needs a BFL check. Non-EU regions are excluded |
| AI explainability **vs** logging minimisation | Log references and hashes, not full prompts. Keep full evidence in the access-controlled immutable store, not in application logs |
| Autonomous execution (L3) **vs** IFRS 9 designation at inception | Autonomous trades must carry the designation **before** execution. The policy engine blocks hedge-accounted trades without one |
| EMIR delegated reporting **vs** group accountability | The bank reports; the group reconciles and keeps evidence. Responsibility is delegated, but data quality is still the group's problem |

## 11. Consolidated priorities

| Priority | Actions |
|---|---|
| **Before the PoV demo** (low effort, high credibility) | EMIR-6, MIF-4, AI-1, AI-3 |
| **Before pilot** (needed for real data) | EMIR-1, EMIR-2, EMIR-5, MIF-1, RES-1, RES-2, GDPR-1, GDPR-3, GDPR-5, ACC-1, ACC-2, ACC-4, IFRS-1, IFRS-3, AI-2, AI-5 |
| **Before production** | All remaining actions, plus legal sign-off of every applicability conclusion in §2 |

These actions extend the existing high-level register in [`data/synthetic_treasury/Regulatory_Classification`](../../data/synthetic_treasury/Regulatory_Classification/README.md) (GAP-01 to GAP-10 and CTL-01 to CTL-15).

## 12. Synthetic data needed to demonstrate compliance

These tables are now generated in the [compliance evidence package](../../data/synthetic_treasury/Compliance_Evidence/README.md) by `scripts/generate_compliance_evidence.py`. They let the PoV *show*, not just describe, the controls:

| Table | Demonstrates |
|---|---|
| `lei_register`, `emir_scope_classification`, `clearing_threshold_monitor` | LEI lifecycle, NFC− status and who reports each trade |
| `bank_emir_reports`, `emir_reconciliation_breaks`, `trade_confirmations`, `portfolio_reconciliations`, `emir_disputes` | NFC− obligations and bank-report reconciliation |
| `forecast_accuracy_evidence`, `hedge_designations`, `hedge_effectiveness_tests` | IFRS 9 highly-probable evidence, designation at inception and effectiveness |
| `funding_tp_evidence`, `inside_information_assessments` | Transfer pricing, interest deduction, IAS 21 and MAR routing |
| `regulatory_scope_register` | Legal determinations for MiFID II, DORA, NIS2 and the AI Act |
| `ict_third_party_register`, `nis2_incidents` | NIS2 supply chain, DORA-style register and incident clocks |
| `ropa_register`, `retention_schedule` | GDPR accountability and BFL/EMIR retention |
| `ai_system_register`, `agent_evaluations`, `ai_literacy_training` | AI Act classification, model-risk evidence and Art. 4 literacy |
| `compliance_demo_scenarios` | Scripted scenarios CMP-01..12 with the expected agent behaviour |

### 12.1 Design response and status

[ADR 0005](../decisions/0005-regulatory-controls-by-design.md) responds to the gaps in two layers. Agents follow the [shared regulatory guardrails](../../src/agents/shared/regulatory-guardrails.md) and emit the [proposal schema](../../src/agents/schemas/proposal.schema.json). The policy engine then independently runs the [regulatory checks](../../src/control-plane/policy/regulatory-checks.json); the agent's own view never passes a check.

| Rule | Gaps addressed | Control |
|---|---|---|
| RC-SCHEMA-01 | AI-4 | Proposal schema with regulatory context and AI provenance |
| RC-EMIR-01 | EMIR-2, EMIR-5 | Recalculated reporting responsibility; Regulatory agent reframed to reconciliation |
| RC-EMIR-02 | EMIR-2, EMIR-3 | Entity LEI, not group LEI, as reporting counterparty |
| RC-EMIR-03 | EMIR-6 | LEI lifecycle check and renewal alert |
| RC-EMIR-04 | EMIR-1 | Group clearing-threshold monitor |
| RC-EMIR-05 | EMIR-4 | Confirmation, portfolio reconciliation and dispute timeliness |
| RC-MIF-01, RC-MIF-02 | MIF-1, MIF-2, MIF-4 | Instrument allowlist; UTC clock synchronisation |
| RC-MAR-01 | MIF-3 | Covenant warnings routed only to the Disclosure Committee |
| RC-IFRS-01..03 | IFRS-1, IFRS-2, IFRS-3 | Designation before execution; highly-probable test; rebalancing review |
| RC-TP-01, RC-TP-02 | ACC-4, ACC-5 | Arm's-length range; interest-deduction flag |
| RC-ACC-01 | ACC-1, ACC-2 | Version-level immutable retention; archive copy stays in Sweden |
| RC-GDPR-01 | GDPR-3, GDPR-4 | Pseudonymisation; payroll excluded |
| RC-AI-01..03 | AI-2, AI-3, AI-5, AI-6 | Evaluation gate; no natural-person decisions; approver AI literacy |
| RC-NIS2-01 | RES-2, RES-4 | Incident clocks and escalation |

Status: designed and evidenced in synthetic data; not yet deployed. Gaps owned by Legal, Tax or the Board (for example legal determinations, threshold sign-off and DPIA) remain open until those owners sign off.

## 13. Decisions required

1. NFC− or NFC+ status, and whether any entity opts out of delegated reporting.
2. Whether any group entity is a DORA financial entity, and whether Swedish entities are NIS2 entities.
3. Whether the group trades commodity derivatives (MiFID II ancillary-activity test).
4. Which hedge programmes use hedge accounting, including net investment hedges.
5. DR region choice given BFL archive location (with ADR 0004).
6. DPIA outcome and the modified abuse-monitoring application.
7. AI Act classification sign-off and the owner of the AI system register.

## 14. Sources

| Regime | Source |
|---|---|
| EMIR | [ESMA EMIR reporting](https://www.esma.europa.eu/data-reporting/emir-reporting); [Regulation (EU) 2024/2987 (EMIR 3)](https://eur-lex.europa.eu/eli/reg/2024/2987/oj) |
| MiFID II | [Directive 2014/65/EU](https://eur-lex.europa.eu/eli/dir/2014/65/oj); [ESMA record-keeping guidelines](https://www.esma.europa.eu/document/guidelines-transaction-reporting-order-record-keeping-and-clock-synchronisation-under-mifid) |
| DORA | [Regulation (EU) 2022/2554](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32022R2554); [Microsoft Learn: DORA](https://learn.microsoft.com/en-us/compliance/dora/dora-what-is-dora) |
| NIS2 | [Directive (EU) 2022/2555](https://eur-lex.europa.eu/eli/dir/2022/2555/oj) |
| GDPR | [IMY: transfers to third countries](https://www.imy.se/en/organisations/data-protection/this-applies-accordning-to-gdpr/transfer-of-data-to-a-third-country/); [Microsoft Foundry data privacy](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy) |
| Swedish accounting | [BFN](https://www.bfn.se/); [Skatteverket: räkenskapsinformation och arkivering](https://www4.skatteverket.se/rattsligvagledning/edition/2024.5/324687.html) |
| IFRS 9 | [IFRS Foundation: IFRS 9](https://www.ifrs.org/issued-standards/list-of-standards/ifrs-9-financial-instruments/) |
| EU AI Act | [Regulation (EU) 2024/1689](https://eur-lex.europa.eu/eli/reg/2024/1689/oj) |

Facts most likely to change, which must be re-verified before sign-off: EMIR 3 clearing thresholds and RTS, AI Act Digital Omnibus dates, the Swedish NIS2 competent authority and registration rules, and BFL conditions for storing accounting information abroad.
