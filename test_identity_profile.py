import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from agent_core import (
    create_profile,
    authenticate_profile,
    get_profile,
    update_profile,
    rotate_profile_token,
    bootstrap_first_admin,
    recover_existing_admin_token,
    set_existing_admin_token,
)


class IdentityProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = str(Path(self.temp_dir.name) / "profiles.sqlite3")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_create_profile_and_authenticate(self):
        created = create_profile("Gurjeet", self.db)

        self.assertTrue(created["user_id"])
        self.assertTrue(created["access_token"])
        self.assertNotIn("access_token", authenticate_profile(
            created["access_token"], self.db
        ) or {})

    def test_each_profile_has_separate_identity(self):
        first = create_profile("User One", self.db)
        second = create_profile("User Two", self.db)

        self.assertNotEqual(first["user_id"], second["user_id"])
        self.assertNotEqual(first["access_token"], second["access_token"])

        first_profile = authenticate_profile(first["access_token"], self.db)
        second_profile = authenticate_profile(second["access_token"], self.db)

        self.assertEqual(first_profile["user_id"], first["user_id"])
        self.assertEqual(second_profile["user_id"], second["user_id"])

    def test_raw_access_token_is_not_stored(self):
        created = create_profile("Gurjeet", self.db)

        with sqlite3.connect(self.db) as conn:
            rows = conn.execute(
                "SELECT * FROM users"
            ).fetchall()

        stored_text = repr(rows)
        self.assertNotIn(created["access_token"], stored_text)

    def test_profile_nicknames_are_independent(self):
        first = create_profile("User One", self.db)
        second = create_profile("User Two", self.db)

        update_profile(
            first["user_id"],
            user_nickname="Captain",
            ai_nickname="Aether",
            db_path=self.db,
        )
        update_profile(
            second["user_id"],
            user_nickname="Player",
            ai_nickname="Nova",
            db_path=self.db,
        )

        first_profile = get_profile(first["user_id"], self.db)
        second_profile = get_profile(second["user_id"], self.db)

        self.assertEqual(first_profile["user_nickname"], "Captain")
        self.assertEqual(first_profile["ai_nickname"], "Aether")
        self.assertEqual(second_profile["user_nickname"], "Player")
        self.assertEqual(second_profile["ai_nickname"], "Nova")

    def test_nickname_rejects_non_string_values(self):
        profile = create_profile("Type Test", self.db)
        for invalid in (123, ["Captain"], {"name": "Captain"}):
            with self.subTest(value=invalid):
                with self.assertRaisesRegex(ValueError, "Nicknames must be strings"):
                    update_profile(profile["user_id"], user_nickname=invalid, db_path=self.db)

    def test_nickname_rejects_more_than_40_characters(self):
        profile = create_profile("Length Test", self.db)
        with self.assertRaisesRegex(ValueError, "40 characters or fewer"):
            update_profile(profile["user_id"], user_nickname="A" * 41, db_path=self.db)

    def test_nickname_accepts_exactly_40_characters(self):
        profile = create_profile("Length Test", self.db)
        nickname = "A" * 40
        result = update_profile(profile["user_id"], user_nickname=nickname, db_path=self.db)
        self.assertEqual(result["user_nickname"], nickname)

    def test_nickname_trims_extra_whitespace(self):
        profile = create_profile("Whitespace Test", self.db)
        result = update_profile(profile["user_id"], user_nickname="  Captain   Nova  ", db_path=self.db)
        self.assertEqual(result["user_nickname"], "Captain Nova")


    def test_token_rotation_invalidates_previous_token(self):
        created = create_profile("Rotation Test", self.db)

        rotated = rotate_profile_token(created["user_id"], self.db)

        self.assertTrue(rotated["token_rotated"])
        self.assertTrue(rotated["previous_token_revoked"])
        self.assertNotEqual(created["access_token"], rotated["access_token"])
        self.assertIsNone(authenticate_profile(created["access_token"], self.db))
        profile = authenticate_profile(rotated["access_token"], self.db)
        self.assertEqual(profile["user_id"], created["user_id"])
        self.assertEqual(profile["role"], "user")

    def test_rotated_raw_token_is_not_stored(self):
        created = create_profile("Rotation Storage Test", self.db)
        rotated = rotate_profile_token(created["user_id"], self.db)

        with sqlite3.connect(self.db) as conn:
            rows = conn.execute("SELECT * FROM users").fetchall()

        self.assertNotIn(rotated["access_token"], repr(rows))

    def test_rotation_rejects_unknown_profile(self):
        with self.assertRaisesRegex(ValueError, "profile not found"):
            rotate_profile_token("missing-profile", self.db)

    def test_invalid_token_is_rejected(self):
        self.assertIsNone(authenticate_profile("invalid-token", self.db))


    def test_admin_recovery_preserves_existing_identity_and_revokes_old_token(self):
        secret = "test-bootstrap-secret"
        with patch.dict("os.environ", {"AETHER_ADMIN_BOOTSTRAP_SECRET": secret}):
            admin = bootstrap_first_admin("Original Admin", secret, self.db)
            recovered = recover_existing_admin_token(secret, self.db)
        self.assertEqual(recovered["user_id"], admin["user_id"])
        self.assertEqual(recovered["role"], "admin")
        self.assertTrue(recovered["token_rotated"])
        self.assertTrue(recovered["previous_token_revoked"])
        self.assertIsNone(authenticate_profile(admin["access_token"], self.db))
        profile = authenticate_profile(recovered["access_token"], self.db)
        self.assertEqual(profile["user_id"], admin["user_id"])
        self.assertEqual(profile["role"], "admin")

    def test_admin_recovery_rejects_wrong_bootstrap_secret(self):
        with patch.dict("os.environ", {"AETHER_ADMIN_BOOTSTRAP_SECRET": "correct-secret"}):
            with self.assertRaisesRegex(ValueError, "Invalid or missing"):
                recover_existing_admin_token("wrong-secret", self.db)

    def test_admin_recovery_requires_exactly_one_existing_admin(self):
        with patch.dict("os.environ", {"AETHER_ADMIN_BOOTSTRAP_SECRET": "correct-secret"}):
            with self.assertRaisesRegex(ValueError, "exactly one existing admin"):
                recover_existing_admin_token("correct-secret", self.db)


    def test_client_generated_admin_token_is_saved_and_retry_safe(self):
        secret = "test-bootstrap-secret"
        replacement = "locally-generated-test-token-0123456789"
        with patch.dict("os.environ", {"AETHER_ADMIN_BOOTSTRAP_SECRET": secret}):
            admin = bootstrap_first_admin("Original Admin", secret, self.db)
            first = set_existing_admin_token(secret, replacement, self.db)
            second = set_existing_admin_token(secret, replacement, self.db)

        self.assertTrue(first["token_set"])
        self.assertTrue(first["retry_safe"])
        self.assertEqual(first, second)
        self.assertIsNone(authenticate_profile(admin["access_token"], self.db))
        profile = authenticate_profile(replacement, self.db)
        self.assertEqual(profile["user_id"], admin["user_id"])
        self.assertEqual(profile["role"], "admin")

    def test_client_generated_admin_token_rejects_invalid_secret_or_token(self):
        with patch.dict("os.environ", {"AETHER_ADMIN_BOOTSTRAP_SECRET": "correct-secret"}):
            with self.assertRaisesRegex(ValueError, "Invalid or missing"):
                set_existing_admin_token("wrong-secret", "a" * 40, self.db)
            with self.assertRaisesRegex(ValueError, "32-512"):
                set_existing_admin_token("correct-secret", "short", self.db)

    def test_client_generated_admin_token_requires_exactly_one_admin(self):
        with patch.dict("os.environ", {"AETHER_ADMIN_BOOTSTRAP_SECRET": "correct-secret"}):
            with self.assertRaisesRegex(ValueError, "exactly one existing admin"):
                set_existing_admin_token("correct-secret", "a" * 40, self.db)



if __name__ == "__main__":
    unittest.main()
