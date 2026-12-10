
import os
import secrets
from datetime import datetime, timezone

from mcp.server.fastmcp import FastMCP
from starlette.responses import JSONResponse
from starlette.routing import Route

mcp = FastMCP("AETHER AI")


@mcp.tool()
def get_status() -> str:
    """Check AETHER AI server status."""
    return "AETHER AI is online and working!"


@mcp.tool()
def get_current_time() -> str:
    """Get the current UTC date and time."""
    return datetime.now(timezone.utc).isoformat()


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
