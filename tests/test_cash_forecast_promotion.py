"""Offline promotion tests; Spark I/O is substituted, not the promotion logic."""

import ast
import datetime
import json
import math
from pathlib import Path
import subprocess
import unittest
from unittest.mock import MagicMock


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "fabric" / "notebooks" / "nb_cash_forecast_ml.py"
SOURCE = NOTEBOOK.read_text(encoding="utf-8")
FUNCTIONS = ast.Module(
    body=[node for node in ast.parse(SOURCE).body if isinstance(node, ast.FunctionDef)],
    type_ignores=[],
)
PROMOTION = SOURCE.split("# %% Evaluate candidates before changing the active model\n", 1)[1].split(
    "# %% Score the next 13 weeks with the approved model", 1
)[0]
WEEKS = [datetime.date(2024, 1, 1) + datetime.timedelta(weeks=i) for i in range(104)]


def helpers():
    namespace = {"datetime": datetime, "math": math}
    exec(compile(FUNCTIONS, str(NOTEBOOK), "exec"), namespace)
    return namespace


def evidence(amount, weeks=None):
    return [
        {
            "entity_id": "E1", "category": "Customer receipts", "currency": "SEK",
            "forecast_origin_date": WEEKS[-13], "week_start": week, "horizon_week": i,
            "forecast_amount_local": amount, "actual_amount_local": 100.0, "confidence": None,
        }
        for i, week in enumerate(weeks or WEEKS[-13:], 1)
    ]


class Row(dict):
    def asDict(self):
        return dict(self)


class Frame:
    def __init__(self, rows):
        self.rows = [Row(row) for row in rows]

    def filter(self, *_):
        return self

    def orderBy(self, *_):
        return self

    def select(self, *_):
        return self

    def groupBy(self, *_):
        return self

    def agg(self, *_):
        return self

    def withColumn(self, *_):
        return self

    def first(self):
        return next((row for row in self.rows if row.get("status") == "Active"), None)

    def collect(self):
        return self.rows


def run_promotion(candidate_amount, incumbent_amount=110.0, active=True, trained_through=None):
    namespace = helpers()
    candidate = MagicMock(name="candidate_artifact")
    incumbent = MagicMock(name="incumbent_artifact")
    registry = [{
        "model_version": "Incumbent", "algorithm": "Spark ML gradient-boosted regression",
        "status": "Active", "trained_through_week": trained_through or WEEKS[-14],
        "training_rows": 1, "backtest_rows": 13, "backtest_weeks": 13,
        "model_wape": 0.1, "legacy_wape": 0.4, "accuracy_improvement_points": 30.0,
        "artifact_path": "existing-artifact", "feature_contract": "{}",
        "trained_at_utc": datetime.datetime(2025, 1, 1),
        "evaluated_through_week": WEEKS[-6],
    }] if active else []
    stored = {}
    spark = MagicMock()
    spark.table.side_effect = lambda _: Frame(registry)
    spark.createDataFrame.side_effect = lambda rows, _: Frame(rows)
    loader = MagicMock()
    loader.load.return_value = incumbent
    fit = MagicMock(return_value=(candidate, Frame([])))
    score_calls = []

    def score(model, seed, weeks):
        score_calls.append((model, seed, weeks))
        return evidence(candidate_amount if model is candidate else incumbent_amount, weeks)

    field = lambda name, *_: type("Field", (), {"name": name})()
    struct = lambda fields: type("Schema", (), {"fields": fields})()
    namespace.update({
        "active_registry": None, "spark": spark, "PipelineModel": loader,
        "F": MagicMock(), "force_retrain": False, "retrain_after_days": 28, "backtest_weeks": 13,
        "history_weeks": WEEKS,
        "series": {("E1", "Customer receipts"): [(week, 100.0, "SEK") for week in WEEKS]},
        "actual_rows": [
            {"entity_id": "E1", "category": "Customer receipts", "currency": "SEK",
             "week_start": week, "actual_amount_local": 100.0}
            for week in WEEKS
        ],
        "forecasts": Frame(evidence(140.0)), "rate_map": {"SEK": 1.0},
        "as_of_value": WEEKS[-1], "gold_run_id": "test-run",
        "run_at": datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc),
        "NUMERIC_FEATURES": ["lag_1"], "json": json,
        "table_exists": lambda _: active,
        "fit_model": fit, "score_horizon": score,
        "training_records": lambda series, cutoff=None: [
            {"week": week} for week in WEEKS if cutoff is None or week < cutoff
        ],
        "model_path": lambda version: "candidate-" + version,
        "publish": lambda name, frame, _: stored.setdefault(name, frame.rows),
        "driver_rows": lambda *_: [{"driver": "History", "importance": 1.0, "rank": 1}],
        "StructField": field, "StructType": struct,
        "StringType": object, "DateType": object, "DoubleType": object,
        "IntegerType": object, "TimestampType": object, "BooleanType": object,
        "Py4JJavaError": type("Py4JJavaError", (Exception,), {}),
    })
    namespace["LAGS"] = (1, 52)
    namespace["_stored"] = stored
    namespace["_score_calls"] = score_calls
    namespace["_candidate"] = candidate
    namespace["_incumbent"] = incumbent
    namespace["_fit"] = fit
    return namespace


