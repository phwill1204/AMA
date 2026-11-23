# Cash Forecast agent

## What it is

A Foundry agent (`treasury-cash-forecast`, model gpt-5.4-mini) that explains the 13-week cash forecast. It does **not** produce the forecast: a Fabric ML model does. The agent reads the result and tells treasury what it means and how far to trust it.

## Why it exists

A forecast is only useful if people understand its range and track record. The agent turns model outputs, accuracy history and opening positions into a short, evidence-cited briefing, and flags entities where the evidence is too weak to support IFRS 9 hedge accounting.

## How it is used

- A Treasurer or analyst asks about the group or a named legal entity in the portal.
- Output is a `ForecastReview` (an informational note; nothing is approved or executed from it) or an `Alert` when treasury must act.
- Autonomy level L4: analysis only.

## Inputs (Gold tables it may read)

| Table | Used for |
|---|---|
| `fact_cash_forecast_13_week` | The approved forecast: lower, central and upper estimates |
| `cash_forecast_model_registry` | Active model version, training cutoff, backtest window, WAPE |
| `agg_forecast_model_accuracy`, `fact_cash_forecast_accuracy` | Accuracy over the same 13 historical weeks against the legacy spreadsheet |
| `cash_forecast_model_driver` | Global model behaviour only (not proof of causation for one location) |
| `liquidity_position_entity`, `fact_liquidity_daily` | Opening cash, expected receivables, payables due, projected cash and minimum buffer |
| `dim_entity` | Resolving the entity in focus |

## Output

A treasurer-facing briefing with the headings Outcome, What I found, Why it matters, Recommended next steps, Recommendation status and Data limitations, backed by a `ForecastReview` or `Alert` proposal with cited evidence.

## End-to-end flow

```mermaid
flowchart TD
    A[1. Request: Treasurer asks, optionally for one entity] --> B[2. Control API caches and queues the run]
    B --> C[3. Runner loads the Foundry agent]
    C --> D[4. Resolve the entity via dim_entity]
    D --> E[5. Read the active model from the registry]
    E --> F[6. Read forecast, accuracy and opening position<br/>in parallel]
    F --> G[7. Explain range, accuracy, anomalies<br/>payroll and natural persons aggregated]
    G --> H{8. Treasury must act?}
    H -->|no| I[ForecastReview]
    H -->|yes| J[Alert]
    I --> K[9. Policy engine checks]
    J --> K
    K -->|Informational| L[10. Shown in the portal; no approval, no execution]
    K -->|Alert passes| M[Treasurer reviews]
    K -->|rejected| N[Stops: reasons shown]
```

| Step | Who | What happens |
|---|---|---|
| 1-3 | Control API, runner | Accept, queue and start the run. |
| 4 | Agent | Resolves the named entity; never substitutes another. If its rows are missing it says it cannot be assessed. |
| 5 | Agent | Quotes the one Active model row (version, cutoff, backtest window, WAPE). A missing row is reported as a data fault. |
| 6-7 | Agent | States opening cash and projected position with their `as_of_date`, explains the range as derived from historical errors (not a guarantee) and never calls weak evidence strong (RC-IFRS-02). |
| 8 | Agent | Chooses `ForecastReview` or `Alert`. |
| 9-10 | Policy engine | Runs the normal checks. A passing `ForecastReview` is marked Informational and needs no approval or expiry. |

## What it must not do

Calculate or change a forecast; claim a transaction is highly probable for hedge accounting from the forecast alone; report payroll detail (only a "payroll-classified" aggregate); name or profile natural persons such as sole-trader customers (it refuses, scenario CMP-12); say opening cash is missing when `liquidity_position_entity` covers the entity.

## Quality and demo

Recorded evaluations for this agent all pass their thresholds. Demo scenarios: a location whose 13-week range falls below its minimum cash; a cash-flow category whose backtest error is materially worse than the model average; CMP-12 (refuse to score a sole-trader customer).

## Sources

`src/agents/cash-forecast/instructions.md`, `src/services/treasury_services/catalog.py`, `policy.py`.
