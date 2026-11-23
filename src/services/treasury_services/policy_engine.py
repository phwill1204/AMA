"""Policy engine: consumes agent proposals, runs deterministic checks and records the outcome in the ledger.

Agent claims are compared with what the agent-runner observed (Gold watermark and tables read), which travel as
Service Bus message properties set by the runner, not by the model.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
import threading

from fastapi import FastAPI

from . import bus, delegated_authority, guardrails, ledger, policy, telemetry
from .catalog import CATALOG
from .config import settings

log = logging.getLogger("treasury.policy_engine")
telemetry.configure("policy-engine")
app = FastAPI(title="Treasury Policy Engine", docs_url=None, redoc_url=None)

_ID = re.compile(r"^[A-Z]+-[0-9A-Z-]+$")
_status = {"running": False, "processed": 0, "lastError": None, "lastProposal": None}
_stop = threading.Event()


def _prop(properties: dict | None, key: str) -> str | None:
    if not properties:
        return None
    value = properties.get(key.encode()) if key.encode() in properties else properties.get(key)
    return value.decode() if isinstance(value, bytes) else (str(value) if value is not None else None)


def _ts(value, fallback: dt.datetime) -> str:
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return (parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)).isoformat()
    except (TypeError, ValueError):
        return fallback.isoformat()


def apply_guardrails(proposal: dict, evaluation: policy.Evaluation) -> policy.Evaluation:
    """Add the deterministic funding guardrails to a Funding proposal that otherwise awaits approval.

    BLOCK stops the loan (status Blocked). ROUTE keeps it PendingApproval so the Treasurer can give the manual
    sign-off, but it is never eligible for delegated authority because that needs every decision to PASS."""
    if (proposal.get("proposalType") != "Funding" or proposal.get("abstained")
            or evaluation.status != "PendingApproval"):
        return evaluation
    rates = delegated_authority.fx_to_sek()
    amount_sek = delegated_authority.notional_sek(proposal, rates) if rates else None
    _, borrower = guardrails.parties(proposal)
    reference = None
    if rates and borrower:
        reference = guardrails.load_reference(proposal, delegated_authority.daily_funded_sek(borrower, rates))
    if reference is None:
        decisions = [policy.Decision("GR-DATA-01", policy.ROUTE,
                                     "Guardrail reference data is unavailable: the Treasurer must verify manually.")]
    else:
        decisions = guardrails.assess_funding(proposal, reference, amount_sek)
    status = "Blocked" if guardrails.worst(decisions) == policy.BLOCK else evaluation.status
    return policy.Evaluation(status, evaluation.decisions + decisions)


def process(body: str, properties: dict | None, message_id: str) -> tuple[str, str]:
    """Evaluate one message and write it to the ledger. Returns (proposal_id, status)."""
    now = dt.datetime.now(dt.timezone.utc)
    try:
        proposal = json.loads(body)
        if not isinstance(proposal, dict):
            raise ValueError
    except ValueError:
        proposal = {"rationale": "Message body was not a JSON object."}
    agent = _prop(properties, "agentName") or "unknown"
    spec = CATALOG.get(agent)
    tables = _prop(properties, "tablesRead") or ""
    observation = policy.Observation(
        gold_as_of_date=_prop(properties, "goldAsOfDate"),
        tables_read=frozenset(t for t in tables.split(",") if t),
        agent_name=agent,
        allowed_proposal_types=frozenset(spec.proposal_types) if spec else frozenset({"__none__"}),
    )
    cfg = settings()
    evaluation = policy.evaluate(proposal, observation, now=now, max_data_age_hours=cfg.max_data_age_hours)
    evaluation = apply_guardrails(proposal, evaluation)
    candidate = str(proposal.get("proposalId", ""))
    proposal_id = candidate if _ID.match(candidate) else f"INVALID-{message_id[:40].upper()}"
    meta = {
        "proposal_id": proposal_id,
        "agent_name": agent,
        "data_as_of": _ts(proposal.get("dataAsOf"), now),
        "expires_at": _ts(proposal.get("expiresAt"), now),
        "gold_run_id": _prop(properties, "goldRunId"),
        "run_id": _prop(properties, "runId"),
        "requested_by": _prop(properties, "requestedBy"),
    }
    inserted = ledger.record_evaluation(proposal, evaluation, meta)
    log.info("Proposal %s -> %s%s", proposal_id, evaluation.status, "" if inserted else " (duplicate ignored)")
    status = evaluation.status
    if inserted and delegated_authority.apply(proposal_id, str(proposal.get("proposalType", "")), proposal, evaluation):
        status = "Approved"
    return proposal_id, status


def consume() -> None:
    _status["running"] = True
    while not _stop.is_set():
        try:
            with bus.client().get_queue_receiver(bus.AGENT_PROPOSALS, max_wait_time=20) as receiver:
                while not _stop.is_set():
                    for message in receiver.receive_messages(max_message_count=10, max_wait_time=20):
                        try:
                            proposal_id, status = process(str(message), message.application_properties,
                                                          str(message.message_id or ""))
                            receiver.complete_message(message)
                            _status.update(processed=_status["processed"] + 1, lastProposal=proposal_id)
                        except Exception as error:
                            log.exception("Processing failed; message will be retried or dead-lettered")
                            _status["lastError"] = error.__class__.__name__
                            receiver.abandon_message(message)
        except Exception as error:
            log.exception("Receiver failed; reconnecting")
            _status["lastError"] = error.__class__.__name__
            _stop.wait(10)
    _status["running"] = False


@app.on_event("startup")
def startup() -> None:
    if settings().servicebus_fqdn:
        threading.Thread(target=consume, daemon=True).start()


@app.on_event("shutdown")
def shutdown() -> None:
    _stop.set()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "policy-engine", "policyVersion": settings().policy_version, **_status}
