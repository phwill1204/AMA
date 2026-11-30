# Cash forecast machine learning: point-in-time training, rolling backtest and 13-week batch scoring.
# Default lakehouse: lh_treasury_gold (Treasury-Gold-PoV)
# Reads Silver actual cash-flow history. The model never receives future actuals or the legacy forecast as features.

# %% [parameters]
silver_workspace_id = "__SILVER_WORKSPACE_ID__"
silver_lakehouse_id = "__SILVER_LAKEHOUSE_ID__"
gold_workspace_id = "__GOLD_WORKSPACE_ID__"
gold_lakehouse_id = "__GOLD_LAKEHOUSE_ID__"
silver_run_id = ""
as_of_date = ""
force_retrain = False
retrain_after_days = 28
forecast_horizon_weeks = 13
backtest_weeks = 13

# %%
import datetime
import json
import math
import uuid
from collections import defaultdict

from py4j.protocol import Py4JJavaError
from pyspark.ml import Pipeline, PipelineModel
from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler
from pyspark.ml.regression import GBTRegressor
from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql.types import (
    BooleanType,
    DateType,
    DoubleType,
    IntegerType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

run_at = datetime.datetime.now(datetime.timezone.utc)
gold_run_id = f"forecast-{run_at:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"
LAGS = (1, 2, 4, 13, 52)
NUMERIC_FEATURES = [
    "lag_1", "lag_2", "lag_4", "lag_13", "lag_52",
    "rolling_4", "rolling_13", "week_sin", "week_cos", "series_age",
]


def silver(table):
    path = f"abfss://{silver_workspace_id}@onelake.dfs.fabric.microsoft.com/{silver_lakehouse_id}/Tables/silver_{table}"
    return spark.read.format("delta").load(path)


def model_path(version):
    return (
        f"abfss://{gold_workspace_id}@onelake.dfs.fabric.microsoft.com/"
        f"{gold_lakehouse_id}/Files/models/cash_forecast/{version}"
    )


def table_exists(name):
    return spark.catalog.tableExists(name)


def publish(name, frame, description):
    out = (
        frame.withColumn("as_of_date", F.lit(as_of_date).cast("date"))
        .withColumn("gold_run_id", F.lit(gold_run_id))
        .withColumn("source_silver_run_id", F.lit(silver_run_id or None).cast("string"))
        .withColumn("published_at_utc", F.lit(run_at).cast("timestamp"))
    )
    out.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(name)
    return {"table": name, "rows": out.count(), "description": description}


def signed_log(value):
    return math.log1p(abs(float(value)))


def feature_record(entity_id, category, currency, week, values, label=None):
    if len(values) < max(LAGS):
        return None
    magnitudes = [abs(float(v)) for v in values]
    week_number = week.isocalendar().week
    record = {
        "entity_id": entity_id,
        "category": category,
        "currency": currency,
        "week_start": week,
        "lag_1": math.log1p(magnitudes[-1]),
        "lag_2": math.log1p(magnitudes[-2]),
        "lag_4": math.log1p(magnitudes[-4]),
        "lag_13": math.log1p(magnitudes[-13]),
        "lag_52": math.log1p(magnitudes[-52]),
        "rolling_4": math.log1p(sum(magnitudes[-4:]) / 4),
        "rolling_13": math.log1p(sum(magnitudes[-13:]) / 13),
        "week_sin": math.sin(2 * math.pi * week_number / 52),
        "week_cos": math.cos(2 * math.pi * week_number / 52),
        "series_age": float(len(values)),
    }
    if label is not None:
        record["label"] = signed_log(label)
    return record


FEATURE_SCHEMA = StructType([
    StructField("entity_id", StringType(), False),
    StructField("category", StringType(), False),
    StructField("currency", StringType(), False),
    StructField("week_start", DateType(), False),
    *[StructField(name, DoubleType(), False) for name in NUMERIC_FEATURES],
    StructField("label", DoubleType(), True),
])


def feature_frame(records, with_label):
    fields = FEATURE_SCHEMA.fields if with_label else FEATURE_SCHEMA.fields[:-1]
    return spark.createDataFrame(records, StructType(fields))


def training_records(series, before_week=None):
    records = []
    for (entity_id, category), points in series.items():
        values = []
        for week, actual, currency in points:
            if before_week is not None and week >= before_week:
                break
            record = feature_record(entity_id, category, currency, week, values, actual)
            if record:
                records.append(record)
            values.append(actual)
    return records


def fit_model(records):
    train = feature_frame(records, True)
    entity_index = StringIndexer(
        inputCol="entity_id", outputCol="entity_index", handleInvalid="keep", stringOrderType="alphabetAsc"
    )
    category_index = StringIndexer(
        inputCol="category", outputCol="category_index", handleInvalid="keep", stringOrderType="alphabetAsc"
    )
    encoder = OneHotEncoder(
        inputCols=["entity_index", "category_index"],
        outputCols=["entity_vector", "category_vector"],
        handleInvalid="keep",
    )
    assembler = VectorAssembler(
        inputCols=NUMERIC_FEATURES + ["entity_vector", "category_vector"],
        outputCol="features",
        handleInvalid="error",
    )
    regressor = GBTRegressor(
        featuresCol="features",
        labelCol="label",
        predictionCol="prediction_log",
        maxIter=45,
        maxDepth=5,
        stepSize=0.05,
        subsamplingRate=0.9,
        seed=410926,
    )
    return Pipeline(stages=[entity_index, category_index, encoder, assembler, regressor]).fit(train), train


def sign_for(category):
    return 1 if category == "Customer receipts" else -1


def score_horizon(model, seed_series, weeks):
    histories = {key: [amount for _, amount, _ in points] for key, points in seed_series.items()}
    currencies = {key: points[-1][2] for key, points in seed_series.items()}
    results = []
    for horizon_week, week in enumerate(weeks, 1):
        records = []
        keys = []
        for entity_id, category in sorted(histories):
            record = feature_record(
                entity_id, category, currencies[(entity_id, category)], week, histories[(entity_id, category)]
            )
            if record:
                records.append(record)
                keys.append((entity_id, category))
        scored = (
            model.transform(feature_frame(records, False))
            .select("entity_id", "category", "currency", "prediction_log")
            .collect()
        )
        predictions = {}
        for row in scored:
            key = (row["entity_id"], row["category"])
            amount = sign_for(row["category"]) * math.expm1(max(0.0, float(row["prediction_log"])))
            predictions[key] = amount
            histories[key].append(amount)
            results.append({
                "entity_id": row["entity_id"],
                "category": row["category"],
                "currency": row["currency"],
                "week_start": week,
                "horizon_week": horizon_week,
                "forecast_amount_local": amount,
            })
        missing = set(keys) - set(predictions)
        if missing:
            raise RuntimeError(f"Model did not score {len(missing)} series for {week}: {sorted(missing)[:3]}")
    return results


def seed_before(series, cutoff):
    return {
        key: [point for point in points if point[0] < cutoff]
        for key, points in series.items()
    }


def evaluation_window(history_weeks, trained_through_week, window_size):
    if window_size < 1:
        raise RuntimeError("The backtest window must contain at least one week.")
    unseen = [
        week for week in history_weeks
        if trained_through_week is None or week > trained_through_week
    ]
    if len(unseen) < window_size:
        return []
    weeks = unseen[-window_size:]
    if any(right - left != datetime.timedelta(days=7) for left, right in zip(weeks, weeks[1:])):
        raise RuntimeError("The promotion holdout must contain consecutive weekly actuals.")
    return weeks


def promotion_metrics(candidate, legacy, incumbent, expected_keys, rate_map):
    def indexed(rows):
        result = {}
        for row in rows:
            key = (row["entity_id"], row["category"], row["week_start"])
            if key in result:
                raise RuntimeError(f"Duplicate promotion evidence for {key}.")
            result[key] = row
        if set(result) != expected_keys:
            raise RuntimeError("Promotion requires complete, matching entity/category/week coverage.")
        return result

    candidate_by_key = indexed(candidate)
    comparisons = [indexed(legacy)]
    if incumbent is not None:
        comparisons.append(indexed(incumbent))
    denominator = 0.0
    errors = [0.0] * (1 + len(comparisons))
    for key, row in candidate_by_key.items():
        currency = row["currency"]
        rate = rate_map.get(currency)
        if rate is None or not math.isfinite(rate) or rate <= 0:
            raise RuntimeError(f"Missing or invalid SEK conversion rate for {currency}.")
        actual = float(row["actual_amount_local"])
        if not math.isfinite(actual):
            raise RuntimeError(f"Non-finite actual in promotion evidence for {key}.")
        denominator += abs(actual) * rate
        for index, evidence in enumerate([row] + [comparison[key] for comparison in comparisons]):
            if evidence["currency"] != currency or float(evidence["actual_amount_local"]) != actual:
                raise RuntimeError(f"Promotion comparators disagree on actuals or currency for {key}.")
            if evidence["forecast_origin_date"] > evidence["week_start"]:
                raise RuntimeError(f"Promotion evidence was forecast after its target week for {key}.")
            predicted = float(evidence["forecast_amount_local"])
            if not math.isfinite(predicted):
                raise RuntimeError(f"Non-finite forecast in promotion evidence for {key}.")
            errors[index] += abs(predicted - actual) * rate
    if not math.isfinite(denominator) or denominator <= 0 or not all(math.isfinite(e) for e in errors):
        raise RuntimeError("Promotion requires finite errors and a positive portfolio WAPE denominator.")
    candidate_wape, legacy_wape, *incumbent_wapes = [error / denominator for error in errors]
    incumbent_wape = incumbent_wapes[0] if incumbent_wapes else None
    comparator = legacy_wape if incumbent_wape is None else incumbent_wape
    promote = candidate_wape < comparator
    return {
        "model_wape": candidate_wape,
        "legacy_wape": legacy_wape,
        "incumbent_wape": incumbent_wape,
        "accuracy_improvement_points": (legacy_wape - candidate_wape) * 100,
        "legacy_target_met": (legacy_wape - candidate_wape) * 100 >= 30,
        "promote": promote,
        "promotion_reason": (
            "Candidate has lower WAPE than the incumbent on the same unseen holdout."
            if promote and incumbent_wape is not None else
            "Initial candidate has lower WAPE than the legacy baseline."
            if promote else
            "Candidate does not improve WAPE; current model retained."
            if incumbent_wape is not None else
            "Initial candidate does not improve on the legacy baseline; no model activated."
        ),
    }


def aggregate_errors(rows, model_version, rate_map):
    output = []
    for row in rows:
        actual = float(row["actual_amount_local"])
        predicted = float(row["forecast_amount_local"])
        error = predicted - actual
        rate = rate_map[row["currency"]]
        output.append({
            "forecast_id": (
                f"BT-{model_version.replace(' ', '-')}-{row['entity_id']}-"
                f"{row['week_start']:%Y%m%d}-{row['category'].replace(' ', '-')}"
            ),
            "entity_id": row["entity_id"],
            "forecast_origin_date": row["forecast_origin_date"],
            "week_start": row["week_start"],
            "horizon_week": int(row["horizon_week"]),
            "category": row["category"],
            "model_version": model_version,
            "currency": row["currency"],
            "forecast_amount_local": predicted,
            "actual_amount_local": actual,
            "error_local": error,
            "abs_error_local": abs(error),
            "abs_pct_error": abs(error) / max(abs(actual), 1.0),
            "actual_amount_sek": actual * rate,
            "error_sek": error * rate,
            "abs_error_sek": abs(error) * rate,
            "confidence": row.get("confidence"),
        })
    return output


def readable_driver(name):
    labels = {
        "lag_1": "Previous week",
        "lag_2": "Two weeks earlier",
        "lag_4": "Four weeks earlier",
        "lag_13": "Same point last quarter",
        "lag_52": "Same week last year",
        "rolling_4": "Recent four-week average",
        "rolling_13": "Recent thirteen-week average",
        "week_sin": "Annual seasonal pattern",
        "week_cos": "Annual seasonal pattern",
        "series_age": "Available history",
    }
    if name.startswith("entity_vector"):
        return "Location history"
    if name.startswith("category_vector"):
        return "Cash-flow category"
    return labels.get(name, name)


def driver_rows(model, train):
    transformed = model.transform(train.limit(1))
    attrs = transformed.schema["features"].metadata.get("ml_attr", {}).get("attrs", {})
    by_index = {}
    for group in attrs.values():
        for attr in group:
            by_index[int(attr["idx"])] = attr.get("name", f"feature_{attr['idx']}")
    importances = model.stages[-1].featureImportances
    grouped = defaultdict(float)
    for index, value in enumerate(importances):
        grouped[readable_driver(by_index.get(index, f"feature_{index}"))] += float(value)
    total = sum(grouped.values()) or 1
    return [
        {"driver": name, "importance": value / total, "rank": rank}
        for rank, (name, value) in enumerate(sorted(grouped.items(), key=lambda item: item[1], reverse=True), 1)
    ]


# %% Load point-in-time source data
forecasts = silver("cash_forecasts")
fx_rates = silver("fx_rates")
if not as_of_date:
    as_of_date = str(forecasts.agg(F.max(F.to_date("generated_at_utc"))).first()[0])
as_of_value = datetime.date.fromisoformat(as_of_date)

actual_rows = (
    forecasts.filter(F.col("actual_amount_local").isNotNull())
    .select(
        "entity_id", "category", "currency", "week_start",
        F.col("actual_amount_local").cast("double").alias("actual_amount_local"),
    )
    .dropDuplicates(["entity_id", "category", "week_start"])
    .orderBy("entity_id", "category", "week_start")
    .collect()
)
series = defaultdict(list)
for row in actual_rows:
    series[(row["entity_id"], row["category"])].append(
        (row["week_start"], float(row["actual_amount_local"]), row["currency"])
    )
if len(series) != 300:
    raise RuntimeError(f"Expected 300 entity/category series, found {len(series)}")

history_weeks = sorted({point[0] for points in series.values() for point in points})
if len(history_weeks) < 104:
    raise RuntimeError(f"At least 104 historical weeks are required, found {len(history_weeks)}")
if len(history_weeks) <= backtest_weeks + max(LAGS):
    raise RuntimeError("History is too short for the configured lags and backtest window.")

latest_rate_rows = (
    fx_rates.filter((F.col("rate_date") <= F.lit(as_of_date).cast("date")) & (F.lower("quality_status") == "validated"))
    .withColumn("rn", F.row_number().over(
        Window.partitionBy("base_currency").orderBy(F.col("rate_date").desc())
    ))
    .filter("rn = 1")
    .select("base_currency", F.col("rate_to_sek").cast("double").alias("rate_to_sek"))
    .collect()
)
rate_map = {row["base_currency"]: float(row["rate_to_sek"]) for row in latest_rate_rows}
rate_map["SEK"] = 1.0

# %% Evaluate candidates before changing the active model
active_registry = None
if table_exists("cash_forecast_model_registry"):
    active_registry = (
        spark.table("cash_forecast_model_registry")
        .filter(F.col("status") == "Active")
        .orderBy(F.col("trained_at_utc").desc())
        .first()
    )
latest_actual_week = history_weeks[-1]
retrain = bool(force_retrain) or active_registry is None
if active_registry is not None:
    active_registry = active_registry.asDict()
    evaluated_through = active_registry.get("evaluated_through_week") or active_registry["trained_through_week"]
    age = (latest_actual_week - evaluated_through).days
    retrain = retrain or age >= int(retrain_after_days)
    try:
        approved_model = PipelineModel.load(active_registry["artifact_path"])
    except (OSError, RuntimeError, Py4JJavaError) as exc:
        raise RuntimeError("The active forecast artifact could not be loaded; refusing unvalidated replacement.") from exc

published = []
promoted = False
promotion_reason = "Active model reused; evaluation is not due."
version = active_registry["model_version"] if active_registry is not None else None
artifact = active_registry["artifact_path"] if active_registry is not None else None
holdout = evaluation_window(
    history_weeks,
    active_registry["trained_through_week"] if active_registry is not None else None,
    int(backtest_weeks),
)
if retrain and not holdout:
    promotion_reason = f"Promotion deferred: need {backtest_weeks} actual weeks unseen by the active model."
    print(promotion_reason)
    retrain = False
if retrain:
    # Both artifacts must predate the holdout. Promote the evaluated artifact, never a post-test refit.
    cutoff = holdout[0]
    backtest_weeks_list = holdout
    backtest_records = training_records(series, cutoff)
    backtest_model, backtest_train = fit_model(backtest_records)
    backtest_predictions = score_horizon(backtest_model, seed_before(series, cutoff), backtest_weeks_list)
    actual_lookup = {
        (row["entity_id"], row["category"], row["week_start"]): (
            float(row["actual_amount_local"]), row["currency"]
        )
        for row in actual_rows
    }
    ml_backtest = []
    for prediction in backtest_predictions:
        actual, currency = actual_lookup[
            (prediction["entity_id"], prediction["category"], prediction["week_start"])
        ]
        ml_backtest.append({
            **prediction,
            "currency": currency,
            "forecast_origin_date": cutoff,
            "actual_amount_local": actual,
            "confidence": None,
        })

    incumbent_backtest = None
    if active_registry is not None:
        incumbent_backtest = []
        for prediction in score_horizon(approved_model, seed_before(series, cutoff), backtest_weeks_list):
            actual, currency = actual_lookup[
                (prediction["entity_id"], prediction["category"], prediction["week_start"])
            ]
            incumbent_backtest.append({
                **prediction,
                "currency": currency,
                "forecast_origin_date": cutoff,
                "actual_amount_local": actual,
                "confidence": None,
            })

    legacy_backtest = [
        {
            "entity_id": row["entity_id"],
            "category": row["category"],
            "currency": row["currency"],
            "forecast_origin_date": row["forecast_origin_date"],
            "week_start": row["week_start"],
            "horizon_week": row["horizon_week"],
            "forecast_amount_local": float(row["forecast_amount_local"]),
            "actual_amount_local": float(row["actual_amount_local"]),
            "confidence": float(row["confidence"]) if row["confidence"] is not None else None,
        }
        for row in (
            forecasts.filter(
                (F.col("model_version") == "Legacy spreadsheet")
                & F.col("week_start").isin(backtest_weeks_list)
                & F.col("actual_amount_local").isNotNull()
            )
            .select(
                "entity_id", "category", "currency", "forecast_origin_date", "week_start",
                "horizon_week", "forecast_amount_local", "actual_amount_local", "confidence",
            )
            .collect()
        )
    ]

    candidate_version = f"Fabric ML {as_of_value:%Y%m%d} {gold_run_id}"
    expected_keys = {
        (entity_id, category, week)
        for entity_id, category in series for week in backtest_weeks_list
    }
    metrics = promotion_metrics(ml_backtest, legacy_backtest, incumbent_backtest, expected_keys, rate_map)
    promoted = metrics["promote"]
    promotion_reason = metrics["promotion_reason"]
    print(json.dumps({"candidate_version": candidate_version, **metrics}))
    accuracy_rows = (
        aggregate_errors(legacy_backtest, "Legacy spreadsheet", rate_map)
        + aggregate_errors(ml_backtest, candidate_version, rate_map)
        + (
            aggregate_errors(incumbent_backtest, active_registry["model_version"], rate_map)
            if incumbent_backtest is not None else []
        )
    )
    accuracy_schema = StructType([
        StructField("forecast_id", StringType(), False),
        StructField("entity_id", StringType(), False),
        StructField("forecast_origin_date", DateType(), False),
        StructField("week_start", DateType(), False),
        StructField("horizon_week", IntegerType(), False),
        StructField("category", StringType(), False),
        StructField("model_version", StringType(), False),
        StructField("currency", StringType(), False),
        StructField("forecast_amount_local", DoubleType(), False),
        StructField("actual_amount_local", DoubleType(), False),
        StructField("error_local", DoubleType(), False),
        StructField("abs_error_local", DoubleType(), False),
        StructField("abs_pct_error", DoubleType(), False),
        StructField("actual_amount_sek", DoubleType(), False),
        StructField("error_sek", DoubleType(), False),
        StructField("abs_error_sek", DoubleType(), False),
        StructField("confidence", DoubleType(), True),
    ])
    accuracy = spark.createDataFrame(accuracy_rows, accuracy_schema)
    performance = (
        accuracy.groupBy("model_version", "category")
        .agg(
            F.count("*").alias("observations"),
            (F.sum("abs_error_sek") / F.sum(F.abs("actual_amount_sek"))).alias("wape"),
            F.avg("abs_pct_error").alias("mape"),
            (F.sum("error_sek") / F.sum(F.abs("actual_amount_sek"))).alias("bias"),
            F.sum(F.abs("actual_amount_sek")).alias("actual_abs_sek"),
        )
    )

    candidate_artifact = None
    if promoted:
        candidate_artifact = model_path(candidate_version.replace(" ", "_"))
        backtest_model.write().save(candidate_artifact)
        approved_model = backtest_model
        version = candidate_version
        artifact = candidate_artifact
    registry_schema = StructType([
        StructField("model_version", StringType(), False),
        StructField("algorithm", StringType(), False),
        StructField("status", StringType(), False),
        StructField("trained_through_week", DateType(), False),
        StructField("training_rows", IntegerType(), False),
        StructField("backtest_rows", IntegerType(), False),
        StructField("backtest_weeks", IntegerType(), False),
        StructField("model_wape", DoubleType(), False),
        StructField("legacy_wape", DoubleType(), False),
        StructField("accuracy_improvement_points", DoubleType(), False),
        StructField("artifact_path", StringType(), True),
        StructField("feature_contract", StringType(), False),
        StructField("trained_at_utc", TimestampType(), False),
        StructField("evaluation_start_week", DateType(), True),
        StructField("evaluated_through_week", DateType(), True),
        StructField("incumbent_wape", DoubleType(), True),
        StructField("legacy_target_met", BooleanType(), True),
        StructField("promotion_reason", StringType(), True),
    ])
    registry_rows = []
    if table_exists("cash_forecast_model_registry"):
        registry_columns = [field.name for field in registry_schema.fields]
        for old in spark.table("cash_forecast_model_registry").collect():
            old_row = {name: old.asDict().get(name) for name in registry_columns}
            if promoted and old_row["status"] == "Active":
                old_row["status"] = "Retired"
            elif not promoted and old_row["status"] == "Active":
                old_row.update({
                    "model_wape": metrics["incumbent_wape"],
                    "legacy_wape": metrics["legacy_wape"],
                    "accuracy_improvement_points": (
                        metrics["legacy_wape"] - metrics["incumbent_wape"]
                    ) * 100,
                    "legacy_target_met": (
                        metrics["legacy_wape"] - metrics["incumbent_wape"]
                    ) * 100 >= 30,
                    "evaluation_start_week": cutoff,
                    "evaluated_through_week": backtest_weeks_list[-1],
                    "promotion_reason": promotion_reason,
                })
            registry_rows.append(old_row)
    registry_rows.append({
        "model_version": candidate_version,
        "algorithm": "Spark ML gradient-boosted regression",
        "status": "Active" if promoted else "Rejected",
        "trained_through_week": max(week for week in history_weeks if week < cutoff),
        "training_rows": len(backtest_records),
        "backtest_rows": len(ml_backtest),
        "backtest_weeks": int(backtest_weeks),
        "model_wape": metrics["model_wape"],
        "legacy_wape": metrics["legacy_wape"],
        "accuracy_improvement_points": metrics["accuracy_improvement_points"],
        "artifact_path": candidate_artifact,
        "feature_contract": json.dumps(NUMERIC_FEATURES + ["entity_id", "category"]),
        "trained_at_utc": run_at.replace(tzinfo=None),
        "evaluation_start_week": cutoff,
        "evaluated_through_week": backtest_weeks_list[-1],
        "incumbent_wape": metrics["incumbent_wape"],
        "legacy_target_met": metrics["legacy_target_met"],
        "promotion_reason": promotion_reason,
    })
    registry = spark.createDataFrame(registry_rows, registry_schema)

    driver_schema = StructType([
        StructField("driver", StringType(), False),
        StructField("importance", DoubleType(), False),
        StructField("rank", IntegerType(), False),
    ])
    published.append(publish(
        "fact_cash_forecast_accuracy", accuracy,
        "Common-window backtest evidence for the candidate, incumbent and legacy baseline.",
    ))
    published.append(publish(
        "agg_forecast_model_accuracy", performance,
        "SEK-normalised WAPE, MAPE and bias by method and cash-flow category.",
    ))
    published.append(publish(
        "cash_forecast_model_registry", registry,
        "Model history, promotion decisions, training cutoffs and backtest evidence.",
    ))
    if promoted:
        drivers = spark.createDataFrame(driver_rows(approved_model, backtest_train), driver_schema) \
            .withColumn("model_version", F.lit(version))
        published.append(publish(
            "cash_forecast_model_driver", drivers,
            "Global feature importance for explaining the approved model's main drivers.",
        ))

if version is None:
    raise RuntimeError(f"No approved cash forecast model is available. {promotion_reason}")

# %% Score the next 13 weeks with the approved model
forecast_start = max(as_of_value - datetime.timedelta(days=as_of_value.weekday()), latest_actual_week + datetime.timedelta(days=7))
future_weeks = [forecast_start + datetime.timedelta(weeks=i) for i in range(int(forecast_horizon_weeks))]
future = score_horizon(approved_model, series, future_weeks)

accuracy_by_category = {}
if table_exists("fact_cash_forecast_accuracy"):
    error_rows = (
        spark.table("fact_cash_forecast_accuracy")
        .filter(F.col("model_version") == version)
        .groupBy("category")
        .agg(F.expr("percentile_approx(abs_pct_error, 0.80)").alias("error_band"))
        .collect()
    )
    accuracy_by_category = {row["category"]: min(0.5, max(0.05, float(row["error_band"]))) for row in error_rows}

forecast_rows = []
for row in future:
    amount = float(row["forecast_amount_local"])
    rate = rate_map.get(row["currency"], 1.0)
    band = accuracy_by_category.get(row["category"], 0.15)
    lower = amount * (1 + band) if amount < 0 else amount * (1 - band)
    upper = amount * (1 - band) if amount < 0 else amount * (1 + band)
    forecast_rows.append({
        "forecast_id": f"ML-{row['entity_id']}-{row['week_start']:%Y%m%d}-{row['category'].replace(' ', '-')}",
        "entity_id": row["entity_id"],
        "forecast_origin_date": as_of_value,
        "week_start": row["week_start"],
        "horizon_week": row["horizon_week"],
        "category": row["category"],
        "model_version": version,
        "currency": row["currency"],
        "forecast_amount_local": amount,
        "forecast_lower_local": min(lower, upper),
        "forecast_upper_local": max(lower, upper),
        "forecast_amount_sek": amount * rate,
        "forecast_lower_sek": min(lower, upper) * rate,
        "forecast_upper_sek": max(lower, upper) * rate,
        "confidence": 1 - band,
        "is_machine_learning": True,
    })

forecast_schema = StructType([
    StructField("forecast_id", StringType(), False),
    StructField("entity_id", StringType(), False),
    StructField("forecast_origin_date", DateType(), False),
    StructField("week_start", DateType(), False),
    StructField("horizon_week", IntegerType(), False),
    StructField("category", StringType(), False),
    StructField("model_version", StringType(), False),
    StructField("currency", StringType(), False),
    StructField("forecast_amount_local", DoubleType(), False),
    StructField("forecast_lower_local", DoubleType(), False),
    StructField("forecast_upper_local", DoubleType(), False),
    StructField("forecast_amount_sek", DoubleType(), False),
    StructField("forecast_lower_sek", DoubleType(), False),
    StructField("forecast_upper_sek", DoubleType(), False),
    StructField("confidence", DoubleType(), False),
    StructField("is_machine_learning", BooleanType(), False),
])
published.append(publish(
    "fact_cash_forecast_13_week",
    spark.createDataFrame(forecast_rows, forecast_schema),
    "Approved machine-learning cash forecast by location, category and week with an empirical uncertainty range.",
))

mssparkutils.notebook.exit(json.dumps({
    "gold_run_id": gold_run_id,
    "model_version": version,
    "retrained": retrain,
    "promoted": promoted,
    "promotion_reason": promotion_reason,
    "forecast_rows": len(forecast_rows),
    "tables": published,
}))
