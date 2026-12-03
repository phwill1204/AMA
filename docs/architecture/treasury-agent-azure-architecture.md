# Agentic Treasury and Cash Forecasting on Azure

## 1. Executive architecture

This is a production-grade reference architecture for a Swedish industrial group operating 60 entities, 40 banks and 25 currencies across Europe, MEA and Asia. Sweden Central is the primary processing and consolidation region. Regional landing zones are created only where a signed country assessment prevents raw data from being processed centrally.

![Agentic treasury platform architecture: data sources feed Fabric ingestion, OneLake and insight; Foundry agents send typed proposals to deterministic control services, which execute through TMS and banks](treasury-agent-platform-layered.svg)

The diagram reads bottom-up. Solid green flows are the authoritative batch path. Dashed green flows are the provisional real-time path (Fabric RTI). Blue flows are agent, control and application traffic. The source is `scripts/generate_layered_architecture_diagram.py`.
The most important design decision is the authority boundary:

> **Agents analyse evidence and propose actions. Deterministic services validate policy, persist state, obtain approval, execute through the TMS/bank boundary, and reconcile.**

For a plain-language visual showing the policy engine's files, trusted data sources and a worked example for every agent, see [policy-engine-sources-and-agent-examples.svg](policy-engine-sources-and-agent-examples.svg). An [editable Excalidraw source](policy-engine-sources-and-agent-examples.excalidraw) is provided alongside it.

The trade-offs behind these choices, and the Azure alternatives that were discounted, are in [architecture-trade-offs.md](architecture-trade-offs.md).

Microsoft Fabric is the analytical system of insight. Azure SQL Database is the transaction and approval ledger. The existing treasury management system (TMS), bank APIs and SWIFT channels remain the systems of record for execution and settlement.

```mermaid
flowchart LR
    S["ERP / AR / AP / payroll / banks / market data / TMS"] --> I["Fabric Data Factory and governed ingestion"]
    I --> O["OneLake Bronze / Silver"]
    O --> RG{"Reconciliation gate"}
    RG --> M["Fabric Cash Forecast ML<br/>104-week history · monthly train · daily reuse<br/>recursive 13-week backtest"]
    M --> MR[("Versioned model artifact and registry")]
    M --> GD["Gold lower / central / upper forecast"]
    GD --> DL["Warehouse SQL / Control API / native portal charts"]
    GD --> A
    K["Policies / mandates / regulation in AI Search"] --> A
    A -.->|"explains forecast evidence only"| DL
    A --> P["Structured proposal API"]
    P --> D["Deterministic policy engine"]
    D --> X[("Azure SQL workflow ledger")]
    D --> G{"Approval required?"}
    G -->|No| Q["Service Bus execution command"]
    G -->|Yes| H["Treasurer portal (Container App)"]
    H --> C["Control API via APIM"]
    C --> X
    X --> Q
    Q --> E["Execution adapter through APIM"]
    E --> T["TMS / bank API / SWIFT"]
    T --> R["Reconciliation"]
    R --> X
    R --> O
    X --> W["Immutable evidence archive"]
    O --> B["Same-day liquidity and outcome dashboards"]
    S -.->|"intraday push / streaming"| ES["Fabric Eventstream"]
    ES -.-> EH["Eventhouse (live position, quotes, freshness)"]
    EH -.-> AC["Activator (freshness and limit alerts)"]
    EH -.->|"live re-check at dequeue"| E
    EH -.-> B
    R -.->|"batch reconciles provisional intraday"| EH
```

The solid path is the **batch medallion**, which is authoritative for statement-based products. The dotted path is the **real-time hot path** (Fabric Real-Time Intelligence). It gives intraday balances, FX rates and quote freshness within seconds, but its figures are provisional. See section 4.4 and [ADR 0010](../decisions/0010-real-time-intelligence-hot-path.md).

## 2. Architecture planes

| Plane | Responsibilities | Principal components | Must not do |
|---|---|---|---|
| Data and insight | Ingest, reconcile, standardise, forecast, calculate exposures and publish liquidity views. The batch medallion is authoritative; the planned real-time path publishes provisional intraday position and freshness | Fabric F16 planning baseline: Data Factory, OneLake Lakehouse, Warehouse, Spark ML/Data Science, versioned model artifacts; planned Real-Time Intelligence (Eventstream, Eventhouse, Activator), not yet fully costed | Own approval state or execute trades; present provisional intraday figures as reconciled |
| Agent intelligence | Interpret evidence, explain exceptions, retrieve policy, draft proposals and reports | Microsoft Foundry projects and models, Azure AI Search | Change policy, approve a request, write authoritative workflow state or access bank endpoints |
| Treasurer experience | Present liquidity, forecasts, proposals and evidence; capture approve/reject decisions from named users | Treasurer portal on Container Apps, native charts through the Control API, planned Teams/Outlook notifications; no Power BI in the production baseline | Hold approval state, apply policy or call execution services directly (all actions go through the Control API) |
| Deterministic control | Validate schemas, calculate limits, enforce policy, manage durable state, approvals, idempotency and reconciliation | Container Apps (Control API, policy engine, workflow router, adapters), Azure SQL, Service Bus Premium | Infer approval from free text or trust an agent calculation without recomputing it |
| Integration and execution | Provide narrow interfaces to TMS, RFQ venues, banks, SWIFT and trade repositories | Separate tool and execution API Management gateways, execution adapters, Firewall, Key Vault certificates | Accept an unversioned, unauthorised or duplicate command |
| Governance and operations | Identity, data governance, immutable evidence, security monitoring, SLOs and per-request AI cost/context telemetry | Entra ID, managed identities, Purview, immutable Storage, Azure Monitor, Application Insights, Sentinel | Store sensitive transaction payloads, prompts or completions in ordinary application logs |

## 3. Azure landing zone and environment structure

Recommended management hierarchy:

```text
Tenant root
├── Platform
│   ├── Identity
│   ├── Connectivity
│   └── Management
└── Treasury
    ├── Treasury-Production
    ├── Treasury-NonProduction
    ├── Treasury-Data-Production
    └── Treasury-Regional-Exceptions
```

Production and nonproduction use separate subscriptions, data stores, identities, keys and network boundaries. Production workloads use a hub-and-spoke network:

- **Connectivity hub:** Azure Firewall Standard, private DNS resolver, ExpressRoute/VPN connectivity and deterministic egress IPs.
- **Treasury spoke:** dedicated subnets for Application Gateway, API Management, Container Apps, private endpoints and the Foundry Agent Service runtime (`snet-foundry-agents`, delegated to `Microsoft.App/environments`).
- **No public data-plane endpoints:** SQL, Storage, Service Bus, Search, Key Vault, Cosmos DB, Container Registry (Premium), Foundry and Purview use Private Link where supported. Log Analytics and Application Insights ingestion and queries go through an Azure Monitor Private Link Scope. The Fabric workspace uses inbound private link with public internet access blocked.
- **Corporate access:** the Treasurer portal is available through the corporate WAN and **Application Gateway WAF_v2** (Prevention mode, zones 1–3, DRS and Bot Manager rules, rate limiting and geo/IP allow-list), authenticated by Entra ID with phishing-resistant MFA and Conditional Access. APIM is Standard v2 with a private inbound endpoint, reachable only from the gateway. Regional DR does not add a public endpoint; Front Door Premium would require a separately approved public or global access need ([ADR 0014](../decisions/0014-production-edge-and-security-hardening.md)).
- **Fabric and monitoring:** Fabric workspace-level private link applies to the data workspaces. The production baseline has no Power BI reporting workspace. If Power BI is reintroduced, revisit its semantic-model/private-link constraints and licensing before adoption (ADR 0014). Azure Monitor Private Link Scope uses query mode `PrivateOnly`, so operators need VPN, Bastion or Global Secure Access.

