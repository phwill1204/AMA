"""Deploy the treasury Direct Lake semantic model and Power BI report in Treasury-Gold-PoV.

  sm_treasury_gold              Direct Lake (on the lh_treasury_gold SQL endpoint) over the Gold data products,
                                with relationships to dim_entity / dim_bank and governed measures.
  rpt_treasury_control_tower    Four pages: Liquidity, FX & counterparty, Controls, Forecast accuracy.

Columns are read from the live SQL endpoint, so the model follows the Gold schema. Idempotent: existing items get
their definitions updated. The model is refreshed (Direct Lake framing) and each measure is checked with a DAX
query. Item IDs are written to fabric/deployment-manifest.json.

Usage:
  python scripts/deploy_fabric_semantic_layer.py [--verify-only]
"""
from __future__ import annotations

import argparse
import json
import time
import uuid
from pathlib import Path

import mssql_python
import requests

from deploy_fabric_medallion import Fabric, az_token, b64

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "fabric" / "deployment-manifest.json"
PBI = "https://api.powerbi.com/v1.0/myorg"
MODEL_NAME = "sm_treasury_gold"
REPORT_NAME = "rpt_treasury_control_tower"
TECH_COLUMNS = {"gold_run_id", "source_silver_run_id", "published_at_utc"}
TYPE_MAP = {"varchar": "string", "char": "string", "date": "dateTime", "datetime2": "dateTime",
            "int": "int64", "bigint": "int64", "smallint": "int64", "bit": "boolean",
            "decimal": "double", "float": "double", "real": "double"}

RELATIONSHIPS = [
    ("fact_liquidity_daily", "entity_id", "dim_entity", "entity_id"),
    ("liquidity_position_entity", "entity_id", "dim_entity", "entity_id"),
    ("fact_cash_forecast_13_week", "entity_id", "dim_entity", "entity_id"),
    ("fact_cash_forecast_accuracy", "entity_id", "dim_entity", "entity_id"),
    ("fx_hedge_coverage", "entity_id", "dim_entity", "entity_id"),
    ("covenant_headroom", "entity_id", "dim_entity", "entity_id"),
    ("covenant_headroom", "bank_id", "dim_bank", "bank_id"),
    ("bank_fee_exceptions", "entity_id", "dim_entity", "entity_id"),
    ("bank_fee_exceptions", "bank_id", "dim_bank", "bank_id"),
    ("guarantee_expiry", "entity_id", "dim_entity", "entity_id"),
    ("guarantee_expiry", "issuing_bank_id", "dim_bank", "bank_id"),
    ("counterparty_exposure", "bank_id", "dim_bank", "bank_id"),
]

