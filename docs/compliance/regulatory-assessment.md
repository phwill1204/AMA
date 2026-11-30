# Regulatory and accounting assessment

> ⚠️ This is a design-level assessment. It is **not legal, regulatory, tax, accounting or privacy advice**. Group Legal, Group Accounting, the Data Protection Officer (DPO), the CISO and external advisers must confirm scope and sign off each conclusion before production use. Status as at **24 November 2026**.

## 1. Purpose and scope

This document explains which regulations matter to the treasury agent platform, what each one means in plain terms, and how the production design meets it. It covers the regulations named in the case study, plus the EU AI Act and NIS2, which turned out to matter.

Assumptions Group Legal must confirm: the group is a Swedish manufacturer with about 60 subsidiaries across Europe, MEA and Asia, and is not itself a financial institution. Whether it is **listed**, whether it reports under IFRS or the Swedish K3 rules, and whether any subsidiary is a licensed financial entity are **not yet confirmed**. Several answers below depend on them.

| Regime | Instrument | What it means | Relevant to the solution? |
|---|---|---|---|
| EMIR (incl. REFIT and EMIR 3) | Regulation (EU) 648/2012, as amended by 2019/834 and 2024/2987 | Rules for anyone trading OTC derivatives such as FX forwards and swaps: report them, confirm them promptly, reconcile them and keep records for 5 years | **Yes, directly.** The group trades FX forwards and swaps with banks. Its status as a small or large derivative user decides who reports and whether clearing applies |
| MiFID II / MiFIR | Directive 2014/65/EU, Regulation (EU) 600/2014 | Rules for firms that provide investment services or trade financial instruments for clients | **Mostly indirect.** The banks carry these duties. The group is likely exempt because it only hedges its own risk, but must be able to show it does not trade speculatively or for others |
| DORA | Regulation (EU) 2022/2554 | Digital resilience rules for financial entities (banks, insurers, payment institutions) and their ICT providers | **Only through a regulated entity.** It does not bind an ordinary manufacturer. It would apply if a licensed in-house bank, payment entity or captive insurer uses the platform |
| NIS2 / Cybersäkerhetslagen | Directive (EU) 2022/2555, Swedish Cybersecurity Act (2025:1506) | Cybersecurity risk management and incident reporting for medium and large entities in listed sectors | **Possibly.** It depends on each Swedish entity's sector (for example manufacturing) and size. Treated as in scope until Legal confirms otherwise |
| GDPR | Regulation (EU) 2016/679, Swedish Data Protection Act (2018:218) | Protects personal data: lawful use, minimisation, security, access rights and limits on transfers outside the EU | **Yes, where personal data are present.** Approver identities, audit logs, sole-trader payees, payroll lines and AI prompts can all contain personal data. It does not require data to stay in the EU, but transfers need a legal basis |
| Swedish accounting | Bokföringslagen (1999:1078), Årsredovisningslagen (1995:1554), BFN and RFR guidance | Every business event needs a proper voucher and booking, and accounting records must be kept in a stated form for 7 years | **Yes, for Swedish entities.** An executed trade or loan is a bookkeeping event. The platform must support the book of record, not replace it |
| IFRS 9 (and IFRS 7, IFRS 13, IAS 21) | IFRS as adopted by the EU | How hedges, intercompany loans and financial risks are measured and disclosed. Hedge accounting needs documentation when the hedge starts | **Yes, if the group reports under IFRS and elects hedge accounting.** An unlisted group may use K3 instead, which is simpler |
| EU AI Act | Regulation (EU) 2024/1689, as amended by the 2026 Digital Omnibus on AI | Rules for AI systems: staff AI literacy, labelling of AI-generated text, and strict duties for "high-risk" uses such as assessing people | **Yes, at the baseline level.** The agents are an AI system the group builds and uses. They are not high-risk unless they start assessing or scoring people |
| Other rules | Market Abuse Regulation (MAR), EU sanctions, PSD2 group exclusion, non-EU local law | MAR: handle inside information carefully. Sanctions: never pay a sanctioned party. PSD2: group cash pooling is normally outside payment-institution rules. Local law: some countries restrict intercompany loans and FX | **Yes, in specific cases.** MAR only if the group is listed. Sanctions and local-law checks apply whenever money moves or a trade is placed |

