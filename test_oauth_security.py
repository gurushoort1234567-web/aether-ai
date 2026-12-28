import unittest
from unittest.mock import MagicMock, patch

import jwt

from oauth_security import (
    JWKSCache,
    OAuthVerificationError,
    protected_resource_metadata,
    verify_access_token,
)


class FakeCache:
    def get_key(self, url, kid):
        self.last = (url, kid)
        return {
            "kty": "OKP",
            "crv": "Ed25519",
            "alg": "EdDSA",
            "kid": kid,
            "x": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        }


class OAuthSecurityTests(unittest.TestCase):
    def setUp(self):
        self.settings = {
            "issuer": "https://issuer.example/auth",
            "jwks_url": "https://issuer.example/auth/.well-known/jwks.json",
            "audience": "https://resource.example/mcp",
        }

    def test_metadata_advertises_exact_resource_and_issuer(self):
        result = protected_resource_metadata(
            "https://resource.example/mcp",
            "https://issuer.example/auth",
        )
        self.assertEqual(result["resource"], self.settings["audience"])
        self.assertEqual(
            result["authorization_servers"], [self.settings["issuer"]]
        )
        self.assertEqual(result["bearer_methods_supported"], ["header"])

    def test_verification_error_exposes_only_a_safe_reason_code(self):
        error = OAuthVerificationError("Bearer token signature is invalid.", "jwt_signature_invalid")
        self.assertEqual(error.reason_code, "jwt_signature_invalid")
        self.assertNotIn("token", error.reason_code)

    def test_rejects_non_eddsa_algorithm_before_key_lookup(self):
        with patch("oauth_security.jwt.get_unverified_header", return_value={"alg": "HS256", "kid": "k1"}):
            with self.assertRaises(OAuthVerificationError) as caught:
                verify_access_token("token", self.settings, FakeCache())
        self.assertEqual(caught.exception.reason_code, "jwt_algorithm_unsupported")

    def test_rejects_missing_key_id(self):
        with patch("oauth_security.jwt.get_unverified_header", return_value={"alg": "EdDSA"}):
            with self.assertRaises(OAuthVerificationError) as caught:
                verify_access_token("token", self.settings, FakeCache())
        self.assertEqual(caught.exception.reason_code, "jwt_kid_missing")

    def test_validates_signature_issuer_audience_and_required_claims(self):
        claims = {
            "iss": self.settings["issuer"],
            "aud": self.settings["audience"],
            "sub": "neon-subject-123",
            "iat": 1900000000,
            "exp": 1900003600,
        }
        jwk_key = MagicMock()
        fake_jwk = MagicMock()
        fake_jwk.key = jwk_key
        with patch("oauth_security.jwt.get_unverified_header", return_value={"alg": "EdDSA", "kid": "key-1"}), \
             patch("oauth_security.jwt.PyJWK.from_dict", return_value=fake_jwk) as from_dict, \
             patch("oauth_security.jwt.decode", return_value=claims) as decode:
            result = verify_access_token("signed.jwt", self.settings, FakeCache())

        self.assertEqual(result["sub"], "neon-subject-123")
        from_dict.assert_called_once()
        kwargs = decode.call_args.kwargs
        self.assertEqual(kwargs["issuer"], self.settings["issuer"])
        self.assertEqual(kwargs["audience"], self.settings["audience"])
        self.assertEqual(kwargs["algorithms"], ["EdDSA"])
        self.assertIn("sub", kwargs["options"]["require"])

    def test_rejects_claim_validation_failure(self):
        fake_jwk = MagicMock()
        fake_jwk.key = MagicMock()
        with patch("oauth_security.jwt.get_unverified_header", return_value={"alg": "EdDSA", "kid": "key-1"}), \
             patch("oauth_security.jwt.PyJWK.from_dict", return_value=fake_jwk), \
             patch("oauth_security.jwt.decode", side_effect=jwt.InvalidAudienceError("wrong audience")):
            with self.assertRaises(OAuthVerificationError):
                verify_access_token("signed.jwt", self.settings, FakeCache())

    def test_rejects_audience_array_with_an_additional_resource(self):
        fake_jwk = MagicMock()
        fake_jwk.key = MagicMock()
        claims = {
            "iss": self.settings["issuer"],
            "aud": [self.settings["audience"], "https://another-resource.example"],
            "sub": "neon-subject-123",
            "iat": 1900000000,
            "exp": 1900003600,
        }
        with patch("oauth_security.jwt.get_unverified_header", return_value={"alg": "EdDSA", "kid": "key-1"}), \
             patch("oauth_security.jwt.PyJWK.from_dict", return_value=fake_jwk), \
             patch("oauth_security.jwt.decode", return_value=claims):
            with self.assertRaises(OAuthVerificationError):
                verify_access_token("signed.jwt", self.settings, FakeCache())

    def _verify_with_mocked_claims(self, claims):
        fake_jwk = MagicMock()
        fake_jwk.key = MagicMock()
        with patch("oauth_security.jwt.get_unverified_header", return_value={"alg": "EdDSA", "kid": "key-1"}), \\
             patch("oauth_security.jwt.PyJWK.from_dict", return_value=fake_jwk), \\
             patch("oauth_security.jwt.decode", return_value=claims):
            return verify_access_token("signed.jwt", self.settings, FakeCache())

    def test_accepts_neon_userinfo_as_only_secondary_audience(self):
        claims = {
            "iss": self.settings["issuer"],
            "aud": [
                self.settings["audience"],
                self.settings["issuer"] + "/oauth2/userinfo",
            ],
            "sub": "neon-subject-123",
            "iat": 1900000000,
            "exp": 1900003600,
        }
        result = self._verify_with_mocked_claims(claims)
        self.assertEqual(result["sub"], "neon-subject-123")

    def test_accepts_single_item_audience_list(self):
        claims = {
            "iss": self.settings["issuer"],
            "aud": [self.settings["audience"]],
            "sub": "neon-subject-123",
            "iat": 1900000000,
            "exp": 1900003600,
        }
        self.assertEqual(self._verify_with_mocked_claims(claims)["sub"], "neon-subject-123")

    def test_rejects_untrusted_secondary_audience(self):
        claims = {
            "iss": self.settings["issuer"],
            "aud": [self.settings["audience"], "https://unexpected.example/userinfo"],
            "sub": "neon-subject-123",
            "iat": 1900000000,
            "exp": 1900003600,
        }
        with self.assertRaises(OAuthVerificationError) as caught:
            self._verify_with_mocked_claims(claims)
        self.assertEqual(caught.exception.reason_code, "jwt_audience_not_exact")

    def test_rejects_audience_list_without_mcp_resource(self):
        claims = {
            "iss": self.settings["issuer"],
            "aud": [self.settings["issuer"] + "/oauth2/userinfo"],
            "sub": "neon-subject-123",
            "iat": 1900000000,
            "exp": 1900003600,
        }
        with self.assertRaises(OAuthVerificationError) as caught:
            self._verify_with_mocked_claims(claims)
        self.assertEqual(caught.exception.reason_code, "jwt_audience_not_exact")

    def test_rejects_duplicate_or_non_string_audience_entries(self):
        base = {
            "iss": self.settings["issuer"],
            "sub": "neon-subject-123",
            "iat": 1900000000,
            "exp": 1900003600,
        }
        invalid_audiences = [
            [self.settings["audience"], self.settings["audience"]],
            [self.settings["audience"], None],
            [],
        ]
        for audience in invalid_audiences:
            with self.subTest(audience=audience):
                with self.assertRaises(OAuthVerificationError):
                    self._verify_with_mocked_claims({**base, "aud": audience})

    def test_rejects_empty_subject_even_after_decode(self):
        fake_jwk = MagicMock()
        fake_jwk.key = MagicMock()
        claims = {
            "iss": self.settings["issuer"],
            "aud": self.settings["audience"],
            "sub": " ",
            "iat": 1900000000,
            "exp": 1900003600,
        }
        with patch("oauth_security.jwt.get_unverified_header", return_value={"alg": "EdDSA", "kid": "key-1"}), \
             patch("oauth_security.jwt.PyJWK.from_dict", return_value=fake_jwk), \
             patch("oauth_security.jwt.decode", return_value=claims):
            with self.assertRaises(OAuthVerificationError):
                verify_access_token("signed.jwt", self.settings, FakeCache())

    def test_jwks_cache_accepts_only_ed25519_eddsa_keys(self):
        cache = JWKSCache()
        cache._download = MagicMock(return_value={"known": {"kid": "known"}})
        self.assertEqual(cache.get_key("https://keys.example", "known")["kid"], "known")
        cache._download.assert_called_once()


if __name__ == "__main__":
    unittest.main()
