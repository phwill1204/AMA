# Silver transformation: typed, validated and conformed treasury tables.
# Default lakehouse: lh_treasury_silver (Treasury-Silver-PoV)
# Reads the latest Bronze batch per region, applies data-quality rules, writes silver_* tables,
# quarantines hard failures to silver_quarantine and publishes rule metrics to Governance.

# %% [parameters]
bronze_workspace_id = "__BRONZE_WORKSPACE_ID__"
bronze_lakehouse_id = "__BRONZE_LAKEHOUSE_ID__"
governance_workspace_id = "__GOVERNANCE_WORKSPACE_ID__"
governance_lakehouse_id = "__GOVERNANCE_LAKEHOUSE_ID__"
silver_run_id = ""

# %%
import datetime
import json
import uuid

from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql.utils import AnalysisException

SCHEMA = json.loads(r'''__SCHEMA_JSON__''')
KEYS = json.loads(r'''__KEYS_JSON__''')
SHARED_REFERENCE_TABLES = {"banks", "fx_rates", "treasury_policy"}
TYPE_CASTS = {
    "float": lambda c: F.col(c).cast("decimal(28,6)"),
    "int": lambda c: F.col(c).cast("int"),
    "date": lambda c: F.to_date(F.col(c)),
    "datetime": lambda c: F.to_timestamp(F.col(c)),
}

run_at = datetime.datetime.now(datetime.timezone.utc)
silver_run_id = silver_run_id or f"silver-{run_at:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"


def onelake_table(workspace_id, lakehouse_id, table):
    return f"abfss://{workspace_id}@onelake.dfs.fabric.microsoft.com/{lakehouse_id}/Tables/{table}"


def latest_batch_per_region(df):
    latest = df.groupBy("_source_region").agg(
        F.max(F.struct("_ingested_at_utc", "_batch_id")).alias("latest")
    ).select("_source_region", F.col("latest._batch_id").alias("_batch_id"))
    return df.join(latest, ["_source_region", "_batch_id"], "inner")


def to_quarantine(df, table, data_cols, key_cols, rule_id, severity, reason):
    return df.select(
        F.lit(table).alias("table_name"),
        F.col("_source_region").alias("source_region"),
        F.concat_ws("|", *[F.coalesce(F.col(c).cast("string"), F.lit("<null>")) for c in key_cols]).alias("business_key"),
        F.lit(rule_id).alias("rule_id"),
        F.lit(severity).alias("severity"),
        F.lit(reason).alias("reason"),
        F.to_json(F.struct(*[F.col(c).cast("string").alias(c) for c in data_cols])).alias("record_json"),
        F.col("_batch_id").alias("bronze_batch_id"),
        F.lit(silver_run_id).alias("silver_run_id"),
        F.lit(run_at).cast("timestamp").alias("detected_at_utc"),
    )


def warning_rules(table):
    """Soft rules: rows are kept in Silver and flagged for downstream agents and Gold."""
    rules = {
        "bank_balances": [("STALE_BANK_FEED", F.lower(F.col("feed_status")) != "received")],
        "fx_rates": [("RATE_NOT_VALIDATED", F.lower(F.col("quality_status")) != "validated")],
        "ap_open_items": [("PO_MATCH_EXCEPTION", F.lower(F.col("purchase_order_match")) == "exception")],
        "ar_open_items": [("DISPUTED_RECEIVABLE", F.upper(F.col("dispute_flag")) == "Y")],
        "covenants": [("COVENANT_NOT_COMPLIANT", F.lower(F.col("status")) != "compliant")],
        "bank_fees": [("FEE_EXCEPTION", F.upper(F.col("exception_flag")) == "Y")],
        "guarantees": [("GUARANTEE_EXPIRING", F.lower(F.col("status")).startswith("expiring"))],
        "funding_proposals": [("OUTSIDE_POLICY", F.upper(F.col("within_policy")) == "N")],
    }
    return rules.get(table, [])


# %%
quarantine_frames = []
dq_rows = []
table_summary = []

