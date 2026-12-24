import tempfile
import unittest
from pathlib import Path

from agent_core import (
    approve_task, create_profile, get_task, plan_task, recall, remember,
    bootstrap_first_admin, create_profile_as_admin,
)


class AgentCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = str(Path(self.temp_dir.name) / "test.sqlite3")
        self.user_a = create_profile("User A", self.db)
        self.user_b = create_profile("User B", self.db)
        self.a = self.user_a["user_id"]
        self.b = self.user_b["user_id"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_plan_creates_task_without_external_execution(self):
        task = plan_task(
            "Summarize my project status", self.db, user_id=self.a
        )
        self.assertEqual(task["status"], "planned")
        self.assertFalse(task["requires_approval"])
        self.assertIn("does not execute", task["note"])
        self.assertEqual(
            get_task(task["task_id"], self.db, user_id=self.a)["request"],
            "Summarize my project status",
        )

    def test_sensitive_action_requires_approval(self):
        task = plan_task(
            "Publish a social media post", self.db, user_id=self.a
        )
        self.assertEqual(task["status"], "awaiting_approval")
        approved = approve_task(task["task_id"], self.db, user_id=self.a)
        self.assertEqual(approved["status"], "approved_for_next_step")
        self.assertIn("No external action", approved["note"])

    def test_memory_round_trip_and_secret_rejection(self):
        saved = remember(
            "Prefers Punjabi explanations", "preference",
            self.db, user_id=self.a,
        )
        self.assertTrue(saved["saved"])
        self.assertEqual(
            len(recall("Punjabi", db_path=self.db, user_id=self.a)), 1
        )
        for secret_text in (
            "API_KEY: abc123",
            "My password is hunter2",
            "Bearer abc123",
            "refresh_token=abc123",
        ):
            with self.subTest(secret_text=secret_text):
                with self.assertRaises(ValueError):
                    remember(secret_text, db_path=self.db, user_id=self.a)

    def test_users_cannot_read_each_others_tasks(self):
        task = plan_task("Private task for A", self.db, user_id=self.a)
        self.assertIsNone(
            get_task(task["task_id"], self.db, user_id=self.b)
        )
        self.assertEqual(
            get_task(task["task_id"], self.db, user_id=self.a)["request"],
            "Private task for A",
        )

    def test_users_cannot_approve_each_others_tasks(self):
        task = plan_task("Publish A's post", self.db, user_id=self.a)
        with self.assertRaisesRegex(ValueError, "Task not found"):
            approve_task(task["task_id"], self.db, user_id=self.b)

    def test_users_cannot_read_each_others_memories(self):
        remember("Private memory for A", "private", self.db, user_id=self.a)
        remember("Private memory for B", "private", self.db, user_id=self.b)
        self.assertEqual(
            [m["content"] for m in recall(db_path=self.db, user_id=self.a)],
            ["Private memory for A"],
        )
        self.assertEqual(
            [m["content"] for m in recall(db_path=self.db, user_id=self.b)],
            ["Private memory for B"],
        )

    def test_missing_profile_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "profile is required"):
            plan_task("No profile task", self.db)
        with self.assertRaisesRegex(ValueError, "profile is required"):
            remember("No profile memory", db_path=self.db)

    def test_unknown_profile_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "profile not found"):
            plan_task("Unknown profile task", self.db, user_id="unknown")

    def test_legacy_records_are_not_visible_to_new_profiles(self):
        from agent_core import _connect

        with _connect(self.db) as conn:
            conn.execute(
                """INSERT INTO tasks
                   (id, request, status, requires_approval, steps_json,
                    created_at, updated_at, user_id)
                   VALUES ('legacy-task', 'Old private task', 'planned',
                           0, '[]', 'old', 'old', NULL)"""
            )
            conn.execute(
                """INSERT INTO memories (category, content, created_at, user_id)
                   VALUES ('legacy', 'Old private memory', 'old', NULL)"""
            )

        self.assertIsNone(
            get_task("legacy-task", self.db, user_id=self.a)
        )
        self.assertEqual(recall(db_path=self.db, user_id=self.a), [])


    def test_admin_bootstrap_rejects_wrong_secret(self):
        import os
        from unittest.mock import patch

        with patch.dict(os.environ, {"AETHER_ADMIN_BOOTSTRAP_SECRET": "test-secret"}):
            with self.assertRaisesRegex(ValueError, "Invalid or missing"):
                bootstrap_first_admin("Admin", "wrong-secret", self.db)

    def test_admin_bootstrap_allows_only_one_admin(self):
        import os
        from unittest.mock import patch
        from agent_core import get_profile

        with patch.dict(os.environ, {"AETHER_ADMIN_BOOTSTRAP_SECRET": "test-secret"}):
            admin = bootstrap_first_admin("First Admin", "test-secret", self.db)
            self.assertEqual(get_profile(admin["user_id"], self.db)["role"], "admin")

            with self.assertRaisesRegex(ValueError, "already exists"):
                bootstrap_first_admin("Second Admin", "test-secret", self.db)

    def test_regular_user_cannot_create_profiles(self):
        with self.assertRaisesRegex(ValueError, "Admin privileges"):
            create_profile_as_admin("New User", self.a, self.db)

    def test_admin_can_create_regular_user(self):
        import os
        from unittest.mock import patch
        from agent_core import get_profile

        with patch.dict(os.environ, {"AETHER_ADMIN_BOOTSTRAP_SECRET": "test-secret"}):
            admin = bootstrap_first_admin("Admin", "test-secret", self.db)

        user = create_profile_as_admin("New User", admin["user_id"], self.db)
        profile = get_profile(user["user_id"], self.db)

        self.assertEqual(user["role"], "user")
        self.assertEqual(profile["role"], "user")
        self.assertNotIn("token_hash", user)
        self.assertNotIn("token_hash", profile)

    def test_admin_created_user_token_authenticates(self):
        import os
        from unittest.mock import patch
        from agent_core import authenticate_profile

        with patch.dict(os.environ, {"AETHER_ADMIN_BOOTSTRAP_SECRET": "test-secret"}):
            admin = bootstrap_first_admin("Admin", "test-secret", self.db)

        user = create_profile_as_admin("New User", admin["user_id"], self.db)
        authenticated = authenticate_profile(user["access_token"], self.db)

        self.assertEqual(authenticated["user_id"], user["user_id"])
        self.assertEqual(authenticated["role"], "user")


if __name__ == "__main__":
    unittest.main()
