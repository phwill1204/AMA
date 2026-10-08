"""SQL ledger migrator (Container Apps job). Applies sql/*.sql in order, then maps workload identities to roles.

Users are created WITH SID from the managed identity client ID, so the SQL server needs no Directory Readers role.
SQL_USERS format: "<identity-name>|<client-id>|<role>;..." (set by infra/apps.bicep).
"""

from __future__ import annotations

import logging
import pathlib
import re
import sys
import uuid

from .azure_clients import sql_connect
from .config import settings

log = logging.getLogger("treasury.migrate")
SQL_DIR = pathlib.Path(__file__).resolve().parent / "sql"
_NAME = re.compile(r"^[A-Za-z0-9-]{3,128}$")
_ROLES = {"treasury_policy_engine", "treasury_control_api", "treasury_regulatory_validator",
          "treasury_execution_adapter", "treasury_reconciliation"}


def batches(script: str) -> list[str]:
    return [b.strip() for b in re.split(r"^\s*GO\s*$", script, flags=re.MULTILINE | re.IGNORECASE) if b.strip()]


def parse_users(spec: str) -> list[tuple[str, str, str]]:
    users = []
    for item in filter(None, (part.strip() for part in spec.split(";"))):
        name, client_id, role = (x.strip() for x in item.split("|"))
        if not _NAME.match(name) or role not in _ROLES:
            raise ValueError(f"Invalid SQL user mapping: {item}")
        users.append((name, str(uuid.UUID(client_id)), role))
    return users


def main() -> int:
    import os

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = settings()
    users = parse_users(os.getenv("SQL_USERS", ""))
    with sql_connect(cfg.sql_server, cfg.sql_database, timeout=60) as connection:
        connection.autocommit = True
        cursor = connection.cursor()
        for script in sorted(SQL_DIR.glob("*.sql")):
            for batch in batches(script.read_text(encoding="utf-8")):
                cursor.execute(batch)
            log.info("Applied %s", script.name)
        for name, client_id, role in users:
            # Identifiers are validated above; QUOTENAME guards the dynamic SQL as well.
            cursor.execute(
                "IF DATABASE_PRINCIPAL_ID(?) IS NULL BEGIN "
                "DECLARE @sql NVARCHAR(400) = N'CREATE USER ' + QUOTENAME(?) + N' WITH SID = ' "
                "+ CONVERT(NVARCHAR(40), CONVERT(VARBINARY(16), CAST(? AS UNIQUEIDENTIFIER)), 1) + N', TYPE = E'; "
                "EXEC (@sql); END",
                [name, name, client_id],
            )
            cursor.execute(
                "IF IS_ROLEMEMBER(?, ?) <> 1 BEGIN "
                "DECLARE @sql NVARCHAR(400) = N'ALTER ROLE ' + QUOTENAME(?) + N' ADD MEMBER ' + QUOTENAME(?); "
                "EXEC (@sql); END",
                [role, name, role, name],
            )
            log.info("Mapped %s to %s", name, role)
    log.info("Migration complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
