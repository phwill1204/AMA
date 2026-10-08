"""Workflow router: the three execution-lane hand-offs between queues, keyless on Container Apps.

    approval-requests      -> regulatory-checks   (stage pre-execution; a human approval never executes directly)
    regulatory-results     -> execution-requests  (Pass with an instruction hash only; Block/NoExecution stop here)
    reconciliation-events  -> execution-results   (AwaitingConfirmation only, as a scheduled re-check)

The router holds no state and moves no money. It talks to Service Bus with the workflow managed identity only, so it
needs no storage account or keys. Message IDs are deterministic, so redeliveries are dropped by duplicate detection.
"""

from __future__ import annotations

import json
import logging
import os

from fastapi import FastAPI

from . import bus, telemetry
from .config import settings
from .worker import Consumer, Poison

log = logging.getLogger("treasury.workflow_router")
telemetry.configure("workflow-router")
app = FastAPI(title="Treasury Workflow Router", docs_url=None, redoc_url=None)

AWAITING = "AwaitingConfirmation"


def recheck_delay_seconds() -> float:
    return float(os.getenv("RECHECK_DELAY_SECONDS", "60"))


def _parse(body: str, required: tuple[str, ...]) -> dict:
    try:
        message = json.loads(body)
    except ValueError as error:
        raise Poison("Message is not JSON.") from error
    if not isinstance(message, dict) or any(not message.get(key) for key in required):
        raise Poison(f"Message must be a JSON object with {', '.join(required)}.")
    return message


def _correlation(proposal_id: str) -> dict:
    return {"proposalId": proposal_id, "correlationId": proposal_id}


def route_approval(body: str, properties: dict | None = None, message_id: str = "") -> str:
    approval = _parse(body, ("proposalId",))
    proposal_id = str(approval["proposalId"])
    bus.send(bus.REGULATORY_CHECKS, {**approval, "stage": "pre-execution"},
             message_id=f"{proposal_id}-pre-execution", properties=_correlation(proposal_id), subject="pre-execution")
    return f"{proposal_id}:pre-execution"


def route_validation_result(body: str, properties: dict | None = None, message_id: str = "") -> str:
    result = _parse(body, ("proposalId",))
    proposal_id = str(result["proposalId"])
    if result.get("outcome") != "Pass" or not result.get("instructionSha256"):
        return f"{proposal_id}:{result.get('outcome', 'Unknown')} (held)"
    bus.send(bus.EXECUTION_REQUESTS,
             {"proposalId": proposal_id, "executionId": result.get("executionId"),
              "instructionSha256": result["instructionSha256"], "validationEvidenceUri": result.get("evidenceUri")},
             message_id=f"{proposal_id}-execute", properties=_correlation(proposal_id), subject="Execute")
    return f"{proposal_id}:execute"


def route_reconciliation_event(body: str, properties: dict | None = None, message_id: str = "") -> str:
    event = _parse(body, ("executionId", "proposalId"))
    execution_id, proposal_id = str(event["executionId"]), str(event["proposalId"])
    if event.get("status") != AWAITING:
        return f"{execution_id}:{event.get('status')} (final)"
    try:
        attempt = int(event.get("attempt", 0)) + 1
    except (TypeError, ValueError) as error:
        raise Poison("attempt must be an integer.") from error
    bus.send(bus.EXECUTION_RESULTS, {"executionId": execution_id, "proposalId": proposal_id, "attempt": attempt},
             message_id=f"{execution_id}-recheck-{attempt}", properties=_correlation(proposal_id),
             subject="Recheck", delay_seconds=recheck_delay_seconds())
    return f"{execution_id}:recheck-{attempt}"


consumers = [
    Consumer(bus.APPROVAL_REQUESTS, route_approval, log),
    Consumer(bus.REGULATORY_RESULTS, route_validation_result, log),
    Consumer(bus.RECONCILIATION_EVENTS, route_reconciliation_event, log),
]


@app.on_event("startup")
def startup() -> None:
    if settings().servicebus_fqdn:
        for consumer in consumers:
            consumer.start()


@app.on_event("shutdown")
def shutdown() -> None:
    for consumer in consumers:
        consumer.stop()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "workflow-router", "recheckDelaySeconds": recheck_delay_seconds(),
            "consumers": [consumer.status for consumer in consumers]}
