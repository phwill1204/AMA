"""Delegated authority: deterministic auto-approval of Funding and Hedge proposals that sit inside policy limits.

The brief asks agents to propose *and execute* within policy limits while the Treasurer approves external trades above
thresholds. The agent never decides: this module applies the written limits (POL-FUND-001, POL-FUND-002, POL-FX-003)
to a proposal that has already passed every policy rule, records the decision in the same WORM evidence and ledger as a
human approval, and hands it to the same pre-execution validator. Anything outside the limits, or any doubt (missing FX
rate, Gold unavailable), stays PendingApproval for the Treasurer.
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import asdict
from . import bus, evidence, guardrails, ledger, policy
from .config import settings

log = logging.getLogger("treasury.delegated_authority")

SYSTEM_APPROVER = "SVC-DELEGATED-AUTHORITY"
RULE_ID = "DA-LIMIT-01"
ELIGIBLE_TYPES = ("Funding", "Hedge")


POLICY_IDS = {"Funding": "POL-FUND-001", "Hedge": "POL-FX-003"}


def limits_sek() -> dict[str, float]:
    """Limits from the Gold policy table (POL-FUND-001, POL-FX-003); configured defaults if Gold has no usable row."""
    cfg = settings()
    limits = {"Funding": cfg.auto_approve_funding_limit_sek, "Hedge": cfg.auto_approve_hedge_limit_sek}
    from . import gold
    try:
        rows = gold.query("treasury_policy", {}, 100)["rows"]
    except Exception as error:
        log.warning("Policy table unavailable, using configured limits: %s", error.__class__.__name__)
        return limits
    for kind, policy_id in POLICY_IDS.items():
        for row in rows:
            if row.get("policy_id") == policy_id and row.get("operator") == "<=" and row.get("unit") == "SEK":
                try:
                    limits[kind] = float(row["threshold"])
                except (TypeError, ValueError):
                    pass
    return limits


def is_delegated(approver: str | None) -> bool:
    return approver == SYSTEM_APPROVER


def notional_sek(payload: dict, fx_to_sek: dict[str, float]) -> float | None:
    amounts = payload.get("amounts") or []
    if len(amounts) != 1 or not amounts[0].get("amount"):
        return None
    currency, amount = amounts[0].get("currency"), abs(float(amounts[0]["amount"]))
    if currency == "SEK":
        return amount
    rate = fx_to_sek.get(currency)
    return None if not rate else amount * float(rate)


def assess(kind: str, payload: dict, evaluation: policy.Evaluation, fx_to_sek: dict[str, float],
           limits: dict[str, float] | None = None, enabled: bool | None = None) -> tuple[bool, str]:
    """Return (eligible, reason). Eligible only when every deterministic rule passed and the notional is in limit."""
    if enabled is None:
        enabled = settings().auto_approve_enabled
    if not enabled:
        return False, "Delegated authority is switched off; the Treasurer approves."
    if kind not in ELIGIBLE_TYPES:
        return False, f"{kind} proposals are not executable and are never auto-approved."
    if payload.get("abstained"):
        return False, "Agent abstained."
    if evaluation.status != "PendingApproval" or any(d.outcome != policy.PASS for d in evaluation.decisions):
        return False, "A policy rule did not pass outright."
    limit = (limits or limits_sek()).get(kind)
    value = notional_sek(payload, fx_to_sek)
    if limit is None or value is None:
        return False, "Notional in SEK could not be established; the Treasurer approves."
    if value > limit:
        return False, f"Notional SEK {value:,.0f} exceeds the delegated limit SEK {limit:,.0f}; the Treasurer approves."
    return True, f"Notional SEK {value:,.0f} is within the delegated limit SEK {limit:,.0f}."


def fx_to_sek() -> dict[str, float] | None:
    from . import gold
    try:
        rows = gold.query("fx_rate_latest", {}, 200)["rows"]
    except Exception as error:  # fail safe: no reference data means no delegated authority
        log.warning("Delegated authority skipped, Gold unavailable: %s", error.__class__.__name__)
        return None
    return {r["currency"]: float(r["rate_to_sek"]) for r in rows if r.get("rate_to_sek")}


_fx_to_sek = fx_to_sek


def daily_funded_sek(borrower: str, fx_rates: dict[str, float]) -> float:
    """SEK already auto-approved to this borrower today (UTC), from the ledger."""
    today = dt.datetime.now(dt.timezone.utc).date()
    try:
        rows = ledger.list_auto_approvals("Funding", since_days=1, limit=500)
    except Exception as error:
        log.warning("Daily funding total unavailable: %s", error.__class__.__name__)
        return 0.0
    total = 0.0
    for row in rows:
        decided = row.get("decided_at")
        if row.get("status") in ("PolicyRejected", "Blocked", "Cancelled") or not decided:
            continue
        if str(row.get("entity_ids", "")).split(",")[-1] != borrower or decided.date() != today:
            continue
        try:
            amounts = __import__("json").loads(row.get("amounts") or "[]")
        except ValueError:
            continue
        value = notional_sek({"amounts": amounts}, fx_rates)
        total += value or 0.0
    return total


def apply(proposal_id: str, kind: str, payload: dict, evaluation: policy.Evaluation) -> bool:
    """Auto-approve if eligible: evidence record, ledger approval and approval message, same path as a person."""
    if kind not in ELIGIBLE_TYPES or not settings().auto_approve_enabled or evaluation.status != "PendingApproval":
        return False
    rates = _fx_to_sek()
    if rates is None:
        return False
    limits = limits_sek()
    eligible, reason = assess(kind, payload, evaluation, rates, limits)
    if not eligible:
        log.info("Proposal %s stays with the Treasurer: %s", proposal_id, reason)
        return False
    cfg = settings()
    alert = kind == "Funding" and guardrails.is_alert(notional_sek(payload, rates))
    if alert:
        reason += " Treasury alert: above the autonomous alert threshold (POL-FUND-004); Treasury is notified."
    decided_at = dt.datetime.now(dt.timezone.utc)
    record = {
        "recordType": "TreasuryDecision", "approvalType": "DelegatedAuthority", "proposalId": proposal_id,
        "decision": "Approved", "comment": f"{RULE_ID}: {reason}", "approverPseudonym": SYSTEM_APPROVER,
        "approverRoles": ["DelegatedAuthority"], "decidedAtUtc": decided_at.isoformat(),
        "policyVersion": cfg.policy_version, "delegatedLimitsSek": limits, "treasuryAlert": alert,
        "policyDecisions": [asdict(d) for d in evaluation.decisions], "proposal": payload, "aiGenerated": True,
    }
    path = f"{decided_at:%Y/%m/%d}/{proposal_id}/approved-{decided_at:%H%M%S%f}.json"
    stored = evidence.write(evidence.DECISION_RECORDS, path, record)
    try:
        ledger.record_approval(proposal_id, "Approved", SYSTEM_APPROVER, f"{RULE_ID}: {reason}", stored["uri"])
    except ledger.LedgerConflict:
        return False
    bus.send(
        bus.APPROVAL_REQUESTS,
        {"proposalId": proposal_id, "proposalType": kind, "evidenceUri": stored["uri"],
         "evidenceSha256": stored["sha256"], "approverPseudonym": SYSTEM_APPROVER,
         "approvedAtUtc": decided_at.isoformat()},
        message_id=f"{proposal_id}-approved", subject=kind,
    )
    log.info("Proposal %s auto-approved under delegated authority", proposal_id)
    return True
