"""Offline tests for the task 5 execution lane: pre-execution checks, bank simulator, reconciliation and the consumer.

No Azure calls are made. Ledger, bus, evidence, Gold and blob storage are replaced with in-memory fakes.
"""

import copy
import datetime as dt
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "services"))
os.environ.setdefault("TREASURY_ASSETS", str(ROOT / "src"))
os.environ.pop("APPLICATIONINSIGHTS_CONNECTION_STRING", None)

from fastapi.testclient import TestClient  # noqa: E402

from treasury_services import bank_simulator, control_api, emir, emir_schema, execution, execution_adapter, policy, reconciliation  # noqa: E402
from treasury_services import regulatory_validator, worker, workflow_router  # noqa: E402
from treasury_services.auth import Caller, authenticate  # noqa: E402

sys.path.insert(0, str(ROOT / "tests"))
from test_guardrails import clean_reference  # noqa: E402
from test_services import NOW, proposal  # noqa: E402

APPROVED_AT = NOW - dt.timedelta(minutes=5)
EVIDENCE_URI = "https://sttrsyaudtest.blob.core.windows.net/decision-records/2026/09/18/x.json"


def ledger_row(kind: str, **overrides) -> dict:
    payload = proposal(kind)
    if kind == "Funding":
        payload["entityIds"] = ["ENT001", "ENT007"]
        payload["amounts"] = [{"currency": "EUR", "amount": 2_000_000}]
    elif kind == "Hedge":
        payload["amounts"] = [{"currency": "USD", "amount": 3_000_000}]
    row = {
        "proposal_id": payload["proposalId"], "proposal_type": kind, "status": "Approved",
        "agent_name": payload["provenance"]["agentName"], "requested_by": "USR-REQUESTER01",
        "data_as_of": payload["dataAsOf"], "payload": payload,
        "approval": {"decision": "Approved", "approver_pseudonym": "USR-APPROVER01", "evidence_uri": EVIDENCE_URI},
    }
    row.update(overrides)
    return row


def approval_message(row: dict, **overrides) -> dict:
    message = {"proposalId": row["proposal_id"], "proposalType": row["proposal_type"], "evidenceUri": EVIDENCE_URI,
               "evidenceSha256": "a" * 64, "approverPseudonym": "USR-APPROVER01",
               "approvedAtUtc": APPROVED_AT.isoformat(), "stage": "pre-execution"}
    message.update(overrides)
    return message


def snapshot(**overrides) -> execution.GoldSnapshot:
    values = {
        "as_of_date": "2026-09-18",
        "entities": {"ENT001": {"active": "Y", "functional_currency": "SEK"},
                     "ENT007": {"active": "Y", "functional_currency": "SEK"}},
        "liquidity": {"ENT001": {"headroom_to_buffer_sek": 500_000_000}},
        "fx_to_sek": {"EUR": 11.5, "USD": 10.6},
        "counterparties": [
            {"bank_id": "BNK01", "bank_name": "Nordbank", "limit_sek": 1_000_000_000, "total_exposure_sek": 600_000_000},
            {"bank_id": "BNK02", "bank_name": "Baltic", "limit_sek": 1_000_000_000, "total_exposure_sek": 100_000_000},
            {"bank_id": "BNK03", "bank_name": "Breach", "limit_sek": 1_000_000_000, "total_exposure_sek": 0,
             "limit_status": "Limit breach"},
        ],
        "guardrails": clean_reference(),
    }
    values.update(overrides)
    return execution.GoldSnapshot(**values)


def check(row, message=None, sha="a" * 64, snap=None, distinct=True):
    return execution.pre_execution_checks(message or approval_message(row), row, sha,
                                          snapshot() if snap is None else snap, distinct, NOW, 0)


def rules(result) -> dict[str, str]:
    return {d.rule_id: d.outcome for d in result.decisions}


