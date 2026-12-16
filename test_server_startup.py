import os
import unittest
from unittest.mock import patch

import server


async def asgi_request(path, headers=(), application=None):
    messages = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": list(headers),
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    target = application or server.app\n    await target(scope, receive, send)
    return next(message["status"] for message in messages
                if message["type"] == "http.response.start")


class ServerStartupTests(unittest.TestCase):
    def test_asgi_application_is_importable(self):
        self.assertTrue(callable(server.app))

    def test_health_route_is_registered(self):
        routes = getattr(server.app.app, "routes", [])
        self.assertTrue(any(getattr(route, "path", None) == "/health" for route in routes))

    def test_agent_mcp_tool_functions_are_importable(self):
        for tool in (
            server.agent_plan,
            server.agent_task_status,
            server.agent_approve_task,
            server.remember_fact,
            server.recall_memory,
        ):
            with self.subTest(tool=tool.__name__):
                self.assertTrue(callable(tool))


class ServerHttpAuthTests(unittest.IsolatedAsyncioTestCase):
    async def test_health_endpoint_is_public(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("MCP_API_TOKEN", None)
            self.assertEqual(await asgi_request("/health"), 200)

    async def test_mcp_endpoint_rejects_missing_token(self):
        with patch.dict(os.environ, {"MCP_API_TOKEN": "test-secret"}):
            self.assertEqual(await asgi_request("/mcp"), 401)

    async def test_mcp_endpoint_rejects_wrong_token(self):
        with patch.dict(os.environ, {"MCP_API_TOKEN": "test-secret"}):
            status = await asgi_request(
                "/mcp", [(b"authorization", b"Bearer wrong-token")]
            )
            self.assertEqual(status, 401)

    async def test_correct_token_passes_auth_middleware(self):
        async def downstream(scope, receive, send):
            from starlette.responses import Response
            await Response(status_code=204)(scope, receive, send)

        protected_app = server.BearerAuthMiddleware(downstream)
        with patch.dict(os.environ, {"MCP_API_TOKEN": "test-secret"}):
            status = await asgi_request(
                "/mcp",
                [(b"authorization", b"Bearer test-secret")],
                application=protected_app,
            )
            self.assertEqual(status, 204)


if __name__ == "__main__":
    unittest.main()
