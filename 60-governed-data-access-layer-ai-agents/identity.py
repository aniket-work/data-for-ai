"""identity.py: short-lived, signed identity tokens (JWT, HS256) that carry the CALLER's identity to the gateway.

The user signs in to an identity provider; the provider issues a token; the agent forwards that token with every
request. The agent never gets a database password and never chooses its own permissions.
Standard library only (hmac + hashlib), so every check is visible in a few lines.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

import config

ISSUER = "bcc-identity"
AUDIENCE = "governed-data-gateway"
TTL_SECONDS = 300            # five minutes
MAX_LIFETIME = 900           # tokens living longer than 15 minutes are refused
CLOCK_SKEW = 30
REQUIRED = ("iss", "aud", "sub", "role", "region", "department", "clearance", "agent_id", "purpose", "iat", "exp")
AGENT_ID = "agent.credit-copilot-01"

# Three people at Brampton Commercial Credit who use the same AI agent (fictional).
PERSONAS = {
    "analyst": dict(label="Regional Analyst (us-east)", sub="u-1042", role="regional_analyst", region="us-east",
                    department="credit_risk", clearance="standard", purpose="portfolio_review"),
    "manager": dict(label="Regional Manager (eu-west)", sub="u-2210", role="regional_manager", region="eu-west",
                    department="lending_ops", clearance="confidential", purpose="portfolio_review"),
    "auditor": dict(label="Compliance Auditor (all regions)", sub="u-3307", role="compliance_auditor", region="*",
                    department="compliance", clearance="audit_all", purpose="compliance_audit"),
}


class TokenError(Exception):
    """Raised when a token must not be trusted."""


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64u(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(claims: dict, key: bytes | None = None, header: dict | None = None) -> str:
    """Encode and sign claims as a compact JWT (header.payload.signature)."""
    key = key if key is not None else config.key("idp_hmac")
    h = _b64u(json.dumps(header or {"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    p = _b64u(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode())
    sig = hmac.new(key, f"{h}.{p}".encode(), hashlib.sha256).digest()
    return f"{h}.{p}.{_b64u(sig)}"


def issue_token(persona: str, ttl: int = TTL_SECONDS, now: float | None = None, **overrides) -> str:
    """What the identity provider does after the user signs in: a signed, short-lived token for this person + agent."""
    now = int(now if now is not None else time.time())
    p = {k: v for k, v in PERSONAS[persona].items() if k != "label"}
    claims = dict(iss=ISSUER, aud=AUDIENCE, agent_id=AGENT_ID, iat=now, exp=now + ttl, **p)
    claims.update(overrides)
    return sign(claims)


def decode_unverified(token: str) -> dict:
    """For display only. Never trust this."""
    try:
        return json.loads(_unb64u(token.split(".")[1]))
    except Exception:
        return {}


def verify_token(token: str, now: float | None = None) -> dict:
    """Verify signature, algorithm, issuer, audience, lifetime and required claims. Returns trusted claims."""
    now = now if now is not None else time.time()
    parts = token.split(".") if isinstance(token, str) else []
    if len(parts) != 3:
        raise TokenError("malformed token")
    try:
        header = json.loads(_unb64u(parts[0]))
        claims = json.loads(_unb64u(parts[1]))
        sig = _unb64u(parts[2])
    except Exception:
        raise TokenError("malformed token")
    if header.get("alg") != "HS256":                      # refuses alg=none and algorithm confusion
        raise TokenError(f"algorithm {header.get('alg')!r} not allowed")
    good = hmac.new(config.key("idp_hmac"), f"{parts[0]}.{parts[1]}".encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(sig, good):
        raise TokenError("bad signature (forged or tampered token)")
    missing = [k for k in REQUIRED if k not in claims]
    if missing:
        raise TokenError(f"missing claims: {', '.join(missing)}")
    if claims["iss"] != ISSUER or claims["aud"] != AUDIENCE:
        raise TokenError("wrong issuer or audience")
    if claims["exp"] <= now:
        raise TokenError("token expired")
    if claims["iat"] > now + CLOCK_SKEW:
        raise TokenError("token issued in the future")
    if claims["exp"] - claims["iat"] > MAX_LIFETIME:
        raise TokenError("token lifetime too long (must be short-lived)")
    return claims
