"""Write-once evidence records in the immutable audit archive (version-level WORM, 7-year retention)."""

from __future__ import annotations

import hashlib
import json

from azure.storage.blob import BlobServiceClient, ContentSettings

from .azure_clients import credential
from .config import settings

DECISION_RECORDS = "decision-records"
REGULATORY_EVIDENCE = "regulatory-evidence"
EXECUTION_EVIDENCE = "execution-evidence"


def canonical(record: dict) -> bytes:
    return json.dumps(record, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def _service() -> BlobServiceClient:
    return BlobServiceClient(settings().audit_blob_endpoint, credential=credential())


def sha256_of(uri: str) -> str | None:
    """Recompute the SHA-256 of an evidence blob (the stored metadata is not trusted). None if it is missing."""
    from azure.core.exceptions import ResourceNotFoundError
    from azure.storage.blob import BlobClient

    # Only the audit archive is trusted; a message must not be able to point the hash check anywhere else.
    if not uri or not uri.startswith(settings().audit_blob_endpoint.rstrip("/") + "/"):
        return None
    try:
        blob = BlobClient.from_blob_url(uri, credential=credential())
        return hashlib.sha256(blob.download_blob().readall()).hexdigest()
    except (ResourceNotFoundError, ValueError):
        return None


def exists(container: str, path: str) -> dict | None:
    """Return {uri, sha256} for an evidence record already written (idempotent redelivery)."""
    blob = _service().get_blob_client(container, path)
    if not blob.exists():
        return None
    return {"uri": blob.url, "sha256": hashlib.sha256(blob.download_blob().readall()).hexdigest()}


def write(container: str, path: str, record: dict) -> dict:
    """Upload without overwrite; returns the blob URI and SHA-256 so the ledger can bind to the exact evidence."""
    body = canonical(record)
    digest = hashlib.sha256(body).hexdigest()
    blob = _service().get_blob_client(container, path)
    blob.upload_blob(
        body,
        overwrite=False,
        content_settings=ContentSettings(content_type="application/json"),
        metadata={"sha256": digest},
    )
    return {"uri": blob.url, "sha256": digest}


def write_once(container: str, path: str, record: dict) -> dict:
    """Idempotent write for at-least-once consumers: reuse the record if a previous delivery already wrote it."""
    from azure.core.exceptions import ResourceExistsError

    existing = exists(container, path)
    if existing:
        return existing
    try:
        return write(container, path, record)
    except ResourceExistsError:
        return exists(container, path)
