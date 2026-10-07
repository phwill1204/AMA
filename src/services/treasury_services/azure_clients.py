"""Credentials and SQL connections. Workloads use their user-assigned managed identity; developers use az login."""

from __future__ import annotations

from functools import lru_cache

import mssql_python
from azure.identity import DefaultAzureCredential, ManagedIdentityCredential

from .config import settings


@lru_cache(maxsize=1)
def credential():
    client_id = settings().managed_identity_client_id
    if client_id:
        return ManagedIdentityCredential(client_id=client_id)
    return DefaultAzureCredential(exclude_interactive_browser_credential=True)


def sql_connect(server: str, database: str, timeout: int = 30):
    """Entra-only connection (no SQL logins); Azure SQL and Fabric SQL endpoints accept the same token audience."""
    return mssql_python.connect(
        f"Server=tcp:{server},1433;Database={database};Encrypt=yes;TrustServerCertificate=no",
        token_provider=credential(),
        timeout=timeout,
    )


def rows_as_dicts(cursor) -> list[dict]:
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]
