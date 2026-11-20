"""Offline checks for repository artefacts. Uses only the standard library.

Run from the repository root:
    python -m unittest discover -s tests -v
"""

import base64
import csv
import json
import pathlib
import py_compile
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "synthetic_treasury"
REGIONS = ("Europe", "MEA", "Asia")


class ArchitectureViewTests(unittest.TestCase):
    def test_editable_views_embed_the_current_svg_at_its_full_size(self):
        for name in ("treasury-agent-platform-layered", "treasury-pov-single-subscription"):
            with self.subTest(view=name):
                folder = ROOT / "docs" / "architecture"
                svg = (folder / f"{name}.svg").read_bytes()
                drawing = json.loads((folder / f"{name}.excalidraw").read_text(encoding="utf-8"))
                image, = drawing["elements"]
                embedded = drawing["files"][image["fileId"]]["dataURL"].split(",", 1)[1]
                self.assertEqual(base64.b64decode(embedded), svg)
                root = ET.fromstring(svg)
                self.assertEqual(image["width"], int(root.attrib["width"]))
                self.assertEqual(image["height"], int(root.attrib["height"]))

    def test_reporting_and_capacity_labels_distinguish_production_from_pov(self):
        folder = ROOT / "docs" / "architecture"
        def labels(name):
            root = ET.parse(folder / name).getroot()
            return "\n".join("".join(e.itertext()) for e in root.findall("{*}text"))
        production = labels("treasury-agent-platform-layered.svg")
        pov = labels("treasury-pov-single-subscription.svg")
        self.assertIn("F16", production)
        self.assertIn("no Power BI", production)
        self.assertNotIn("Power BIembedded", production)
        self.assertIn("Native charts", production)
        self.assertIn("Fabric F2", pov)
        self.assertIn("Power BI · PoV only; excluded from production baseline", pov)
        self.assertNotIn("Fabric F64", pov)
        self.assertNotIn("Signed images", pov)


def csv_row_count(path: pathlib.Path) -> int:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return max(sum(1 for _ in csv.reader(handle)) - 1, 0)


def manifest(package: str) -> dict:
    return json.loads((DATA / package / "manifest.json").read_text(encoding="utf-8"))


class SyntheticDataTests(unittest.TestCase):
    def test_manifest_counts_match_csv_rows(self):
        for package in ("Group_Wide",) + REGIONS:
            for table, expected in manifest(package)["tables"].items():
                with self.subTest(package=package, table=table):
                    path = DATA / package / "csv" / f"{table}.csv"
                    self.assertTrue(path.exists(), f"missing {path}")
                    self.assertEqual(csv_row_count(path), expected)

    def test_regions_cover_the_whole_group(self):
        self.assertEqual(manifest("Group_Wide")["entity_count"], 60)
        self.assertEqual(sum(manifest(r)["entity_count"] for r in REGIONS), 60)

    def test_every_package_is_marked_synthetic(self):
        for package in ("Group_Wide",) + REGIONS:
            with self.subTest(package=package):
                self.assertTrue(manifest(package)["synthetic"])

    def test_entity_names_are_unique_city_names(self):
        rows = read_csv(DATA / "Group_Wide" / "csv" / "entities.csv")
        names = [row["legal_name"] for row in rows]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("Valeron Germany Stuttgart Ltd", names)
        self.assertIn("Valeron Germany Berlin Ltd", names)
        self.assertFalse(any(re.search(r"\b\d{2}\b", name) for name in names))


class FabricArtefactTests(unittest.TestCase):
    def test_notebooks_compile(self):
        notebooks = sorted((ROOT / "fabric" / "notebooks").glob("*.py"))
        self.assertEqual(len(notebooks), 5)
        for notebook in notebooks:
            with self.subTest(notebook=notebook.name):
                compile(notebook.read_text(encoding="utf-8"), str(notebook), "exec")

    def test_pipelines_are_valid_json_with_known_placeholders(self):
        allowed = re.compile(
            r"__(TABLES_JSON|SCHEMA_JSON|KEYS_JSON|RULES_JSON|[A-Z]+_WORKSPACE_ID|[A-Z]+_LAKEHOUSE_ID|NB_[A-Z_]+_ID)__"
        )
        pipelines = sorted((ROOT / "fabric" / "pipelines").glob("*.json"))
        self.assertEqual(len(pipelines), 4)
        for pipeline in pipelines:
            with self.subTest(pipeline=pipeline.name):
                text = pipeline.read_text(encoding="utf-8")
                json.loads(text)
                for token in re.findall(r"__[A-Z0-9_]+__", text):
                    self.assertRegex(token, allowed)


class InfrastructureTests(unittest.TestCase):
    def test_resource_groups_follow_naming_convention(self):
        text = (ROOT / "infra" / "resource-groups.bicep").read_text(encoding="utf-8")
        names = re.findall(r"'(rg-treasury-[a-z]+-pov-swc)'", text)
        self.assertEqual(len(names), 8)
        self.assertEqual(len(set(names)), 8)