class PreExecutionTests(unittest.TestCase):
    def test_funding_passes_and_builds_loan(self):
        result = check(ledger_row("Funding"))
        self.assertEqual(result.outcome, execution.PASS_OUTCOME, rules(result))
        i = result.instruction
        self.assertEqual((i["instrumentType"], i["lenderEntityId"], i["borrowerEntityId"]),
                         ("IntercompanyLoan", "ENT001", "ENT007"))
        self.assertEqual(i["executionId"], "EXE-FND-ABCDEF12-01")
        self.assertEqual(i["amountSek"], 23_000_000)
        self.assertTrue(execution.is_business_day(dt.date.fromisoformat(i["valueDate"])))

    def test_funding_guardrail_route_is_blocked_for_delegated_authority_but_signed_off_by_a_person(self):
        row = ledger_row("Funding")
        ref = clean_reference(daily_funded_sek=9_000_000)
        human = check(row, snap=snapshot(guardrails=ref))
        self.assertEqual(rules(human)["GR-DAILY-01"], policy.INFO)
        delegated_row = ledger_row("Funding", approval={"decision": "Approved", "approver_pseudonym": execution.DELEGATED_APPROVER,
                                                        "evidence_uri": EVIDENCE_URI})
        delegated = execution.pre_execution_checks(approval_message(delegated_row), delegated_row, "a" * 64,
                                                   snapshot(guardrails=ref), True, NOW, 0,
                                                   {"Funding": 50_000_000})
        self.assertEqual(rules(delegated)["GR-DAILY-01"], policy.BLOCK)
        self.assertEqual(delegated.outcome, execution.BLOCK_OUTCOME)

    def test_funding_blocks_without_credit_facility_or_reference(self):
        row = ledger_row("Funding")
        self.assertEqual(rules(check(row, snap=snapshot(guardrails=clean_reference(facilities={}))))["GR-CREDIT-01"],
                         policy.BLOCK)
        self.assertEqual(rules(check(row, snap=snapshot(guardrails=None)))["GR-DATA-01"], policy.BLOCK)

    def test_hedge_picks_lowest_post_trade_utilisation_and_skips_breached_bank(self):
        result = check(ledger_row("Hedge"))
        self.assertEqual(result.outcome, execution.PASS_OUTCOME, rules(result))
        self.assertEqual(result.instruction["counterparty"], "BNK02")
        self.assertEqual(result.instruction["side"], "Buy")

    def test_informational_proposal_is_no_execution(self):
        row = ledger_row("Alert")
        result = check(row, snap=None)
        self.assertEqual(result.outcome, execution.NO_EXECUTION, rules(result))
        self.assertIsNone(result.instruction)

    def test_tampered_evidence_blocks(self):
        result = check(ledger_row("Funding"), sha="b" * 64)
        self.assertEqual(result.outcome, execution.BLOCK_OUTCOME)
        self.assertEqual(rules(result)["PX-EVIDENCE-01"], policy.BLOCK)
        self.assertIsNone(result.instruction)

    def test_ledger_not_approved_blocks(self):
        result = check(ledger_row("Funding", status="Rejected"))
        self.assertEqual(rules(result)["PX-APPROVAL-01"], policy.BLOCK)

    def test_message_must_match_ledger_approval(self):
        row = ledger_row("Funding")
        result = check(row, approval_message(row, approverPseudonym="USR-SOMEONEELSE"))
        self.assertEqual(rules(result)["PX-APPROVAL-01"], policy.BLOCK)

    def test_four_eyes(self):
        row = ledger_row("Funding", requested_by="USR-APPROVER01")
        self.assertEqual(rules(check(row))["PX-4EYES-01"], policy.BLOCK)
        self.assertEqual(check(row, distinct=False).outcome, execution.PASS_OUTCOME)

    def test_future_approval_time_blocks(self):
        row = ledger_row("Funding")
        result = check(row, approval_message(row, approvedAtUtc=(NOW + dt.timedelta(hours=1)).isoformat()))
        self.assertEqual(rules(result)["RC-MIF-02"], policy.BLOCK)

    def test_gold_unavailable_blocks_executable_types(self):
        result = execution.pre_execution_checks(approval_message(ledger_row("Funding")), ledger_row("Funding"),
                                                "a" * 64, None, True, NOW, 0)
        self.assertEqual(rules(result)["PX-GOLD-01"], policy.BLOCK)

    def test_mandate_and_liquidity_limits(self):
        row = ledger_row("Funding")
        row["payload"]["amounts"] = [{"currency": "EUR", "amount": 10_000_000}]  # SEK 115m > SEK 50m mandate
        self.assertEqual(rules(check(row))["PX-MANDATE-01"], policy.BLOCK)
        thin = snapshot(liquidity={"ENT001": {"headroom_to_buffer_sek": 1_000_000}})
        self.assertEqual(rules(check(ledger_row("Funding"), snap=thin))["PX-LIQ-01"], policy.BLOCK)

    def test_missing_fx_rate_blocks(self):
        result = check(ledger_row("Funding"), snap=snapshot(fx_to_sek={}))
        self.assertEqual(rules(result)["PX-INSTR-01"], policy.BLOCK)

    def test_no_bank_with_capacity_blocks_hedge(self):
        full = snapshot(counterparties=[{"bank_id": "BNK01", "limit_sek": 100_000_000, "total_exposure_sek": 79_000_000}])
        self.assertEqual(rules(check(ledger_row("Hedge"), snap=full))["PX-CP-01"], policy.BLOCK)

    def test_instruction_hash_is_stable(self):
        a = check(ledger_row("Funding")).instruction
        b = copy.deepcopy(a)
        self.assertEqual(execution.instruction_sha256(a), execution.instruction_sha256(dict(reversed(list(b.items())))))
        b["amount"] += 1
        self.assertNotEqual(execution.instruction_sha256(a), execution.instruction_sha256(b))


