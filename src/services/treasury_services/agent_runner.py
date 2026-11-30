"""Agent runner: owns the Foundry agents and executes their tool calls inside the VNet.

The model never talks to data, queues or people directly. Every tool call is executed here, under the agents
managed identity, which can only (a) read its allowlisted Gold products through the agent APIM and
(b) send proposals to the agent-proposals queue. Provenance, proposal IDs and expiry are stamped here, not by the model.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import threading
import time
import uuid
from collections.abc import Callable
from functools import lru_cache

import httpx
from fastapi import Depends, FastAPI, HTTPException
from openai import RateLimitError
from pydantic import BaseModel, Field

from . import bus, evaluation_gate, gold, proposals, telemetry, worker
from .agent_cost import RequestUsage
from .auth import Caller, authenticate
from .azure_clients import credential
from .catalog import CATALOG, GOLD_PRODUCTS, AgentSpec, foundry_agent_name
from .config import ASSETS, settings

log = logging.getLogger("treasury.agent_runner")
telemetry.configure("agent-runner")
app = FastAPI(title="Treasury Agent Runner", docs_url=None, redoc_url=None)

PROMPT_VERSION = "2026.11-pov.5"
PROPOSAL_VALIDITY_HOURS = 24
MAX_TURNS = 12
RUN_DEADLINE_SECONDS = 200
AGENT_GOLD_DEFAULT_ROWS = 25
AGENT_GOLD_MAX_ROWS = 40
TYPE_PREFIX = {
    "Funding": "FUND", "Hedge": "HEDGE", "Alert": "ALERT", "RegulatoryDraft": "REG",
    "BankReportReconciliation": "RECON", "ForecastReview": "FCST", "Escalation": "ESC",
}
_ensured: dict[str, str] = {}
_ensure_lock = threading.Lock()
_run_consumer: worker.Consumer | None = None


# ---------- agent definitions ----------

def _read(path) -> str:
    return path.read_text(encoding="utf-8")


def runtime_preamble(spec: AgentSpec) -> str:
    products = "\n".join(f"- `{p}`: {GOLD_PRODUCTS[p].description} Filters: {', '.join(GOLD_PRODUCTS[p].filters)}."
                         for p in spec.products)
    return f"""## Runtime tools in this deployment (proof of value)

The domain tool names in your role description are served by three generic tools:

1. `query_gold(product, filters, top)` reads one governed Gold data product. You may read only:
{products}
   Every row carries `as_of_date` (the data watermark) and `gold_run_id`. Cite the product name as
   `evidenceReferences[].table`, the row key as `recordId` and `as_of_date` as `watermark`.
   Forecast and backtest category products report `dataScope`. If `excludesPayroll` is true, state the
   limitation when discussing cash-flow totals; do not infer missing payroll. Otherwise the listed Payroll
   category is a pre-aggregated treasury outflow, not employee detail. Check that returned rows cover the
   entities and period requested before calling an analysis complete.
2. `get_policy(ruleId?, proposalType?)` returns the deterministic checks the policy engine will run.
3. `submit_proposal(proposal)` submits one proposal (JSON matching the contract below). Call it once per proposal.
   The platform sets `proposalId`, `provenance` and `expiresAt`; these fields may be omitted from tool arguments.
   Allowed `proposalType`: {', '.join(spec.proposal_types)}.

Speed: tool calls in one turn run together, so every time you need several independent reads (different products,
or different entities), request them all in the same turn instead of one at a time. Read each product once, with
`top` large enough, and keep the number of turns to a minimum. Submit all proposals in one turn too.
If information your role needs (for example LEI status, transfer-pricing benchmarks, pool rules or bank reports) is
not in these products, do not invent it: submit a proposal with `abstained: true` and an `abstentionReason`.
When the task includes `Focus on entities`, first resolve each supplied entity ID through `dim_entity`, then scope
all relevant queries and the answer to those entities. Never substitute a different entity. If the requested entity
has no matching data in a required product, state that clearly and abstain from an entity-specific recommendation.
Set `dataAsOf` to the `as_of_date` you read (as `YYYY-MM-DDT00:00:00Z`).
The platform sets `expiresAt` to {PROPOSAL_VALIDITY_HOURS} hours after submission using its UTC clock, never the data date.
Proposal validity and source-data freshness are separate checks; matching the Gold watermark does not prove recent data.
Finish with a concise, treasurer-facing plain-text briefing. Do not mention internal table names, tool calls,
model versions, JSON, schemas, or implementation details. Use exactly these headings, each on its own line:
`Outcome:`, `What I found:`, `Why it matters:`, `Recommended next steps:`, `Recommendation status:`, and
`Data limitations:`. Put short `-` bullets below a heading when there is more than one point. State material
amounts, dates, legal entity names and confidence limitations in ordinary treasury language. Under
`Recommendation status:`, say what was sent for review or clearly state that no action was proposed. If no
action is warranted, abstain rather than inventing one.
Briefing style: write each legal entity name once, never as "X / X". Give each entity its own bullet and put its
supporting detail on separate indented `-` sub-bullets, with a blank line between entities. State the data date in
`Data limitations:` as the `as_of_date` of every product you used; if products carry different dates, name each date
and what it covers instead of a single date. Show a percentage next to any amount of error, and when listing a series
(such as weekly errors) include every period or say "first N of M".