SEK, PCT, INT = "#,0", "0.0%", "#,0"
MEASURES = {
    "liquidity_position_entity": [
        ("Group cash SEK", "SUM(liquidity_position_entity[cash_sek])", SEK),
        ("Projected cash SEK", "SUM(liquidity_position_entity[projected_cash_sek])", SEK),
        ("Headroom to buffer SEK", "SUM(liquidity_position_entity[headroom_to_buffer_sek])", SEK),
        ("Entities in shortfall", 'CALCULATE(COUNTROWS(liquidity_position_entity), liquidity_position_entity[liquidity_status] = "Shortfall") + 0', INT),
        ("Entities on watch", 'CALCULATE(COUNTROWS(liquidity_position_entity), liquidity_position_entity[liquidity_status] = "Watch") + 0', INT),
        ("Stale bank accounts", "SUM(liquidity_position_entity[stale_accounts]) + 0", INT),
    ],
    "fact_liquidity_daily": [
        ("Closing balance SEK", "CALCULATE(SUM(fact_liquidity_daily[closing_balance_sek]), LASTDATE(fact_liquidity_daily[balance_date]))", SEK),
    ],
    "fact_cash_forecast_13_week": [
        ("Forecast cash flow SEK", "SUM(fact_cash_forecast_13_week[forecast_amount_sek])", SEK),
        ("Forecast lower SEK", "SUM(fact_cash_forecast_13_week[forecast_lower_sek])", SEK),
        ("Forecast upper SEK", "SUM(fact_cash_forecast_13_week[forecast_upper_sek])", SEK),
        ("Forecast confidence", "AVERAGE(fact_cash_forecast_13_week[confidence])", PCT),
    ],
    "fx_hedge_coverage": [
        ("Gross exposure SEK", "SUM(fx_hedge_coverage[gross_exposure_sek])", SEK),
        ("Hedged SEK", "SUM(fx_hedge_coverage[hedged_sek])", SEK),
        ("Hedge ratio", "DIVIDE([Hedged SEK], [Gross exposure SEK])", PCT),
        ("Exposures under-hedged", 'CALCULATE(COUNTROWS(fx_hedge_coverage), fx_hedge_coverage[policy_status] = "Under-hedged") + 0', INT),
    ],
    "counterparty_exposure": [
        ("Counterparty exposure SEK", "SUM(counterparty_exposure[total_exposure_sek])", SEK),
        ("Counterparty limit SEK", "SUM(counterparty_exposure[limit_sek])", SEK),
        ("Limit utilisation", "IF(COUNTROWS(FILTER(counterparty_exposure, counterparty_exposure[limit_sek] <= 0)) = 0, DIVIDE([Counterparty exposure SEK], [Counterparty limit SEK]))", PCT),
        ("Banks needing review", 'CALCULATE(COUNTROWS(counterparty_exposure), counterparty_exposure[limit_status] <> "Within limit") + 0', INT),
    ],
    "covenant_headroom": [
        ("Covenant breaches", 'CALCULATE(COUNTROWS(covenant_headroom), covenant_headroom[derived_status] = "Breach") + 0', INT),
        ("Covenants on early warning", 'CALCULATE(COUNTROWS(covenant_headroom), covenant_headroom[derived_status] = "Early warning") + 0', INT),
    ],
    "guarantee_expiry": [
        ("Guarantees to renew now", 'CALCULATE(COUNTROWS(guarantee_expiry), guarantee_expiry[expiry_bucket] = "Renew now") + 0', INT),
        ("Guarantee amount SEK", "SUM(guarantee_expiry[amount_sek])", SEK),
    ],
    "bank_fee_exceptions": [
        ("Open fee exceptions", 'CALCULATE(COUNTROWS(bank_fee_exceptions), bank_fee_exceptions[review_status] = "Open") + 0', INT),
    ],
    "emir_submission_status": [
        ("EMIR reports", "COUNTROWS(emir_submission_status) + 0", INT),
        ("EMIR reports not submitted", 'CALCULATE(COUNTROWS(emir_submission_status), emir_submission_status[submission_state] <> "Submitted") + 0', INT),
    ],
    "agg_forecast_model_accuracy": [
        ("Average WAPE", "AVERAGE(agg_forecast_model_accuracy[wape])", PCT),
        ("Average MAPE", "AVERAGE(agg_forecast_model_accuracy[mape])", PCT),
        ("Average bias", "AVERAGE(agg_forecast_model_accuracy[bias])", PCT),
    ],
}


# Semantic model -----------------------------------------------------------------------------------------------------
def read_gold_schema(server: str) -> dict[str, list[tuple[str, str]]]:
    conn = mssql_python.connect(
        f"Server={server},1433;Database=lh_treasury_gold;Authentication=ActiveDirectoryDefault;Encrypt=yes")
    cur = conn.cursor()
    cur.execute("SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS "
                "WHERE TABLE_SCHEMA = 'dbo' ORDER BY TABLE_NAME, ORDINAL_POSITION")
    schema: dict[str, list[tuple[str, str]]] = {}
    for table, column, data_type in cur.fetchall():
        schema.setdefault(table, []).append((column, TYPE_MAP[data_type]))
    conn.close()
    return schema


