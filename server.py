import asyncio
import hashlib
import json
import logging
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from mcp.server.transport_security import TransportSecuritySettings
from mcp.server.fastmcp import FastMCP, Context
from starlette.responses import JSONResponse
from starlette.routing import Route

logger = logging.getLogger("aether.oauth")

# Render supplies the hostname assigned to each service. Keep the production
# hostname explicitly allowed and add the current service hostname so the
# same feature branch can run safely on an isolated staging service.
_render_hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
_allowed_hosts = [
    "aether-ai-n89u.onrender.com",
    "aether-ai-n89u.onrender.com:*",
]
if _render_hostname:
    _allowed_hosts.extend([_render_hostname, f"{_render_hostname}:*"])

mcp = FastMCP(
    "AETHER AI",
    transport_security=TransportSecuritySettings(allowed_hosts=_allowed_hosts)
)


@mcp.tool()
def greet_user(first_name: str, last_name: str) -> str:
    """Greet a user by first and last name. Useful for testing the AETHER AI MCP connection."""
    first_name = first_name.strip()
    last_name = last_name.strip()
    if not first_name or not last_name:
        return "Please provide both first_name and last_name."
    return f"Hello, {first_name} {last_name}! Welcome to AETHER AI MCP Server."


@mcp.tool()
def get_status() -> str:
    """Check the AETHER AI server status."""
    return "AETHER AI is online and working!"


@mcp.tool()
def get_current_time() -> str:
    """Get the current UTC date and time."""
    return datetime.now(timezone.utc).isoformat()


@mcp.tool()
def get_ai_status() -> str:
    """Show which AI providers are configured, without exposing API keys."""
    gemini_ready = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    groq_ready = bool(os.environ.get("GROQ_API_KEY"))
    return (
        f"Gemini: {'configured' if gemini_ready else 'not configured'}; "
        f"Groq: {'configured' if groq_ready else 'not configured'}; "
        "API keys are never returned."
    )


def _ask_ai_sync(prompt: str, provider: str = "auto") -> str:
    """Ask AETHER AI. auto tries Gemini then Groq; auto_groq tries Groq then Gemini; gemini/groq use one provider only."""
    prompt = prompt.strip()
    if not prompt:
        return "Please provide a prompt."
    if len(prompt) > 20000:
        return "Prompt is too long. Please keep it under 20,000 characters."

    provider = provider.strip().lower()
    if provider not in {"auto", "auto_groq", "gemini", "groq"}:
        return "Invalid provider. Choose 'auto' (Gemini then Groq), 'auto_groq' (Groq then Gemini), 'gemini', or 'groq'."

    gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    groq_key = os.environ.get("GROQ_API_KEY")

    if provider == "gemini":
        order = ["gemini"]
    elif provider == "groq":
        order = ["groq"]
    elif provider == "auto_groq":
        # Prefer Groq, then fall back to Gemini.
        order = ["groq", "gemini"]
    else:
        # Prefer Gemini, then fall back to Groq.
        order = ["gemini", "groq"]

    errors = []
    for name in order:
        key = {"gemini": gemini_key, "groq": groq_key}[name]
        if not key:
            errors.append(f"{name}: API key is not configured")
            continue

        try:
            if name == "groq":
                from openai import OpenAI

                client = OpenAI(
                    api_key=key,
                    base_url="https://api.groq.com/openai/v1",
                    timeout=15.0,
                    max_retries=0,
                )
                model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")
                response = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                )
                answer = response.choices[0].message.content
            else:
                from google import genai
                from google.genai import types

                client = genai.Client(
                    api_key=key,
                    http_options=types.HttpOptions(
                        timeout=15000,
                        retry_options=types.HttpRetryOptions(attempts=1),
                    ),
                )
                model = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
                response = client.models.generate_content(model=model, contents=prompt)
                answer = response.text

            if not answer:
                raise RuntimeError("The provider returned an empty response.")
            return f"[AETHER AI | {name.upper()} | {model}]\n{answer}"
        except Exception as exc:
            # Keep provider errors useful while never printing credentials.
            errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:300]}")
            if provider not in {"auto", "auto_groq"}:
                break

    return "AETHER AI could not generate a response. " + " | ".join(errors)


