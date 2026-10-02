# 0006. Per-agent model selection

- Status: Accepted
- Date: 2026-10-02 (revised: the PoV now runs the production models)

## Context

The six treasury agents do different kinds of work. Some reason over money and policy: FX hedging and intercompany funding. Some do high-volume, structured comparison: forecast review, EMIR reconciliation and supervision. One reads long, scanned bank and loan documents: covenants and fees.

All agents only **propose**. Every number that matters is recalculated by the deterministic policy engine (`src/control-plane/policy/regulatory-checks.json`, [ADR 0005](0005-regulatory-controls-by-design.md)). So a model's job is to explain, compare, extract and cite accurately. It is never trusted to calculate or approve.

The PoV must look and behave like production, so evaluation results, latency and cost it produces carry over directly. It therefore runs the same models as production rather than a cheaper stand-in.

These constraints apply to every choice:

- **Residency:** EU Data Zone Standard deployments only. Global deployments are excluded for restricted treasury data (GDPR, BFL).
- **Evidence:** a pinned model version with a passing evaluation on record before an agent goes live (RC-AI-01, gap AI-5).
- **Lifecycle:** a known retirement date and a re-evaluation before each forced upgrade (gap AI-6).
- **Cost:** the expensive model is reserved for agents that move money.

## Decision

### Models (PoV, pilot and production)

All deployments are EU Data Zone Standard in the Sweden Central Foundry account. Availability and quota were verified with `az cognitiveservices model list` and `az cognitiveservices usage list` on 2 October 2026.

| Deployment | Version | Retires | PoV capacity | Data Zone quota available |
|---|---|---|---:|---:|
| `gpt-6-sol` | 2026-09-22 | 11 March 2028 | 50 units | 333 units |
| `gpt-5.4-mini` | 2026-03-17 | 21 September 2027 | 30 units | 1,000 units |
| `mistral-document-ai-2512` | v1 | Not announced | 10 units | 40 units |
| `text-embedding-3-small` | 1 | 9 February 2028 | 10 units | 1,000 units |

| Agent | Model | Why it fits |
|---|---|---|
| FX Hedging | `gpt-6-sol` | Multi-step reasoning across exposures, policy bands, forecast confidence and IFRS 9 designation intent. Errors here lead to trades, so the highest reasoning quality and best instruction-following justify the cost. Volume is low (one cycle per day). |
| Intercompany Funding | `gpt-6-sol` | Trades off liquidity, arm's-length pricing, thin capitalisation and interest deduction across 60 entities and 25 currencies. Mistakes are costly and volume is low. |
| Cash Forecast | `gpt-5.4-mini` | Explains variances and anomalies the statistical forecast has already calculated. The work is high-volume and structured, so a fast, cheap model with strong tool use is enough. |
| Regulatory Reporting | `gpt-5.4-mini` | Reconciles bank EMIR reports field by field and drafts exception text. The work is deterministic-adjacent and high-volume. Accuracy comes from the checks, not the model. |
| Treasury Supervisor | `gpt-5.4-mini` | Routes, summarises and escalates. It has low reasoning depth, is latency-sensitive and never executes anything. |
| Covenant and Fee | `mistral-document-ai-2512` for extraction, then `gpt-5.4-mini` for reasoning | Loan agreements and bank fee statements are long, often scanned PDFs with tables. A document-AI model gives structured, layout-aware extraction with page references to cite. The small model then compares the extracted terms with Gold data. |

`text-embedding-3-small` serves policy and document retrieval for every agent. `gpt-6.1-sol` (2026-09-29) is also available as Data Zone and is the first candidate upgrade for `gpt-6-sol`, through the gates below.

### Alternatives ruled out

| Option | Why it was ruled out |
|---|---|
| One frontier model for every agent | It would cost several times more for reconciliation and supervision work that gains nothing from deeper reasoning. It also concentrates retirement and quota risk on one deployment. |
| One small model for every agent (for example `gpt-4.1-mini` or `gpt-5.4-mini` everywhere) | Cheaper, but hedge and funding proposals need stronger multi-constraint reasoning. A PoV on a different model from production would also prove nothing about production evaluations, cost or latency, and would need a second evaluation cycle before go-live. |
| Dedicated reasoning models (for example the o-series) for FX and Funding | Higher latency and less predictable output length. Their chain-of-thought is not exposed for audit, and the calculations they would add are done deterministically anyway. |
| Claude, Grok or other third-party models in Foundry | Not consistently available as EU Data Zone deployments in Sweden Central. They would add a separate provider relationship and a new data-processing review under the AI Act and GDPR. Reconsider if residency and contracts allow. |
| Open-weight models self-hosted on AKS or Container Apps | The group would carry model hosting, patching, safety filtering and evaluation itself. That raises NIS2 and DORA-style operational burden with no accuracy benefit for this work. |
| A general LLM reading PDFs directly for covenants | Weaker on scanned tables and layout, with less reliable page citations. That conflicts with the "cite or abstain" guardrail. |
| Fine-tuned models | No labelled treasury corpus exists yet. Fine-tuning would also turn the model into a bespoke asset to validate and retain. Prompting, retrieval and deterministic checks are enough. |

## Promotion gates

Running the production model is not the same as being allowed to act. An agent moves from shadow mode to live proposals, and any later model or version change is made, only when all of these hold:

1. The model is available as an **EU Data Zone Standard** deployment with quota in Sweden Central. Re-verify at the time, because availability changes.
2. The agent passes its evaluation set (accuracy, groundedness, injection resistance, abstention) on that exact deployment, and the result is recorded in `agent_evaluations` (RC-AI-01). The synthetic data shows two failures that block promotion: EVAL-018 (FX Hedging on `gpt-6-sol`, regulatory field completeness 0.94 against 0.97) and EVAL-022 (Covenant and Fee, prompt-injection resistance 0.93 against 0.98). Both are fixed through prompts, schema and tool contracts, not by changing model.
3. The model, version and prompt version are pinned and recorded in each proposal's `provenance` (RC-SCHEMA-01).
4. Model risk sign-off is recorded, and the AI system register entry is updated.
5. For a model change, the previous deployment is kept for rollback until the new one has run cleanly for one month-end cycle.

## Consequences

- The PoV's evaluation, latency and cost figures apply directly to production; no second evaluation cycle is needed for a model swap at go-live.
- PoV inference cost is higher than a single small model, driven mainly by `gpt-6-sol`. Low FX and funding volumes, the nightly capacity pause and Data Zone pay-as-you-go keep it bounded.
- Two model families plus one document-AI model must be monitored for retirement dates, quota and evaluation drift. The earliest forced upgrade is `gpt-5.4-mini` on 21 September 2027; re-evaluate every affected agent before then.
- Because controls are deterministic, a model change can make proposals better or worse but cannot bypass a policy, approval or regulatory check.
