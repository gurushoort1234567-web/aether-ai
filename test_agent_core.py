import tempfile
import unittest
from pathlib import Path

from agent_core import approve_task, get_task, plan_task, recall, remember


class AgentCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = str(Path(self.temp_dir.name) / "test.sqlite3")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_plan_creates_task_without_external_execution(self):
        task = plan_task("Summarize my project status", self.db)
        self.assertEqual(task["status"], "planned")
        self.assertFalse(task["requires_approval"])
        self.assertIn("does not execute", task["note"])
        self.assertEqual(get_task(task["task_id"], self.db)["request"],
                         "Summarize my project status")

    def test_sensitive_action_requires_approval(self):
        task = plan_task("Publish a social media post", self.db)
        self.assertEqual(task["status"], "awaiting_approval")
        approved = approve_task(task["task_id"], self.db)
        self.assertEqual(approved["status"], "approved_for_next_step")
        self.assertIn("No external action", approved["note"])

    def test_memory_round_trip_and_secret_rejection(self):
        saved = remember("Prefers Punjabi explanations", "preference", self.db)
        self.assertTrue(saved["saved"])
        self.assertEqual(len(recall("Punjabi", db_path=self.db)), 1)
        with self.assertRaises(ValueError):
            remember("API_KEY: abc123", db_path=self.db)


if __name__ == "__main__":
    unittest.main()
