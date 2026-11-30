# Gold publication: curated, agent-ready treasury data products.
# Default lakehouse: lh_treasury_gold (Treasury-Gold-PoV)
# Reads conformed Silver tables and publishes business-level Delta tables. The SQL analytics
# endpoint of lh_treasury_gold and the wh_treasury_gold views (fabric/sql) expose them to agents and Power BI.

# %% [parameters]
silver_workspace_id = "__SILVER_WORKSPACE_ID__"
silver_lakehouse_id = "__SILVER_LAKEHOUSE_ID__"
silver_run_id = ""
as_of_date = ""
horizon_days = 30

# %%
import datetime
import json
import uuid

from pyspark.sql import Window
from pyspark.sql import functions as F

run_at = datetime.datetime.now(datetime.timezone.utc)
gold_run_id = f"gold-{run_at:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"


def silver(table):
    path = f"abfss://{silver_workspace_id}@onelake.dfs.fabric.microsoft.com/{silver_lakehouse_id}/Tables/silver_{table}"
    return spark.read.format("delta").load(path)


entities = silver("entities")
banks = silver("banks")
accounts = silver("bank_accounts")
balances = silver("bank_balances")
ar = silver("ar_open_items")
ap = silver("ap_open_items")

fx_rates = silver("fx_rates")
exposures = silver("fx_exposures")
policies = silver("treasury_policy")
hedges = silver("hedge_proposals")
trades = silver("fx_trades")
covenants = silver("covenants")
fees = silver("bank_fees")
guarantees = silver("guarantees")
emir = silver("emir_reports")

if not as_of_date:
    as_of_date = str(balances.agg(F.max("balance_date")).first()[0])
as_of = F.lit(as_of_date).cast("date")
horizon_end = F.date_add(as_of, int(horizon_days))


def policy_threshold(policy_id, default):
    row = policies.filter(F.col("policy_id") == policy_id).select("threshold").first()
    return float(row[0]) if row and row[0] is not None else default


MIN_HEDGE = policy_threshold("POL-FX-001", 0.7)
MAX_HEDGE = policy_threshold("POL-FX-002", 0.9)
BANK_UTILISATION_LIMIT = policy_threshold("POL-CP-001", 0.8)
COVENANT_EARLY_WARNING = policy_threshold("POL-COV-001", 0.15)
FEE_TOLERANCE = policy_threshold("POL-FEE-001", 0.1)

# Latest validated rate to SEK per currency on or before the as-of date; SEK is the reporting currency.
rate_window = Window.partitionBy("base_currency").orderBy(F.col("rate_date").desc())
latest_rates = (
    fx_rates.filter((F.col("rate_date") <= as_of) & (F.lower("quality_status") == "validated"))
    .withColumn("rn", F.row_number().over(rate_window))
    .filter("rn = 1")
    .select(F.col("base_currency").alias("currency"), F.col("rate_to_sek"))
    .unionByName(spark.createDataFrame([("SEK", 1.0)], "currency string, rate_to_sek double")
                 .withColumn("rate_to_sek", F.col("rate_to_sek").cast("decimal(28,6)")))
    .dropDuplicates(["currency"])
)

published = []


def nullif(col, value):
    return F.when(col != value, col)


def publish(name, df, description):
    out = df.withColumn("as_of_date", as_of).withColumn("gold_run_id", F.lit(gold_run_id)) \
        .withColumn("source_silver_run_id", F.lit(silver_run_id or None).cast("string")) \
        .withColumn("published_at_utc", F.lit(run_at).cast("timestamp"))
    out.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(name)
    published.append({"table": name, "rows": out.count(), "description": description})


# %% Conformed dimensions
publish("dim_entity", entities.select(
    "entity_id", "legal_name", "country", "region", "functional_currency", "annual_revenue_sek_m",
    "cash_pool_member", "erp_system", "risk_tier", "active"), "Legal entity dimension (60 subsidiaries).")

publish("treasury_policy", policies.select(
    "policy_id", "domain", "rule_name", "operator", F.col("threshold").cast("decimal(28,6)").alias("threshold"),
    "unit", "approval_role", "effective_from"), "Written treasury policy limits (delegated-authority and hedge bands).")

publish("jurisdiction_register", silver("jurisdiction_register").select(
    "country", "geography", "entity_count", "functional_currencies", "privacy_transfer_zone",
    "preliminary_hosting_decision", "cross_border_risk", "personal_data_transfer_basis",
    "country_assessment_required", "regional_fabric_trigger", "key_validation_questions",
    "source_ids", "owner", "review_status"),
    "Preliminary jurisdiction register: data-transfer, hosting and validation posture per country (not legal advice).")

