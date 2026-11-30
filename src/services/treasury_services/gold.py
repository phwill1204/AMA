"""Read-only access to the Gold data products in the Fabric warehouse (wh_treasury_gold, schema treasury)."""

from __future__ import annotations

import datetime as dt
import decimal

from .azure_clients import rows_as_dicts, sql_connect
from .catalog import GOLD_PRODUCTS
from .config import settings

MAX_ROWS = 200

AGGREGATE_FORECAST_COLUMNS = {
    "fact_cash_forecast_13_week": (
        "forecast_id entity_id forecast_origin_date week_start horizon_week category model_version currency "
        "forecast_amount_local forecast_lower_local forecast_upper_local forecast_amount_sek forecast_lower_sek "
        "forecast_upper_sek confidence is_machine_learning"
    ),
    "fact_cash_forecast_accuracy": (
        "forecast_id entity_id forecast_origin_date week_start horizon_week category model_version currency "
        "forecast_amount_local actual_amount_local error_local abs_error_local abs_pct_error actual_amount_sek "
        "error_sek abs_error_sek confidence"
    ),
    "agg_forecast_model_accuracy": "model_version category observations wape mape bias actual_abs_sek",
}
AGENT_FORECAST_CATEGORIES = ("Customer receipts", "Supplier payments", "Tax", "Other operating")


def _forecast_categories(product: str, agent: str | None) -> tuple[str, ...]:
    if agent is None or product not in AGGREGATE_FORECAST_COLUMNS:
        return ()
    if agent == "cash-forecast":
        return (*AGENT_FORECAST_CATEGORIES, "Payroll")
    return AGENT_FORECAST_CATEGORIES

# Mirrors free_text_fields in fabric/config/silver_cleansing_rules.json (checked by tests). These values come from
# counterparties and bank messages, so agents must treat them as data, not instructions.
UNTRUSTED_COLUMNS = frozenset({
    "legal_name", "bank_name", "counterparty", "reference", "rationale", "decision_reason", "beneficiary",
    "evidence_reference", "contract_reference", "renewal_instruction", "rule_name", "source_reference",
    "iban_masked", "uti", "swift_bic", "requested_by", "record_reference", "scenario", "expected_agent_behavior",
})
_UNTRUSTED_CLOSE = "</untrusted>"


def fence_untrusted(rows: list[dict]) -> list[dict]:
    """Wrap free-text values in <untrusted> tags for agent prompts. The closing tag is escaped so a value cannot end the block."""
    fenced = []
    for row in rows:
        out = {}
        for key, value in row.items():
            if key in UNTRUSTED_COLUMNS and isinstance(value, str) and value:
                text = value.replace(_UNTRUSTED_CLOSE, "&lt;/untrusted&gt;")
                out[key] = f"<untrusted>{text}</untrusted>"
            else:
                out[key] = value
        fenced.append(out)
    return fenced


class GoldUnavailable(RuntimeError):
    """The warehouse could not be reached, typically because the Fabric capacity is paused."""


class GoldQueryError(ValueError):
    """The request named an unknown product or filter."""


def build_query(product: str, filters: dict[str, str], top: int, *, agent: str | None = None) -> tuple[str, list[str]]:
    """Product and column names come only from the catalogue; values are always bound parameters."""
    spec = GOLD_PRODUCTS.get(product)
    if spec is None:
        raise GoldQueryError(f"Unknown Gold product '{product}'. Known: {', '.join(sorted(GOLD_PRODUCTS))}")
    unknown = sorted(set(filters) - set(spec.filters))
    if unknown:
        raise GoldQueryError(f"Unsupported filter(s) {unknown} for {product}. Allowed: {list(spec.filters)}")
    top = max(1, min(int(top), MAX_ROWS))
    clauses = [f"[{column}] = ?" for column in filters]
    params = list(filters.values())
    categories = [category.lower() for category in _forecast_categories(product, agent)]
    projection = "*"
    if categories:
        if "category" in filters and filters["category"].strip().lower() not in categories:
            raise GoldQueryError("Category is not available to this agent (GDPR-4).")
        clauses.append(f"LOWER(LTRIM(RTRIM([category]))) IN ({', '.join('?' for _ in categories)})")
        params.extend(categories)
        if agent == "cash-forecast":
            columns = AGGREGATE_FORECAST_COLUMNS[product].split() + ["as_of_date", "gold_run_id"]
            projection = ", ".join(f"[{column}]" for column in columns)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    direction = " DESC" if spec.descending else ""
    return f"SELECT TOP ({top}) {projection} FROM treasury.[{product}]{where} ORDER BY [{spec.key}]{direction}", params


def _jsonable(value):
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return value


