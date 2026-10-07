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


def query(product: str, filters: dict[str, str] | None = None, top: int = 50) -> dict:
    sql, params = build_query(product, filters or {}, top)
    cfg = settings()
    try:
        with sql_connect(cfg.gold_sql_server, cfg.gold_database) as connection:
            cursor = connection.cursor()
            cursor.execute(sql, params)
            rows = [{k: _jsonable(v) for k, v in row.items()} for row in rows_as_dicts(cursor)]
    except GoldQueryError:
        raise
    except Exception as error:  # driver errors are not typed consistently
        raise GoldUnavailable(str(error)[:300]) from error
    watermark = {
        "as_of_date": rows[0].get("as_of_date") if rows else None,
        "gold_run_id": rows[0].get("gold_run_id") if rows else None,
    }
    return {"product": product, "filters": filters or {}, "rowCount": len(rows), "watermark": watermark, "rows": rows}
