"""Execution adapter: the only component that sends instructions towards a bank/TMS.

execution-requests (from the validation workflow) -> verify the ledger says Validated with a Pass validation and the
instruction hash still matches -> record the execution (Submitting) -> POST to the private execution APIM with an
Idempotency-Key -> execution-evidence + ledger (Submitted / Executing) -> execution-results for reconciliation.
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

log = logging.getLogger("treasury.execution_adapter")
telemetry.configure("execution-adapter")
app = FastAPI(title="Treasury Execution Adapter", docs_url=None, redoc_url=None)


class BankUnavailable(RuntimeError):
    """Transient: the gateway or bank did not answer; the message is retried."""


def submit(instruction: dict) -> dict:
    cfg = settings()
    token = credential().get_token(cfg.execution_scope).token
    try:
        response = httpx.post(
            f"{cfg.execution_gateway_url.rstrip('/')}/instructions",
            json=instruction,
            headers={"Authorization": "Bearer " + token, "Idempotency-Key": instruction["executionId"]},
            timeout=30,
        )
    except httpx.HTTPError as error:
        raise BankUnavailable(error.__class__.__name__) from error
    if response.status_code >= 500 or response.status_code == 429:
        raise BankUnavailable(f"HTTP {response.status_code}")
    if response.status_code >= 400:
        raise Poison(f"Bank rejected instruction {instruction['executionId']}: HTTP {response.status_code} "
                     f"{response.text[:300]}")
    return response.json()


def publish(execution_id: str, proposal_id: str) -> None:
    bus.send(bus.EXECUTION_RESULTS, {"executionId": execution_id, "proposalId": proposal_id, "attempt": 0},
             message_id=f"{execution_id}-submitted", subject="Submitted")


def process(body: str, properties: dict | None, message_id: str) -> str:
    try:
        message = json.loads(body)
        proposal_id = str(message["proposalId"])
    except (ValueError, KeyError, TypeError) as error:
        raise Poison("Message is not a JSON object with a proposalId.") from error

    validation = ledger.get_validation(proposal_id)
    if not validation or validation["outcome"] != execution.PASS_OUTCOME or not validation.get("instruction"):
        raise Poison(f"{proposal_id} has no passing pre-execution validation.")
    instruction = validation["instruction"]
    digest = execution.instruction_sha256(instruction)
    if digest != validation["instruction_sha256"] or digest != message.get("instructionSha256", digest):
        raise Poison(f"Instruction hash mismatch for {proposal_id}; refusing to execute.")

    exec_id = instruction["executionId"]
    record = ledger.get_execution(exec_id)
    if record and record["status"] not in ("Submitting",):
        if record["status"] == "Submitted":
            publish(exec_id, proposal_id)
        return f"{exec_id}:{record['status']} (replayed)"
    status = ledger.get_proposal_status(proposal_id)
    if record is None and status != "Validated":
        raise Poison(f"{proposal_id} is {status}, not Validated.")

    ledger.create_execution(exec_id, proposal_id, instruction, digest)
    try:
        acknowledgement = submit(instruction)
    except Poison:
        ledger.mark_submission_failed(exec_id)
        raise
    now = dt.datetime.now(dt.timezone.utc)
    stored = evidence.write_once(evidence.EXECUTION_EVIDENCE, f"{proposal_id}/{exec_id}/submission.json", {
        "recordType": "ExecutionSubmission", "executionId": exec_id, "proposalId": proposal_id,
        "submittedAtUtc": now.isoformat(), "instruction": instruction, "instructionSha256": digest,
        "validationEvidenceUri": validation["evidence_uri"], "bankAcknowledgement": acknowledgement,
    })
    ledger.mark_submitted(exec_id, proposal_id, str(acknowledgement.get("bankReference", ""))[:64], stored["uri"])
    publish(exec_id, proposal_id)
    log.info("Submitted %s for %s (bank ref %s)", exec_id, proposal_id, acknowledgement.get("bankReference"))
    return f"{exec_id}:Submitted"


consumer = Consumer(bus.EXECUTION_REQUESTS, process, log)


@app.on_event("startup")
def startup() -> None:
    if settings().servicebus_fqdn:
        consumer.start()


@app.on_event("shutdown")
def shutdown() -> None:
    consumer.stop()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "execution-adapter", **consumer.status}
