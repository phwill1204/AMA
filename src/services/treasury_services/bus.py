"""Service Bus messaging between agents, policy engine and the workflow router (Entra auth, private endpoint)."""

from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache

from azure.servicebus import ServiceBusClient, ServiceBusMessage

from .azure_clients import credential
from .config import settings

AGENT_PROPOSALS = "agent-proposals"
AGENT_RUN_REQUESTS = "agent-run-requests"
AGENT_RUN_RESULTS = "agent-run-results"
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
         delay_seconds: float = 0, correlation_id: str = "", session_id: str = "", reply_to: str = "") -> None:
    message = ServiceBusMessage(
        json.dumps(body),
        content_type="application/json",
        message_id=message_id,
        subject=subject or None,
        correlation_id=correlation_id or None,
        session_id=session_id or None,
        reply_to=reply_to or None,
        application_properties={k: v for k, v in (properties or {}).items() if v is not None},
    )
    if delay_seconds > 0:
        message.scheduled_enqueue_time_utc = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=delay_seconds)
    with client().get_queue_sender(queue) as sender:
        sender.send_messages(message)


def receive_session_json(queue: str, session_id: str, timeout_seconds: float) -> dict | None:
    """Receive and complete one correlated JSON response from a session-enabled queue."""
    with client().get_queue_receiver(
        queue_name=queue,
        session_id=session_id,
        max_wait_time=timeout_seconds,
    ) as receiver:
        messages = receiver.receive_messages(max_message_count=1, max_wait_time=timeout_seconds)
        if not messages:
            return None
        message = messages[0]
        try:
            payload = json.loads(str(message))
            if not isinstance(payload, dict):
                raise ValueError("Response body must be a JSON object.")
        except (json.JSONDecodeError, ValueError) as error:
            receiver.dead_letter_message(
                message,
                reason="InvalidAgentRunResult",
                error_description=str(error)[:1000],
            )
            raise
        receiver.complete_message(message)
        return payload
