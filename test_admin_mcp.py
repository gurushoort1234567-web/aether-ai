import json
import unittest
from unittest.mock import MagicMock, patch

import server


class AdminMCPTests(unittest.TestCase):
    def setUp(self):
        self.ctx = MagicMock()

    def test_bootstrap_requires_protected_header(self):
        self.ctx.request_context.request.headers = {}
        with patch("server.core_bootstrap_first_admin") as mock_bootstrap:
            result = json.loads(
                server.admin_bootstrap_first_admin("First Admin", self.ctx)
            )
        self.assertIn("error", result)
        self.assertIn("header", result["error"].lower())
        mock_bootstrap.assert_not_called()

    def test_bootstrap_passes_secret_only_from_header(self):
        self.ctx.request_context.request.headers = {
            "X-AETHER-Admin-Bootstrap-Secret": "test-bootstrap-secret"
        }
        with patch("server.core_bootstrap_first_admin") as mock_bootstrap:
            mock_bootstrap.return_value = {
                "user_id": "first-admin",
                "display_name": "First Admin",
                "role": "admin",
                "access_token": "one-time-profile-token",
            }
            result = json.loads(
                server.admin_bootstrap_first_admin("First Admin", self.ctx)
            )

        self.assertEqual(result["role"], "admin")
        mock_bootstrap.assert_called_once_with(
            "First Admin", "test-bootstrap-secret"
        )

    @patch(
        "server.core_bootstrap_first_admin",
        side_effect=ValueError("Invalid or missing admin bootstrap secret."),
    )
    def test_bootstrap_rejects_invalid_or_used_secret(self, mock_bootstrap):
        self.ctx.request_context.request.headers = {
            "X-AETHER-Admin-Bootstrap-Secret": "wrong-secret"
        }
        result = json.loads(
            server.admin_bootstrap_first_admin("First Admin", self.ctx)
        )
        self.assertIn("error", result)
        self.assertIn("Invalid or missing", result["error"])

    @patch("server._authenticated_profile", return_value=None)
    def test_missing_profile_is_rejected(self, mock_auth):    @patch("server._authenticated_profile", return_value=None)
    def test_missing_profile_is_rejected(self, mock_auth):
        result = json.loads(
            server.admin_create_profile("Test User", self.ctx)
        )
        self.assertIn("error", result)
        self.assertIn("token", result["error"].lower())

    @patch("server._authenticated_profile", return_value={
        "user_id": "regular-user-123",
        "role": "user",
    })
    def test_regular_user_is_rejected(self, mock_auth):
        with patch("server.core_create_profile_as_admin") as mock_create:
            result = json.loads(
                server.admin_create_profile("Test User", self.ctx)
            )

        self.assertIn("error", result)
        self.assertIn("Admin", result["error"])
        mock_create.assert_not_called()

    @patch("server._authenticated_profile", return_value={
        "user_id": "admin-user-123",
        "role": "admin",
    })
    @patch("server.core_create_profile_as_admin")
    def test_admin_can_create_profile(self, mock_create, mock_auth):
        mock_create.return_value = {
            "user_id": "new-user-123",
            "access_token": "temporary-test-token",
        }

        result = json.loads(
            server.admin_create_profile("Test User", self.ctx)
        )

        self.assertEqual(result["user_id"], "new-user-123")
        mock_create.assert_called_once_with(
            "Test User",
            actor_user_id="admin-user-123",
        )

    @patch("server._authenticated_profile", return_value={
        "user_id": "admin-user-123",
        "role": "admin",
    })
    @patch(
        "server.core_create_profile_as_admin",
        side_effect=ValueError("Invalid display name"),
    )
    def test_invalid_display_name_is_handled(
        self, mock_create, mock_auth
    ):
        result = json.loads(
            server.admin_create_profile("", self.ctx)
        )

        self.assertEqual(result["error"], "Invalid display name")

    @patch("server._authenticated_profile", return_value={
        "user_id": "admin-user-456",
        "role": "admin",
    })
    @patch("server.core_create_profile_as_admin")
    def test_actor_id_comes_from_authenticated_profile(
        self, mock_create, mock_auth
    ):
        mock_create.return_value = {"user_id": "new-user-456"}

        server.admin_create_profile("Another User", self.ctx)

        self.assertEqual(
            mock_create.call_args.kwargs["actor_user_id"],
            "admin-user-456",
        )


if __name__ == "__main__":
    unittest.main()
