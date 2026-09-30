# Governance reconciliation: prove that Silver is complete against independent group control totals.
# Default lakehouse: lh_treasury_governance (Treasury-Governance-PoV)
# Control totals: Files/reference/group_wide/manifest.json (+ optional CSVs for amount checks).
# Group_Wide is a control source only; it is never ingested into Bronze to avoid double counting.

# %% [parameters]
silver_workspace_id = "__SILVER_WORKSPACE_ID__"
silver_lakehouse_id = "__SILVER_LAKEHOUSE_ID__"
silver_run_id = ""
gold_run_id = ""
pipeline_run_id = ""
reference_root = "Files/reference/group_wide"
fail_on_mismatch = True

# %%
import datetime
import json

from pyspark.sql import functions as F
from pyspark.sql.utils import AnalysisException

EXCLUDED = {"data_dictionary", "demo_scenarios", "audit_log"}
AMOUNT_CHECKS = {
    "bank_balances": "closing_balance_sek",
    "ar_open_items": "open_amount_sek",
    "ap_open_items": "open_amount_sek",
    "fx_exposures": "gross_amount_sek",
    "fx_trades": "notional_sek",
    "guarantees": "amount",
}
TOLERANCE = 0.01
run_at = datetime.datetime.now(datetime.timezone.utc)
if isinstance(fail_on_mismatch, str):
    fail_on_mismatch = fail_on_mismatch.strip().lower() in ("1", "true", "yes")


def silver(table):
    path = f"abfss://{silver_workspace_id}@onelake.dfs.fabric.microsoft.com/{silver_lakehouse_id}/Tables/{table}"
    return spark.read.format("delta").load(path)


results = []
try:
    manifest = json.loads(notebookutils.fs.head(f"{reference_root}/manifest.json", 1_000_000))
    control_totals = {t: int(n) for t, n in manifest.get("tables", {}).items() if t not in EXCLUDED}
except Exception as exc:
    control_totals = {}
    results.append(("*", "CONTROL_TOTALS_MISSING", None, None, None, "FAIL", str(exc)[:500]))

quarantine = silver("silver_quarantine")
if silver_run_id:
    quarantine = quarantine.filter(F.col("silver_run_id") == silver_run_id)
else:
    silver_run_id = quarantine.agg(F.max("silver_run_id")).first()[0] or ""
    quarantine = quarantine.filter(F.col("silver_run_id") == silver_run_id)
quarantine_counts = {r["table_name"]: r["n"] for r in quarantine.groupBy("table_name").agg(F.count("*").alias("n")).collect()}

# %% Row-count completeness: Silver + quarantined = group control total
for table, expected in sorted(control_totals.items()):
    try:
        published = silver(f"silver_{table}").count()
    except AnalysisException:
        results.append((table, "ROW_COUNT", float(expected), None, None, "FAIL", "Silver table missing"))
        continue
    quarantined = quarantine_counts.get(table, 0)
    actual = published + quarantined
    status = "PASS" if actual == expected else "FAIL"
    results.append((table, "ROW_COUNT", float(expected), float(actual), float(actual - expected), status,
                    f"published={published}; quarantined={quarantined}"))

# %% Amount completeness against Group_Wide CSVs (optional, when copied to reference_root)
for table, column in AMOUNT_CHECKS.items():
    ref_file = f"{reference_root}/{table}.csv"
    if not notebookutils.fs.exists(ref_file):
        continue
    ref = spark.read.option("header", True).csv(ref_file)
    ref = ref.toDF(*[c.replace("\ufeff", "").strip() for c in ref.columns])
    expected = ref.agg(F.sum(F.col(column).cast("decimal(28,6)"))).first()[0] or 0
    published = silver(f"silver_{table}").agg(F.sum(column)).first()[0] or 0
    held = quarantine.filter(F.col("table_name") == table) \
        .agg(F.sum(F.get_json_object("record_json", f"$.{column}").cast("decimal(28,6)"))).first()[0] or 0
    actual = published + held
    diff = float(actual) - float(expected)
    results.append((table, f"AMOUNT_SUM:{column}", float(expected), float(actual), diff,
                    "PASS" if abs(diff) <= TOLERANCE else "FAIL", f"quarantined_amount={float(held)}"))

# %%
recon = spark.createDataFrame(
    results,
    "table_name string, check_name string, expected double, actual double, difference double, status string, detail string",
).withColumn("silver_run_id", F.lit(silver_run_id)).withColumn("gold_run_id", F.lit(gold_run_id or None).cast("string")) \
 .withColumn("pipeline_run_id", F.lit(pipeline_run_id or None).cast("string")) \
 .withColumn("checked_at_utc", F.lit(run_at).cast("timestamp"))
recon.write.format("delta").mode("append").saveAsTable("recon_results")

failed = [r for r in results if r[5] != "PASS"]
overall = "FAILED_RECONCILIATION" if failed else "SUCCEEDED"
spark.createDataFrame(
    [(pipeline_run_id or None, silver_run_id, gold_run_id or None, len(results), len(failed), overall)],
    "pipeline_run_id string, silver_run_id string, gold_run_id string, checks long, failed_checks long, outcome string",
).withColumn("recorded_at_utc", F.lit(run_at).cast("timestamp")) \
 .write.format("delta").mode("append").saveAsTable("pipeline_run_audit")

print(json.dumps({"outcome": overall, "checks": len(results), "failed": failed}, default=str, indent=2))
if failed and fail_on_mismatch:
    raise RuntimeError(f"Reconciliation failed for {len(failed)} check(s); Gold must not be trusted for this run.")

notebookutils.notebook.exit(overall)
