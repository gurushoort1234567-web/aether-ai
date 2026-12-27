import unittest
from types import SimpleNamespace
from unittest.mock import patch

import server


def make_context(profile_token=None, oauth_identity=None):
    headers = {}
    if profile_token is not None:
        headers["X-AETHER-Profile-Token"] = profile_token
    state = {}
    if oauth_identity is not None:
        state["aether_oauth_identity"] = oauth_identity
    request = SimpleNamespace(headers=headers, scope={"state": state})
    return SimpleNamespace(
        request_context=SimpleNamespace(request=request)
    )


class OAuthPairingToolIntegrationTests(unittest.TestCase):
    def test_challenge_creation_requires_valid_legacy_profile_token(self):
        profile = {"user_id": "profile-123", "role": "user"}
        challenge = {
            "challenge": "x" * 48,
            "expires_in_seconds": 600,
            "single_use": True,
        }
        ctx = make_context(profile_token="legacy-profile-token")

        with patch.object(server, "authenticate_profile", return_value=profile) as auth, \
             patch.object(server, "core_create_oauth_pairing_challenge", return_value=challenge) as create:
            result = server.create_oauth_pairing_challenge(ctx)

        self.assertEqual(result, __import__("json").dumps(challenge, ensure_ascii=False))
        auth.assert_called_once_with("legacy-profile-token")
        create.assert_called_once_with("profile-123")

    def test_challenge_creation_rejects_missing_or_invalid_profile_token(self):
        for ctx in (make_context(), make_context(profile_token="invalid")):
            with self.subTest(ctx=ctx):
                with patch.object(server, "authenticate_profile", return_value=None) as auth, \
                     patch.object(server, "core_create_oauth_pairing_challenge") as create:
                    result = server.create_oauth_pairing_challenge(ctx)
                self.assertIn("Valid AETHER profile token required", result)
                create.assert_not_called()
                if ctx.request_context.request.headers:
                    auth.assert_called_once_with("invalid")
                else:
                    auth.assert_not_called()

    def test_oauth_session_cannot_create_legacy_pairing_challenge(self):
        ctx = make_context(
            profile_token="legacy-profile-token",
            oauth_identity={"iss": "https://issuer.example/auth", "sub": "subject-1"},
        )
        with patch.object(server, "authenticate_profile") as auth, \
             patch.object(server, "core_create_oauth_pairing_challenge") as create:
            result = server.create_oauth_pairing_challenge(ctx)

        self.assertIn("legacy AETHER profile session", result)
        auth.assert_not_called()
        create.assert_not_called()

    def test_redemption_requires_verified_oauth_identity(self):
        ctx = make_context(
            profile_token="legacy-profile-token",
            oauth_identity={"iss": "https://issuer.example/auth", "sub": "verified-subject"},
        )
        with patch.object(server, "core_redeem_oauth_pairing_challenge", return_value={"linked": True}) as redeem:
            result = server.redeem_oauth_pairing_challenge("c" * 48, ctx)

        self.assertIn('"linked": true', result)
        redeem.assert_called_once_with(
            "https://issuer.example/auth", "verified-subject", "c" * 48
        )

    def test_legacy_profile_token_alone_cannot_redeem_challenge(self):
        ctx = make_context(profile_token="legacy-profile-token")
        with patch.object(server, "core_redeem_oauth_pairing_challenge") as redeem:
            result = server.redeem_oauth_pairing_challenge("c" * 48, ctx)

        self.assertIn("verified Neon OAuth session is required", result)
        redeem.assert_not_called()

    def test_unlinked_oauth_identity_never_falls_back_to_legacy_profile_token(self):
        ctx = make_context(
            profile_token="valid-legacy-token",
            oauth_identity={"iss": "https://issuer.example/auth", "sub": "not-linked"},
        )
        with patch.object(server, "get_oauth_linked_profile", return_value=None) as lookup, \
             patch.object(server, "authenticate_profile") as legacy_auth:
            profile = server._authenticated_profile(ctx)

        self.assertIsNone(profile)
        lookup.assert_called_once_with("https://issuer.example/auth", "not-linked")
        legacy_auth.assert_not_called()

    def test_unlinked_oauth_identity_cannot_call_profile_scoped_admin_tool(self):
        ctx = make_context(
            profile_token="valid-legacy-token",
            oauth_identity={"iss": "https://issuer.example/auth", "sub": "not-linked"},
        )
        with patch.object(server, "get_oauth_linked_profile", return_value=None), \
             patch.object(server, "authenticate_profile") as legacy_auth, \
             patch.object(server, "core_create_profile_as_admin") as create_profile:
            result = server.admin_create_profile("Unexpected User", ctx)

        self.assertIn("Valid profile token required", result)
        legacy_auth.assert_not_called()
        create_profile.assert_not_called()


class OAuthASGIMiddlewareIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_verified_bearer_sets_request_scoped_oauth_identity(self):
        received = []

        async def downstream(scope, receive, send):
            received.append(scope["state"]["aether_oauth_identity"])

        middleware = server.BearerAuthMiddleware(downstream)
        scope = {
            "type": "http",
            "path": "/mcp",
            "headers": [(b"authorization", b"Bearer oauth-access-token")],
            "state": {},
        }

        with patch.dict("os.environ", {"MCP_API_TOKEN": ""}), \
             patch.object(
                 server,
                 "verify_access_token",
                 return_value={
                     "iss": "https://issuer.example/auth",
                     "sub": "verified-subject",
                 },
             ) as verify:
            await middleware(scope, None, None)

        verify.assert_called_once_with("oauth-access-token")
        self.assertEqual(
            received,
            [{"iss": "https://issuer.example/auth", "sub": "verified-subject"}],
        )

    async def test_invalid_bearer_is_rejected_before_mcp_dispatch(self):
        dispatched = []

        async def downstream(scope, receive, send):
            dispatched.append(True)

        sent = []

        async def send(message):
            sent.append(message)

        middleware = server.BearerAuthMiddleware(downstream)
        scope = {
            "type": "http",
            "path": "/mcp",
            "headers": [(b"authorization", b"Bearer invalid-token")],
            "state": {},
        }

        with patch.dict("os.environ", {"MCP_API_TOKEN": ""}), \
             patch.object(
                 server,
                 "verify_access_token",
                 side_effect=server.OAuthVerificationError("invalid token"),
             ):
            await middleware(scope, None, send)

        self.assertEqual(dispatched, [])
        start = next(message for message in sent if message["type"] == "http.response.start")
        self.assertEqual(start["status"], 401)
        self.assertIn(
            (b"www-authenticate",),
            [header[:1] for header in start.get("headers", [])],
        )

    async def test_missing_authorization_header_logs_redacted_reason(self):
        async def downstream(scope, receive, send):
            self.fail("unauthenticated request must not be dispatched")

        sent = []
        async def send(message):
            sent.append(message)

        middleware = server.BearerAuthMiddleware(downstream)
        scope = {"type": "http", "path": "/mcp", "headers": [], "state": {}}

        with patch.dict("os.environ", {"MCP_API_TOKEN": ""}), \
             self.assertLogs("aether.oauth", level="WARNING") as captured:
            await middleware(scope, None, send)

        self.assertIn("reason=missing_authorization_header", captured.output[0])
        self.assertNotIn("Bearer ", captured.output[0])
        start = next(message for message in sent if message["type"] == "http.response.start")
        self.assertEqual(start["status"], 401)

    async def test_invalid_bearer_logs_only_verification_reason_code(self):
        async def downstream(scope, receive, send):
            self.fail("invalid bearer must not be dispatched")

        sent = []
        async def send(message):
            sent.append(message)

        middleware = server.BearerAuthMiddleware(downstream)
        scope = {
            "type": "http",
            "path": "/mcp",
            "headers": [(b"authorization", b"Bearer do-not-log-this-token")],
            "state": {},
        }

        with patch.dict("os.environ", {"MCP_API_TOKEN": ""}), \
             patch.object(
                 server, "verify_access_token",
                 side_effect=server.OAuthVerificationError(
                     "signature rejected", "jwt_signature_invalid"
                 ),
             ), \
             self.assertLogs("aether.oauth", level="WARNING") as captured:
            await middleware(scope, None, send)

        self.assertIn("reason=jwt_signature_invalid", captured.output[0])
        self.assertNotIn("do-not-log-this-token", captured.output[0])
        start = next(message for message in sent if message["type"] == "http.response.start")
        self.assertEqual(start["status"], 401)

    async def test_legacy_mcp_bearer_remains_supported(self):
        dispatched = []

        async def downstream(scope, receive, send):
            dispatched.append(True)

        middleware = server.BearerAuthMiddleware(downstream)
        scope = {
            "type": "http",
            "path": "/mcp",
            "headers": [(b"authorization", b"Bearer legacy-mcp-token")],
            "state": {},
        }

        with patch.dict("os.environ", {"MCP_API_TOKEN": "legacy-mcp-token"}), \
             patch.object(server, "verify_access_token") as verify:
            await middleware(scope, None, None)

        self.assertEqual(dispatched, [True])
        verify.assert_not_called()


if __name__ == "__main__":
    unittest.main()