class ConfirmationAndCompareTests(unittest.TestCase):
    def setUp(self):
        self.loan = check(ledger_row("Funding")).instruction
        self.hedge = check(ledger_row("Hedge")).instruction

    def test_pending_until_delay(self):
        self.assertIsNone(execution.simulate_confirmation(self.loan, NOW, NOW + dt.timedelta(seconds=10), 45))
        self.assertEqual(execution.compare(self.loan, None), (execution.AWAITING, []))

    def test_full_fill_matches(self):
        confirmation = execution.simulate_confirmation(self.loan, NOW, NOW + dt.timedelta(minutes=1), 45)
        self.assertEqual(execution.compare(self.loan, confirmation), (execution.MATCHED, []))

    def test_large_fx_forward_is_partially_filled(self):
        big = dict(self.hedge, amount=6_000_000, amountSek=63_600_000)
        confirmation = execution.simulate_confirmation(big, NOW, NOW + dt.timedelta(minutes=1), 45)
        status, differences = execution.compare(big, confirmation)
        self.assertEqual(status, execution.PARTIAL_FILL)
        self.assertEqual(differences[0]["unfilled"], 1_200_000)

    def test_value_date_rolled_by_bank_is_a_break(self):
        confirmation = execution.simulate_confirmation(self.loan, NOW, NOW + dt.timedelta(minutes=1), 45)
        confirmation["valueDate"] = "2026-12-28"
        status, differences = execution.compare(self.loan, confirmation)
        self.assertEqual(status, execution.BREAK)
        self.assertEqual(differences[0]["field"], "valueDate")

    def test_rejected_is_a_break(self):
        status, _ = execution.compare(self.loan, {"status": "Rejected", "amount": 0,
                                                  **{k: self.loan[k] for k in ("currency", "counterparty", "valueDate")}})
        self.assertEqual(status, execution.BREAK)

    def test_reconciliation_breaks_after_max_attempts(self):
        self.assertEqual(reconciliation.decide(self.loan, None, 0, 6)[0], execution.AWAITING)
        status, differences = reconciliation.decide(self.loan, None, 5, 6)
        self.assertEqual(status, execution.BREAK)
        self.assertEqual(differences[0]["rule"], "RC-EMIR-05")


class FakeStore:
    def __init__(self):
        self.items = {}

    def get(self, key):
        return copy.deepcopy(self.items.get(key))

    def put_new(self, key, value):
        if key in self.items:
            return False
        self.items[key] = copy.deepcopy(value)
        return True


