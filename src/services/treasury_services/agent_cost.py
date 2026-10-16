"""Per-request token accounting and estimated Azure model cost."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

PRICING_VERSION = "azure-retail-2026-10-02"
PRICE_BASIS = "USD per 1M tokens, Azure retail list price, EU Data Zone Standard"
_MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class ModelPrice:
    input_per_million: Decimal
    cached_input_per_million: Decimal
    output_per_million: Decimal


MODEL_PRICES = {
    "gpt-6-sol": ModelPrice(Decimal("2.40"), Decimal("0.24"), Decimal("12.00")),
    "gpt-5.4-mini": ModelPrice(Decimal("0.82"), Decimal("0.08"), Decimal("4.95")),
}


def _value(source: Any, name: str, default: Any = 0) -> Any:
    if source is None:
        return default
    if isinstance(source, dict):
        return source.get(name, default)
    return getattr(source, name, default)


@dataclass
class RequestUsage:
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    model_calls: int = 0

    def add_response(self, response: Any) -> None:
        usage = _value(response, "usage", None)
        if usage is None:
            return
        input_tokens = max(0, int(_value(usage, "input_tokens", 0) or 0))
        details = _value(usage, "input_tokens_details", None)
        cached_tokens = max(0, int(_value(details, "cached_tokens", 0) or 0))
        self.input_tokens += input_tokens
        self.cached_input_tokens += min(cached_tokens, input_tokens)
        self.output_tokens += max(0, int(_value(usage, "output_tokens", 0) or 0))
        self.model_calls += 1

    @property
    def uncached_input_tokens(self) -> int:
        return max(0, self.input_tokens - self.cached_input_tokens)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def estimated_cost(self, model: str) -> Decimal | None:
        price = MODEL_PRICES.get(model)
        if price is None:
            return None
        cost = (
            Decimal(self.uncached_input_tokens) * price.input_per_million
            + Decimal(self.cached_input_tokens) * price.cached_input_per_million
            + Decimal(self.output_tokens) * price.output_per_million
        ) / _MILLION
        return cost.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)

    def as_dict(self, model: str) -> dict:
        cost = self.estimated_cost(model)
        return {
            "modelCalls": self.model_calls,
            "inputTokens": self.input_tokens,
            "cachedInputTokens": self.cached_input_tokens,
            "uncachedInputTokens": self.uncached_input_tokens,
            "outputTokens": self.output_tokens,
            "totalTokens": self.total_tokens,
            "estimatedCostUsd": float(cost) if cost is not None else None,
            "pricingVersion": PRICING_VERSION,
            "priceBasis": PRICE_BASIS,
            "pricingStatus": "estimated" if cost is not None else "unavailable",
        }