### 3.1 Treasurer portal

The Treasurer portal is a custom web front end built from the eight Valeron wireframes: Cockpit, Approvals, Cash Forecast, Intercompany, FX, Covenants & Fees, Regulatory, and Governance & Audit. It runs as its own Container App (`treasury-portal`) in the internal, zone-redundant Container Apps environment in Sweden Central, with at least 3 replicas.

- **Presentation only.** The portal stores no record of any decision. It reads Gold and workflow status through the **Control API**, and sends approve and reject commands to it. The portal reaches the Control API through the internal APIM gateway, using the signed-in user's Entra token.
- **Control API owns approvals.** The Control API applies the approval matrix and segregation of duties. It binds each approval to the exact request version, quote, amount, expiry, data watermark and policy version. It writes the SQL ledger and immutable evidence, and only then publishes to Service Bus.
- **Asynchronous agent runs.** "Ask for analysis" returns a run id at once (HTTP 202). The runner reports progress and the result over Service Bus, the Control API stores them in `treasury.agent_runs`, and the portal polls for status. Completed briefings are cached by agent, question and entities, and stay valid while the Gold data date is unchanged and within a TTL. A "Run a fresh analysis" action bypasses the cache ([ADR 0013](../decisions/0013-async-agent-runs-and-briefing-cache.md)).
- **Analytics.** The production target uses native portal charts through the Control API over Gold SQL views. Power BI and its reporting semantic model are excluded from the [F16 cost baseline](../production/production-cost-forecast.md). The existing PoV Advanced Analytics page still embeds Power BI; replacing that report is implementation work, not a deployed change. Reintroducing Power BI requires a licensing/capacity decision (F64 or higher for viewers without Pro licences). Approval actions remain in the Control API.
- **Notifications.** Teams and Outlook cards only deep-link to the portal. They are never the record of an approval.
- **AI Act Art. 50.** Content generated by an agent is labelled in every view.

Rayfin / Microsoft Fabric Apps was considered and **deferred**. It is in preview with no SLA, and it has no documented private networking. Because all logic sits behind the Control API, a Fabric App can be added later without changing the control plane. The alternatives and the triggers for revisiting this choice are in [ADR 0007](../decisions/0007-treasurer-portal-front-end.md).

> This document describes the production architecture. The PoV differs in a few places:
> - The Firewall and Application Gateway are not deployed, because the PoV subscription blocks public IPs.
> - AI Search and the Cosmos-backed capability-host resources are not deployed. The runner uses allowlisted Gold and policy tools through the Control API.
> - The Container Apps environment runs temporarily in Norway East, because Sweden Central had no capacity for new environments. In production the primary environment runs in **Sweden Central**. Norway East is a PoV capacity workaround, not a DR environment.
> - Fabric Real-Time Intelligence (section 4.4) is **not deployed** in the PoV. The daily batch is the source of Gold data. Unavailable Gold reference data blocks execution (`PX-GOLD-01`); age-only rejection and the distinct-approver requirement are disabled for the demo.
>
> Each deviation, its substitute and the remaining gap are listed in section 6.5.1 of [`.azure/deployment-plan.md`](../../.azure/deployment-plan.md).

## 4. Data platform

### 4.1 Source systems

| Source | Typical content | Ingestion |
|---|---|---|
| ERP systems | General ledger, intercompany, purchase orders, journals | Fabric Data Factory connectors or self-hosted/VNet gateway |
| AR/AP | Open invoices, due dates, disputes, payment priorities | Incremental pipelines and CDC where available |
| Banks | End-of-day statements (MT940/camt.053), intraday reports (MT942/camt.052), balances, transactions, fees | **Batch:** SWIFT statement files and SFTP through approved adapters into Data Factory. **Real-time:** bank API webhooks or intraday reports parsed by an adapter and published to Eventstream |
| TMS | Positions, trades, confirmations, limits and settlements | Governed APIs/events through APIM; trade and confirmation events also published to Eventstream |
| Payroll and tax | Dated expected outflows | Minimised aggregate feeds; personal data excluded where possible |
| Market data | FX rates, forward points, yield curves and volatility | **Real-time:** licensed streaming feed into Eventstream. **Batch:** end-of-day fixings and curves into Data Factory. Usage and redistribution controls apply to both |
| Policies and mandates | Limits, authorities, counterparties, instrument rules | Approved document store plus structured policy tables |
| Regulatory sources | EMIR schemas, validation rules and guidance | Versioned regulatory knowledge store |

### 4.2 OneLake medallion design

- **Immutable landing:** in the production design, raw payloads approved for both locations are dual-written to independently protected immutable accounts in Sweden Central and Sweden South. Both write receipts are recorded before processing. Restricted payloads follow the approved landing and export paths in section 11.
- **Bronze:** a rebuildable OneLake projection of source-aligned snapshots with ingestion timestamp, entity, source, country and quality status.
- **Silver:** canonical treasury model with common currency, calendars, legal entities, bank accounts, AR/AP, cash movements, exposures, facilities and contracts.
- **Gold:** 13-week cash forecast, daily liquidity, available cash, funding gaps/surpluses, net currency exposure, hedge coverage, covenant headroom, fee variance and regulatory extracts.

Every record carries:

- `entity_id`, `country`, `geography` and `data_residency_class`
- source system, source record ID and ingestion timestamp
- business date, value date and reporting currency
- data-quality status and reconciliation status
- sensitivity, retention class and permitted-agent-use classification
- lineage and model/policy versions used by downstream decisions

### 4.3 Same-day liquidity view

The group view is produced through intraday micro-batches, not one overnight batch:

1. Bank and TMS feeds arrive on an agreed regional schedule.
2. A completeness service checks expected files/accounts and generates missing-feed alerts.
3. Silver balances and movements are reconciled to the prior close and TMS.
4. Gold liquidity is refreshed by entity, currency, bank and region.
5. The semantic model exposes data-freshness and completeness alongside every balance.

The dashboard must not present stale data as current. Each view shows source cutoff, missing accounts, unreconciled value and forecast confidence.

Between micro-batches, the intraday position comes from the real-time path (section 4.4). The view labels each figure as **reconciled** (Gold) or **provisional** (Eventhouse), and shows its age.

### 4.4 Real-time path (Fabric Real-Time Intelligence)

A batch medallion that takes tens of minutes is right for end-of-day statements, forecasts and covenant tests. It is too slow for intraday funding, FX quotes and pre-execution checks. The platform therefore uses **two speeds**:

