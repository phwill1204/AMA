"""Write-once evidence records in the immutable audit archive (version-level WORM, 7-year retention)."""

from __future__ import annotations

import hashlib
import json

from azure.storage.blob import BlobServiceClient, ContentSettings

from .azure_clients import credential
from .config import settings

DECISION_RECORDS = "decision-records"


def canonical(record: dict) -> bytes:
    return json.dumps(record, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def write(container: str, path: str, record: dict) -> dict:
    """Upload without overwrite; returns the blob URI and SHA-256 so the ledger can bind to the exact evidence."""
    body = canonical(record)
    digest = hashlib.sha256(body).hexdigest()
    service = BlobServiceClient(settings().audit_blob_endpoint, credential=credential())
    blob = service.get_blob_client(container, path)
    blob.upload_blob(
        body,
        overwrite=False,
        content_settings=ContentSettings(content_type="application/json"),
        metadata={"sha256": digest},
    )
    return {"uri": blob.url, "sha256": digest}
