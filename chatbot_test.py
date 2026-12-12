import os
import secrets

from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Mount, Route
import uvicorn


mcp = FastMCP("AETHER Test Chatbot")


@mcp.tool()
def get_status() -> str:
    """Check whether the AETHER test chatbot MCP server is online."""
    return "AETHER Test Chatbot MCP server is online."


@mcp.tool()
def echo_message(message: str) -> str:
    """Echo a message to verify MCP Inspector tool calls."""
    message = message.strip()
    if not message:
        return "Please provide a message."
    if len(message) > 4000:
        return "Message is too long (maximum 4000 characters)."
    return f"AETHER MCP received: {message}"


@mcp.tool()
def get_ai_status() -> str:
    """Check whether an OpenAI API key is configured without revealing it."""
    return "OpenAI: " + ("configured" if os.environ.get("OPENAI_API_KEY") else "not configured")


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AETHER Test Chatbot</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#101522;color:#eef2ff;font:16px system-ui;display:grid;place-items:center;min-height:100vh;padding:16px}
main{width:min(680px,100%);background:#1a2233;border:1px solid #303c54;border-radius:18px;padding:20px}
h1{margin:0 0 6px;font-size:22px}.muted{color:#aab6cc;font-size:13px}
input,button{font:inherit;border-radius:10px;padding:12px;border:1px solid #46536b}
input{background:#0f1726;color:white;width:100%;margin:8px 0}
#messages{height:48vh;min-height:260px;overflow:auto;background:#0f1726;border-radius:12px;padding:12px;margin:14px 0}
.msg{padding:10px 12px;border-radius:12px;margin:8px 0;white-space:pre-wrap;overflow-wrap:anywhere;max-width:90%}
.user{background:#294b79;margin-left:auto}.bot{background:#293449}
form{display:flex;gap:8px}form input{flex:1;margin:0}button{background:#76a9fa;color:#101522;font-weight:700;border:0;cursor:pointer}
</style></head>
<body><main><h1>🤖 AETHER AI — Test Chatbot</h1>
<div class="muted">MCP endpoint: /mcp · Health endpoint: /health</div>
<label class="muted" for="token">Chat API token</label><input id="token" type="password" placeholder="Paste CHATBOT_API_TOKEN">
<div id="messages" aria-live="polite"><div class="msg bot">Hi! Send a message to test the chatbot server.</div></div>
<form id="form"><input id="message" autocomplete="off" placeholder="Type a message…" required><button>Send</button></form>
<div class="muted" id="status">Ready</div></main>
<script>
const form=document.querySelector('#form'),box=document.querySelector('#messages'),status=document.querySelector('#status');
function add(text,kind){const el=document.createElement('div');el.className='msg '+kind;el.textContent=text;box.appendChild(el);box.scrollTop=box.scrollHeight;}
form.addEventListener('submit',async e=>{e.preventDefault();const input=document.querySelector('#message');const message=input.value.trim();if(!message)return;input.value='';add(message,'user');status.textContent='Sending…';
try{const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+document.querySelector('#token').value},body:JSON.stringify({message})});const data=await r.json();if(!r.ok)throw new Error(data.error||('HTTP '+r.status));add(data.reply,'bot');status.textContent='Connected';}
catch(err){add('Request failed: '+err.message,'bot');status.textContent='Error';}});
</script></body></html>"""


class BearerAuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        expected = os.environ.get("CHATBOT_API_TOKEN") or os.environ.get("MCP_API_TOKEN", "")
        if not expected:
            response = JSONResponse(
                {"error": "Set CHATBOT_API_TOKEN in Render environment variables."},
                status_code=503,
            )
            return await response(scope, receive, send)

        headers = dict(scope.get("headers", []))
        auth = headers.get(b"authorization", b"").decode("latin-1")
        supplied = auth[7:] if auth.startswith("Bearer ") else ""
        if not supplied or not secrets.compare_digest(supplied, expected):
            response = JSONResponse({"error": "Unauthorized"}, status_code=401)
            return await response(scope, receive, send)

        return await self.app(scope, receive, send)


async def health(request: Request):
    return JSONResponse({"status": "ok", "service": "AETHER Test Chatbot", "mcp": "/mcp"})


async def home(request: Request):
    return HTMLResponse(PAGE)


async def chat(request: Request):
    expected = os.environ.get("CHATBOT_API_TOKEN") or os.environ.get("MCP_API_TOKEN")
    if not expected:
        return JSONResponse({"error": "Set CHATBOT_API_TOKEN in Render environment variables."}, status_code=503)

    auth = request.headers.get("authorization", "")
    supplied = auth[7:] if auth.startswith("Bearer ") else ""
    if not supplied or not secrets.compare_digest(supplied, expected):
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"error": "Send valid JSON."}, status_code=400)

    message = str(payload.get("message", "")).strip() if isinstance(payload, dict) else ""
    if not message:
        return JSONResponse({"error": "Message is required."}, status_code=400)
    if len(message) > 4000:
        return JSONResponse({"error": "Message is too long (max 4000 characters)."}, status_code=413)

    api_key = os.environ.get("OPENAI_API_KEY")
    if api_key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=api_key)
            model = os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")
            response = client.responses.create(model=model, input=message)
            reply = response.output_text or "The AI provider returned an empty response."
            return JSONResponse({"reply": reply, "mode": "openai", "model": model})
        except Exception as exc:
            return JSONResponse({"error": "AI provider error: " + type(exc).__name__}, status_code=502)

    return JSONResponse({
        "reply": "Test server received your message: " + message,
        "mode": "echo",
        "note": "Add OPENAI_API_KEY in Render to enable AI replies."
    })


# Keep the public web UI and health/chat routes, then expose the MCP app at /mcp.
# FastMCP handles its own /mcp route inside this mounted ASGI application.
app = Starlette(debug=False, routes=[
    Route("/", home, methods=["GET"]),
    Route("/health", health, methods=["GET"]),
    Route("/chat", chat, methods=["POST"]),
    Mount("/", app=BearerAuthMiddleware(mcp.streamable_http_app())),
])


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