class EmirPreparationTests(unittest.TestCase):
    def simulated_fill(self):
        instruction = {
            "executionId": "EXE-HEDGE-1", "instrumentType": "FxForward", "tradeDate": "2026-11-27",
            "entityId": "ENT001", "currency": "CZK", "amount": 100, "amountSek": 50_000_000, "side": "Sell",
            "valueDate": "2027-02-23", "counterparty": "BNK002",
        }
        confirmed_at = dt.datetime(2026, 11, 30, 8, tzinfo=dt.timezone.utc)
        fill = execution.simulate_confirmation(instruction, confirmed_at, confirmed_at, 0)
        return {
            "execution_id": instruction["executionId"], "proposal_id": "HEDGE-1",
            "bank_reference": fill["bankReference"], "instruction": instruction, "confirmation": fill,
            "reconciliation_status": "PartialFill", "reconciliation_evidence_uri": EVIDENCE_URI,
        }

    def test_partial_fill_uses_bank_amount_trade_date_and_stable_internal_id(self):
        row = self.simulated_fill()
        with mock.patch.object(control_api.ledger, "list_emir_fills", return_value=[row]) as read:
            [report] = control_api.executions(limit=100, emir_only=True)
        read.assert_called_once_with(100)
        self.assertEqual(report["report_id"], "EMIR-POV-EXE-HEDGE-1")
        self.assertEqual(report["due_date"], "2026-11-30")
        self.assertEqual(report["confirmed_amount"], "80.0")
        self.assertEqual(report["confirmed_currency"], "CZK")
        self.assertEqual(report["reconciliation_evidence_uri"], EVIDENCE_URI)
        self.assertEqual(report["filing_status"], "No repository evidence in PoV")
        with self.assertRaisesRegex(ValueError, "Confirmation identifiers do not match"):
            emir.preparation_record({**row, "bank_reference": "different"})

    def test_accepts_legacy_simulator_fills_but_not_unrecognised_fills_or_breaks(self):
        row = self.simulated_fill()
        self.assertFalse(emir.can_export({**row, "reconciliation_status": "Break"}))
        del row["confirmation"]["emirSimulationProfile"]
        self.assertTrue(emir.preparation_record(row)["xml_download_available"])
        self.assertFalse(emir.can_export({**row, "reconciliation_status": "Break"}))
        row["confirmation"]["amount"] = 79
        with mock.patch.object(control_api.ledger, "list_emir_fills", return_value=[row]):
            with self.assertRaises(control_api.HTTPException) as error:
                control_api.emir_xml(row["execution_id"])
        self.assertEqual(error.exception.status_code, 409)

    def test_iso_20022_download_validates_against_esma_and_uses_confirmed_notional(self):
        archive = os.environ.get("ESMA_EMIR_SCHEMA_ZIP")
        if archive:
            with ZipFile(archive) as source:
                schema = emir.etree.XMLSchema(emir.etree.fromstring(emir_schema.extract(source)))
        elif emir_schema.SCHEMA_PATH.is_file():
            schema = emir_schema.schema()
        else:
            self.skipTest("Set ESMA_EMIR_SCHEMA_ZIP to the official ESMA incoming package to run schema integration.")
        row = self.simulated_fill()
        del row["confirmation"]["emirSimulationProfile"]
        with mock.patch.object(control_api.ledger, "list_emir_fills", return_value=[row]) as read, \
                mock.patch.object(emir, "schema", return_value=schema):
            response = control_api.emir_xml(row["execution_id"])
        read.assert_called_once_with(1, execution_id=row["execution_id"])
        self.assertEqual(response.headers["content-type"], "application/xml")
        self.assertIn("SIMULATION-NOT-FOR-FILING", response.headers["content-disposition"])
        self.assertIn(b"NOT FOR FILING", response.body)
        document = emir.etree.fromstring(response.body)
        schema.assertValid(document)
        amount = document.find(f".//{{{emir.NS}}}FrstLeg/{{{emir.NS}}}Amt/{{{emir.NS}}}Amt")
        self.assertEqual((amount.text, amount.get("Ccy")), ("80.0", "CZK"))

    def test_default_execution_listing_is_unchanged(self):
        with mock.patch.object(control_api.ledger, "list_executions", return_value=[{"execution_id": "EXE-FUND-1"}]):
            self.assertEqual(control_api.executions(limit=100), [{"execution_id": "EXE-FUND-1"}])


