"""Credentials and SQL connections. Workloads use their user-assigned managed identity; developers use az login."""

from __future__ import annotations

import time
from functools import lru_cache

import mssql_python
from azure.identity import DefaultAzureCredential, ManagedIdentityCredential

from .config import settings

_RESUME_ATTEMPTS = 5
_RESUME_DELAY_SECONDS = 12
_RESUME_MARKERS = ("40613", "40197", "40501", "not currently available", "is resuming")


def _is_resuming(error: Exception) -> bool:
    text = str(error).lower()
    return any(marker in text for marker in _RESUME_MARKERS)


@lru_cache(maxsize=1)
def credential():
    client_id = settings().managed_identity_client_id
    if client_id:
        return ManagedIdentityCredential(client_id=client_id)
    return DefaultAzureCredential(exclude_interactive_browser_credential=True)


def sql_connect(server: str, database: str, timeout: int = 30):
    """Entra-only connection (no SQL logins); Azure SQL and Fabric SQL endpoints accept the same token audience."""
    connection_string = f"Server=tcp:{server},1433;Database={database};Encrypt=yes;TrustServerCertificate=no"
    for attempt in range(1, _RESUME_ATTEMPTS + 1):
        try:
            return mssql_python.connect(connection_string, token_provider=credential(), timeout=timeout)
        except Exception as error:
            # A serverless database that auto-paused rejects the first logins (40613) while it resumes.
            if attempt == _RESUME_ATTEMPTS or not _is_resuming(error):
                raise
            time.sleep(_RESUME_DELAY_SECONDS)


def rows_as_dicts(cursor) -> list[dict]:
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]
