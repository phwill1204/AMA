"""OpenTelemetry to Application Insights using Entra authentication (local auth is disabled on the resource)."""

from __future__ import annotations

import logging

from .azure_clients import credential
from .config import settings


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
