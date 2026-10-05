"""Apply fabric/sql/wh_treasury_gold_views.sql to wh_treasury_gold and verify the treasury.* views.

Run after a successful pl_treasury_medallion_orchestrator run. Steps:
  1. Refresh the lh_treasury_gold SQL endpoint metadata so new Delta tables are visible cross-database.
  2. Execute each GO-separated batch of the views script in wh_treasury_gold.
  3. Count rows through every treasury.* view and compare with the Gold lakehouse table.

Authentication uses the signed-in Azure CLI identity (Entra ID only; no SQL logins).

Usage:
  python scripts/apply_gold_warehouse_views.py [--verify-only]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import mssql_python

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "fabric" / "deployment-manifest.json"
SQL_FILE = ROOT / "fabric" / "sql" / "wh_treasury_gold_views.sql"
API = "https://api.fabric.microsoft.com/v1"


def _token() -> str:
    return subprocess.check_output(
        ["az", "account", "get-access-token", "--resource", "https://api.fabric.microsoft.com",
         "--query", "accessToken", "-o", "tsv"], text=True, shell=sys.platform == "win32").strip()


def _call(method: str, url: str, token: str, body: dict | None = None):
    data = json.dumps(body or {}).encode() if method == "POST" else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        payload = resp.read()
        return resp.status, dict(resp.headers), json.loads(payload) if payload else {}


def refresh_sql_endpoint(workspace_id: str, lakehouse_id: str) -> str:
    token = _token()
    _, _, lakehouse = _call("GET", f"{API}/workspaces/{workspace_id}/lakehouses/{lakehouse_id}", token)
    endpoint = lakehouse["properties"]["sqlEndpointProperties"]
    status, headers, body = _call(
        "POST", f"{API}/workspaces/{workspace_id}/sqlEndpoints/{endpoint['id']}/refreshMetadata", token)
    if status == 202:
        location = headers["Location"]
        while True:
            time.sleep(10)
            _, _, state = _call("GET", location, token)
            if state.get("status") not in ("NotStarted", "Running"):
                break
        _, _, body = _call("GET", f"{location}/result", token)
    failed = [t["tableName"] for t in body.get("value", []) if t.get("status") == "Failure"]
    if failed:
        raise SystemExit(f"SQL endpoint metadata refresh failed for: {failed}")
    print(f"Refreshed lh_treasury_gold SQL endpoint metadata ({len(body.get('value', []))} tables).")
    return endpoint["connectionString"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verify-only", action="store_true", help="Only count rows through the views.")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    gold_lh = manifest["lakehouses"]["lh_treasury_gold"]
    server = refresh_sql_endpoint(gold_lh["workspaceId"], gold_lh["id"])

    conn = mssql_python.connect(
        f"Server={server},1433;Database=wh_treasury_gold;Authentication=ActiveDirectoryDefault;Encrypt=yes")
    conn.autocommit = True
    cur = conn.cursor()

    sql = SQL_FILE.read_text(encoding="utf-8")
    views = re.findall(r"CREATE OR ALTER VIEW treasury\.(\w+)", sql)
    if not args.verify_only:
        batches = [b.strip() for b in re.split(r"^\s*GO\s*$", sql, flags=re.MULTILINE | re.IGNORECASE)]
        for batch in filter(None, batches):
            if any(line.strip() and not line.strip().startswith("--") for line in batch.splitlines()):
                cur.execute(batch)
        print(f"Applied {SQL_FILE.relative_to(ROOT)} ({len(views)} views).")

    mismatches = 0
    print(f"{'view':32} {'view rows':>10} {'table rows':>11}")
    for view in views:
        cur.execute(f"SELECT COUNT_BIG(*) FROM treasury.{view}")
        view_rows = cur.fetchone()[0]
        cur.execute(f"SELECT COUNT_BIG(*) FROM lh_treasury_gold.dbo.{view}")
        table_rows = cur.fetchone()[0]
        flag = "" if view_rows == table_rows and view_rows > 0 else "  <-- check"
        mismatches += bool(flag)
        print(f"{view:32} {view_rows:>10,} {table_rows:>11,}{flag}")
    conn.close()
    if mismatches:
        raise SystemExit(f"{mismatches} view(s) empty or not matching the Gold table.")
    print("All treasury.* views return the Gold rows.")


if __name__ == "__main__":
    main()