## 2. Applicability summary

### 2.1 Which agent is touched by which rule

Each cell says in plain words how the rule touches the agent. **Applies**: the group is bound for what the agent does. **Depends**: only if a stated fact is true. **Indirect**: the agent's output feeds a process the rule governs, but no duty attaches to the agent itself. **No**: not relevant.

| Agent | EMIR | MiFID II | DORA | GDPR | Swedish accounting | IFRS 9 | EU AI Act | Other |
|---|---|---|---|---|---|---|---|---|
| **Cash Forecast** | No | No | No | **Depends.** Most exposed: payment narratives, sole-trader payees and payroll lines can hold personal data | Indirect. A forecast is not an accounting record | Indirect. Supports the judgement that a hedged cash flow is "highly probable" | **Applies** (baseline) | Depends: MAR on liquidity outputs if listed |
| **Intercompany Funding** | Indirect. A loan in another currency creates an exposure that may be hedged | No | **Depends.** Only if it moves money for a licensed in-house bank or payment entity | Depends (low). Contacts and signatories | **Applies** once a loan is executed: voucher, booking, transfer-pricing evidence | Depends. FX differences, related-party disclosure, credit loss | **Applies** (baseline) | Sanctions screening, local-law restrictions, PSD2 group exclusion, NIS2 |
| **FX Hedging** | **Applies.** Reporting, confirmation within 2 working days, 5-year records; clearing and margin if the group is over the threshold | Depends (unlikely). Own-account hedging is exempt if it is never speculative, high-frequency or for others | Indirect. Only if the executing entity loses its MiFID exemption | Depends (low). Dealer names and signatories | **Applies** once a trade is executed | **Applies** if hedge accounting is elected: designation and documentation before the hedge starts | **Applies** (baseline) | Sanctions on counterparties, MAR if listed, local FX rules, NIS2 |
| **Covenants and Fees** | No | No | No | Depends (low). Signatory names in contracts | Indirect. Feeds liquidity-risk disclosures | Indirect. Ratio definitions may change under IFRS 18 from 1 January 2027 | **Applies** (baseline) | MAR if listed: headroom or a breach can be inside information |
| **Regulatory Reporting** | **Depends.** If the group is a small derivative user, the bank reports and is liable; the group supplies data and keeps records | No | Indirect. A regulated entity stays responsible for any DORA report an agent drafts | Depends (low). Contacts, signatories, KYC data | Indirect. Direct if it drafts statutory accounts | Indirect. Disclosure drafts need human review | **Applies** (baseline), plus labelling of AI-drafted text | NIS2 incident-notice drafts; a person submits |
| **Treasury Supervisor** | Indirect. Flags overdue EMIR submissions | No | No | **Depends.** Only if it analyses named approvers' speed, errors or overrides | No | No | **Applies** (baseline) | No |

### 2.2 How the production solution meets each requirement

The controls below are the production design in [the architecture](../architecture/treasury-agent-azure-architecture.md) and [ADR 0005](../decisions/0005-regulatory-controls-by-design.md). The proof of value (PoV) demonstrates some of them with synthetic data. [Known limitations](../known-limitations.md) lists what it does not yet do.