## Proposal contract (JSON Schema)

```json
{json.dumps(proposals.proposal_schema(), separators=(',', ':'))}
```
"""


def instructions_for(spec: AgentSpec) -> str:
    guardrails = _read(ASSETS / "agents" / "shared" / "regulatory-guardrails.md")
    return "\n\n".join([guardrails, _read(spec.instructions_path), runtime_preamble(spec)])


def tool_definitions(spec: AgentSpec) -> list[dict]:
    return [
        {
            "name": "query_gold",
            "description": "Read rows from one allowlisted Gold data product. Returns rows and the data watermark.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product": {"type": "string", "enum": list(spec.products)},
                    "filters": {"type": "object", "additionalProperties": {"type": "string"},
                                "description": "Equality filters on the product's filter columns."},
                    "top": {"type": "integer", "minimum": 1, "maximum": AGENT_GOLD_MAX_ROWS},
                },
                "required": ["product"],
            },
        },
        {
            "name": "get_policy",
            "description": "Return the deterministic policy and regulatory checks, by rule ID prefix or proposal type.",
            "parameters": {
                "type": "object",
                "properties": {"ruleId": {"type": "string"}, "proposalType": {"type": "string"}},
            },
        },
        {
            "name": "submit_proposal",
            "description": "Submit one treasury proposal for deterministic policy checks and human approval.",
            "parameters": {
                "type": "object",
                "properties": {"proposal": {"type": "object", "description": "Proposal matching the contract."}},
                "required": ["proposal"],
            },
        },
    ]


@lru_cache(maxsize=1)
def project_client():
    from azure.ai.projects import AIProjectClient

    return AIProjectClient(endpoint=settings().foundry_project_endpoint, credential=credential())


def ensure_agent(spec: AgentSpec) -> str:
    """Create a new agent version only when instructions, tools or model changed; returns the version."""
    from azure.ai.projects.models import FunctionTool, PromptAgentDefinition

    name = foundry_agent_name(spec)
    instructions = instructions_for(spec)
    tools = tool_definitions(spec)
    digest = hashlib.sha256(json.dumps([spec.model, instructions, tools]).encode()).hexdigest()[:16]
    with _ensure_lock:
        if _ensured.get(name, "").endswith(digest):
            return _ensured[name].split(":")[0]
        project = project_client()
        try:
            latest = project.agents.get(agent_name=name).versions.latest
            if (latest.metadata or {}).get("definitionHash") == digest:
                _ensured[name] = f"{latest.version}:{digest}"
                return latest.version
        except Exception:  # not found yet
            pass
        created = project.agents.create_version(
            agent_name=name,
            definition=PromptAgentDefinition(
                model=spec.model,
                instructions=instructions,
                tools=[FunctionTool(name=t["name"], description=t["description"], parameters=t["parameters"],
                                    strict=False) for t in tools],
            ),
            description=spec.description,
            metadata={"definitionHash": digest, "promptVersion": PROMPT_VERSION, "owner": "treasury-platform"},
        )
        _ensured[name] = f"{created.version}:{digest}"
        log.info("Created %s version %s", name, created.version)
        return created.version


def _ensure_all() -> None:
    for spec in CATALOG.values():
        try:
            ensure_agent(spec)
        except Exception:
            log.exception("Could not ensure agent %s", spec.name)


@app.on_event("startup")
def startup() -> None:
    global _run_consumer
    if settings().foundry_project_endpoint:
        threading.Thread(target=_ensure_all, daemon=True).start()
    if settings().servicebus_fqdn:
        _run_consumer = worker.Consumer(bus.AGENT_RUN_REQUESTS, process_queued_run, log)
        _run_consumer.start()


@app.on_event("shutdown")
def shutdown() -> None:
    if _run_consumer:
        _run_consumer.stop()


# ---------- tool execution ----------

class RunState:
    def __init__(self, spec: AgentSpec, version: str, run_id: str, requested_by: str):
        self.spec, self.version, self.run_id, self.requested_by = spec, version, run_id, requested_by
        self.tables_read: set[str] = set()
        self.funding_roles: set[tuple[str, str, str]] = set()
        self.watermark: dict[str, str | None] = {"as_of_date": None, "gold_run_id": None}
        self.submitted: list[dict] = []
        self.tool_log: list[dict] = []
        self.usage = RequestUsage()
        self.evaluation_id = ""

def query_gold(state: RunState, args: dict) -> dict:
    product = args.get("product", "")
    if product not in state.spec.products:
        return {"error": f"Product '{product}' is not in your allowlist: {list(state.spec.products)}"}
    cfg = settings()
    token = credential().get_token(cfg.api_scope).token
    params = {k: str(v) for k, v in (args.get("filters") or {}).items()}
    params["top"] = str(min(max(int(args.get("top") or AGENT_GOLD_DEFAULT_ROWS), 1), AGENT_GOLD_MAX_ROWS))
    response = httpx.get(
        f"{cfg.gateway_url.rstrip('/')}/gold/{product}",
        params=params,
        headers={"Authorization": f"Bearer {token}", "x-treasury-agent": state.spec.name},
        timeout=60,
    )
    if response.status_code != 200:
        return {"error": f"Gold request failed ({response.status_code}): {response.text[:300]}"}
    result = response.json()
    if isinstance(result.get("rows"), list):
        if product == "funding_candidates":
            for row in result["rows"]:
                entity_id, role, as_of = row.get("entity_id"), row.get("funding_role"), row.get("as_of_date")
                if isinstance(entity_id, str) and role in ("Lender", "Borrower") and isinstance(as_of, str):
                    state.funding_roles.add((entity_id, role, as_of))
        result["rows"] = gold.fence_untrusted(result["rows"])
    state.tables_read.add(product)
    watermark = result.get("watermark") or {}
    if watermark.get("as_of_date"):
        state.watermark = watermark
    return result


def get_policy(args: dict) -> dict:
    checks = json.loads(_read(ASSETS / "control-plane" / "policy" / "regulatory-checks.json"))
    rule, kind = (args.get("ruleId") or "").upper(), args.get("proposalType") or ""
    selected = [c for c in checks["checks"]
                if (not rule or c["ruleId"].startswith(rule))
                and (not kind or kind in c.get("appliesTo", []) or "All" in c.get("appliesTo", []))]
    return {"policyVersion": settings().policy_version, "checks": selected}


def submit_proposal(state: RunState, args: dict) -> dict:
    proposal = args.get("proposal")
    if not isinstance(proposal, dict):
        return {"accepted": False, "errors": ["Argument 'proposal' must be an object."]}
    submitted_at = dt.datetime.now(dt.timezone.utc)
    proposal["expiresAt"] = (
        submitted_at + dt.timedelta(hours=PROPOSAL_VALIDITY_HOURS)
    ).isoformat().replace("+00:00", "Z")
    kind = proposal.get("proposalType", "")
    proposal["proposalId"] = f"{TYPE_PREFIX.get(kind, 'PROP')}-{state.run_id[:8].upper()}-{len(state.submitted) + 1:02d}"
    provenance = proposal.get("provenance") if isinstance(proposal.get("provenance"), dict) else {}
    provenance.update({
        "aiGenerated": True,
        "agentName": foundry_agent_name(state.spec),
        "agentVersion": state.version,
        "modelDeployment": state.spec.model,
        "promptVersion": PROMPT_VERSION,
        "generatedAtUtc": submitted_at.isoformat().replace("+00:00", "Z"),
        "requestedByPseudonym": state.requested_by,
    })
    provenance["evaluationId"] = state.evaluation_id
    proposal["provenance"] = provenance
    errors = proposals.validate(proposal)
    if not errors and kind == "Funding" and not proposal["abstained"]:
        ids = proposal["entityIds"]
        if len(ids) != 2 or ids[0] == ids[1]:
            errors.append("Funding requires two distinct entityIds in [lender, borrower] order.")
        else:
            as_of = proposal["dataAsOf"][:10]
            for entity_id, role in zip(ids, ("Lender", "Borrower")):
                if (entity_id, role, as_of) not in state.funding_roles:
                    errors.append(f"{entity_id} is not evidenced as {role} in funding_candidates for {as_of}.")
    if errors:
        return {"accepted": False, "errors": errors, "hint": "Fix the errors and call submit_proposal again."}
    bus.send(
        bus.AGENT_PROPOSALS,
        proposal,
        message_id=proposal["proposalId"],
        subject=kind,
        properties={
            "agentName": state.spec.name,
            "runId": state.run_id,
            "requestedBy": state.requested_by,
            "goldAsOfDate": state.watermark.get("as_of_date"),
            "goldRunId": state.watermark.get("gold_run_id"),
            "tablesRead": ",".join(sorted(state.tables_read)),
        },
    )
    state.submitted.append({"proposalId": proposal["proposalId"], "proposalType": kind,
                            "abstained": proposal.get("abstained")})
    return {
        "accepted": True,
        "proposalId": proposal["proposalId"],
        "expiresAt": proposal["expiresAt"],
        "next": "Queued for policy checks.",
    }


def execute_tool(state: RunState, name: str, raw_args: str) -> dict:
    try:
        args = json.loads(raw_args or "{}")
    except json.JSONDecodeError:
        return {"error": "Arguments were not valid JSON."}
    try:
        if name == "query_gold":
            return query_gold(state, args)
        if name == "get_policy":
            return get_policy(args)
        if name == "submit_proposal":
            return submit_proposal(state, args)
    except Exception as error:
        log.exception("Tool %s failed", name)
        return {"error": f"{name} failed: {error.__class__.__name__}"}
    return {"error": f"Unknown tool '{name}'."}


# ---------- API ----------

class RunRequest(BaseModel):
    task: str = Field(default="", max_length=2000)
    entityIds: list[str] = Field(default_factory=list, max_length=20)
    requestedBy: str = Field(default="SVC-UNKNOWN", pattern="^(USR|SVC)-[A-Z0-9-]+$")


def control_api_only(caller: Caller = Depends(authenticate)) -> Caller:
    if caller.app_id != settings().control_api_client_id:
        raise HTTPException(status_code=403, detail="Only the control API may start agent runs.")
    return caller


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "agent-runner",
        "agents": {k: v.split(":")[0] for k, v in _ensured.items()},
        "runQueue": _run_consumer.status if _run_consumer else {"running": False},
    }


def apply_evaluation_gate(spec: AgentSpec) -> evaluation_gate.GateDecision:
    """RC-AI-01: in enforce mode an agent whose evaluation set fails is not run; warn mode logs and carries on."""
    mode = settings().evaluation_gate_mode
    decision = evaluation_gate.check(spec.name)
    if mode != "off" and not decision.passed:
        log.warning("Evaluation gate failed for %s: %s", spec.name, "; ".join(decision.failures))
        if mode == "enforce":
            raise HTTPException(status_code=409, detail=f"{spec.name} is blocked: it has not passed its evaluation gate.")
    return decision


def execute_run(name: str, body: RunRequest, run_id: str | None = None,
                progress: Callable[[str], None] | None = None) -> dict:
    spec = CATALOG.get(name)
    if spec is None:
        raise HTTPException(status_code=404, detail="Unknown agent.")

    def report(stage: str) -> None:
        if progress is None:
            return
        try:
            progress(stage)
        except Exception:
            log.warning("Could not publish run progress", exc_info=True)

    report("Preparing the specialist")
    gate = apply_evaluation_gate(spec)
    version = ensure_agent(spec)
    state = RunState(spec, version, run_id or uuid.uuid4().hex, body.requestedBy)
    state.evaluation_id = gate.evaluation_id
    task = body.task or "Run your standard daily review and submit proposals or abstentions."
    if body.entityIds:
        task += f" Focus on entities: {', '.join(body.entityIds)}."

    openai = project_client().get_openai_client()
    reference = {"agent_reference": {"name": foundry_agent_name(spec), "type": "agent_reference"}}
    deadline = time.monotonic() + RUN_DEADLINE_SECONDS
    started = time.monotonic()
    status = "failed"
    try:
        report("Reviewing the question")
        response = openai.responses.create(input=task, extra_body=reference)
        state.usage.add_response(response)
        for _ in range(MAX_TURNS):
            calls = [item for item in response.output if getattr(item, "type", "") == "function_call"]
            if not calls:
                status = "completed"
                break
            if time.monotonic() > deadline:
                status = "deadline_exceeded"
                break
            outputs = []
            for call in calls:
                result = execute_tool(state, call.name, call.arguments)
                state.tool_log.append({"tool": call.name, "ok": "error" not in result})
                outputs.append({"type": "function_call_output", "call_id": call.call_id,
                                "output": json.dumps(result, default=str)})
            report(f"Read approved treasury data ({len(state.tables_read)} data sets, {len(state.tool_log)} checks)")
            response = openai.responses.create(input=outputs, previous_response_id=response.id, extra_body=reference)
            state.usage.add_response(response)
            report("Drafting the briefing")
        else:
            status = "turn_limit_reached"

        log.info("Run %s for %s: %d proposals, %d tool calls", state.run_id, name, len(state.submitted),
                 len(state.tool_log))
        return {
            "runId": state.run_id,
            "agent": foundry_agent_name(spec),
            "agentVersion": version,
            "dataAsOf": state.watermark.get("as_of_date"),
            "tablesRead": sorted(state.tables_read),
            "toolCalls": state.tool_log,
            "proposals": state.submitted,
            "summary": (response.output_text or "")[:4000],
            "usage": state.usage.as_dict(spec.model),
            "aiGenerated": True,
        }
    except RateLimitError:
        status = "rate_limited"
        raise HTTPException(
            status_code=429,
            detail="AI capacity is temporarily busy. Please wait one minute and try again.",
            headers={"Retry-After": "60"},
        )
    finally:
        event = {
            "runId": state.run_id,
            "agent": foundry_agent_name(spec),
            "model": spec.model,
            "status": status,
            "durationMs": round((time.monotonic() - started) * 1000),
            "toolCalls": len(state.tool_log),
            "proposals": len(state.submitted),
            **state.usage.as_dict(spec.model),
        }
        try:
            telemetry.record_agent_request(event)
        except Exception:
            log.exception("Could not emit cost telemetry for run %s", state.run_id)


def process_queued_run(raw_body: str, _properties: dict | None, message_id: str) -> str:
    """Execute one trusted Service Bus request and publish its correlated result."""
    request: dict = {}
    try:
        request = json.loads(raw_body)
        if not isinstance(request, dict):
            raise ValueError("Agent run request must be a JSON object.")
        name = str(request.get("agent") or "")
        run_id = str(request.get("runId") or message_id)
        body = RunRequest.model_validate(request.get("body") or {})

        def publish_progress(stage: str) -> None:
            bus.send(
                bus.AGENT_RUN_RESULTS,
                {"kind": "progress", "stage": stage},
                message_id=f"{run_id}-progress-{uuid.uuid4().hex[:8]}",
                correlation_id=run_id,
                session_id=run_id,
                subject="agent-run-progress",
            )

        result = execute_run(name, body, run_id=run_id, progress=publish_progress)
        response = {"statusCode": 200, "body": result}
    except HTTPException as error:
        response = {
            "statusCode": error.status_code,
            "body": {"detail": error.detail},
            "headers": error.headers or {},
        }
        run_id = str((request if isinstance(request, dict) else {}).get("runId") or message_id)
    except (json.JSONDecodeError, ValueError) as error:
        response = {"statusCode": 400, "body": {"detail": str(error)}}
        run_id = message_id
    except Exception as error:
        log.exception("Queued agent run %s failed", message_id)
        response = {
            "statusCode": 502,
            "body": {"detail": "The agent service is temporarily unavailable. Please try again shortly."},
        }
        run_id = str((request if isinstance(request, dict) else {}).get("runId") or message_id)
    bus.send(
        bus.AGENT_RUN_RESULTS,
        response,
        message_id=f"{run_id}-result",
        correlation_id=run_id,
        session_id=run_id,
        subject="agent-run-result",
    )
    return run_id


@app.post("/runs/{name}")
def run(name: str, body: RunRequest, caller: Caller = Depends(control_api_only)) -> dict:
    return execute_run(name, body)
