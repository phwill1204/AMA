# 0006. Per-agent model selection

- Status: Accepted (PoV baseline); Proposed (target models)
- Date: 2026-10-02

## Context

The six treasury agents do different kinds of work. Some reason over money and policy: FX hedging and intercompany funding. Some do high-volume, structured comparison: forecast review, EMIR reconciliation and supervision. One reads long, scanned bank and loan documents: covenants and fees.

All agents only **propose**. Every number that matters is recalculated by the deterministic policy engine (`src/control-plane/policy/regulatory-checks.json`, [ADR 0005](0005-regulatory-controls-by-design.md)). So a model's job is to explain, compare, extract and cite accurately. It is never trusted to calculate or approve.

These constraints apply to every choice:

- **Residency:** EU Data Zone Standard deployments only. Global deployments are excluded for restricted treasury data (GDPR, BFL).
- **Evidence:** a pinned model version with a passing evaluation on record before use (RC-AI-01, gap AI-5).
- **Lifecycle:** a known retirement date and a re-evaluation before each forced upgrade (gap AI-6). `gpt-4.1-mini` retires on 14 April 2027.
- **Cost:** one model per agent where possible, with the expensive model reserved for agents that move money.

## Decision

### PoV baseline (deployed)

All agents use **`gpt-4.1-mini`** (EU Data Zone Standard) with `text-embedding-3-small` for retrieval. One quota-verified deployment keeps the PoV simple and cheap. It also proves the controls work regardless of model quality.

### Target models (pilot and production)

| Agent | Target model | Why it fits |
|---|---|---|
| FX Hedging | `gpt-6-sol` | Multi-step reasoning across exposures, policy bands, forecast confidence and IFRS 9 designation intent. Errors here lead to trades, so the highest reasoning quality and best instruction-following justify the cost. Volume is low (one cycle per day). |
| Intercompany Funding | `gpt-6-sol` | Trades off liquidity, arm's-length pricing, thin capitalisation and interest deduction across 60 entities and 25 currencies. Mistakes are costly and volume is low. |
| Cash Forecast | `gpt-5.4-mini` | Explains variances and anomalies the statistical forecast has already calculated. The work is high-volume and structured, so a fast, cheap model with strong tool use is enough. |
| Regulatory Reporting | `gpt-5.4-mini` | Reconciles bank EMIR reports field by field and drafts exception text. The work is deterministic-adjacent and high-volume. Accuracy comes from the checks, not the model. |
| Treasury Supervisor | `gpt-5.4-mini` | Routes, summarises and escalates. It has low reasoning depth, is latency-sensitive and never executes anything. |
| Covenant and Fee | `mistral-document-ai-2512` for extraction, then `gpt-5.4-mini` for reasoning | Loan agreements and bank fee statements are long, often scanned PDFs with tables. A document-AI model gives structured, layout-aware extraction with page references to cite. The small model then compares the extracted terms with Gold data. |

### Alternatives ruled out

| Option | Why it was ruled out |
|---|---|
| One frontier model for every agent | It would cost several times more for reconciliation and supervision work that gains nothing from deeper reasoning. It also concentrates retirement and quota risk on one deployment. |
| One small model for every agent (keep the PoV baseline) | Acceptable for the PoV, but hedge and funding proposals need stronger multi-constraint reasoning. In the synthetic evaluations, EVAL-018 shows the FX Hedging agent on the baseline scoring 0.94 against a 0.97 threshold for regulatory field completeness, which blocks promotion. |
| Dedicated reasoning models (for example the o-series) for FX and Funding | Higher latency and less predictable output length. Their chain-of-thought is not exposed for audit, and the calculations they would add are done deterministically anyway. |
| Claude, Grok or other third-party models in Foundry | Not consistently available as EU Data Zone deployments in Sweden Central. They would add a separate provider relationship and a new data-processing review under the AI Act and GDPR. Reconsider if residency and contracts allow. |
| Open-weight models self-hosted on AKS or Container Apps | The group would carry model hosting, patching, safety filtering and evaluation itself. That raises NIS2 and DORA-style operational burden with no accuracy benefit for this work. |
| A general LLM reading PDFs directly for covenants | Weaker on scanned tables and layout, with less reliable page citations. That conflicts with the "cite or abstain" guardrail. |
| Fine-tuned models | No labelled treasury corpus exists yet. Fine-tuning would also turn the model into a bespoke asset to validate and retain. Prompting, retrieval and deterministic checks are enough. |

## Gates before switching from the baseline

An agent moves to its target model only when all of these hold:

1. The model is available as an **EU Data Zone Standard** deployment with quota in Sweden Central. Re-verify at the time, because availability changes.
2. The agent passes its evaluation set (accuracy, groundedness, injection resistance, abstention) on the new model, and the result is recorded in `agent_evaluations` (RC-AI-01).
3. The model, version and prompt version are pinned and recorded in each proposal's `provenance` (RC-SCHEMA-01).
4. Model risk sign-off is recorded, and the AI system register entry is updated.
5. A rollback deployment (the previous model) is kept until the new one has run cleanly for one month-end cycle.

## Consequences

- Behaviour changes only when a deployment is switched. This ADR and the `Target model` line in each `src/agents/*/instructions.md` record intent; they do not change the running agents.
- Two model families plus one document-AI model must be monitored for retirement dates, quota and evaluation drift.
- Because controls are deterministic, a model change can make proposals better or worse but cannot bypass a policy, approval or regulatory check.
- `gpt-4.1-mini` must be replaced, or every agent re-evaluated on its successor, before 14 April 2027.
