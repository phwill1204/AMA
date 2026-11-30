"""Decision ledger in Azure SQL: proposals, deterministic policy decisions and human approvals."""

from __future__ import annotations

import json

from .azure_clients import rows_as_dicts, sql_connect
from .config import settings
from .policy import Evaluation


class LedgerConflict(RuntimeError):
    """The proposal is not in a state that allows the requested change."""


def _connect():
    cfg = settings()
    return sql_connect(cfg.sql_server, cfg.sql_database)


def _text(value, limit: int) -> str:
    return (value or "")[:limit]


def record_evaluation(proposal: dict, evaluation: Evaluation, meta: dict) -> bool:
    """Insert the proposal and its policy decisions in one transaction. Returns False if it was already recorded
    (Service Bus redelivery), so the consumer stays idempotent."""
    cfg = settings()
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute("SELECT 1 FROM treasury.proposals WHERE proposal_id = ?", [meta["proposal_id"]])
        if cursor.fetchone():
            return False
        cursor.execute(
            "INSERT INTO treasury.proposals (proposal_id, proposal_type, agent_name, status, entity_ids, amounts,"
            " confidence, rationale, payload, data_as_of, expires_at, gold_run_id, run_id, requested_by)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                meta["proposal_id"],
                _text(proposal.get("proposalType") or "Unknown", 32),
                _text(meta.get("agent_name"), 64),
                evaluation.status,
                _text(",".join(proposal.get("entityIds") or []), 400),
                json.dumps(proposal.get("amounts") or []),
                proposal.get("confidence"),
                _text(proposal.get("rationale") or proposal.get("abstentionReason") or "(none)", 4000),
                json.dumps(proposal),
                meta["data_as_of"],
                meta["expires_at"],
                meta.get("gold_run_id"),
                meta.get("run_id"),
                meta.get("requested_by"),
            ],
        )
        for decision in evaluation.decisions:
            cursor.execute(
                "INSERT INTO treasury.policy_decisions (proposal_id, rule_id, outcome, detail, policy_version)"
                " VALUES (?, ?, ?, ?, ?)",
                [meta["proposal_id"], decision.rule_id, decision.outcome, _text(decision.detail, 2000),
                 cfg.policy_version],
            )
        connection.commit()
    return True


_SUMMARY = (
    "proposal_id, proposal_type, agent_name, status, entity_ids, amounts, confidence, rationale,"
    " data_as_of, expires_at, gold_run_id, run_id, requested_by, received_at, updated_at"
)


def list_proposals(status: str | None = None, agent: str | None = None, limit: int = 100) -> list[dict]:
    clauses, params = [], []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if agent:
        clauses.append("agent_name = ?")
        params.append(agent)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    limit = max(1, min(int(limit), 500))
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(f"SELECT TOP ({limit}) {_SUMMARY} FROM treasury.proposals{where} ORDER BY received_at DESC",
                       params)
        return rows_as_dicts(cursor)


DELEGATED_APPROVER = "SVC-DELEGATED-AUTHORITY"


def list_auto_approvals(proposal_type: str | None = None, since_days: int | None = None, limit: int = 100) -> list[dict]:
    """Proposals approved by delegated authority rather than a person, newest first, with current status."""
    clauses, params = ["a.approver_pseudonym = ?", "a.decision = N'Approved'"], [DELEGATED_APPROVER]
    if proposal_type:
        clauses.append("p.proposal_type = ?")
        params.append(proposal_type)
    if since_days:
        clauses.append("a.decided_at >= DATEADD(day, -?, SYSDATETIMEOFFSET())")
        params.append(int(since_days))
    limit = max(1, min(int(limit), 500))
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            f"SELECT TOP ({limit}) p.proposal_id, p.proposal_type, p.agent_name, p.status, p.entity_ids, p.amounts,"
            " p.rationale, a.comment, a.evidence_uri, a.decided_at"
            " FROM treasury.approvals a JOIN treasury.proposals p ON p.proposal_id = a.proposal_id"
            f" WHERE {' AND '.join(clauses)} ORDER BY a.decided_at DESC", params)
        return rows_as_dicts(cursor)


