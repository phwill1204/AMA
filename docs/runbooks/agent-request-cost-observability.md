# Agent request cost observability

Every agent invocation records model-reported token usage and an estimated Azure retail cost. The accounting covers
all Responses API calls in the run, including tool-call continuations. It separates cached and uncached input tokens.

The agent API response includes:

```json
{
  "usage": {
    "modelCalls": 3,
    "inputTokens": 18420,
    "cachedInputTokens": 9200,
    "uncachedInputTokens": 9220,
    "outputTokens": 1260,
    "totalTokens": 19680,
    "estimatedCostUsd": 0.014004,
    "pricingVersion": "azure-retail-2026-10-02",
    "priceBasis": "USD per 1M tokens, Azure retail list price, EU Data Zone Standard",
    "pricingStatus": "estimated"
  }
}
```

`estimatedCostUsd` is an operational estimate, not an invoice. It uses the dated price card in
`treasury_services/agent_cost.py`, excludes enterprise discounts and taxes, and does not include Search, embeddings,
Document Intelligence or platform hosting. An unrecognised model returns `pricingStatus: unavailable` rather than
inventing a cost.

The runner emits one `TreasuryAgentRequestCost` trace for completed, limited and failed runs. It contains no task,
prompt, completion, entity, account or user data. `runId` provides request-level correlation. Low-cardinality
OpenTelemetry counters and histograms also record request count, tokens, duration and estimated cost by agent, model,
status and pricing version.

## Application Insights queries

Request-level costs:

```kusto
traces
| where message startswith "TreasuryAgentRequestCost "
| extend cost = parse_json(substring(message, strlen("TreasuryAgentRequestCost ")))
| project timestamp,
          runId = tostring(cost.runId),
          agent = tostring(cost.agent),
          model = tostring(cost.model),
          status = tostring(cost.status),
          totalTokens = tolong(cost.totalTokens),
          cachedInputTokens = tolong(cost.cachedInputTokens),
          estimatedCostUsd = todouble(cost.estimatedCostUsd),
          durationMs = tolong(cost.durationMs)
| order by timestamp desc
```

Daily cost and average cost per request:

```kusto
traces
| where message startswith "TreasuryAgentRequestCost "
| extend cost = parse_json(substring(message, strlen("TreasuryAgentRequestCost ")))
| summarize requests = count(),
            estimatedCostUsd = sum(todouble(cost.estimatedCostUsd)),
            averageCostUsd = avg(todouble(cost.estimatedCostUsd)),
            tokens = sum(tolong(cost.totalTokens))
          by bin(timestamp, 1d), agent = tostring(cost.agent), model = tostring(cost.model)
| order by timestamp desc
```

Context inflation indicator:

```kusto
traces
| where message startswith "TreasuryAgentRequestCost "
| extend cost = parse_json(substring(message, strlen("TreasuryAgentRequestCost ")))
| summarize p50Input = percentile(tolong(cost.inputTokens), 50),
            p95Input = percentile(tolong(cost.inputTokens), 95),
            p95CostUsd = percentile(todouble(cost.estimatedCostUsd), 95)
          by bin(timestamp, 1d), agent = tostring(cost.agent)
| order by timestamp desc
```

Update the price card and `PRICING_VERSION` together whenever Azure pricing or the deployment tier changes. Retain
the version dimension so historical estimates remain reproducible.
