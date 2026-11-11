# 0001. Agents propose; deterministic services execute

- Status: Accepted
- Date: 2026-09-30

## Context

Treasury actions (intercompany funding, FX hedges, regulatory submissions) move money and create regulatory obligations. Language-model outputs are probabilistic and can be wrong or manipulated.

## Decision

Agents analyse evidence and emit typed proposals only. A deterministic policy engine recalculates limits independently, ignores any agent claim of being "within policy", rejects stale data watermarks, and decides who may approve. Only the control plane sends commands to the TMS/bank boundary, through a separate execution gateway. Azure SQL, OneLake and the immutable archive are the only durable stores of business state.

### Two-tier authority (amended 2026-10-20 to match the brief)

The brief asks agents to *propose and execute* funding and hedges within policy limits, with the Treasurer approving external trades above thresholds. The agent itself is never the approver. Approval is delegated to a **deterministic delegated-authority rule (`DA-LIMIT-01`)** that applies written policy limits:

| Tier | When | Who approves | Then |
|---|---|---|---|
| 1. Delegated (auto-approved) | Funding or Hedge proposal, every policy rule passed, notional in SEK within the limit (`POL-FUND-001` SEK 5m funding, `POL-FX-003` SEK 100m external trade), no abstention, fresh Gold data | `SVC-DELEGATED-AUTHORITY` (the policy engine) | Decision record written to the immutable archive, ledger status `Approved`, then the same pre-execution validation, execution and reconciliation as any other approval |
| 2. Treasurer | Above the limit, any Route/Block/Reject, inside information, missing FX rate, Gold unavailable, or delegated authority switched off | A person with the approver role | Unchanged human approval flow |

Safeguards: the validator re-checks the limit at execution time (`PX-AUTH-01`) using current FX, so a rate move cannot push an auto-approved trade over the limit; every other pre-execution check (evidence hash, policy re-check, mandate, liquidity, counterparty utilisation) still applies; the rule fails safe to the Treasurer; `AUTO_APPROVE_ENABLED=false` is the kill switch; limits are read at decision time from the Gold `treasury.treasury_policy` table (`POL-FUND-001`, `POL-FX-003`); `AUTO_APPROVE_FUNDING_LIMIT_SEK` / `AUTO_APPROVE_HEDGE_LIMIT_SEK` are only the fallback if Gold has no usable row.

Delegated authority also requires every funding guardrail (GR-*) to pass, with a SEK 2.5m alert tier and a SEK 10m daily cap per borrower; see [ADR 0015](0015-deterministic-funding-guardrails.md).

## Consequences

- Agent autonomy is capped by policy, not by model confidence. Within limits, the system acts without a human in the loop; above them, a human decides.
- Every action, automatic or human, is reproducible and auditable from the workflow ledger and decision record.
- More components to build (policy engine, ledger, approval portal) than an agent-only design.
- Four-eyes is not applicable to delegated approvals; the control is the written limit and the evidence record.
