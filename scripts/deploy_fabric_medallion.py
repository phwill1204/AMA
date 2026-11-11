"""Deploy the treasury Fabric medallion architecture (structure only).

Creates or updates, idempotently:
  * four workspaces bound to an existing Fabric capacity,
  * Bronze / Silver / Gold / Governance lakehouses and the Gold warehouse,
  * the medallion notebooks (including cash-forecast ML) and four data pipelines,
  * empty landing/reference folders in OneLake.

It never uploads data, runs a notebook or pipeline, or creates a schedule.

Usage:
  python scripts/deploy_fabric_medallion.py --capacity-id <fabric-capacity-guid> [--verify-only]
Authentication uses the signed-in Azure CLI account.
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import pathlib
import re
import shutil
import subprocess
import sys
import time

import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from treasury_cleansing import notebook_payload  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
FABRIC_DIR = ROOT / "fabric"
DICTIONARY = ROOT / "data" / "synthetic_treasury" / "Europe" / "csv" / "data_dictionary.csv"
API = "https://api.fabric.microsoft.com/v1"
ONELAKE = "https://onelake.dfs.fabric.microsoft.com"
REGIONS = ["Europe", "MEA", "Asia"]

WORKSPACES = {
    "bronze": ("Treasury-Bronze-PoV", "Raw, append-only landing of regional treasury source packages."),
    "silver": ("Treasury-Silver-PoV", "Typed, validated and conformed treasury data with quarantine."),
    "gold": ("Treasury-Gold-PoV", "Curated treasury data products for agents and reporting."),
    "governance": ("Treasury-Governance-PoV", "Data quality, reconciliation, run audit and orchestration."),
}
LAKEHOUSES = {
    "bronze": ("lh_treasury_bronze", "Bronze raw Delta tables and Files/landing contract."),
    "silver": ("lh_treasury_silver", "Silver conformed Delta tables and quarantine."),
    "gold": ("lh_treasury_gold", "Gold curated data products (Delta, Direct Lake ready)."),
    "governance": ("lh_treasury_governance", "DQ rule results, reconciliation, run audit and group control totals."),
}
WAREHOUSE = ("gold", "wh_treasury_gold", "T-SQL serving layer (treasury.* views) over Gold data products.")
NOTEBOOKS = {
    "nb_bronze_ingest": "bronze",
    "nb_silver_transform": "silver",
    "nb_cash_forecast_ml": "gold",
    "nb_gold_products": "gold",
    "nb_governance_reconciliation": "governance",
}
PIPELINES = {
    "pl_bronze_ingest": "bronze",
    "pl_silver_transform": "silver",
    "pl_gold_publish": "gold",
    "pl_treasury_medallion_orchestrator": "governance",
}
FOLDERS = {
    "bronze": [f"Files/landing/{region}" for region in REGIONS],
    "governance": ["Files/reference/group_wide"],
}
BUSINESS_KEYS = {
    "bank_balances": ["balance_date", "account_id"],
    "fx_rates": ["rate_date", "base_currency", "quote_currency"],
}
# Data-dictionary corrections found while profiling the synthetic data.
TYPE_OVERRIDES = {("treasury_policy", "threshold"): "float"}


def az_token(resource: str) -> str:
    az = shutil.which("az") or shutil.which("az.cmd")
    if not az:
        sys.exit("Azure CLI not found on PATH.")
    out = subprocess.run([az, "account", "get-access-token", "--resource", resource, "--query", "accessToken",
                          "-o", "tsv"], capture_output=True, text=True, check=True)
    return out.stdout.strip()


class Fabric:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {az_token('https://api.fabric.microsoft.com')}"
        self.storage_token = az_token("https://storage.azure.com")

    def _refresh_fabric_token(self) -> None:
        self.session.headers["Authorization"] = f"Bearer {az_token('https://api.fabric.microsoft.com')}"

    def request(self, method: str, path: str, body: dict | None = None, ok=(200, 201, 202)) -> requests.Response:
        url = path if path.startswith("http") else f"{API}{path}"
        for attempt in range(8):
            resp = self.session.request(method, url, json=body, timeout=120)
            if resp.status_code == 401 and "TokenExpired" in resp.text:
                self._refresh_fabric_token()
                continue
            if resp.status_code == 429 or resp.status_code >= 500:
                time.sleep(int(resp.headers.get("Retry-After", 5 * (attempt + 1))))
                continue
            if resp.status_code not in ok:
                raise RuntimeError(f"{method} {url} -> {resp.status_code}: {resp.text[:800]}")
            return resp
        raise RuntimeError(f"{method} {url} kept failing with {resp.status_code}: {resp.text[:400]}")

    def wait(self, resp: requests.Response) -> dict | None:
        """Resolve a long-running operation; return the created item when available."""
        if resp.status_code != 202:
            return resp.json() if resp.content else None
        op_id = resp.headers.get("x-ms-operation-id")
        location = resp.headers.get("Location") or f"{API}/operations/{op_id}"
        for _ in range(120):
            time.sleep(int(resp.headers.get("Retry-After", 3)))
            state = self.request("GET", location).json()
            status = state.get("status")
            if status == "Succeeded":
                try:
                    return self.request("GET", f"{API}/operations/{op_id}/result").json()
                except RuntimeError:
                    return None
            if status in ("Failed", "Undefined"):
                raise RuntimeError(f"Operation {op_id} failed: {json.dumps(state)[:800]}")
        raise TimeoutError(f"Operation {op_id} did not finish in time.")

    def list(self, path: str) -> list[dict]:
        items, url = [], path
        while url:
            data = self.request("GET", url).json()
            items.extend(data.get("value", []))
            token = data.get("continuationToken")
            url = f"{path}{'&' if '?' in path else '?'}continuationToken={token}" if token else None
        return items

    # Workspaces ----------------------------------------------------------------------------------------------------
    def ensure_workspace(self, name: str, description: str, capacity_id: str) -> dict:
        existing = next((w for w in self.list("/workspaces") if w["displayName"] == name), None)
        if existing is None:
            ws = self.request("POST", "/workspaces", {"displayName": name, "description": description,
                                                      "capacityId": capacity_id}).json()
            print(f"  created workspace {name}")
        else:
            ws = existing
            print(f"  found workspace {name}")
        if (ws.get("capacityId") or "").lower() != capacity_id.lower():
            self.request("POST", f"/workspaces/{ws['id']}/assignToCapacity", {"capacityId": capacity_id})
            print(f"  assigned {name} to capacity {capacity_id}")
        return self.request("GET", f"/workspaces/{ws['id']}").json()

    # Items ---------------------------------------------------------------------------------------------------------
    def find_item(self, ws_id: str, item_type: str, name: str) -> dict | None:
        return next((i for i in self.list(f"/workspaces/{ws_id}/items?type={item_type}") if i["displayName"] == name), None)

    def ensure_item(self, ws_id: str, item_type: str, collection: str, name: str, description: str,
                    definition: dict | None = None) -> dict:
        item = self.find_item(ws_id, item_type, name)
        if item is None:
            body = {"displayName": name, "description": description}
            if definition:
                body["definition"] = definition
            item = self.wait(self.request("POST", f"/workspaces/{ws_id}/{collection}", body))
            for _ in range(20):
                item = item or self.find_item(ws_id, item_type, name)
                if item:
                    break
                time.sleep(3)
            print(f"  created {item_type} {name}")
        elif definition:
            self.wait(self.request("POST", f"/workspaces/{ws_id}/items/{item['id']}/updateDefinition", {"definition": definition}))
            print(f"  updated {item_type} {name}")
        else:
            print(f"  found {item_type} {name}")
        return item

    def ensure_directory(self, ws_id: str, lakehouse_id: str, folder: str) -> None:
        url = f"{ONELAKE}/{ws_id}/{lakehouse_id}/{folder}?resource=directory"
        headers = {"Authorization": f"Bearer {self.storage_token}", "x-ms-version": "2023-11-03"}
        for attempt in range(10):
            resp = requests.put(url, headers=headers, timeout=60)
            if resp.status_code in (200, 201) or (resp.status_code == 409 and "PathAlreadyExists" in resp.text):
                print(f"  folder {folder}")
                return
            time.sleep(6 * (attempt + 1))
        raise RuntimeError(f"Could not create {folder}: {resp.status_code} {resp.text[:300]}")


def load_schema() -> dict[str, list[list[str]]]:
    schema: dict[str, list[list[str]]] = {}
    with DICTIONARY.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            dtype = TYPE_OVERRIDES.get((row["table_name"], row["field_name"]), row["data_type"])
            schema.setdefault(row["table_name"], []).append([row["field_name"], dtype])
    return schema


def to_ipynb(source: str, lakehouse: dict, ws_id: str) -> str:
    chunks, current, header = [], [], []
    seen_cell = False
    for line in source.splitlines():
        if line.startswith("# %%"):
            if current:
                chunks.append(current)
            current, seen_cell = [line], True
        elif seen_cell:
            current.append(line)
        else:
            header.append(line)
    if current:
        chunks.append(current)

    cells = []
    if any(h.strip() for h in header):
        cells.append({"cell_type": "markdown", "metadata": {},
                      "source": [h.lstrip("# ").rstrip() + "  \n" for h in header if h.strip()]})
    for chunk in chunks:
        marker, body = chunk[0], chunk[1:]
        while body and not body[-1].strip():
            body.pop()
        meta = {"tags": ["parameters"]} if "[parameters]" in marker else {}
        title = marker.replace("# %%", "").replace("[parameters]", "").strip()
        lines = ([f"# {title}"] if title else []) + body
        cells.append({"cell_type": "code", "metadata": meta, "outputs": [], "execution_count": None,
                      "source": [l + "\n" for l in lines[:-1]] + lines[-1:]})

    nb = {
        "nbformat": 4, "nbformat_minor": 5, "cells": cells,
        "metadata": {
            "kernel_info": {"name": "synapse_pyspark"},
            "kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"},
            "language_info": {"name": "python"},
            "dependencies": {"lakehouse": {
                "default_lakehouse": lakehouse["id"], "default_lakehouse_name": lakehouse["displayName"],
                "default_lakehouse_workspace_id": ws_id,
                "known_lakehouses": [{"id": lakehouse["id"]}]}},
        },
    }
    return json.dumps(nb, indent=1)


def lei_register_rows() -> list[dict]:
    path = ROOT / "data" / "synthetic_treasury" / "Compliance_Evidence" / "csv" / "lei_register.csv"
    keep = ("party_id", "party_type", "legal_name", "country", "lei", "lei_status", "next_renewal_date",
            "derivatives_regime", "emir_counterparty_class")
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return [{k: row[k] for k in keep} for row in csv.DictReader(handle)]


def funding_reference() -> dict:
    """Jurisdiction cash-transfer risk and arm's-length bands by borrower risk tier, embedded into the Gold notebook."""
    base = ROOT / "data" / "synthetic_treasury"
    with open(base / "Regulatory_Classification" / "csv" / "jurisdiction_register.csv", encoding="utf-8-sig",
              newline="") as handle:
        jurisdictions = [{"country": r["country"], "cross_border_risk": r["cross_border_risk"]}
                         for r in csv.DictReader(handle)]
    with open(base / "Compliance_Evidence" / "csv" / "funding_tp_evidence.csv", encoding="utf-8-sig",
              newline="") as handle:
        tiers: dict[str, dict] = {}
        for r in csv.DictReader(handle):
            tiers.setdefault(r["borrower_risk_tier"], {
                "risk_tier": r["borrower_risk_tier"], "method": r["tp_method"],
                "benchmark_rate_pct": float(r["benchmark_rate_pct"]), "arm_length_low_pct": float(r["arm_length_low_pct"]),
                "arm_length_high_pct": float(r["arm_length_high_pct"]), "basis": "Documented benchmark"})
    medium = tiers["Medium"]
    tiers.setdefault("High", {  # no documented High-tier benchmark: Medium plus 50bp, flagged for TP review
        "risk_tier": "High", "method": medium["method"],
        "benchmark_rate_pct": round(medium["benchmark_rate_pct"] + 0.005, 4),
        "arm_length_low_pct": round(medium["arm_length_low_pct"] + 0.005, 4),
        "arm_length_high_pct": round(medium["arm_length_high_pct"] + 0.005, 4),
        "basis": "Extrapolated (Medium + 50bp); Tax to confirm"})
    def rows(name: str) -> list[dict]:
        with open(base / "Compliance_Evidence" / "csv" / f"{name}.csv", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    facilities = [{"facility_id": r["facility_id"], "borrower_entity_id": r["borrower_entity_id"],
                   "limit_sek": float(r["limit_sek"]), "drawn_sek": float(r["drawn_sek"]), "currency": r["currency"],
                   "status": r["status"], "expiry_date": r["expiry_date"], "approved_by": r["approved_by"],
                   "board_resolution_ref": r["board_resolution_ref"]} for r in rows("intercompany_facilities")]
    financials = [{"entity_id": r["entity_id"], "as_of_date": r["as_of_date"],
                   **{k: float(r[k]) for k in ("share_capital_sek", "equity_sek", "interest_bearing_debt_sek",
                                               "ebitda_sek", "net_interest_expense_sek")}}
                  for r in rows("entity_financials")]
    return {"jurisdictions": jurisdictions, "tp_benchmarks": list(tiers.values()), "facilities": facilities,
            "financials": financials}


def b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def render(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace(key, value)
    leftover = sorted(set(re.findall(r"__[A-Z][A-Z_]+__", text)))
    if leftover:
        raise ValueError(f"Unresolved placeholders: {leftover}")
    return text


def verify(fabric: Fabric, manifest: dict, capacity_id: str) -> bool:
    ok = True
    print("\nVerification")
    for layer, ws in manifest["workspaces"].items():
        live = fabric.request("GET", f"/workspaces/{ws['id']}").json()
        cap_ok = (live.get("capacityId") or "").lower() == capacity_id.lower()
        ok &= cap_ok
        print(f"  [{'OK' if cap_ok else 'FAIL'}] {ws['name']} capacity={live.get('capacityId')}")
    for kind in ("lakehouses", "warehouses", "notebooks", "pipelines"):
        for name, item in manifest[kind].items():
            live = fabric.find_item(item["workspaceId"], item["type"], name)
            ok &= live is not None
            print(f"  [{'OK' if live else 'FAIL'}] {item['type']} {name}")
    for name, item in manifest["pipelines"].items():
        runs = fabric.list(f"/workspaces/{item['workspaceId']}/items/{item['id']}/jobs/instances")
        schedules = fabric.list(f"/workspaces/{item['workspaceId']}/items/{item['id']}/jobs/Pipeline/schedules")
        clean = not runs and not schedules
        ok &= clean
        print(f"  [{'OK' if clean else 'WARN'}] {name}: runs={len(runs)} schedules={len(schedules)}")
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--capacity-id", required=True, help="Fabric capacity GUID (not the ARM resource ID).")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()

    fabric = Fabric()
    manifest_path = FABRIC_DIR / "deployment-manifest.json"
    if args.verify_only:
        sys.exit(0 if verify(fabric, json.loads(manifest_path.read_text(encoding="utf-8")), args.capacity_id) else 1)

    capacity = next((c for c in fabric.list("/capacities") if c["id"].lower() == args.capacity_id.lower()), None)
    if not capacity:
        sys.exit(f"Capacity {args.capacity_id} is not visible to the signed-in account.")
    if capacity.get("state") != "Active":
        sys.exit(f"Capacity {capacity['displayName']} is {capacity.get('state')}; resume it before deploying.")
    print(f"Capacity: {capacity['displayName']} ({capacity['sku']}, {capacity['region']})")

    manifest: dict = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    manifest.update({
        "capacity": {"id": capacity["id"], "name": capacity["displayName"], "sku": capacity["sku"],
                     "region": capacity["region"]},
        "workspaces": {},
        "lakehouses": {},
        "warehouses": {},
        "notebooks": {},
        "pipelines": {},
    })

    print("\nWorkspaces")
    ws = {}
    for layer, (name, desc) in WORKSPACES.items():
        ws[layer] = fabric.ensure_workspace(name, desc, capacity["id"])
        manifest["workspaces"][layer] = {"name": name, "id": ws[layer]["id"], "capacityId": ws[layer].get("capacityId")}

    print("\nLakehouses and warehouse")
    lh = {}
    for layer, (name, desc) in LAKEHOUSES.items():
        lh[layer] = fabric.ensure_item(ws[layer]["id"], "Lakehouse", "lakehouses", name, desc)
        manifest["lakehouses"][name] = {"id": lh[layer]["id"], "workspaceId": ws[layer]["id"], "type": "Lakehouse"}
    wh_layer, wh_name, wh_desc = WAREHOUSE
    wh = fabric.ensure_item(ws[wh_layer]["id"], "Warehouse", "warehouses", wh_name, wh_desc)
    manifest["warehouses"][wh_name] = {"id": wh["id"], "workspaceId": ws[wh_layer]["id"], "type": "Warehouse"}

    print("\nOneLake folders (empty)")
    for layer, folders in FOLDERS.items():
        for folder in folders:
            fabric.ensure_directory(ws[layer]["id"], lh[layer]["id"], folder)

    schema = load_schema()
    values = {
        "__TABLES_JSON__": json.dumps(sorted(schema)),
        "__SCHEMA_JSON__": json.dumps(schema),
        "__KEYS_JSON__": json.dumps(BUSINESS_KEYS),
        "__RULES_JSON__": json.dumps(notebook_payload({t: [tuple(f) for f in fs] for t, fs in schema.items()})),
        **{f"__{layer.upper()}_WORKSPACE_ID__": ws[layer]["id"] for layer in ws},
        **{f"__{layer.upper()}_LAKEHOUSE_ID__": lh[layer]["id"] for layer in lh},
        "__LEI_REGISTER_JSON__": json.dumps(lei_register_rows()),
        "__FUNDING_REFERENCE_JSON__": json.dumps(funding_reference()),
    }

    print("\nNotebooks")
    nb_ids = {}
    for name, layer in NOTEBOOKS.items():
        source = render((FABRIC_DIR / "notebooks" / f"{name}.py").read_text(encoding="utf-8"), values)
        definition = {"format": "ipynb", "parts": [{"path": "notebook-content.ipynb",
                                                    "payload": b64(to_ipynb(source, lh[layer], ws[layer]["id"])),
                                                    "payloadType": "InlineBase64"}]}
        item = fabric.ensure_item(ws[layer]["id"], "Notebook", "notebooks", name,
                                  f"Treasury medallion {layer} notebook.", definition)
        nb_ids[name] = item["id"]
        manifest["notebooks"][name] = {"id": item["id"], "workspaceId": ws[layer]["id"], "type": "Notebook"}

    values.update({
        "__NB_BRONZE_INGEST_ID__": nb_ids["nb_bronze_ingest"],
        "__NB_SILVER_TRANSFORM_ID__": nb_ids["nb_silver_transform"],
        "__NB_CASH_FORECAST_ML_ID__": nb_ids["nb_cash_forecast_ml"],
        "__NB_GOLD_PRODUCTS_ID__": nb_ids["nb_gold_products"],
        "__NB_GOVERNANCE_RECON_ID__": nb_ids["nb_governance_reconciliation"],
    })

    print("\nPipelines (no schedules, not run)")
    for name, layer in PIPELINES.items():
        template = render((FABRIC_DIR / "pipelines" / f"{name}.json").read_text(encoding="utf-8"), values)
        description = json.loads(template)["properties"].get("description", "")
        definition = {"parts": [{"path": "pipeline-content.json", "payload": b64(template), "payloadType": "InlineBase64"}]}
        item = fabric.ensure_item(ws[layer]["id"], "DataPipeline", "dataPipelines", name, description[:250], definition)
        manifest["pipelines"][name] = {"id": item["id"], "workspaceId": ws[layer]["id"], "type": "DataPipeline"}

    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote {manifest_path.relative_to(ROOT)}")
    sys.exit(0 if verify(fabric, manifest, capacity["id"]) else 1)


if __name__ == "__main__":
    main()
