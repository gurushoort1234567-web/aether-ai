import unittest
from unittest.mock import MagicMock

from agent_core import _PostgresConnection


class PostgresConnectionAdapterTests(unittest.TestCase):
    def setUp(self):
        self.raw = MagicMock()
        self.adapter = _PostgresConnection(self.raw)

    def test_qmark_parameters_are_translated(self):
        self.adapter.execute(
            "SELECT * FROM users WHERE user_id = ? AND role = ?",
            ("profile-1", "admin"),
        )
        self.raw.execute.assert_called_once_with(
            "SELECT * FROM users WHERE user_id = %s AND role = %s",
            ("profile-1", "admin"),
        )

    def test_table_info_uses_information_schema(self):
        self.adapter.execute("PRAGMA table_info(users)")
        sql, params = self.raw.execute.call_args.args
        self.assertIn("information_schema.columns", sql)
        self.assertEqual(params, ("users",))

    def test_table_info_rejects_unlisted_table_names(self):
        self.adapter.execute("PRAGMA table_info(secrets)")
        self.raw.execute.assert_called_once_with(
            "PRAGMA table_info(secrets)", ()
        )

    def test_begin_immediate_uses_transaction_scoped_advisory_lock(self):
        self.adapter.execute("BEGIN IMMEDIATE")
        sql = self.raw.execute.call_args.args[0]
        self.assertIn("pg_advisory_xact_lock", sql)


if __name__ == "__main__":
    unittest.main()
