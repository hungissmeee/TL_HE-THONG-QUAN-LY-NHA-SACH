"""Tests for the process-local session store."""
import json
import os
import unittest
from unittest.mock import patch

from backend.settings import Settings
from backend.session_store import SessionStore


class SessionStoreTests(unittest.TestCase):
    def test_default_employee_session_duration_is_one_week(self):
        with patch.dict(os.environ, {}, clear=True):
            settings = Settings.from_env()
        one_week = 7 * 24 * 60 * 60
        self.assertEqual(settings.session_idle_seconds, one_week)
        self.assertEqual(settings.session_absolute_seconds, one_week)

    def setUp(self):
        self.settings = Settings(
            session_cookie_name="bookstore_session",
            csrf_cookie_name="bookstore_csrf",
            session_idle_seconds=60,
            session_absolute_seconds=300,
            cookie_secure=False,
            allowed_origins=(),
        )
        self.store = SessionStore(self.settings)
        self.principal = {"user": {"username": "NV001"}, "permissions": ["home"]}

    def test_persistent_json_omits_login_without_changing_live_principal(self):
        self.principal["user"]["role"] = "Quản lý"
        payload = json.loads(self.store._principal_json(self.principal))
        self.assertEqual(payload, {"user": {"role": "Quản lý"}, "permissions": ["home"]})
        self.assertEqual(self.principal["user"]["username"], "NV001")

    def test_create_password_change_and_revoke(self):
        sid, csrf, record = self.store.create("NV001", "secret", self.principal)
        self.assertTrue(sid)
        self.assertTrue(csrf)
        self.assertEqual(record["sql_password"], "secret")
        self.store.rotate_sql_password(sid, record, "new-secret", self.principal)
        self.assertEqual(self.store.load(sid)["sql_password"], "new-secret")
        self.store.revoke(sid)
        self.assertIsNone(self.store.load(sid))

    def test_password_rotation_only_revokes_other_sessions_of_the_same_employee(self):
        current, _, record = self.store.create("NV001", "old", self.principal)
        other, _, _ = self.store.create("nv001", "old", self.principal)
        independent, _, _ = self.store.create("NV002", "other", {"user": {"username": "NV002"}})
        self.store.rotate_sql_password(current, record, "new", self.principal)
        self.assertIsNone(self.store.load(other))
        self.assertIsNotNone(self.store.load(independent))
        self.assertEqual(self.store.load(current)["sql_password"], "new")

    def test_checking_peer_does_not_extend_its_session(self):
        with patch("backend.session_store.time.time", return_value=1000):
            sid, _, _ = self.store.create("NV001", "secret", self.principal)
        with patch("backend.session_store.time.time", return_value=1059):
            self.assertTrue(self.store.is_active(sid))
        with patch("backend.session_store.time.time", return_value=1060):
            self.assertFalse(self.store.is_active(sid))
            self.assertIsNone(self.store.load(sid))

    def test_idle_timeout_expires_session(self):
        with patch("backend.session_store.time.time", return_value=1000):
            sid, _, _ = self.store.create("NV001", "secret", self.principal)
        with patch("backend.session_store.time.time", return_value=1060):
            self.assertIsNone(self.store.load(sid))

    def test_absolute_timeout_expires_session(self):
        long_settings = Settings(
            session_cookie_name="bookstore_session",
            csrf_cookie_name="bookstore_csrf",
            session_idle_seconds=600,
            session_absolute_seconds=300,
            cookie_secure=False,
            allowed_origins=(),
        )
        store = SessionStore(long_settings)
        with patch("backend.session_store.time.time", return_value=1000):
            sid, _, _ = store.create("NV001", "secret", self.principal)
        with patch("backend.session_store.time.time", return_value=1299):
            self.assertIsNotNone(store.load(sid))
        with patch("backend.session_store.time.time", return_value=1300):
            self.assertIsNone(store.load(sid))

    def test_failed_login_counter_resets_after_one_minute(self):
        with patch("backend.session_store.time.time", return_value=1000):
            for _ in range(5):
                self.store.register_login_failure("NV001", "127.0.0.1")
            self.assertTrue(
                self.store.is_login_rate_limited("NV001", "127.0.0.1")
            )
        with patch("backend.session_store.time.time", return_value=1061):
            self.assertFalse(
                self.store.is_login_rate_limited("NV001", "127.0.0.1")
            )


if __name__ == "__main__":
    unittest.main()
