"""Tests for the deterministic funding guardrails (GR-*)."""

import copy
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "services"))
sys.path.insert(0, str(ROOT / "tests"))

from test_services import NOW, proposal  # noqa: E402, F401
from treasury_services import delegated_authority, guardrails, policy, policy_engine  # noqa: E402


def clean_reference(**overrides) -> guardrails.Reference:
    """A reference that passes every rule for an ENT001 -> ENT007 loan of up to SEK 25m."""
    values = {
        "eligibility": {
            "ENT001": {"country": "Sweden", "cash_transfer_status": "Eligible", "functional_currency": "SEK"},
            "ENT007": {"country": "Germany", "cash_transfer_status": "Eligible", "functional_currency": "SEK"},
        },
        "facilities": {"ENT007": {"facility_id": "FAC-007", "facility_status": "Active", "limit_sek": 200_000_000,
                                  "remaining_sek": 100_000_000, "board_resolution_ref": "BR-1"}},
        "financials": {"ENT007": {"equity_sek": 400_000_000, "share_capital_sek": 100_000_000,
                                  "interest_bearing_debt_sek": 100_000_000, "ebitda_sek": 200_000_000,
                                  "net_interest_expense_sek": 2_000_000}},
        "ap": {"ENT007": {"ap_due_14d_sek": 100_000_000, "ap_exception_sek": 0, "ap_duplicate_sek": 0,
                          "ap_hold_sek": 0, "ap_spike_sek": 0}},
        "tp_benchmark": {"benchmark_rate_pct": 0.04, "arm_length_low_pct": 0.036, "arm_length_high_pct": 0.044},
        "unhedged_sek": 0.0,
    }
    values.update(overrides)
    return guardrails.Reference(**values)


def funding(**overrides) -> dict:
    payload = proposal("Funding", **overrides)
    payload["entityIds"] = ["ENT001", "ENT007"]
    payload["amounts"] = [{"currency": "SEK", "amount": 4_000_000}]
    return payload


def outcomes(ref=None, payload=None, amount=4_000_000):
    return {d.rule_id: d.outcome for d in guardrails.assess_funding(payload or funding(), ref or clean_reference(), amount)}