class BankSimulatorTests(unittest.TestCase):
    def client(self, *roles):
        caller = Caller("00000000-0000-0000-0000-000000000009", "app", frozenset(roles), "Adapter", True)
        bank_simulator.app.dependency_overrides[authenticate] = lambda: caller
        self.addCleanup(bank_simulator.app.dependency_overrides.clear)
        store = mock.patch.object(bank_simulator, "store", FakeStore())
        store.start()
        self.addCleanup(store.stop)
        return TestClient(bank_simulator.app)

    def setUp(self):
        self.instruction = check(ledger_row("Funding")).instruction
        self.key = {"Idempotency-Key": self.instruction["executionId"]}

    def test_submit_is_idempotent(self):
        client = self.client(bank_simulator.EXECUTE)
        first = client.post("/instructions", json=self.instruction, headers=self.key)
        again = client.post("/instructions", json=self.instruction, headers=self.key)
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(first.json()["bankReference"], again.json()["bankReference"])

    def test_key_reuse_with_different_body_is_409(self):
        client = self.client(bank_simulator.EXECUTE)
        client.post("/instructions", json=self.instruction, headers=self.key)
        changed = dict(self.instruction, amount=self.instruction["amount"] + 1)
        self.assertEqual(client.post("/instructions", json=changed, headers=self.key).status_code, 409)

    def test_key_must_equal_execution_id(self):
        client = self.client(bank_simulator.EXECUTE)
        response = client.post("/instructions", json=self.instruction, headers={"Idempotency-Key": "EXE-OTHER-1"})
        self.assertEqual(response.status_code, 422)

    def test_confirmations_reader_cannot_submit(self):
        client = self.client(bank_simulator.READ_CONFIRMATIONS)
        self.assertEqual(client.post("/instructions", json=self.instruction, headers=self.key).status_code, 403)

    def test_agent_cannot_reach_either_operation(self):
        client = self.client("Treasury.Agent")
        self.assertEqual(client.post("/instructions", json=self.instruction, headers=self.key).status_code, 403)
        self.assertEqual(client.get(f"/instructions/{self.instruction['executionId']}").status_code, 403)

    def test_confirmation_pending_then_filled(self):
        client = self.client(bank_simulator.EXECUTE, bank_simulator.READ_CONFIRMATIONS)
        client.post("/instructions", json=self.instruction, headers=self.key)
        path = f"/instructions/{self.instruction['executionId']}"
        self.assertEqual(client.get(path).status_code, 202)
        later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)
        with mock.patch.object(bank_simulator, "_now", return_value=later):
            response = client.get(path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "Filled")
        self.assertEqual(client.get("/instructions/EXE-FND-UNKNOWN-01").status_code, 404)


class ServiceFlowTests(unittest.TestCase):
    """Handlers with the ledger, bus, evidence and bank calls mocked: idempotency and refusal paths."""

    def test_validator_replays_stored_result_on_redelivery(self):
        stored = {"outcome": "Pass", "instruction": {"executionId": "EXE-FND-ABCDEF12-01"},
                  "instruction_sha256": "c" * 64, "evidence_uri": "u", "checked_at": NOW}
        with mock.patch.object(regulatory_validator.ledger, "get_validation", return_value=stored), \
                mock.patch.object(regulatory_validator.bus, "send") as send, \
                mock.patch.object(regulatory_validator.execution, "pre_execution_checks") as checks:
            label = regulatory_validator.process(json.dumps({"proposalId": "FND-ABCDEF12-01"}), None, "m")
        self.assertIn("replayed", label)
        checks.assert_not_called()
        self.assertEqual(send.call_args.kwargs["message_id"], "FND-ABCDEF12-01-validated")

    def test_validator_rejects_unknown_stage(self):
        with self.assertRaises(worker.Poison):
            regulatory_validator.process(json.dumps({"proposalId": "FND-1", "stage": "post-trade"}), None, "m")

    def test_adapter_refuses_without_pass(self):
        with mock.patch.object(execution_adapter.ledger, "get_validation", return_value={"outcome": "Block"}):
            with self.assertRaises(worker.Poison):
                execution_adapter.process(json.dumps({"proposalId": "FND-ABCDEF12-01"}), None, "m")

    def test_adapter_refuses_hash_mismatch(self):
        instruction = check(ledger_row("Funding")).instruction
        validation = {"outcome": "Pass", "instruction": instruction,
                      "instruction_sha256": execution.instruction_sha256(instruction)}
        with mock.patch.object(execution_adapter.ledger, "get_validation", return_value=validation), \
                mock.patch.object(execution_adapter, "submit") as submit:
            with self.assertRaises(worker.Poison):
                execution_adapter.process(json.dumps({"proposalId": "FND-ABCDEF12-01",
                                                      "instructionSha256": "0" * 64}), None, "m")
        submit.assert_not_called()

    def test_reconciliation_ignores_already_final(self):
        record = {"execution_id": "EXE-FND-ABCDEF12-01", "proposal_id": "FND-ABCDEF12-01", "status": "Executed"}
        with mock.patch.object(reconciliation.ledger, "get_execution", return_value=record), \
                mock.patch.object(reconciliation, "fetch_confirmation") as fetch:
            label = reconciliation.process(json.dumps({"executionId": "EXE-FND-ABCDEF12-01", "attempt": 2}), None, "m")
        self.assertIn("already final", label)
        fetch.assert_not_called()


class FakeMessage:
    message_id = "m-1"
    application_properties = None

    def __str__(self):
        return "{}"


