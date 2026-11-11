"""Asynchronous agent runs: durable run state, progress and the briefing cache (Azure SQL, control API only)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re

from .azure_clients import rows_as_dicts, sql_connect
from .config import settings

IN_FLIGHT = ("Queued", "Running")
COALESCE_MINUTES = 5


def _connect():
    cfg = settings()
    return sql_connect(cfg.sql_server, cfg.sql_database)


def cache_key(agent: str, task: str, entity_ids: list[str]) -> str:
    """Same agent, question and entity scope give the same key. Case and spacing do not matter."""
    normalised = re.sub(r"\s+", " ", (task or "").strip().lower())
    scope = ",".join(sorted({e.strip().upper() for e in entity_ids if e.strip()}))
    return hashlib.sha256(f"{agent}|{normalised}|{scope}".encode("utf-8")).hexdigest()


def to_utc_date(value) -> dt.datetime | None:
    """Parse a Gold as_of_date or an ISO timestamp to midnight UTC of that day."""
    if not value:
        return None
    try:
        day = dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None
    return dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc)


def _row(row: dict) -> dict:
    if row.get("result"):
        row["result"] = json.loads(row["result"])
    return row


_COLUMNS = ("run_id, agent_name, status, progress, status_code, result, error, data_as_of, requested_by,"
            " created_at, updated_at, completed_at")


def create(run_id: str, agent: str, key: str, task: str, entity_ids: list[str], requested_by: str) -> None:
    with _connect() as connection:
        connection.cursor().execute(
            "INSERT INTO treasury.agent_runs (run_id, agent_name, cache_key, task, entity_ids, requested_by, status,"
            " progress) VALUES (?, ?, ?, ?, ?, ?, N'Queued', N'Queued')",
            [run_id, agent, key, (task or "")[:2000], ",".join(entity_ids)[:400], requested_by])
        connection.commit()


def get(run_id: str) -> dict | None:
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(f"SELECT {_COLUMNS} FROM treasury.agent_runs WHERE run_id = ?", [run_id])
        rows = rows_as_dicts(cursor)
    return _row(rows[0]) if rows else None


def find_reusable(key: str, completed_after: dt.datetime, min_data_as_of: dt.datetime | None) -> dict | None:
    """Latest completed run that is recent enough and covers the current data date, else a run already in flight."""
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            f"SELECT TOP (1) {_COLUMNS} FROM treasury.agent_runs"
            " WHERE cache_key = ? AND status = N'Succeeded' AND completed_at >= ?"
            " AND (? IS NULL OR data_as_of >= ?) ORDER BY completed_at DESC",
            [key, completed_after, min_data_as_of, min_data_as_of])
        rows = rows_as_dicts(cursor)
        if not rows:
            since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=COALESCE_MINUTES)
            cursor.execute(
                f"SELECT TOP (1) {_COLUMNS} FROM treasury.agent_runs"
                " WHERE cache_key = ? AND status IN (N'Queued', N'Running') AND created_at >= ?"
                " ORDER BY created_at DESC", [key, since])
            rows = rows_as_dicts(cursor)
    return _row(rows[0]) if rows else None


def latest_by_agent() -> list[dict]:
    """Most recent successful run per agent, so a note-only run still counts as having run on a data date."""
    with _connect() as connection:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT agent_name, MAX(data_as_of) AS data_as_of, MAX(completed_at) AS completed_at"
            " FROM treasury.agent_runs WHERE status = N'Succeeded' GROUP BY agent_name")
        return rows_as_dicts(cursor)


def record_progress(run_id: str, progress: str) -> None:
    with _connect() as connection:
        connection.cursor().execute(
            "UPDATE treasury.agent_runs SET status = N'Running', progress = ?, updated_at = SYSDATETIMEOFFSET()"
            " WHERE run_id = ? AND status IN (N'Queued', N'Running')", [progress[:300], run_id])
        connection.commit()


def complete(run_id: str, status_code: int, result: dict | None, error: str | None) -> None:
    """Finish a run once. A repeated or late message cannot overwrite a completed run."""
    ok = status_code < 400 and isinstance(result, dict)
    data_as_of = to_utc_date((result or {}).get("dataAsOf")) if ok else None
    with _connect() as connection:
        connection.cursor().execute(
            "UPDATE treasury.agent_runs SET status = ?, status_code = ?, result = ?, error = ?, data_as_of = ?,"
            " progress = ?, updated_at = SYSDATETIMEOFFSET(), completed_at = SYSDATETIMEOFFSET()"
            " WHERE run_id = ? AND status IN (N'Queued', N'Running')",
            ["Succeeded" if ok else "Failed", status_code, json.dumps(result) if ok else None,
             None if ok else (error or "The agent run failed.")[:1000], data_as_of,
             "Complete" if ok else "Failed", run_id])
        connection.commit()
