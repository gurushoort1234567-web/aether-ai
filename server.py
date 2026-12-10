
import os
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

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