class ConsumerTests(unittest.TestCase):
    def run_handler(self, handler):
        receiver = mock.Mock()
        consumer = worker.Consumer("q", handler, mock.Mock())
        consumer.handle(receiver, FakeMessage())
        return receiver, consumer

    def test_success_completes(self):
        receiver, consumer = self.run_handler(lambda *a: "ok")
        receiver.complete_message.assert_called_once()
        self.assertEqual(consumer.status["processed"], 1)

    def test_poison_dead_letters(self):
        def handler(*_):
            raise worker.Poison("bad")
        receiver, consumer = self.run_handler(handler)
        receiver.dead_letter_message.assert_called_once()
        receiver.complete_message.assert_not_called()
        self.assertEqual(consumer.status["deadLettered"], 1)

    def test_transient_error_abandons(self):
        def handler(*_):
            raise RuntimeError("bank down")
        receiver, _ = self.run_handler(handler)
        receiver.abandon_message.assert_called_once()


class WorkflowRouterTests(unittest.TestCase):
    def setUp(self):
        self.sent = []
        patcher = mock.patch.object(workflow_router.bus, "send",
                                    side_effect=lambda queue, body, **kw: self.sent.append((queue, body, kw)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_approval_goes_to_pre_execution_check_never_to_execution(self):
        workflow_router.route_approval(json.dumps({"proposalId": "P-1", "evidenceUri": "u"}))
        (queue, body, kw), = self.sent
        self.assertEqual(queue, "regulatory-checks")
        self.assertEqual(body["stage"], "pre-execution")
        self.assertEqual(body["evidenceUri"], "u")
        self.assertEqual(kw["message_id"], "P-1-pre-execution")
        self.assertEqual(kw["properties"]["correlationId"], "P-1")

    def test_only_pass_with_hash_reaches_execution(self):
        for outcome, sha in (("Block", "a" * 64), ("NoExecution", None), ("Pass", None)):
            workflow_router.route_validation_result(json.dumps(
                {"proposalId": "P-1", "outcome": outcome, "instructionSha256": sha}))
        self.assertEqual(self.sent, [])
        workflow_router.route_validation_result(json.dumps(
            {"proposalId": "P-1", "outcome": "Pass", "executionId": "E-1", "instructionSha256": "a" * 64,
             "evidenceUri": "ev"}))
        (queue, body, kw), = self.sent
        self.assertEqual(queue, "execution-requests")
        self.assertEqual(body, {"proposalId": "P-1", "executionId": "E-1", "instructionSha256": "a" * 64,
                                "validationEvidenceUri": "ev"})
        self.assertEqual(kw["message_id"], "P-1-execute")

    def test_awaiting_confirmation_schedules_next_attempt(self):
        with mock.patch.dict(os.environ, {"RECHECK_DELAY_SECONDS": "30"}):
            workflow_router.route_reconciliation_event(json.dumps(
                {"executionId": "E-1", "proposalId": "P-1", "attempt": 2, "status": "AwaitingConfirmation"}))
        (queue, body, kw), = self.sent
        self.assertEqual(queue, "execution-results")
        self.assertEqual(body, {"executionId": "E-1", "proposalId": "P-1", "attempt": 3})
        self.assertEqual(kw["message_id"], "E-1-recheck-3")
        self.assertEqual(kw["delay_seconds"], 30.0)

    def test_final_statuses_end_the_loop(self):
        for status in ("Matched", "Break"):
            workflow_router.route_reconciliation_event(json.dumps(
                {"executionId": "E-1", "proposalId": "P-1", "attempt": 1, "status": status}))
        self.assertEqual(self.sent, [])

    def test_malformed_messages_are_poison(self):
        cases = [(workflow_router.route_approval, "not json"), (workflow_router.route_approval, "{}"),
                 (workflow_router.route_validation_result, "[]"),
                 (workflow_router.route_reconciliation_event, json.dumps({"executionId": "E-1"})),
                 (workflow_router.route_reconciliation_event, json.dumps(
                     {"executionId": "E-1", "proposalId": "P-1", "attempt": "x", "status": "AwaitingConfirmation"}))]
        for route, body in cases:
            with self.assertRaises(worker.Poison):
                route(body)
        self.assertEqual(self.sent, [])

    def test_router_listens_on_the_three_lane_queues(self):
        self.assertEqual([c.queue for c in workflow_router.consumers],
                         ["approval-requests", "regulatory-results", "reconciliation-events"])
        self.assertEqual(TestClient(workflow_router.app).get("/health").json()["service"], "workflow-router")


if __name__ == "__main__":
    unittest.main()
