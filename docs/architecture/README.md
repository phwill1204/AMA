# Valeron treasury architecture

This folder contains the visual architecture for the Valeron agentic treasury proof of value (PoV) and its production-oriented reference design.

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

Numbered badges 1–7 follow the lifecycle in the header banner (land and curate, agents read Gold, typed proposal, policy and delegated authority, Treasurer above limits, execute via APIM, reconcile and evidence), so arrows stay short and local instead of crossing the diagram. Reporting is served by Gold SQL views and by Power BI on the portal's Advanced Analytics page. A dashed strip lists the production-only services that are not deployed in the PoV.

Funding proposals pass nine deterministic guardrails (GR-*) in the policy engine and again before execution; see [ADR 0015](../decisions/0015-deterministic-funding-guardrails.md).

Use it when discussing:

- how a browser request reaches the Treasurer portal;
- how agent recommendations remain separated from execution;
- which services are private or publicly reachable;
- where data, workflow state and immutable evidence are stored;
- how the deployed Fabric F2 capacity runs batch Cash Forecast ML without an always-on endpoint;
- how Log Analytics and Application Insights expose per-request tokens, cached input, latency and estimated model cost;
- which production controls are simplified for PoV cost and operability.

The repository's current Bicep templates are authoritative if a diagram and live deployment differ. PoV deviations and deployment evidence are recorded in [the Azure deployment plan](../../.azure/deployment-plan.md).

Production-only capabilities are still reflected in this view when they materially affect the end-to-end design, but
they must be placed in a clearly labelled **not deployed in the PoV** area. This keeps the two diagrams consistent
without presenting target-state services as live resources.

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

This is the earlier logical reference architecture. It remains useful for tracing design evolution, but the layered diagram above is the preferred presentation view and the single-subscription diagram is the preferred current-deployment view.

## Viewing and editing

- SVG files render directly in GitHub and most browsers.
- `.excalidraw` files can be opened in [Excalidraw](https://excalidraw.com/) or a compatible editor.
- Run `python scripts/generate_architecture_diagrams.py` after an architecture change. It regenerates both maintained
  SVG and Excalidraw views from their source generators.
- Every architecture change must review both maintained views. Update both where the capability applies, or explicitly
  show why the PoV differs from the production reference.
- Keep production recommendations visually distinct from PoV deviations; document material decisions under [`docs/decisions`](../decisions/README.md).
