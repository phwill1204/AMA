"""Agent catalogue: model, instructions and the Gold products each agent may read.

The allowlists are enforced twice: by the agent runner before a tool call and by the control API when the caller
holds the Treasury.Agent role. Data that is not yet published to Gold (transfer-pricing benchmarks,
incident clocks) is out of reach, so the agent must abstain rather than guess.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import ASSETS

@dataclass(frozen=True)
class GoldProduct:
    description: str
    key: str
    filters: tuple[str, ...]
    descending: bool = False


# Mirrors fabric/notebooks/nb_gold_products.py; every row also carries as_of_date and gold_run_id.
GOLD_PRODUCTS: dict[str, GoldProduct] = {
    "dim_entity": GoldProduct(
        "Legal entities: country, region, functional currency, cash-pool membership, ERP and risk tier.",
        "entity_id", ("entity_id", "country", "region")),
    "treasury_policy": GoldProduct(
        "Written policy limits (delegated-authority limits, hedge bands, utilisation); read by the control plane only.",
        "policy_id", ("policy_id", "domain")),
    "jurisdiction_register": GoldProduct(
        "Preliminary per-country data-transfer, hosting and validation posture (read-only reference; not legal advice).",
        "country", ("country", "geography", "cross_border_risk", "country_assessment_required")),
    "dim_bank": GoldProduct(
        "Relationship banks: country, SWIFT BIC, tier, API connectivity and counterparty limit in SEK.",
        "bank_id", ("bank_id", "country")),
    "fx_rate_latest": GoldProduct(
        "Latest validated FX rate to SEK per currency (used by the pre-execution validator for limit checks).",
        "currency", ("currency",)),
    "fact_liquidity_daily": GoldProduct(
        "Daily closing and available cash per entity in SEK, with stale bank-feed counts.",
        "entity_id", ("entity_id",)),
    "liquidity_position_entity": GoldProduct(
        "As-of liquidity per entity: cash + expected receivables - payables due, versus minimum buffer "
        "(Healthy, Watch or Shortfall) and data confidence. Rows come back worst headroom first.",
        "headroom_to_buffer_sek", ("entity_id", "region", "liquidity_status")),
    "fact_cash_forecast_accuracy": GoldProduct(
        "Point-in-time 13-week backtest evidence for the legacy spreadsheet and approved Fabric ML model. "
        "Rows come back largest percentage error first.",
        "abs_pct_error", ("entity_id", "category", "model_version"), descending=True),
    "agg_forecast_model_accuracy": GoldProduct(
        "SEK-normalised WAPE, MAPE and bias per forecast model version and category.",
        "model_version", ("model_version", "category")),
    "fact_cash_forecast_13_week": GoldProduct(
        "Approved 13-week machine-learning cash forecast with lower and upper estimates.",
        "week_start", ("entity_id", "category", "model_version")),
    "cash_forecast_model_registry": GoldProduct(
        "Approved model version, artifact, training cutoff and backtest evidence.",
        "trained_at_utc", ("model_version", "status")),
    "cash_forecast_model_driver": GoldProduct(
        "Global feature importance for explaining what drives the approved model.",
        "rank", ("model_version",)),
    "fx_hedge_coverage": GoldProduct(
        "Hedge ratio per entity, currency and direction versus the policy band (Under-hedged, Within policy, "
        "Over-hedged).",
        "entity_id", ("entity_id", "currency", "policy_status")),
    "fx_exposure_detail": GoldProduct(
        "Individual FX exposures (exposure_id, source type, maturity, hedged and unhedged SEK, policy status). "
        "The source of hedgedExposureIds for any hedge proposal.",
        "exposure_id", ("entity_id", "currency", "direction", "policy_status", "source_type")),
    "lei_status": GoldProduct(
        "LEI status per group entity and relationship bank (Issued or Lapsed, renewal date). "
        "A hedge must not be proposed against a Lapsed LEI.",
        "party_id", ("party_id", "party_type", "lei_status")),
    "funding_eligibility": GoldProduct(
        "Per entity: cash-pool membership, jurisdiction cross-border risk and cash transfer status "
        "(Eligible or Restricted). Neither lender nor borrower may be Restricted; board authority is not evidenced.",
        "entity_id", ("entity_id", "country", "cash_transfer_status", "cash_pool_member", "risk_tier")),
    "tp_benchmark": GoldProduct(
        "Arm's-length interest band by borrower risk tier (benchmark, low, high, method, basis). "
        "Cite it in transferPricing; the rate must sit inside the band.",
        "risk_tier", ("risk_tier",)),
    "intercompany_facility": GoldProduct(
        "Approved intercompany credit facility per borrower: limit, drawn, remaining, status, expiry and board "
        "resolution. The loan must fit the remaining limit of an Active facility.",
        "borrower_entity_id", ("borrower_entity_id", "facility_status")),
    "entity_financials": GoldProduct(
        "Equity, share capital, interest-bearing debt and EBITDA per entity (thin-capitalisation and equity-floor inputs).",
        "entity_id", ("entity_id",)),
    "ap_payment_verification": GoldProduct(
        "Payables due in 14 days per entity: verified (PO-matched) versus anomalous (exception, duplicate, hold, spike). "
        "Shows whether a funding need is backed by genuine invoices.",
        "entity_id", ("entity_id",)),
    "funding_candidates": GoldProduct(
        "One row per borrower (Shortfall) or lender (surplus) with amount needed or available, cash-pool and "
        "jurisdiction status, and the arm's-length band for the entity's risk tier. Start here for funding.",
        "entity_id", ("entity_id", "funding_role", "liquidity_status", "cash_transfer_status")),
    "fx_hedge_candidates": GoldProduct(
        "Under-hedged, unexpired exposures with the SEK needed to reach the policy minimum, entity LEI status and "
        "a hedge decision. Start here for hedging; cite exposure_id as hedgedExposureIds.",
        "unhedged_sek", ("entity_id", "currency", "direction", "source_type", "hedge_decision"),
        descending=True),
    "counterparty_exposure": GoldProduct(
        "Bank exposure (deposits, open FX, guarantees) versus counterparty limit and utilisation.",
        "bank_id", ("bank_id", "limit_status")),
    "covenant_headroom": GoldProduct(
        "Latest covenant test per covenant with headroom and derived status (Compliant, Early warning, Breach).",
        "covenant_id", ("entity_id", "bank_id", "facility_id", "derived_status")),
    "bank_fee_exceptions": GoldProduct(
        "Bank fees outside tariff tolerance, with overcharge and contract reference.",
        "fee_id", ("entity_id", "bank_id", "fee_type", "review_status")),
    "guarantee_expiry": GoldProduct(
        "Guarantee book with days to expiry and renewal bucket.",
        "guarantee_id", ("entity_id", "issuing_bank_id", "expiry_bucket")),
    "emir_submission_status": GoldProduct(
        "EMIR derivative reports against the T+1 deadline (Submitted, Pending validation, Overdue - T+1).",
        "report_id", ("trade_id", "report_status", "submission_state")),
}


@dataclass(frozen=True)
class AgentSpec:
    name: str
    folder: str
    model: str
    products: tuple[str, ...]
    proposal_types: tuple[str, ...]
    description: str

    @property
    def instructions_path(self):
        return ASSETS / "agents" / self.folder / "instructions.md"


CATALOG: dict[str, AgentSpec] = {
    spec.name: spec
    for spec in (
        AgentSpec(
            "cash-forecast", "cash-forecast", "gpt-5.4-mini",
            ("fact_cash_forecast_13_week", "fact_cash_forecast_accuracy", "agg_forecast_model_accuracy",
             "cash_forecast_model_registry", "cash_forecast_model_driver",
             "liquidity_position_entity", "fact_liquidity_daily", "dim_entity"),
            ("ForecastReview", "Alert"),
            "Explains forecast variance and accuracy; flags entities whose evidence cannot support hedge accounting.",
        ),
        AgentSpec(
            "intercompany-funding", "intercompany-funding", "gpt-6-sol",
            ("funding_candidates", "liquidity_position_entity", "fact_liquidity_daily", "dim_entity",
             "funding_eligibility", "tp_benchmark", "jurisdiction_register", "intercompany_facility",
             "entity_financials", "ap_payment_verification"),
            ("Funding",),
            "Proposes intercompany loans or sweeps to cover minimum-cash shortfalls.",
        ),
        AgentSpec(
            "fx-hedging", "fx-hedging", "gpt-6-sol",
            ("fx_hedge_candidates", "fx_hedge_coverage", "fx_exposure_detail", "lei_status",
             "agg_forecast_model_accuracy", "counterparty_exposure", "dim_entity", "dim_bank"),
            ("Hedge",),
            "Proposes exposure-linked hedges to bring coverage inside policy.",
        ),
        AgentSpec(
            "covenant-fee", "covenant-fee", "gpt-5.4-mini",
            ("covenant_headroom", "bank_fee_exceptions", "guarantee_expiry", "dim_bank", "dim_entity"),
            ("Alert",),
            "Raises covenant headroom, fee dispute and guarantee expiry alerts.",
        ),
        AgentSpec(
            "regulatory-reporting", "regulatory-reporting", "gpt-5.4-mini",
            ("emir_submission_status", "dim_entity", "dim_bank"),
            ("BankReportReconciliation", "RegulatoryDraft", "Alert"),
            "Reconciles bank EMIR reports and drafts self-reports; never submits.",
        ),
        AgentSpec(
            "treasury-supervisor", "treasury-supervisor", "gpt-5.4-mini",
            ("liquidity_position_entity", "covenant_headroom", "guarantee_expiry", "emir_submission_status"),
            ("Escalation",),
            "Summarises the cycle and escalates exceptions and deadlines.",
        ),
    )
}


def foundry_agent_name(spec: AgentSpec) -> str:
    return f"treasury-{spec.name}"