| Requirement | What it means for the agents | How production meets it |
|---|---|---|
| **No agent trades or pays on its own judgement** (EMIR, MiFID II, Swedish accounting, sanctions) | A person must stay responsible for every hedge, loan and payment | Agents only **propose**. A deterministic policy engine, not the AI, checks limits and rules. A separate approval gate with four-eyes sign-off releases anything, and the agents have no ability to execute |
| **Complete, tamper-proof records** (EMIR 5 years, Swedish accounting 7 years) | Every proposal, approval and output must be kept and retrievable, whichever period is longer | An immutable evidence store keeps proposals, inputs, decisions and approvals under a locked retention policy. The ERP or treasury system remains the book of record, and the platform links to it. The evidence also has an independent Swedish copy; authorised retrieval and printout from Sweden during a Sweden Central outage is an unproven pilot test (ACC-1), and any foreign copy needs a separate BFL assessment |
| **Right classification for EMIR and MiFID II** | Know whether the group is a small or large derivative user, and that hedging stays non-speculative | An EMIR threshold calculator is run and reviewed by Group Treasury and Legal. Policy limits on instruments and purpose keep the FX Hedging agent inside the own-account exemption |
| **Reporting stays with the accountable party** (EMIR, DORA) | Handing drafting to an agent does not hand over liability | The Regulatory Reporting agent drafts only from confirmed, reconciled records. A person reviews and submits, and the reporting party is recorded |
| **Hedge documentation at the start** (IFRS 9) | Hedge designation must exist before the hedge begins | The policy engine will not release a hedge proposal without a designation record. A treasury accountant signs it off |
| **Protect personal data** (GDPR) | Know where it is, minimise it, secure it, justify transfers | A record of processing and a data protection impact assessment cover the platform. Personal data are masked or excluded before the AI sees them. Each agent has its own identity and an allow-list of the Gold data it may read. Private endpoints keep data off the public internet. EU Data Zone deployment is used for the AI models |
| **Cybersecurity and resilience** (NIS2, DORA where it applies) | Manage ICT risk, detect and report incidents, keep working through failures | Private networking, managed identities, no stored secrets, central logging and monitoring, zone-redundant services in a Sweden Central primary and a documented recovery plan. Sweden South is the selected regional DR target, not yet deployed or proven ([ADR 0012](../decisions/0012-production-zone-resilience-and-backups.md)). Incident reporting follows the group's NIS2 process, and a person submits any notice |
| **Know your AI** (EU AI Act) | Staff using it are trained; people can tell AI text from human text; no prohibited or high-risk use | An AI literacy record is kept for users. AI-generated text is labelled. The design excludes any agent that assesses or scores people, and the Treasury Supervisor uses deterministic checks on approvers. Classification is reviewed if that changes |
| **Sanctions and local law** (EU sanctions, non-EU rules, PSD2) | Do not pay sanctioned parties; respect country restrictions on loans and FX | Sanctions screening runs before any release. A local-law register blocks restricted corridors by default until a person approves. Group cash pooling stays inside the PSD2 group exclusion |
| **Market abuse** (MAR, only if listed) | Liquidity, covenant and hedge outputs may be inside information | Access to such outputs is restricted and logged, and breaches or tight headroom route to a Disclosure Committee process outside the agents |

### 2.3 How the rules reach the platform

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
    A --> N{Money moves?}
    N -- Yes --> O[Sanctions screening and local-law gate]
    K[Platform ICT] --> L[NIS2 if the entity is in scope]
    K --> M[DORA only via a regulated entity]
```

### 2.4 What would change the answer

| If this is true | What changes |
|---|---|
| The group exceeds the EMIR clearing threshold | FX Hedging takes on clearing and margin duties |
| Any group instrument is listed | MAR becomes a direct duty, and IFRS becomes mandatory for consolidated accounts |
| A licensed entity (in-house bank, payment institution, captive insurer) uses the platform | DORA applies directly to that entity |
| Personal data reach the Silver or Gold layers | GDPR moves from "depends" to "applies" for every agent |
| The platform becomes the only copy of an accounting record | Swedish accounting storage and access rules apply to the platform itself |
| An agent trades speculatively, on a venue or for others | MiFID II applies directly to the group |
| An agent starts assessing or scoring people | EU AI Act high-risk duties apply (deferred to 2 December 2027) |

## 3. Sources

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
