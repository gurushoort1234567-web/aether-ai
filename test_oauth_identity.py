import os
import tempfile
import unittest

from agent_core import (
    _connect,
    create_profile,
    get_oauth_linked_profile,
    create_oauth_pairing_challenge,
    redeem_oauth_pairing_challenge,
)


class OAuthIdentityLookupTests(unittest.TestCase):
    def setUp(self):
        handle, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_unlinked_subject_fails_closed(self):
        profile = create_profile("OAuth Test User", db_path=self.db_path)
        result = get_oauth_linked_profile(
            "https://issuer.example/auth",
            "subject-not-linked",
            db_path=self.db_path,
        )
        self.assertIsNone(result)
        self.assertTrue(profile["user_id"])

    def test_explicit_issuer_subject_mapping_resolves_only_target_profile(self):
        first = create_profile("First Profile", db_path=self.db_path)
        second = create_profile("Second Profile", db_path=self.db_path)
        with _connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO oauth_identity_links
                    (issuer, subject, user_id, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    "https://issuer.example/auth",
                    "subject-first",
                    first["user_id"],
                    "2026-12-27T00:00:00+00:00",
                ),
            )

        linked = get_oauth_linked_profile(
            "https://issuer.example/auth",
            "subject-first",
            db_path=self.db_path,
        )
        other_subject = get_oauth_linked_profile(
            "https://issuer.example/auth",
            "subject-second",
            db_path=self.db_path,
        )
        other_issuer = get_oauth_linked_profile(
            "https://other-issuer.example/auth",
            "subject-first",
            db_path=self.db_path,
        )
        self.assertEqual(linked["user_id"], first["user_id"])
        self.assertNotEqual(linked["user_id"], second["user_id"])
        self.assertIsNone(other_subject)
        self.assertIsNone(other_issuer)


    def test_pairing_challenge_links_verified_subject_once(self):
        profile = create_profile("Pairing Profile", db_path=self.db_path)
        created = create_oauth_pairing_challenge(
            profile["user_id"], db_path=self.db_path
        )
        self.assertTrue(created["single_use"])
        self.assertEqual(created["expires_in_seconds"], 600)
        with _connect(self.db_path) as conn:
            stored = conn.execute(
                "SELECT challenge_hash FROM oauth_pairing_challenges"
            ).fetchone()
        self.assertNotEqual(stored["challenge_hash"], created["challenge"])

        result = redeem_oauth_pairing_challenge(
            "https://issuer.example/auth",
            "neon-subject-pairing",
            created["challenge"],
            db_path=self.db_path,
        )
        self.assertTrue(result["linked"])
        linked = get_oauth_linked_profile(
            "https://issuer.example/auth",
            "neon-subject-pairing",
            db_path=self.db_path,
        )
        self.assertEqual(linked["user_id"], profile["user_id"])

        with self.assertRaisesRegex(ValueError, "invalid, expired, or already used"):
            redeem_oauth_pairing_challenge(
                "https://issuer.example/auth",
                "another-subject",
                created["challenge"],
                db_path=self.db_path,
            )

    def test_expired_pairing_challenge_is_rejected(self):
        profile = create_profile("Expired Pairing Profile", db_path=self.db_path)
        created = create_oauth_pairing_challenge(
            profile["user_id"], db_path=self.db_path
        )
        with _connect(self.db_path) as conn:
            conn.execute(
                """UPDATE oauth_pairing_challenges
                   SET expires_at = '2000-01-01T00:00:00+00:00'
                   WHERE challenge_hash = (
                       SELECT challenge_hash FROM oauth_pairing_challenges LIMIT 1
                   )"""
            )
        with self.assertRaisesRegex(ValueError, "invalid, expired, or already used"):
            redeem_oauth_pairing_challenge(
                "https://issuer.example/auth",
                "expired-subject",
                created["challenge"],
                db_path=self.db_path,
            )

    def test_oauth_subject_cannot_be_relinked_to_another_profile(self):
        first = create_profile("First Pairing Profile", db_path=self.db_path)
        second = create_profile("Second Pairing Profile", db_path=self.db_path)
        first_challenge = create_oauth_pairing_challenge(
            first["user_id"], db_path=self.db_path
        )
        second_challenge = create_oauth_pairing_challenge(
            second["user_id"], db_path=self.db_path
        )
        redeem_oauth_pairing_challenge(
            "https://issuer.example/auth",
            "fixed-oauth-subject",
            first_challenge["challenge"],
            db_path=self.db_path,
        )
        with self.assertRaisesRegex(ValueError, "already linked"):
            redeem_oauth_pairing_challenge(
                "https://issuer.example/auth",
                "fixed-oauth-subject",
                second_challenge["challenge"],
                db_path=self.db_path,
            )
        linked = get_oauth_linked_profile(
            "https://issuer.example/auth",
            "fixed-oauth-subject",
            db_path=self.db_path,
        )
        self.assertEqual(linked["user_id"], first["user_id"])
        self.assertNotEqual(linked["user_id"], second["user_id"])

    def test_pairing_rejects_invalid_identity_and_short_challenge(self):
        with self.assertRaisesRegex(ValueError, "invalid"):
            redeem_oauth_pairing_challenge(
                "http://issuer.example/auth",
                "subject",
                "too-short",
                db_path=self.db_path,
            )



if __name__ == "__main__":
    unittest.main()
