"""Entra ID bearer-token validation and caller context.

APIM validates the token at the edge; every service validates it again (defence in depth), so a request that
bypasses the gateway inside the network is still rejected.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, Request

from .config import settings

VIEWER = "Treasury.Viewer"
APPROVER = "Treasury.Approver"
AGENT = "Treasury.Agent"


@dataclass(frozen=True)
class Caller:
    object_id: str
    app_id: str
    roles: frozenset[str]
    display_name: str
    is_application: bool

    @property
    def pseudonym(self) -> str:
        """Stable pseudonym (GDPR minimisation): ledger and evidence never store names or UPNs."""
        prefix = "SVC" if self.is_application else "USR"
        return f"{prefix}-{hashlib.sha256(self.object_id.encode()).hexdigest()[:10].upper()}"

    def has_any(self, *roles: str) -> bool:
        return bool(self.roles.intersection(roles))


@lru_cache(maxsize=4)
def _jwks_client(tenant_id: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys", cache_keys=True)


def decode_token(token: str, tenant_id: str, audience: str) -> dict:
    signing_key = _jwks_client(tenant_id).get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        audience=[audience, f"api://{audience}"],
        issuer=[f"https://login.microsoftonline.com/{tenant_id}/v2.0", f"https://sts.windows.net/{tenant_id}/"],
        options={"require": ["exp", "iat", "aud", "iss"]},
    )


def caller_from_claims(claims: dict) -> Caller:
    app_id = claims.get("azp") or claims.get("appid") or ""
    return Caller(
        object_id=claims.get("oid", ""),
        app_id=app_id,
        roles=frozenset(claims.get("roles", [])),
        display_name=claims.get("name", ""),
        is_application=claims.get("idtyp") == "app" or "scp" not in claims,
    )


def authenticate(request: Request) -> Caller:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Bearer token required")
    cfg = settings()
    try:
        claims = decode_token(header[7:], cfg.tenant_id, cfg.api_client_id)
    except jwt.PyJWTError as error:
        raise HTTPException(status_code=401, detail=f"Invalid token: {error.__class__.__name__}") from error
    return caller_from_claims(claims)


def require_roles(*roles: str):
    def dependency(caller: Caller = Depends(authenticate)) -> Caller:
        if not caller.has_any(*roles):
            raise HTTPException(status_code=403, detail=f"Requires one of: {', '.join(roles)}")
        return caller

    return dependency
