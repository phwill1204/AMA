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
