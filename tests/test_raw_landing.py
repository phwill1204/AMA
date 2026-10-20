"""Offline proof that the messy raw landing extracts cleanse back to the golden synthetic data.

Runs the pure-Python mirror of the Silver rules (scripts/treasury_cleansing.py) over both the clean regional packages
and the degraded raw landing extracts, then checks that the only differences are the registered defects.
"""

import csv
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import treasury_cleansing as tc  # noqa: E402

RAW = ROOT / "data" / "raw_landing"
LOAD_DATE = "2026-09-18"


def read_raw(region: str) -> tuple[dict, dict[str, list[dict]]]:
    folder = RAW / region / LOAD_DATE
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    delimiter = manifest["format"]["delimiter"]
    return manifest, {t: tc.read_csv(folder / f"{t}.csv", delimiter) for t in manifest["tables"]}


class RawLandingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = tc.load_schema()
        cls.silver = tc.ReferenceSilver(cls.schema, tc.notebook_payload(cls.schema))
        cls.clean = {r: {t: tc.read_csv(tc.SYNTHETIC / r / "csv" / f"{t}.csv") for t in cls.schema} for r in tc.REGIONS}
        cls.raw, cls.manifests = {}, {}
        for region in tc.REGIONS:
            cls.manifests[region], cls.raw[region] = read_raw(region)
        with (RAW / "defect_register.csv").open(encoding="utf-8", newline="") as fh:
            cls.register = list(csv.DictReader(fh))
        cls.clean_result = cls.silver.run(cls.clean, iso_input=True)
        cls.raw_result = cls.silver.run(cls.raw)

    def test_manifest_counts_match_files(self):
        for region in tc.REGIONS:
            for table, expected in self.manifests[region]["tables"].items():
                self.assertEqual(len(self.raw[region][table]), expected, f"{region}.{table}")
            self.assertEqual(set(self.manifests[region]["tables"]), set(self.schema))

    def test_raw_data_is_actually_messy(self):
        with (RAW / "defect_profile.csv").open(encoding="utf-8", newline="") as fh:
            profile = list(csv.DictReader(fh))
        expected = {"WHITESPACE_PADDING", "DOMAIN_CASE_VARIANT", "BOOLEAN_SYNONYM", "ID_CASE_VARIANT", "NULL_TOKEN",
                    "NUMBER_LOCALE_FORMAT", "DATE_REGIONAL_FORMAT", "EXACT_DUPLICATE_ROW", "MISSING_BUSINESS_KEY",
                    "ORPHAN_ENTITY_REFERENCE", "ORPHAN_ACCOUNT_REFERENCE", "IMPOSSIBLE_DATE", "SPREADSHEET_ERROR_VALUE"}
        for region in tc.REGIONS:
            found = {p["defect_type"] for p in profile if p["region"] == region}
            self.assertFalse(expected - found, f"{region} is missing defect classes {expected - found}")

    def test_clean_data_is_a_fixed_point(self):
        self.assertEqual(self.clean_result.quarantined, [])
        self.assertEqual(sum(self.clean_result.exact_duplicates.values()), 0)
        for table in self.schema:
            if table not in tc.SHARED_REFERENCE_TABLES:
                expected = sum(len(self.clean[r][table]) for r in tc.REGIONS)
                self.assertEqual(len(self.clean_result.published[table]), expected, table)

    def test_quarantine_matches_register(self):
        expected = Counter((d["table_name"], d["region"], d["expected_silver_outcome"].split(":")[1])
                           for d in self.register if d["expected_silver_outcome"].startswith("QUARANTINE"))
        actual = Counter((t, r, rule) for t, r, _, rule in self.raw_result.quarantined)
        self.assertEqual(actual, expected)

    def test_reextracted_duplicates_are_removed(self):
        expected = Counter(d["table_name"] for d in self.register if d["defect_type"] == "EXACT_DUPLICATE_ROW")
        actual = Counter({t: n for t, n in self.raw_result.exact_duplicates.items() if n})
        self.assertEqual(actual, expected)

    def test_raw_cleanses_to_golden_data(self):
        dropped = {(d["region"], d["table_name"], d["business_key"]) for d in self.register
                   if d["expected_silver_outcome"].startswith("QUARANTINE")}
        clean_minus_quarantine = {
            region: {
                table: [row for row in rows if (region, table, "|".join(row[k] for k in tc.business_key(table, self.schema)))
                        not in dropped]
                for table, rows in tables.items()
            }
            for region, tables in self.clean.items()
        }
        golden = self.silver.run(clean_minus_quarantine, iso_input=True)
        for table in self.schema:
            self.assertEqual(sorted(map(repr, self.raw_result.published[table])),
                             sorted(map(repr, golden.published[table])), table)

    def test_group_control_totals_reconcile(self):
        # Mirrors nb_governance_reconciliation: Silver published + quarantined = Group_Wide control total.
        quarantined = Counter(t for t, *_ in self.raw_result.quarantined)
        for table in self.schema:
            if table in tc.SHARED_REFERENCE_TABLES or table in {"demo_scenarios", "audit_log"}:
                continue
            group = tc.read_csv(tc.SYNTHETIC / "Group_Wide" / "csv" / f"{table}.csv")
            self.assertEqual(len(self.raw_result.published[table]) + quarantined[table], len(group), table)


if __name__ == "__main__":
    unittest.main()
