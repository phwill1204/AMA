"""OpenTelemetry to Application Insights using Entra authentication (local auth is disabled on the resource)."""

from __future__ import annotations

import json
import logging
from functools import lru_cache

from .azure_clients import credential
from .config import settings

log = logging.getLogger("treasury.telemetry")


def configure(service_name: str) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # The Azure SDK logs every HTTP request and response at INFO, which drowns application logs.
    logging.getLogger("azure").setLevel(logging.WARNING)
    connection_string = settings().app_insights_connection_string
    if not connection_string:
        return
    import os

    from azure.monitor.opentelemetry import configure_azure_monitor

    os.environ.setdefault("OTEL_SERVICE_NAME", service_name)
    configure_azure_monitor(
        connection_string=connection_string,
        credential=credential(),
        logger_name="treasury",
    )


@lru_cache(maxsize=1)
def _agent_cost_metrics():
    from opentelemetry import metrics

    meter = metrics.get_meter("treasury.agent-cost")
    return {
        "requests": meter.create_counter(
            "treasury.agent.requests",
            unit="{request}",
            description="Agent requests by completion status.",
        ),
        "tokens": meter.create_counter(
            "treasury.agent.tokens",
            unit="{token}",
            description="Model tokens consumed by treasury agent requests.",
        ),
        "cost": meter.create_histogram(
            "treasury.agent.estimated_cost",
            unit="USD",
            description="Estimated Azure retail model cost per treasury agent request.",
        ),
        "duration": meter.create_histogram(
            "treasury.agent.duration",
            unit="ms",
            description="Treasury agent request duration.",
        ),
    }


def record_agent_request(event: dict) -> None:
    """Emit one privacy-safe log event and low-cardinality metrics for an agent run."""
    dimensions = {
        "eventName": "TreasuryAgentRequestCost",
        "runId": event["runId"],
        "agent": event["agent"],
        "model": event["model"],
        "status": event["status"],
        "pricingVersion": event["pricingVersion"],
        "pricingStatus": event["pricingStatus"],
        "modelCalls": event["modelCalls"],
        "inputTokens": event["inputTokens"],
        "cachedInputTokens": event["cachedInputTokens"],
        "outputTokens": event["outputTokens"],
        "totalTokens": event["totalTokens"],
        "durationMs": event["durationMs"],
        "toolCalls": event["toolCalls"],
        "proposals": event["proposals"],
    }
    if event["estimatedCostUsd"] is not None:
        dimensions["estimatedCostUsd"] = event["estimatedCostUsd"]
    log.info(
        "TreasuryAgentRequestCost %s",
        json.dumps(dimensions, separators=(",", ":"), sort_keys=True),
        extra={"custom_dimensions": dimensions},
    )

    metrics = _agent_cost_metrics()
    attributes = {
        "treasury.agent": event["agent"],
        "gen_ai.request.model": event["model"],
        "treasury.status": event["status"],
        "treasury.pricing.version": event["pricingVersion"],
    }
    metrics["requests"].add(1, attributes)
    metrics["duration"].record(event["durationMs"], attributes)
    for token_type, count in (
        ("input", event["inputTokens"]),
        ("cached_input", event["cachedInputTokens"]),
        ("output", event["outputTokens"]),
    ):
        metrics["tokens"].add(count, {**attributes, "gen_ai.token.type": token_type})
    if event["estimatedCostUsd"] is not None:
        metrics["cost"].record(event["estimatedCostUsd"], attributes)
