# Architecture trade-offs and technology selection

This document explains why the [agentic treasury architecture](treasury-agent-azure-architecture.md) looks the way it does. It covers:

1. The case study requirements that drive every decision.
2. The cross-cutting trade-offs that shaped the overall design.
3. For each architecture plane: what was chosen, why it fits, and which Azure alternatives were considered and discounted.
4. The differences between the proof of value (PoV) and the production target, and why they are acceptable.
5. The conditions under which a discounted option should be reconsidered.

It complements the per-resource reasoning in [`.azure/infrastructure-plan.json`](../../.azure/infrastructure-plan.json) and the [architecture decision records](../decisions/README.md).

> Discounted does not mean wrong. Most of the alternatives below are good Azure services. They were discounted because they fit *these* requirements less well, or because they add a platform without adding a capability that the case study needs.

---

## 1. Requirements that drive the decisions

| ID | Requirement (from the case study) | Architectural consequence |
|---|---|---|
| R1 | 60 entities, 40 banks, 25 currencies across Europe, MEA and Asia | One canonical treasury data model; many heterogeneous sources; multi-currency calculation |
| R2 | Same-day group liquidity view | Intraday micro-batch ingestion, completeness and freshness shown with every number |
| R3 | Cash forecast accuracy **+30 points** | Governed ML on reconciled history; reproducible backtests against a frozen baseline |
| R4 | Reduce idle cash by **hundreds of millions** | Intercompany funding proposals that can be executed within policy |
| R5 | Hedging cost **down 15%** | Net exposure calculation, multi-bank RFQ and evidence of spread and slippage |
| R6 | Agents **propose and execute** funding and FX **within policy** | Autonomy that is bounded by deterministic, versioned policy, not by model confidence |
| R7 | **Treasurer approves** all external trades above thresholds | Durable approval state bound to an exact request version; segregation of duties |
| R8 | Monitor covenants, bank fees and guarantees | Versioned deterministic calculations; agents explain rather than calculate |
| R9 | Prepare regulatory reporting (EMIR, IFRS 9, Swedish accounting, potentially MiFID II and DORA) | Reports only from confirmed, reconciled records; immutable evidence |
| R10 | Swedish headquarters; data from high-risk jurisdictions | Sweden Central primary; EU Data Zone AI; exception-only regional landing zones |
| R11 | Business-critical: 99.9% availability, RTO 4 h, RPO 1 h | Zone redundancy; a recoverable ledger; execution that fails safe without AI or analytics |
| R12 | Auditable and secure | Private networking, managed identity, immutable archive, end-to-end correlation |

---

## 2. Cross-cutting trade-offs

These decisions shape the whole architecture, rather than a single component.

### 2.1 Autonomy versus control

| Option | Assessment |
|---|---|
| **Agents propose; deterministic services validate, auto-approve within delegated limits, route the rest to the Treasurer, and execute** (chosen, [ADR 0001](../decisions/0001-agents-propose-deterministic-services-execute.md)) | Satisfies R6 and R7 together. The model can be wrong or manipulated without moving money. Every decision can be reproduced from the ledger. |
| Agents call the TMS or bank tools directly, with prompt-level guardrails | Fastest to build and the most "agentic" demo. Rejected because a prompt is not a control: prompt injection through remittance text, hallucinated amounts or a mis-selected tool would execute a real trade. It also cannot evidence segregation of duties to auditors. |
| No execution; agents only advise | Safe, but fails R4 and R6. The idle-cash and hedging benefits depend on timely execution. |

**What we gave up:** more components to build and run (policy engine, ledger, approval portal, two gateways). An agent-only design would have roughly half the moving parts.

**Why it is still right:** in treasury the cost of one wrong irreversible action outweighs years of extra engineering. The design also lets autonomy grow safely: raising a policy threshold is a reviewed configuration change, not a model change.

### 2.2 Centralised versus regional platform

| Option | Assessment |
|---|---|
| **Sweden Central primary; regional landing zones only where a signed country assessment requires one** (chosen) | One data model, one capacity and one set of controls for most entities. Matches the hosting decision tree (DEC-01 to DEC-04) in the regulatory classification. |
| A full platform per geography (Europe, MEA, Asia) | Simplest residency story. Rejected because it triples cost and operations, fragments the group liquidity view (R2) and creates three forecast stacks to govern. Most entities can lawfully be processed in the EU. |
| A single global platform with no exception pattern | Cheapest. Rejected because some jurisdictions (for example China and Vietnam) may restrict export of raw records. China may require a separate Azure operated by 21Vianet boundary. |

**What we gave up:** a single uniform deployment. Exception countries will have a different, more complex pattern.

### 2.3 Analytical, transactional and evidence stores kept separate

| Store | Role | Why it is not merged with the others |
|---|---|---|
| Fabric OneLake | Analysis, forecasting, liquidity views | Optimised for scans and Delta tables, not for ACID, row-level workflow transitions |
| Azure SQL Database | Workflow ledger, limit reservations, approvals | Strong consistency and transactions; must work when Fabric or Foundry is unavailable |
| Immutable Blob Storage | Regulatory and audit evidence | Write-once retention that cannot be shortened, even by an administrator |
| TMS, banks and SWIFT | Systems of record for execution and settlement | The group's existing authoritative systems; the platform reconciles to them |