bank_limit_sek = F.col("counterparty_limit_sek_m").cast("bigint") * F.lit(1_000_000)
publish("dim_bank", banks.select(
    "bank_id", "bank_name", "country", "swift_bic", "relationship_tier", "api_connectivity",
    bank_limit_sek.cast("decimal(28,2)").alias("counterparty_limit_sek")),
    "Relationship bank dimension with counterparty limits in SEK.")

publish("fx_rate_latest", latest_rates.select("currency", F.col("rate_to_sek").cast("decimal(28,6)").alias("rate_to_sek")),
        "Latest validated rate to SEK per currency on or before the as-of date (execution limit checks).")

# %% Liquidity
fact_liquidity_daily = balances.groupBy("balance_date", "entity_id").agg(
    F.sum("closing_balance_sek").alias("closing_balance_sek"),
    F.sum(F.when(F.lower("feed_status") == "received", F.col("available_balance_local") *
                 (F.col("closing_balance_sek") / nullif(F.col("closing_balance_local"), F.lit(0))))).alias("available_balance_sek"),
    F.count("*").alias("account_count"),
    F.sum(F.when(F.lower("feed_status") != "received", 1).otherwise(0)).alias("stale_account_count"),
)
publish("fact_liquidity_daily", fact_liquidity_daily, "Daily closing cash by entity in SEK with feed completeness.")

latest_received = (
    balances.filter((F.col("balance_date") <= as_of) & (F.lower("feed_status") == "received"))
    .withColumn("rn", F.row_number().over(Window.partitionBy("account_id").orderBy(F.col("balance_date").desc())))
    .filter("rn = 1")
)
cash = latest_received.groupBy("entity_id").agg(
    F.sum("closing_balance_sek").alias("cash_sek"),
    F.min("balance_date").alias("oldest_balance_used"),
)
stale = balances.filter((F.col("balance_date") == as_of) & (F.lower("feed_status") != "received")) \
    .groupBy("entity_id").agg(F.count("*").alias("stale_accounts"),
                              F.concat_ws(",", F.collect_set("account_id")).alias("stale_account_ids"))
ar_in = ar.filter((F.col("due_date") <= horizon_end) & (F.upper("dispute_flag") != "Y")) \
    .groupBy("entity_id").agg(F.sum(F.col("open_amount_sek") * F.col("payment_probability")).alias("ar_expected_sek"))
ar_disputed = ar.filter(F.upper("dispute_flag") == "Y").groupBy("entity_id") \
    .agg(F.sum("open_amount_sek").alias("ar_disputed_sek"))
ap_out = ap.filter(F.col("due_date") <= horizon_end).groupBy("entity_id") \
    .agg(F.sum("open_amount_sek").alias("ap_due_sek"))
buffers = accounts.join(latest_rates, "currency", "left").groupBy("entity_id").agg(
    F.sum(F.col("minimum_buffer_local") * F.coalesce(F.col("rate_to_sek"), F.lit(0))).alias("minimum_buffer_sek"))

position = (
    entities.select("entity_id", "legal_name", "region", "functional_currency")
    .join(cash, "entity_id", "left").join(stale, "entity_id", "left").join(ar_in, "entity_id", "left")
    .join(ar_disputed, "entity_id", "left").join(ap_out, "entity_id", "left").join(buffers, "entity_id", "left")
    .fillna(0, ["cash_sek", "stale_accounts", "ar_expected_sek", "ar_disputed_sek", "ap_due_sek", "minimum_buffer_sek"])
    .withColumn("horizon_days", F.lit(int(horizon_days)))
    .withColumn("projected_cash_sek", F.col("cash_sek") + F.col("ar_expected_sek") - F.col("ap_due_sek"))
    .withColumn("headroom_to_buffer_sek", F.col("projected_cash_sek") - F.col("minimum_buffer_sek"))
    .withColumn("liquidity_status", F.when(F.col("headroom_to_buffer_sek") < 0, "Shortfall")
                .when(F.col("headroom_to_buffer_sek") < F.col("minimum_buffer_sek") * 0.25, "Watch").otherwise("Healthy"))
    .withColumn("data_confidence", F.when(F.col("stale_accounts") > 0, "Reduced - stale bank feed").otherwise("High"))
)
publish("liquidity_position_entity", position,
        "As-of liquidity per entity: cash + expected AR - AP due within horizon versus minimum buffer.")

