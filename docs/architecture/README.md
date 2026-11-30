# Valeron treasury architecture

This folder contains the diagrams and [reference design](treasury-agent-azure-architecture.md) for the Valeron agentic treasury proof of value (PoV) and its production target. See [architecture trade-offs](architecture-trade-offs.md) for why the technologies were chosen.

## Recommended reading order

1. **[Layered platform architecture](#layered-platform-architecture)** — understand the business capabilities, trust boundaries and end-to-end flow.
2. **[Single-subscription PoV deployment](#single-subscription-pov-deployment)** — see how those capabilities are implemented in the current Azure PoV.
3. **[Policy engine sources and agent examples](#policy-engine-sources-and-agent-examples)** — see how proposals are checked and what each agent does with an example.
4. **[Original reference architecture](#original-reference-architecture)** — use the editable source when comparing earlier design decisions.
5. **[Security and governance](../security/README.md)** — how each element is protected and how overrides by bad actors are prevented.

## Layered platform architecture

[Open the full-size SVG](treasury-agent-platform-layered.svg) · [Edit the Excalidraw source](treasury-agent-platform-layered.excalidraw)

![Layered Valeron agentic treasury platform architecture](treasury-agent-platform-layered.svg)

This is the best starting point for business and architecture discussions. It separates the solution into:

- treasury source systems and execution channels;
- the Microsoft Fabric data and insight layer;
- specialist treasury agents and their grounding;
- deterministic policy, approval and execution controls;
- security, observability, governance and audit evidence.

**Production baseline:** Fabric F16 (subject to load testing), native portal charts through the Control API,
no Power BI or reporting semantic model, Azure Firewall Standard and two Standard v2 APIM gateways.
This is a target design, not an inventory of deployed resources. Native charts replacing the PoV's embedded
Advanced Analytics report still require implementation. F64 is not the selected capacity.

**Regional recovery:** Sweden Central is the zone-resilient production primary; **Sweden South** is the
[selected DR target](treasury-agent-azure-architecture.md#sweden-south-regional-recovery), not a deployed standby.
Region access, service support and recovery targets still need to be proven. The PoV in Sweden Central and Norway East does not provide regional failover.

The planned real-time path remains part of ADR 0010, but its Eventhouse / Eventstream capacity and any upstream
Event Hubs are not yet fully costed in the F16 estimate. Its figures remain provisional. Do not treat the
[production cost forecast](../production/production-cost-forecast.md) as a complete quote for that path.

Use it to explain the core safety principle: agents analyse, explain and propose; deterministic services validate limits; in-limit funding and hedges are approved by a deterministic delegated-authority rule (SEK 5m / SEK 100m, then executed automatically), and anything above the limits needs the Treasurer. Only approved, re-validated instructions can enter the execution path.

The Cash Forecast path is now a genuine governed batch-ML flow. Fabric learns from 104 weeks of reconciled history, recursively tests a full 13-week holdout, retrains monthly, reuses the approved model for daily scoring, and publishes lower, central and upper estimates with model-registry evidence. There is no online model endpoint. The Cash Forecast Agent reads and explains these outputs but cannot calculate, alter, approve or execute a forecast.

Agent operations are observable at request level. The runner aggregates model-reported usage across every model and
tool continuation in a run, separates cached and uncached input, calculates a versioned Azure retail-cost estimate,
and emits a privacy-safe Application Insights event. This makes cost and context growth visible without logging
prompts, completions, entity data or user data.

## Single-subscription PoV deployment

[Open the full-size SVG](treasury-pov-single-subscription.svg) · [Edit the Excalidraw source](treasury-pov-single-subscription.excalidraw)

![Valeron treasury PoV single-subscription Azure deployment](treasury-pov-single-subscription.svg)

This diagram shows the deployable Azure topology used for demonstrations, including resource groups, regional placement, private networking, managed identities, Container Apps, Microsoft Fabric, Foundry, Service Bus, SQL, Storage and the two API Management trust boundaries.

Numbered badges 1–7 follow the lifecycle in the header banner (land and curate, agents read Gold, typed proposal, policy and delegated authority, Treasurer above limits, execute via APIM, reconcile and evidence), so arrows stay short and local instead of crossing the diagram. Reporting is served by Gold SQL views and by the existing Power BI report on the portal's Advanced Analytics page. **Power BI remains a PoV feature, not a production dependency.** A dashed strip lists the production-only services that are not deployed in the PoV.

Funding proposals pass nine deterministic guardrails (GR-*) in the policy engine and again before execution; see [ADR 0015](../decisions/0015-deterministic-funding-guardrails.md).

Use it when discussing:

- how a browser request reaches the Treasurer portal;
- how agent recommendations remain separated from execution;
- which services are private or publicly reachable;
- where data, workflow state and immutable evidence are stored;
- how the deployed Fabric F2 capacity runs batch Cash Forecast ML without an always-on endpoint;
- how Log Analytics and Application Insights expose per-request tokens, cached input, latency and estimated model cost;
- which production controls are simplified for PoV cost and operability.

The repository's Bicep describes deployable resources, but its defaults are not proof of live configuration.
The PoV view follows the documented parameter overrides and deployment evidence in
[the Azure deployment plan](../../.azure/deployment-plan.md); it is not a new live Azure inventory.
In particular, Container Apps are in Norway East while the principal data / AI resources are in Sweden Central.

Production-only capabilities are still reflected in this view when they materially affect the end-to-end design, but
they must be placed in a clearly labelled **not deployed in the PoV** area. This keeps the two diagrams consistent
without presenting target-state services as live resources.

## Component alignment and deliberate differences

| Component | Production reference | Documented PoV |
|---|---|---|
| ERP, bank, TMS and regional inputs | Source-specific integration; payroll/tax aggregates only | Synthetic Europe, MEA and Asia extracts; no live bank/SWIFT connectivity |
| Fabric and forecasting | F16 planning baseline; Bronze/Silver, reconciliation gate, Gold Warehouse views and batch ML | F2, pausable; same governed batch flow at demonstration volumes |
| Reporting | Native portal charts through the Control API; no Power BI or Direct Lake reporting dependency | Existing Power BI Advanced Analytics page retained; replacement not deployed |
| Landing trigger | Immutable landing / Event Grid integration target and Activator | OneLake upload-complete event starts Activator; events are lost while F2 is paused. The old Storage Event Grid topic was deleted |
| Intraday analytics | Planned Eventstream/Eventhouse, dashboard and freshness alerts; Event Hubs only if required; not yet fully costed | Not deployed; batch Gold remains authoritative |
| Foundry agents and models | Five specialists plus the Treasury Supervisor, runner and catalogue; EU Data Zone `gpt-6-sol`, `gpt-5.4-mini`, `text-embedding-3-small`; PAYG | Same six agent roles. The Container Apps runner handles tools; agents are not six separate apps |
| Document extraction | Regional Document Intelligence Layout, then small-model reasoning | Replacement for Mistral service verified; that does not establish a complete automated document-ingestion workflow |
| Policy and document retrieval | AI Search S1, three replicas; embeddings support retrieval, not approvals | Search and Cosmos capability-host resources were removed. Policy checks / Gold tools are exposed through the Control API |
| Application services | Eight roles: portal, Control API, runner, policy engine, router, regulatory validator, execution adapter, reconciliation | Nine apps: the same eight roles plus bank simulator; the router and runner tiles are subsets, not additional apps |
| Messaging, state and evidence | Service Bus Premium; SQL Business Critical; immutable evidence storage | Service Bus Premium with nine queues; SQL General Purpose serverless with cold-start risk; immutable archive |
| Approval and execution | All checks must pass for delegated authority; Funding up to SEK 5m / Hedge up to SEK 100m, with routing exceptions respected; final validation and reconciliation | Same workflow with simulated bank instructions; not production banking or trade-repository submission |
| API gateways | Agent Tool APIM and separate Execution APIM, Standard v2 | Developer gateways: public portal/tool path; internal execution gateway; no production SLA |
| Identity and supply chain | Managed identities, Entra roles, mandatory four-eyes, MFA/Conditional Access, PIM, reviews, signed releases | Managed identities and role checks; distinct approver and data-age gate disabled; catalogue and rules share the app image, with no signature admission |
| Network and location | Sweden Central primary, hub/spoke, WAF_v2, Firewall Standard, private service access and private monitoring | Norway East ACA VNet peered to Sweden Central; no WAF/firewall; Fabric, portal APIM and monitoring exceptions documented |
| Secrets and registry | Key Vault and ACR Premium | Key Vault and private registry; shared app image, not a claim of signed images |
| Governance | Purview planned and priced for production | Purview deliberately not deployed; synthetic classification/evidence |
| Monitoring and AI safety | Monitor/Log Analytics/App Insights, Defender, Sentinel, Content Safety/Prompt Shields, enforced evaluation gate | Logs, traces and per-run token/cost telemetry; evaluation gate warn-only; production safety layers not all deployed |
| Notifications | Planned Teams/Outlook deep-links; decisions remain in portal/Control API | Portal experience; notifications not deployed |
| Recovery and non-production | Sweden South DR target; readiness and full cost pending. Separate non-production allowance | No regional standby or production RTO claim |
| AI Gateway and ontologies | Discussed candidates only; not adopted by this diagram correction | Neither is being introduced |

## Policy engine sources and agent examples

[Open the full-size SVG](policy-engine-sources-and-agent-examples.svg) · [Edit the Excalidraw source](policy-engine-sources-and-agent-examples.excalidraw)

![Policy engine sources and agent examples](policy-engine-sources-and-agent-examples.svg)

This plain-language diagram explains how the deterministic policy engine decides whether an agent proposal can proceed. The principle is simple: the AI proposes an action, and ordinary software checks it against fixed rules and trusted records. If a required fact cannot be verified, the proposal is blocked or sent for review.

It shows three things:

- **Files and trusted sources** the engine relies on: the proposal JSON schema, the Python policy and execution checks, the regulatory rule catalogue, Fabric Gold data (FX rates, cash, entities, limits and data watermark), Azure SQL proposal and decision history, and immutable evidence storage with SHA-256 hashes.
- **Deterministic checks** run by the policy engine and pre-execution validator: schema validity, evidence the agent actually read, data freshness, applicable regulatory rules, and for execution, current cash, limits, approval and instruction hash.
- **Possible outcomes**: continue to approval, route for specialist review (for example Legal, Tax or Accounting), or reject or block. Execution happens only after a final recheck.

The diagram also includes a worked example for each treasury agent. Use it when explaining why agents cannot approve or execute their own proposals.

## Original reference architecture

[Edit the Excalidraw source](treasury-agent-platform.excalidraw)

This is a historical logical reference, **not the current baseline**. It may retain superseded choices such as Power BI.
Use the two maintained views above for current design discussions; do not infer current scope from this archive.

## Viewing and editing

- SVG files render directly in GitHub and most browsers.
- `.excalidraw` files can be opened in [Microsoft's Excalidraw instance](https://aka.ms/excalidraw).
  They embed the generated SVG; edit the Python generators for component-level changes.
- Run `python scripts/generate_architecture_diagrams.py` after an architecture change. It regenerates both maintained
  SVG and Excalidraw views from their source generators.
- Every architecture change must review both maintained views. Update both where the capability applies, or explicitly
  show why the PoV differs from the production reference.
- Keep production recommendations visually distinct from PoV deviations; document material decisions under [`docs/decisions`](../decisions/README.md).
