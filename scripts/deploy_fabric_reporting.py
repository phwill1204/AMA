"""Deploy the report-only workspace Treasury-Reporting-PoV for portal users.

Business users (for example the Treasurer) need the control tower report but must not be able to query Gold directly.
Workspace roles can't be scoped to one report, and a Direct Lake model reads Gold with each viewer's own identity, so
this script publishes a separate copy:

  sm_treasury_reporting        Import-mode copy of sm_treasury_gold (same tables, relationships and measures). It is
                               refreshed through a shareable cloud connection that authenticates as this workspace's
                               own identity (Viewer on Gold), so no person needs access to Gold.
  rpt_treasury_control_tower   The same four-page report, bound to the import model.

The Entra group sg-treasury-report-viewers-pov gets Viewer on this workspace only. Members are given with --viewer.
Item IDs are written to fabric/deployment-manifest.json under "reporting".

PoV note: the synthetic Gold snapshot is static, so scheduled refresh is not configured. Production triggers a refresh
after each Gold publish (for example from the Gold pipeline's semantic model refresh activity).

Usage:
  python scripts/deploy_fabric_reporting.py --viewer anna.lindqvist@<tenant> --viewer erik.johansson@<tenant>
"""
from __future__ import annotations

import argparse
import json
import time

import requests

from deploy_fabric_medallion import Fabric, az_token, b64
from deploy_fabric_semantic_layer import (MANIFEST, PBI, build_model, build_report, check_measures, pbi_session,
                                          read_gold_schema)

WORKSPACE = "Treasury-Reporting-PoV"
MODEL_NAME = "sm_treasury_reporting"
REPORT_NAME = "rpt_treasury_control_tower"
GROUP = "sg-treasury-report-viewers-pov"
CONNECTION = "conn-treasury-gold-sql-reporting-pov"
GRAPH = "https://graph.microsoft.com/v1.0"


def import_model(schema: dict, server: str) -> dict:
    """The Gold Direct Lake model, switched to Import with one SQL query per table."""
    model = build_model(schema, server, "")
    model["model"].pop("expressions")
    model["model"]["annotations"] = [{"name": "TreasuryPoV",
                                      "value": "Import copy of sm_treasury_gold for report-only viewers"}]
    for table in model["model"]["tables"]:
        name = table["name"]
        table["partitions"] = [{"name": name, "mode": "import", "source": {"type": "m", "expression": [
            "let",
            f'    Source = Sql.Database("{server}", "lh_treasury_gold"),',
            f'    Data = Source{{[Schema="dbo", Item="{name}"]}}[Data]',
            "in",
            "    Data"]}}]
    return model


def graph(method: str, path: str, body: dict | None = None) -> dict:
    resp = requests.request(method, GRAPH + path, json=body, timeout=60,
                            headers={"Authorization": "Bearer " + az_token("https://graph.microsoft.com")})
    if resp.status_code >= 400 and not (resp.status_code == 400 and "already exist" in resp.text):
        raise RuntimeError(f"Graph {method} {path}: {resp.status_code} {resp.text[:400]}")
    return resp.json() if resp.content else {}


def ensure_viewer_group(viewers: list[str]) -> str:
    found = graph("GET", f"/groups?$filter=displayName eq '{GROUP}'&$select=id")["value"]
    group_id = found[0]["id"] if found else graph("POST", "/groups", {
        "displayName": GROUP, "mailEnabled": False, "securityEnabled": True, "mailNickname": GROUP,
        "description": "Read-only viewers of the treasury control tower report (Treasury-Reporting-PoV)."})["id"]
    for upn in viewers:
        user = graph("GET", f"/users/{upn}?$select=id")
        graph("POST", f"/groups/{group_id}/members/$ref", {"@odata.id": f"{GRAPH}/directoryObjects/{user['id']}"})
        print(f"  {upn} is in {GROUP}")
    return group_id


def grant_viewer(fabric: Fabric, ws_id: str, group_id: str) -> None:
    existing = fabric.list(f"/workspaces/{ws_id}/roleAssignments")
    if any(a["principal"]["id"] == group_id for a in existing):
        return
    fabric.request("POST", f"/workspaces/{ws_id}/roleAssignments",
                   {"principal": {"id": group_id, "type": "Group"}, "role": "Viewer"})
    print(f"  {GROUP} has Viewer on {WORKSPACE}")


def ensure_workspace_identity(fabric: Fabric, ws_id: str) -> str:
    identity = fabric.request("GET", f"/workspaces/{ws_id}").json().get("workspaceIdentity")
    if not identity:
        fabric.wait(fabric.request("POST", f"/workspaces/{ws_id}/provisionIdentity"))
        identity = fabric.request("GET", f"/workspaces/{ws_id}").json()["workspaceIdentity"]
        print(f"  provisioned workspace identity {identity['applicationId']}")
    return identity["servicePrincipalId"]


