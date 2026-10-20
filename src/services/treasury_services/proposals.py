"""Proposal contract validation against src/agents/schemas/proposal.schema.json."""

from __future__ import annotations

import json
from functools import lru_cache

from jsonschema import Draft202012Validator, FormatChecker

from .config import ASSETS


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    schema = json.loads((ASSETS / "agents" / "schemas" / "proposal.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


@lru_cache(maxsize=1)
def proposal_schema() -> dict:
    return _validator().schema


def validate(proposal: dict) -> list[str]:
    """Return human-readable schema errors; an empty list means the proposal is valid."""
    errors = sorted(_validator().iter_errors(proposal), key=lambda e: list(e.absolute_path))
    return [f"{'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}" for e in errors][:20]


def table_name(reference: str) -> str:
    """Normalise 'wh_treasury_gold.treasury.fx_hedge_coverage' or 'treasury.fx_hedge_coverage' to 'fx_hedge_coverage'."""
    return reference.strip().strip("[]").split(".")[-1].strip("[]").lower()