for table, fields in SCHEMA.items():
    try:
        raw = spark.read.format("delta").load(onelake_table(bronze_workspace_id, bronze_lakehouse_id, f"bronze_{table}"))
    except AnalysisException:
        dq_rows.append((table, "BRONZE_TABLE_PRESENT", "CRITICAL", 0, 1))
        table_summary.append((table, 0, 0, "MISSING_BRONZE"))
        continue

    raw = latest_batch_per_region(raw)
    data_cols = [c for c in raw.columns if not c.startswith("_")]
    key_cols = KEYS.get(table) or [fields[0][0]]
    total_rows = raw.count()

    for c in data_cols:
        raw = raw.withColumn(c, F.when(F.trim(F.col(c)) == "", None).otherwise(F.trim(F.col(c))))

    missing_fields = [f for f, _ in fields if f not in data_cols]
    for f in missing_fields:
        raw = raw.withColumn(f, F.lit(None).cast("string"))
    if missing_fields:
        dq_rows.append((table, "SCHEMA_CONTRACT", "CRITICAL", len(missing_fields), total_rows))

    cast_failed = F.lit(False)
    typed = raw
    for field, dtype in fields:
        if dtype in TYPE_CASTS:
            typed = typed.withColumn(f"__typed_{field}", TYPE_CASTS[dtype](field))
            cast_failed = cast_failed | (F.col(field).isNotNull() & F.col(f"__typed_{field}").isNull())
    key_missing = F.lit(False)
    for k in key_cols:
        key_missing = key_missing | F.col(k).isNull()

    typed = typed.withColumn("__cast_failed", cast_failed).withColumn("__key_missing", key_missing)

    rejected_type = typed.filter("__cast_failed")
    rejected_key = typed.filter("__key_missing AND NOT __cast_failed")
    valid = typed.filter("NOT __cast_failed AND NOT __key_missing")
    for field, dtype in fields:
        if dtype in TYPE_CASTS:
            valid = valid.drop(field).withColumnRenamed(f"__typed_{field}", field)

    if table in SHARED_REFERENCE_TABLES:
        # Every region ships the same group reference data; keep one copy to avoid double counting.
        valid = valid.dropDuplicates(data_cols)

    key_window = Window.partitionBy(*key_cols).orderBy("_source_region", "_ingested_at_utc")
    valid = valid.withColumn("__key_rank", F.row_number().over(key_window))
    rejected_dupe = valid.filter("__key_rank > 1")
    valid = valid.filter("__key_rank = 1")

    rejected_business = None
    if table == "ap_open_items":
        dup_window = Window.partitionBy("entity_id", "supplier_id", "currency", "open_amount_local").orderBy(
            F.length("invoice_id"), "invoice_id"
        )
        valid = valid.withColumn("__dup_rank", F.row_number().over(dup_window))
        rejected_business = valid.filter("__dup_rank > 1")
        valid = valid.filter("__dup_rank = 1")

    checks = [
        (rejected_type, "TYPE_CONVERSION", "HIGH", "Value could not be converted to the contracted data type."),
        (rejected_key, "BUSINESS_KEY_PRESENT", "HIGH", "Business key is missing."),
        (rejected_dupe, "BUSINESS_KEY_UNIQUE", "HIGH", "Duplicate business key; first occurrence retained."),
    ]
    if rejected_business is not None:
        checks.append((rejected_business, "AP_POTENTIAL_DUPLICATE", "HIGH",
                       "Same entity, supplier, currency and amount as an earlier payable; excluded from cash forecasting."))

    quarantined_rows = 0
    for frame, rule_id, severity, reason in checks:
        failed = frame.count()
        dq_rows.append((table, rule_id, severity, failed, total_rows))
        if failed:
            quarantined_rows += failed
            quarantine_frames.append(to_quarantine(frame, table, data_cols, key_cols, rule_id, severity, reason))

    warnings = warning_rules(table)
    warning_exprs = [F.when(cond, F.lit(rule)) for rule, cond in warnings]
    valid = valid.withColumn(
        "dq_warnings",
        F.concat_ws(";", F.array(*warning_exprs)) if warning_exprs else F.lit(None).cast("string"),
    ).withColumn("dq_warnings", F.when(F.col("dq_warnings") == "", None).otherwise(F.col("dq_warnings")))
    for rule, cond in warnings:
        dq_rows.append((table, rule, "WARNING", valid.filter(cond).count(), total_rows))

    contract_cols = [f for f, _ in fields]
    extra_cols = [c for c in data_cols if c not in contract_cols]
    lineage_cols = [] if table in SHARED_REFERENCE_TABLES else [
        F.col("_source_region").alias("source_region"),
        F.col("_batch_id").alias("bronze_batch_id"),
    ]
    silver = valid.select(
        *contract_cols,
        *extra_cols,
        *lineage_cols,
        "dq_warnings",
        F.lit(silver_run_id).alias("silver_run_id"),
        F.lit(run_at).cast("timestamp").alias("silver_processed_at_utc"),
    )
    silver.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"silver_{table}")
    table_summary.append((table, silver.count(), quarantined_rows, "PUBLISHED"))

# %%
quarantine_schema = (
    "table_name string, source_region string, business_key string, rule_id string, severity string, reason string, "
    "record_json string, bronze_batch_id string, silver_run_id string, detected_at_utc timestamp"
)
if quarantine_frames:
    quarantine = quarantine_frames[0]
    for frame in quarantine_frames[1:]:
        quarantine = quarantine.unionByName(frame)
else:
    quarantine = spark.createDataFrame([], quarantine_schema)
quarantine.write.format("delta").mode("append").saveAsTable("silver_quarantine")

dq_df = spark.createDataFrame(
    [(silver_run_id, t, r, s, int(f), int(n)) for t, r, s, f, n in dq_rows],
    "silver_run_id string, table_name string, rule_id string, severity string, failed_rows long, evaluated_rows long",
).withColumn("run_at_utc", F.lit(run_at).cast("timestamp"))
dq_df.write.format("delta").mode("append").save(
    onelake_table(governance_workspace_id, governance_lakehouse_id, "dq_rule_results")
)

print(json.dumps({"silver_run_id": silver_run_id, "tables": table_summary}, default=str, indent=2))
if any(status != "PUBLISHED" for *_, status in table_summary):
    raise RuntimeError("One or more Bronze tables were unavailable; Silver run is incomplete.")

notebookutils.notebook.exit(silver_run_id)
