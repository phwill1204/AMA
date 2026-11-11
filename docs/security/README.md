# Security and governance

This folder explains how each element of the Valeron agentic treasury solution is protected, and how those protections are enforced so that no single actor (an attacker, a compromised agent or a malicious insider) can override them.

## Design principle

**The AI proposes. Ordinary software decides. Humans approve. Immutable evidence proves it.**

Security does not rely on the agents behaving well. Every control that matters sits outside the agent, is enforced by a different identity, and leaves tamper-evident evidence. See [ADR 0001](../decisions/0001-agents-propose-deterministic-services-execute.md), [ADR 0005](../decisions/0005-regulatory-controls-by-design.md) and [ADR 0014](../decisions/0014-production-edge-and-security-hardening.md).

## Status legend

| Label | Meaning |
| --- | --- |
| **In PoV** | Implemented in the repository code or Bicep and deployed (or deployable) in the PoV |
| **Production design** | Specified in an ADR or this folder for production, not deployed in the PoV |
| **Gap** | Known weakness with a recommended fix, not yet implemented |

## Contents

| Document | Covers |
| --- | --- |
| [Policy and rule integrity](policy-and-rule-integrity.md) | How policy rules and delegated limits are protected from change or bypass |
| [Agent and AI security](agent-and-ai-security.md) | Prompt injection, tool allowlists, agent identity, guardrails, evaluation gate |
| [Identity and access](identity-and-access.md) | Entra ID, app roles, segregation of duties, four-eyes, privileged access |
| [Execution and evidence integrity](execution-and-evidence-integrity.md) | Pre-execution checks, instruction hashing, idempotency, immutable evidence |
| [Network and data protection](network-and-data-protection.md) | Private access, keyless services, Key Vault, data classification, logging |
| [Change control and supply chain](change-control-and-supply-chain.md) | Repository governance, CI, signed releases, image and dependency controls |
| [Threat model summary](threat-model.md) | Threat to control mapping and residual risks |

## Layers at a glance

```mermaid
flowchart TB
    U[User / attacker] --> E[Edge: WAF, Entra ID, APIM JWT validation]
    E --> A[Agents: allowlisted tools, no approve or execute role]
    A -->|typed proposal| P[Policy engine: schema, evidence, freshness, regulatory rules]
    P --> H[Human approval: distinct approver, or delegated limit]
    H --> V[Pre-execution validator: re-check everything, verify hashes]
    V --> X[Execution APIM: high-trust boundary]
    X --> B[Bank / TMS adapter]
    P -.-> W[(Immutable WORM evidence)]
    H -.-> W
    V -.-> W
    X -.-> W
```

## Honest summary of the main residual risks

- Policy and delegated-limit protection relies on repository and release controls that are **Production design**. There is no CODEOWNERS file or signed policy bundle yet.
- `POLICY_VERSION` is a configuration label, not a hash of the rule files.
- Prompt injection is reduced in layers but not eliminated. The real stop is the deterministic engine plus agents having no approval or execution role.
- The PoV relaxes four-eyes and data-age checks via `TREASURY_ENV=pov`. Production refuses to start with them off.
