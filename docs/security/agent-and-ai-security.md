# Agent and AI security

**Concern:** can an agent be tricked, or act beyond its remit, so that it overrides a control or moves money?

## Principle

Agents only **propose**. They hold no approval or execution role, and everything they produce is re-checked by deterministic software they cannot influence ([ADR 0001](../decisions/0001-agents-propose-deterministic-services-execute.md)).

## Controls

| Threat | Control | Status |
| --- | --- | --- |
| Agent approves or executes its own proposal | No approval or execution role on agent identities. Execution only runs from the workflow router after human approval or a delegated-authority decision | In PoV |
| Malformed or out-of-limit proposal | Typed JSON schema, then independent recalculation of limits by the policy engine | In PoV |
| Agent uses a tool it should not | Per-agent tool and Gold-product allowlist in `catalog.py` | In PoV |
| Prompt injection via free text (remittance, invoices, facility documents, counterparty names) | Free-text columns wrapped in `<untrusted>` tags by `gold.fence_untrusted`; the closing tag is escaped. Agent rules treat fenced fields as data and set `promptInjectionSuspected`. Tested in `tests/test_services.py` | In PoV |
| Injection still alters an agent's output | Deterministic policy engine and the missing approval role stop the action | In PoV |
| Model input and output abuse | Foundry guardrails with Prompt Shields, harm filters, protected material and groundedness checks | Production design (ADR 0014) |
| Malicious task text | Content Safety `shieldPrompt` pre-screen in the Control API | Production design (ADR 0014) |
| Prompt or model change degrades safety | Evaluation gate `RC-AI-01`, enforced in production and warn-only in the PoV (`EVALUATION_GATE_MODE`) | In PoV (warn), Production design (enforce) |
| Attempts go unseen | Defender for AI Services alerts | Production design |
| Unknown weaknesses | AI red teaming before promotion | Production design |
| Agent reaches the wrong network or data | Foundry network injection (ADR 0008); data only through the Agent Tool APIM | In PoV |

## Known weakness

Recorded evaluation results include a prompt-injection metric below threshold (`EVAL-022` for the covenant and fee agent, 0.93, which its instructions note blocks promotion). The pull-request trigger on the gate is disabled for the demo. In production it must be re-enabled and enforced before promotion.

## What an agent can never do

- Approve a proposal, including its own.
- Execute or call the execution APIM.
- Change policy rules, limits or its own tool allowlist.
- Write or delete evidence (the archive is write-once).

## Residual risk

Prompt injection is mitigated in layers, never removed. At worst it produces a misleading proposal, which must still pass schema, evidence, freshness and regulatory checks, be approved by a human (or fall inside the narrow delegated limit), and be re-validated before execution.
