"""Shared Service Bus consumer loop for the execution-lane workers (peek-lock, idempotent handlers)."""

from __future__ import annotations

import logging
import threading
from typing import Callable

from . import bus


class Poison(ValueError):
    """The message can never succeed (malformed, wrong state, rejected by the bank): dead-letter it, don't retry."""


def prop(properties: dict | None, key: str) -> str | None:
    if not properties:
        return None
    value = properties.get(key.encode()) if key.encode() in properties else properties.get(key)
    return value.decode() if isinstance(value, bytes) else (str(value) if value is not None else None)


class Consumer:
    """Receives from one queue and calls handler(body, properties, message_id) -> label for each message.

    Success completes the message, Poison dead-letters it with the reason, anything else abandons it so Service Bus
    redelivers (and dead-letters after the queue's max delivery count). Handlers must therefore be idempotent.
    """

    def __init__(self, queue: str, handler: Callable[[str, dict | None, str], str], log: logging.Logger):
        self.queue, self.handler, self.log = queue, handler, log
        self.status = {"queue": queue, "running": False, "processed": 0, "deadLettered": 0, "lastError": None,
                       "lastItem": None}
        self._stop = threading.Event()

    def handle(self, receiver, message) -> None:
        try:
            label = self.handler(str(message), message.application_properties, str(message.message_id or ""))
            receiver.complete_message(message)
            self.status.update(processed=self.status["processed"] + 1, lastItem=label)
        except Poison as error:
            self.log.warning("Dead-lettering message %s: %s", message.message_id, error)
            receiver.dead_letter_message(message, reason=error.__class__.__name__,
                                         error_description=str(error)[:1000])
            self.status.update(deadLettered=self.status["deadLettered"] + 1, lastError=str(error)[:200])
        except Exception as error:
            self.log.exception("Processing failed; message will be retried or dead-lettered")
            self.status["lastError"] = error.__class__.__name__
            receiver.abandon_message(message)

    def run(self) -> None:
        self.status["running"] = True
        while not self._stop.is_set():
            try:
                with bus.client().get_queue_receiver(self.queue, max_wait_time=20) as receiver:
                    while not self._stop.is_set():
                        for message in receiver.receive_messages(max_message_count=10, max_wait_time=20):
                            self.handle(receiver, message)
            except Exception as error:
                self.log.exception("Receiver failed; reconnecting")
                self.status["lastError"] = error.__class__.__name__
                self._stop.wait(10)
        self.status["running"] = False

    def start(self) -> None:
        threading.Thread(target=self.run, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
