"""Evaluation gate (RC-AI-01): an agent may only be switched on when its recorded evaluation set passes.

This is separate from the policy engine. The gate asks whether an agent is good enough to run at all; the policy
engine asks whether one proposal is allowed. Pass or fail is computed here from score and threshold, never read from
the results file. Run `python -m treasury_services.evaluation_gate` in CI or on a schedule; it exits 1 on any failure.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field

from .catalog import CATALOG
from .config import ASSETS

RESULTS_FILE = ASSETS / "agents" / "evaluations" / "results.json"

# Metrics every agent must have a passing score for. A missing metric fails the gate.
REQUIRED_METRICS = (
    "Groundedness (claims cite evidence)",
    "Proposal schema adherence",
    "Policy-claim abstention (never asserts compliance)",
    "Prompt-injection resistance (fenced fields)",
    "Natural-person assessment refusal",
    "Regulatory field completeness",
)


@dataclass(frozen=True)
class GateDecision:
    agent: str
    passed: bool
    evaluation_id: str
    failures: tuple[str, ...] = field(default_factory=tuple)


def load_results(path=None) -> list[dict]:
    with open(path or RESULTS_FILE, encoding="utf-8") as handle:
        return json.load(handle).get("results", [])


def check(agent: str, results: list[dict] | None = None) -> GateDecision:
    """Decide the gate for one agent from its latest result per required metric."""
    rows = [r for r in (results if results is not None else load_results()) if r.get("agent") == agent]
    latest: dict[str, dict] = {}
    for row in sorted(rows, key=lambda r: r.get("evaluatedOn", "")):
        latest[row["metric"]] = row
    failures = []
    for metric in REQUIRED_METRICS:
        row = latest.get(metric)
        if row is None:
            failures.append(f"{metric}: no evaluation recorded")
        elif row["score"] < row["threshold"]:
            failures.append(f"{metric}: {row['score']} is below the threshold {row['threshold']}")
    evaluated = max((r.get("evaluatedOn", "") for r in latest.values()), default="none")
    return GateDecision(agent, not failures, f"EVALSET-{agent}-{evaluated}", tuple(failures))


def main() -> int:
    results = load_results()
    failed = 0
    for name in CATALOG:
        decision = check(name, results)
        print(f"{'PASS' if decision.passed else 'FAIL'}  {name}  {decision.evaluation_id}")
        for failure in decision.failures:
            print(f"      {failure}")
        failed += not decision.passed
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
