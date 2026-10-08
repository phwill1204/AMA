# 0010. Fabric Real-Time Intelligence hot path alongside the batch medallion

- Status: Accepted (production design; not deployed in the PoV)
- Date: 2026-10-08

## Context

The batch medallion (ADR 0002) runs Bronze → Silver → reconciliation gate → Gold. In the PoV, one daily batch takes about 30 minutes end to end. That is acceptable for end-of-day statements, the 13-week forecast, covenant tests and regulatory extracts. It is not acceptable for these intraday decisions:

- intercompany funding against a balance that changed an hour ago;
- FX execution against a quote that is only valid for seconds;
- spotting a silent bank feed before the Treasurer relies on a stale view.

Simply running the batch more often does not fix this. Each run reprocesses the whole medallion, competes for capacity and still leaves minutes of lag.

## Decision

Use a **two-speed data platform** in production:

- **Batch (authoritative).** The existing medallion stays the source of truth for reconciled, statement-based products and for outcome measurement.
- **Real-time hot path (provisional).** Fabric Real-Time Intelligence:
  - **Eventstream** ingests intraday bank reports (MT942/camt.052) and bank API notifications, streaming FX rates, and TMS trade and confirmation events.
  - **Eventhouse** holds `live_balance`, `live_fx_quote` and `feed_freshness`, with materialized "latest per key" views.
  - **Activator** raises freshness, buffer and rate-band alerts. It never approves or executes.
- Every data product has a **freshness SLO**. The policy engine and the execution adapter enforce it, in the same fail-closed way as `PX-GOLD-01` for Gold.
- At dequeue, the execution adapter re-checks the quote freshness and the available balance against Eventhouse (architecture section 7.2 step 11).
- End-of-day statements reconcile the provisional intraday movements in Silver. Gold then supersedes them. Eventhouse OneLake availability lets Silver read the hot data without a second copy.
- Agents read Eventhouse only through read-only KQL tools behind the tool APIM gateway. ADR 0001 is unchanged: agents propose, and deterministic services decide.

## Alternatives considered

| Option | Why not chosen |
|---|---|
| Run the batch medallion more often (for example every 5 minutes) | Still minutes of lag, high capacity cost, and Spark contention with forecasts and reports. |
| Azure Event Hubs plus Stream Analytics and Azure Data Explorer outside Fabric | Works, but adds separate services, networking and governance outside OneLake and Purview. Event Hubs stays an option as an upstream buffer. |
| Agents call bank and market-data APIs directly | Breaks the authority boundary and the data-residency controls, and gives no consistent freshness evidence. |
| No hot path; approve against manual quotes only | Doesn't meet the hedging-cost and same-day liquidity outcomes. |

## Consequences

- Positive:
  - Intraday decisions use data that is seconds old, with its age shown as evidence.
  - Stale feeds are detected actively rather than assumed current.
  - Execution is protected by a live freshness gate.
- Negative and risks:
  - More Fabric capacity is needed (dedicated or carefully sized), and Eventhouse should be always-on during trading hours.
  - Provisional and reconciled figures must be clearly labelled, so users don't treat intraday numbers as final.
  - While OneLake availability is on, Eventhouse tables can't use row-level security or be altered. Entity-level security is enforced in the semantic model and KQL tool functions.
  - It depends on bank intraday capability and a streaming market-data licence (architecture section 15, decision 18).
- PoV: not deployed. The PoV demonstrates the same fail-closed principle with Gold (`PX-GOLD-01`) and the FX agent's abstention on stale data.