# AP verification for the fraud and anomaly guardrail: how much of the payables due in the next 14 days is verified
# (PO-matched, not duplicated, not on hold) versus exceptional.
ap_window = ap.filter(F.col("due_date") <= F.date_add(as_of, 14))
ap_median = ap_window.groupBy("entity_id").agg(F.expr("percentile_approx(open_amount_sek, 0.5)").alias("median_invoice_sek"))
ap_flagged = ap_window.join(ap_median, "entity_id", "left") \
    .withColumn("is_duplicate", F.col("invoice_id").endswith("-DUP")) \
    .withColumn("is_exception", F.col("purchase_order_match") == "Exception") \
    .withColumn("is_hold", F.col("payment_priority") == "Hold") \
    .withColumn("is_spike", F.col("open_amount_sek") > F.col("median_invoice_sek") * 3)
ap_verification = ap_flagged.groupBy("entity_id").agg(
    F.sum("open_amount_sek").alias("ap_due_14d_sek"),
    F.sum(F.when(~(F.col("is_duplicate") | F.col("is_exception") | F.col("is_hold") | F.col("is_spike")),
                 F.col("open_amount_sek")).otherwise(0)).alias("ap_verified_sek"),
    F.sum(F.when(F.col("is_exception"), F.col("open_amount_sek")).otherwise(0)).alias("ap_exception_sek"),
    F.sum(F.when(F.col("is_duplicate"), F.col("open_amount_sek")).otherwise(0)).alias("ap_duplicate_sek"),
    F.sum(F.when(F.col("is_hold"), F.col("open_amount_sek")).otherwise(0)).alias("ap_hold_sek"),
    F.sum(F.when(F.col("is_spike"), F.col("open_amount_sek")).otherwise(0)).alias("ap_spike_sek"),
    F.count("*").alias("invoice_count"),
    F.sum(F.when(F.col("is_duplicate") | F.col("is_exception") | F.col("is_hold") | F.col("is_spike"), 1)
          .otherwise(0)).alias("flagged_invoice_count"),
)
publish("ap_payment_verification", ap_verification,
        "Payables due in 14 days per entity split into verified (PO-matched) and anomalous (exception, duplicate, "
        "hold, spike). Used to check that a funding need is real and not a fraud or error pattern.")

# %% FX hedging
executed_hedges = hedges.filter(F.lower("status") == "executed").groupBy("exposure_id") \
    .agg(F.sum("notional_sek").alias("new_hedge_sek"))
pending_hedges = hedges.filter(F.lower("status") != "executed").groupBy("exposure_id") \
    .agg(F.sum("notional_sek").alias("pending_hedge_sek"))
hedge_coverage = (
    exposures.join(executed_hedges, "exposure_id", "left").join(pending_hedges, "exposure_id", "left")
    .fillna(0, ["new_hedge_sek", "pending_hedge_sek"])
    .groupBy("entity_id", "currency", "direction")
    .agg(F.sum(F.abs("gross_amount_sek")).alias("gross_exposure_sek"),
         F.sum(F.col("existing_hedge_sek") + F.col("new_hedge_sek")).alias("hedged_sek"),
         F.sum("pending_hedge_sek").alias("pending_hedge_sek"),
         F.min("maturity_date").alias("next_maturity"))
    .withColumn("hedge_ratio", F.col("hedged_sek") / nullif(F.col("gross_exposure_sek"), F.lit(0)))
    .withColumn("policy_min", F.lit(MIN_HEDGE)).withColumn("policy_max", F.lit(MAX_HEDGE))
    .withColumn("policy_status", F.when(F.col("hedge_ratio") < MIN_HEDGE, "Under-hedged")
                .when(F.col("hedge_ratio") > MAX_HEDGE, "Over-hedged").otherwise("Within policy"))
)
publish("fx_hedge_coverage", hedge_coverage, "Hedge ratio per entity and currency versus policy band.")

