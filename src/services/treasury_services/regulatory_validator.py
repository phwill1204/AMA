"""Regulatory validator: deterministic pre-execution checks on approved proposals.

regulatory-checks (from the approval workflow) -> re-verify approval, evidence hash, policy, mandate, liquidity and
counterparty limits against the ledger and current Gold -> regulatory-evidence + ledger -> regulatory-results.
No AI is involved and nothing the agent wrote is trusted.
"""

from __future__ import annotations

import datetime as dt
import json
import logging

from fastapi import FastAPI

from . import bus, delegated_authority, evidence, execution, gold, guardrails, ledger, telemetry
from .config import settings
from .worker import Consumer, Poison

log = logging.getLogger("treasury.regulatory_validator")
telemetry.configure("regulatory-validator")
app = FastAPI(title="Treasury Regulatory Validator", docs_url=None, redoc_url=None)

STAGE = "pre-execution"
NEW_STATUS = {execution.PASS_OUTCOME: "Validated", execution.BLOCK_OUTCOME: "ExecutionBlocked",
              execution.NO_EXECUTION: None}


def load_snapshot(entity_ids: list[str], payload: dict | None = None) -> execution.GoldSnapshot | None:
    """Current reference data from Gold; None when the warehouse is unavailable (the check then blocks)."""
    try:
        entities, liquidity = {}, {}
        for entity_id in entity_ids:
            for row in gold.query("dim_entity", {"entity_id": entity_id}, 1)["rows"]:
                entities[entity_id] = row
            for row in gold.query("liquidity_position_entity", {"entity_id": entity_id}, 1)["rows"]:
                liquidity[entity_id] = row
        fx = gold.query("fx_rate_latest", {}, 200)
        counterparties = gold.query("counterparty_exposure", {}, 200)["rows"]
    except gold.GoldUnavailable as error:
        log.warning("Gold unavailable for pre-execution checks: %s", error)
        return None
    rates = {r["currency"]: float(r["rate_to_sek"]) for r in fx["rows"] if r.get("rate_to_sek")}
    reference = None
    if payload:
        reference = guardrails.load_reference(payload)
    return execution.GoldSnapshot(fx["watermark"].get("as_of_date"), entities, liquidity, rates, counterparties,
                                  reference)


def result_message(proposal_id: str, validation: dict) -> dict:
    instruction = validation.get("instruction") or {}
    return {"proposalId": proposal_id, "stage": STAGE, "outcome": validation["outcome"],
            "executionId": instruction.get("executionId"), "instructionSha256": validation.get("instruction_sha256"),
            "evidenceUri": validation["evidence_uri"], "validatedAtUtc": str(validation.get("checked_at"))}


def publish(proposal_id: str, validation: dict) -> None:
    bus.send(bus.REGULATORY_RESULTS, result_message(proposal_id, validation), message_id=f"{proposal_id}-validated",
             subject=validation["outcome"])


def process(body: str, properties: dict | None, message_id: str) -> str:
    try:
        message = json.loads(body)
        proposal_id = str(message["proposalId"])
    except (ValueError, KeyError, TypeError) as error:
        raise Poison("Message is not a JSON object with a proposalId.") from error
    stage = message.get("stage", STAGE)
    if stage != STAGE:
        raise Poison(f"Unsupported validation stage '{stage}'.")

    existing = ledger.get_validation(proposal_id, STAGE)
    if existing:  # redelivery: re-send the stored result rather than re-deciding
        publish(proposal_id, existing)
        return f"{proposal_id}:{existing['outcome']} (replayed)"

    cfg = settings()
    now = dt.datetime.now(dt.timezone.utc)
    proposal = ledger.get_proposal(proposal_id)
    snapshot = None
    if proposal and proposal.get("proposal_type") in execution.EXECUTABLE_TYPES:
        snapshot = load_snapshot(list((proposal.get("payload") or {}).get("entityIds") or [])[:4],
                             proposal.get("payload") if proposal.get("proposal_type") == "Funding" else None)
    outcome = execution.pre_execution_checks(
        message, proposal, evidence.sha256_of(message.get("evidenceUri", "")), snapshot,
        require_distinct_approver=cfg.require_distinct_approver, now=now,
        max_data_age_hours=cfg.max_data_age_hours, delegated_limits_sek=delegated_authority.limits_sek())
    instruction_hash = execution.instruction_sha256(outcome.instruction) if outcome.instruction else None
    record = {
        "recordType": "PreExecutionValidation", "proposalId": proposal_id, "stage": STAGE,
        "checkedAtUtc": now.isoformat(), "policyVersion": cfg.policy_version, "approval": message,
        "goldAsOfDate": snapshot.as_of_date if snapshot else None, **outcome.as_dict(),
        "instructionSha256": instruction_hash,
    }
    stored = evidence.write_once(evidence.REGULATORY_EVIDENCE, f"{now:%Y/%m/%d}/{proposal_id}/{STAGE}.json", record)
    if proposal is None:
        raise Poison(f"Proposal {proposal_id} is not in the ledger (evidence {stored['uri']}).")
    try:
        ledger.record_validation(proposal_id, STAGE, outcome.outcome, record["decisions"], outcome.instruction,
                                 instruction_hash, stored["uri"], NEW_STATUS[outcome.outcome])
    except ledger.LedgerConflict as error:
        raise Poison(str(error)) from error
    publish(proposal_id, ledger.get_validation(proposal_id, STAGE))
    log.info("Pre-execution %s -> %s", proposal_id, outcome.outcome)
    return f"{proposal_id}:{outcome.outcome}"


consumer = Consumer(bus.REGULATORY_CHECKS, process, log)


@app.on_event("startup")
def startup() -> None:
    if settings().servicebus_fqdn:
        consumer.start()


@app.on_event("shutdown")
def shutdown() -> None:
    consumer.stop()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "regulatory-validator", "policyVersion": settings().policy_version,
            **consumer.status}