class CashForecastPromotionTests(unittest.TestCase):
    def test_passing_candidate_is_the_tested_artifact_without_a_refit(self):
        ns = run_promotion(105.0)
        exec(compile(PROMOTION, str(NOTEBOOK), "exec"), ns)
        self.assertTrue(ns["promoted"])
        self.assertIs(ns["approved_model"], ns["_candidate"])
        ns["_fit"].assert_called_once()
        ns["_candidate"].write.return_value.save.assert_called_once()
        rows = ns["_stored"]["cash_forecast_model_registry"]
        self.assertEqual([row["status"] for row in rows], ["Retired", "Active"])
        self.assertEqual(rows[-1]["trained_through_week"], WEEKS[-14])
        self.assertEqual(rows[-1]["evaluated_through_week"], WEEKS[-1])
        self.assertAlmostEqual(rows[-1]["model_wape"], 0.05)
        for _, seed, weeks in ns["_score_calls"]:
            self.assertEqual(weeks, WEEKS[-13:])
            self.assertTrue(all(week < weeks[0] for points in seed.values() for week, _, _ in points))

    def test_equal_and_worse_candidates_retain_incumbent_and_drivers(self):
        for amount in (110.0, 115.0):
            with self.subTest(candidate=amount):
                ns = run_promotion(amount)
                exec(compile(PROMOTION, str(NOTEBOOK), "exec"), ns)
                self.assertFalse(ns["promoted"])
                self.assertIs(ns["approved_model"], ns["_incumbent"])
                self.assertEqual(ns["version"], "Incumbent")
                ns["_candidate"].write.assert_not_called()
                rows = ns["_stored"]["cash_forecast_model_registry"]
                self.assertEqual([row["status"] for row in rows], ["Active", "Rejected"])
                self.assertEqual(rows[0]["artifact_path"], "existing-artifact")
                self.assertEqual(rows[0]["evaluated_through_week"], WEEKS[-1])
                self.assertIsNone(rows[-1]["artifact_path"])
                self.assertNotIn("cash_forecast_model_driver", ns["_stored"])

    def test_legacy_target_is_reported_but_does_not_block_improvement(self):
        ns = run_promotion(115.0, incumbent_amount=120.0)
        exec(compile(PROMOTION, str(NOTEBOOK), "exec"), ns)
        row = ns["_stored"]["cash_forecast_model_registry"][-1]
        self.assertTrue(ns["promoted"])
        self.assertAlmostEqual(row["accuracy_improvement_points"], 25.0)
        self.assertFalse(row["legacy_target_met"])

    def test_initial_model_must_beat_legacy_or_fail_with_rejection_evidence(self):
        for amount, passes in ((105.0, True), (140.0, False), (150.0, False)):
            with self.subTest(candidate=amount):
                ns = run_promotion(amount, active=False)
                if passes:
                    exec(compile(PROMOTION, str(NOTEBOOK), "exec"), ns)
                    self.assertTrue(ns["promoted"])
                else:
                    with self.assertRaisesRegex(RuntimeError, "No approved cash forecast model"):
                        exec(compile(PROMOTION, str(NOTEBOOK), "exec"), ns)
                    self.assertEqual(ns["_stored"]["cash_forecast_model_registry"][-1]["status"], "Rejected")
                    ns["_candidate"].write.assert_not_called()

    def test_in_sample_holdout_is_deferred_even_when_forced(self):
        ns = run_promotion(105.0, trained_through=WEEKS[-5])
        ns["force_retrain"] = True
        exec(compile(PROMOTION, str(NOTEBOOK), "exec"), ns)
        ns["_fit"].assert_not_called()
        self.assertFalse(ns["promoted"])
        self.assertIn("deferred", ns["promotion_reason"])
        self.assertEqual(ns["artifact"], "existing-artifact")
        self.assertEqual(ns["_stored"], {})

    def test_monthly_cadence_uses_evaluation_not_training_cutoff(self):
        ns = run_promotion(105.0)
        original_table = ns["spark"].table.side_effect
        def recent_evaluation(name):
            frame = original_table(name)
            frame.rows[0]["evaluated_through_week"] = WEEKS[-2]
            return frame
        ns["spark"].table.side_effect = recent_evaluation
        exec(compile(PROMOTION, str(NOTEBOOK), "exec"), ns)
        ns["_fit"].assert_not_called()
        self.assertFalse(ns["retrain"])

    def test_unloadable_incumbent_fails_closed_instead_of_replacing_it(self):
        ns = run_promotion(105.0)
        ns["PipelineModel"].load.side_effect = OSError("missing artifact")
        with self.assertRaisesRegex(RuntimeError, "refusing unvalidated replacement"):
            exec(compile(PROMOTION, str(NOTEBOOK), "exec"), ns)
        ns["_fit"].assert_not_called()
        self.assertEqual(ns["_stored"], {})

    def test_invalid_or_incomplete_evidence_cannot_promote(self):
        gate = helpers()["promotion_metrics"]
        rows = evidence(105.0)
        keys = {(r["entity_id"], r["category"], r["week_start"]) for r in rows}
        cases = [
            (rows[:-1], evidence(140.0), {"SEK": 1.0}),
            (rows + [rows[0]], evidence(140.0), {"SEK": 1.0}),
            (evidence(float("nan")), evidence(140.0), {"SEK": 1.0}),
            (evidence(float("inf")), evidence(140.0), {"SEK": 1.0}),
            (rows, evidence(140.0), {}),
            (rows, evidence(140.0), {"SEK": 0.0}),
            (rows, evidence(140.0), {"SEK": float("nan")}),
        ]
        disagreement = evidence(140.0)
        disagreement[0]["actual_amount_local"] = 101.0
        cases.append((rows, disagreement, {"SEK": 1.0}))
        for candidate, legacy, rates in cases:
            with self.subTest(candidate=candidate[0]["forecast_amount_local"], count=len(candidate), rates=rates):
                with self.assertRaises(RuntimeError):
                    gate(candidate, legacy, evidence(110.0), keys, rates)
        zero_actuals = [{**row, "actual_amount_local": 0.0} for row in rows]
        with self.assertRaisesRegex(RuntimeError, "positive portfolio WAPE"):
            gate(zero_actuals, zero_actuals, zero_actuals, keys, {"SEK": 1.0})

    def test_gate_uses_sek_cash_weighting_not_observation_weighting(self):
        candidate = evidence(100.0, [WEEKS[-1]])
        large = {**candidate[0], "entity_id": "E2", "currency": "EUR",
                 "actual_amount_local": 1000.0, "forecast_amount_local": 1100.0}
        candidate.append(large)
        incumbent = [{**row, "forecast_amount_local": row["actual_amount_local"] * 1.2} for row in candidate]
        keys = {(r["entity_id"], r["category"], r["week_start"]) for r in candidate}
        result = helpers()["promotion_metrics"](candidate, incumbent, incumbent, keys, {"SEK": 1.0, "EUR": 10.0})
        self.assertAlmostEqual(result["model_wape"], 1000 / 10100)
        self.assertTrue(result["promote"])

    def test_portal_headline_uses_active_not_best_candidate_and_cash_weighted_bias(self):
        script = r"""
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
const source = fs.readFileSync(process.argv[1], "utf8");
const helper = source.slice(source.indexOf("function activeForecastMetrics("), source.indexOf("// ---------- pages ----------"));
const sumSource = source.split("\n").find(line => line.startsWith("const sum ="));
vm.runInThisContext(sumSource + "\n" + helper);
const registry = [
  {status: "Rejected", model_version: "Candidate", model_wape: 0.01},
  {status: "Active", model_version: "Incumbent", model_wape: 0.2, legacy_wape: 0.4},
];
const rows = [
  {model_version: "Incumbent", bias: 0.1, actual_abs_sek: 100, observations: 1},
  {model_version: "Incumbent", bias: -0.1, actual_abs_sek: 900, observations: 1},
];
const result = activeForecastMetrics(registry, rows);
assert.equal(result.m, "Incumbent"); assert.equal(result.wape, 0.2);
assert.equal(result.bias, -0.08);
assert.equal(activeForecastMetrics([], rows), null);
assert.equal(activeForecastMetrics(registry, [{model_version: "Incumbent", bias: 0.1}]).bias, null);
assert.throws(() => activeForecastMetrics([...registry, registry[1]], rows), /More than one/);
assert.throws(() => activeForecastMetrics([{status: "Active"}], rows), /no valid WAPE/);
"""
        result = subprocess.run(
            ["node", "-e", script, str(ROOT / "src" / "services" / "treasury_services" / "portal" / "app.js")],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