**What we gave up:** data appears in more than one place, which requires reconciliation flows and lineage. A single store would be simpler, but no single Azure service is simultaneously the best analytical engine, the best transactional ledger and a WORM archive.

### 2.4 Build versus low-code

| Option | Assessment |
|---|---|
| **Code for policy, workflow and execution in independently identified Container Apps** (chosen) | Policy logic and state transitions are unit-testable, versioned and reviewable. Service Bus provides durable hand-offs and scheduled re-checks; Azure SQL remains the authoritative state machine. |
| Low-code everywhere (Logic Apps or Power Automate holds policy rules) | Faster initially. Rejected because limit arithmetic, hedge ratios and concurrent reservations are hard to test exhaustively in a designer and hard to evidence to model-risk and audit. |
| Logic Apps Standard for orchestration | Initially selected for approvals, timers and visual run history. Retired because the tenant enforces `allowSharedKeyAccess=false` on storage accounts and the runtime could not start without shared-key host storage. |

### 2.5 Security posture versus cost and complexity

The production design uses private endpoints, Azure Firewall Standard, two zone-redundant API Management Standard v2 gateways and Azure SQL Business Critical. These are expensive choices. They are justified because the platform can move money and holds bank, trade and regulatory data. The PoV uses lower SKUs (section 9) because its data is synthetic and its execution endpoints are simulated.

### 2.6 Resilience versus regional limitations

