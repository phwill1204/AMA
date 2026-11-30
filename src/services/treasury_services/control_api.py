"""Control API: the only path from people and agents to treasury data and decisions.

Treasurer portal -> agent APIM (JWT + IP filter) -> control-api. Agents reach Gold through the same API with the
Treasury.Agent role and only for the products in their allowlist. Approvals are human-only.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import time
import uuid

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from . import agent_runs, bus, emir, evidence, gold, ledger, telemetry
from .auth import AGENT, APPROVER, VIEWER, Caller, require_roles
from .catalog import CATALOG, GOLD_PRODUCTS, foundry_agent_name
from .config import ASSETS, settings

log = logging.getLogger("treasury.control_api")
telemetry.configure("control-api")
app = FastAPI(title="Treasury Control API", version="0.4.0", docs_url=None, redoc_url=None)

PEOPLE = (VIEWER, APPROVER)
AGENT_HEADER = "x-treasury-agent"


class DecisionRequest(BaseModel):
    decision: str = Field(pattern="^(Approved|Rejected)$")
    comment: str = Field(default="", max_length=1000)


class RunRequest(BaseModel):
    task: str = Field(default="", max_length=2000)
    entityIds: list[str] = Field(default_factory=list, max_length=20)
    refresh: bool = False


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "control-api", "policyVersion": settings().policy_version}


@app.get("/me")
def me(caller: Caller = Depends(require_roles(VIEWER, APPROVER, AGENT))) -> dict:
    return {"pseudonym": caller.pseudonym, "roles": sorted(caller.roles), "name": caller.display_name}


@app.get("/gold")
def gold_catalog(caller: Caller = Depends(require_roles(VIEWER, APPROVER, AGENT))) -> list[dict]:
    return [{"product": name, "description": p.description, "key": p.key, "filters": list(p.filters)}
            for name, p in GOLD_PRODUCTS.items()]


@app.get("/gold/{product}")
def gold_product(
    product: str,
    request: Request,
    top: int = Query(default=50, ge=1, le=gold.MAX_ROWS),
    caller: Caller = Depends(require_roles(VIEWER, APPROVER, AGENT)),
) -> dict:
    agent = None
    if caller.has_any(AGENT) and not caller.has_any(VIEWER, APPROVER):
        # The agent header is caller-supplied, so only the agent runner's managed identity may use agent access.
        runner_id = settings().agent_runner_client_id
        if not runner_id or caller.app_id != runner_id:
            raise HTTPException(status_code=403, detail="Agent access is limited to the agent runner identity.")
        spec = CATALOG.get(request.headers.get(AGENT_HEADER, ""))
        if spec is None or product not in spec.products:
            raise HTTPException(status_code=403, detail=f"Product '{product}' is not in this agent's allowlist.")
        agent = spec.name
    filters = {k: v for k, v in request.query_params.items() if k != "top"}
    try:
        return gold.query(product, filters, top, agent=agent)
    except gold.GoldQueryError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except gold.GoldUnavailable as error:
        log.warning("Gold unavailable: %s", error)
        raise HTTPException(status_code=503, detail="Gold warehouse unavailable (Fabric capacity may be paused).")


@app.get("/views/{name}")
def gold_view(name: str, caller: Caller = Depends(require_roles(*PEOPLE))) -> dict:
    try:
        return gold.view(name)
    except gold.GoldQueryError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except gold.GoldUnavailable as error:
        log.warning("Gold unavailable: %s", error)
        raise HTTPException(status_code=503, detail="Gold warehouse unavailable (Fabric capacity may be paused).")


@app.get("/proposals")
def proposals(
    status: str | None = None,
    agent: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    caller: Caller = Depends(require_roles(*PEOPLE)),
) -> list[dict]:
    return ledger.list_proposals(status, agent, limit)


@app.get("/approvals/auto")
def auto_approvals(
    proposal_type: str | None = None,
    since_days: int | None = Query(default=None, ge=1, le=366),
    limit: int = Query(default=100, ge=1, le=500),
    caller: Caller = Depends(require_roles(*PEOPLE)),
) -> list[dict]:
    return ledger.list_auto_approvals(proposal_type, since_days, limit)


@app.get("/proposals/{proposal_id}")
def proposal(proposal_id: str, caller: Caller = Depends(require_roles(*PEOPLE))) -> dict:
    found = ledger.get_proposal(proposal_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Proposal not found.")
    found.update(ledger.get_execution_trail(proposal_id))
    return found


@app.get("/executions")
def executions(limit: int = Query(default=100, ge=1, le=500),
               caller: Caller = Depends(require_roles(*PEOPLE)), emir_only: bool = False) -> list[dict]:
    if emir_only:
        return [emir.preparation_record(row) for row in ledger.list_emir_fills(limit)]
    return ledger.list_executions(limit)


@app.get("/executions/{execution_id}/emir.xml")
def emir_xml(execution_id: str, caller: Caller = Depends(require_roles(*PEOPLE))) -> Response:
    rows = ledger.list_emir_fills(1, execution_id=execution_id)
    if not rows:
        raise HTTPException(status_code=404, detail="No confirmed FX forward fill found.")
    if not emir.can_export(rows[0]):
        raise HTTPException(
            status_code=409, detail="XML requires a reconciled fill identifiable as a PoV bank simulation.")
    return Response(emir.simulation_xml(rows[0]), media_type="application/xml", headers={
        "Content-Disposition": 'attachment; filename="SIMULATION-NOT-FOR-FILING-auth.030.001.03.xml"',
        "Cache-Control": "no-store",
    })


@app.post("/proposals/{proposal_id}/decision")
def decide(proposal_id: str, body: DecisionRequest, caller: Caller = Depends(require_roles(APPROVER))) -> dict:
    if caller.is_application:
        raise HTTPException(status_code=403, detail="Approvals must be made by a person.")
    found = ledger.get_proposal(proposal_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Proposal not found.")
    if found["status"] != "PendingApproval":
        raise HTTPException(status_code=409, detail=f"Proposal is {found['status']}, not PendingApproval.")
    cfg = settings()
    if cfg.require_distinct_approver and found.get("requested_by") == caller.pseudonym:
        raise HTTPException(status_code=409, detail="Four-eyes: the requester cannot approve their own run.")

    decided_at = dt.datetime.now(dt.timezone.utc)
    record = {
        "recordType": "TreasuryDecision",
        "proposalId": proposal_id,
        "decision": body.decision,
        "comment": body.comment,
        "approverPseudonym": caller.pseudonym,
        "approverRoles": sorted(caller.roles),
        "decidedAtUtc": decided_at.isoformat(),
        "policyVersion": cfg.policy_version,
        "policyDecisions": found["policyDecisions"],
        "proposal": found["payload"],
        "aiGenerated": True,
    }
    path = f"{decided_at:%Y/%m/%d}/{proposal_id}/{body.decision.lower()}-{decided_at:%H%M%S%f}.json"
    stored = evidence.write(evidence.DECISION_RECORDS, path, record)
    try:
        ledger.record_approval(proposal_id, body.decision, caller.pseudonym, body.comment, stored["uri"])
    except ledger.LedgerConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    if body.decision == "Approved":
        bus.send(
            bus.APPROVAL_REQUESTS,
            {"proposalId": proposal_id, "proposalType": found["proposal_type"], "evidenceUri": stored["uri"],
             "evidenceSha256": stored["sha256"], "approverPseudonym": caller.pseudonym,
             "approvedAtUtc": decided_at.isoformat()},
            message_id=f"{proposal_id}-approved",
            subject=found["proposal_type"],
        )
    log.info("Decision %s on %s by %s", body.decision, proposal_id, caller.pseudonym)
    return {"proposalId": proposal_id, "status": body.decision, "evidence": stored}


@app.get("/agents")
def agents(caller: Caller = Depends(require_roles(*PEOPLE))) -> list[dict]:
    return [{"name": s.name, "foundryAgent": foundry_agent_name(s), "model": s.model, "products": list(s.products),
             "proposalTypes": list(s.proposal_types), "description": s.description} for s in CATALOG.values()]


_data_date_cache: dict = {"value": None, "at": 0.0}


def _current_data_date() -> dt.datetime | None:
    """Latest Gold as-of date, refreshed at most every 5 minutes. None when Gold cannot be reached."""
    now = time.monotonic()
    if now - _data_date_cache["at"] < 300:
        return _data_date_cache["value"]
    try:
        value = agent_runs.to_utc_date(gold.query("liquidity_position_entity", {}, 1)["watermark"]["as_of_date"])
    except (gold.GoldUnavailable, gold.GoldQueryError, KeyError):
        return None
    _data_date_cache.update(value=value, at=now)
    return value


def _public_run(run: dict, cached: bool = False) -> dict:
    status = run["status"]
    out = {"runId": run["run_id"], "agent": run["agent_name"], "status": status, "progress": run.get("progress"),
           "cached": cached, "createdAt": run.get("created_at"), "completedAt": run.get("completed_at")}
    if status == "Succeeded":
        out["result"] = run["result"]
    elif status == "Failed":
        out["error"] = run.get("error") or "The agent run failed."
        out["statusCode"] = run.get("status_code") or 502
    return out


@app.post("/agents/{name}/runs", status_code=202)
def run_agent(name: str, response: Response, body: RunRequest = Body(default_factory=RunRequest),
              caller: Caller = Depends(require_roles(*PEOPLE))) -> dict:
    """Start an agent run without waiting for it. A repeat of a recent identical question on the same data date is
    answered from the stored briefing; poll GET /agents/runs/{runId} for anything still running."""
    if name not in CATALOG:
        raise HTTPException(status_code=404, detail="Unknown agent.")
    cfg = settings()
    key = agent_runs.cache_key(name, body.task, body.entityIds)
    if not body.refresh:
        completed_after = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=cfg.agent_cache_ttl_minutes)
        reusable = agent_runs.find_reusable(key, completed_after, _current_data_date())
        if reusable:
            done = reusable["status"] == "Succeeded"
            response.status_code = 200 if done else 202
            return _public_run(reusable, cached=done)
    run_id = uuid.uuid4().hex
    agent_runs.create(run_id, name, key, body.task, body.entityIds, caller.pseudonym)
    try:
        bus.send(
            bus.AGENT_RUN_REQUESTS,
            {
                "runId": run_id,
                "agent": name,
                "body": {"task": body.task, "entityIds": body.entityIds, "requestedBy": caller.pseudonym},
            },
            message_id=run_id,
            correlation_id=run_id,
            reply_to=bus.AGENT_RUN_RESULTS,
            subject=name,
        )
    except Exception as error:
        log.exception("Agent run queue failed for %s", run_id)
        agent_runs.complete(run_id, 502, None, "The agent queue is unavailable. Please try again shortly.")
        raise HTTPException(status_code=502, detail=f"Agent queue unavailable: {error.__class__.__name__}") from error
    return {"runId": run_id, "agent": name, "status": "Queued", "progress": "Queued", "cached": False}


def _fold_messages(run_id: str) -> None:
    """Apply progress and result messages from the runner to the stored run. Another poller may hold the session;
    that is harmless because it will persist the same messages."""
    for index in range(8):
        try:
            message = bus.receive_session_json(bus.AGENT_RUN_RESULTS, run_id, 2 if index == 0 else 0.3)
        except Exception:
            log.debug("Could not read run messages for %s", run_id, exc_info=True)
            return
        if message is None:
            return
        if message.get("kind") == "progress":
            agent_runs.record_progress(run_id, str(message.get("stage") or "Working"))
            continue
        status_code = int(message.get("statusCode") or 502)
        payload = message.get("body")
        error = None
        if status_code >= 400 or not isinstance(payload, dict):
            detail = payload.get("detail") if isinstance(payload, dict) else None
            error = detail or ("The agent service is temporarily unavailable. Please try again shortly."
                               if status_code >= 500 else f"Agent runner returned HTTP {status_code}.")
            status_code = status_code if status_code >= 400 else 502
        agent_runs.complete(run_id, status_code, payload if error is None else None, error)
        return


@app.get("/agents/runs-latest")
def agent_runs_latest(caller: Caller = Depends(require_roles(*PEOPLE))) -> list[dict]:
    return [{"agent": r["agent_name"], "dataAsOf": r["data_as_of"], "completedAt": r["completed_at"]}
            for r in agent_runs.latest_by_agent()]


@app.get("/agents/runs/{run_id}")
def agent_run_status(run_id: str, caller: Caller = Depends(require_roles(*PEOPLE))) -> dict:
    run = agent_runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found.")
    if run["status"] in agent_runs.IN_FLIGHT:
        _fold_messages(run_id)
        run = agent_runs.get(run_id) or run
    if run["status"] in agent_runs.IN_FLIGHT:
        age = (dt.datetime.now(dt.timezone.utc) - run["created_at"]).total_seconds()
        if age > settings().agent_run_max_seconds:
            agent_runs.complete(run_id, 503, None, "The agent run did not complete in time. Please try again.")
            run = agent_runs.get(run_id) or run
    return _public_run(run)

@app.get("/policy/checks")
def policy_checks(caller: Caller = Depends(require_roles(*PEOPLE))) -> dict:
    return json.loads((ASSETS / "control-plane" / "policy" / "regulatory-checks.json").read_text(encoding="utf-8"))