def get_proposal(proposal_id: str) -> dict | None:
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(f"SELECT {_SUMMARY}, payload FROM treasury.proposals WHERE proposal_id = ?", [proposal_id])
        rows = rows_as_dicts(cursor)
        if not rows:
            return None
        proposal = rows[0]
        proposal["payload"] = json.loads(proposal["payload"])
        cursor.execute(
            "SELECT rule_id, outcome, detail, policy_version, evaluated_at FROM treasury.policy_decisions"
            " WHERE proposal_id = ? ORDER BY decision_id", [proposal_id])
        proposal["policyDecisions"] = rows_as_dicts(cursor)
        cursor.execute(
            "SELECT decision, approver_pseudonym, comment, evidence_uri, decided_at FROM treasury.approvals"
            " WHERE proposal_id = ?", [proposal_id])
        approvals = rows_as_dicts(cursor)
        proposal["approval"] = approvals[0] if approvals else None
        return proposal


def record_approval(proposal_id: str, decision: str, approver: str, comment: str, evidence_uri: str) -> None:
    """Atomically move PendingApproval -> Approved/Rejected. The status guard in the UPDATE stops double decisions."""
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE treasury.proposals SET status = ?, updated_at = SYSDATETIMEOFFSET()"
            " WHERE proposal_id = ? AND status = N'PendingApproval' AND expires_at > SYSDATETIMEOFFSET()",
            [decision, proposal_id],
        )
        if cursor.rowcount != 1:
            connection.rollback()
            raise LedgerConflict("Proposal is not pending approval, or it has expired.")
        cursor.execute(
            "INSERT INTO treasury.approvals (proposal_id, decision, approver_pseudonym, comment, evidence_uri)"
            " VALUES (?, ?, ?, ?, ?)",
            [proposal_id, decision, approver, _text(comment, 1000), evidence_uri],
        )
        connection.commit()

# ---------- Task 5: execution lane ----------

FINAL_STATUS = {"Matched": "Executed", "PartialFill": "PartiallyExecuted", "Break": "ReconciliationBreak"}


def _json_or_none(value):
    return json.loads(value) if value else None


def get_validation(proposal_id: str, stage: str = "pre-execution") -> dict | None:
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT proposal_id, stage, outcome, decisions, instruction, instruction_sha256, evidence_uri, checked_at"
            " FROM treasury.validations WHERE proposal_id = ? AND stage = ?", [proposal_id, stage])
        rows = rows_as_dicts(cursor)
    if not rows:
        return None
    row = rows[0]
    row["decisions"] = json.loads(row["decisions"])
    row["instruction"] = _json_or_none(row["instruction"])
    return row


def record_validation(proposal_id: str, stage: str, outcome: str, decisions: list[dict], instruction: dict | None,
                      instruction_sha256: str | None, evidence_uri: str, new_status: str | None) -> bool:
    """Insert the validation and move Approved -> Validated/ExecutionBlocked in one transaction.
    Returns False when the validation already exists (redelivery)."""
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute("SELECT 1 FROM treasury.validations WHERE proposal_id = ? AND stage = ?", [proposal_id, stage])
        if cursor.fetchone():
            return False
        if new_status:
            cursor.execute(
                "UPDATE treasury.proposals SET status = ?, updated_at = SYSDATETIMEOFFSET()"
                " WHERE proposal_id = ? AND status = N'Approved'", [new_status, proposal_id])
            if cursor.rowcount != 1 and new_status == "Validated":
                connection.rollback()
                raise LedgerConflict("Proposal is no longer Approved.")
        cursor.execute(
            "INSERT INTO treasury.validations (proposal_id, stage, outcome, decisions, instruction, instruction_sha256,"
            " evidence_uri) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [proposal_id, stage, outcome, json.dumps(decisions), json.dumps(instruction) if instruction else None,
             instruction_sha256, evidence_uri])
        connection.commit()
    return True