class FundingGuardrailTests(unittest.TestCase):
    def test_clean_reference_passes_everything(self):
        self.assertEqual(set(outcomes().values()), {policy.PASS})

    def test_no_facility_or_expired_facility_blocks(self):
        self.assertEqual(outcomes(clean_reference(facilities={}))["GR-CREDIT-01"], policy.BLOCK)
        expired = {"ENT007": {"facility_id": "F", "facility_status": "Expired"}}
        self.assertEqual(outcomes(clean_reference(facilities=expired))["GR-CREDIT-01"], policy.BLOCK)

    def test_amount_above_headroom_blocks(self):
        self.assertEqual(outcomes(amount=150_000_000)["GR-CREDIT-01"], policy.BLOCK)

    def test_sanctioned_or_restricted_blocks_and_treasurer_jurisdiction_routes(self):
        ref = clean_reference()
        sanctioned = copy.deepcopy(ref.eligibility)
        sanctioned["ENT007"]["country"] = "Russia"
        self.assertEqual(outcomes(replace(ref, eligibility=sanctioned))["GR-JURIS-01"], policy.BLOCK)
        restricted = copy.deepcopy(ref.eligibility)
        restricted["ENT007"]["cash_transfer_status"] = "Restricted"
        self.assertEqual(outcomes(replace(ref, eligibility=restricted))["GR-JURIS-01"], policy.BLOCK)
        approval = copy.deepcopy(ref.eligibility)
        approval["ENT007"]["cash_transfer_status"] = "Restricted - Treasurer approval"
        self.assertEqual(outcomes(replace(ref, eligibility=approval))["GR-JURIS-01"], policy.ROUTE)

    def test_non_whitelisted_currency_routes(self):
        payload = funding()
        payload["amounts"] = [{"currency": "TRY", "amount": 1}]
        self.assertEqual(outcomes(payload=payload)["GR-JURIS-01"], policy.ROUTE)

    def test_transfer_pricing_must_match_register(self):
        payload = funding()
        payload["regulatoryContext"]["transferPricing"].update(benchmarkRatePct=2.0, armLengthLowPct=1.0,
                                                               armLengthHighPct=6.0)
        self.assertEqual(outcomes(payload=payload)["GR-TP-01"], policy.BLOCK)
        self.assertEqual(outcomes(clean_reference(tp_benchmark=None))["GR-TP-01"], policy.ROUTE)

    def test_thin_capitalisation_routes(self):
        thin = {"ENT007": {"equity_sek": 20_000_000, "share_capital_sek": 10_000_000,
                           "interest_bearing_debt_sek": 84_000_000, "ebitda_sek": 100_000_000,
                           "net_interest_expense_sek": 1_000_000}}
        result = outcomes(clean_reference(financials=thin))
        self.assertEqual(result["GR-THINCAP-01"], policy.ROUTE)
        self.assertEqual(result["GR-SOLVENCY-01"], policy.PASS)

    def test_equity_below_floor_routes(self):
        weak = {"ENT007": {"equity_sek": 4_000_000, "share_capital_sek": 10_000_000,
                           "interest_bearing_debt_sek": 1_000_000, "ebitda_sek": 100_000_000,
                           "net_interest_expense_sek": 0}}
        self.assertEqual(outcomes(clean_reference(financials=weak))["GR-SOLVENCY-01"], policy.ROUTE)

    def test_payables_anomalies_route_then_block(self):
        def ap(flagged, duplicate=0):
            return {"ENT007": {"ap_due_14d_sek": 100, "ap_exception_sek": flagged, "ap_duplicate_sek": duplicate,
                               "ap_hold_sek": 0, "ap_spike_sek": 0}}
        self.assertEqual(outcomes(clean_reference(ap=ap(20)))["GR-ANOMALY-01"], policy.ROUTE)
        self.assertEqual(outcomes(clean_reference(ap=ap(0, duplicate=1)))["GR-ANOMALY-01"], policy.ROUTE)
        self.assertEqual(outcomes(clean_reference(ap=ap(50)))["GR-ANOMALY-01"], policy.BLOCK)

    def test_fx_var_only_for_foreign_currency_loans(self):
        foreign = funding()
        foreign["amounts"] = [{"currency": "EUR", "amount": 1}]
        self.assertEqual(outcomes(payload=foreign, amount=20_000_000)["GR-FXVAR-01"], policy.PASS)
        self.assertEqual(outcomes(clean_reference(unhedged_sek=200_000_000), foreign)["GR-FXVAR-01"], policy.ROUTE)
        self.assertEqual(outcomes(clean_reference(unhedged_sek=200_000_000))["GR-FXVAR-01"], policy.PASS)

    def test_daily_cap_routes(self):
        self.assertEqual(outcomes(clean_reference(daily_funded_sek=8_000_000))["GR-DAILY-01"], policy.ROUTE)

    def test_alert_tier(self):
        self.assertTrue(guardrails.is_alert(3_000_000))
        self.assertFalse(guardrails.is_alert(2_000_000))


class GuardrailIntegrationTests(unittest.TestCase):
    def test_block_sets_status_and_route_keeps_pending(self):
        payload = funding()
        evaluation = policy.Evaluation("PendingApproval", [])
        self.assertEqual(evaluation.status, "PendingApproval")
        with mock.patch.object(delegated_authority, "fx_to_sek", return_value={"SEK": 1.0}), \
                mock.patch.object(delegated_authority, "daily_funded_sek", return_value=0.0), \
                mock.patch.object(guardrails, "load_reference", return_value=clean_reference(facilities={})):
            blocked = policy_engine.apply_guardrails(payload, evaluation)
        self.assertEqual(blocked.status, "Blocked")
        self.assertIn("GR-CREDIT-01", {d.rule_id for d in blocked.decisions})

    def test_unavailable_reference_fails_closed(self):
        payload = funding()
        evaluation = policy.Evaluation("PendingApproval", [])
        with mock.patch.object(delegated_authority, "fx_to_sek", return_value={"SEK": 1.0}), \
                mock.patch.object(delegated_authority, "daily_funded_sek", return_value=0.0), \
                mock.patch.object(guardrails, "load_reference", return_value=None):
            result = policy_engine.apply_guardrails(payload, evaluation)
        self.assertEqual(result.status, "PendingApproval")
        self.assertEqual([d.rule_id for d in result.decisions if d.outcome == policy.ROUTE], ["GR-DATA-01"])


if __name__ == "__main__":
    unittest.main()