def build_model(schema: dict, server: str, endpoint_id: str) -> dict:
    keys = {(t, c) for _, _, t, c in RELATIONSHIPS}
    tables = []
    for table, columns in schema.items():
        cols = []
        for name, data_type in columns:
            col = {"name": name, "dataType": data_type, "sourceColumn": name, "summarizeBy": "none",
                   "lineageTag": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{table}.{name}"))}
            if name in TECH_COLUMNS:
                col["isHidden"] = True
            if (table, name) in keys:
                col["isKey"] = True
            if data_type == "dateTime":
                col["formatString"] = "yyyy-mm-dd"
            cols.append(col)
        tables.append({
            "name": table,
            "lineageTag": str(uuid.uuid5(uuid.NAMESPACE_URL, table)),
            "columns": cols,
            "measures": [{"name": n, "expression": e, "formatString": f,
                          "lineageTag": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{table}[{n}]"))}
                         for n, e, f in MEASURES.get(table, [])],
            "partitions": [{"name": table, "mode": "directLake",
                            "source": {"type": "entity", "entityName": table, "schemaName": "dbo",
                                       "expressionSource": "DatabaseQuery"}}],
        })
    relationships = [{"name": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{ft}.{fc}->{tt}.{tc}")),
                      "fromTable": ft, "fromColumn": fc, "toTable": tt, "toColumn": tc}
                     for ft, fc, tt, tc in RELATIONSHIPS]
    return {
        "compatibilityLevel": 1604,
        "model": {
            "culture": "en-US",
            "sourceQueryCulture": "en-US",
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "discourageImplicitMeasures": True,
            "expressions": [{"name": "DatabaseQuery", "kind": "m", "expression": [
                "let", f'    database = Sql.Database("{server}", "{endpoint_id}")', "in", "    database"]}],
            "tables": tables,
            "relationships": relationships,
            "annotations": [{"name": "TreasuryPoV", "value": "Direct Lake over lh_treasury_gold; see fabric/README.md"}],
        },
    }


# Report -------------------------------------------------------------------------------------------------------------
def _field(table: str, name: str, measure: bool) -> dict:
    kind = "Measure" if measure else "Column"
    return {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def _projection(table: str, name: str, measure: bool) -> dict:
    return {"field": _field(table, name, measure), "queryRef": f"{table}.{name}", "nativeQueryRef": name}


def _visual(page: str, idx: int, visual_type: str, pos: tuple, title: str, roles: dict) -> tuple[str, dict]:
    name = uuid.uuid5(uuid.NAMESPACE_URL, f"{page}/{idx}").hex[:20]
    query = {role: {"projections": [_projection(*f) for f in fields]} for role, fields in roles.items()}
    x, y, w, h = pos
    return name, {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.0.0/schema.json",
        "name": name,
        "position": {"x": x, "y": y, "z": idx * 1000, "width": w, "height": h, "tabOrder": idx * 1000},
        "visual": {
            "visualType": visual_type,
            "query": {"queryState": query},
            "visualContainerObjects": {"title": [{"properties": {
                "show": {"expr": {"Literal": {"Value": "true"}}},
                "text": {"expr": {"Literal": {"Value": f"'{title}'"}}}}}]},
            "drillFilterOtherVisuals": True,
        },
    }


def _cards(page: str, measures: list[tuple[str, str]]) -> list:
    width = (1240 - 20 * (len(measures) - 1)) / len(measures)
    return [(page, i, "card", (20 + i * (width + 20), 20, width, 110), m, {"Values": [(t, m, True)]})
            for i, (t, m) in enumerate(measures)]


def report_pages() -> dict[str, tuple[str, list]]:
    M, C = True, False
    pages = {}
    p = "liquidity"
    pages[p] = ("Liquidity", _cards(p, [
        ("liquidity_position_entity", "Group cash SEK"), ("liquidity_position_entity", "Projected cash SEK"),
        ("liquidity_position_entity", "Entities in shortfall"), ("liquidity_position_entity", "Entities on watch"),
        ("liquidity_position_entity", "Stale bank accounts")]) + [
        (p, 10, "clusteredBarChart", (20, 150, 400, 260), "Projected cash by region",
         {"Category": [("dim_entity", "region", C)], "Y": [("liquidity_position_entity", "Projected cash SEK", M)]}),
        (p, 11, "lineChart", (440, 150, 820, 260), "Daily closing balance (SEK)",
         {"Category": [("fact_liquidity_daily", "balance_date", C)], "Y": [("fact_liquidity_daily", "Closing balance SEK", M)]}),
        (p, 12, "tableEx", (20, 430, 1240, 270), "Entity liquidity position (13-week horizon)",
         {"Values": [("liquidity_position_entity", c, C) for c in (
             "entity_id", "legal_name", "region", "cash_sek", "ar_expected_sek", "ap_due_sek", "projected_cash_sek",
             "minimum_buffer_sek", "headroom_to_buffer_sek", "liquidity_status", "data_confidence")]}),
    ])
    p = "fx_counterparty"
    pages[p] = ("FX & counterparty", _cards(p, [
        ("fx_hedge_coverage", "Hedge ratio"), ("fx_hedge_coverage", "Exposures under-hedged"),
        ("counterparty_exposure", "Limit utilisation"), ("counterparty_exposure", "Banks needing review")]) + [
        (p, 10, "clusteredBarChart", (20, 150, 400, 260), "Hedge ratio by currency",
         {"Category": [("fx_hedge_coverage", "currency", C)], "Y": [("fx_hedge_coverage", "Hedge ratio", M)]}),
        (p, 11, "clusteredBarChart", (440, 150, 820, 260), "Counterparty limit utilisation by bank",
         {"Category": [("counterparty_exposure", "bank_name", C)], "Y": [("counterparty_exposure", "Limit utilisation", M)]}),
        (p, 12, "tableEx", (20, 430, 1240, 270), "FX hedge coverage against POL-FX-001/002",
         {"Values": [("fx_hedge_coverage", c, C) for c in (
             "entity_id", "currency", "direction", "gross_exposure_sek", "hedged_sek", "pending_hedge_sek",
             "hedge_ratio", "policy_min", "policy_max", "policy_status", "next_maturity")]}),
    ])
    p = "controls"
    pages[p] = ("Controls", _cards(p, [
        ("covenant_headroom", "Covenant breaches"), ("covenant_headroom", "Covenants on early warning"),
        ("guarantee_expiry", "Guarantees to renew now"), ("bank_fee_exceptions", "Open fee exceptions"),
        ("emir_submission_status", "EMIR reports not submitted")]) + [
        (p, 10, "tableEx", (20, 150, 620, 270), "Covenant headroom",
         {"Values": [("covenant_headroom", c, C) for c in (
             "covenant_id", "entity_id", "bank_id", "covenant_type", "threshold", "actual", "headroom_pct",
             "derived_status", "next_test_date")]}),
        (p, 11, "tableEx", (660, 150, 600, 270), "Bank fee exceptions",
         {"Values": [("bank_fee_exceptions", c, C) for c in (
             "fee_id", "entity_id", "bank_id", "fee_type", "currency", "expected_fee", "charged_fee",
             "variance_pct", "review_status")]}),
        (p, 12, "tableEx", (20, 440, 1240, 260), "Guarantee expiry",
         {"Values": [("guarantee_expiry", c, C) for c in (
             "guarantee_id", "entity_id", "issuing_bank_id", "beneficiary", "guarantee_type", "amount_sek",
             "expiry_date", "days_to_expiry", "expiry_bucket", "renewal_instruction")]}),
    ])
    p = "forecast"
    pages[p] = ("Cash forecast", _cards(p, [
        ("fact_cash_forecast_13_week", "Forecast confidence"),
        ("agg_forecast_model_accuracy", "Average WAPE"), ("agg_forecast_model_accuracy", "Average MAPE"),
        ("agg_forecast_model_accuracy", "Average bias")]) + [
        (p, 10, "lineChart", (20, 150, 1240, 240), "13-week forecast cash flow (SEK)",
         {"Category": [("fact_cash_forecast_13_week", "week_start", C)],
          "Y": [("fact_cash_forecast_13_week", "Forecast lower SEK", M),
                ("fact_cash_forecast_13_week", "Forecast cash flow SEK", M),
                ("fact_cash_forecast_13_week", "Forecast upper SEK", M)]}),
        (p, 11, "clusteredColumnChart", (20, 410, 1240, 170), "WAPE by category: legacy spreadsheet vs Fabric ML",
         {"Category": [("agg_forecast_model_accuracy", "category", C)],
          "Series": [("agg_forecast_model_accuracy", "model_version", C)],
          "Y": [("agg_forecast_model_accuracy", "Average WAPE", M)]}),
        (p, 12, "tableEx", (20, 600, 1240, 100), "Forecast model accuracy",
         {"Values": [("agg_forecast_model_accuracy", c, C) for c in (
             "model_version", "category", "observations", "wape", "mape", "bias")]}),
    ])
    return pages


def build_report(model_id: str) -> list[dict]:
    pages = report_pages()
    parts = {
        "definition.pbir": {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
            "version": "4.0",
            "datasetReference": {"byConnection": {"connectionString": f"semanticmodelid={model_id}"}},
        },
        "definition/version.json": {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
            "version": "2.0.0",
        },
        "definition/report.json": {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.1.0/schema.json",
            "themeCollection": {"baseTheme": {"name": "CY24SU10", "reportVersionAtImport": {
                "visual": "2.5.0", "report": "3.1.0", "page": "2.3.0"}, "type": "SharedResources"}},
            "resourcePackages": [{"name": "SharedResources", "type": "SharedResources", "items": [
                {"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]}],
            "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True},
        },
        "definition/pages/pages.json": {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json",
            "pageOrder": list(pages), "activePageName": next(iter(pages)),
        },
    }
    for page_id, (display, visuals) in pages.items():
        parts[f"definition/pages/{page_id}/page.json"] = {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.0.0/schema.json",
            "name": page_id, "displayName": display, "displayOption": "FitToPage", "height": 720, "width": 1280,
        }
        for spec in visuals:
            name, visual = _visual(*spec)
            parts[f"definition/pages/{page_id}/visuals/{name}/visual.json"] = visual
    return [{"path": path, "payload": b64(json.dumps(body, indent=2)), "payloadType": "InlineBase64"}
            for path, body in parts.items()]


# Refresh and checks -------------------------------------------------------------------------------------------------
def pbi_session() -> requests.Session:
    session = requests.Session()
    session.headers["Authorization"] = "Bearer " + az_token("https://analysis.windows.net/powerbi/api")
    return session


def refresh_model(ws_id: str, model_id: str) -> None:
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
            print(f"  refreshed {MODEL_NAME} (Direct Lake framing) at {latest['endTime']}")
            return
    raise TimeoutError("Semantic model refresh did not finish in time.")


def check_measures(ws_id: str, model_id: str) -> None:
    columns = ", ".join(f'"{n}", [{n}]' for ms in MEASURES.values() for n, _, _ in ms)
    resp = pbi_session().post(f"{PBI}/groups/{ws_id}/datasets/{model_id}/executeQueries", timeout=120,
                              json={"queries": [{"query": f"EVALUATE ROW({columns})"}],
                                    "serializerSettings": {"includeNulls": True}})
    if resp.status_code != 200:
        raise RuntimeError(f"DAX check failed: {resp.status_code} {resp.text[:800]}")
    row = resp.json()["results"][0]["tables"][0]["rows"][0]
    width = max(len(k) for k in row)
    for key, value in row.items():
        label = key.strip("[]")
        shown = f"{value:,.4f}" if isinstance(value, float) and abs(value) < 10 else (
            f"{value:,.0f}" if isinstance(value, (int, float)) else value)
        print(f"  {label:{width}} {shown}")
    missing = [k for k, v in row.items() if v is None]
    if missing:
        raise SystemExit(f"Measures returned blank: {missing}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verify-only", action="store_true", help="Refresh and check measures only.")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    gold = manifest["workspaces"]["gold"]["id"]
    lakehouse_id = manifest["lakehouses"]["lh_treasury_gold"]["id"]
    fabric = Fabric()
    endpoint = fabric.request("GET", f"/workspaces/{gold}/lakehouses/{lakehouse_id}").json()[
        "properties"]["sqlEndpointProperties"]
    server, endpoint_id = endpoint["connectionString"], endpoint["id"]

    if args.verify_only:
        model = fabric.find_item(gold, "SemanticModel", MODEL_NAME)
    else:
        schema = read_gold_schema(server)
        print(f"Read {len(schema)} Gold tables from the SQL endpoint.")
        model_bim = build_model(schema, server, endpoint_id)
        model_def = {"format": "TMSL", "parts": [
            {"path": "model.bim", "payload": b64(json.dumps(model_bim, indent=2)), "payloadType": "InlineBase64"},
            {"path": "definition.pbism", "payload": b64(json.dumps({"version": "4.0", "settings": {}})),
             "payloadType": "InlineBase64"}]}
        model = fabric.ensure_item(gold, "SemanticModel", "semanticModels", MODEL_NAME,
                                   "Direct Lake treasury model over lh_treasury_gold (PoV).", model_def)
        report = fabric.ensure_item(gold, "Report", "reports", REPORT_NAME,
                                    "Treasury control tower: liquidity, FX/counterparty, controls, forecast accuracy.",
                                    {"parts": build_report(model["id"])})
        manifest.setdefault("semanticModels", {})[MODEL_NAME] = {"id": model["id"], "workspaceId": gold,
                                                                 "type": "SemanticModel", "mode": "DirectLake"}
        manifest.setdefault("reports", {})[REPORT_NAME] = {"id": report["id"], "workspaceId": gold, "type": "Report",
                                                           "semanticModel": MODEL_NAME}
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"  report: https://app.fabric.microsoft.com/groups/{gold}/reports/{report['id']}")

    refresh_model(gold, model["id"])
    check_measures(gold, model["id"])
    print("Semantic model and report are deployed and the measures return values.")


if __name__ == "__main__":
    main()
