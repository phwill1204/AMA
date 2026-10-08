"""Reconciliation: three-way match of instruction (ledger) vs bank confirmation (via the execution APIM).

execution-results -> GET the confirmation -> compare -> reconciliation-events.
Pending confirmations are recorded as AwaitingConfirmation and the reconciliation workflow re-queues the check after
a delay; after MAX_RECON_ATTEMPTS the missing confirmation is a Break (EMIR timely-confirmation, RC-EMIR-05).
Final results are written to the audit archive and close the execution and the proposal.
"""

from __future__ import annotations

import datetime as dt
import json
import logging

import httpx
from fastapi import FastAPI

from . import bus, evidence, execution, ledger, telemetry
from .azure_clients import credential
from .config import settings
from .worker import Consumer, Poison

log = logging.getLogger("treasury.reconciliation")
telemetry.configure("reconciliation")
app = FastAPI(title="Treasury Reconciliation", docs_url=None, redoc_url=None)

FINAL = ("Executed", "PartiallyExecuted", "ReconciliationBreak")


class BankUnavailable(RuntimeError):
    """Transient: retried by Service Bus redelivery."""


def fetch_confirmation(execution_id: str) -> dict | None:
    cfg = settings()
    token = credential().get_token(cfg.execution_scope).token
    try:
        response = httpx.get(f"{cfg.execution_gateway_url.rstrip('/')}/instructions/{execution_id}",
                             headers={"Authorization": "Bearer " + token}, timeout=30)
    except httpx.HTTPError as error:
        raise BankUnavailable(error.__class__.__name__) from error
    if response.status_code == 202:
        return None
    if response.status_code == 404:
        return {"executionId": execution_id, "status": "Rejected", "amount": 0, "detail": "Unknown at bank"}
    if response.status_code >= 400:
        raise BankUnavailable(f"HTTP {response.status_code}")
    return response.json()


def decide(instruction: dict, confirmation: dict | None, attempt: int, max_attempts: int) -> tuple[str, list[dict]]:
    status, differences = execution.compare(instruction, confirmation)
    if status == execution.AWAITING and attempt + 1 >= max_attempts:
        return execution.BREAK, [{"field": "confirmation", "instructed": "Confirmed", "confirmed": "Missing",
                                  "rule": "RC-EMIR-05",
                                  "detail": f"No bank confirmation after {attempt + 1} checks."}]
    return status, differences


def publish(record: dict, proposal_id: str, attempt: int, status: str, differences: list[dict]) -> None:
    bus.send(bus.RECONCILIATION_EVENTS,
             {"executionId": record["execution_id"], "proposalId": proposal_id, "attempt": attempt,
              "status": status, "differences": differences},
             message_id=f"{record['execution_id']}-recon-{attempt}", subject=status)


def process(body: str, properties: dict | None, message_id: str) -> str:
    try:
        message = json.loads(body)
        execution_id = str(message["executionId"])
        attempt = int(message.get("attempt", 0))
    except (ValueError, KeyError, TypeError) as error:
        raise Poison("Message is not a JSON object with an executionId and attempt.") from error

    record = ledger.get_execution(execution_id)
    if record is None:
        raise Poison(f"Execution {execution_id} is not in the ledger.")
    proposal_id = record["proposal_id"]
    if record["status"] in FINAL:
        return f"{execution_id}:{record['status']} (already final)"
    if record["status"] != "Submitted":
        raise Poison(f"Execution {execution_id} is {record['status']}; nothing to reconcile.")
    previous = ledger.get_reconciliation(execution_id, attempt)
    if previous:  # redelivery
        publish(record, proposal_id, attempt, previous["status"], previous["differences"] or [])
        return f"{execution_id}:{previous['status']} (replayed)"

    cfg = settings()
    confirmation = fetch_confirmation(execution_id)
    status, differences = decide(record["instruction"], confirmation, attempt, cfg.max_recon_attempts)
    uri = None
    if status != execution.AWAITING:
        now = dt.datetime.now(dt.timezone.utc)
        uri = evidence.write_once(evidence.EXECUTION_EVIDENCE, f"{proposal_id}/{execution_id}/reconciliation.json", {
            "recordType": "ExecutionReconciliation", "executionId": execution_id, "proposalId": proposal_id,
            "reconciledAtUtc": now.isoformat(), "attempt": attempt, "status": status, "differences": differences,
            "instruction": record["instruction"], "instructionSha256": record["instruction_sha256"],
            "confirmation": confirmation, "submissionEvidenceUri": record.get("evidence_uri"),
        })["uri"]
    ledger.record_reconciliation(execution_id, proposal_id, attempt, status, differences, confirmation, uri)
    publish(record, proposal_id, attempt, status, differences)
    log.info("Reconciliation %s attempt %s -> %s", execution_id, attempt, status)
    return f"{execution_id}:{status}"


consumer = Consumer(bus.EXECUTION_RESULTS, process, log)


@app.on_event("startup")
def startup() -> None:
    if settings().servicebus_fqdn:
        consumer.start()


@app.on_event("shutdown")
def shutdown() -> None:
    consumer.stop()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "reconciliation", "maxAttempts": settings().max_recon_attempts,
            **consumer.status}
