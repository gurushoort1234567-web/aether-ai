import json
import unittest
from unittest.mock import MagicMock, patch

import server


class AdminMCPTests(unittest.TestCase):
    def setUp(self):
        self.ctx = MagicMock()

    @patch("server._authenticated_profile", return_value=None)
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