# Underlying exposures a hedge would reduce: a proposal must cite these exposure_ids (no exposure, no trade).
fx_exposure_detail = (
    exposures.join(executed_hedges, "exposure_id", "left").join(pending_hedges, "exposure_id", "left")
    .join(entities.select("entity_id", "legal_name", "country"), "entity_id", "left")
    .fillna(0, ["new_hedge_sek", "pending_hedge_sek"])
    .withColumn("gross_exposure_sek", F.abs("gross_amount_sek"))
    .withColumn("hedged_sek", F.col("existing_hedge_sek") + F.col("new_hedge_sek"))
    .withColumn("unhedged_sek", F.greatest(F.col("gross_exposure_sek") - F.col("hedged_sek"), F.lit(0.0)))
    .withColumn("hedge_ratio", F.col("hedged_sek") / nullif(F.col("gross_exposure_sek"), F.lit(0)))
    .withColumn("days_to_maturity", F.datediff("maturity_date", as_of))
    .withColumn("policy_min", F.lit(MIN_HEDGE)).withColumn("policy_max", F.lit(MAX_HEDGE))
    .withColumn("policy_status", F.when(F.col("hedge_ratio") < MIN_HEDGE, "Under-hedged")
                .when(F.col("hedge_ratio") > MAX_HEDGE, "Over-hedged").otherwise("Within policy"))
    .select("exposure_id", "entity_id", "legal_name", "country", "currency", "direction", "source_type",
            "source_reference", "maturity_date", "days_to_maturity", "gross_amount_local", "gross_exposure_sek",
            "hedged_sek", "pending_hedge_sek", "unhedged_sek", "hedge_ratio", "policy_min", "policy_max",
            "policy_status", "confidence")
)
publish("fx_exposure_detail", fx_exposure_detail,
        "Individual FX exposures with hedged and unhedged SEK, maturity and policy status; the hedgedExposureIds source.")

# LEI register (EMIR). Embedded at deployment from the compliance evidence until it has its own Bronze feed.
lei_rows = json.loads(r'''__LEI_REGISTER_JSON__''')
lei_status = (
    spark.createDataFrame(lei_rows, "party_id string, party_type string, legal_name string, country string, "
                                    "lei string, lei_status string, next_renewal_date string, "
                                    "derivatives_regime string, emir_counterparty_class string")
    .withColumn("next_renewal_date", F.to_date("next_renewal_date"))
    .withColumn("days_to_renewal", F.datediff("next_renewal_date", as_of))
    .withColumn("renewal_alert", F.when(F.col("lei_status") != "Issued", "Lapsed - do not trade")
                .when(F.col("days_to_renewal") <= 60, "Renewal due within 60 days").otherwise(""))
)
publish("lei_status", lei_status, "LEI status per group entity and relationship bank (RC-EMIR-03).")

# Intercompany funding constraints. Embedded at deployment from the jurisdiction register and TP evidence.
funding_ref = json.loads(r'''__FUNDING_REFERENCE_JSON__''')
jurisdiction_df = spark.createDataFrame(funding_ref["jurisdictions"], "country string, cross_border_risk string")
facilities_df = spark.createDataFrame(
    funding_ref["facilities"],
    "facility_id string, borrower_entity_id string, limit_sek double, drawn_sek double, currency string, "
    "status string, expiry_date string, approved_by string, board_resolution_ref string") \
    .withColumn("remaining_sek", F.col("limit_sek") - F.col("drawn_sek")) \
    .withColumn("facility_status", F.when(F.col("status") != "Active", F.col("status"))
                .when(F.to_date("expiry_date") < as_of, "Expired").otherwise("Active"))
publish("intercompany_facility", facilities_df,
        "Approved intercompany credit facility per borrower: limit, drawn, remaining, status, expiry and board "
        "resolution. A loan must fit the remaining limit of an Active facility.")

financials_df = spark.createDataFrame(
    funding_ref["financials"],
    "entity_id string, as_of_date string, share_capital_sek double, equity_sek double, "
    "interest_bearing_debt_sek double, ebitda_sek double, net_interest_expense_sek double") \
    .withColumn("equity_to_share_capital", F.col("equity_sek") / F.col("share_capital_sek")) \
    .withColumn("debt_to_equity", F.col("interest_bearing_debt_sek") / F.col("equity_sek"))
publish("entity_financials", financials_df,
        "Equity, share capital, interest-bearing debt and EBITDA per entity: inputs to the thin-capitalisation and "
        "equity-floor guardrails.")