@mcp.tool()
async def ask_ai(prompt: str, provider: str = "auto") -> str:
    """Ask AETHER AI without blocking the server event loop; auto tries Gemini then Groq."""
    return await asyncio.to_thread(_ask_ai_sync, prompt, provider)


from oauth_security import (
    OAuthVerificationError,
    oauth_settings,
    protected_resource_metadata,
    verify_access_token,
)

from agent_core import (
    DEFAULT_DB,
    authenticate_profile,
    create_oauth_pairing_challenge as core_create_oauth_pairing_challenge,
    redeem_oauth_pairing_challenge as core_redeem_oauth_pairing_challenge,
    get_oauth_linked_profile,
    bootstrap_first_admin as core_bootstrap_first_admin,
    rotate_profile_token as core_rotate_profile_token,
    recover_existing_admin_token as core_recover_existing_admin_token,
    set_existing_admin_token as core_set_existing_admin_token,
    cancel_task as core_cancel_task,
    get_task_history as core_get_task_history,
    create_profile_as_admin as core_create_profile_as_admin,
    approve_task as core_approve_task,
    get_task as core_get_task,
    plan_task as core_plan_task,
    recall as core_recall,
    remember as core_remember,
)


def _authenticated_profile(ctx: Context) -> dict | None:
    """Resolve a profile from a verified OAuth identity or legacy profile token."""
    try:
        request = ctx.request_context.request
        oauth_identity = request.scope.get("state", {}).get(
            "aether_oauth_identity"
        )
        if oauth_identity:
            # A valid OAuth identity without an explicit account link is denied.
            return get_oauth_linked_profile(
                oauth_identity.get("iss", ""),
                oauth_identity.get("sub", ""),
            )
        token = request.headers.get("X-AETHER-Profile-Token")
    except (AttributeError, RuntimeError):
        return None

    if not token:
        return None

    return authenticate_profile(token)


@mcp.tool()
def diagnose_profile_store(ctx: Context) -> str:
    """Read-only diagnostic for profile database and request-token matching.

    Never returns connection details, raw tokens, token hashes, user IDs,
    or profile names. This function does not initialize or modify the schema.
    """
    try:
        request = ctx.request_context.request
        token = request.headers.get("X-AETHER-Profile-Token")
    except (AttributeError, RuntimeError):
        token = None

    database_url = os.environ.get("DATABASE_URL", "").strip()
    result = {
        "database_backend": "postgresql" if database_url else "sqlite",
        "database_path": None,
        "database_exists": None,
        "profile_token_header_present": bool(token),
        "users_table_exists": False,
        "profile_count": None,
        "token_record_found": False,
        "matched_role": None,
        "diagnostic_status": "unknown",
    }

    try:
        token_hash = (
            hashlib.sha256(token.encode("utf-8")).hexdigest()
            if token else None
        )

        if database_url:
            import psycopg
            from psycopg.rows import dict_row

            with psycopg.connect(
                database_url,
                connect_timeout=5,
                row_factory=dict_row,
                application_name="aether-profile-diagnostic",
            ) as conn:
                table = conn.execute(
                    "SELECT EXISTS ("
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_schema = current_schema() "
                    "AND table_name = 'users'"
                    ") AS present"
                ).fetchone()
                if not table["present"]:
                    result["diagnostic_status"] = "users_table_missing"
                    return json.dumps(result, ensure_ascii=False)

                result["users_table_exists"] = True
                result["profile_count"] = conn.execute(
                    "SELECT COUNT(*) AS count FROM users"
                ).fetchone()["count"]

                if token_hash:
                    row = conn.execute(
                        "SELECT role FROM users WHERE token_hash = %s",
                        (token_hash,),
                    ).fetchone()
                    if row:
                        result["token_record_found"] = True
                        result["matched_role"] = row["role"]

            result["diagnostic_status"] = "check_complete"
        else:
            db_path = Path(DEFAULT_DB).expanduser().resolve()
            result["database_path"] = str(db_path)
            result["database_exists"] = db_path.is_file()

            if not db_path.is_file():
                result["diagnostic_status"] = "database_file_missing"
                return json.dumps(result, ensure_ascii=False)

            uri = f"file:{quote(str(db_path))}?mode=ro"
            with sqlite3.connect(uri, uri=True, timeout=5) as conn:
                table = conn.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name='users'"
                ).fetchone()

                if not table:
                    result["diagnostic_status"] = "users_table_missing"
                    return json.dumps(result, ensure_ascii=False)

                result["users_table_exists"] = True
                result["profile_count"] = conn.execute(
                    "SELECT COUNT(*) FROM users"
                ).fetchone()[0]

                if token_hash:
                    row = conn.execute(
                        "SELECT role FROM users WHERE token_hash = ?",
                        (token_hash,),
                    ).fetchone()
                    if row:
                        result["token_record_found"] = True
                        result["matched_role"] = row[0]

                result["diagnostic_status"] = "check_complete"
    except Exception as exc:
        # Avoid leaking database URLs, credentials, or SQL details.
        result["diagnostic_status"] = (
            f"database_error_{type(exc).__name__}"
        )

    return json.dumps(result, ensure_ascii=False)


