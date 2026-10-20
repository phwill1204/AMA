"""Generate deliberately messy regional source extracts from the clean synthetic treasury data.

The clean package in ``data/synthetic_treasury`` is the "golden truth" that Silver should converge to. Real
subsidiary ERPs and bank portals never deliver data like that, so this script re-renders each regional package as
it would plausibly arrive in the Bronze landing zone:

* recoverable defects that Silver must cleanse (locale number and date formats, currency codes inside amounts,
  whitespace, inconsistent casing, boolean synonyms, spreadsheet null tokens, line breaks, re-extracted duplicates,
  shuffled or extra columns), and
* a small number of unrecoverable defects that Silver must quarantine (missing keys, orphan references, impossible
  dates, spreadsheet error values).

Output (deterministic, seed-based):
  data/raw_landing/{region}/{load_date}/{table}.csv + manifest.json   (Bronze landing contract)
  data/raw_landing/defect_register.csv   row-level defects Silver must quarantine or remove
  data/raw_landing/defect_profile.csv    defect counts per region/table/column with a raw -> clean example
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import treasury_cleansing as tc

SEED = 410926
DEFAULT_LOAD_DATE = "2026-09-18"
# Reassigned by main() for --as-of / --source / --out (daily batches written by scripts/land_daily_batch.py).
LOAD_DATE = DEFAULT_LOAD_DATE
EXTRACTED_AT = f"{LOAD_DATE}T04:45:00Z"
SOURCE = tc.SYNTHETIC
OUT = tc.ROOT / "data" / "raw_landing"

FORMATS = {
    "Europe": {"source_system": "Regional SAP S/4HANA treasury extract (SE16N/ALV export)", "delimiter": ";",
               "encoding": "utf-8-sig", "line_terminator": "\r\n", "decimal_separator": ",",
               "date_style": "dd.MM.yyyy (mostly), ISO for some tables", "timestamp_style": "dd.MM.yyyy HH:mm:ss UTC"},
    "MEA": {"source_system": "Regional Oracle ERP / bank portal CSV export", "delimiter": ",",
            "encoding": "utf-8", "line_terminator": "\n", "decimal_separator": ".",
            "date_style": "dd/MM/yyyy", "timestamp_style": "dd/MM/yyyy HH:mm:ss UTC"},
    "Asia": {"source_system": "Regional Dynamics 365 Finance data-management export", "delimiter": ",",
             "encoding": "utf-8", "line_terminator": "\n", "decimal_separator": ".",
             "date_style": "yyyy/MM/dd and yyyyMMdd", "timestamp_style": "ISO 8601 with local UTC offset"},
}
ASIA_OFFSETS = {"China": 8, "Hong Kong": 8, "Malaysia": 8, "Singapore": 8, "Japan": 9, "South Korea": 9,
                "India": 5.5, "Indonesia": 7, "Thailand": 7, "Vietnam": 7}
NULL_TOKENS = {"Europe": ["", "NULL", "#N/A"], "MEA": ["N/A", "-", "NULL"], "Asia": ["n/a", "(blank)", "  "]}
PADDING = [" ", "  ", "\t", "\u00a0"]
DUPLICATE_TABLES = {"bank_transactions": 0.005, "bank_balances": 0.004, "ar_open_items": 0.005,
                    "ap_open_items": 0.005, "cash_forecasts": 0.003}
QUARANTINE_PLAN = [
    ("bank_transactions", "transaction_id", "MISSING_BUSINESS_KEY", "BUSINESS_KEY_PRESENT"),
    ("bank_transactions", "entity_id", "ORPHAN_ENTITY_REFERENCE", "REFERENTIAL_INTEGRITY"),
    ("bank_transactions", "account_id", "ORPHAN_ACCOUNT_REFERENCE", "REFERENTIAL_INTEGRITY"),
    ("ar_open_items", "due_date", "IMPOSSIBLE_DATE", "TYPE_CONVERSION"),
    ("cash_forecasts", "confidence", "SPREADSHEET_ERROR_VALUE", "TYPE_CONVERSION"),
    ("bank_fees", "charged_fee", "SPREADSHEET_ERROR_VALUE", "TYPE_CONVERSION"),
]
IMPOSSIBLE_DATE = {"Europe": "31.02.2026", "MEA": "31/02/2026", "Asia": "2026/02/31"}
BAD_VALUES = {"ORPHAN_ENTITY_REFERENCE": "ENT999", "ORPHAN_ACCOUNT_REFERENCE": "ACC999-9",
              "MISSING_BUSINESS_KEY": "", "SPREADSHEET_ERROR_VALUE": None}
SPREADSHEET_ERRORS = {"confidence": "#VALUE!", "charged_fee": "#REF!"}


class Degrader:
    def __init__(self, region: str, schema: dict, payload: dict, entity_country: dict[str, str]):
        self.region = region
        self.schema = schema
        self.payload = payload
        self.entity_country = entity_country
        self.free_text = set(payload["free_text_fields"])
        self.domains = payload["domains"]

    # Numbers --------------------------------------------------------------------------------------------------
    @staticmethod
    def _group(digits: str, sep: str) -> str:
        head = len(digits) % 3 or 3
        return sep.join([digits[:head]] + [digits[i:i + 3] for i in range(head, len(digits), 3)])

    def number(self, clean: str, field: str, row: dict, rng: random.Random) -> tuple[str, list[str]]:
        value = Decimal(clean)
        negative = value < 0
        plain = format(abs(value), "f")
        whole, _, frac = plain.partition(".")
        defects: list[str] = []
        region = self.region
        if region == "Asia" and frac and 0 < abs(value) < Decimal("0.01"):
            body = format(abs(value).normalize(), "E")
            defects.append("SCIENTIFIC_NOTATION")
        else:
            group_sep = ""
            if region == "Europe" and len(whole) > 3 and rng.random() < 0.30:
                group_sep = rng.choice([".", " ", "\u00a0"])
            elif region == "MEA" and len(whole) > 3 and rng.random() < 0.40:
                group_sep = ","
            elif region == "Asia" and len(whole) > 3 and rng.random() < 0.20:
                group_sep = ","
            body = self._group(whole, group_sep) if group_sep else whole
            if frac:
                body += ("," if region == "Europe" else ".") + frac
            if group_sep or (frac and region == "Europe"):
                defects.append("NUMBER_LOCALE_FORMAT")
        if negative:
            if region == "Europe" and rng.random() < 0.7:
                body = body + "-"
                defects.append("NEGATIVE_TRAILING_MINUS")
            elif region in ("MEA", "Asia") and rng.random() < 0.6:
                body = f"({body})"
                defects.append("NEGATIVE_IN_PARENTHESES")
            else:
                body = "-" + body
        elif region == "MEA" and field.endswith("_local") and row.get("currency") and rng.random() < 0.10:
            body = f"{row['currency']} {body}"
            defects.append("CURRENCY_CODE_IN_AMOUNT")
        return body, defects

    # Dates ----------------------------------------------------------------------------------------------------
    def date(self, clean: str, rng: random.Random) -> tuple[str, list[str]]:
        d = datetime.strptime(clean, "%Y-%m-%d")
        if self.region == "Europe" and rng.random() < 0.75:
            return d.strftime("%d.%m.%Y"), ["DATE_REGIONAL_FORMAT"]
        if self.region == "MEA" and rng.random() < 0.85:
            return d.strftime("%d/%m/%Y"), ["DATE_REGIONAL_FORMAT"]
        if self.region == "Asia":
            roll = rng.random()
            if roll < 0.45:
                return d.strftime("%Y/%m/%d"), ["DATE_REGIONAL_FORMAT"]
            if roll < 0.90:
                return d.strftime("%Y%m%d"), ["DATE_COMPACT_FORMAT"]
        return clean, []

    def timestamp(self, clean: str, row: dict, rng: random.Random) -> tuple[str, list[str]]:
        ts = datetime.strptime(clean, "%Y-%m-%dT%H:%M:%S")
        if self.region == "Europe" and rng.random() < 0.75:
            return ts.strftime("%d.%m.%Y %H:%M:%S"), ["TIMESTAMP_REGIONAL_FORMAT"]
        if self.region == "MEA" and rng.random() < 0.85:
            return ts.strftime("%d/%m/%Y %H:%M:%S"), ["TIMESTAMP_REGIONAL_FORMAT"]
        if self.region == "Asia":
            if rng.random() < 0.15:
                return clean + "Z", ["TIMESTAMP_ZULU_SUFFIX"]
            hours = ASIA_OFFSETS.get(self.entity_country.get(row.get("entity_id", "")), 8)
            local = ts.replace(tzinfo=timezone.utc).astimezone(timezone(timedelta(hours=hours)))
            return local.isoformat(), ["TIMESTAMP_LOCAL_OFFSET"]
        return clean, []

    # Strings --------------------------------------------------------------------------------------------------
    def text(self, table: str, field: str, clean: str, rng: random.Random) -> tuple[str, list[str]]:
        domain = self.domains.get(table, {}).get(field)
        if domain and set(domain) <= {"Y", "N"} and rng.random() < 0.10:
            synonyms = self.payload["boolean_synonyms"][clean]
            choice = rng.choice([s for s in synonyms if s != clean.lower()] + [s.upper() for s in synonyms[1:3]])
            return choice, ["BOOLEAN_SYNONYM"]
        if domain and rng.random() < 0.06:
            variant = rng.choice([clean.upper(), clean.lower(), clean.swapcase()])
            if variant != clean:
                return variant, ["DOMAIN_CASE_VARIANT"]
        if tc.is_uppercase_field(field, self.payload) and rng.random() < 0.03 and clean.lower() != clean:
            return clean.lower(), ["ID_CASE_VARIANT"]
        if (field in self.free_text or field not in dict(self.schema.get(table, []))) and " " in clean \
                and rng.random() < 0.01:
            return clean.replace(" ", "\n", 1), ["EMBEDDED_LINE_BREAK"]
        return clean, []

    # Row ------------------------------------------------------------------------------------------------------
    def row(self, table: str, row: dict, rng: random.Random) -> tuple[dict, list[tuple[str, str, str, str]]]:
        types = dict(self.schema.get(table, []))
        out, defects = {}, []
        for field, clean in row.items():
            dtype = types.get(field, "str")
            if clean == "":
                token = rng.choice(NULL_TOKENS[self.region]) if rng.random() < 0.6 else ""
                out[field] = token
                if token != "":
                    defects.append((field, "NULL_TOKEN", token, clean))
                continue
            if dtype in ("float", "int"):
                value, kinds = self.number(clean, field, row, rng)
            elif dtype == "date":
                value, kinds = self.date(clean, rng)
            elif dtype == "datetime":
                value, kinds = self.timestamp(clean, row, rng)
            else:
                value, kinds = self.text(table, field, clean, rng)
            if rng.random() < 0.04:
                value = rng.choice(PADDING) + value if rng.random() < 0.5 else value + rng.choice(PADDING)
                kinds = kinds + ["WHITESPACE_PADDING"]
            out[field] = value
            defects.extend((field, kind, value, clean) for kind in kinds)
        return out, defects


def write_csv(path: Path, header: list[str], rows: list[dict], fmt: dict) -> None:
    with path.open("w", encoding=fmt["encoding"], newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=header, delimiter=fmt["delimiter"], lineterminator=fmt["line_terminator"])
        writer.writeheader()
        writer.writerows(rows)


def build_region(region: str, schema: dict, payload: dict, entity_country: dict, register: list, profile: Counter,
                 examples: dict) -> dict:
    fmt = FORMATS[region]
    src = SOURCE / region / "csv"
    dest = OUT / region / LOAD_DATE
    dest.mkdir(parents=True, exist_ok=True)
    degrader = Degrader(region, schema, payload, entity_country)
    scenario_refs = {r["record_reference"] for r in tc.read_csv(src / "demo_scenarios.csv")}
    counts: dict[str, int] = {}

    for table in sorted(schema):
        rng = random.Random(f"{SEED}-{region}-{table}" if LOAD_DATE == DEFAULT_LOAD_DATE
                            else f"{SEED}-{LOAD_DATE}-{region}-{table}")
        clean_rows = tc.read_csv(src / f"{table}.csv")
        header = list(clean_rows[0].keys()) if clean_rows else [f for f, _ in schema[table]]
        keys = tc.business_key(table, schema)

        eligible = [i for i, r in enumerate(clean_rows) if not scenario_refs.intersection(r.values())]
        planned = [p for p in QUARANTINE_PLAN if p[0] == table]
        corrupt = dict(zip(rng.sample(eligible, len(planned)), planned)) if planned else {}
        remaining = [i for i in eligible if i not in corrupt]
        dup_count = round(len(clean_rows) * DUPLICATE_TABLES.get(table, 0))
        duplicates = set(rng.sample(remaining, dup_count)) if dup_count else set()

        raw_rows, reextracted = [], []
        for i, clean in enumerate(clean_rows):
            raw, defects = degrader.row(table, clean, rng)
            key = "|".join(clean[k] for k in keys)
            if i in corrupt:
                _, column, defect, rule = corrupt[i]
                bad = IMPOSSIBLE_DATE[region] if defect == "IMPOSSIBLE_DATE" else \
                    SPREADSHEET_ERRORS.get(column) if defect == "SPREADSHEET_ERROR_VALUE" else BAD_VALUES[defect]
                raw[column] = bad
                defects = [d for d in defects if d[0] != column] + [(column, defect, bad, clean[column])]
                register.append({"region": region, "table_name": table, "business_key": key, "column_name": column,
                                 "defect_type": defect, "raw_value": bad, "clean_value": clean[column],
                                 "expected_silver_outcome": f"QUARANTINE:{rule}"})
            raw_rows.append(raw)
            for field, kind, value, original in defects:
                profile[(region, table, field, kind)] += 1
                examples.setdefault((region, table, field, kind), (value, original))
            if i in duplicates:
                # A re-extracted copy: formatted differently in the file, identical once cleansed.
                copy, _ = degrader.row(table, clean, rng)
                reextracted.append(copy)
                register.append({"region": region, "table_name": table, "business_key": key, "column_name": "*",
                                 "defect_type": "EXACT_DUPLICATE_ROW", "raw_value": "", "clean_value": "",
                                 "expected_silver_outcome": "REMOVE:EXACT_DUPLICATE_REMOVED"})
                profile[(region, table, "*", "EXACT_DUPLICATE_ROW")] += 1

        # Re-extracted rows are appended at the end, as happens when a partial extract is re-run into the same file.
        raw_rows.extend(reextracted)

        if region == "Asia":
            rng.shuffle(header)
            profile[(region, table, "*", "COLUMN_ORDER_SHUFFLED")] += 1
            if table == "bank_transactions":
                header.append("erp_extract_ref")
                for n, r in enumerate(raw_rows, 1):
                    r["erp_extract_ref"] = f"DMF-{LOAD_DATE.replace('-', '')}-{n:06d}"
                profile[(region, table, "erp_extract_ref", "UNEXPECTED_COLUMN")] += 1
        if region == "Europe":
            profile[(region, table, "*", "SEMICOLON_DELIMITER_CRLF")] += 1

        write_csv(dest / f"{table}.csv", header, raw_rows, fmt)
        counts[table] = len(raw_rows)

    manifest = {
        "source_system": fmt["source_system"],
        "region": region,
        "extract_id": f"{region.upper()}-TRSY-{LOAD_DATE.replace('-', '')}-01",
        "extracted_at_utc": EXTRACTED_AT,
        "load_date": LOAD_DATE,
        "synthetic": True,
        "format": {k: fmt[k] for k in ("delimiter", "encoding", "decimal_separator", "date_style", "timestamp_style")}
        | {"line_terminator": "CRLF" if fmt["line_terminator"] == "\r\n" else "LF"},
        "tables": counts,
    }
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return counts


def main() -> None:
    global LOAD_DATE, EXTRACTED_AT, SOURCE, OUT
    parser = argparse.ArgumentParser(description="Degrade the clean regional packages into Bronze landing extracts.")
    parser.add_argument("--source", type=Path, default=SOURCE,
                        help="Clean package root to degrade (default data/synthetic_treasury).")
    parser.add_argument("--out", type=Path, default=OUT, help="Landing root to write (default data/raw_landing).")
    parser.add_argument("--keep-existing", action="store_true",
                        help="Keep other load-date batches already under --out (only this batch is rewritten).")
    args = parser.parse_args()
    SOURCE, OUT = args.source.resolve(), args.out.resolve()
    LOAD_DATE = json.loads((SOURCE / "Group_Wide" / "manifest.json").read_text(encoding="utf-8"))["as_of_date"]
    EXTRACTED_AT = f"{LOAD_DATE}T04:45:00Z"

    schema = tc.load_schema()
    payload = tc.notebook_payload(schema)
    entity_country = {e["entity_id"]: e["country"] for e in tc.read_csv(SOURCE / "Group_Wide" / "csv" / "entities.csv")}
    if OUT.exists():
        # Delete files only; OneDrive-synced folders can refuse directory removal.
        for stale in OUT.rglob("*"):
            in_batch = len(stale.relative_to(OUT).parts) > 2 and stale.relative_to(OUT).parts[1] == LOAD_DATE
            if stale.is_file() and stale.name != "README.md" and (not args.keep_existing or in_batch):
                stale.unlink()
    OUT.mkdir(parents=True, exist_ok=True)

    register: list[dict] = []
    profile: Counter = Counter()
    examples: dict = {}
    for region in tc.REGIONS:
        counts = build_region(region, schema, payload, entity_country, register, profile, examples)
        print(f"{region}: {sum(counts.values())} raw rows across {len(counts)} tables")

    with (OUT / "defect_register.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(register[0].keys()))
        writer.writeheader()
        writer.writerows(register)
    with (OUT / "defect_profile.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["region", "table_name", "column_name", "defect_type", "occurrences",
                         "example_raw_value", "example_clean_value"])
        for (region, table, column, kind), n in sorted(profile.items()):
            raw, clean = examples.get((region, table, column, kind), ("", ""))
            writer.writerow([region, table, column, kind, n, repr(raw)[1:-1], clean])
    print(f"Defect register: {len(register)} rows; profile: {len(profile)} defect groups")


if __name__ == "__main__":
    main()
