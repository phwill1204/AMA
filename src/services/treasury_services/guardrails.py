"""Deterministic funding guardrails (GR-*): the hard controls an autonomous treasury agent must never be able to skip.

The agent proposes; this module re-checks every claim against Gold reference data. It is pure: `assess_funding` takes a
`Reference` and returns policy `Decision`s. Two outcomes matter:

* BLOCK - the loan cannot proceed (no credit headroom, sanctioned jurisdiction, anomalous payables). Not approvable.
* ROUTE - a person must sign off (tax, legal, FX risk, daily cap). Never eligible for delegated authority; a Treasurer
  approval is recorded as the manual sign-off and the pre-execution validator then lets it through.

Thresholds are illustrative drafts: Tax and Legal confirm them before production (see regulatory-checks.json).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from .policy import BLOCK, INFO, PASS, ROUTE, Decision

log = logging.getLogger("treasury.guardrails")

SANCTIONED_COUNTRIES = frozenset({"Russia", "Belarus", "Iran", "North Korea", "Syria", "Cuba"})
CURRENCY_WHITELIST = frozenset({"SEK", "EUR", "GBP", "USD", "NOK", "DKK", "CHF"})
DEFAULTS = {
    "daily_cap_sek": 10_000_000.0,        # POL-FUND-003
    "alert_sek": 2_500_000.0,             # POL-FUND-004
    "max_debt_to_equity": 3.0,            # POL-FUND-005
    "min_equity_to_share_capital": 0.5,   # POL-FUND-006, Companies Act Ch. 25
}
EBITDA_INTEREST_LIMIT = 0.30              # EU ATAD interest limitation rule
INTEREST_SAFE_HARBOUR_SEK = 5_000_000.0   # net interest below this is deductible regardless
TP_TOLERANCE = 0.001                      # 10bp between the agent's cited benchmark and the Gold benchmark
ANOMALY_BLOCK_SHARE = 0.40                # flagged share of payables due that stops the loan
ANOMALY_REVIEW_SHARE = 0.10               # flagged share that needs a person
FX_VAR_LIMIT_SEK = 5_000_000.0            # 10-day 99% parametric VaR on the borrower's unhedged exposure
FX_VAR_FACTOR = 2.33 * 0.10 * (10 / 252) ** 0.5


@dataclass(frozen=True)
class Reference:
    """Gold reference rows for one funding proposal, keyed by entity id."""

    eligibility: dict[str, dict] = field(default_factory=dict)
    facilities: dict[str, dict] = field(default_factory=dict)
    financials: dict[str, dict] = field(default_factory=dict)
    ap: dict[str, dict] = field(default_factory=dict)
    tp_benchmark: dict | None = None
    unhedged_sek: float | None = None
    daily_funded_sek: float = 0.0
    thresholds: dict[str, float] = field(default_factory=lambda: dict(DEFAULTS))


def _num(value) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def _rate(value) -> float | None:
    number = _num(value)
    return None if number is None else (number / 100 if number > 1 else number)


def parties(payload: dict) -> tuple[str | None, str | None]:
    ids = payload.get("entityIds") or []
    return (ids[0], ids[1]) if len(ids) == 2 else (None, None)


def assess_funding(payload: dict, ref: Reference, amount_sek: float | None) -> list[Decision]:
    lender, borrower = parties(payload)
    if not lender or not borrower or amount_sek is None:
        return [Decision("GR-DATA-01", ROUTE, "Lender, borrower or SEK notional could not be established.")]
    t = ref.thresholds
    out: list[Decision] = []
    add = lambda rule, outcome, detail: out.append(Decision(rule, outcome, detail))  # noqa: E731

    # GR-CREDIT-01: approved facility with headroom, from the credit register (not from the agent).
    facility = ref.facilities.get(borrower)
    if not facility:
        add("GR-CREDIT-01", BLOCK, f"{borrower} has no approved intercompany credit facility.")
    elif facility.get("facility_status") != "Active":
        add("GR-CREDIT-01", BLOCK, f"Facility {facility.get('facility_id')} is {facility.get('facility_status')}.")
    else:
        remaining = _num(facility.get("remaining_sek"))
        if remaining is None or amount_sek > remaining:
            add("GR-CREDIT-01", BLOCK, f"SEK {amount_sek:,.0f} exceeds the remaining facility headroom "
                f"SEK {remaining or 0:,.0f} (limit SEK {_num(facility.get('limit_sek')) or 0:,.0f}).")
        else:
            add("GR-CREDIT-01", PASS, f"Facility {facility['facility_id']} has SEK {remaining - amount_sek:,.0f} "
                f"headroom after this loan (board resolution {facility.get('board_resolution_ref')}).")

    # GR-JURIS-01: sanctions, jurisdiction whitelist and currency whitelist.
    problems, reviews = [], []
    for role, entity_id in (("lender", lender), ("borrower", borrower)):
        row = ref.eligibility.get(entity_id) or {}
        if row.get("country") in SANCTIONED_COUNTRIES:
            problems.append(f"{role} {entity_id} is in a sanctioned jurisdiction ({row['country']})")
        status = row.get("cash_transfer_status")
        if status is None:
            reviews.append(f"{role} {entity_id} is not in the jurisdiction register")
        elif status == "Restricted":
            problems.append(f"{role} {entity_id} is in a restricted jurisdiction ({row.get('country')})")
        elif status != "Eligible":
            reviews.append(f"{role} {entity_id} needs Treasurer approval for cross-border transfers ({row.get('country')})")
    currency = ((payload.get("amounts") or [{}])[0]).get("currency")
    if currency not in CURRENCY_WHITELIST:
        reviews.append(f"currency {currency} is not on the approved list")
    if problems:
        add("GR-JURIS-01", BLOCK, "; ".join(problems) + ".")
    elif reviews:
        add("GR-JURIS-01", ROUTE, "; ".join(reviews) + ": manual tax and regulatory sign-off.")
    else:
        add("GR-JURIS-01", PASS, "Lender, borrower and currency are on the jurisdiction and currency whitelists.")

    # GR-TP-01: the benchmark the agent cited must match the Gold arm's-length band for the borrower's tier.
    tp = (payload.get("regulatoryContext") or {}).get("transferPricing") or {}
    gold_tp = ref.tp_benchmark
    claimed = [_rate(tp.get(k)) for k in ("benchmarkRatePct", "armLengthLowPct", "armLengthHighPct")]
    if not gold_tp or None in claimed:
        add("GR-TP-01", ROUTE, "Arm's-length band could not be verified against the benchmark register.")
    else:
        g_low, g_high, g_bench = (_rate(gold_tp.get(k)) for k in ("arm_length_low_pct", "arm_length_high_pct",
                                                                    "benchmark_rate_pct"))
        c_bench, c_low, c_high = claimed
        if abs(c_bench - g_bench) > TP_TOLERANCE or c_low < g_low - TP_TOLERANCE or c_high > g_high + TP_TOLERANCE:
            add("GR-TP-01", BLOCK, f"Cited benchmark {c_bench:.4f} ({c_low:.4f}-{c_high:.4f}) does not match the "
                f"register {g_bench:.4f} ({g_low:.4f}-{g_high:.4f}) for the borrower's risk tier.")
        else:
            add("GR-TP-01", PASS, f"Cited benchmark matches the register ({g_bench:.4f}, band {g_low:.4f}-{g_high:.4f}).")

    # GR-THINCAP-01 and GR-SOLVENCY-01: borrower balance-sheet capacity.
    fin = ref.financials.get(borrower)
    if not fin:
        add("GR-THINCAP-01", ROUTE, f"No financial statements for {borrower}: Tax to assess thin capitalisation.")
        add("GR-SOLVENCY-01", ROUTE, f"No financial statements for {borrower}: Legal to assess solvency.")
    else:
        equity, capital = _num(fin.get("equity_sek")), _num(fin.get("share_capital_sek"))
        debt, ebitda = _num(fin.get("interest_bearing_debt_sek")), _num(fin.get("ebitda_sek"))
        interest = _num(fin.get("net_interest_expense_sek")) or 0.0
        if None in (equity, capital, debt, ebitda) or capital == 0:
            add("GR-THINCAP-01", ROUTE, "Financial statements are incomplete: Tax to assess.")
            add("GR-SOLVENCY-01", ROUTE, "Financial statements are incomplete: Legal to assess.")
        else:
            floor = t["min_equity_to_share_capital"]
            if equity <= 0 or equity / capital < floor:
                add("GR-SOLVENCY-01", ROUTE, f"{borrower} equity is {equity / capital:.0%} of share capital (floor "
                    f"{floor:.0%}); a loan does not cure an equity shortfall. Legal and Group Treasury to review.")
            else:
                add("GR-SOLVENCY-01", PASS, f"Equity is {equity / capital:.0%} of share capital (floor {floor:.0%}).")
            post_debt = debt + amount_sek
            post_interest = interest + amount_sek * (_rate(tp.get("benchmarkRatePct")) or 0.0)
            ratio = post_debt / equity if equity > 0 else float("inf")
            share = post_interest / ebitda if ebitda > 0 else float("inf")
            if ratio > t["max_debt_to_equity"]:
                add("GR-THINCAP-01", ROUTE, f"Post-loan debt to equity {ratio:.1f}:1 exceeds "
                    f"{t['max_debt_to_equity']:.1f}:1: interest deductibility to be reviewed by Tax.")
            elif share > EBITDA_INTEREST_LIMIT and post_interest > INTEREST_SAFE_HARBOUR_SEK:
                add("GR-THINCAP-01", ROUTE, f"Post-loan net interest is {share:.0%} of EBITDA (limit "
                    f"{EBITDA_INTEREST_LIMIT:.0%}): interest limitation review by Tax.")
            else:
                add("GR-THINCAP-01", PASS, f"Post-loan debt to equity {ratio:.1f}:1 and interest {share:.0%} of "
                    "EBITDA are within limits.")

    # GR-ANOMALY-01: the funding need must not be driven by anomalous payables.
    ap = ref.ap.get(borrower)
    due = _num((ap or {}).get("ap_due_14d_sek"))
    if ap is None or due is None:
        add("GR-ANOMALY-01", ROUTE, f"No payables verification for {borrower}: Treasury to review the funding need.")
    else:
        parts = {k: _num(ap.get(k)) or 0.0 for k in ("ap_exception_sek", "ap_duplicate_sek", "ap_hold_sek", "ap_spike_sek")}
        flagged = sum(parts.values())
        share = flagged / due if due else 0.0
        detail = ", ".join(f"{k[3:-4]} SEK {v:,.0f}" for k, v in parts.items() if v)
        if share > ANOMALY_BLOCK_SHARE:
            add("GR-ANOMALY-01", BLOCK, f"{share:.0%} of payables due in 14 days are anomalous ({detail}): "
                "fraud and error review before any funding.")
        elif share > ANOMALY_REVIEW_SHARE or parts["ap_duplicate_sek"] > 0:
            add("GR-ANOMALY-01", ROUTE, f"{share:.0%} of payables due in 14 days are anomalous ({detail}): "
                "Treasury to verify the funding need.")
        else:
            add("GR-ANOMALY-01", PASS, f"{1 - share:.0%} of payables due in 14 days are verified.")

    # GR-FXVAR-01: a loan in a currency other than the borrower's creates open FX exposure on its books.
    functional = (ref.eligibility.get(borrower) or {}).get("functional_currency")
    if currency and functional and currency != functional:
        if ref.unhedged_sek is None:
            add("GR-FXVAR-01", ROUTE, "Borrower's unhedged FX exposure could not be read: FX risk review.")
        else:
            var = (ref.unhedged_sek + amount_sek) * FX_VAR_FACTOR
            if var > FX_VAR_LIMIT_SEK:
                add("GR-FXVAR-01", ROUTE, f"{currency} loan to a {functional} borrower lifts 10-day 99% FX VaR to "
                    f"SEK {var:,.0f} (limit SEK {FX_VAR_LIMIT_SEK:,.0f}): hedge or FX sign-off required.")
            else:
                add("GR-FXVAR-01", PASS, f"Estimated FX VaR SEK {var:,.0f} is within SEK {FX_VAR_LIMIT_SEK:,.0f}.")
    else:
        add("GR-FXVAR-01", PASS, "Loan is in the borrower's functional currency: no new FX exposure.")

    # GR-DAILY-01: cumulative autonomous funding to one borrower in a day.
    cap = t["daily_cap_sek"]
    if ref.daily_funded_sek + amount_sek > cap:
        add("GR-DAILY-01", ROUTE, f"SEK {ref.daily_funded_sek:,.0f} already funded to {borrower} today; adding "
            f"SEK {amount_sek:,.0f} exceeds the SEK {cap:,.0f} daily cap.")
    else:
        add("GR-DAILY-01", PASS, f"Daily total SEK {ref.daily_funded_sek + amount_sek:,.0f} is within the "
            f"SEK {cap:,.0f} cap.")
    return out


def is_alert(amount_sek: float | None, thresholds: dict[str, float] | None = None) -> bool:
    """Tier 2: autonomous but flagged to Treasury because it exceeds the alert threshold."""
    return amount_sek is not None and amount_sek > (thresholds or DEFAULTS)["alert_sek"]


def worst(decisions: list[Decision]) -> str:
    outcomes = {d.outcome for d in decisions}
    return BLOCK if BLOCK in outcomes else ROUTE if ROUTE in outcomes else INFO if INFO in outcomes else PASS


def load_reference(payload: dict, daily_funded_sek: float = 0.0) -> Reference | None:
    """Read the reference rows from Gold. Returns None when Gold is unavailable (callers fail closed)."""
    from . import gold
    lender, borrower = parties(payload)
    if not lender or not borrower:
        return None

    def rows(product: str, key: str, value: str) -> list[dict]:
        return gold.query(product, {key: value}, 200)["rows"]

    try:
        eligibility = {}
        for entity_id in (lender, borrower):
            found = rows("funding_eligibility", "entity_id", entity_id)
            if found:
                eligibility[entity_id] = found[0]
        tier = (eligibility.get(borrower) or {}).get("risk_tier")
        facility = rows("intercompany_facility", "borrower_entity_id", borrower)
        financials = rows("entity_financials", "entity_id", borrower)
        ap = rows("ap_payment_verification", "entity_id", borrower)
        tp = rows("tp_benchmark", "risk_tier", tier) if tier else []
        exposure = rows("fx_exposure_detail", "entity_id", borrower)
        policy_rows = gold.query("treasury_policy", {}, 100)["rows"]
    except Exception as error:
        log.warning("Guardrail reference unavailable: %s", error.__class__.__name__)
        return None
    thresholds = dict(DEFAULTS)
    for row in policy_rows:
        key = {"POL-FUND-003": "daily_cap_sek", "POL-FUND-004": "alert_sek", "POL-FUND-005": "max_debt_to_equity",
               "POL-FUND-006": "min_equity_to_share_capital"}.get(row.get("policy_id"))
        if key and _num(row.get("threshold")) is not None:
            thresholds[key] = float(row["threshold"])
    return Reference(
        eligibility=eligibility,
        facilities={borrower: facility[0]} if facility else {},
        financials={borrower: financials[0]} if financials else {},
        ap={borrower: ap[0]} if ap else {},
        tp_benchmark=tp[0] if tp else None,
        unhedged_sek=sum(_num(r.get("unhedged_sek")) or 0.0 for r in exposure),
        daily_funded_sek=daily_funded_sek,
        thresholds=thresholds,
    )
