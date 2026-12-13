import os
import secrets
from datetime import datetime, timezone
from mcp.server.transport_security import TransportSecuritySettings
from mcp.server.fastmcp import FastMCP
from starlette.responses import JSONResponse
from starlette.routing import Route

mcp = FastMCP(
    "AETHER AI",
    transport_security=TransportSecuritySettings(
        allowed_hosts=[
            "aether-ai-n89u.onrender.com",
            "aether-ai-n89u.onrender.com:*"
        ]
    )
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
    openai_ready = bool(os.environ.get("OPENAI_API_KEY"))
    gemini_ready = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    groq_ready = bool(os.environ.get("GROQ_API_KEY"))
    return (
        f"OpenAI: {'configured' if openai_ready else 'not configured'}; "
        f"Gemini: {'configured' if gemini_ready else 'not configured'}; "
        f"Groq: {'configured' if groq_ready else 'not configured'}; "
        "API keys are never returned."
    )


@mcp.tool()
def ask_ai(prompt: str, provider: str = "auto") -> str:
    """Ask AETHER AI. provider can be 'auto', 'openai', 'gemini', or 'groq'."""
    prompt = prompt.strip()
    if not prompt:
        return "Please provide a prompt."
    if len(prompt) > 20000:
        return "Prompt is too long. Please keep it under 20,000 characters."

    provider = provider.strip().lower()
    if provider not in {"auto", "openai", "gemini", "groq"}:
        return "Invalid provider. Choose 'auto', 'openai', 'gemini', or 'groq'."

    openai_key = os.environ.get("OPENAI_API_KEY")
    gemini_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    groq_key = os.environ.get("GROQ_API_KEY")

    if provider == "openai":
        order = ["openai"]
    elif provider == "gemini":
        order = ["gemini"]
    elif provider == "groq":
        order = ["groq"]
    else:
        # Prefer Groq, then Gemini; OpenAI remains a final fallback if configured.
        order = ["groq", "gemini", "openai"]

    errors = []
    for name in order:
        key = {
            "openai": openai_key,
            "gemini": gemini_key,
            "groq": groq_key,
        }[name]
        if not key:
            errors.append(f"{name}: API key is not configured")
            continue

        try:
            if name in {"openai", "groq"}:
                from openai import OpenAI

                if name == "groq":
                    client = OpenAI(
                        api_key=key,
                        base_url="https://api.groq.com/openai/v1",
                    )
                    model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")
                else:
                    client = OpenAI(api_key=key)
                    model = os.environ.get("OPENAI_MODEL", "gpt-6.2-astra")

                response = client.responses.create(model=model, input=prompt)
                answer = response.output_text
            else:
                from google import genai

                client = genai.Client(api_key=key)
                model = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
                response = client.models.generate_content(model=model, contents=prompt)
                answer = response.text

            if not answer:
                raise RuntimeError("The provider returned an empty response.")
            return f"[AETHER AI | {name.upper()} | {model}]\n{answer}"
        except Exception as exc:
            # Keep provider errors useful while never printing credentials.
            errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:300]}")
            if provider != "auto":
                break

    return "AETHER AI could not generate a response. " + " | ".join(errors)


app = mcp.streamable_http_app()


async def health(request):
    return JSONResponse({
        "status": "ok",
        "service": "AETHER AI"
    })


app.routes.insert(0, Route("/health", health))


class BearerAuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        if scope["path"] == "/health":
            return await self.app(scope, receive, send)

        expected = os.environ.get("MCP_API_TOKEN", "")

        if not expected:
            response = JSONResponse(
                {"error": "Server authentication not configured"},
                status_code=503
            )
            return await response(scope, receive, send)

        headers = dict(scope.get("headers", []))
        auth = headers.get(b"authorization", b"").decode("latin-1")

        if not auth.startswith("Bearer "):
            response = JSONResponse(
                {"error": "Unauthorized"},
                status_code=401
            )
            return await response(scope, receive, send)

        supplied = auth[len("Bearer "):]

        if not secrets.compare_digest(supplied, expected):
            response = JSONResponse(
                {"error": "Invalid API token"},
                status_code=401
            )
            return await response(scope, receive, send)

        return await self.app(scope, receive, send)


app = BearerAuthMiddleware(app)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
