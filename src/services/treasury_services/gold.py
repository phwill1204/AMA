"""Read-only access to the Gold data products in the Fabric warehouse (wh_treasury_gold, schema treasury)."""

from __future__ import annotations

import datetime as dt
import decimal

from .azure_clients import rows_as_dicts, sql_connect
from .catalog import GOLD_PRODUCTS
from .config import settings

MAX_ROWS = 200


class GoldUnavailable(RuntimeError):
    """The warehouse could not be reached, typically because the Fabric capacity is paused."""


class GoldQueryError(ValueError):
    """The request named an unknown product or filter."""


def build_query(product: str, filters: dict[str, str], top: int) -> tuple[str, list[str]]:
    """Product and column names come only from the catalogue; values are always bound parameters."""
    spec = GOLD_PRODUCTS.get(product)
    if spec is None:
        raise GoldQueryError(f"Unknown Gold product '{product}'. Known: {', '.join(sorted(GOLD_PRODUCTS))}")
    unknown = sorted(set(filters) - set(spec.filters))
    if unknown:
        raise GoldQueryError(f"Unsupported filter(s) {unknown} for {product}. Allowed: {list(spec.filters)}")
    top = max(1, min(int(top), MAX_ROWS))
    clauses = [f"[{column}] = ?" for column in filters]
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    return f"SELECT TOP ({top}) * FROM treasury.[{product}]{where} ORDER BY [{spec.key}]", list(filters.values())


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


def query(product: str, filters: dict[str, str] | None = None, top: int = 50) -> dict:
    sql, params = build_query(product, filters or {}, top)
    rows = _execute(sql, params)
    return {"product": product, "filters": filters or {}, "rowCount": len(rows), "watermark": _watermark(rows),
            "rows": rows}


def view(name: str) -> dict:
    sql = VIEWS.get(name)
    if sql is None:
        raise GoldQueryError(f"Unknown view '{name}'. Known: {', '.join(sorted(VIEWS))}")
    rows = _execute(sql, [])
    return {"view": name, "rowCount": len(rows), "watermark": _watermark(rows), "rows": rows}
