"""A fresh daily batch (new as-of date) must shift every date, keep every demo scenario, and still cleanse and
reconcile exactly like the committed baseline, so each end-to-end test can flow Bronze -> Silver -> Gold."""

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import treasury_cleansing as tc  # noqa: E402
from generate_treasury_synthetic_data import DEFAULT_AS_OF, seed_for  # noqa: E402

AS_OF = "2026-10-08"


def read(path: Path, delimiter: str = ",") -> list[dict]:
    return tc.read_csv(path, delimiter)


class DailyBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        batch = Path(cls.tmp.name)
        cls.synthetic, cls.raw_root = batch / "synthetic_treasury", batch / "raw_landing"
        for args in (["generate_treasury_synthetic_data.py", "--as-of", AS_OF, "--out", str(cls.synthetic), "--no-workbook"],
                     ["generate_raw_landing_extracts.py", "--source", str(cls.synthetic), "--out", str(cls.raw_root)]):
            subprocess.run([sys.executable, str(ROOT / "scripts" / args[0]), *args[1:]], cwd=ROOT, check=True,
                           capture_output=True)
        cls.schema = tc.load_schema()
        cls.silver = tc.ReferenceSilver(cls.schema, tc.notebook_payload(cls.schema))
        cls.raw, cls.manifests = {}, {}
        for region in tc.REGIONS:
            folder = cls.raw_root / region / AS_OF
            cls.manifests[region] = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            delim = cls.manifests[region]["format"]["delimiter"]
            cls.raw[region] = {t: read(folder / f"{t}.csv", delim) for t in cls.manifests[region]["tables"]}
        cls.raw_result = cls.silver.run(cls.raw)
        cls.group = cls.synthetic / "Group_Wide" / "csv"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_seed_varies_by_date_but_baseline_is_stable(self):
        from datetime import date
        self.assertNotEqual(seed_for(DEFAULT_AS_OF), seed_for(date.fromisoformat(AS_OF)))

    def test_manifest_and_landing_folder_use_new_date(self):
        manifest = json.loads((self.synthetic / "Group_Wide" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["as_of_date"], AS_OF)
        for region in tc.REGIONS:
            self.assertEqual([p.name for p in (self.raw_root / region).iterdir()], [AS_OF])

    def test_balances_end_on_as_of_with_missing_feeds(self):
        balances = read(self.group / "bank_balances.csv")
        self.assertEqual(max(r["balance_date"] for r in balances), AS_OF)
        missing = {r["account_id"] for r in balances if r["balance_date"] == AS_OF and r["feed_status"] == "Missing"}
        self.assertEqual(missing, {"ACC020-1", "ACC027-1", "ACC043-1"})

    def test_cash_forecast_has_time_safe_history_and_horizon(self):
        from datetime import date, timedelta

        rows = read(self.group / "cash_forecasts.csv")
        self.assertEqual(len(rows), 60 * 5 * (104 + 13))
        self.assertEqual({row["model_version"] for row in rows}, {"Legacy spreadsheet"})
        history = [row for row in rows if row["actual_amount_local"]]
        future = [row for row in rows if not row["actual_amount_local"]]
        self.assertEqual(len({row["week_start"] for row in history}), 104)
        self.assertEqual(len({row["week_start"] for row in future}), 13)
        for row in history[:100]:
            self.assertEqual(
                date.fromisoformat(row["forecast_origin_date"]),
                date.fromisoformat(row["week_start"]) - timedelta(weeks=1),
            )
            self.assertEqual(row["horizon_week"], "1")
        as_of = date.fromisoformat(AS_OF)
        self.assertEqual(
            {row["forecast_origin_date"] for row in future},
            {(as_of - timedelta(days=as_of.weekday())).isoformat()},
        )
        self.assertEqual({int(row["horizon_week"]) for row in future}, set(range(1, 14)))
        self.assertFalse(any("Agent ensemble" in value for row in rows for value in row.values()))

    def test_all_demo_scenarios_survive(self):
        baseline = {r["scenario"] for r in read(tc.SYNTHETIC / "Group_Wide" / "csv" / "demo_scenarios.csv")}
        fresh = read(self.group / "demo_scenarios.csv")
        self.assertEqual({r["scenario"] for r in fresh}, baseline)
        refs = {r["scenario"]: r["record_reference"] for r in fresh}
        self.assertTrue(refs["Duplicate payable"].endswith("-DUP"))
        self.assertTrue(refs["Fee overcharge"].startswith("FEE-202610"))
        self.assertEqual(refs["Morning liquidity cycle"], AS_OF)
        self.assertIn("Breach", {r["status"] for r in read(self.group / "covenants.csv")})

    def test_raw_cleanses_without_unregistered_quarantine(self):
        with (self.raw_root / "defect_register.csv").open(encoding="utf-8", newline="") as fh:
            register = list(csv.DictReader(fh))
        expected = Counter((d["table_name"], d["region"], d["expected_silver_outcome"].split(":")[1])
                           for d in register if d["expected_silver_outcome"].startswith("QUARANTINE"))
        self.assertEqual(Counter((t, r, rule) for t, r, _, rule in self.raw_result.quarantined), expected)

    def test_group_control_totals_reconcile(self):
        quarantined = Counter(t for t, *_ in self.raw_result.quarantined)
        for table in self.schema:
            if table in tc.SHARED_REFERENCE_TABLES or table in {"demo_scenarios", "audit_log"}:
                continue
            self.assertEqual(len(self.raw_result.published[table]) + quarantined[table],
                             len(read(self.group / f"{table}.csv")), table)


if __name__ == "__main__":
    unittest.main()
