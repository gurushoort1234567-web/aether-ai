import json
import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from postgres_diagnostics import register_postgres_diagnostics


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorate(func):
            self.tools[func.__name__] = func
            return func
        return decorate


class PostgresDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.mcp = FakeMCP()
        self.authenticate = MagicMock(return_value={"role": "admin"})
        register_postgres_diagnostics(self.mcp, self.authenticate)
        self.tool = self.mcp.tools["diagnose_postgres_connection"]
        self.ctx = object()

    def test_rejects_missing_profile(self):
        self.authenticate.return_value = None
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://hidden"}):
            result = json.loads(self.tool(self.ctx))
        self.assertEqual(result["status"], "unauthorized")

    def test_rejects_non_admin_profile(self):
        self.authenticate.return_value = {"role": "user"}
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://hidden"}):
            result = json.loads(self.tool(self.ctx))
        self.assertEqual(result["status"], "forbidden")

    def test_reports_missing_database_url(self):
        with patch.dict(os.environ, {}, clear=True):
            result = json.loads(self.tool(self.ctx))
        self.assertEqual(result["status"], "not_configured")

    def test_success_is_read_only_and_reports_required_tables(self):
        connection = MagicMock()
        connection.execute.side_effect = [
            MagicMock(),
            MagicMock(fetchone=MagicMock(return_value=("neondb", "public", "18.7"))),
            MagicMock(fetchall=MagicMock(return_value=[
                ("users",), ("tasks",), ("task_events",), ("memories",),
                ("user_preferences",), ("reminders",),
            ])),
        ]
        manager = MagicMock()
        manager.__enter__.return_value = connection
        fake_psycopg = types.SimpleNamespace(connect=MagicMock(return_value=manager))

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://hidden"}), \
             patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            result = json.loads(self.tool(self.ctx))

        self.assertEqual(result["status"], "connected")
        self.assertEqual(result["database"], "neondb")
        self.assertTrue(result["read_only"])
        self.assertEqual(result["missing_tables"], [])
        fake_psycopg.connect.assert_called_once()
        kwargs = fake_psycopg.connect.call_args.kwargs
        self.assertIn("default_transaction_read_only=on", kwargs["options"])
        self.assertEqual(
            connection.execute.call_args_list[0].args[0],
            "SET TRANSACTION READ ONLY",
        )

    def test_connection_error_does_not_expose_exception_text(self):
        fake_psycopg = types.SimpleNamespace(
            connect=MagicMock(side_effect=RuntimeError("postgresql://secret"))
        )
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://hidden"}), \
             patch.dict(sys.modules, {"psycopg": fake_psycopg}):
            result = json.loads(self.tool(self.ctx))
        self.assertEqual(result["status"], "connection_error")
        self.assertNotIn("secret", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