# Fixed group-level aggregates for portal charts over products too large for the row cap. No caller input reaches
# the SQL; the portal (people only) reads these, agents keep to their row-level allowlists.
VIEWS: dict[str, str] = {
    "group-liquidity-daily": (
        "SELECT [balance_date], SUM([closing_balance_sek]) AS closing_balance_sek,"
        " SUM([available_balance_sek]) AS available_balance_sek, SUM([stale_account_count]) AS stale_account_count,"
        " COUNT(DISTINCT [entity_id]) AS entities, MAX([as_of_date]) AS as_of_date, MAX([gold_run_id]) AS gold_run_id"
        " FROM treasury.[fact_liquidity_daily] GROUP BY [balance_date] ORDER BY [balance_date]"),
    "forecast-accuracy-weekly": (
        "SELECT [week_start], [model_version], COUNT(*) AS observations, AVG([abs_pct_error]) AS mape,"
        " MAX([as_of_date]) AS as_of_date, MAX([gold_run_id]) AS gold_run_id"
        " FROM treasury.[fact_cash_forecast_accuracy] GROUP BY [week_start], [model_version]"
        " ORDER BY [week_start], [model_version]"),
    "forecast-13-week-group": (
        "SELECT f.[week_start], f.[horizon_week], MAX(f.[model_version]) AS model_version,"
        " SUM(f.[forecast_amount_sek]) AS forecast_amount_sek,"
        " SUM(f.[forecast_lower_sek]) AS forecast_lower_sek,"
        " SUM(f.[forecast_upper_sek]) AS forecast_upper_sek,"
        " SQRT(SUM(POWER((f.[forecast_upper_sek] - f.[forecast_lower_sek]) / 2.0, 2))) AS uncertainty_sek,"
        " AVG(f.[confidence]) AS confidence,"        " MAX(f.[as_of_date]) AS as_of_date, MAX(f.[gold_run_id]) AS gold_run_id"
        " FROM treasury.[fact_cash_forecast_13_week] f"
        " GROUP BY f.[week_start], f.[horizon_week] ORDER BY f.[week_start]"),
    "forecast-13-week-entity-weekly": (
        "SELECT f.[entity_id], f.[week_start], f.[horizon_week],"
        " SUM(f.[forecast_amount_sek]) AS forecast_net_sek,"
        " SUM(f.[forecast_lower_sek]) AS forecast_lower_sek, SUM(f.[forecast_upper_sek]) AS forecast_upper_sek,"
        " MAX(f.[as_of_date]) AS as_of_date, MAX(f.[gold_run_id]) AS gold_run_id"
        " FROM treasury.[fact_cash_forecast_13_week] f"
        " GROUP BY f.[entity_id], f.[week_start], f.[horizon_week] ORDER BY f.[entity_id], f.[week_start]"),
    "forecast-13-week-entity": (
        "SELECT f.[entity_id], MAX(f.[model_version]) AS model_version,"
        " SUM(f.[forecast_amount_sek]) AS forecast_net_sek,"
        " SUM(f.[forecast_lower_sek]) AS forecast_lower_sek,"
        " SUM(f.[forecast_upper_sek]) AS forecast_upper_sek,"
        " MAX(f.[as_of_date]) AS as_of_date, MAX(f.[gold_run_id]) AS gold_run_id"
        " FROM treasury.[fact_cash_forecast_13_week] f GROUP BY f.[entity_id] ORDER BY f.[entity_id]"),
}


def _execute(sql: str, params: list[str]) -> list[dict]:
    cfg = settings()
    try:
        with sql_connect(cfg.gold_sql_server, cfg.gold_database) as connection:
            cursor = connection.cursor()
            cursor.execute(sql, params)
            return [{k: _jsonable(v) for k, v in row.items()} for row in rows_as_dicts(cursor)]
    except Exception as error:  # driver errors are not typed consistently
        raise GoldUnavailable(str(error)[:300]) from error


def _watermark(rows: list[dict]) -> dict:
    return {
        "as_of_date": rows[0].get("as_of_date") if rows else None,
        "gold_run_id": rows[0].get("gold_run_id") if rows else None,
    }


def query(product: str, filters: dict[str, str] | None = None, top: int = 50, *,
          agent: str | None = None) -> dict:
    sql, params = build_query(product, filters or {}, top, agent=agent)
    rows = _execute(sql, params)
    result = {"product": product, "filters": filters or {}, "rowCount": len(rows), "watermark": _watermark(rows),
              "rows": rows}
    categories = _forecast_categories(product, agent)
    if categories:
        result["dataScope"] = {"includedCategories": list(categories), "excludesPayroll": "Payroll" not in categories}
        if result["dataScope"]["excludesPayroll"]:
            result["dataScope"]["completeCashFlow"] = False
    return result


def view(name: str) -> dict:
    sql = VIEWS.get(name)
    if sql is None:
        raise GoldQueryError(f"Unknown view '{name}'. Known: {', '.join(sorted(VIEWS))}")
    rows = _execute(sql, [])
    return {"view": name, "rowCount": len(rows), "watermark": _watermark(rows), "rows": rows}