def grant_gold_read(fabric: Fabric, gold_ws: str, sp_id: str) -> None:
    if any(a["principal"]["id"] == sp_id for a in fabric.list(f"/workspaces/{gold_ws}/roleAssignments")):
        return
    fabric.request("POST", f"/workspaces/{gold_ws}/roleAssignments",
                   {"principal": {"id": sp_id, "type": "ServicePrincipal"}, "role": "Viewer"})
    print("  reporting workspace identity has Viewer on Treasury-Gold-PoV")


def ensure_connection(fabric: Fabric, server: str) -> str:
    existing = next((c for c in fabric.list("/connections") if c["displayName"] == CONNECTION), None)
    if existing:
        return existing["id"]
    conn = fabric.request("POST", "/connections", {
        "connectivityType": "ShareableCloud", "displayName": CONNECTION, "privacyLevel": "Organizational",
        "connectionDetails": {"type": "SQL", "creationMethod": "Sql", "parameters": [
            {"dataType": "Text", "name": "server", "value": server},
            {"dataType": "Text", "name": "database", "value": "lh_treasury_gold"}]},
        "credentialDetails": {"singleSignOnType": "None", "connectionEncryption": "Encrypted",
                              "skipTestConnection": False, "credentials": {"credentialType": "WorkspaceIdentity"}}}
    ).json()
    print(f"  created cloud connection {CONNECTION}")
    return conn["id"]


def bind_connection(ws_id: str, model_id: str, connection_id: str) -> None:
    resp = pbi_session().post(f"{PBI}/groups/{ws_id}/datasets/{model_id}/Default.BindToGateway", timeout=60,
                              json={"gatewayObjectId": "00000000-0000-0000-0000-000000000000",
                                    "datasourceObjectIds": [connection_id]})
    if resp.status_code != 200:
        raise RuntimeError(f"Binding the model to {CONNECTION} failed: {resp.status_code} {resp.text[:400]}")


def refresh(ws_id: str, model_id: str) -> None:
    pbi = pbi_session()
    resp = pbi.post(f"{PBI}/groups/{ws_id}/datasets/{model_id}/refreshes", json={"type": "full"}, timeout=60)
    if resp.status_code not in (200, 202):
        raise RuntimeError(f"Refresh request failed: {resp.status_code} {resp.text[:500]}")
    for _ in range(60):
        time.sleep(10)
        latest = pbi.get(f"{PBI}/groups/{ws_id}/datasets/{model_id}/refreshes?$top=1", timeout=60).json()["value"][0]
        if latest["status"] != "Unknown":
            if latest["status"] != "Completed":
                raise RuntimeError(f"Refresh {latest['status']}: {latest.get('serviceExceptionJson', '')[:800]}")
            print(f"  imported Gold into {MODEL_NAME} at {latest['endTime']}")
            return
    raise TimeoutError("Import refresh did not finish in time.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--viewer", action="append", default=[], help="UPN to add to the report viewer group.")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    gold = manifest["workspaces"]["gold"]["id"]
    fabric = Fabric()
    endpoint = fabric.request("GET", f"/workspaces/{gold}/lakehouses/{manifest['lakehouses']['lh_treasury_gold']['id']}"
                              ).json()["properties"]["sqlEndpointProperties"]
    server = endpoint["connectionString"]

    ws = fabric.ensure_workspace(WORKSPACE, "Report-only treasury control tower for portal users (no Gold access).",
                                 manifest["capacity"]["id"])
    schema = read_gold_schema(server)
    model_def = {"format": "TMSL", "parts": [
        {"path": "model.bim", "payload": b64(json.dumps(import_model(schema, server), indent=2)),
         "payloadType": "InlineBase64"},
        {"path": "definition.pbism", "payload": b64(json.dumps({"version": "4.0", "settings": {}})),
         "payloadType": "InlineBase64"}]}
    model = fabric.ensure_item(ws["id"], "SemanticModel", "semanticModels", MODEL_NAME,
                               "Import copy of the Gold treasury model for report-only viewers.", model_def)
    report = fabric.ensure_item(ws["id"], "Report", "reports", REPORT_NAME,
                                "Treasury control tower (report-only workspace).",
                                {"parts": build_report(model["id"])})

    grant_gold_read(fabric, gold, ensure_workspace_identity(fabric, ws["id"]))
    bind_connection(ws["id"], model["id"], ensure_connection(fabric, server))
    refresh(ws["id"], model["id"])
    check_measures(ws["id"], model["id"])
    grant_viewer(fabric, ws["id"], ensure_viewer_group(args.viewer))

    manifest["reporting"] = {"workspace": {"name": WORKSPACE, "id": ws["id"]},
                             "semanticModel": {"name": MODEL_NAME, "id": model["id"], "mode": "Import"},
                             "report": {"name": REPORT_NAME, "id": report["id"]}, "viewerGroup": GROUP}
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Report: https://app.fabric.microsoft.com/groups/{ws['id']}/reports/{report['id']}")


if __name__ == "__main__":
    main()
