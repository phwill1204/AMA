# 0006. Per-agent model selection

- Status: Accepted
- Date: 2026-10-02 (revised: the PoV now runs the production models; Mistral Document AI replaced by Azure Document Intelligence Layout)

## Context

The six treasury agents do different kinds of work. Some reason over money and policy: FX hedging and intercompany funding. Some do high-volume, structured comparison: forecast review, EMIR reconciliation and supervision. One reads long, scanned bank and loan documents: covenants and fees.

All agents only **propose**. Every number that matters is recalculated by the deterministic policy engine (`src/control-plane/policy/regulatory-checks.json`, [ADR 0005](0005-regulatory-controls-by-design.md)). So a model's job is to explain, compare, extract and cite accurately. It is never trusted to calculate or approve; delegated approval is a deterministic rule, not a model decision.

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
| Azure Document Intelligence Layout (not a model deployment; billed per page) | v4.0 GA | Stable GA service | Same Foundry account | Per-page, not quota-bound |
| `text-embedding-3-small` | 1 | 9 February 2028 | 10 units | 1,000 units |

| Agent | Model | Why it fits |
|---|---|---|
| FX Hedging | `gpt-6-sol` | Multi-step reasoning across exposures, policy bands, forecast confidence and IFRS 9 designation intent. Errors here lead to trades, so the highest reasoning quality and best instruction-following justify the cost. Volume is low (one cycle per day). |
| Intercompany Funding | `gpt-6-sol` | Trades off liquidity, arm's-length pricing, thin capitalisation and interest deduction across 60 entities and 25 currencies. Mistakes are costly and volume is low. |
| Cash Forecast | `gpt-5.4-mini` | Explains variances and anomalies the statistical forecast has already calculated. The work is high-volume and structured, so a fast, cheap model with strong tool use is enough. |
| Regulatory Reporting | `gpt-5.4-mini` | Reconciles bank EMIR reports field by field and drafts exception text. The work is deterministic-adjacent and high-volume. Accuracy comes from the checks, not the model. |
| Treasury Supervisor | `gpt-5.4-mini` | Routes, summarises and escalates. It has low reasoning depth, is latency-sensitive and never executes anything. |
| Covenant and Fee | Azure Document Intelligence Layout for extraction, then `gpt-5.4-mini` for reasoning | Loan agreements and bank fee statements are long, often scanned PDFs with tables. Document Intelligence Layout gives structured, layout-aware extraction with page numbers and bounding boxes to cite, and lists Swedish as a supported language. It is a first-party Azure service on the same Foundry account, so it adds no provider review. The small model then compares the extracted terms with Gold data. |

`text-embedding-3-small` serves policy and document retrieval for every agent. `gpt-6.1-sol` (2026-09-29) is also available as Data Zone and is the first candidate upgrade for `gpt-6-sol`, through the gates below.

### Expected monthly usage and cost

These are planning estimates for the case-study group, not measurements. They assume 21 business days, 60 entities, 40 banks, 24 non-SEK currencies, about 20 treasury users and about 800 OTC FX trades a month. The agent runner now records model-reported tokens and a versioned retail-cost estimate for every request in Application Insights; pilot measurements should replace this planning table once a representative operating period is available. See the [agent request cost runbook](../runbooks/agent-request-cost-observability.md).

| Agent (model) | Typical monthly work | Model calls | Input / output tokens |
|---|---|---:|---:|
| FX Hedging (`gpt-6-sol`) | Daily exposure review across 24 currencies; about 200 hedge proposals | ~2,000 | ~30M / 4M |
| Intercompany Funding (`gpt-6-sol`) | Daily liquidity positions for 60 entities; about 150 loan or sweep proposals | ~1,700 | ~20M / 3M |
| Cash Forecast (`gpt-5.4-mini`) | 60 entity forecast reviews a day; about 300 anomaly alerts | ~3,800 | ~30M / 3M |
| Regulatory Reporting (`gpt-5.4-mini`) | About 800 trades reconciled against bank EMIR reports; about 80 breaks explained | ~500 | ~3M / 0.5M |
| Covenant and Fee (Document Intelligence Layout + `gpt-5.4-mini`) | 40 bank fee statements and about 20 facility agreements or compliance certificates | ~100 | ~2,400 pages; ~2M / 0.3M |
| Supervisor and treasurer questions (`gpt-5.4-mini`) | Routing, escalation and about 400 user sessions | ~5,000 | ~21M / 1.5M |
| Retrieval (`text-embedding-3-small`) | Document indexing and retrieval queries | ~10,000 | ~3M |