Sweden Central is the zone-resilient primary, and its restricted-access pair **Sweden South** is the [selected DR target](treasury-agent-azure-architecture.md#sweden-south-regional-recovery). It keeps the planned ledger and statutory evidence copies in Sweden, but the pair does not guarantee workload recovery. Fabric capacities and Standard v2 APIM are not listed in Sweden South. The design therefore keeps independent analytics rebuild inputs and requires a supported gateway design. It does **not** claim the 4-hour RTO for analytics, and does not release instructions against stale or incomplete data.

**Alternative discounted:** choosing West Europe or North Europe as the primary for broader paired-region service coverage. Keeping the primary in Sweden Central preserves Swedish placement and zone resilience without relocating the core platform. Any separate recovery location for an unsupported workload needs its own architecture and data-residency approval.

---

## 3. Data and insight plane

### 3.1 Analytics platform: Microsoft Fabric

**Current baseline:** Power BI is excluded from production; the [cost forecast](../production/production-cost-forecast.md) sizes Fabric at F16 without it. The existing PoV report remains a demonstration feature, not a production dependency.

**Chosen:** Microsoft Fabric (Data Factory, Lakehouse, Warehouse and Data Science on OneLake), F2 for the PoV and an F16 production baseline, sized without Power BI and to be right-sized after load testing.

**Why it fits:**

- **One platform for R2, R3 and reporting.** Ingestion, medallion transformation, ML forecasting and SQL serving share one copy of data in OneLake. Production portal charts consume governed Gold views through the Control API without a Power BI reporting dependency.
- **Governance built in.** Workspace roles, sensitivity labels, lineage and Purview integration support the data-classification controls (CTL-01, CTL-03).
- **Simple capacity model.** One capacity SKU covers all workloads. It can be paused, which keeps the PoV cheap.
- **T-SQL access for agents.** The Gold Warehouse exposes governed `treasury.*` views. Agents query a narrow, versioned contract instead of raw tables (CTL-03).

**Trade-offs accepted:**

- Fabric is SaaS. It does not sit inside the solution VNet; network isolation relies on tenant settings, managed private endpoints and private links at tenant or workspace level (open decision 13).
- Tenant metadata is not fully located in the capacity region (GAP-08).
- No published Fabric capacity in Sweden South (GAP-09); preserve independent rebuild inputs as described above.
- Capacity is shared. A heavy Spark job can contend with Warehouse queries; F16 is a planning choice, not proven production sizing. The planned streaming path also needs separate sizing.

**Alternatives considered and discounted:**

| Alternative | Why discounted | When to reconsider |
|---|---|---|
| **Azure Databricks + ADLS Gen2** | A strong lakehouse and ML platform, with Unity Catalog. Discounted because it adds a separate platform, cost model and security model. The forecasting workload (weekly, entity-level, batch) does not need Databricks-specific capabilities. Power BI is not required by either option in the current production baseline. | If the group already standardises on Databricks, or forecasting grows into large-scale feature engineering or streaming ML. Fabric can read Databricks Delta tables through OneLake shortcuts, so this is not a one-way door. |
| **Azure Synapse Analytics** | Microsoft's strategic analytics investment is now Fabric, and Synapse receives limited new capability. Starting a new platform on Synapse would create a near-term migration. | Not for a new build. |
| **Azure SQL or Azure SQL Managed Instance as a data warehouse** | Fine for a single relational store. Poor fit for raw multi-format bank and ERP files, ML notebooks and Delta-based lineage across Bronze, Silver and Gold. | Small, purely relational scope. |
| **Azure Data Explorer / Fabric Real-Time Intelligence** | Excellent for high-frequency telemetry and event streams. Bank statements and ERP extracts arrive as periodic files and API snapshots, so micro-batch meets R2 more simply. | If banks provide true real-time payment events (for example ISO 20022 camt.054 notifications at volume) and intraday decisions depend on second-level latency. |
| **A separate Fabric capacity per geography** | Triples capacity cost and fragments the group view. | Only where a signed country assessment requires regional processing (DEC-04). |

### 3.2 Medallion layout and reconciliation gate

**Chosen:** Bronze, Silver and Gold, with a Governance reconciliation gate that blocks Gold unless Silver plus quarantine equals the Group_Wide control totals ([ADR 0002](../decisions/0002-fabric-medallion-with-reconciliation-gate.md)). For the PoV, one workspace per layer ([ADR 0003](../decisions/0003-fabric-workspace-layout.md)).

**Why it fits:** agents act on Gold. If Gold can be published from incomplete or duplicated data, agents propose actions on a false liquidity position. Failing closed is safer than publishing optimistically.

**Trade-offs accepted:**

- A failed reconciliation delays the liquidity view. This is intentional, and the dashboard shows freshness and completeness rather than stale numbers.
- One workspace per layer is clear for demonstrating access boundaries, but becomes 12 workspaces across dev, test and prod and starts more Spark sessions on a small capacity.

**Alternatives discounted:**

| Alternative | Why discounted |
|---|---|
| A single schema-enabled lakehouse (`bronze`, `silver`, `gold` schemas) | Simpler and cheaper. Discounted for the PoV only, to make raw-versus-published access boundaries visible. ADR 0003 recommends it for production. |
| Dataflow Gen2 for all transformations | Good for simple low-code shaping. Notebooks were chosen for typed schema enforcement, quarantine logic and testable code. Dataflow Gen2 remains an option for simple source shaping. |
| Loading Group_Wide data as another source | Would double-count balances. Group_Wide is used only as a control total. |

### 3.3 Ingestion

**Chosen:** Fabric Data Factory pipelines and connectors, with an on-premises or VNet data gateway for ERPs, and bank and TMS feeds through approved adapters behind API Management.

**Alternatives discounted:**

| Alternative | Why discounted |
|---|---|
| Azure Data Factory (standalone) | Very similar capability, but a separate resource and billing outside the Fabric capacity. Fabric Data Factory keeps ingestion in the same governance boundary. Standalone ADF remains a reasonable choice if managed VNet integration runtime features are required that Fabric does not yet offer. |
| Event Hubs for all feeds | Built for streaming telemetry. Most treasury sources are files or snapshot APIs. Can be added for specific real-time bank feeds. |
| Direct bank connectivity from Fabric | Bank channels require certificates, deterministic egress IPs and audited access. These belong in the integration plane, behind Azure Firewall and APIM, not in an analytics tool. |

### 3.4 Forecasting: Fabric Data Science batch ML

**Chosen for the PoV:** one global Spark ML gradient-boosted model trained in a Fabric notebook, saved as a versioned
Gold Lakehouse artifact and registered in a governed Delta table. It uses time-safe lags, rolling levels, annual
seasonality, location and cash-flow category, and is assessed with a recursive 13-week holdout. Daily batch scoring
reuses the model; retraining is monthly. A hierarchical ensemble remains the production evolution after challengers
demonstrate measurable incremental value. The agent explains the forecast; it does not produce it. See ADR 0011.

**Why it fits R3:** a +30-point accuracy claim must be reproducible. Classical and gradient-boosted models on structured cash-flow history are explainable, can be backtested without data leakage and can pass model-risk review. A large language model is not a numerical forecaster and cannot be validated in the same way.

**Alternatives discounted:**

| Alternative | Why discounted | When to reconsider |
|---|---|---|
| **Azure Machine Learning** | Stronger MLOps: managed online endpoints, registries, responsible-AI dashboards and independent model governance. Discounted initially because forecasts are weekly batch outputs and a second ML platform adds cost and integration. | If model-risk management requires an independent MLOps platform, or if forecasts must be served online with low latency. |
| **LLM-generated forecasts** | Not numerically reliable, not reproducible and hard to validate. LLMs are used to explain drivers and anomalies instead. | Not recommended. |
| **Time-series foundation models** | Promising, but they need careful evaluation for treasury data, explainability and residency. They can be added as a challenger model in the champion/challenger set. | As a challenger once the baseline is frozen. |
| **Fabric AutoML only** | Useful for a quick baseline but limited control over hierarchy reconciliation and prediction intervals. | Use for a first baseline. |

### 3.5 Serving and reporting

**Chosen:** Gold lakehouse tables published by Spark, exposed through Warehouse `treasury.*` views and the Control API to native portal charts. Direct Lake / Power BI reporting is retained only in the existing PoV experience, not required by production.

**Alternative discounted:** writing Gold directly into the Warehouse from Spark across workspaces. This adds a cross-workspace write dependency; views over the Gold lakehouse avoid it (ADR 0002).

---

## 4. Agent intelligence plane

### 4.1 Agent runtime: Microsoft Foundry

**Chosen:** Microsoft Foundry project with Foundry Agent Service, six prompt-based agents (Cash Forecast, Intercompany Funding, FX Hedging, Covenant and Fee, Regulatory Reporting, Treasury Supervisor), each with an allow-listed set of tools.

**Why it fits:**

- **Enterprise controls on the model.** Entra ID, managed identity, private networking, content safety and EU Data Zone deployments (DEC-05, CTL-13) are available on the same resource.
- **Tool calling with typed contracts.** Agents call OpenAPI tools published by the tool gateway. Each tool has a JSON schema, which matches the typed-proposal contract.
- **Evaluation and tracing.** Built-in evaluation and tracing support model-risk review and Application Insights correlation.
- **Model choice.** Different models can be deployed for different agents without changing the platform.

**Trade-offs accepted:**

- Model inference is a fallible external dependency. The control plane must continue without it (section 7, R11).
- Foundry thread state is not used as business state. Agents are stateless per invocation; SQL, OneLake and the archive hold durable context. This gives up some conversational convenience in exchange for auditability and recoverability.

**Alternatives considered and discounted:**

| Alternative | Why discounted | When to reconsider |
|---|---|---|
| **Custom orchestration on Container Apps (Semantic Kernel, Microsoft Agent Framework, LangGraph) calling Azure OpenAI** | Maximum flexibility and portability. Discounted as the *default* because it requires building tool hosting, tracing, evaluation and safety integration that Foundry already provides. Note that the deterministic control plane is already custom code; this choice concerns only the reasoning layer. | If multi-agent coordination becomes complex enough to need code-defined graphs, or if Foundry Agent Service lacks a needed feature in Sweden Central. Agent Framework can run against Foundry, so this is incremental. |
| **Microsoft Copilot Studio** | Fast low-code agents, good for Teams and Microsoft 365. Discounted for the core treasury agents because of weaker control over typed tool contracts, private networking to the treasury spoke and model-risk evaluation. | As a *front end*: a Teams agent that lets treasurers ask questions of Gold data or see proposal status, without execution rights. |
| **Fabric Data Agent only** | Good natural-language Q&A over Fabric data. It cannot draft typed funding or hedge proposals, call the policy API or retrieve policy documents with the required controls. | As a read-only tool that Foundry agents call for ad-hoc data questions. |
| **Azure OpenAI with direct API calls and no agent service** | Simplest. Discounted because tool orchestration, threads and evaluation would be hand-built in every service. | For a single, simple explanation task. |
| **One Foundry account per geography** | Adds cost and operations with no residency benefit when EU Data Zone deployment already satisfies DEC-05. | If a regional landing zone requires local inference. |

### 4.2 Model deployment type: EU Data Zone

**Chosen:** Data Zone Standard deployments (PoV: `gpt-4.1-mini` for reasoning, `text-embedding-3-small` for embeddings).

| Option | Assessment |
|---|---|
| **Data Zone Standard (EU)** (chosen) | Prompts and completions are processed within the EU Data Zone. Pay-as-you-go. Good capacity in Sweden Central (2,000 units available at planning time). |
| Global Standard | Highest availability and capacity, and often the newest models first. Rejected because prompts may be processed outside the EU (GAP-10). Not acceptable for restricted treasury data. |
| Regional Standard | Strongest locality (Sweden Central only). Lower capacity and model availability. Valid where a specific dataset requires it. |
| Provisioned throughput (PTU) | Predictable latency and cost at high volume. Not justified at PoV volume; reconsider once production token usage is measured. |

**Model size trade-off:** `gpt-4.1-mini` was chosen for cost and latency because agents explain and draft, while all arithmetic is recomputed deterministically. A larger reasoning model may be justified for the Regulatory Reporting and Supervisor agents after evaluation. The architecture allows a per-agent model choice.

### 4.3 Knowledge retrieval: Azure AI Search

**Chosen:** Azure AI Search (S1; three replicas in production for the read-write SLA), indexing versioned policies, mandates, procedures and regulatory sources held in a separate Storage account.

**Why it fits:** hybrid keyword and vector search with semantic ranking, security filters by document version and effective date, private endpoints and a native integration with Foundry. Indexes are rebuildable from governed source documents, so Search is never a system of record.

**Alternatives discounted:**

| Alternative | Why discounted |
|---|---|
| Cosmos DB vector search | Good when vectors live next to operational documents. Here, the documents are a governed policy library, not operational records, and AI Search provides better ranking and filtering for that use. |
| Azure SQL or PostgreSQL vector search | Keeps retrieval in the ledger database, but mixes untrusted retrieved content with authoritative workflow state and lacks semantic ranking. |
| Direct Blob retrieval or putting documents in prompts | No ranking, version filtering or access trimming; increases token cost and prompt-injection surface. |
| SharePoint as the only source | Convenient for authors, but policy approval, versioning and effective dating must be controlled. SharePoint can be the authoring source, with approved versions published to the knowledge Storage account. |

---

## 5. Deterministic control plane

### 5.1 Compute: Azure Container Apps

**Chosen:** Container Apps (consumption for the PoV; zone-redundant workload profiles in production) for the policy engine, proposal and approval API, RFQ service, reconciliation worker and regulatory validator.

**Why it fits:** independently versioned services, scale to zero, Dapr and KEDA (for example, scaling on Service Bus queue depth), managed identity, VNet integration and no cluster to operate.

**Alternatives discounted:**

| Alternative | Why discounted | When to reconsider |
|---|---|---|
| **Azure Kubernetes Service** | Full control over networking, scheduling and service mesh. Discounted because five to ten services do not justify the cluster operations, upgrades and security hardening. | If the group already runs a hardened AKS platform, or needs features Container Apps does not offer. |
| **App Service** | Simple and mature. Less suitable for event-driven workers that scale on queue depth, and each app needs a plan. | For the approval portal alone, it would be acceptable. |
| **Azure Functions** | Good for small event handlers. The policy engine and workflow router are cohesive, versioned services with their own tests; containers make dependencies and versioning explicit. | If a future workflow needs native Durable Functions replay and timers beyond the current Service Bus pattern. |
| **Logic Apps for all business logic** | See section 2.4: limit arithmetic is better expressed and tested in code. | Not recommended. |

### 5.2 Durable workflow: Container Apps workflow router

**Chosen:** a stateless workflow-router service on Container Apps. Service Bus Premium holds durable hand-offs and scheduled re-checks; Azure SQL owns proposal, approval, validation and execution state.

**Why it fits:** it works with keyless private infrastructure, keeps transitions explicit and testable, and uses the same managed-identity, deployment and observability model as the rest of the deterministic control plane. Deterministic `MessageId`s and Service Bus duplicate detection make redelivery idempotent.

**Trade-offs accepted:**

- There is no low-code visual designer or built-in visual run history. Application Insights supplies operational traces, while SQL and immutable Storage remain the audit evidence.
- Connectors and approval UX are explicit services rather than built-in workflow actions.

**Alternatives discounted:**

| Alternative | Why discounted |
|---|---|
| **Logic Apps Standard** | Its host storage could not start under the tenant requirement `allowSharedKeyAccess=false`; retaining it would require weakening a security control. |
| **Durable Functions** | Code-first and testable, but adds another runtime while the current three-lane router only needs queue hand-offs, scheduled enqueue and idempotent consumers. |
| **Power Automate** | Citizen-developer tool with environment-level governance outside the Azure landing zone. Not suitable for a financial execution path. |
| **Agent-owned orchestration (the Supervisor agent drives the cycle)** | Violates ADR 0001. A probabilistic component would own state transitions. The Supervisor coordinates and escalates; SQL and the workflow router own the state machine. |
| **Dapr workflow in Container Apps** | Code-first and portable. Valid if workflow complexity grows, but unnecessary for the current explicit queue transitions. |

### 5.3 Messaging: Service Bus Premium

**Chosen:** Service Bus Premium (one messaging unit for the PoV; zone-redundant with a geo-secondary in production) for execution commands, with dead-letter queues, sessions for ordering and duplicate detection.

**Why it fits:** execution commands must be delivered reliably, in order per counterparty or entity, buffered through TMS or bank outages, and never lost. Premium adds VNet and private endpoint support, predictable performance and availability zones.

**Trade-offs accepted:** duplicate delivery is still possible. Idempotency keys in SQL and reconciliation with the TMS are mandatory, and a timeout leads to `UnknownExecutionState`, never to a blind retry.

**Alternatives discounted:**

| Alternative | Why discounted |
|---|---|
| Service Bus Standard | No private endpoints or availability zones; shared capacity. Not acceptable for financial commands. |
| Event Grid | Push-based notifications for state changes. No ordered, transactional command queue with dead-lettering semantics suited to execution. It is a good complement for "something changed" events. |
| Event Hubs | Built for high-throughput streams and replay, not for per-command acknowledgement, sessions or dead-lettering. |
| Storage queues | No sessions, ordering, duplicate detection or transactions. |
| Synchronous API chaining | A bank or TMS outage would fail the whole chain and lose intent. |

**Agent runs (implemented, [ADR 0013](../decisions/0013-async-agent-runs-and-briefing-cache.md)):** the portal used to wait up to three minutes on one request for an agent answer. Runs are now asynchronous. The Control API returns a run id at once, the runner reports progress and the result on the session-enabled `agent-run-results` queue, and the portal polls for status. Completed briefings are cached in `treasury.agent_runs` by agent, question and entities, and are reused while the Gold data date is unchanged and within a six-hour TTL, so repeat questions return in seconds without a model call. *Trade-offs accepted:* an uncached run still takes as long as the model, a cached briefing can be a few hours old (the portal shows when it was prepared and offers "Run a fresh analysis"), and a cache hit does not resubmit proposals.
### 5.4 Workflow ledger: Azure SQL Database

**Chosen:** Azure SQL Database (serverless General Purpose for the PoV; Business Critical, zone-redundant, with an EU failover group in production), Entra-only authentication.

**Why it fits R6, R7 and R11:** ACID transactions allow atomic reservation of limits (utilised plus reserved), version-bound approvals and idempotency keys. Strong consistency is needed so that two concurrent proposals cannot consume the same counterparty limit. Business Critical provides local replicas, zone redundancy and a readable secondary.

**Alternatives discounted:**

| Alternative | Why discounted |
|---|---|
| **Cosmos DB** | Excellent global scale. Its transactions are scoped to a single logical partition, which makes cross-entity limit reservations awkward. Strong consistency limits multi-region writes. The workload is modest and relational. |
| **Fabric Warehouse or SQL database in Fabric** | Keeps everything in Fabric, but ties the execution path to the analytics capacity and its BCDR limitation. The ledger must stay available when Fabric is not. |
| **Azure Database for PostgreSQL Flexible Server** | A capable alternative. Discounted mainly for team skills and for native Azure SQL features (ledger tables, Entra-only authentication, failover groups). Reasonable if the group standardises on PostgreSQL. |
| **Azure SQL Managed Instance** | Needed for instance-level compatibility (SQL Agent, cross-database queries). Not required here; higher cost and slower provisioning. |
| **Service Bus sessions as the state store** | Messages are not a queryable, durable system of record. |

**Option to evaluate:** Azure SQL **ledger tables** add cryptographic tamper evidence to workflow and approval history. They complement, rather than replace, the immutable archive.

### 5.5 Approval experience

**Chosen:** a custom Treasurer portal (Container App) behind Application Gateway WAF, with Entra ID, MFA, Conditional Access and PIM. Notifications can be sent to Teams or email, but approval happens in the portal.

**Why:** an approval must be bound to the exact request version, quote ID, amount, expiry, data watermark and policy version, with step-up authentication and a separate exposure attestation for agent-originated trades. The approver must see the full RFQ quote set and policy checks.

**Alternatives discounted:**

| Alternative | Why discounted |
|---|---|
| Teams Adaptive Card approvals only | Convenient, but it is hard to show the full evidence, enforce step-up MFA and guarantee version binding. Acceptable for notifications or low-risk acknowledgements. |
| Power Apps | Fast UI, but places the approval path in the Power Platform environment rather than the governed landing zone. |
| Approval in the TMS | Works where the TMS supports it, but loses the agent evidence and the platform's version binding. Revisit per TMS (open decision 1). |

---

## 6. Integration and execution plane

### 6.1 Two API Management gateways

**Chosen:** two separate APIM instances. A **tool gateway** for agent-facing and control APIs, and an **execution gateway** for TMS, bank, RFQ and trade-repository calls. Only the execution adapter identity can call the execution gateway; agent identities are explicitly denied.

**Why it fits:** a configuration mistake on the agent-facing gateway (a wrong policy, a new product, an exposed operation) cannot expose execution interfaces. Each gateway has its own subnet, identity and egress policy.

**Trade-offs accepted:** roughly double the gateway cost and operational effort. This is the most visible cost of the security posture.

**Alternatives discounted:**

| Alternative | Why discounted |
|---|---|
| One shared APIM with separate products and policies | Cheaper. Rejected because one administrative boundary and one set of credentials spans both trust levels. |
| Direct calls from Container Apps or Logic Apps to banks | No central throttling, mTLS certificate management, audit or contract versioning. |
| Application Gateway only | Layer 7 load balancing and WAF, but no API products, policies, subscriptions or token validation per operation. |
| Azure Front Door | Global edge routing. Not needed for private, regional, server-to-server traffic. |

**SKU trade-off:** Developer is used for the PoV because it preserves the separate gateway policies and network paths at low standing cost, but it has no production SLA or zone support. Production uses Standard v2 with zone redundancy and two units per gateway. Premium classic is discounted unless native APIM multi-region deployment becomes a requirement; the accepted design can redeploy the Git/IaC-managed gateways in the recovery region.

### 6.2 Execution safety pattern

Instead of relying on a single service to be exactly-once, the design combines several mechanisms: atomic limit reservations in SQL, version-bound approvals, idempotent commands, re-checks at dequeue, `UnknownExecutionState` on timeout and reconciliation against the TMS. This is a Saga-style approach. Distributed transactions across the TMS and banks are not possible, so compensation and reconciliation are the only reliable approach.

---

## 7. Security, networking and governance

| Area | Chosen | Alternatives discounted and why |
|---|---|---|
| Network topology | Hub and spoke, with the treasury workload in a dedicated spoke | **Virtual WAN:** suits many branches and regions; unnecessary for one primary region. **Flat VNet:** weaker isolation between gateways, apps and data. |
| Data-plane access | Private endpoints with private DNS; public access disabled | **Service endpoints:** traffic stays on the backbone but the service keeps a public endpoint and there is no data-exfiltration protection. **Public endpoints with IP allowlists:** not acceptable for bank and trade data. |
| Egress | Azure Firewall Standard in production; no Firewall in the PoV. Fixed production egress IPs for bank allowlists. Premium (TLS inspection, IDPS) is an option if policy requires it | **NAT Gateway only:** fixed IPs but no FQDN filtering or firewall inspection. Standard also does not provide TLS inspection or Premium IDPS. **Third-party NVA:** valid if the group already standardises on one, but adds operations. Any Premium TLS inspection must be tested with bank mTLS. |
| Portal ingress | Application Gateway WAF_v2, reached over the corporate WAN | **Azure Front Door Premium:** global edge with Private Link to origin. Discounted because approval traffic is internal and regional, and edge processing outside the EU adds a residency question. **Public App Service:** exposes the control plane. |
| Identity | Separate user-assigned managed identities per role; Entra groups, PIM and Conditional Access for people | **System-assigned only:** harder to pre-assign roles and reuse across revisions. **Service principals with secrets:** secret rotation and leakage risk. |
| Secrets and keys | Key Vault Premium with RBAC, purge protection and private access; optional split vault for execution certificates | **Managed HSM:** single-tenant FIPS 140-3 Level 3 for keys. Reconsider if bank mandates or the group's key policy require it. **App settings:** not acceptable for certificates. |
| Data governance | Microsoft Purview (catalog, classification, lineage and labels) | **Fabric OneLake catalog only:** covers Fabric items but not SQL, Storage and Search, or cross-estate lineage. **Manual data dictionary:** not enforceable. |
| Evidence archive | Immutable Blob Storage (ZRS, time-based retention, legal hold), dual-written | **OneLake only:** no WORM retention. **SQL temporal tables only:** history is not tamper-proof against administrators. **Azure Confidential Ledger:** strong tamper evidence for small records; could anchor hashes of archived evidence, but not designed for large documents. |
| Container images | Azure Container Registry Premium for private access; the PoV shares one image across nine apps. Signed releases and admission are production requirements, not PoV controls | **Public registry or building at deploy time:** weak supply-chain control. |
| Monitoring | Log Analytics, Application Insights (workspace-based), Microsoft Sentinel using the existing workspace | **Per-service logs only:** no end-to-end correlation from agent to execution. **Third-party SIEM only:** valid if mandated; Azure Monitor still needed for the platform. Telemetry must not contain account numbers, payloads or prompts. |

---

## 8. Reliability and disaster recovery trade-offs

| Decision | Trade-off |
|---|---|
| Zone-resilient production baseline in [ADR 0012](../decisions/0012-production-zone-resilience-and-backups.md): Business Critical SQL, Standard v2 APIM with two units, three minimum Container Apps replicas, three AI Search replicas and resilient storage | Higher standing cost, but removes avoidable zone-level single points of failure. Detailed pricing is in the [zone-resilience assessment](../production/production-zone-resilience-assessment.md). |
| Sweden South with a warm SQL failover replica and Service Bus message geo-replication, subject to support | Keeps approved copies in Sweden, but requires region access, supported SKUs, a validated private control plane and separately funded standby. |
| Fabric recovery by rebuild and reload, not native failover | This is the intended mitigation for the paired-region limitation (GAP-09). The rebuild location needs approval and analytics RTO is not claimed until tested. |
| AI Search rebuilt from the governed source in a second service | Search is never authoritative, so loss is recoverable. |
| Evidence access and reconciliation can recover without Fabric or Foundry | Already-approved actions can be reconciled, not automatically released. Safety takes priority over availability when normal checks cannot pass. |
| 99.9% measured per user journey | More honest than multiplying service SLAs. TMS, banks and SWIFT are reported separately. |

**Alternative discounted:** active-active multi-region. It adds standing cost and conflict resolution for the ledger and limit reservations. Pilot light with a single release writer is the selected pattern to validate against the 4 hours RTO and 1 hour RPO objectives.

---

## 9. PoV versus production: deliberate differences

The PoV proves the design with synthetic data and simulated endpoints. These differences are deliberate and do not change the architecture.

| Component | PoV | Production target | Why the PoV difference is acceptable |
|---|---|---|---|
| Subscriptions | One subscription, eight resource groups | Separate production, non-production, data and regional-exception subscriptions | Synthetic data and no real endpoints; resource groups still show the plane boundaries. |
| Fabric | F2, pausable | F16 baseline without Power BI, right-sized after load testing | PoV volumes are small. F2 shows all workloads; it cannot show production concurrency. |
| Fabric workspaces | One per layer | Consider one schema-enabled lakehouse per environment (ADR 0003) | Clearer demonstration of access boundaries. |
| Foundry models | `gpt-6-sol`, `gpt-5.4-mini`, `text-embedding-3-small`; Document Intelligence Layout for extraction | Same evaluated selection; EU Data Zone models and regional extraction | Same model families avoid a separate production evaluation solely because the PoV used a cheaper model (ADR 0006). |
| AI Search | Not deployed after cost cleanup; policy / Gold tools through the Control API | S1, three replicas for policy/document retrieval | The runner does not require a Search-backed capability host for the synthetic demonstration. |
| Container Apps | Nine apps, minimum one replica; Norway East environment | Eight production roles (no bank simulator), Sweden Central, zone-redundant with minimum replicas | PoV deployment is not evidence of production capacity or service-level objectives. |
| SQL | General Purpose serverless | Business Critical, zone redundant; failover group to Sweden South subject to support | Auto-pause for cost; production needs HA. The secondary estimate is provisional. |
| APIM | 2 × Developer | 2 × Standard v2, two units each, zone redundancy enabled | Two gateways preserve the trust separation; Developer has no zone support. |
| Firewall | Not deployed; NSGs / route tables | Standard | No real bank egress in the PoV. |
| Container Registry | Private registry; shared app image | Premium; signed releases and controlled deployment | Signature admission is not implemented in the PoV. |
| Execution endpoints | Bank/TMS simulator; no live financial institutions | Bank/TMS/SWIFT integration through the execution gateway; trade-repository submission separately scoped | Safety boundary: the PoV must never touch a real financial institution. |

Keeping the **two gateways**, **separate identities** and **policy engine** in the PoV, even though cheaper shortcuts were available, is the most important choice: these are the controls the PoV exists to prove.

---

## 10. Infrastructure as code and delivery

| Chosen | Alternatives discounted |
|---|---|
| **Bicep** for Azure resources, with subscription-scoped and resource-group-scoped modules; Python deployer for Fabric items through the Fabric REST API | **Terraform:** an equally valid choice, especially in a multi-cloud estate. Bicep was chosen because the estate is Azure-only, it has day-zero support for new Azure resource types and requires no state file. **ARM JSON:** verbose; Bicep compiles to it. **Fabric Git integration only:** good for item definitions but does not create capacities or bind lakehouses; may complement the deployer later. |
| Azure Developer CLI for environment parameters | Not using a template (`azd init -t`) because the repository already contains artefacts. |

---

## 11. Requirement-to-technology traceability

| Requirement | Primary technologies | Key trade-off accepted |
|---|---|---|
| R1 Many sources, one model | Fabric Data Factory, OneLake Silver canonical model, Purview | One platform; regional exceptions handled separately |
| R2 Same-day liquidity | Micro-batch pipelines, reconciliation gate, Direct Lake | A failed reconciliation delays rather than publishes |
| R3 +30-point forecast | Fabric Data Science, MLflow, frozen baseline | No separate Azure ML initially |
| R4 Idle cash | Funding agent, policy engine, SQL reservations, workflow router, execution gateway | More components than an agent-only design |
| R5 Hedging cost | FX agent, deterministic RFQ service, quote evidence, Gold hedge coverage | Agents cannot select or alter dealer quotes |
| R6 Execute within policy | ADR 0001, policy engine, Service Bus, idempotent adapters | Autonomy limited by policy, not confidence |
| R7 Treasurer approval | Portal, Entra PIM and MFA, version-bound approvals, dual approval above a second threshold | Custom portal instead of Teams-only approvals |
| R8 Covenants and fees | Deterministic versioned calculations in Gold and the control plane | Agents explain; they do not calculate |
| R9 Regulatory reporting | Regulatory agent (drafts), validator service, immutable archive | Drafts only from confirmed, reconciled records |
| R10 Residency | Sweden Central, EU Data Zone models, regional landing-zone pattern | No Global model deployments |
| R11 99.9%, RTO 4 h, RPO 1 h | Zone-redundant primary, Sweden South control-plane recovery, fail-safe execution | Targets unverified; analytics recovery is separately tested |
| R12 Security and audit | Private Link, managed identity, two gateways, Key Vault, immutable Storage, Sentinel | Higher cost and DNS and deployment complexity |

---

## 12. Triggers to revisit a decision

| Trigger | Decision to revisit |
|---|---|
| Group already standardises on Databricks, or ML scale grows significantly | Fabric versus Databricks for data science and SQL serving; no assumed Power BI dependency |
| Model-risk management requires independent MLOps or online forecast serving | Add Azure Machine Learning |
| Banks provide real-time payment events and intraday decisions need them | Add Event Hubs or Fabric Real-Time Intelligence |
| Signed country assessment restricts export | Create a regional landing zone (DEC-04); possibly Azure operated by 21Vianet for China |
| Workflow complexity grows beyond explicit queue transitions and scheduled enqueue | Reconsider Dapr Workflow or Durable Functions |
| Regional API gateway RTO requires Azure-native automatic multi-region failover | Reconsider Premium classic or an active-active pair of Standard v2 instances behind Front Door |
| Production token volume is stable and high | Provisioned throughput for agents |
| Bank mandates require dedicated HSM-backed keys | Managed HSM and a separate execution Key Vault |
| Cross-workspace Spark overhead on the capacity | Consolidate to one schema-enabled lakehouse per environment (ADR 0003) |
| Fabric adds native cross-region recovery for Sweden Central | Simplify the Fabric rebuild design |

---

## 13. Related documents

- [Architecture](treasury-agent-azure-architecture.md)
- [Architecture decision records](../decisions/README.md)
- [Deployment plan](../../.azure/deployment-plan.md) and [infrastructure plan](../../.azure/infrastructure-plan.json)
- [Regulatory classification](../../data/synthetic_treasury/Regulatory_Classification/README.md)
- [Fabric medallion](../../fabric/README.md)
