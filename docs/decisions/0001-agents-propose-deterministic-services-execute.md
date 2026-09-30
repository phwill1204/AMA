# 0001. Agents propose; deterministic services execute

- Status: Accepted
- Date: 2026-09-30

## Context

Treasury actions (intercompany funding, FX hedges, regulatory submissions) move money and create regulatory obligations. Language-model outputs are probabilistic and can be wrong or manipulated.

## Decision

Agents analyse evidence and emit typed proposals only. A deterministic policy engine recalculates limits independently, ignores any agent claim of being "within policy", rejects stale data watermarks, and routes to human approval where required. Only the control plane sends commands to the TMS/bank boundary, through a separate execution gateway. Azure SQL, OneLake and the immutable archive are the only durable stores of business state.

## Consequences

- Agent autonomy is capped by policy, not by model confidence.
- Every action is reproducible and auditable from the workflow ledger.
- More components to build (policy engine, ledger, approval portal) than an agent-only design.