COMPLIANCE = DATA / "Compliance_Evidence"
CHECKS = ROOT / "src" / "control-plane" / "policy" / "regulatory-checks.json"
AGENTS = ROOT / "src" / "agents"


def read_csv(path: pathlib.Path) -> list:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def lei_is_valid(lei: str) -> bool:
    if not re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", lei):
        return False
    digits = "".join(str(int(ch, 36)) for ch in lei)
    return int(digits) % 97 == 1


class RegulatoryControlTests(unittest.TestCase):
    def rule_ids(self) -> set:
        checks = json.loads(CHECKS.read_text(encoding="utf-8"))["checks"]
        return {check["ruleId"] for check in checks}

    def test_compliance_manifest_counts_match_csv_rows(self):
        info = manifest("Compliance_Evidence")
        self.assertTrue(info["synthetic"])
        for table, expected in info["tables"].items():
            with self.subTest(table=table):
                self.assertEqual(csv_row_count(COMPLIANCE / "csv" / f"{table}.csv"), expected)

    def test_trades_and_entities_join_to_group_wide(self):
        group = DATA / "Group_Wide" / "csv"
        entities = {row["entity_id"] for row in read_csv(group / "entities.csv")}
        trades = {row["trade_id"] for row in read_csv(group / "emir_reports.csv")}
        for row in read_csv(COMPLIANCE / "csv" / "emir_scope_classification.csv"):
            with self.subTest(trade=row["trade_id"]):
                self.assertIn(row["trade_id"], trades)
                self.assertIn(row["entity_id"], entities)

    def test_lei_check_digits_are_valid(self):
        for row in read_csv(COMPLIANCE / "csv" / "lei_register.csv"):
            with self.subTest(party=row["party_id"]):
                self.assertTrue(lei_is_valid(row["lei"]), row["lei"])

    def test_schema_and_checks_load(self):
        schema = json.loads((AGENTS / "schemas" / "proposal.schema.json").read_text(encoding="utf-8"))
        self.assertIn("provenance", schema["properties"])
        self.assertIn("regulatoryContext", schema["properties"])
        self.assertGreaterEqual(len(self.rule_ids()), 15)

    def test_gap_ids_exist_in_assessment(self):
        assessment = (ROOT / "docs" / "compliance" / "regulatory-assessment.md").read_text(encoding="utf-8")
        for check in json.loads(CHECKS.read_text(encoding="utf-8"))["checks"]:
            for gap in check["gapIds"]:
                with self.subTest(rule=check["ruleId"], gap=gap):
                    self.assertIn(f"| {gap} |", assessment)

    def test_cited_rule_ids_exist(self):
        known = self.rule_ids()
        sources = [AGENTS / "shared" / "regulatory-guardrails.md", *AGENTS.glob("*/instructions.md")]
        sources += list((COMPLIANCE / "csv").glob("*.csv"))
        for path in sources:
            for rule in set(re.findall(r"RC-[A-Z0-9]+-\d{2}", path.read_text(encoding="utf-8-sig"))):
                with self.subTest(file=path.name, rule=rule):
                    self.assertIn(rule, known)

    def test_scenarios_reference_existing_records(self):
        for row in read_csv(COMPLIANCE / "csv" / "compliance_demo_scenarios.csv"):
            with self.subTest(scenario=row["scenario_id"]):
                table = COMPLIANCE / "csv" / f"{row['source_table']}.csv"
                self.assertTrue(table.exists())
                condition = re.search(r"(\w+)=(\w+)", row["record_reference"])
                if condition:
                    column, value = condition.groups()
                    self.assertTrue(any(r[column] == value for r in read_csv(table)))
                else:
                    self.assertIn(row["record_reference"], table.read_text(encoding="utf-8-sig"))

    def test_every_agent_follows_shared_guardrails(self):
        instructions = sorted(AGENTS.glob("*/instructions.md"))
        self.assertEqual(len(instructions), 6)
        for path in instructions:
            with self.subTest(agent=path.parent.name):
                self.assertIn("regulatory-guardrails.md", path.read_text(encoding="utf-8"))

    def test_cash_forecast_reads_active_registry_and_opening_position(self):
        text = (AGENTS / "cash-forecast" / "instructions.md").read_text(encoding="utf-8")
        self.assertIn('status = "Active"', text)
        self.assertIn("liquidity_position_entity", text)
        self.assertIn("cash_sek", text)

    def test_agents_run_production_models_from_adr_0006(self):
        adr = (ROOT / "docs" / "decisions" / "0006-per-agent-model-selection.md").read_text(encoding="utf-8")
        for path in AGENTS.glob("*/instructions.md"):
            text = path.read_text(encoding="utf-8")
            with self.subTest(agent=path.parent.name):
                self.assertNotIn("gpt-4.1-mini", text)
                model_line = next(line for line in text.splitlines() if line.startswith("**Model:**"))
                for model in re.findall(r"(gpt-[\w.-]+|mistral-[\w.-]+)", model_line):
                    self.assertIn(f"`{model}`", adr)


if __name__ == "__main__":
    unittest.main()
