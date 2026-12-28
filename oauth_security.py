"""Neon OAuth access-token verification for the AETHER MCP resource server.

This module deliberately validates tokens only. It never trusts client-supplied
profile identifiers and never auto-links an OAuth subject to an AETHER profile.
"""
from __future__ import annotations

import json
import logging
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


logger = logging.getLogger("aether.oauth")


class OAuthVerificationError(Exception):
    """Raised when a bearer token cannot be safely validated."""

    def __init__(self, message: str, reason_code: str = "verification_failed"):
        super().__init__(message)
        self.reason_code = reason_code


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
            raise OAuthVerificationError("Unable to retrieve signing keys.", "jwks_fetch_failed") from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("keys"), list):
            raise OAuthVerificationError("Signing-key document is invalid.", "jwks_document_invalid")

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
            raise OAuthVerificationError("No supported Ed25519 signing keys found.", "jwks_no_supported_keys")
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
                raise OAuthVerificationError("Token signing key was not found.", "jwks_kid_not_found")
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
        raise OAuthVerificationError("Bearer token is missing or malformed.", "token_missing_or_malformed")

    config = settings or oauth_settings()
    key_cache = cache or _DEFAULT_CACHE
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise OAuthVerificationError("Bearer token header is invalid.", "jwt_header_invalid") from exc

    if header.get("alg") != "EdDSA":
        raise OAuthVerificationError("Unsupported token signing algorithm.", "jwt_algorithm_unsupported")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise OAuthVerificationError("Token key identifier is missing.", "jwt_kid_missing")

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
    except jwt.ExpiredSignatureError as exc:
        raise OAuthVerificationError("Bearer token has expired.", "jwt_expired") from exc
    except jwt.ImmatureSignatureError as exc:
        raise OAuthVerificationError("Bearer token is not yet valid.", "jwt_not_yet_valid") from exc
    except jwt.InvalidIssuerError as exc:
        raise OAuthVerificationError("Bearer token issuer is invalid.", "jwt_issuer_mismatch") from exc
    except jwt.InvalidAudienceError as exc:
        raise OAuthVerificationError("Bearer token audience is invalid.", "jwt_audience_mismatch") from exc
    except jwt.InvalidSignatureError as exc:
        raise OAuthVerificationError("Bearer token signature is invalid.", "jwt_signature_invalid") from exc
    except jwt.PyJWTError as exc:
        raise OAuthVerificationError("Bearer token claims or signature are invalid.", "jwt_claims_invalid") from exc
    except (TypeError, ValueError) as exc:
        raise OAuthVerificationError("Bearer token signing key is invalid.", "jwks_signing_key_invalid") from exc

    # Neon may issue an access token for both the AETHER MCP resource and
    # its own OIDC userinfo endpoint. Accept only that known pair; never allow
    # arbitrary additional audiences. PyJWT above independently requires the
    # configured AETHER resource audience to be present.
    audience = claims.get("aud")
    expected_resource = config["audience"]
    expected_userinfo = config["issuer"].rstrip("/") + "/oauth2/userinfo"
    if isinstance(audience, str):
        valid_audience = audience == expected_resource
    elif isinstance(audience, list):
        valid_audience = (
            all(isinstance(item, str) and item for item in audience)
            and len(audience) in (1, 2)
            and len(set(audience)) == len(audience)
            and expected_resource in audience
            and all(item in (expected_resource, expected_userinfo) for item in audience)
        )
    else:
        valid_audience = False

    if not valid_audience:
        # Diagnostic only: log bounded audience values, never the JWT,
        # subject, or any other token claims.
        if isinstance(audience, str):
            diagnostic_audience = audience[:512].replace("\\r", " ").replace("\\n", " ")
        elif isinstance(audience, list):
            diagnostic_audience = [
                item[:512].replace("\\r", " ").replace("\\n", " ")
                for item in audience
                if isinstance(item, str)
            ][:8]
        else:
            diagnostic_audience = "<non-string>"
        logger.warning(
            "oauth_audience_diagnostic expected=%s actual_type=%s actual=%s",
            expected_resource,
            type(audience).__name__,
            diagnostic_audience,
        )
        raise OAuthVerificationError("Token audience is not an allowed MCP resource audience.", "jwt_audience_not_exact")

    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 255:
        raise OAuthVerificationError("Token subject is invalid.", "jwt_subject_invalid")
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
