"""Deterministic policy checks. The engine verifies agent claims; it never trusts them.

This is the task 4 minimal engine: contract, provenance, freshness, grounding and the regulatory rules that can be
decided from the proposal itself. Rules that need reference data the PoV Gold layer lacks (LEI status, clearing
thresholds, designation register) are added with the full validator in task 5.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import asdict, dataclass

from .proposals import table_name, validate

PASS, REJECT, BLOCK, ROUTE, INFO = "Pass", "Reject", "Block", "Route", "Info"
_SEVERITY = {REJECT: 4, BLOCK: 3, ROUTE: 2, INFO: 1, PASS: 0}
_STATUS = {REJECT: "PolicyRejected", BLOCK: "Blocked", ROUTE: "Routed", INFO: "PendingApproval", PASS: "PendingApproval"}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_IBAN = re.compile(r"\b[A-Z]{2}[0-9]{2}(?:\s?[A-Z0-9]{4}){3,7}\b")
TP_MAX_SPREAD_PCT = 0.50
# Review notes that explain data and ask nothing to be approved or executed.
INFORMATIONAL_TYPES = frozenset({"ForecastReview"})


@dataclass(frozen=True)
class Decision:
    rule_id: str
    outcome: str
    detail: str


@dataclass(frozen=True)
class Observation:
    """What the agent-runner saw while the agent ran; used to verify the agent's own claims."""

    gold_as_of_date: str | None
    tables_read: frozenset[str]
    agent_name: str = ""
    allowed_proposal_types: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Evaluation:
    status: str
    decisions: list[Decision]

    def as_dict(self) -> dict:
        return {"status": self.status, "decisions": [asdict(d) for d in self.decisions]}


def _parse_ts(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)


