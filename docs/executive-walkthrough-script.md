# Executive walkthrough script: Agentic Treasury on Azure

**Audience:** CIO and senior leadership. **Length:** about 25 minutes plus questions.
**Style:** spoken script, business first. Bracketed notes are for the presenter.

> Everything shown uses synthetic data. Outcome figures are **targets** to be proven in a pilot against a frozen baseline, not measured results.

---

## 1. Opening: the problem (2 min)

"Our group has 60 subsidiaries, 40 banks and 25 currencies. Treasury runs on spreadsheets, bank portals and dozens of ERPs. That causes five problems:

1. **No same-day view of liquidity.** The treasurer decides on data that is days old.
2. **Forecasts are compiled by hand** and rarely checked against what actually happened.
3. **Cash is trapped or idle.** One entity holds a surplus while another borrows externally.
4. **FX hedging is reactive.** Exposures are aggregated late, so we over- or under-hedge and pay more.
5. **Obligations slip.** Covenants, bank fee overcharges, expiring guarantees and EMIR reporting are tracked by hand.

What we have built is a **Treasury Control Tower**. AI agents do the continuous analysis. Rules and named people make every decision."

## 2. The idea in one sentence (2 min)

"**AI proposes. Rules check. People approve. Systems execute. Everything is recorded.**"

[Show the simple flow diagram from the README.]

- **AI agents** read trusted data and draft proposals with evidence. They never move money.
- **A policy engine** is ordinary code, not AI. It recalculates limits itself and blocks anything stale or out of policy.
- **A named treasurer** approves above delegated limits. Small items inside pre-set limits are auto-approved and logged.
- **Execution** goes through a narrow, allow-listed gateway to the TMS and banks, then is reconciled.

"This is why we can use AI in a high-risk area. The AI never has the keys."

## 3. The foundation: trusted data (3 min)

"Agents are only as good as their data, so we start there. **Microsoft Fabric** ingests bank, ERP and TMS feeds and refines them in three steps:

- **Bronze:** raw files, exactly as received.
- **Silver:** cleansed and standardised. Bad rows are quarantined, not deleted.
- **Gold:** agent-ready products such as daily liquidity, the 13-week forecast, FX exposure and covenant headroom.

**Nothing reaches Gold unless it reconciles to independent group control totals.** If a regional feed is missing, Gold doesn't publish and the agents fail closed. A wrong answer is worse than no answer."

- **Value:** one governed version of the truth, same-day.
- **Constraint:** liquidity is same-day, not real-time. It depends on bank and ERP feed schedules. In the PoV the control totals come from the synthetic generator. In production they need to come from source systems.

## 4. Portal walkthrough (14 min)

"The portal is what the treasury team sees. There are ten screens. It is presentation only: it holds no decisions, and every action goes through the control layer. AI-generated content is labelled as such."

### 4.1 Liquidity Cockpit: the daily starting point
- **What it does:** a group-wide view of cash, projected liquidity, forecast quality and urgent exceptions. Headroom is projected cash less each entity's minimum operating buffer. Entities are marked Shortfall or Watch.
- **How it helps:** the treasurer starts the day with one screen instead of a dozen bank portals.
- **Benefit:** a same-day group view, and earlier warning of entity-level shortfalls.
- **Constraint:** a positive group total can hide cash trapped in another entity or currency. A "Data as of" indicator shows how fresh the data is.

### 4.2 Approvals: the human decision point
- **What it does:** a queue of agent proposals. Each shows the rationale, cited data, policy checks and, once approved, the execution and reconciliation trail.
- **How it helps:** it keeps accountable human review in front of anything that moves money. Approving binds to the exact amount, quote, data date and policy version. Rejection requires a reason.
- **Benefit:** speed with control. Treasurers review evidence-backed proposals instead of building them.
- **Constraints:** agents cannot approve their own proposals, and the person who requested a run cannot approve it (four-eyes). Auto-approval applies only inside delegated limits and only when every check passes. Today the limits are SEK 5m for funding and SEK 100m for hedging.

### 4.3 Cash Forecast: understand reliability
- **What it does:** compares forecast models, shows accuracy and bias, and flags entities whose stale bank feeds reduce confidence.
- **How it helps:** the team can challenge a weak forecast before funding or hedging on it.
- **Benefit:** the target is **+30 points of forecast accuracy** against a frozen baseline.
- **Constraints:** the forecast is produced and scored in Fabric, not by the AI. The agent explains and flags, and cannot change actuals. Entities with sparse history fall back to simpler models. The +30 target needs an agreed baseline and backtesting before we can claim it.

### 4.4 Intercompany Funding: put cash where it is needed
- **What it does:** compares each entity's projected cash with its minimum buffers, converted to SEK. The funding agent can propose a loan or sweep from a surplus entity.
- **How it helps:** it connects surplus and shortfall inside the group, reducing external borrowing.
- **Benefit:** idle cash reduced by **hundreds of millions** (target), and lower interest cost.
- **Constraints:** transfer-pricing, mandate, facility-limit and regulatory guardrail checks are deterministic. Some proposals are blocked, and some always need a person. Trapped-cash and legal-entity limits still apply.

### 4.5 FX Hedging: control currency exposure
- **What it does:** shows under- and over-hedged currency positions, hedge ratios against policy bands, and bank counterparty utilisation. The agent can propose an exposure-linked hedge.
- **How it helps:** exposures are aggregated daily, not late. Bank limits are visible before a trade.
- **Benefit:** **hedging cost down 15%** (target) through better timing and fewer over- or under-hedges.
- **Constraints:** exposure, mandate, policy band and bank capacity are rechecked before execution. The execution adapter enforces an allow-list and idempotency, so there are no duplicate trades. Live trading needs bank onboarding.

