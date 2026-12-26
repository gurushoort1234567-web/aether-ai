import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from agent_core import (
    approve_task,
    cancel_task,
    create_profile,
    get_task,
    get_task_history,
    plan_task,
)
from safety_tools import register_safety_tools


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorator(func):
            self.tools[func.__name__] = func
            return func
        return decorator


class SafetyControlTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = str(Path(self.temp_dir.name) / "safety.sqlite3")
        self.profile_a = create_profile("Safety User A", self.db)
        self.profile_b = create_profile("Safety User B", self.db)
        self.ctx_a = SimpleNamespace(token=self.profile_a["access_token"])
        self.ctx_b = SimpleNamespace(token=self.profile_b["access_token"])
        self.profiles = {
            self.profile_a["access_token"]: self.profile_a["user_id"],
            self.profile_b["access_token"]: self.profile_b["user_id"],
        }

        def authenticate(ctx):
            token = getattr(ctx, "token", None)
            user_id = self.profiles.get(token)
            return {"user_id": user_id} if user_id else None

        self.mcp = FakeMCP()
        register_safety_tools(
            self.mcp,
            lambda task_id, user_id=None: get_task(
                task_id, self.db, user_id=user_id
            ),
            lambda request, user_id=None: plan_task(
                request, self.db, user_id=user_id
            ),
            authenticate,
            lambda limit, user_id=None: get_task_history(
                limit, self.db, user_id=user_id
            ),
            lambda task_id, user_id=None: cancel_task(
                task_id, self.db, user_id=user_id
            ),
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def call_json(self, name, **kwargs):
        return json.loads(self.mcp.tools[name](**kwargs))

    def test_permission_status_keeps_external_actions_disabled(self):
        result = self.call_json("get_permission_status")
        self.assertFalse(result["external_actions_enabled"])
        self.assertFalse(result["social_publishing_enabled"])
        self.assertFalse(result["brokerage_execution_enabled"])
        self.assertFalse(result["payment_actions_enabled"])
        self.assertTrue(result["task_cancellation_enabled"])
        self.assertTrue(result["audit_history_enabled"])

    def test_approval_request_is_profile_scoped_and_never_executes(self):
        result = self.call_json(
            "request_action_approval",
            action_description="Publish a social media post",
            ctx=self.ctx_a,
        )
        self.assertEqual(result["status"], "approval_request_recorded")
        self.assertEqual(result["task"]["status"], "awaiting_approval")
        self.assertIn("No external action", result["warning"])
        self.assertEqual(
            get_task(result["task"]["task_id"], self.db,
                     user_id=self.profile_a["user_id"])["status"],
            "awaiting_approval",
        )

    def test_approval_request_rejects_secret_material_before_persisting(self):
        result = self.call_json(
            "request_action_approval",
            action_description="Publish a post with api_key=do-not-store-this",
            ctx=self.ctx_a,
        )
        self.assertIn("error", result)
        self.assertIn("do not store", result["error"].lower())
        history = self.call_json("get_action_history", ctx=self.ctx_a)
        self.assertEqual(history["events"], [])

    def test_history_records_creation_approval_and_cancellation(self):
        task = plan_task("Publish a draft", self.db,
                         user_id=self.profile_a["user_id"])
        approve_task(task["task_id"], self.db,
                     user_id=self.profile_a["user_id"])
        cancel_me = plan_task("Prepare a local draft", self.db,
                              user_id=self.profile_a["user_id"])
        cancelled = self.call_json(
            "cancel_pending_task", task_id=cancel_me["task_id"], ctx=self.ctx_a
        )
        self.assertTrue(cancelled["cancelled"])
        history = self.call_json("get_action_history", ctx=self.ctx_a)
        kinds = [event["event_type"] for event in history["events"]]
        self.assertEqual(history["status"], "ok")
        self.assertIn("task_created", kinds)
        self.assertIn("approval_recorded", kinds)
        self.assertIn("task_cancelled", kinds)
        self.assertEqual(history["count"], len(history["events"]))

    def test_history_is_isolated_between_profiles(self):
        plan_task("Private action A", self.db,
                  user_id=self.profile_a["user_id"])
        plan_task("Private action B", self.db,
                  user_id=self.profile_b["user_id"])
        history_a = self.call_json("get_action_history", ctx=self.ctx_a)
        history_b = self.call_json("get_action_history", ctx=self.ctx_b)
        self.assertTrue(all(
            "Private action A" in event["details"].get("request", "")
            or event["event_type"] != "task_created"
            for event in history_a["events"]
        ))
        self.assertTrue(all(
            "Private action B" in event["details"].get("request", "")
            or event["event_type"] != "task_created"
            for event in history_b["events"]
        ))
        self.assertNotEqual(
            {event["task_id"] for event in history_a["events"]},
            {event["task_id"] for event in history_b["events"]},
        )

    def test_user_cannot_cancel_another_profiles_task(self):
        task = plan_task("Private task", self.db,
                         user_id=self.profile_a["user_id"])
        result = self.call_json(
            "cancel_pending_task", task_id=task["task_id"], ctx=self.ctx_b
        )
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(
            get_task(task["task_id"], self.db,
                     user_id=self.profile_a["user_id"])["status"],
            "planned",
        )

    def test_approved_task_cannot_be_cancelled(self):
        task = plan_task("Publish a post", self.db,
                         user_id=self.profile_a["user_id"])
        approve_task(task["task_id"], self.db,
                     user_id=self.profile_a["user_id"])
        result = self.call_json(
            "cancel_pending_task", task_id=task["task_id"], ctx=self.ctx_a
        )
        self.assertFalse(result["cancelled"])
        self.assertEqual(result["status"], "not_cancellable")
        self.assertEqual(result["current_task_status"], "approved_for_next_step")

    def test_invalid_profile_is_rejected_for_sensitive_tools(self):
        invalid = SimpleNamespace(token="not-a-real-token")
        for name, kwargs in (
            ("request_action_approval", {
                "action_description": "Do something", "ctx": invalid
            }),
            ("get_action_history", {"ctx": invalid}),
            ("cancel_pending_task", {"task_id": "abc", "ctx": invalid}),
        ):
            with self.subTest(tool=name):
                self.assertIn("error", self.call_json(name, **kwargs))

    def test_history_limit_is_validated_and_capped(self):
        invalid = self.call_json("get_action_history", ctx=self.ctx_a, limit="bad")
        self.assertIn("error", invalid)
        capped = self.call_json("get_action_history", ctx=self.ctx_a, limit=500)
        self.assertEqual(capped["status"], "ok")

    def test_task_history_core_rejects_missing_profile(self):
        with self.assertRaisesRegex(ValueError, "profile is required"):
            get_task_history(db_path=self.db)


if __name__ == "__main__":
    unittest.main()