def evaluate(
    proposal: dict,
    observation: Observation,
    now: dt.datetime | None = None,
    max_data_age_hours: float = 0,
) -> Evaluation:
    now = now or dt.datetime.now(dt.timezone.utc)
    decisions: list[Decision] = []
    add = lambda rule, outcome, detail: decisions.append(Decision(rule, outcome, detail))  # noqa: E731

    errors = validate(proposal)
    if errors:
        add("RC-SCHEMA-01", REJECT, "; ".join(errors))
        return Evaluation("PolicyRejected", decisions)
    add("RC-SCHEMA-01", PASS, "Proposal matches the contract, including AI provenance.")

    if observation.allowed_proposal_types and proposal["proposalType"] not in observation.allowed_proposal_types:
        add("PE-SCOPE-01", REJECT,
            f"{observation.agent_name} may not raise {proposal['proposalType']} proposals.")
        return Evaluation("PolicyRejected", decisions)

    if proposal["abstained"]:
        add("PE-ABSTAIN-01", INFO, f"Agent abstained: {proposal.get('abstentionReason', '')}")
        return Evaluation("Abstained", decisions)

    if proposal.get("promptInjectionSuspected"):
        add("PE-INJECTION-01", BLOCK, "Agent flagged a suspected prompt injection in its inputs.")

    try:
        data_as_of = _parse_ts(proposal["dataAsOf"])
        expires_at = _parse_ts(proposal["expiresAt"])
    except ValueError:
        add("RC-SCHEMA-01", REJECT, "dataAsOf or expiresAt is not an RFC 3339 timestamp.")
        return Evaluation("PolicyRejected", decisions)
    informational = proposal["proposalType"] in INFORMATIONAL_TYPES
    if informational:
        add("PE-EXPIRY-01", PASS, "Informational note: nothing to approve, so no expiry applies.")
    elif expires_at <= now:
        add("PE-EXPIRY-01", REJECT, f"Proposal expired at {proposal['expiresAt']}.")
    elif expires_at <= data_as_of:
        add("PE-EXPIRY-01", REJECT, "expiresAt is not after dataAsOf.")
    else:
        add("PE-EXPIRY-01", PASS, f"Valid until {proposal['expiresAt']}.")

    if observation.gold_as_of_date is None:
        add("PE-FRESH-01", REJECT, "No Gold data was read during the run, so dataAsOf cannot be verified.")
    elif data_as_of.date().isoformat() != str(observation.gold_as_of_date)[:10]:
        add("PE-FRESH-01", REJECT,
            f"dataAsOf {data_as_of.date()} does not match the Gold watermark {observation.gold_as_of_date}.")
    else:
        age_check = (
            f"Data age is checked separately against the {max_data_age_hours:.0f}h limit."
            if max_data_age_hours > 0 else
            "Data-age enforcement is disabled in this deployment; this is not a freshness guarantee."
        )
        add("PE-FRESH-01", PASS,
            f"dataAsOf matches the Gold watermark {observation.gold_as_of_date} (date consistency only). {age_check}")
    if max_data_age_hours > 0:
        age_hours = (now - data_as_of).total_seconds() / 3600
        if age_hours > max_data_age_hours:
            add("PE-FRESH-02", BLOCK, f"Data is {age_hours:.0f}h old; limit is {max_data_age_hours:.0f}h.")
        else:
            add("PE-FRESH-02", PASS, f"Data is {age_hours:.0f}h old; within the {max_data_age_hours:.0f}h limit.")

    cited = {table_name(e["table"]) for e in proposal["evidenceReferences"]}
    uncited = sorted(cited - observation.tables_read)
    if uncited:
        add("PE-EVIDENCE-01", REJECT, f"Evidence cites tables the agent never read: {uncited}.")
    else:
        add("PE-EVIDENCE-01", PASS, f"All evidence is grounded in tables read during the run: {sorted(cited)}.")

    context = proposal["regulatoryContext"]
    text = " ".join([proposal.get("rationale", ""), proposal.get("abstentionReason", "")])
    if context.get("personalDataPresent") or _EMAIL.search(text) or _IBAN.search(text):
        add("RC-GDPR-01", REJECT, "Output contains personal data or direct identifiers (email or IBAN).")
    else:
        add("RC-GDPR-01", PASS, "No direct identifiers detected.")

    if context.get("potentialInsideInformation"):
        add("RC-MAR-01", ROUTE, "Potential inside information: restricted to the Disclosure Committee channel.")

    kind = proposal["proposalType"]
    if kind == "Hedge":
        add("RC-MIF-01", PASS, f"Hedge is linked to exposures {context['hedgedExposureIds']} (not speculative).")
        if context["emirScope"] == "Legal review" or context["expectedReportingResponsibility"] == "Legal review":
            add("RC-EMIR-01", ROUTE, "EMIR scope or reporting responsibility needs Legal review.")
        else:
            add("RC-EMIR-01", PASS, f"EMIR scope claimed: {context['emirScope']}.")
        designation = context["hedgeAccounting"]
        if designation.get("intendedDesignation", "None") != "None" and not designation.get("draftDesignationId"):
            add("RC-IFRS-01", BLOCK, "Hedge accounting intended but no designation document is bound to the request.")
    elif kind == "Funding":
        tp = context["transferPricing"]
        benchmark, low, high = tp.get("benchmarkRatePct"), tp.get("armLengthLowPct"), tp.get("armLengthHighPct")
        if None in (benchmark, low, high):
            add("RC-TP-01", REJECT, "Transfer-pricing benchmark and arm's-length range are required.")
        elif not (low <= benchmark <= high) or (high - benchmark) > TP_MAX_SPREAD_PCT or (benchmark - low) > TP_MAX_SPREAD_PCT:
            add("RC-TP-01", REJECT, f"Range {low}-{high}% is not benchmark {benchmark}% +/- {TP_MAX_SPREAD_PCT}%.")
        else:
            add("RC-TP-01", PASS, f"Rate range {low}-{high}% is within arm's length of {benchmark}%.")
        if tp.get("interestDeductionReview"):
            add("RC-TP-02", ROUTE, "Interest-deduction limit review required: routed to Tax.")

    worst = max(decisions, key=lambda d: _SEVERITY[d.outcome]).outcome
    if informational and worst in (PASS, INFO):
        return Evaluation("Informational", decisions)
    return Evaluation(_STATUS[worst], decisions)