def get_proposal_status(proposal_id: str) -> str | None:
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute("SELECT status FROM treasury.proposals WHERE proposal_id = ?", [proposal_id])
        row = cursor.fetchone()
    return row[0] if row else None


_EXECUTION = ("execution_id, proposal_id, status, instruction, instruction_sha256, bank_reference, evidence_uri,"
              " created_at, submitted_at, updated_at")


def _execution_row(row: dict) -> dict:
    row["instruction"] = json.loads(row["instruction"])
    return row


def get_execution(execution_id: str) -> dict | None:
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(f"SELECT {_EXECUTION} FROM treasury.executions WHERE execution_id = ?", [execution_id])
        rows = rows_as_dicts(cursor)
    return _execution_row(rows[0]) if rows else None


def create_execution(execution_id: str, proposal_id: str, instruction: dict, instruction_sha256: str) -> dict:
    """Insert the execution as Submitting before anything is sent to the bank; returns the existing row on redelivery."""
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(f"SELECT {_EXECUTION} FROM treasury.executions WHERE execution_id = ?", [execution_id])
        rows = rows_as_dicts(cursor)
        if rows:
            return _execution_row(rows[0])
        cursor.execute(
            "INSERT INTO treasury.executions (execution_id, proposal_id, status, instruction, instruction_sha256)"
            " VALUES (?, ?, N'Submitting', ?, ?)",
            [execution_id, proposal_id, json.dumps(instruction), instruction_sha256])
        connection.commit()
    return get_execution(execution_id)


def mark_submitted(execution_id: str, proposal_id: str, bank_reference: str, evidence_uri: str) -> None:
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE treasury.executions SET status = N'Submitted', bank_reference = ?, evidence_uri = ?,"
            " submitted_at = SYSDATETIMEOFFSET(), updated_at = SYSDATETIMEOFFSET()"
            " WHERE execution_id = ? AND status = N'Submitting'", [bank_reference, evidence_uri, execution_id])
        cursor.execute(
            "UPDATE treasury.proposals SET status = N'Executing', updated_at = SYSDATETIMEOFFSET()"
            " WHERE proposal_id = ? AND status = N'Validated'", [proposal_id])
        connection.commit()


def mark_submission_failed(execution_id: str) -> None:
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "UPDATE treasury.executions SET status = N'SubmissionFailed', updated_at = SYSDATETIMEOFFSET()"
            " WHERE execution_id = ? AND status = N'Submitting'", [execution_id])
        connection.commit()


def get_reconciliation(execution_id: str, attempt: int) -> dict | None:
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT execution_id, attempt, status, differences, confirmation, evidence_uri, checked_at"
            " FROM treasury.reconciliations WHERE execution_id = ? AND attempt = ?", [execution_id, attempt])
        rows = rows_as_dicts(cursor)
    if not rows:
        return None
    row = rows[0]
    row["differences"] = _json_or_none(row["differences"])
    row["confirmation"] = _json_or_none(row["confirmation"])
    return row


def record_reconciliation(execution_id: str, proposal_id: str, attempt: int, status: str, differences: list[dict],
                          confirmation: dict | None, evidence_uri: str | None) -> bool:
    """Insert one reconciliation attempt; a final result also closes the execution and the proposal.
    Returns False when this attempt was already recorded (redelivery)."""
    final = FINAL_STATUS.get(status)
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute("SELECT 1 FROM treasury.reconciliations WHERE execution_id = ? AND attempt = ?",
                       [execution_id, attempt])
        if cursor.fetchone():
            return False
        cursor.execute(
            "INSERT INTO treasury.reconciliations (execution_id, attempt, status, differences, confirmation,"
            " evidence_uri) VALUES (?, ?, ?, ?, ?, ?)",
            [execution_id, attempt, status, json.dumps(differences) if differences else None,
             json.dumps(confirmation) if confirmation else None, evidence_uri])
        if final:
            cursor.execute(
                "UPDATE treasury.executions SET status = ?, updated_at = SYSDATETIMEOFFSET()"
                " WHERE execution_id = ? AND status = N'Submitted'", [final, execution_id])
            cursor.execute(
                "UPDATE treasury.proposals SET status = ?, updated_at = SYSDATETIMEOFFSET()"
                " WHERE proposal_id = ? AND status = N'Executing'", [final, proposal_id])
        connection.commit()
    return True


