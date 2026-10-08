# Bronze ingestion: land one regional source package as raw, append-only Delta tables.
# Default lakehouse: lh_treasury_bronze (Treasury-Bronze-PoV)
#
# Landing contract (populated by the upstream source extract, not by this notebook):
#   Files/landing/{region}/{load_date:yyyy-MM-dd}/{table}.csv
#   Files/landing/{region}/{load_date:yyyy-MM-dd}/manifest.json   (optional control totals)

# %% [parameters]
region = "Europe"
load_date = ""
batch_id = ""
landing_root = "Files/landing"

# %%
import datetime
import json
import uuid

from pyspark.sql import functions as F

TABLES = json.loads(r'''__TABLES_JSON__''')
REGIONS = ("Europe", "MEA", "Asia")

if region not in REGIONS:
    raise ValueError(f"Unsupported region '{region}'. Expected one of {REGIONS}.")

region_root = f"{landing_root}/{region}"
if not load_date:
    folders = sorted(item.name.rstrip("/") for item in notebookutils.fs.ls(region_root) if item.isDir)
    if not folders:
        raise FileNotFoundError(f"No load folders found under {region_root}.")
    load_date = folders[-1]

batch_path = f"{region_root}/{load_date}"
ingested_at = datetime.datetime.now(datetime.timezone.utc)
batch_id = batch_id or f"{region}-{load_date}-{ingested_at:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"

manifest = {}
try:
    manifest = json.loads(notebookutils.fs.head(f"{batch_path}/manifest.json", 1_000_000))
except Exception:
    print(f"No manifest.json in {batch_path}; row-count control check skipped, default CSV format assumed.")
control_totals = manifest.get("tables", {})
source_format = manifest.get("format", {})
delimiter = source_format.get("delimiter", ",")
encoding = {"utf-8-sig": "UTF-8"}.get(source_format.get("encoding", "utf-8").lower(), source_format.get("encoding", "UTF-8"))

# %%
log_rows = []
for table in TABLES:
    source_file = f"{batch_path}/{table}.csv"
    if not notebookutils.fs.exists(source_file):
        log_rows.append((table, source_file, 0, control_totals.get(table), "MISSING_FILE"))
        continue

    # Bronze keeps values exactly as extracted (no trimming or typing); only the file format is interpreted.
    raw = (
        spark.read.option("header", True)
        .option("inferSchema", False)
        .option("multiLine", True)
        .option("escape", '"')
        .option("sep", delimiter)
        .option("encoding", encoding)
        .option("ignoreLeadingWhiteSpace", False)
        .option("ignoreTrailingWhiteSpace", False)
        .csv(source_file)
    )
    raw = raw.toDF(*[c.replace("\ufeff", "").strip() for c in raw.columns])
    data_cols = raw.columns

    bronze = raw.select(
        "*",
        F.col("_metadata.file_path").alias("_source_file"),
        F.lit(region).alias("_source_region"),
        F.lit(load_date).cast("date").alias("_load_date"),
        F.lit(batch_id).alias("_batch_id"),
        F.lit(ingested_at).cast("timestamp").alias("_ingested_at_utc"),
        F.sha2(F.concat_ws("||", *[F.coalesce(F.col(c), F.lit("")) for c in data_cols]), 256).alias("_row_hash"),
    )

    (
        bronze.write.format("delta")
        .mode("append")
        .option("mergeSchema", "true")
        .partitionBy("_source_region")
        .saveAsTable(f"bronze_{table}")
    )

    rows = bronze.count()
    expected = control_totals.get(table)
    status = "LOADED" if expected is None or int(expected) == rows else "ROW_COUNT_MISMATCH"
    log_rows.append((table, source_file, rows, expected, status))

log_df = spark.createDataFrame(
    [(batch_id, region, load_date, t, f, r, e, s) for t, f, r, e, s in log_rows],
    "batch_id string, source_region string, load_date string, table_name string, source_file string, "
    "rows_loaded long, expected_rows long, status string",
).withColumn("ingested_at_utc", F.lit(ingested_at).cast("timestamp"))
log_df.write.format("delta").mode("append").saveAsTable("bronze_ingestion_log")

failures = [r for r in log_rows if r[4] != "LOADED"]
print(json.dumps({"batch_id": batch_id, "tables": len(log_rows), "failures": failures}, default=str, indent=2))
if failures:
    raise RuntimeError(f"Bronze batch {batch_id} completed with {len(failures)} control failure(s).")

notebookutils.notebook.exit(batch_id)
