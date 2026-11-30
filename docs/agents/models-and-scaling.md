# Agent architecture: models, scaling and billing

This page summarises the AI model behind each treasury agent, why it was chosen, what to watch when scaling, and whether
production should use pay-as-you-go (PAYG) or provisioned throughput (PTU).

The full decision, alternatives and promotion gates are in
[ADR 0006](../decisions/0006-per-agent-model-selection.md). All deployments are EU Data Zone Standard in the Sweden Central
Foundry account. Agents only propose; deterministic services execute
([ADR 0001](../decisions/0001-agents-propose-deterministic-services-execute.md)).

## Model per agent

| Agent | Model | Why chosen | Scaling constraints |
|---|---|---|---|
| FX Hedging | `gpt-6-sol` | Multi-step reasoning across exposures, policy bands and IFRS 9 designation intent. Errors lead to trades, so it gets the strongest model. Volume is low (one cycle a day). | Month-end peak is about 48k tokens a minute against a 50-unit deployment, so headroom is small. Data Zone quota available is 333 units. The model retires 11 March 2028; `gpt-6.1-sol` is the first upgrade candidate. 429 throttling is likely if all 24 currencies run together. | `gpt-6.1-sol` (Data Zone Standard and Data Zone provisioned both available). Move before the March 2028 retirement, or earlier if month-end 429s appear. |
| Intercompany Funding | `gpt-6-sol` | Trades off liquidity, arm's-length pricing and thin capitalisation across 60 entities. Mistakes are costly and volume is low. | Shares the `gpt-6-sol` quota with FX Hedging, so month-end load stacks. More entities or currencies need a quota increase. Same retirement date. | `gpt-6.1-sol`, upgraded together with FX Hedging so both share one deployment and one evaluation cycle. |
| Cash Forecast | `gpt-5.4-mini` | Explains variances the statistical forecast has already calculated. High-volume, structured work suits a fast, cheap model. | The 07:00–09:00 batch is bursty; peak is about 27k tokens a minute. Retires 21 September 2027, the earliest in the set. | `gpt-6-luna` (Data Zone Standard, and Data Zone provisioned if PTU is ever justified). Plan the move well before September 2027. |
| Regulatory Reporting | `gpt-5.4-mini` | Reconciles bank EMIR reports field by field. Accuracy comes from the deterministic checks, not the model. | Grows with trade volume. Shares the `gpt-5.4-mini` quota. | `gpt-6-luna`, upgraded with the other `gpt-5.4-mini` agents. |
| Treasury Supervisor | `gpt-5.4-mini` | Routes, summarises and escalates only. Latency-sensitive and never executes. | On the interactive path, so throttling is visible to users and it has the strictest latency target. | `gpt-6-luna`; check latency first, as it is the agent users notice. |
| Covenant and Fee | Azure Document Intelligence Layout for extraction, then `gpt-5.4-mini` for reasoning | Layout-aware extraction of scanned PDFs with page and bounding-box citations, which supports "cite or abstain". Lists Swedish. Replaced `mistral-document-ai-2512`, which is retiring in November 2026. | Billed per page ($10 per 1,000), not quota-bound. Default analyze-request rate limits apply and can be raised. | Stable GA service, no replacement needed. Keep `gpt-5.4-mini` until the reasoning step moves to `gpt-6-luna`. Consider a commitment tier only if volume grows well beyond about 2,400 pages a month. |
| All agents (retrieval) | `text-embedding-3-small` | Cheap policy and document retrieval. | Changing the model requires a re-index. Retires 9 February 2028. | `text-embedding-3-large` (Data Zone Standard). Re-index and re-run retrieval evaluations. |

Capacity is set in `infra/ai-services.bicep` (`gpt6SolCapacity`, `gpt54MiniCapacity`,
`embeddingCapacity`); treat those values as the production setting.

## PAYG or PTU for production

**Use PAYG (Data Zone Standard).**

- **`gpt-6-sol`:** PTU in Sweden Central is Global only, and Global deployments are excluded for restricted treasury data.
- **`gpt-5.4-mini`:** the smallest Data Zone PTU deployment is 15 units, about $4,680 a month against about $50 on PAYG.
- **Traffic shape:** a short morning batch plus month-end peaks would leave reserved capacity idle.
- **Estimated cost:** about $231 a month (about $700 with a 3x margin). These are planning estimates; the agent runner
  records real tokens and cost in Application Insights
  ([runbook](../runbooks/agent-request-cost-observability.md)).

**Revisit PTU when** sustained `gpt-5.4-mini` spend passes about $3,000 a month, month-end 429s or latency breach the
supervisor's target, or `gpt-6-sol` becomes available as Data Zone provisioned. Before then, use Data Zone priority
processing for the month-end run: twice the token price, no commitment.

**Upgrade note.** A region check on 12 November 2026 shows gpt-6.1-sol and gpt-6-luna offered as both Data Zone
Standard and Data Zone provisioned in Sweden Central. Moving the frontier agents to gpt-6.1-sol therefore also removes
the main blocker to PTU for FX Hedging and Intercompany Funding. PAYG stays the recommendation until measured usage
justifies a reservation. Every model change goes through the evaluation and promotion gates in ADR 0006, and the
recommended models above are candidates, not approved changes.