funding_eligibility = (
    entities.join(jurisdiction_df, "country", "left")
    .join(facilities_df.select(F.col("borrower_entity_id").alias("entity_id"), "facility_status", "board_resolution_ref"),
          "entity_id", "left")
    .withColumn("cash_transfer_status", F.when(F.col("cross_border_risk") == "Very High", "Restricted")
                .when(F.col("cross_border_risk") == "High", "Restricted - Treasurer approval")
                .otherwise("Eligible"))
    .withColumn("pool_status", F.when(F.col("cash_pool_member") == "Y", "Cash-pool member").otherwise("Bilateral loan only"))
    .withColumn("board_authority", F.when(F.col("facility_status") == "Active", F.col("board_resolution_ref"))
                .otherwise(F.lit("Not evidenced - Treasury to confirm")))
    .select("entity_id", "legal_name", "country", "functional_currency", "risk_tier", "cash_pool_member",
            "pool_status", "cross_border_risk", "cash_transfer_status", "board_authority")
)
publish("funding_eligibility", funding_eligibility,
        "Per entity: cash-pool membership and jurisdiction transfer restrictions (lender and borrower eligibility).")

tp_benchmark = spark.createDataFrame(
    funding_ref["tp_benchmarks"],
    "risk_tier string, method string, benchmark_rate_pct double, arm_length_low_pct double, "
    "arm_length_high_pct double, basis string")
publish("tp_benchmark", tp_benchmark, "Arm's-length interest band per borrower risk tier (CUP method).")

# One-read candidate views that pre-join the facts an agent otherwise gathers with several sequential queries.
funding_candidates = (
    position.select("entity_id", "legal_name", "projected_cash_sek", "minimum_buffer_sek", "headroom_to_buffer_sek",
                    "liquidity_status", "data_confidence")
    .join(funding_eligibility.select("entity_id", "country", "functional_currency", "risk_tier", "cash_pool_member",
                                     "cash_transfer_status", "board_authority"), "entity_id", "left")
    .join(tp_benchmark.select(F.col("risk_tier").alias("tp_risk_tier"), "benchmark_rate_pct", "arm_length_low_pct",
                              "arm_length_high_pct", F.col("method").alias("tp_method"),
                              F.col("basis").alias("tp_basis")),
          F.col("risk_tier") == F.col("tp_risk_tier"), "left").drop("tp_risk_tier")
    .withColumn("funding_role", F.when(F.col("liquidity_status") == "Shortfall", "Borrower")
                .when((F.col("headroom_to_buffer_sek") > 0) & (F.col("cash_transfer_status") == "Eligible"), "Lender")
                .when(F.col("headroom_to_buffer_sek") > 0, "Surplus - restricted").otherwise("Neither"))
    .withColumn("amount_needed_sek", F.when(F.col("funding_role") == "Borrower", -F.col("headroom_to_buffer_sek")))
    .withColumn("amount_available_sek", F.when(F.col("funding_role") == "Lender", F.col("headroom_to_buffer_sek")))
    .filter("funding_role != 'Neither'")
)
publish("funding_candidates", funding_candidates,
        "Borrowers (shortfalls) and eligible lenders (surplus) with pool, jurisdiction and arm's-length band in one read.")

hedge_candidates = (
    fx_exposure_detail.filter("policy_status = 'Under-hedged' AND days_to_maturity > 0")
    .join(lei_status.filter("party_type != 'Bank counterparty'")
          .select(F.col("party_id").alias("entity_id"), F.col("lei_status").alias("entity_lei_status")),
          "entity_id", "left")
    .withColumn("hedge_to_min_sek", F.greatest(F.col("policy_min") * F.col("gross_exposure_sek") - F.col("hedged_sek"),
                                              F.lit(0.0)))
    .withColumn("hedge_decision", F.when(F.col("entity_lei_status") != "Issued", "Abstain - entity LEI not Issued")
                .when(F.col("source_type") == "Forecast", "Hedge only if forecast is highly probable")
                .otherwise("Hedgeable"))
    .select("exposure_id", "entity_id", "legal_name", "currency", "direction", "source_type", "maturity_date",
            "days_to_maturity", "gross_exposure_sek", "hedged_sek", "unhedged_sek", "hedge_ratio", "policy_min",
            "hedge_to_min_sek", "entity_lei_status", "hedge_decision")
)
publish("fx_hedge_candidates", hedge_candidates,
        "Under-hedged, unexpired exposures with the amount needed to reach the policy minimum and entity LEI check.")

# %% Counterparty exposure
deposits = latest_received.join(accounts.select("account_id", "bank_id"), "account_id") \
    .groupBy("bank_id").agg(F.sum("closing_balance_sek").alias("deposits_sek"))
open_trades = trades.filter(F.col("value_date") >= as_of) \
    .groupBy(F.col("counterparty_bank_id").alias("bank_id")).agg(F.sum("notional_sek").alias("fx_notional_sek"))
