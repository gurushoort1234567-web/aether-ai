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


    @patch("server.authenticate_profile", return_value={"user_id": "admin-user-789", "role": "admin"})
    @patch("server.core_create_oauth_pairing_challenge", side_effect=RuntimeError("do-not-log-this-secret"))
    @patch("server.logger.error")
    def test_pairing_unexpected_failure_returns_safe_error_and_logs_stack_frames(
        self, mock_log, mock_create, mock_authenticate
    ):
        self.ctx.request_context.request.headers = {
            "X-AETHER-Profile-Token": "test-profile-token"
        }
        self.ctx.request_context.request.scope = {"state": {}}

        result = json.loads(
            server.create_oauth_pairing_challenge(self.ctx)
        )

        self.assertEqual(
            result["error"],
            "Pairing challenge could not be created. Check server logs using the request timestamp.",
        )
        mock_authenticate.assert_called_once_with("test-profile-token")
        mock_create.assert_called_once_with("admin-user-789")
        mock_log.assert_called_once()
        log_message = repr(mock_log.call_args)
        self.assertIn("RuntimeError", log_message)
        self.assertIn("traceback=", log_message)
        self.assertNotIn("do-not-log-this-secret", log_message)
        self.assertNotIn("test-profile-token", log_message)
        self.assertNotIn("admin-user-789", log_message)


    @patch("server.authenticate_profile", return_value={"user_id": "admin-user-790", "role": "admin"})
    @patch("server.core_create_oauth_pairing_challenge", side_effect=ValueError("Invalid profile"))
    @patch("server.logger.error")
    def test_pairing_validation_error_remains_user_safe_without_exception_logging(
        self, mock_log, mock_create, mock_authenticate
    ):
        self.ctx.request_context.request.headers = {
            "X-AETHER-Profile-Token": "test-profile-token"
        }
        self.ctx.request_context.request.scope = {"state": {}}

        result = json.loads(
            server.create_oauth_pairing_challenge(self.ctx)
        )

        self.assertEqual(result, {"error": "Invalid profile"})
        mock_create.assert_called_once_with("admin-user-790")
        mock_log.assert_not_called()


    def test_recovery_is_disabled_unless_staging_flag_is_enabled(self):
        self.ctx.request_context.request.headers = {
            "X-AETHER-Admin-Bootstrap-Secret": "test-bootstrap-secret"
        }
        self.ctx.request_context.request.scope = {"state": {}}
        with patch.dict("os.environ", {
            "AETHER_DEPLOYMENT_ENV": "production",
            "AETHER_ADMIN_TOKEN_RECOVERY_ENABLED": "true",
            "AETHER_ADMIN_LEGACY_TOKEN_RECOVERY_ENABLED": "true",
        }), patch("server.core_recover_existing_admin_token") as mock_recover:
            result = json.loads(
                server.admin_recover_existing_profile_token(self.ctx)
            )
        self.assertIn("disabled", result["error"].lower())
        mock_recover.assert_not_called()

    def test_recovery_requires_protected_header(self):
        self.ctx.request_context.request.headers = {}
        self.ctx.request_context.request.scope = {"state": {}}
        with patch.dict("os.environ", {
            "AETHER_DEPLOYMENT_ENV": "staging",
            "AETHER_ADMIN_TOKEN_RECOVERY_ENABLED": "true",
            "AETHER_ADMIN_LEGACY_TOKEN_RECOVERY_ENABLED": "true",
        }), patch("server.core_recover_existing_admin_token") as mock_recover:
            result = json.loads(
                server.admin_recover_existing_profile_token(self.ctx)
            )
        self.assertIn("header", result["error"].lower())
        mock_recover.assert_not_called()

    def test_recovery_rejects_oauth_session(self):
        self.ctx.request_context.request.headers = {
            "X-AETHER-Admin-Bootstrap-Secret": "test-bootstrap-secret"
        }
        self.ctx.request_context.request.scope = {
            "state": {"aether_oauth_identity": {"iss": "issuer", "sub": "subject"}}
        }
        with patch.dict("os.environ", {
            "AETHER_DEPLOYMENT_ENV": "staging",
            "AETHER_ADMIN_TOKEN_RECOVERY_ENABLED": "true",
            "AETHER_ADMIN_LEGACY_TOKEN_RECOVERY_ENABLED": "true",
        }), patch("server.core_recover_existing_admin_token") as mock_recover:
            result = json.loads(
                server.admin_recover_existing_profile_token(self.ctx)
            )
        self.assertIn("legacy", result["error"].lower())
        mock_recover.assert_not_called()

    def test_recovery_passes_bootstrap_secret_from_header_only(self):
        self.ctx.request_context.request.headers = {
            "X-AETHER-Admin-Bootstrap-Secret": "test-bootstrap-secret"
        }
        self.ctx.request_context.request.scope = {"state": {}}
        expected = {
            "user_id": "existing-admin",
            "role": "admin",
            "token_rotated": True,
            "previous_token_revoked": True,
            "access_token": "one-time-new-token",
        }
        with patch.dict("os.environ", {
            "AETHER_DEPLOYMENT_ENV": "staging",
            "AETHER_ADMIN_TOKEN_RECOVERY_ENABLED": "true",
            "AETHER_ADMIN_LEGACY_TOKEN_RECOVERY_ENABLED": "true",
        }), patch(
            "server.core_recover_existing_admin_token",
            return_value=expected,
        ) as mock_recover:
            result = json.loads(
                server.admin_recover_existing_profile_token(self.ctx)
            )
        self.assertEqual(result, expected)
        mock_recover.assert_called_once_with("test-bootstrap-secret")

    def test_recovery_handles_invalid_bootstrap_secret(self):
        self.ctx.request_context.request.headers = {
            "X-AETHER-Admin-Bootstrap-Secret": "wrong-secret"
        }
        self.ctx.request_context.request.scope = {"state": {}}
        with patch.dict("os.environ", {
            "AETHER_DEPLOYMENT_ENV": "staging",
            "AETHER_ADMIN_TOKEN_RECOVERY_ENABLED": "true",
            "AETHER_ADMIN_LEGACY_TOKEN_RECOVERY_ENABLED": "true",
        }), patch(
            "server.core_recover_existing_admin_token",
            side_effect=ValueError("Invalid or missing admin bootstrap secret."),
        ):
            result = json.loads(
                server.admin_recover_existing_profile_token(self.ctx)
            )
        self.assertIn("Invalid or missing", result["error"])


    def test_client_token_recovery_requires_staging_and_both_headers(self):
        self.ctx.request_context.request.headers = {
            "X-AETHER-Admin-Bootstrap-Secret": "test-bootstrap-secret",
            "X-AETHER-Admin-Recovery-New-Token": "locally-generated-test-token-0123456789",
        }
        self.ctx.request_context.request.scope = {"state": {}}
        with patch.dict("os.environ", {
            "AETHER_DEPLOYMENT_ENV": "staging",
            "AETHER_ADMIN_TOKEN_RECOVERY_ENABLED": "true",
            "AETHER_ADMIN_LEGACY_TOKEN_RECOVERY_ENABLED": "true",
        }), patch("server.core_set_existing_admin_token", return_value={
            "role": "admin", "token_set": True, "previous_token_revoked": True,
            "retry_safe": True,
        }) as mock_set:
            result = json.loads(server.admin_set_existing_profile_token(self.ctx))
        self.assertTrue(result["token_set"])
        mock_set.assert_called_once_with(
            "test-bootstrap-secret", "locally-generated-test-token-0123456789"
        )
        self.assertNotIn("access_token", result)

    def test_client_token_recovery_rejects_oauth_session(self):
        self.ctx.request_context.request.headers = {
            "X-AETHER-Admin-Bootstrap-Secret": "test-bootstrap-secret",
            "X-AETHER-Admin-Recovery-New-Token": "locally-generated-test-token-0123456789",
        }
        self.ctx.request_context.request.scope = {
            "state": {"aether_oauth_identity": {"iss": "issuer", "sub": "subject"}}
        }
        with patch.dict("os.environ", {
            "AETHER_DEPLOYMENT_ENV": "staging",
            "AETHER_ADMIN_TOKEN_RECOVERY_ENABLED": "true",
            "AETHER_ADMIN_LEGACY_TOKEN_RECOVERY_ENABLED": "true",
        }), patch("server.core_set_existing_admin_token") as mock_set:
            result = json.loads(server.admin_set_existing_profile_token(self.ctx))
        self.assertIn("legacy", result["error"].lower())
        mock_set.assert_not_called()


if __name__ == "__main__":
    unittest.main()
