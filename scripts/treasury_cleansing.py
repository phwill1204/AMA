"""Silver cleansing contract shared by the Fabric deployer, the raw-extract generator and the offline tests.

``fabric/config/silver_cleansing_rules.json`` is the single source of truth for how Silver normalises raw
source extracts. The deployer injects it (plus value domains derived here) into ``nb_silver_transform``.
``ReferenceSilver`` is a small pure-Python mirror of that notebook's row-level rules so that the synthetic raw
extracts can be proven to converge back to the clean synthetic data without a Spark cluster.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES_PATH = ROOT / "fabric" / "config" / "silver_cleansing_rules.json"
SYNTHETIC = ROOT / "data" / "synthetic_treasury"
DICTIONARY = SYNTHETIC / "Europe" / "csv" / "data_dictionary.csv"
REGIONS = ("Europe", "MEA", "Asia")

# Data-dictionary corrections found while profiling the synthetic data.
TYPE_OVERRIDES = {("treasury_policy", "threshold"): "float"}
BUSINESS_KEYS = {
    "bank_balances": ["balance_date", "account_id"],
    "fx_rates": ["rate_date", "base_currency", "quote_currency"],
}
SHARED_REFERENCE_TABLES = {"banks", "fx_rates", "treasury_policy", "jurisdiction_register"}
SIX_DP = Decimal("0.000001")


def load_rules() -> dict:
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))


def load_schema() -> dict[str, list[list[str]]]:
    schema: dict[str, list[list[str]]] = {}
    with DICTIONARY.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            dtype = TYPE_OVERRIDES.get((row["table_name"], row["field_name"]), row["data_type"])
            schema.setdefault(row["table_name"], []).append([row["field_name"], dtype])
    return schema


def business_key(table: str, schema: dict) -> list[str]:
    return BUSINESS_KEYS.get(table) or [schema[table][0][0]]


def is_uppercase_field(name: str, rules: dict) -> bool:
    return any(name.endswith(suffix) for suffix in rules["uppercase_field_suffixes"])


def read_csv(path: Path, delimiter: str = ",") -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh, delimiter=delimiter))


def derive_domains(schema: dict, rules: dict) -> dict[str, dict[str, list[str]]]:
    """Canonical values of low-cardinality coded fields, taken from every clean source (group-wide and regional)."""
    domains: dict[str, dict[str, list[str]]] = {}
    free_text = set(rules["free_text_fields"])
    for table, fields in schema.items():
        paths = [SYNTHETIC / src / "csv" / f"{table}.csv" for src in ("Group_Wide", *REGIONS)]
        rows = [r for p in paths if p.exists() for r in read_csv(p)]
        if not rows:
            continue
        for name, dtype in fields:
            if dtype != "str" or name in free_text or is_uppercase_field(name, rules):
                continue
            values = sorted({r[name] for r in rows if r.get(name)})
            if not values or len(values) > rules["max_domain_values"]:
                continue
            if len({v.lower() for v in values}) != len(values):
                raise ValueError(f"Domain {table}.{name} has values that differ only by case: {values}")
            domains.setdefault(table, {})[name] = values
    return domains


def notebook_payload(schema: dict) -> dict:
    """Rules plus derived domains, as injected into the Silver notebook."""
    rules = load_rules()
    rules.pop("description", None)
    rules["domains"] = derive_domains(schema, rules)
    return rules


# --------------------------------------------------------------------------------------------------------------------
# Pure-Python reference implementation of the Silver row rules.
# --------------------------------------------------------------------------------------------------------------------
class CastError(ValueError):
    pass


@dataclass
class SilverResult:
    published: dict[str, list[tuple]] = field(default_factory=dict)
    quarantined: list[tuple[str, str, str, str]] = field(default_factory=list)  # table, region, key, rule
    exact_duplicates: dict[str, int] = field(default_factory=dict)


class ReferenceSilver:
    def __init__(self, schema: dict, payload: dict) -> None:
        self.schema = schema
        self.rules = payload
        self.ws = re.compile(payload["whitespace_pattern"])
        self.null_tokens = set(payload["null_tokens"])
        self.currency_code = re.compile(payload["currency_code_pattern"])
        self.dates = [(re.compile(f["regex"]), f["python"]) for f in payload["date_formats"]]
        self.timestamps = [(re.compile(f["regex"]), f["python"]) for f in payload["timestamp_formats"]]
        self.comma_regions = {r for r, f in payload["source_formats"].items() if f["decimal_separator"] == ","}
        self.domain_maps: dict[tuple[str, str], dict[str, str]] = {}
        for table, fields in payload["domains"].items():
            for name, values in fields.items():
                mapping = {v.lower(): v for v in values}
                if set(values) <= {"Y", "N"}:
                    for canonical, synonyms in payload["boolean_synonyms"].items():
                        mapping.update({s: canonical for s in synonyms})
                self.domain_maps[(table, name)] = mapping

    # Value-level rules --------------------------------------------------------------------------------------------
    def text(self, value: str | None) -> str | None:
        if value is None:
            return None
        value = self.ws.sub(" ", value).strip(" ")
        return None if value == "" or value.lower() in self.null_tokens else value

    def number_text(self, value: str, decimal_comma: bool) -> str:
        value = self.currency_code.sub("", value)
        negative = bool(re.search(r"^\(.*\)$", value)) or value.endswith("-")
        value = re.sub(r"^\((.*)\)$", r"\1", value)
        value = re.sub(r"-$", "", value)
        value = re.sub(r"[ ']", "", value)
        if decimal_comma:
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
        return f"-{value}" if negative else value

    def cast(self, value: str, dtype: str):
        if dtype == "float":
            if not re.fullmatch(r"-?\d+(\.\d+)?([eE][-+]?\d+)?", value):
                raise CastError(value)
            return Decimal(value).quantize(SIX_DP, rounding=ROUND_HALF_UP)
        if dtype == "int":
            if not re.fullmatch(r"-?\d+", value):
                raise CastError(value)
            return int(value)
        if dtype == "date":
            for pattern, fmt in self.dates:
                if pattern.search(value):
                    try:
                        return datetime.strptime(value, fmt).date()
                    except ValueError as exc:
                        raise CastError(value) from exc
            raise CastError(value)
        if dtype == "datetime":
            for pattern, fmt in self.timestamps:
                if pattern.search(value):
                    try:
                        parsed = datetime.strptime(value, fmt)
                    except ValueError as exc:
                        raise CastError(value) from exc
                    if parsed.tzinfo:
                        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
                    return parsed
            raise CastError(value)
        return value

    def clean_value(self, table: str, name: str, dtype: str, raw: str | None, region: str, comma_regions: set):
        value = self.text(raw)
        if value is None:
            return None
        if dtype == "str":
            if is_uppercase_field(name, self.rules):
                return value.upper()
            mapping = self.domain_maps.get((table, name))
            return mapping.get(value.lower(), value) if mapping else value
        if dtype in ("float", "int"):
            value = self.number_text(value, region in comma_regions)
        return self.cast(value, dtype)

    # Table-level rules --------------------------------------------------------------------------------------------
    def run(self, batches: dict[str, dict[str, list[dict]]], iso_input: bool = False) -> SilverResult:
        """``batches`` maps region -> table -> raw rows (dicts of strings).

        ``iso_input`` treats every region as '.'-decimal, for running the clean golden package through the rules.
        """
        result = SilverResult()
        comma_regions = set() if iso_input else self.comma_regions
        order = self.rules["reference_table_order"]
        tables = [t for t in order if t in self.schema] + sorted(t for t in self.schema if t not in order)
        ref_values: dict[str, dict[str, set]] = {}
        for table in tables:
            fields = self.schema[table]
            names = [n for n, _ in fields]
            keys = business_key(table, self.schema)
            valid: list[tuple[str, dict]] = []
            for region in sorted(batches):
                for raw in batches[region].get(table, []):
                    try:
                        row = {n: self.clean_value(table, n, t, raw.get(n), region, comma_regions) for n, t in fields}
                    except CastError:
                        result.quarantined.append((table, region, self._key(raw, keys), "TYPE_CONVERSION"))
                        continue
                    if any(row[k] is None for k in keys):
                        result.quarantined.append((table, region, self._key(raw, keys), "BUSINESS_KEY_PRESENT"))
                        continue
                    valid.append((region, row))

            seen, deduped, removed = set(), [], 0
            for region, row in valid:
                signature = tuple(row[n] for n in names) if table in SHARED_REFERENCE_TABLES else \
                    (region,) + tuple(row[n] for n in names)
                if signature in seen:
                    removed += table not in SHARED_REFERENCE_TABLES
                    continue
                seen.add(signature)
                deduped.append((region, row))
            result.exact_duplicates[table] = removed

            keys_seen, unique = set(), []
            for region, row in deduped:
                key = tuple(row[k] for k in keys)
                if key in keys_seen:
                    result.quarantined.append((table, region, self._key(row, keys), "BUSINESS_KEY_UNIQUE"))
                    continue
                keys_seen.add(key)
                unique.append((region, row))

            for column, (ref_table, ref_column) in self.rules["referential_integrity"].items():
                if column not in names or table == ref_table or ref_table not in ref_values:
                    continue
                allowed = ref_values[ref_table][ref_column]
                kept = []
                for region, row in unique:
                    if row[column] is not None and row[column] not in allowed:
                        result.quarantined.append((table, region, self._key(row, keys), "REFERENTIAL_INTEGRITY"))
                    else:
                        kept.append((region, row))
                unique = kept

            result.published[table] = [tuple(row[n] for n in names) for _, row in unique]
            ref_values[table] = {n: {row[n] for _, row in unique} for n in names}
        return result

    @staticmethod
    def _key(row: dict, keys: list[str]) -> str:
        return "|".join("<null>" if row.get(k) in (None, "") else str(row.get(k)).strip() for k in keys)
