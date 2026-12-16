import unittest

import server


class ServerStartupTests(unittest.TestCase):
    def test_asgi_application_is_importable(self):
        self.assertTrue(callable(server.app))

    def test_health_route_is_registered(self):
        routes = getattr(server.app.app, "routes", [])
        self.assertTrue(any(getattr(route, "path", None) == "/health" for route in routes))

    def test_agent_mcp_tool_functions_are_registered(self):
        for tool in (
            server.agent_plan,
            server.agent_task_status,
            server.agent_approve_task,
            server.remember_fact,
            server.recall_memory,
        ):
            with self.subTest(tool=tool.__name__):
                self.assertTrue(callable(tool))


if __name__ == "__main__":
    unittest.main()