| Path | Components | Latency | Authority | Used for |
|---|---|---|---|---|
| Batch (warm) | Data Factory → OneLake Bronze/Silver/Gold → Warehouse and semantic models | Minutes to hours | **Authoritative.** Reconciled to the prior close and to the TMS | Cash forecast, exposures, hedge coverage, covenants, fees, regulatory extracts, outcome measurement |
| Real-time (hot) | Eventstream → Eventhouse (KQL database) → Activator and Real-Time Dashboards | Seconds | **Provisional.** Reconciled later by the batch path | Intraday balances, FX rates and quote freshness, trade and confirmation events, feed-freshness monitoring |

**What flows on the hot path**

- Intraday bank reports (MT942/camt.052) and bank API balance or transaction notifications. These are parsed by the bank adapter and published as events.
- Streaming FX spot rates and forward points from the licensed market-data provider.
- TMS trade, confirmation and settlement events, and execution-adapter outcomes.
- A heartbeat event per expected feed, so a silent feed is detected rather than assumed current.

**Eventhouse tables and views**

- `live_balance`: the latest provisional balance per account. It is opening balance plus intraday movements, with the source and event time.
- `live_fx_quote`: the latest rate per currency pair, with the provider timestamp.
- `feed_freshness`: the age of the last event per source, bank and account, against its SLO.
- Materialized views provide "latest per key" values, so lookups take milliseconds.

**Freshness SLOs (initial targets, to be agreed with Treasury)**

| Data product | Target age | When breached |
|---|---|---|
| FX spot / forward points for execution | ≤ 5 seconds | Quote re-request; execution blocked |
| Intraday account balance for funding | ≤ 15 minutes, or last MT942 cycle | Funding proposal routed to approval; automatic execution blocked |
| TMS trade and confirmation events | ≤ 60 seconds | Reconciliation alert |
| Gold daily liquidity (batch) | Published by the agreed regional cutoff | Dashboard shows stale banner; agents fail closed (`PX-GOLD-01`) |

**Activator rules**

- A feed is silent or past its freshness SLO: alert Treasury Ops.
- A provisional balance falls below an entity minimum-cash buffer: open a funding exception for the Liquidity Agent to analyse.
- A currency's live rate moves beyond a configured band: re-evaluate open FX proposals before approval.

Activator raises **alerts and exceptions only**. It never approves or executes. Any action still goes through the proposal API, the policy engine and the approval workflow.

**Reconciliation between the paths**

When the end-of-day statement (MT940/camt.053) lands, Silver reconciles the day's provisional intraday movements to the statement. Differences become reconciliation breaks. The Gold balance then supersedes the provisional figure. Eventhouse data is exposed in OneLake (OneLake availability), so Silver can read it without a second copy.

**Agents and the hot path**

- Agents read Eventhouse through read-only KQL tools that are exposed via the tool APIM gateway. Every response carries the event time and the freshness status.
- The policy engine rejects a proposal whose `dataAsOf` is beyond the freshness SLO for that data product. This is consistent with the FX agent abstaining when hedge-coverage data is stale.
- At dequeue, the execution adapter re-checks the live balance and quote freshness against Eventhouse (section 7.2 step 11).

**Platform constraints** ([verify] against current Fabric documentation before build)

- Workspace-level private link supports Eventstream, Eventhouse and Activator. Event sources must also be reached privately, for example Event Hubs through a managed private endpoint or the bank adapter inside the VNet.
- While OneLake availability is enabled on an Eventhouse table, that table cannot use row-level security, and its schema cannot be renamed, altered or deleted. Entity-level security is therefore enforced in the Gold semantic model and in the KQL tool functions, not on the replicated tables.
- RTI shares the Fabric capacity with batch workloads. Use a separate RTI capacity, or size the shared one so that Spark batch jobs cannot throttle ingestion. Keep Eventhouse always-on, with no cold start, during treasury trading hours.
- Retention: keep 30–90 days hot in Eventhouse. The immutable archive and OneLake hold the long-term record.

**Fallback.** If the hot path is unavailable, the platform falls back to the latest batch Gold. Views show a stale banner, automatic execution is blocked, and the Treasurer can approve against a manually obtained quote that is recorded as evidence.

## 5. Forecasting architecture

The Cash Forecast Agent is not itself the forecasting model. Fabric Data Science produces forecasts; the agent interprets them and explains drivers.

### 5.1 Model design

- Forecast at **entity × currency × cash-flow category × week** for a rolling 13-week horizon.
- Use a hierarchical ensemble combining:
  - deterministic known flows from AR/AP, payroll, tax and debt schedules;
  - time-series models for recurring flows;
  - gradient-boosted models using seasonality, order book, invoice ageing and payment behaviour;
  - entity/category fallback models where history is sparse.
- Reconcile bottom-up entity forecasts to regional and group totals.
- Generate P10/P50/P90 ranges and calibrated confidence, not only point estimates.
- Track models, datasets, features and evaluation results with MLflow.

### 5.2 Proving the 30-point improvement

Define the baseline and target before model development:

```text
Weekly forecast accuracy = 1 - weighted absolute percentage error
Accuracy uplift = agent-model accuracy - approved legacy baseline accuracy
```

Measure at weeks 1, 4, 8 and 13, by entity and cash-flow category. Use rolling backtests that prevent future-data leakage. The following are proposed production acceptance criteria, not measured PoV outcomes:

- at least 30 percentage-point uplift against the frozen legacy baseline for the agreed weighted portfolio metric;
- no material degradation for high-value entities;
- controlled bias and calibrated prediction intervals;
- documented override rates and override outcomes;
- model-risk approval before champion promotion.

