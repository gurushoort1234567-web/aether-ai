import os
import tempfile
import unittest

from agent_core import (
    _connect,
    create_profile,
    get_oauth_linked_profile,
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


if __name__ == "__main__":
    unittest.main()