def get_execution_trail(proposal_id: str) -> dict:
    """Validation, execution and reconciliation attempts for one proposal (control API, read-only)."""
    trail = {"validation": get_validation(proposal_id), "execution": None, "reconciliations": []}
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(f"SELECT {_EXECUTION} FROM treasury.executions WHERE proposal_id = ?", [proposal_id])
        rows = rows_as_dicts(cursor)
        if rows:
            trail["execution"] = _execution_row(rows[0])
            cursor.execute(
                "SELECT attempt, status, differences, confirmation, evidence_uri, checked_at"
                " FROM treasury.reconciliations WHERE execution_id = ? ORDER BY attempt",
                [trail["execution"]["execution_id"]])
            for row in rows_as_dicts(cursor):
                row["differences"] = _json_or_none(row["differences"])
                row["confirmation"] = _json_or_none(row["confirmation"])
                trail["reconciliations"].append(row)
    return trail


def list_executions(limit: int = 100) -> list[dict]:
    limit = max(1, min(int(limit), 500))
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            f"SELECT TOP ({limit}) e.execution_id, e.proposal_id, e.status, e.instruction, e.bank_reference,"
            " e.created_at, e.submitted_at, e.updated_at, p.proposal_type, p.agent_name,"
            " r.status AS reconciliation_status, r.attempt AS reconciliation_attempt, r.differences, r.checked_at"
            " FROM treasury.executions e JOIN treasury.proposals p ON p.proposal_id = e.proposal_id"
            " OUTER APPLY (SELECT TOP (1) status, attempt, differences, checked_at FROM treasury.reconciliations"
            "              WHERE execution_id = e.execution_id ORDER BY attempt DESC) r"
            " ORDER BY e.created_at DESC")
        rows = rows_as_dicts(cursor)
    for row in rows:
        row["instruction"] = json.loads(row["instruction"])
        row["differences"] = _json_or_none(row["differences"])
    return rows


def list_emir_fills(limit: int, *, execution_id: str | None = None) -> list[dict]:
    limit = max(1, min(int(limit), 500))
    filter_by_execution = " AND e.execution_id = ?" if execution_id is not None else ""
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            f"SELECT TOP ({limit}) e.execution_id, e.proposal_id, e.instruction, e.bank_reference,"
            " r.status AS reconciliation_status, r.confirmation, r.evidence_uri AS reconciliation_evidence_uri"
            " FROM treasury.executions e JOIN treasury.proposals p ON p.proposal_id = e.proposal_id"
            " CROSS APPLY (SELECT TOP (1) status, confirmation, evidence_uri FROM treasury.reconciliations"
            "              WHERE execution_id = e.execution_id ORDER BY attempt DESC) r"
            " WHERE p.proposal_type = N'Hedge' AND JSON_VALUE(e.instruction, '$.instrumentType') = N'FxForward'"
            " AND r.status IN (N'Matched', N'PartialFill', N'Break')"
            " AND JSON_VALUE(r.confirmation, '$.status') IN (N'Filled', N'PartiallyFilled')"
            " AND TRY_CONVERT(decimal(38, 8), JSON_VALUE(r.confirmation, '$.amount')) > 0"
            + filter_by_execution + " ORDER BY e.created_at DESC, e.execution_id DESC",
            [execution_id] if execution_id is not None else [])
        rows = rows_as_dicts(cursor)
    for row in rows:
        row["instruction"] = json.loads(row["instruction"])
        row["confirmation"] = json.loads(row["confirmation"])
    return rows