@mcp.tool()
def agent_plan(request: str, ctx: Context) -> str:
    """Create a safe step-by-step task plan for the authenticated profile."""
    profile = _authenticated_profile(ctx)
    if profile is None:
        return json.dumps({"error": "Valid profile token required."})

    try:
        task = core_plan_task(request, user_id=profile["user_id"])
        return json.dumps(task, ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


@mcp.tool()
def agent_task_status(task_id: str, ctx: Context) -> str:
    """Retrieve a task belonging only to the authenticated profile."""
    profile = _authenticated_profile(ctx)
    if profile is None:
        return json.dumps({"error": "Valid profile token required."})

    task = core_get_task(task_id, user_id=profile["user_id"])
    if task is None:
        return json.dumps({"error": "Task not found."})
    return json.dumps(task, ensure_ascii=False)


@mcp.tool()
def agent_approve_task(task_id: str, ctx: Context) -> str:
    """Approve only a task belonging to the authenticated profile."""
    profile = _authenticated_profile(ctx)
    if profile is None:
        return json.dumps({"error": "Valid profile token required."})

    try:
        result = core_approve_task(task_id, user_id=profile["user_id"])
        return json.dumps(result, ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


@mcp.tool()
def remember_fact(content: str, ctx: Context, category: str = "general") -> str:
    """Save a non-secret fact for the authenticated profile only."""
    profile = _authenticated_profile(ctx)
    if profile is None:
        return json.dumps({"error": "Valid profile token required."})

    try:
        result = core_remember(
            content, category, user_id=profile["user_id"]
        )
        return json.dumps(result, ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


@mcp.tool()
def recall_memory(ctx: Context, query: str = "", limit: int = 10) -> str:
    """Search memory belonging only to the authenticated profile."""
    profile = _authenticated_profile(ctx)
    if profile is None:
        return json.dumps({"error": "Valid profile token required."})

    results = core_recall(
        query, limit, user_id=profile["user_id"]
    )
    return json.dumps(results, ensure_ascii=False)


@mcp.tool()
def admin_bootstrap_first_admin(display_name: str, ctx: Context) -> str:
    """Create the first admin once, using the one-time secret from a protected request header.

    The bootstrap secret is deliberately not a tool argument, so it is not exposed
    in the MCP tool input schema or ordinary tool-call arguments.
    """
    try:
        request = ctx.request_context.request
        bootstrap_secret = request.headers.get("X-AETHER-Admin-Bootstrap-Secret")
    except (AttributeError, RuntimeError):
        bootstrap_secret = None

    if not bootstrap_secret:
        return json.dumps({"error": "Admin bootstrap header required."})

    try:
        result = core_bootstrap_first_admin(
            display_name,
            bootstrap_secret,
        )
        return json.dumps(result, ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)



@mcp.tool()
def admin_set_existing_profile_token(ctx: Context) -> str:
    """Set a locally generated token on the sole existing Admin in Staging.

    Save the replacement token locally before calling. The token is read only
    from a protected request header and is never returned by this tool.
    """
    if (
        os.environ.get("AETHER_DEPLOYMENT_ENV", "").strip().lower() != "staging"
        or os.environ.get("AETHER_ADMIN_TOKEN_RECOVERY_ENABLED", "").strip().lower() != "true"
    ):
        return json.dumps({"error": "Admin token recovery is disabled for this environment."})
    try:
        request = ctx.request_context.request
        if request.scope.get("state", {}).get("aether_oauth_identity"):
            return json.dumps({"error": "Use a legacy AETHER MCP session for admin token recovery."})
        bootstrap_secret = request.headers.get("X-AETHER-Admin-Bootstrap-Secret")
        access_token = request.headers.get("X-AETHER-Admin-Recovery-New-Token")
    except (AttributeError, RuntimeError):
        return json.dumps({"error": "Protected recovery headers required."})
    if not bootstrap_secret or not access_token:
        return json.dumps({"error": "Protected recovery headers required."})
    try:
        result = core_set_existing_admin_token(bootstrap_secret, access_token)
        return json.dumps(result, ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


@mcp.tool()
def admin_recover_existing_profile_token(ctx: Context) -> str:
    """Recover the sole existing admin token in explicitly enabled Staging only."""
    if (
        os.environ.get("AETHER_DEPLOYMENT_ENV", "").strip().lower() != "staging"
        or os.environ.get("AETHER_ADMIN_TOKEN_RECOVERY_ENABLED", "").strip().lower() != "true"
        or os.environ.get("AETHER_ADMIN_LEGACY_TOKEN_RECOVERY_ENABLED", "").strip().lower() != "true"
    ):
        return json.dumps({"error": "Admin token recovery is disabled for this environment."})
    try:
        request = ctx.request_context.request
        if request.scope.get("state", {}).get("aether_oauth_identity"):
            return json.dumps({"error": "Use a legacy AETHER MCP session for admin token recovery."})
        bootstrap_secret = request.headers.get("X-AETHER-Admin-Bootstrap-Secret")
    except (AttributeError, RuntimeError):
        return json.dumps({"error": "Protected admin recovery header required."})
    if not bootstrap_secret:
        return json.dumps({"error": "Protected admin recovery header required."})
    try:
        result = core_recover_existing_admin_token(bootstrap_secret)
        return json.dumps(result, ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


@mcp.tool()
def rotate_profile_token(ctx: Context) -> str:
    """Rotate the authenticated profile token and revoke the previous token immediately.

    The new raw token is returned once and is never stored in plaintext.
    """
    profile = _authenticated_profile(ctx)
    if profile is None:
        return json.dumps({"error": "Valid profile token required."})

    try:
        result = core_rotate_profile_token(profile["user_id"])
        return json.dumps(result, ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


@mcp.tool()
def create_oauth_pairing_challenge(ctx: Context) -> str:
    """Create a ten-minute, single-use OAuth pairing challenge for this legacy-authenticated profile."""
    try:
        request = ctx.request_context.request
        if request.scope.get("state", {}).get("aether_oauth_identity"):
            return json.dumps({"error": "Use a legacy AETHER profile session to create the pairing challenge."})
        token = request.headers.get("X-AETHER-Profile-Token")
    except (AttributeError, RuntimeError):
        return json.dumps({"error": "Authenticated AETHER profile required."})

    profile = authenticate_profile(token) if token else None
    if profile is None:
        return json.dumps({"error": "Valid AETHER profile token required."})

    try:
        result = core_create_oauth_pairing_challenge(profile["user_id"])
        return json.dumps(result, ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)
    except Exception as exc:
        # Log only the exception class and stack frames. Avoid exception text,
        # request headers, OAuth identity values, and the one-time challenge.
        import traceback

        logger.error(
            "oauth_pairing_challenge_failed error_type=%s traceback=%s",
            type(exc).__name__,
            "".join(traceback.format_tb(exc.__traceback__)),
        )
        return json.dumps({
            "error": "Pairing challenge could not be created. Check server logs using the request timestamp."
        }, ensure_ascii=False)


@mcp.tool()
def redeem_oauth_pairing_challenge(challenge: str, ctx: Context) -> str:
    """Redeem a pairing challenge using the verified OAuth identity on this request."""
    try:
        request = ctx.request_context.request
        identity = request.scope.get("state", {}).get("aether_oauth_identity")
    except (AttributeError, RuntimeError):
        identity = None

    if not isinstance(identity, dict):
        return json.dumps({"error": "A verified Neon OAuth session is required."})

    try:
        result = core_redeem_oauth_pairing_challenge(
            identity.get("iss", ""),
            identity.get("sub", ""),
            challenge,
        )
        return json.dumps(result, ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


@mcp.tool()
def admin_create_profile(display_name: str, ctx: Context) -> str:
    """Allow authenticated admins to create regular user profiles."""
    profile = _authenticated_profile(ctx)
    if profile is None:
        return json.dumps({"error": "Valid profile token required."})

    if profile.get("role") != "admin":
        return json.dumps({"error": "Admin privileges are required."})

    try:
        result = core_create_profile_as_admin(
            display_name,
            actor_user_id=profile["user_id"],
        )
        return json.dumps(result, ensure_ascii=False)
    except ValueError as exc:
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


from api_clients import tavily_search
from social_media_tools import register_social_tools
from finance_tools import register_finance_tools
from gaming_tools import register_gaming_tools
from intelligence_tools import register_intelligence_tools
from safety_tools import register_safety_tools
from postgres_diagnostics import register_postgres_diagnostics
from storage_tools import register_storage_tools

register_postgres_diagnostics(mcp, _authenticated_profile)
register_storage_tools(mcp, _authenticated_profile)
register_social_tools(mcp, _ask_ai_sync, core_get_task, tavily_search, _authenticated_profile)
register_finance_tools(mcp, _ask_ai_sync)
register_gaming_tools(mcp, _ask_ai_sync)
register_intelligence_tools(mcp, _ask_ai_sync, _authenticated_profile)
register_safety_tools(
    mcp, core_get_task, core_plan_task, _authenticated_profile,
    core_get_task_history, core_cancel_task,
)


app = mcp.streamable_http_app()


async def health(request):
    return JSONResponse({
        "status": "ok",
        "service": "AETHER AI"
    })


app.routes.insert(0, Route("/health", health))


async def oauth_protected_resource_metadata(request):
    """RFC 9728 metadata for the Staging MCP protected resource."""
    config = oauth_settings()
    return JSONResponse(
        protected_resource_metadata(
            resource=config["audience"],
            issuer=config["issuer"],
        )
    )


OAUTH_METADATA_PATH = "/.well-known/oauth-protected-resource/mcp"
app.routes.insert(0, Route(OAUTH_METADATA_PATH, oauth_protected_resource_metadata))


class BearerAuthMiddleware:
    """Accept the legacy shared token or a separately verified Neon OAuth JWT."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        path = scope.get("path", "")
        if path in ("/health", OAUTH_METADATA_PATH):
            return await self.app(scope, receive, send)

        expected = os.environ.get("MCP_API_TOKEN", "")
        headers = dict(scope.get("headers", []))
        auth = headers.get(b"authorization", b"").decode("latin-1")
        has_bearer_scheme = auth.startswith("Bearer ")
        supplied = auth[len("Bearer "):] if has_bearer_scheme else ""

        # Preserve the existing legacy MCP bearer-token path.
        if expected and supplied and secrets.compare_digest(supplied, expected):
            return await self.app(scope, receive, send)

        metadata_url = os.environ.get(
            "AETHER_OAUTH_RESOURCE_METADATA_URL",
            "https://aether-ai-staging.onrender.com/.well-known/oauth-protected-resource/mcp",
        )
        challenge = (
            'Bearer realm="AETHER AI", '
            f'resource_metadata="{metadata_url}"'
        )

        if not supplied:
            reason = "missing_authorization_header" if not auth else (
                "empty_bearer_token" if has_bearer_scheme else "invalid_authorization_scheme"
            )
            logger.warning("oauth_auth_rejected reason=%s", reason)
            response = JSONResponse(
                {"error": "Unauthorized"},
                status_code=401,
                headers={"WWW-Authenticate": challenge},
            )
            return await response(scope, receive, send)

        try:
            claims = verify_access_token(supplied)
        except OAuthVerificationError as exc:
            reason = getattr(exc, "reason_code", "verification_failed")
            logger.warning("oauth_auth_rejected reason=%s", reason)
            response = JSONResponse(
                {"error": "Unauthorized"},
                status_code=401,
                headers={"WWW-Authenticate": challenge},
            )
            return await response(scope, receive, send)

        # Starlette/FastMCP reads request.state from this ASGI scope.
        scope.setdefault("state", {})["aether_oauth_identity"] = {
            "iss": claims["iss"],
            "sub": claims["sub"],
        }
        return await self.app(scope, receive, send)


app = BearerAuthMiddleware(app)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