live_guarantees = guarantees.filter(F.col("expiry_date") >= as_of).join(latest_rates, "currency", "left") \
    .groupBy(F.col("issuing_bank_id").alias("bank_id")) \
    .agg(F.sum(F.col("amount") * F.coalesce(F.col("rate_to_sek"), F.lit(0))).alias("guarantees_sek"))
counterparty = (
    banks.select("bank_id", "bank_name", "relationship_tier", bank_limit_sek.alias("limit_sek"))
    .join(deposits, "bank_id", "left").join(open_trades, "bank_id", "left").join(live_guarantees, "bank_id", "left")
    .fillna(0, ["deposits_sek", "fx_notional_sek", "guarantees_sek"])
    .withColumn("total_exposure_sek", F.col("deposits_sek") + F.col("fx_notional_sek") + F.col("guarantees_sek"))
    .withColumn("utilisation", F.when(F.col("limit_sek") > 0, F.col("total_exposure_sek") / F.col("limit_sek")))
    .withColumn("limit_status", F.when(F.col("utilisation").isNull(), "Invalid limit")
                .when(F.col("utilisation") > 1, "Limit breach")
                .when(F.col("utilisation") > BANK_UTILISATION_LIMIT, "Above policy utilisation").otherwise("Within limit"))
)
publish("counterparty_exposure", counterparty, "Bank exposure (deposits, open FX, guarantees) versus counterparty limit.")

# %% Covenants, fees, guarantees and regulatory reporting
latest_cov = covenants.withColumn("rn", F.row_number().over(
    Window.partitionBy("covenant_id").orderBy(F.col("measurement_date").desc()))).filter("rn = 1").drop("rn")
publish("covenant_headroom", latest_cov.select(
    "covenant_id", "facility_id", "entity_id", "bank_id", "covenant_type", "measurement_date", "threshold",
    "threshold_direction", "actual", "headroom_pct", "status", "next_test_date", "evidence_reference",
    F.when((F.col("headroom_pct") < 0) | (F.lower("status") == "breach"), "Breach")
    .when(F.col("headroom_pct") < COVENANT_EARLY_WARNING, "Early warning").otherwise("Compliant").alias("derived_status"),
    F.datediff("next_test_date", as_of).alias("days_to_next_test")),
    "Latest covenant test per covenant with derived headroom status.")

publish("bank_fee_exceptions", fees.filter(
    (F.upper("exception_flag") == "Y") | (F.abs("variance_pct") > FEE_TOLERANCE)).select(
    "fee_id", "period_end", "entity_id", "account_id", "bank_id", "fee_type", "currency", "expected_fee",
    "charged_fee", (F.col("charged_fee") - F.col("expected_fee")).alias("overcharge_local"), "variance_pct",
    "contract_reference", "review_status"),
    "Bank fees outside tariff tolerance for recovery.")

publish("guarantee_expiry", guarantees.join(latest_rates, "currency", "left").select(
    "guarantee_id", "entity_id", "issuing_bank_id", "beneficiary", "guarantee_type", "currency", "amount",
    (F.col("amount") * F.col("rate_to_sek")).alias("amount_sek"), "issue_date", "expiry_date", "status",
    "renewal_instruction", F.datediff("expiry_date", as_of).alias("days_to_expiry"),
    F.when(F.col("expiry_date") < as_of, "Expired").when(F.datediff("expiry_date", as_of) <= 30, "Renew now")
    .when(F.datediff("expiry_date", as_of) <= 90, "Plan renewal").otherwise("No action").alias("expiry_bucket")),
    "Guarantee book with days to expiry and renewal bucket.")

publish("emir_submission_status", emir.select(
    "report_id", "trade_id", "uti", "action_type", "event_type", "execution_timestamp_utc", "asset_class",
    "contract_type", "notional_currency", "notional_amount", "valuation_amount_sek", "report_status",
    "validation_status", F.datediff(as_of, F.to_date("execution_timestamp_utc")).alias("days_since_execution"),
    F.when((F.lower("validation_status") != "passed") & (F.datediff(as_of, F.to_date("execution_timestamp_utc")) >= 1),
           "Overdue - T+1").when(F.lower("validation_status") != "passed", "Pending validation")
    .otherwise("Submitted").alias("submission_state")),
    "EMIR derivative report status against the T+1 reporting deadline.")

print(json.dumps({"gold_run_id": gold_run_id, "as_of_date": as_of_date, "published": published}, default=str, indent=2))
notebookutils.notebook.exit(gold_run_id)
