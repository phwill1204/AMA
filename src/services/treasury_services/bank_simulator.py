"""Simulated bank / TMS behind the private execution APIM (proof of value only; replace with the real connector).

POST /instructions        accept an instruction once per Idempotency-Key (same body -> same acknowledgement,
                          different body -> 409), like a bank payment/trade API.
GET  /instructions/{id}   202 Pending until the confirmation delay has passed, then the bank confirmation.
                          FX forwards of SEK 50m or more are only 80% filled, and value dates roll past holidays,
                          so reconciliation has real differences to find.
State lives in the runtime storage account (container bank-simulator) so restarts and scale-out are safe.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse

from . import execution, telemetry
from .auth import Caller, require_roles
from .azure_clients import credential
from .config import settings

log = logging.getLogger("treasury.bank_simulator")
telemetry.configure("bank-simulator")
app = FastAPI(title="Simulated Bank / TMS", docs_url=None, redoc_url=None)

EXECUTE = "Treasury.Execute"
READ_CONFIRMATIONS = "Treasury.Confirmations.Read"
_ID = re.compile(r"^EXE-[A-Z]+-[0-9A-Z-]+$")
_REQUIRED = ("executionId", "proposalId", "instrumentType", "currency", "amount", "valueDate")


class BlobStore:
    def __init__(self) -> None:
        self._container = None

    def _client(self):
        if self._container is None:
            from azure.storage.blob import BlobServiceClient

            cfg = settings()
            service = BlobServiceClient(cfg.runtime_blob_endpoint, credential=credential())
            self._container = service.get_container_client(cfg.simulator_container)
        return self._container

    def get(self, key: str) -> dict | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return json.loads(self._client().download_blob(f"instructions/{key}.json").readall())
        except ResourceNotFoundError:
            return None

    def put_new(self, key: str, value: dict) -> bool:
        """Create once; False if another request created it first."""
        from azure.core.exceptions import ResourceExistsError

        try:
            self._client().upload_blob(f"instructions/{key}.json", json.dumps(value), overwrite=False)
            return True
        except ResourceExistsError:
            return False


store = BlobStore()


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def acknowledgement(record: dict) -> dict:
    instruction = record["instruction"]
    return {"executionId": instruction["executionId"], "status": "Accepted",
            "bankReference": record["bankReference"], "receivedAtUtc": record["receivedAtUtc"]}


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "bank-simulator", "confirmDelaySeconds": settings().confirm_delay_seconds}


@app.post("/instructions")
def submit_instruction(
    instruction: dict,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    caller: Caller = Depends(require_roles(EXECUTE)),
):
    missing = [k for k in _REQUIRED if instruction.get(k) in (None, "")]
    if missing or not _ID.match(str(instruction.get("executionId"))):
        raise HTTPException(status_code=422, detail=f"Invalid instruction; missing {missing}.")
    if idempotency_key != instruction["executionId"]:
        raise HTTPException(status_code=422, detail="Idempotency-Key must equal executionId.")
    digest = execution.instruction_sha256(instruction)
    existing = store.get(idempotency_key)
    if existing is None:
        record = {"instruction": instruction, "instructionSha256": digest, "receivedAtUtc": _now().isoformat(),
                  "bankReference": execution.simulate_confirmation(instruction, _now(), _now(), 0)["bankReference"],
                  "submittedBy": caller.pseudonym}
        if store.put_new(idempotency_key, record):
            log.info("Accepted %s from %s", idempotency_key, caller.pseudonym)
            return JSONResponse(acknowledgement(record), status_code=201)
        existing = store.get(idempotency_key)
    if existing["instructionSha256"] != digest:
        raise HTTPException(status_code=409, detail="Idempotency-Key reused with a different instruction.")
    return JSONResponse(acknowledgement(existing), status_code=200)


@app.get("/instructions/{execution_id}")
def confirmation(execution_id: str, caller: Caller = Depends(require_roles(READ_CONFIRMATIONS, EXECUTE))):
    if not _ID.match(execution_id):
        raise HTTPException(status_code=404, detail="Unknown instruction.")
    record = store.get(execution_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Unknown instruction.")
    received = dt.datetime.fromisoformat(record["receivedAtUtc"])
    confirmed = execution.simulate_confirmation(record["instruction"], received, _now(),
                                                settings().confirm_delay_seconds)
    if confirmed is None:
        return JSONResponse({"executionId": execution_id, "status": "Pending",
                             "bankReference": record["bankReference"]}, status_code=202)
    return confirmed
