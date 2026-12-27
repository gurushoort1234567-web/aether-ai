"""Neon OAuth access-token verification for the AETHER MCP resource server.

This module deliberately validates tokens only. It never trusts client-supplied
profile identifiers and never auto-links an OAuth subject to an AETHER profile.
"""
from __future__ import annotations

import json
import os
import threading
import time
from urllib.request import Request, urlopen

import jwt


DEFAULT_ISSUER = (
    "https://ep-old-mountain-bsa925f4.neonauth.c-7.ap-southeast-1.aws.neon.tech/neondb/auth"
)
DEFAULT_JWKS_URL = DEFAULT_ISSUER + "/.well-known/jwks.json"
DEFAULT_AUDIENCE = "https://aether-ai-staging.onrender.com/mcp"


class OAuthVerificationError(Exception):
    """Raised when a bearer token cannot be safely validated."""


class JWKSCache:
    """Small bounded cache; refreshes on expiry or an unknown key id."""

    def __init__(self, ttl_seconds: int = 300, timeout_seconds: int = 5):
        self.ttl_seconds = max(30, min(int(ttl_seconds), 3600))
        self.timeout_seconds = max(1, min(int(timeout_seconds), 15))
        self._lock = threading.Lock()
        self._keys: dict[str, dict] = {}
        self._expires_at = 0.0

    def _download(self, url: str) -> dict[str, dict]:
        request = Request(url, headers={"Accept": "application/json"})
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read(65536).decode("utf-8"))
        except Exception as exc:
            raise OAuthVerificationError("Unable to retrieve signing keys.") from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("keys"), list):
            raise OAuthVerificationError("Signing-key document is invalid.")

        keys = {}
        for item in payload["keys"]:
            if not isinstance(item, dict):
                continue
            kid = item.get("kid")
            if (
                isinstance(kid, str)
                and kid
                and item.get("kty") == "OKP"
                and item.get("crv") == "Ed25519"
                and item.get("alg") == "EdDSA"
                and isinstance(item.get("x"), str)
            ):
                keys[kid] = item
        if not keys:
            raise OAuthVerificationError("No supported Ed25519 signing keys found.")
        return keys

    def get_key(self, url: str, kid: str) -> dict:
        now = time.monotonic()
        with self._lock:
            if now >= self._expires_at or kid not in self._keys:
                fresh = self._download(url)
                self._keys = fresh
                self._expires_at = now + self.ttl_seconds
            item = self._keys.get(kid)
            if item is None:
                raise OAuthVerificationError("Token signing key was not found.")
            return item


def oauth_settings() -> dict[str, str]:
    return {
        "issuer": os.environ.get("AETHER_OAUTH_ISSUER", DEFAULT_ISSUER).rstrip("/"),
        "jwks_url": os.environ.get("AETHER_OAUTH_JWKS_URL", DEFAULT_JWKS_URL),
        "audience": os.environ.get("AETHER_OAUTH_AUDIENCE", DEFAULT_AUDIENCE).rstrip("/"),
    }


def verify_access_token(
    token: str,
    settings: dict[str, str] | None = None,
    cache: JWKSCache | None = None,
) -> dict:
    """Verify signature and mandatory OIDC/OAuth claims; fail closed."""
    if not isinstance(token, str) or not token or len(token) > 16384:
        raise OAuthVerificationError("Bearer token is missing or malformed.")

    config = settings or oauth_settings()
    key_cache = cache or _DEFAULT_CACHE
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise OAuthVerificationError("Bearer token header is invalid.") from exc

    if header.get("alg") != "EdDSA":
        raise OAuthVerificationError("Unsupported token signing algorithm.")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise OAuthVerificationError("Token key identifier is missing.")

    jwk = key_cache.get_key(config["jwks_url"], kid)
    try:
        signing_key = jwt.PyJWK.from_dict(jwk, algorithm="EdDSA").key
        claims = jwt.decode(
            token,
            signing_key,
            algorithms=["EdDSA"],
            issuer=config["issuer"],
            audience=config["audience"],
            options={
                "require": ["exp", "iat", "iss", "aud", "sub"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_iss": True,
                "verify_aud": True,
            },
            leeway=30,
        )
    except jwt.PyJWTError as exc:
        raise OAuthVerificationError("Bearer token claims or signature are invalid.") from exc

    # PyJWT accepts an audience list containing the requested value. AETHER
    # requires the resource to be the sole audience to avoid token confusion.
    audience = claims.get("aud")
    if audience not in (config["audience"], [config["audience"]]):
        raise OAuthVerificationError("Token audience is not the exact MCP resource.")

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 255:
        raise OAuthVerificationError("Token subject is invalid.")
    return claims


def protected_resource_metadata(
    resource: str | None = None,
    issuer: str | None = None,
) -> dict:
    config = oauth_settings()
    selected_resource = (resource or config["audience"]).rstrip("/")
    selected_issuer = (issuer or config["issuer"]).rstrip("/")
    return {
        "resource": selected_resource,
        "authorization_servers": [selected_issuer],
        "bearer_methods_supported": ["header"],
        "scopes_supported": ["openid", "profile", "email", "offline_access"],
    }


_DEFAULT_CACHE = JWKSCache()