### 4.6 Covenants and Fees: catch avoidable risk
- **What it does:** brings together covenant headroom (compliant, early warning, breach), bank fee variance against the tariff, and guarantee expiries.
- **How it helps:** deadlines and leakage are no longer hidden across systems.
- **Benefit:** fewer missed obligations, and recovered overcharges.
- **Constraint:** it only alerts with evidence. It never amends facilities or pays fees.

### 4.7 Regulatory Reporting: EMIR completeness
- **What it does:** reconciles our trades against bank or trade-repository reports, and prioritises validation failures and T+1 overdue items. The agent drafts a self-report from confirmed records.
- **How it helps:** the team works the oldest unresolved issues first.
- **Benefit:** lower regulatory risk, and less time spent on manual reconciliation.
- **Constraints:** drafts only, and a named person verifies and files. The agent never submits to a regulator. Trade-repository submission is out of scope for this build. Our regulatory classification is illustrative, not legal advice.

### 4.8 Advanced Analytics: explore the governed data
- **What it does:** embedded Power BI for drill-down, history and export. It is read-only.
- **Benefit:** analysts get self-service on the same governed data.
- **Constraint:** this screen is the main reason for a larger Fabric capacity. The production cost forecast **assumes Power BI is dropped** (Fabric F16). If we keep it, charts would be built into the portal instead, or Fabric would be re-sized, which is roughly $4,000 a month more.

### 4.9 Agent Console: ask a specialist
- **What it does:** a treasurer picks a specialist agent and asks a question in business language, such as "Which entities are most exposed to a weaker EUR?". The answer comes back as findings, why they matter, and next steps.
- **How it helps:** it replaces ad hoc analysis requests with a briefing on demand.
- **Benefit:** analyst time is released for judgement work.
- **Constraints:** runs are asynchronous. Completed briefings are cached while the data date is unchanged, and a fresh run can be forced. The agent only reads approved Gold views. Model and control details sit under "Data & controls".

### 4.10 Governance and Audit: prove how everything was controlled
- **What it does:** shows the full record from AI proposal, through policy checks, approval, pre-execution validation and bank submission, to reconciliation. It includes an autonomy matrix of who can read, propose, approve and execute.
- **How it helps:** it supports control testing, incident investigation and audit.
- **Benefit:** audit evidence is produced as a by-product, not assembled afterwards. This also supports DORA, NIS2, GDPR and EU AI Act expectations.
- **Constraint:** it is evidence, not a guarantee of compliance. Gaps against the regulations are listed in the compliance assessment.

## 5. How it stays safe (2 min)

- Agents have **no ability to execute**. Two separate API gateways keep agent tools apart from bank execution.
- **Every decision is a person or a rule.** Confidence scores from the AI are shown as context and never gate approval.
- **Fail closed.** Stale data, failed reconciliation or missing reference data blocks or routes to a person. It never proceeds.
- **Regulatory guardrails** such as transfer-pricing and facility limits are coded rules.
- Private networking, Entra ID sign-in with MFA, and no secrets in code.

## 6. What it runs on (1 min)

"It is built on Azure services that are generally available and supported:

- **Microsoft Fabric** for data and forecasting.
- **Microsoft Foundry** for the AI agents.
- **Azure AI Search** for policy knowledge.
- **Container Apps, Azure SQL, Service Bus and API Management** for the control layer.
- **Entra ID, Key Vault, Private Link and Firewall** for security.

Everything is in Sweden Central and spread across three availability zones. We deliberately avoided preview-only services on the approval path."

## 7. Business value and outcomes (2 min)

| Outcome (target) | Measured by |
|---|---|
| Forecast accuracy **+30 points** | Weighted accuracy at 1, 4, 8 and 13 weeks against a frozen legacy baseline |
| Idle cash down **hundreds of millions** | Average unrestricted cash above approved buffers |
| Hedging cost **down 15%** | All-in spread, slippage and over/under-hedge cost against a benchmark |
| **Same-day** group liquidity | Share of accounts and entities loaded and reconciled by cut-off |
| **Safe autonomy** | Policy denials, approvals, overrides and duplicates prevented |

"Beyond these, the team shifts from compiling data to making decisions, and audit becomes continuous."

## 8. Cost and constraints, honestly (2 min)

- **Production run cost** is forecast at about **$10,800 a month** (range $7,300 to $16,800), roughly **$130,000 a year**. This assumes 20 treasury users and a peer-based volume estimate. The volume is directional and should be refined. Non-production adds an allowance of 15% to 35%.
- **This is a proof of value.** Live use needs bank onboarding, certificates, TMS integration and real data mapping.
- **Not yet in scope:** trade-repository submission, a disaster-recovery region (optional), and Purview governance (priced, deferred).

## 9. Proposed next steps (1 min)

1. Agree the success baseline and metrics.
2. Run a pilot on a few entities with real, read-only data.
3. Onboard one bank and the TMS for controlled execution.
4. Decide on Power BI, firewall tier and DR.
5. Go and no-go gate against the five outcome measures.

## Likely CIO questions

- **Can the AI move money?** No. It can only write a proposal. Only the control layer can approve, and only after rules and a person (or a pre-set limit).
- **What if the AI is wrong?** Rules recompute limits and figures themselves, and a person approves above the limits. Every step is logged.
- **What about data leaving our environment?** All services use private endpoints in a single Azure region. The AI runs inside our subscription.
- **What happens if Fabric is paused or fails?** Gold queries fail and agents stop. They never act on old data.