**Traffic shape.** Most work runs in a 07:00–09:00 batch after bank statements land. Month-end and quarter-end days carry 3–4 times normal volume because of intercompany settlement, covenant tests and FX rolls. The `gpt-6-sol` peak is about 48,000 tokens a minute, when all 24 currencies are reviewed together at month-end. That fits the 50-unit deployment. Its monthly average is only about 1,300 tokens a minute. The `gpt-5.4-mini` peak is about 27,000 tokens a minute, against 30 units.

**Estimated cost.** Prices are Azure retail list prices in USD for Data Zone Standard in Sweden Central, retrieved from the Azure Retail Prices API on 2 October 2026. They exclude enterprise discounts. The estimate assumes half of all input tokens are served from the prompt cache, because instructions and policies repeat on every call.

| Model | Price used | Estimated monthly cost |
|---|---|---:|
| `gpt-6-sol` | $2.40 input, $0.24 cached input, $3.00 cache write, $12.00 output per 1M tokens | ~$155 |
| `gpt-5.4-mini` | $0.82 input, $0.08 cached input, $4.95 output per 1M tokens | ~$50 |
| Azure Document Intelligence Layout | $10.00 per 1,000 pages | ~$24 |
| `text-embedding-3-small` | $0.025 per 1M tokens | <$1 |
| **Total** | | **~$231** (about $700 with a 3× safety margin) |

### Billing model: pay-as-you-go, not provisioned throughput

All deployments use pay-as-you-go **Data Zone Standard**. Provisioned throughput (PTU) is not used, for three reasons:

1. **It is not available for the model that matters most.** `gpt-6-sol` offers provisioned throughput in Sweden Central only as `GlobalProvisionedManaged`. Global deployments are excluded for restricted treasury data, so PTU is not an option for FX Hedging or Intercompany Funding.
2. **It would cost far more for the small model.** The smallest `gpt-5.4-mini` Data Zone PTU deployment is 15 units. At $312 per unit per month on a monthly reservation, that is about $4,680 a month, against about $50 on pay-as-you-go. Usage would need to grow roughly 90 times to break even.
3. **The traffic does not suit it.** PTU is paid every hour. Treasury load is a short morning batch plus month-end peaks, so reserved capacity would sit idle most of the day.

**Revisit when:** sustained `gpt-5.4-mini` spend passes about $3,000 a month; month-end 429 throttling or latency breaches the supervisor's SLO; or `gpt-6-sol` becomes available as Data Zone provisioned. If month-end latency becomes a problem before then, use the Data Zone **priority processing** tier for the month-end FX and funding run. It costs twice the standard token price with no fixed commitment, adding roughly $50–100 in a month-end-heavy month.

### Alternatives ruled out

