# 0011. Fabric batch machine learning for the 13-week cash forecast

- Status: Accepted
- Date: 2026-10-15

## Context

The Cash Forecast Agent needs a genuine numerical forecast, not an LLM calculation or synthetic result labelled as an
agent model. Treasury needs a weekly 13-week view, a lower and upper estimate, reproducible evidence that it improves on
the legacy spreadsheet and a clear training cutoff. The PoV runs on an F2 Fabric capacity that is paused outside its
operating window, so a continuously running endpoint would add cost without adding business value.

The source contains 60 locations and five weekly cash-flow categories. The initial model therefore has about 31,200
historical observations from 104 weeks and scores 3,900 future rows per run.

## Decision

1. Generate two years of linked synthetic actual cash-flow history. Retain the legacy spreadsheet as a point-in-time
   comparator, but remove the simulated `Agent ensemble`.
2. Train one global Spark ML gradient-boosted regression model across all location/category series. It predicts the
   logarithm of absolute cash flow and restores the known receipt/payment sign.
3. Use only features available before the week being predicted: 1, 2, 4, 13 and 52-week lags, 4 and 13-week rolling
   levels, annual seasonality, history length, location and category.
4. Hold out the latest 13 completed weeks. Score that period recursively: after week one, the backtest uses its own
   previous prediction rather than the withheld actual. Compare the same weeks with the frozen legacy forecast.
5. Refit the approved model on all completed history, save the Spark artifact under Gold Lakehouse
   `Files/models/cash_forecast/`, and publish the registry and evidence as Delta tables.
6. Score the following 13 weeks in batch after the reconciliation gate. Publish central, lower and upper estimates; the
   range uses the category's 80th-percentile historical percentage error, bounded to 5-50%.
7. Reuse the active model for daily scoring and retrain when it is at least 28 days behind the latest actual, when no
   approved model exists, when the artifact cannot be loaded or when an operator forces retraining.
8. Keep the Cash Forecast Agent as an explanation and exception-review layer. It can read forecast, registry, driver and
   backtest products but cannot calculate or alter forecast values.

## Technology choices and trade-offs

| Choice | Benefit | Trade-off / control |
|---|---|---|
| Fabric Spark ML on the existing F2 | No second ML platform; model runs next to governed Silver/Gold data | F2 has limited parallel capacity, so regions and ML run sequentially and the notebook has a two-hour timeout |
| Global gradient-boosted tree | Learns non-linear seasonal and location/category patterns with enough rows for training | Less individually tailored than 300 models; location/category encodings and lag features retain series context |
| Batch scoring, no endpoint | Near-zero incremental cost when run in the existing Fabric window; no idle endpoint | Forecasts update per batch, not per request, which is appropriate for the weekly treasury horizon |
| Monthly retraining, daily reuse | Incorporates drift without paying to refit unchanged data each day | Sudden structural changes may wait; artifact-load failure, forced retraining and exception monitoring provide recovery |
| Delta registry plus versioned Spark artifact | Simple, queryable governance evidence in the PoV | Not a complete enterprise MLOps registry; promotion workflow and independent approval are future hardening |
| Empirical error bands | Easy for treasury to understand and anchored in observed misses | They are uncertainty estimates, not statistically calibrated guarantees |
| One fixed 13-week holdout | Directly matches the business horizon and avoids random train/test leakage | One period may be unrepresentative; production should add rolling-origin backtests over several cutoffs |

## Alternatives considered

| Alternative | Decision |
|---|---|
| Azure Machine Learning with managed endpoint | Rejected for the PoV. It adds a workspace, registry integration and endpoint cost for a forecast consumed once per daily batch. Reconsider for independent enterprise MLOps, formal promotion stages or low-latency serving. |
| Fabric AutoML | Not selected as the approved model because explicit time-safe feature generation and recursive backtesting are easier to audit in code. It remains a useful challenger. |
| One statistical model per series | Deferred. It increases training, fallback and monitoring complexity for 300 relatively short series. |
| Hierarchical ensemble | Target production evolution, not the first approved PoV model. Add deterministic known-flow components and statistical challengers only after their incremental value is measured. |
| Daily retraining | Rejected because most source history is unchanged; it consumes capacity without proportionate accuracy benefit. |
| LLM-generated numbers | Rejected. Numerical forecasts must be reproducible, backtestable and separable from narrative explanation. |

## Cost

Public Sweden Central pricing observed at the decision date was approximately **GBP 0.143402 per capacity-unit hour**.
F2 has two capacity units, approximately **GBP 0.2868 per active hour**:

- daily scoring, expected 15-25 minutes: **GBP 0.07-0.12** if it extends capacity-on time, or near-zero marginal
  cost inside the existing active period;
- monthly retraining, expected 30-60 minutes: **GBP 0.14-0.29 per run**;
- planning allowance: approximately **GBP 0.08-0.13 per day** or **GBP 2.40-3.90 per month**;
- initial development and backtesting: approximately **GBP 2-5** of Fabric compute.

These are public retail estimates, not a bill or negotiated price. Actual notebook durations must be recorded after the
live deployment.

## Consequences

- The legacy spreadsheet and Fabric ML are compared on identical withheld weeks.
- Gold owns the numerical result and evidence; the agent cannot fabricate a forecast.
- A manual Gold publish cannot bypass scoring because both Gold pipelines run ML first.
- If the reconciliation gate fails, no model is trained or scored on unreconciled data.
- Model limitations remain explicit: synthetic history, one holdout window, global feature importance and uncalibrated
  empirical ranges. Production promotion requires rolling backtests, drift thresholds, named model approval, lineage
  retention and independent IFRS 9 evidence for highly probable forecast transactions.
