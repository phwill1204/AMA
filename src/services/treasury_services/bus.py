"""Service Bus messaging between agents, policy engine and the workflow router (Entra auth, private endpoint)."""

from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache

from azure.servicebus import ServiceBusClient, ServiceBusMessage

from .azure_clients import credential
from .config import settings

AGENT_PROPOSALS = "agent-proposals"
APPROVAL_REQUESTS = "approval-requests"
REGULATORY_CHECKS = "regulatory-checks"
REGULATORY_RESULTS = "regulatory-results"
EXECUTION_REQUESTS = "execution-requests"
EXECUTION_RESULTS = "execution-results"
RECONCILIATION_EVENTS = "reconciliation-events"


@lru_cache(maxsize=1)
def client() -> ServiceBusClient:
    return ServiceBusClient(settings().servicebus_fqdn, credential())


def send(queue: str, body: dict, message_id: str, properties: dict | None = None, subject: str = "",
         delay_seconds: float = 0) -> None:
    message = ServiceBusMessage(
        json.dumps(body),
        content_type="application/json",
        message_id=message_id,
        subject=subject or None,
        application_properties={k: v for k, v in (properties or {}).items() if v is not None},
    )
    if delay_seconds > 0:
        message.scheduled_enqueue_time_utc = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=delay_seconds)
    with client().get_queue_sender(queue) as sender:
        sender.send_messages(message)