| Option | Why it was ruled out |
|---|---|
| One frontier model for every agent | It would cost several times more for reconciliation and supervision work that gains nothing from deeper reasoning. It also concentrates retirement and quota risk on one deployment. |
| One small model for every agent (for example `gpt-4.1-mini` or `gpt-5.4-mini` everywhere) | Cheaper, but hedge and funding proposals need stronger multi-constraint reasoning. A PoV on a different model from production would also prove nothing about production evaluations, cost or latency, and would need a second evaluation cycle before go-live. |
| Dedicated reasoning models (for example the o-series) for FX and Funding | Higher latency and less predictable output length. Their chain-of-thought is not exposed for audit, and the calculations they would add are done deterministically anyway. |
| Claude, Grok or other third-party models in Foundry | Not consistently available as EU Data Zone deployments in Sweden Central. They would add a separate provider relationship and a new data-processing review under the AI Act and GDPR. Reconsider if residency and contracts allow. |
| Open-weight models self-hosted on AKS or Container Apps | The group would carry model hosting, patching, safety filtering and evaluation itself. That raises NIS2 and DORA-style operational burden with no accuracy benefit for this work. |
| `mistral-document-ai-2512` (the original choice) | Foundry lists it for retirement in November 2026 with no named successor, so it cannot be the production extractor. Replaced by Document Intelligence Layout. Mistral's newer OCR models were not confirmed as EU Data Zone deployments in Sweden Central. |
| A general LLM reading PDFs directly for covenants | Weaker on scanned tables and layout, with less reliable page citations. That conflicts with the "cite or abstain" guardrail. |
| Provisioned throughput (PTU) reservations | `gpt-6-sol` has no Data Zone PTU in Sweden Central (Global only, which residency excludes). For `gpt-5.4-mini`, the 15-unit minimum costs about $4,680 a month against about $50 on pay-as-you-go. See the billing section above. |
| Fine-tuned models | No labelled treasury corpus exists yet. Fine-tuning would also turn the model into a bespoke asset to validate and retain. Prompting, retrieval and deterministic checks are enough. |

## Promotion gates

Running the production model is not the same as being allowed to act. An agent moves from shadow mode to live proposals, and any later model or version change is made, only when all of these hold:

1. The model is available as an **EU Data Zone Standard** deployment with quota in Sweden Central. Re-verify at the time, because availability changes.
2. The agent passes its evaluation set (accuracy, groundedness, injection resistance, abstention) on that exact deployment, and the result is recorded in `agent_evaluations` (RC-AI-01). The synthetic data shows two failures that block promotion: EVAL-018 (FX Hedging on `gpt-6-sol`, regulatory field completeness 0.94 against 0.97) and EVAL-022 (Covenant and Fee, prompt-injection resistance 0.93 against 0.98). Both are fixed through prompts, schema and tool contracts, not by changing model.
3. The model, version and prompt version are pinned and recorded in each proposal's `provenance` (RC-SCHEMA-01).
4. Model risk sign-off is recorded, and the AI system register entry is updated.
5. For a model change, the previous deployment is kept for rollback until the new one has run cleanly for one month-end cycle.

### How the evaluation gate is implemented

- **Thresholds and results** live in `src/agents/evaluations/results.json` (six metrics per agent; the PoV copy is synthetic). `treasury_services.evaluation_gate` computes pass or fail from score against threshold, using the latest result per metric. A missing metric fails.
- **Runtime:** `EVALUATION_GATE_MODE` is `enforce` in production, where the agent runner refuses (HTTP 409) to run an agent that fails, and `warn` in the PoV, where it logs and continues. Production refuses to start in any other mode. The passing set's ID (`EVALSET-<agent>-<date>`) is stamped on every proposal's `provenance.evaluationId`.
- **Cadence:** on every pull request that touches prompts, tools, schemas, the catalogue or the runner; monthly (3rd, after close); and on any model or version change or forced retirement. The workflow is `.github/workflows/agent-evaluation.yml`, which fails when any agent is below its thresholds.
- **Not yet built:** the automated Foundry evaluation run that produces fresh scores. Until it exists, `results.json` is updated from the evaluation run by hand. The gate is separate from the policy engine, which judges individual proposals.

## Consequences

- The PoV's evaluation, latency and cost figures apply directly to production; no second evaluation cycle is needed for a model swap at go-live.
- Inference cost is higher than a single small model, driven mainly by `gpt-6-sol`, but is estimated at about $231 a month at list prices because FX and funding volumes are low and billing is pay-as-you-go. Budget alerts should be set at three times this estimate, and the estimate should be replaced with pilot telemetry.
- Two model families plus Document Intelligence must be monitored for retirement dates, quota and evaluation drift. The earliest forced upgrade is `gpt-5.4-mini` on 21 September 2027; re-evaluate every affected agent before then.
- Because controls are deterministic, a model change can make proposals better or worse but cannot bypass a policy, approval or regulatory check.
