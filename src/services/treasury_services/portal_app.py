"""Treasurer portal host: serves the static single-page app and its public sign-in configuration (ADR 0007).

The portal is presentation only. The browser signs in with MSAL (redirect flow) and calls the Control API through
the agent APIM gateway with the user's own token, so every action is authorised and audited against a person.
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import telemetry
from .config import PACKAGE_ROOT, settings

telemetry.configure("treasury-portal")
app = FastAPI(title="Treasurer portal", docs_url=None, redoc_url=None, openapi_url=None)
STATIC = PACKAGE_ROOT / "portal"


def portal_config() -> dict:
    cfg = settings()
    report_id = os.getenv("POWERBI_REPORT_ID", "")
    return {
        "environment": os.getenv("ENVIRONMENT_LABEL", "PoV"),
        "tenantId": cfg.tenant_id,
        "clientId": os.getenv("SPA_CLIENT_ID", ""),
        "redirectUri": os.getenv("PORTAL_REDIRECT_URI", ""),
        "apiScope": f"api://{cfg.api_client_id}/access_as_user",
        "apiBase": os.getenv("API_BASE_URL", "").rstrip("/"),
        "powerBiReportUrl": (
            f"https://app.powerbi.com/reportEmbed?reportId={report_id}&autoAuth=true&ctid={cfg.tenant_id}"
            if report_id else ""
        ),
    }


def content_security_policy() -> str:
    api = urlparse(os.getenv("API_BASE_URL", ""))
    api_origin = f"{api.scheme}://{api.netloc}" if api.netloc else ""
    return "; ".join([
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' data:",
        f"connect-src 'self' https://login.microsoftonline.com {api_origin}".strip(),
        "frame-src https://app.powerbi.com https://login.microsoftonline.com",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'self' https://login.microsoftonline.com",
    ])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = content_security_policy()
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "treasury-portal"}


@app.get("/config.json")
def config_json() -> JSONResponse:
    return JSONResponse(portal_config())


app.mount("/", StaticFiles(directory=STATIC, html=True), name="portal")
