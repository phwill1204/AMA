"""Offline checks for repository artefacts. Uses only the standard library.

Run from the repository root:
    python -m unittest discover -s tests -v
"""

import csv
import json
import pathlib
import py_compile
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "synthetic_treasury"
REGIONS = ("Europe", "MEA", "Asia")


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


class FabricArtefactTests(unittest.TestCase):
    def test_notebooks_compile(self):
        notebooks = sorted((ROOT / "fabric" / "notebooks").glob("*.py"))
        self.assertEqual(len(notebooks), 4)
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


if __name__ == "__main__":
    unittest.main()
