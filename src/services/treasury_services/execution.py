"""Deterministic execution logic: pre-execution checks, instruction building, bank confirmations and reconciliation.

Everything here is pure (no Azure calls) so the regulatory validator, the execution adapter, the bank simulator and
the reconciliation service share one tested implementation. Agents never reach this code: it only runs after a
named human has approved a proposal and the approval evidence has been verified.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import asdict, dataclass, field

from . import guardrails, policy
from .proposals import table_name

# Mandate limits for the proof of value. Production values come from the treasury policy, not code.
FUNDING_LIMIT_SEK = 50_000_000
HEDGE_LIMIT_SEK = 100_000_000
CP_MAX_UTILISATION = 0.8
FUNDING_TENOR_DAYS = 30
HEDGE_TENOR_DAYS = 91
MAX_TENOR_DAYS = {"Funding": 90, "Hedge": 366}
EXECUTABLE_TYPES = ("Funding", "Hedge")
PARTIAL_FILL_THRESHOLD_SEK = 50_000_000
PARTIAL_FILL_RATIO = 0.8
EMIR_SIMULATION_PROFILE = "pov-fx-forward-v1"
AMOUNT_TOLERANCE = 0.01
# Bank holidays known to the bank (simulator) but not to the instruction builder, which only skips weekends.
# A value date on one of these is rolled by the bank and reconciliation reports a break: a deliberate demo case.
BANK_HOLIDAYS = frozenset(
    dt.date.fromisoformat(d) for d in ("2026-12-24", "2026-12-25", "2026-12-26", "2026-12-31", "2027-01-01",
                                       "2027-01-06"))

DELEGATED_APPROVER = "SVC-DELEGATED-AUTHORITY"
PASS_OUTCOME, BLOCK_OUTCOME, NO_EXECUTION = "Pass", "Block", "NoExecution"
MATCHED, PARTIAL_FILL, BREAK, AWAITING = "Matched", "PartialFill", "Break", "AwaitingConfirmation"
_TRUE = {"Y", "YES", "TRUE", "1"}


@dataclass(frozen=True)
class GoldSnapshot:
    """Reference data read from Gold by the validator at check time."""

    as_of_date: str | None
    entities: dict[str, dict] = field(default_factory=dict)
    liquidity: dict[str, dict] = field(default_factory=dict)
    fx_to_sek: dict[str, float] = field(default_factory=dict)
    counterparties: list[dict] = field(default_factory=list)
    guardrails: guardrails.Reference | None = None


@dataclass(frozen=True)
class PreExecutionResult:
    outcome: str
    decisions: list[policy.Decision]
    instruction: dict | None

    def as_dict(self) -> dict:
        return {"outcome": self.outcome, "decisions": [asdict(d) for d in self.decisions],
                "instruction": self.instruction}


def canonical(record: dict) -> bytes:
    return json.dumps(record, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def instruction_sha256(instruction: dict) -> str:
    return hashlib.sha256(canonical(instruction)).hexdigest()


def execution_id(proposal_id: str) -> str:
    return f"EXE-{proposal_id}"


def is_business_day(day: dt.date, holidays: frozenset[dt.date] = frozenset()) -> bool:
    return day.weekday() < 5 and day not in holidays


def roll_forward(day: dt.date, holidays: frozenset[dt.date] = frozenset()) -> dt.date:
    while not is_business_day(day, holidays):
        day += dt.timedelta(days=1)
    return day


def add_business_days(day: dt.date, count: int, holidays: frozenset[dt.date] = frozenset()) -> dt.date:
    while count > 0:
        day += dt.timedelta(days=1)
        if is_business_day(day, holidays):
            count -= 1
    return day


def _truthy(value) -> bool:
    return str(value).strip().upper() in _TRUE


def _parse_ts(value) -> dt.datetime | None:
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)


def to_sek(amount: float, currency: str, fx_to_sek: dict[str, float]) -> float | None:
    if currency == "SEK":
        return float(amount)
    rate = fx_to_sek.get(currency)
    return None if rate in (None, 0) else float(amount) * float(rate)


def select_counterparty(counterparties: list[dict], notional_sek: float) -> dict | None:
    """Lowest post-trade utilisation at or below the policy ceiling; banks already in breach are excluded."""
    candidates = []
    for row in counterparties:
        limit = float(row.get("limit_sek") or 0)
        if limit <= 0 or row.get("limit_status") == "Limit breach":
            continue
        post = (float(row.get("total_exposure_sek") or 0) + notional_sek) / limit
        if post <= CP_MAX_UTILISATION:
            candidates.append((post, str(row.get("bank_id")), row))
    if not candidates:
        return None
    post, _, row = min(candidates, key=lambda c: (c[0], c[1]))
    return {**row, "post_trade_utilisation": round(post, 4)}


def _policy_recheck(proposal_row: dict, now: dt.datetime, max_data_age_hours: float) -> policy.Evaluation:
    payload = proposal_row["payload"]
    data_as_of = _parse_ts(proposal_row.get("data_as_of"))
    observation = policy.Observation(
        gold_as_of_date=data_as_of.date().isoformat() if data_as_of else None,
        tables_read=frozenset(table_name(e.get("table", "")) for e in payload.get("evidenceReferences") or []),
        agent_name=proposal_row.get("agent_name", ""),
        allowed_proposal_types=frozenset(),
    )
    return policy.evaluate(payload, observation, now=now, max_data_age_hours=max_data_age_hours)


def pre_execution_checks(
    message: dict,
    proposal_row: dict | None,
    actual_evidence_sha256: str | None,
    snapshot: GoldSnapshot | None,
    require_distinct_approver: bool,
    now: dt.datetime,
    max_data_age_hours: float = 0,
    delegated_limits_sek: dict[str, float] | None = None,
) -> PreExecutionResult:
    """Re-verify an approved proposal immediately before execution and build the payment/trade instruction.

    Nothing the agent wrote is trusted: the approval, its evidence hash, the policy rules and the mandate limits
    are all checked again against the ledger and current Gold reference data.
    """
    decisions: list[policy.Decision] = []
    add = lambda rule, outcome, detail: decisions.append(policy.Decision(rule, outcome, detail))  # noqa: E731

    def result(instruction: dict | None = None) -> PreExecutionResult:
        if any(d.outcome == policy.BLOCK for d in decisions):
            return PreExecutionResult(BLOCK_OUTCOME, decisions, None)
        return PreExecutionResult(PASS_OUTCOME, decisions, instruction)

    if proposal_row is None:
        add("PX-APPROVAL-01", policy.BLOCK, "Proposal is not in the ledger.")
        return result()
    approval = proposal_row.get("approval") or {}
    if proposal_row.get("status") != "Approved" or approval.get("decision") != "Approved":
        add("PX-APPROVAL-01", policy.BLOCK,
            f"Ledger status is {proposal_row.get('status')}; only Approved proposals may execute.")
    elif (approval.get("approver_pseudonym") != message.get("approverPseudonym")
          or approval.get("evidence_uri") != message.get("evidenceUri")):
        add("PX-APPROVAL-01", policy.BLOCK, "Approval message does not match the approval recorded in the ledger.")
    else:
        add("PX-APPROVAL-01", policy.PASS, f"Approved by {approval.get('approver_pseudonym')}.")

    if not actual_evidence_sha256 or actual_evidence_sha256 != message.get("evidenceSha256"):
        add("PX-EVIDENCE-01", policy.BLOCK, "Approval evidence is missing or its SHA-256 does not match.")
    else:
        add("PX-EVIDENCE-01", policy.PASS, "Approval evidence hash verified against the immutable archive.")

    approver = approval.get("approver_pseudonym") or message.get("approverPseudonym")
    if approver and approver == proposal_row.get("requested_by"):
        add("PX-4EYES-01", policy.BLOCK if require_distinct_approver else policy.INFO,
            "Approver also requested the agent run" + ("." if require_distinct_approver
                                                      else " (four-eyes relaxed for the proof of value)."))
    else:
        add("PX-4EYES-01", policy.PASS, "Requester and approver are different people.")

    approved_at = _parse_ts(message.get("approvedAtUtc"))
    if approved_at is None or approved_at > now + dt.timedelta(seconds=1):
        add("RC-MIF-02", policy.BLOCK, "Approval timestamp is missing or in the future; clock sync cannot be shown.")
    else:
        add("RC-MIF-02", policy.PASS, f"Approval time {approved_at.isoformat()} is consistent with UTC.")

    recheck = _policy_recheck(proposal_row, now, max_data_age_hours)
    failed = [d for d in recheck.decisions if d.outcome in (policy.REJECT, policy.BLOCK, policy.ROUTE)]
    if failed:
        add("PX-POLICY-01", policy.BLOCK,
            "Policy re-check failed: " + "; ".join(f"{d.rule_id} {d.outcome}: {d.detail}" for d in failed))
    else:
        add("PX-POLICY-01", policy.PASS, "All policy rules still pass at execution time.")

    kind = proposal_row.get("proposal_type")
    if kind not in EXECUTABLE_TYPES:
        add("PX-TYPE-01", policy.INFO, f"{kind} proposals are informational; nothing is sent to a bank.")
        outcome = result()
        if outcome.outcome == PASS_OUTCOME:
            return PreExecutionResult(NO_EXECUTION, decisions, None)
        return outcome
    add("PX-TYPE-01", policy.PASS, f"{kind} is an executable proposal type.")

    if snapshot is None:
        add("PX-GOLD-01", policy.BLOCK, "Gold reference data is unavailable, so limits cannot be checked.")
        return result()
    add("PX-GOLD-01", policy.PASS, f"Reference data read from Gold as of {snapshot.as_of_date}.")

    payload = proposal_row["payload"]
    amounts = payload.get("amounts") or []
    entities = payload.get("entityIds") or []
    if len(amounts) != 1 or not amounts[0].get("amount"):
        add("PX-INSTR-01", policy.BLOCK, "Exactly one non-zero amount is required to build an instruction.")
        return result()
    currency, amount = amounts[0]["currency"], float(amounts[0]["amount"])
    amount_sek = to_sek(abs(amount), currency, snapshot.fx_to_sek)
    if amount_sek is None:
        add("PX-INSTR-01", policy.BLOCK, f"No validated FX rate to SEK for {currency}.")
        return result()
    if approver == DELEGATED_APPROVER:
        limit = (delegated_limits_sek or {}).get(kind)
        if limit is None or amount_sek > limit:
            add("PX-AUTH-01", policy.BLOCK,
                f"Delegated authority covers up to SEK {limit or 0:,.0f}; this is SEK {amount_sek:,.0f}. "
                "The Treasurer must approve.")
            return result()
        add("PX-AUTH-01", policy.PASS,
            f"Notional SEK {amount_sek:,.0f} is within delegated authority (SEK {limit:,.0f}).")

    exec_id = execution_id(proposal_row["proposal_id"])
    trade_date = now.date()
    if kind == "Funding":
        if amount <= 0 or len(entities) != 2 or entities[0] == entities[1]:
            add("PX-INSTR-01", policy.BLOCK,
                "Funding needs a positive amount and two distinct entities ordered [lender, borrower].")
            return result()
        lender, borrower = entities
        value_date = add_business_days(trade_date, 1)
        maturity = roll_forward(value_date + dt.timedelta(days=FUNDING_TENOR_DAYS))
        tp = (payload.get("regulatoryContext") or {}).get("transferPricing") or {}
        instruction = {
            "executionId": exec_id, "proposalId": proposal_row["proposal_id"], "instrumentType": "IntercompanyLoan",
            "lenderEntityId": lender, "borrowerEntityId": borrower, "currency": currency, "amount": round(amount, 2),
            "amountSek": round(amount_sek, 2), "tradeDate": trade_date.isoformat(),
            "valueDate": value_date.isoformat(), "maturityDate": maturity.isoformat(),
            "tenorDays": (maturity - value_date).days, "ratePct": tp.get("benchmarkRatePct"),
            "counterparty": borrower,
        }
        limit, check_entities = FUNDING_LIMIT_SEK, [lender, borrower]
    else:
        if len(entities) != 1:
            add("PX-INSTR-01", policy.BLOCK, "A hedge must name exactly one hedging entity.")
            return result()
        entity = entities[0]
        functional = (snapshot.entities.get(entity) or {}).get("functional_currency")
        if not functional or functional == currency:
            add("PX-INSTR-01", policy.BLOCK,
                f"Hedge currency {currency} must differ from {entity}'s functional currency ({functional}).")
            return result()
        value_date = roll_forward(trade_date + dt.timedelta(days=HEDGE_TENOR_DAYS))
        instruction = {
            "executionId": exec_id, "proposalId": proposal_row["proposal_id"], "instrumentType": "FxForward",
            "entityId": entity, "side": "Buy" if amount > 0 else "Sell", "currency": currency,
            "amount": round(abs(amount), 2), "settlementCurrency": functional, "amountSek": round(amount_sek, 2),
            "tradeDate": trade_date.isoformat(), "valueDate": value_date.isoformat(),
            "tenorDays": (value_date - trade_date).days,
            "hedgedExposureIds": (payload.get("regulatoryContext") or {}).get("hedgedExposureIds") or [],
        }
        limit, check_entities = HEDGE_LIMIT_SEK, [entity]
    add("PX-INSTR-01", policy.PASS, f"{instruction['instrumentType']} instruction built for {currency} {abs(amount):,.2f}.")

    tenor = instruction["tenorDays"]
    if amount_sek > limit or tenor > MAX_TENOR_DAYS[kind]:
        add("PX-MANDATE-01", policy.BLOCK,
            f"SEK {amount_sek:,.0f} / {tenor} days exceeds the {kind} mandate "
            f"(SEK {limit:,.0f}, {MAX_TENOR_DAYS[kind]} days).")
    else:
        add("PX-MANDATE-01", policy.PASS, f"SEK {amount_sek:,.0f} over {tenor} days is within the {kind} mandate.")

    inactive = [e for e in check_entities if not _truthy((snapshot.entities.get(e) or {}).get("active"))]
    if inactive:
        add("PX-LIQ-01", policy.BLOCK, f"Entities not active in the entity master: {inactive}.")
    elif kind == "Funding":
        headroom = (snapshot.liquidity.get(instruction["lenderEntityId"]) or {}).get("headroom_to_buffer_sek")
        if headroom is None or float(headroom) < amount_sek:
            add("PX-LIQ-01", policy.BLOCK,
                f"Lender headroom over its minimum buffer (SEK {float(headroom or 0):,.0f}) "
                f"does not cover SEK {amount_sek:,.0f}.")
        else:
            add("PX-LIQ-01", policy.PASS, f"Lender keeps SEK {float(headroom) - amount_sek:,.0f} above its buffer.")
    else:
        add("PX-LIQ-01", policy.PASS, "Hedging entity is active.")

    if kind == "Funding" and not inactive:
        if snapshot.guardrails is None:
            add("GR-DATA-01", policy.BLOCK, "Guardrail reference data is unavailable, so the loan cannot be verified.")
        else:
            for d in guardrails.assess_funding(payload, snapshot.guardrails, amount_sek):
                if d.outcome != policy.ROUTE:
                    add(d.rule_id, d.outcome, d.detail)
                elif approver == DELEGATED_APPROVER:
                    add(d.rule_id, policy.BLOCK, f"{d.detail} Delegated authority cannot cover this: a person must approve.")
                else:
                    add(d.rule_id, policy.INFO, f"{d.detail} Treasurer approval recorded as the manual sign-off.")

    if kind == "Hedge":
        bank = select_counterparty(snapshot.counterparties, amount_sek)
        if bank is None:
            add("PX-CP-01", policy.BLOCK,
                f"No bank stays at or below {CP_MAX_UTILISATION:.0%} utilisation after this trade.")
        else:
            instruction["counterparty"] = bank["bank_id"]
            instruction["counterpartyName"] = bank.get("bank_name")
            add("PX-CP-01", policy.PASS,
                f"{bank['bank_id']} selected; post-trade utilisation {bank['post_trade_utilisation']:.1%}.")
        add("RC-EMIR-03", policy.INFO, "Trade must be reported to a trade repository by T+1 (bank delegated).")
    else:
        add("PX-CP-01", policy.INFO, "Intercompany loan: no external bank counterparty limit applies.")
    add("RC-AI-03", policy.INFO, "Instruction was built by deterministic code; the AI output was a proposal only.")
    return result(instruction)


def simulate_confirmation(
    instruction: dict,
    received_at: dt.datetime,
    now: dt.datetime,
    delay_seconds: float,
    holidays: frozenset[dt.date] = BANK_HOLIDAYS,
) -> dict | None:
    """What the simulated bank confirms. None while the confirmation is still pending."""
    confirmed_at = received_at + dt.timedelta(seconds=delay_seconds)
    if now < confirmed_at:
        return None
    amount = float(instruction["amount"])
    status = "Filled"
    if instruction.get("instrumentType") == "FxForward" and float(instruction.get("amountSek") or 0) >= PARTIAL_FILL_THRESHOLD_SEK:
        amount, status = round(amount * PARTIAL_FILL_RATIO, 2), "PartiallyFilled"
    value_date = roll_forward(dt.date.fromisoformat(instruction["valueDate"]), holidays)
    return {
        "executionId": instruction["executionId"],
        "bankReference": "BNK-" + hashlib.sha256(instruction["executionId"].encode()).hexdigest()[:12].upper(),
        "status": status,
        "currency": instruction["currency"],
        "amount": amount,
        "valueDate": value_date.isoformat(),
        "counterparty": instruction.get("counterparty"),
        "confirmedAtUtc": confirmed_at.isoformat(),
        **({"emirSimulationProfile": EMIR_SIMULATION_PROFILE} if instruction["instrumentType"] == "FxForward" else {}),
    }


def compare(instruction: dict, confirmation: dict | None) -> tuple[str, list[dict]]:
    """Three-way match of instruction vs bank confirmation. Returns (status, differences)."""
    if confirmation is None or confirmation.get("status") == "Pending":
        return AWAITING, []
    differences = []
    for key in ("currency", "counterparty", "valueDate"):
        if instruction.get(key) != confirmation.get(key):
            differences.append({"field": key, "instructed": instruction.get(key), "confirmed": confirmation.get(key)})
    if confirmation.get("status") == "Rejected":
        differences.append({"field": "status", "instructed": "Filled", "confirmed": "Rejected"})
    instructed, confirmed = float(instruction["amount"]), float(confirmation.get("amount") or 0)
    partial = False
    if abs(instructed - confirmed) > AMOUNT_TOLERANCE:
        difference = {"field": "amount", "instructed": instructed, "confirmed": confirmed}
        if confirmation.get("status") == "PartiallyFilled" and 0 < confirmed < instructed:
            partial = True
            difference["unfilled"] = round(instructed - confirmed, 2)
        differences.append(difference)
    if any(d["field"] != "amount" or "unfilled" not in d for d in differences):
        return BREAK, differences
    return (PARTIAL_FILL if partial else MATCHED), differences