The [implemented PoV promotion gate](../../fabric/README.md#cash-forecast-model-promotion) compares a candidate with the active Fabric model using like-for-like portfolio WAPE and additional safeguards. It is not the +30-point business acceptance test against the legacy baseline.

## 6. Agent operating model

| Agent | Inputs | Output | Autonomy | Deterministic guardrail |
|---|---|---|---|---|
| Cash Forecast | Forecast tables, actuals, quality signals and drivers | Explanation, confidence, anomaly and forecast-review recommendation | L4 analysis | Forecast generated and evaluated in Fabric; agent cannot alter actuals |
| Intercompany Funding | Entity surplus/gap, pool rules, tax/legal constraints, facilities and transfer-pricing benchmarks | Structured loan or sweep proposal with arm's-length evidence | L3: auto-approved and executed within policy limits (≤ SEK 5m, ≤ 90 days); Treasurer above | Policy engine recalculates amount, tenor, entities, currency, authority, limits and the arm's-length range (RC-TP-01/02) |
| FX Hedging | Net exposure, existing hedges, policy bands, market data, counterparties, LEI status and forecast-accuracy evidence | Exposure-linked hedge with draft IFRS 9 designation and EMIR scope | L3: auto-approved and executed within policy limits (≤ SEK 100m); Treasurer above | Policy engine recomputes exposure and coverage, blocks lapsed LEIs, speculative trades and trades without a prior designation (RC-EMIR-03/04, RC-MIF-01, RC-IFRS-01/02) |
| Covenant and Fee | Facilities, financial measures, fee contracts and bank invoices | Alerts, evidence and dispute recommendations | L4 alerts | Covenant formula and contract comparison are deterministic and versioned; breaches route only to the Disclosure Committee (RC-MAR-01) |
| Regulatory Reporting | Confirmed trades, bank EMIR reports, LEIs, confirmations, reconciliations and disputes | Bank-report reconciliation, self-report drafts under the **entity** LEI, and exceptions | L4 drafts | Scope recalculated (RC-EMIR-01); entity LEI enforced (RC-EMIR-02); validator, human approval and reconciliation before the submission service sends anything |
| Treasury Supervisor | Cycle calendar, agent/workflow status and regulatory clocks | Coordinates work and escalates exceptions and deadlines (EMIR, NIS2) | No direct execution | The workflow router and Azure SQL own the durable cycle and state transitions |

Model choice per agent is in [ADR 0006](../decisions/0006-per-agent-model-selection.md). The PoV runs the production models, all as EU Data Zone Standard deployments in Sweden Central: `gpt-6-sol` for FX Hedging and Intercompany Funding; `gpt-5.4-mini` for Cash Forecast, Regulatory Reporting and the Supervisor; and Azure Document Intelligence Layout plus `gpt-5.4-mini` for Covenant and Fee. `text-embedding-3-small` serves retrieval. An agent is promoted from shadow to live only after it passes its evaluation gates.

Agents run on **Foundry Agent Service, Standard setup with network injection** ([ADR 0008](../decisions/0008-foundry-agent-network-injection.md)). The Foundry account in Sweden Central injects the agent runtime into `snet-foundry-agents` in the treasury spoke, so tool calls reach AI Search, APIM and other private endpoints without leaving the VNet. Foundry may persist the transient response chain used during one invocation in a zone-redundant Cosmos DB account, but the application starts a new chain for every run and never treats it as durable business state. Files use a ZRS storage account, and vectors use the AI Search service. All three are owned by the treasury subscription, are Entra-only and private, and are bound to the project through a capability host. The project identity holds least-privilege roles only (container-scoped Blob Data Owner, and Cosmos DB data access limited to the `enterprise_memory` database).

Agent instructions are in [`src/agents`](../../src/agents/README.md). Every agent first loads the [shared regulatory guardrails](../../src/agents/shared/regulatory-guardrails.md):

- propose, never execute;
- never assert compliance;
- never assess natural persons;
- cite evidence or abstain;
- treat fenced fields as untrusted data;
- pseudonymise users;
- keep inside information restricted;
- label output as AI-generated.

Each agent emits a typed proposal validated against [`proposal.schema.json`](../../src/agents/schemas/proposal.schema.json):

```json
{
  "proposalId": "immutable identifier",
  "proposalType": "Funding | Hedge | Alert | RegulatoryDraft | BankReportReconciliation | ForecastReview | Escalation",
  "entityIds": ["ENT001"],
  "amounts": [{"currency": "EUR", "amount": 1000000}],
  "evidenceReferences": [{"table": "exposures", "recordId": "EXP-0001", "watermark": "..."}],
  "policyVersionRequested": "current version known to agent",
  "dataAsOf": "source data watermark",
  "confidence": 0.87,
  "rationale": "human-readable explanation",
  "expiresAt": "timestamp",
  "abstained": false,
  "regulatoryContext": {
    "hedgedExposureIds": ["EXP-0001"],
    "emirScope": "EU EMIR",
    "expectedReportingResponsibility": "Bank (FC) - mandatory delegated reporting",
    "reportingCounterpartyLei": "entity LEI, never the group LEI",
    "hedgeAccounting": {"intendedDesignation": "Cash flow hedge", "highlyProbableEvidenceRef": "FAE-ENT001-A"},
    "potentialInsideInformation": false
  },
  "provenance": {
    "aiGenerated": true, "agentName": "FX Hedging", "agentVersion": "0.3",
    "modelDeployment": "gpt-6-sol-dz-2026-09-22", "promptVersion": "v0.3", "evaluationId": "EVAL-...",
    "generatedAtUtc": "NTP-synchronised UTC", "requestedByPseudonym": "USR-..."
  }
}
```

The deterministic control service ignores any agent-supplied statement such as `withinPolicy=true`. It recalculates policy independently and rejects stale `dataAsOf` watermarks. It treats `regulatoryContext` as claims to verify against the [regulatory checks](../../src/control-plane/policy/regulatory-checks.json); a disagreement is logged as an agent-quality signal. Agent confidence is displayed as context but is never an execution or approval gate. An agent version is promoted only after it passes its evaluation gate (RC-AI-01).

Agents are stateless per invocation. Foundry thread state and uploaded evidence are not used for durable business context. Azure SQL, OneLake and the immutable archive are the only durable context stores.

### 6.1 Request-level token and cost observability

The agent runner aggregates the Responses API usage from the initial model call and every tool-call continuation in
the same run. It records input, cached input, uncached input, output and total tokens, then estimates request cost
from a dated model price card. The API returns the usage envelope to the caller and emits one
`TreasuryAgentRequestCost` event plus low-cardinality token, cost and duration metrics to Application Insights.

The event contains the random run ID, agent, model, status, token counts, duration, tool-call count, proposal count,
pricing version and estimated USD cost. It deliberately excludes task text, prompts, completions, entities, account
numbers and user identifiers. Operators can therefore investigate an individual expensive request, compare p50 and
p95 input growth by agent, and replace planning estimates with measured pilot usage without creating a second
sensitive-data store.

The cost is an operational estimate rather than an invoice: the versioned price card uses public Azure retail
prices and excludes discounts, taxes, Search, embeddings, Document Intelligence and platform hosting. Unknown model
prices fail visibly as `pricingStatus: unavailable`; they are never treated as zero. Queries and limitations are in
the [agent request cost observability runbook](../runbooks/agent-request-cost-observability.md).

### 6.2 Production policy governance

The PoV deliberately keeps the agent catalogue, regulatory-check metadata and deterministic checks in the signed application image. That is reviewable and testable, but production separates **policy authorship**, **policy distribution** and **policy execution**:

- Treasury Risk and Compliance own declarative policy-as-code rules and the agent catalogue; Engineering owns the evaluator and deployment pipeline. A change requires both approvals through protected branches and `CODEOWNERS`.
- CI tests every rule against fixed positive, negative and boundary cases, then signs a versioned policy bundle. The bundle is published to an immutable, private Blob container. Container Apps use managed identity to read it and reject an unsigned bundle, an unexpected digest or a rollback to an unapproved version.
- A dedicated policy evaluator (for example Open Policy Agent beside the policy-engine service) evaluates the signed bundle. The service still performs treasury calculations that need transactional data; policy-as-code decides the permitted outcome from those calculated facts.
- The evaluator, policy engine and approval API use separate managed identities. Only the policy engine can call the ledger procedure that records a policy decision; neither an agent nor the agent runner can change proposal status.
- Azure SQL stored procedures enforce the permitted state transitions. A proposal cannot enter `PendingApproval` without a successful, version-bound policy evaluation, even if application code is bypassed.
- Every decision records the rule IDs, bundle version, bundle digest, evaluator version, input-evidence hashes and result in Azure SQL and the immutable evidence archive.
- Missing, unavailable, invalid or expired policy fails closed. The previous bundle is used only while it remains explicitly approved and within its validity window.

The application image is also deployed by immutable digest, signed in CI and admitted only when its signature is valid. This matters because protecting an external policy bundle alone is insufficient if an attacker can replace the code that interprets it.

## 7. Funding and FX execution

### 7.1 Intercompany funding

1. Fabric calculates projected entity cash gaps and surpluses after minimum buffers.
2. The Funding Agent proposes donor, borrower, amount, currency, tenor and rationale.
3. The policy engine checks legal-entity eligibility, cash pool, trapped cash, tax/legal restrictions, limits, tenor and available balance. It also recalculates the arm's-length rate range from the base rate and borrower risk tier, rejecting rates outside it (RC-TP-01). Swedish interest-deduction and IAS 21 FX effects are flagged to Tax and Group Accounting (RC-TP-02).
4. Azure SQL atomically reserves the required entity, currency and counterparty limits. Checks use **utilised plus reserved** amounts to prevent concurrent proposals consuming the same capacity.
5. Azure SQL records a versioned proposal and policy decision.
6. In-policy proposals can progress automatically if the policy explicitly permits it.
7. The workflow router hands only the validated instruction to the execution adapter, which issues an idempotent command to the TMS through the isolated execution APIM.
8. TMS confirmation is reconciled to the proposal; only confirmed actions update Fabric. Reservations are converted to utilisation or released on reject, expiry or confirmed non-execution.

### 7.2 FX hedge

1. Fabric nets exposures by entity, currency and maturity bucket.
2. The FX Agent proposes instrument, amount, tenor and eligible counterparties.
   - Every proposal names the exposures it hedges. Speculative trades and non-FX instruments are rejected, which protects NFC− status and the MiFID exemption (RC-EMIR-04, RC-MIF-01).
   - Trades are blocked if either LEI has lapsed (RC-EMIR-03).
   - For hedge-accounted trades, the agent attaches a draft IFRS 9 designation. Group Accounting approves it **before** execution (RC-IFRS-01), and only where forecast-accuracy evidence meets the highly-probable threshold (RC-IFRS-02).
3. A deterministic RFQ service requests and timestamps quotes from approved banks through the isolated execution gateway. The agent cannot select or alter dealer responses.
4. Deterministic services recalculate exposure, hedge ratio, over-hedge risk, counterparty utilisation, reserved limits, instrument eligibility and notional threshold.
5. Azure SQL atomically reserves the selected counterparty/entity/currency limit.
6. Requests above the external-trade threshold (`POL-FX-003`, SEK 100m) enter `PendingTreasurerApproval`. In-limit requests that passed every rule are approved by the deterministic delegated-authority rule `DA-LIMIT-01` (`SVC-DELEGATED-AUTHORITY`), which writes the same decision record and continues at step 11. The agent never approves its own proposal.
7. The Treasurer portal shows proposal, underlying exposure, current and post-trade hedge ratio, complete RFQ quote set, independent mid benchmark, spread/slippage estimate, policy checks, model confidence and evidence.
8. Approval is accepted only from a currently authorised Treasurer or named deputy using MFA. Authority, limit, effective dates and absences are versioned in an approval matrix.
9. Agent-originated above-threshold proposals require a human exposure attestation distinct from the final approver. A second, higher notional threshold requires two human approvals.
10. Approval is bound to the exact request version, selected quote ID, amount, quote expiry, data watermark and policy version.
11. At dequeue, policy version, quote freshness, SSI version, available balance and reserved limits are checked again. Quote freshness and the provisional available balance are read from Eventhouse (section 4.4). If either is beyond its freshness SLO, the command is held and not executed.
12. Service Bus publishes a single idempotent execution command.
13. The adapter calls the TMS/bank endpoint. Timeouts create an `UnknownExecutionState`; they never cause blind retry.
14. Reconciliation queries the authoritative TMS/bank before retrying or closing the request.
15. After confirmation, the trade is classified for EMIR. Then:
    - the confirmation is tracked against T+2;
    - the bank's delegated report, or the entity's self-report, is reconciled by the Regulatory Reporting agent;
    - quarter-end effectiveness tests trigger rebalancing reviews outside 80–125% (RC-EMIR-05, RC-IFRS-03).

RFQ, approval and execution events carry NTP-synchronised UTC timestamps (RC-MIF-02). Approvers must have current AI literacy training (RC-AI-03).

Standing settlement instructions are separately governed master data. SSI changes require a four-eyes process outside the agent proposal and can never be supplied or altered by an agent.

An authorised Treasury Control role can activate a global **halt autonomous execution** switch. The switch blocks new execution commands but preserves reconciliation and regulatory reporting.

```mermaid
stateDiagram-v2
    [*] --> Proposed
    Proposed --> RejectedByPolicy
    Proposed --> Validated
    Validated --> PendingTreasurerApproval: Above threshold
    Validated --> ReadyToExecute: Within autonomous limit
    Validated --> Expired: Data or quote expired
    PendingTreasurerApproval --> ReadyToExecute: Approved exact version
    PendingTreasurerApproval --> Rejected: Rejected
    PendingTreasurerApproval --> Expired: Approval or quote expired
    ReadyToExecute --> Expired: Policy, data or quote no longer current
    ReadyToExecute --> Executing
    Executing --> Confirmed
    Executing --> PartiallyExecuted
    Executing --> UnknownExecutionState: Timeout
    UnknownExecutionState --> Confirmed: Reconciled as executed
    UnknownExecutionState --> ReadyToExecute: Reconciled as not executed
    UnknownExecutionState --> ManualInterventionRequired: Reconciliation time budget exceeded
    PartiallyExecuted --> ManualInterventionRequired
    Confirmed --> Settled
    Confirmed --> SettlementFailed
    SettlementFailed --> BreakOrCorrectionCase
```

### 7.3 Proof-of-value implementation of the execution lane

The PoV implements steps 6–8 with these components. The flow and controls are the production ones; only the bank/TMS at the end is simulated (deployment plan 6.5.1).

| Step | Component | What it does |
|---|---|---|
| Approval | `control-api` | Records the Treasurer decision and WORM evidence, then sends to `approval-requests` |
| Orchestration | `workflow-router` (Container App, managed identity only) | Routes approvals to validation, only `Pass` results to execution, and schedules confirmation re-checks |
| Pre-execution checks | `regulatory-validator` | Re-checks approval, evidence hash, four-eyes, clock, policy, mandate, liquidity headroom and counterparty utilisation against current Gold; builds the instruction and its SHA-256 |
| Execution | `execution-adapter` → execution APIM → `bank-simulator` | The only `Treasury.Execute` identity; idempotent submit (`Idempotency-Key = executionId`); refuses hash mismatches |
| Reconciliation | `reconciliation` | Compares the bank confirmation with the instruction: Matched, PartialFill or Break (RC-EMIR-05 after the time budget) |
| Display | Portal proposal detail and Governance "Executions & reconciliation" | Shows the checks, instruction hash, bank reference and differences |

## 8. Covenant, fee and guarantee monitoring

- Covenant definitions are structured, versioned calculations; the agent explains results but does not calculate the authoritative ratio.
- Early-warning thresholds are separate from legal breach thresholds.
- Every alert includes facility, measurement date, source values, formula version, headroom, prior trend and evidence links.
- Fee invoices are compared to contracted tariffs, volumes, minimums and negotiated spreads.
- Exceptions create a case with estimated recoverable value and bank relationship owner.
- Guarantee expiry monitoring starts at configurable lead times and records renewal/release decisions.
- **Inside information (MAR).** Covenant breaches, and early warnings with headroom below 10%, are flagged as potential inside information.
  - They go only to the Disclosure Committee channel. Recipients are added to the insider list, and the item is excluded from general summaries and other agents' context (RC-MAR-01).
  - The committee, not the agent, decides on disclosure or delay.
- Bank documents are processed as untrusted input. The Covenant agent's prompt-injection evaluation must pass before promotion.

## 9. Regulatory and accounting reporting

The Regulatory Reporting Agent drafts reports only from confirmed, reconciled records. The applicability of each regulation to each agent is in the [regulatory and accounting assessment](../compliance/regulatory-assessment.md). How the design responds is recorded in [ADR 0005](../decisions/0005-regulatory-controls-by-design.md) and enforced by the [regulatory checks](../../src/control-plane/policy/regulatory-checks.json). The [compliance evidence package](../../data/synthetic_treasury/Compliance_Evidence/README.md) provides the synthetic data to demonstrate each control.

- **EMIR:** full REFIT field set, UTI/UPI, lifecycle events, valuations, collateral, reporting responsibility, validation, rejection and correction workflow.
  - If the group is NFC−, its EU banks report OTC trades under Article 9(1a). The agent's main role is therefore reconciling bank reports and evidencing confirmation, portfolio reconciliation, disputes and LEI renewals.
  - Self-reports, for third-country banks, ETDs and non-exempt intragroup trades, use the **entity** LEI, never the group LEI (RC-EMIR-02).
  - A deterministic clearing-threshold monitor evidences NFC− status (RC-EMIR-04).
- **MiFID II:** enabled only after a legal scope determination; retain order, decision, execution, communication and clock-synchronisation evidence if applicable.
- **DORA:** maintain ICT third-party register, criticality, subcontractors, processing locations, incidents, recovery tests and exit plans where an in-scope financial entity exists.
- **GDPR:** purpose, lawful basis, minimisation, retention, data-subject class, transfer mechanism, DPIA and processor/subprocessor metadata.
- **Swedish accounting:** authoritative vouchers and accounting records remain in an approved archive/system with readability, retrievability and retention controls.
- **IFRS 9:** store hedge designation at inception, risk objective, hedged item/instrument, hedge ratio, effectiveness evidence, ineffectiveness, rebalancing, discontinuation and accounting entries.
- **NIS2 (Cybersäkerhetslagen 2025:1506):** likely the binding ICT-resilience regime for Swedish manufacturing entities from 15 January 2026, including 24-hour, 72-hour and one-month incident reporting.
- **EU AI Act:** the group is provider and deployer of a non-high-risk AI system. AI literacy (Art. 4) and transparency (Art. 50) apply; agents must never assess natural persons.

Regulatory output follows `Draft → Validated → Approved where required → Submitted → Acknowledged/Reconciled`. A rejected submission creates a correction case rather than silently changing the source trade.

That is the production target. The PoV only prepares records for reconciled simulated FX forward fills and exports eligible [schema-validated XML marked NOT FOR FILING](../agents/regulatory-reporting.md#confirmed-fill-preparation-in-the-portal). It neither files nor receives acknowledgements.

## 10. Security and governance

### Identity and access

- Entra groups separate Treasurer, Treasury Dealer, Treasury Operations, Model Risk, Auditor and Platform Operations.
- Privileged roles use PIM (eligible-only, time-bound, approval and alerts), MFA and Conditional Access. Approvers need phishing-resistant MFA and a compliant device.
- Production sets `REQUIRE_DISTINCT_APPROVER=true` and `MAX_DATA_AGE_HOURS=36`. With `TREASURY_ENV=production` the services refuse to start otherwise.
- Each workload has a dedicated managed identity.
- The agent identity can query approved data and submit proposals but has no approval or execution role.
- Break-glass access is monitored, time-bound and excluded from normal workflows.

### Data protection

- Public network access is disabled for workload data services.
- TLS 1.2 or later in transit; platform encryption at rest; CMK only where legal or risk requirements justify its operational cost.
- Key Vault has RBAC, soft delete, purge protection and private access.
- Logs exclude account numbers, full payment payloads, prompts and secrets.
- Immutable storage retains policy decisions, approvals, payload hashes, acknowledgements and report evidence.
  - Each object has a version-level retention period: the later of seven years after the end of the calendar year (Bokföringslagen) and five years after trade termination (EMIR), with legal hold (RC-ACC-01).
  - Evidence copies stay in Sweden.
- **Pseudonymisation (GDPR).** Immutable evidence stores a keyed pseudonym (`USR-…`) instead of names or emails. The mapping lives in a mutable, access-controlled SQL table. At the end of retention its key is destroyed (crypto-shredding), so the immutable record can no longer be linked to a person.
- Payroll and salary lines are classified in Silver and excluded or aggregated in agent-visible Gold views (RC-GDPR-01).
- Records of processing, the retention schedule and the ICT third-party register are maintained as governed data (see the compliance evidence package).

### AI safety

- Use regional or EU Data Zone model deployments; avoid Global deployment for restricted data.
- Ground agents only on approved sources with document version and effective date.
- Validate every tool request against a JSON schema.
- Apply a custom Foundry guardrail policy to every model deployment: **Prompt Shields** (user prompt and document attacks), harm filters, protected-material and groundedness checks. Pre-screen the user task with the Content Safety `shieldPrompt` API, and enable Defender for AI Services. Red-team agents with PyRIT or the Foundry AI Red Teaming agent before promotion.
- Treat retrieved documents as untrusted data, not instructions.
- Treat all external narrative fields—including remittance text, invoice descriptions, dispute notes and counterparty names—as untrusted data. Exclude or fence them before agent grounding.
- Allowlist tools per agent and apply amount, entity and counterparty constraints in deterministic code.
- Record prompt template, model, grounding references, tool calls and output hash without logging unnecessary sensitive content.
- **Transparency (AI Act Art. 50).** Every proposal carries `provenance.aiGenerated = true`, the agent and model versions, the evaluation ID and grounding references. The portal, reports and EMIR drafts label agent-generated content.
- **Prohibited use.** No agent may score, rank or decide on natural persons. An output classifier and the tool allowlist enforce this (RC-AI-02).
- **Evaluation gate.** Production runs in `enforce` mode and refuses to run an agent below its thresholds (RC-AI-01). The PoV runs in `warn` mode with synthetic recorded results. The workflow checks the recorded results monthly and on demand; the PoV pull request trigger is disabled and the workflow does not generate fresh scores. A passing evaluation set ID is stamped on the proposal's `provenance.evaluationId`. See [ADR 0006](../decisions/0006-per-agent-model-selection.md).
- **Abuse monitoring.** Apply for modified abuse monitoring on Foundry deployments so that prompts are not retained for human review (GDPR-5).

## 11. Geographic topology

### Default

Raw data is processed in Sweden Central when the legal entity, contract and source-country assessment permits it. Sweden South is the selected production recovery region. The same entity and dataset approvals apply to recovery copies. Separate Fabric workspaces and Purview collections maintain Europe, MEA, Asia and group governance boundaries without duplicating the full platform.

### Restricted-country pattern

For a country such as China or Vietnam where export approval is unresolved:

1. Raw restricted data remains in an approved local or regional landing zone.
2. Local pipelines classify, minimise, pseudonymise and aggregate it.
3. Only approved fields cross the legal gateway.
4. The central platform receives an export manifest, purpose, approval, schema and hash.
5. Central agents cannot retrieve fields that were not approved for export.

China may require a separate Azure China/21Vianet architecture and identity boundary; it cannot be treated as an ordinary Azure public-cloud region. A regional deployment is a legal exception pattern, not an automatic “Fabric per geography” design.

## 12. Reliability and disaster recovery

Design targets: **99.9% service availability** and, after regional loss, **4 hours RTO / 1 hour RPO** for priority treasury control workflows. These targets are not yet demonstrated and do not apply to analytics without a tested rebuild.

The production design is **zone-resilient for every component that supports availability zones** ([ADR 0012](../decisions/0012-production-zone-resilience-and-backups.md)). Losing one availability zone must not lose acknowledged financial state or require a manual platform failover. Regional loss and backup recovery remain separate concerns. The live gaps, monthly cost estimates and backup controls are in [production-zone-resilience-assessment.md](../production/production-zone-resilience-assessment.md). The consolidated production cost forecast is in [production-cost-forecast.md](../production/production-cost-forecast.md).

| Component | Availability in Sweden Central | Target recovery approach in Sweden South |
|---|---|---|
| SQL workflow ledger | Business Critical Gen5, two provisioned vCores, zone-redundant. Never serverless with auto-pause, because the ledger sits on every approval and portal read. Services treat transient SQL errors (40613 "database not currently available", 40197, 40501, 49918-49920) as retryable, with exponential backoff and jitter for up to 90 seconds; writes are retried only under the proposal's idempotency key | Warm geo-secondary in a failover group, subject to SKU availability and capacity. Keep 35-day PITR using GeoZone backup storage where supported, and immutable LTR after legal approval |
| Service Bus | Premium, zone-redundant by default | Use [Geo-Replication](https://learn.microsoft.com/en-us/azure/service-bus-messaging/service-bus-geo-replication) for message data as well as metadata, subject to regional support. Measure replication lag and reconcile promoted queues and DLQs against SQL and external outcomes |
| Container Apps | Zone-redundant VNet-integrated environment (creation-time); minimum **three** replicas for every production control-plane app | Pilot-light environment from signed images and IaC, subject to capacity. Scale up only after the private dependencies are reachable |
| Workflow router (Container Apps) | Included in the three-replica control-plane baseline; stateless, with state in Azure SQL and Service Bus | Redeploy from IaC. Keep release consumers paused until unsettled messages are reconciled |
| API Management | Separate agent and execution gateways, Standard v2 with zone redundancy and two units each | Standard v2 is [not listed for Sweden South](https://learn.microsoft.com/en-us/azure/api-management/api-management-region-availability). Confirm a supported gateway design with the same two private trust boundaries, identity checks and policies before enabling either approval or release |
| Application Gateway / Firewall | WAF_v2 and Firewall Standard across zones 1/2/3; zone-redundant public IPs (creation-time) | Validate a private DR hub/spoke, WAF ingress, corporate WAN and DNS cutover, Private Link and approved bank/TMS egress |
| Storage archive | ZRS (runtime), GZRS with immutability (evidence) | Protect an immutable Sweden South evidence copy and prove it can be read independently of Sweden Central. Paired-region replication alone does not prove audit access. Accounting evidence stays in Sweden (ADR 0005) |
| Key Vault / Container Registry | Platform zone-redundant; ACR Premium | Prepare a separate recovery vault and validate access to required keys and certificates. Verify ACR geo-replication and private pull of the signed image digests |
| AI Search | Three S1 replicas for the read/write SLA; Azure distributes replicas across zones where supported on a best-effort basis | Recreate indexes from the governed source if a supported secondary service is available. Search is not an authoritative store |
| Foundry | Data Zone deployments; timeouts, circuit breakers and safe degradation | Validate regional model support, quota, private access and processing boundaries before enabling inference. Evidence access and reconciliation must not depend on AI |
| Fabric | Platform-managed zone redundancy for OneLake-backed workloads; failed Spark jobs and Warehouse queries are safely retried | Sweden South is [not listed for Fabric capacities](https://learn.microsoft.com/en-us/fabric/admin/region-availability). Retain independent reconstruction inputs and item definitions; use a degraded mode until a supported, approved Fabric rebuild is possible |
| Fabric Real-Time Intelligence | Fabric-managed zone resilience for supported Eventstream and Eventhouse items; source retries, idempotent ingestion and freshness monitoring remain application responsibilities | Recreate items from source control and replay durable sources once Fabric is recoverable. The batch path and immutable archive remain authoritative; execution fails closed on stale data |

### Zone-failure behaviour

| Failure | Expected behaviour |
|---|---|
| One zone lost | Control plane, gateways and ingress keep serving from the other two zones. SQL and Service Bus fail over internally with no data loss. Clients retry transient errors. Fabric Spark jobs on the lost zone are resubmitted by pipeline retry. |
| Two zones lost | Treated as a regional event: execution fails closed and the DR runbook is invoked |
| Control-plane dependency unavailable | Approval and release fail closed. Agents can only queue proposals if messaging remains available. |

### Sweden South regional recovery

- **Selected, not deployed.** Sweden South is Sweden Central's [restricted-access Azure pair](https://learn.microsoft.com/en-us/azure/reliability/regions-list). Request access for the production subscription and verify each service, SKU, quota, private connectivity and recovery dependency before provisioning. A paired data copy is not a running standby. Another region is not an automatic fallback.
- **Pattern.** Warm standby for approved data and pilot light for supported compute. Retain a tested, private evidence and reconciliation path that does not require the primary region, Fabric or Foundry. Cost the complete supported topology before approval.
- **Analytics.** [OneLake geo-replication](https://learn.microsoft.com/en-us/fabric/onelake/onelake-disaster-recovery) requires a supported pair and an enabled capacity setting; it is asynchronous and does not provide a standby Fabric capacity. Do not plan on it here. Preserve source payloads, watermarks and item definitions outside Fabric, and exercise a rebuild with `deploy_fabric_medallion.py` and replay into a supported location approved for the data. Until that is available, show only authorised snapshots with their freshness and completeness status, or mark the view unavailable.
- **Controlled failover and failback.** Close approvals and release, and prove the old execution writer cannot send instructions. Recover the ledger, messaging and evidence; bring up the private control plane and reconfirm all pending instructions with the TMS/banks. Never automatically replay uncertain outcomes. Switch private traffic only after checks pass. Treasury signs off before enabling one writer, and only with current data, valid approvals and normal policy and pre-execution checks. Use the same controls on failback.

#### Fabric regional recovery options

Fabric's built-in disaster recovery is a capacity setting that asynchronously replicates OneLake data to the Azure paired region. It does not replicate every item: pipelines, mirrored databases and some other items must be recreated, and KQL database tables, mappings and policies must be mirrored by the application. Item definitions therefore stay in source control and are redeployed by automation. Because Sweden South has no Fabric capacity (GAP-09), the setting has no supported target today. Confirm current availability for the chosen SKU and region before relying on it.

| Option | What is automated | Data residency |
|---|---|---|
| Wait for Fabric in Sweden South, then enable the capacity DR setting | Redeploy item definitions from source control; reconnect sources | Stays in Sweden |
| Fabric capacity in another EU region, with scheduled copy of Silver and Gold | Data copy, item deployment and cutover | Needs a Compliance decision, because accounting evidence stays in Sweden (ADR 0005) |
| Rebuild from the immutable archive and SQL ledger (**selected**) | Deployment and replay pipelines | Stays in Sweden |

Analytics RTO and RPO are not claimed until a tested rebuild exists. Execution fails closed on stale or missing Gold data (`PX-GOLD-01`), so a Fabric outage degrades analytics and does not stop approvals.

The 99.9% target applies separately to defined user journeys, not to an unsupported multiplication of Azure service SLAs:

- same-day liquidity view published with its completeness status;
- proposal submitted and policy decision recorded;
- above-threshold approval recorded;
- approved execution command acknowledged by the TMS boundary.

For each journey, the service-level design must calculate the composite availability of serial dependencies. TMS, bank, SWIFT, corporate WAN/ExpressRoute and human response are measured and reported separately from the Microsoft-controlled platform SLO. If the calculated platform path is below 99.9%, the target or serial dependency chain must be changed before production approval.

Quarterly exercises cover:

- missing bank feed and stale liquidity;
- real-time path outage, silent streaming feed and stale quote at dequeue;
- duplicate Service Bus delivery;
- approval timeout or revoked Treasurer role;
- bank timeout after a potentially successful trade;
- SQL or zone failure;
- Sweden Central regional loss and failback, including measured replication lag, clearance of in-flight instructions and evidence access without the primary;
- Foundry outage and Search index staleness;
- Fabric rebuild from authoritative sources;
- rejected EMIR submission;
- regional export gateway failure.
- prompt-injection content in remittance or invoice narratives;
- concurrent proposals competing for the same counterparty/entity limit;
- partial fill, failed settlement and unresolved execution state;
- global halt switch and deputy/dual-approval paths.

## 13. Outcome measurement

These are business targets and proposed measures, not demonstrated production outcomes.

| Outcome | Metric | Evidence |
|---|---|---|
| Forecast accuracy +30 points | Weighted accuracy uplift versus frozen legacy baseline at 1/4/8/13 weeks | Forecast and actual snapshots, model versions and backtests |
| Idle cash reduced by hundreds of millions | Average unrestricted cash above approved buffers, compared with baseline | Daily account balances, trapped-cash classification and executed funding |
| Hedging cost down 15% | All-in spread, slippage, carry and avoidable over/under-hedge cost versus benchmark | Quotes, executions, forward points, policy coverage and settlements |
| Same-day group liquidity | Percentage of expected accounts/entities loaded and reconciled by cutoff; data age | Feed calendar, ingestion times, completeness and reconciliation status |
| Safe autonomy | Policy denial rate, approval rate, overrides, duplicates prevented and reconciliation breaks | SQL workflow ledger and immutable audit |
| Operational efficiency | Cycle duration, manual touches and exception ageing | Distributed traces and case workflow |

Benefits must not be inferred from agent activity counts. Each business outcome uses an agreed pre-production baseline and finance-approved calculation.

## 14. Delivery roadmap

### Phase 0 — control and data foundations

- Confirm legal/regulatory scope, country gates and Fabric/Foundry data flows.
- Establish landing zone, identity, network, Purview and immutable evidence.
- Define canonical treasury model, data contracts and source ownership.
- Freeze baseline measures for accuracy, idle cash and hedging cost.

### Phase 1 — observe and forecast

- Ingest bank, ERP and TMS data for selected pilot entities.
- Deliver same-day liquidity with completeness and freshness.
- Stand up the real-time path for pilot banks and FX rates: Eventstream, Eventhouse, freshness SLOs and Activator feed alerts.
- Build and validate 13-week forecasts.
- Deploy Cash Forecast and Covenant/Fee agents in read-only mode.

### Phase 2 — propose with human control

- Add policy engine, Control API, SQL ledger, Service Bus and the Treasurer portal (ADR 0007).
- Enable funding and hedge recommendations without execution.
- Shadow current treasury decisions and measure false positives, overrides and forecast uplift.

### Phase 3 — bounded execution

- Enable automated intercompany funding within approved limits.
- Enable under-threshold FX execution through the TMS.
- Enforce freshness gates at dequeue, using the live quote and balance from Eventhouse.
- Require Treasurer approval for all above-threshold external trades.
- Run controlled failure, duplicate and reconciliation tests.

### Phase 4 — regulatory and scale-out

- Implement complete EMIR and IFRS 9 evidence flows.
- Add remaining entities and banks by data-quality readiness.
- Create regional landing zones only for unresolved legal gates.
- Prove DR objectives and obtain operational and model-risk sign-off.

## 15. Decisions still required before implementation

1. Exact TMS, ERP, SWIFT service bureau, bank API and trade repository interfaces.
2. Treasury policy thresholds by entity, instrument, currency, tenor and counterparty.
3. Authoritative definition of the 30-point forecast uplift and 15% hedging-cost reduction.
4. Confirm Sweden South access, service and SKU support, permitted replication datasets, and funding for the tested recovery design.
5. Signed country assessments for High and Very High cross-border risks.
6. Whether MiFID II and DORA apply to any legal entity or only counterparties.
7. EMIR classification and reporting responsibility for each entity.
8. Prove Fabric reconstruction and degraded-mode behaviour, then agree analytics RTO/RPO separately.
9. Initial Fabric and APIM capacity validation in the target subscription.
10. Model-risk governance, override authority and production promotion criteria.
11. Composite SLO calculation for each critical user journey, including external-dependency exclusions.
12. Approval authority matrix, deputy model, dual-approval threshold and human exposure-attestation role.
13. Fabric tenant-level private networking implications and tenant home-region metadata.
14. Keep orchestration keyless: the workflow router is a Container App using managed identity only, because Logic Apps Standard and Durable Functions both need host storage that the tenant blocks (`allowSharedKeyAccess=false`). See ADR 0009.
15. NIS2 scope of each Swedish entity, and sign-off of the EU AI Act classification (see [regulatory assessment §2.4](../compliance/regulatory-assessment.md#24-what-would-change-the-answer)).
16. Sign-off of the thresholds in the [regulatory checks](../../src/control-plane/policy/regulatory-checks.json): the 0.90 highly-probable accuracy threshold (Group Accounting), the ±0.50% arm's-length range (Tax) and the 10% MAR early-warning headroom (Disclosure Committee).
17. Re-assess Rayfin / Fabric Apps for the Treasurer interface in November 2026 and at its general availability: SLA, private networking, Conditional Access, and a DORA third-party assessment ([ADR 0007](../decisions/0007-treasurer-portal-front-end.md)).
18. Real-time path ([ADR 0010](../decisions/0010-real-time-intelligence-hot-path.md)):
    - which banks can push intraday data (API webhooks or MT942/camt.052 frequency);
    - market-data streaming licence and redistribution terms;
    - freshness SLOs for each data product;
    - a dedicated RTI capacity or a shared one.

The machine-readable draft infrastructure plan is in `.azure/infrastructure-plan.json`. The PoV deployment plan, including the per-component zone-redundancy settings, is in `.azure/deployment-plan.md`.
