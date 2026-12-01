"""Unit tests for web session encryption and role-to-page policy."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from cryptography.fernet import Fernet
from backend.permissions import permissions_for
from backend.session_store import SessionConfigurationError, SessionStore, decrypt_sql_password, encrypt_sql_password

class SessionEncryptionTests(unittest.TestCase):
    def setUp(self): self.key = Fernet.generate_key().decode("ascii")
    def test_password_round_trip(self):
        encrypted = encrypt_sql_password("p@ssword-秘密", self.key)
        self.assertNotEqual(encrypted, "p@ssword-秘密")
        self.assertEqual(decrypt_sql_password(encrypted, self.key), "p@ssword-秘密")
    def test_missing_encryption_key_is_rejected(self):
        with self.assertRaises(SessionConfigurationError): encrypt_sql_password("secret", "")
    def test_wrong_key_cannot_decrypt_password(self):
        encrypted = encrypt_sql_password("secret", self.key)
        with self.assertRaises(SessionConfigurationError): decrypt_sql_password(encrypted, Fernet.generate_key().decode("ascii"))

class PermissionPolicyTests(unittest.TestCase):
    def test_admin_receives_all_pages(self):
        self.assertIn("employees", permissions_for("ADMIN", "Quản trị hệ thống"))
        self.assertIn("report_center", permissions_for("admin", "Quản trị hệ thống"))
    def test_cashier_receives_only_desktop_allowed_pages(self):
        self.assertEqual(permissions_for("NV001", "Thu ngân"), ["home", "invoices", "products", "shifts"])
    def test_unknown_role_is_restricted_to_home(self):
        self.assertEqual(permissions_for("NV001", "Vai trò lạ"), ["home"])

class SessionStoreTests(unittest.TestCase):
    def setUp(self):
        self.key = Fernet.generate_key().decode("ascii")
        self.redis = Mock()
        self.settings = SimpleNamespace(session_encryption_key=self.key, session_idle_seconds=1800, session_absolute_seconds=28800)
        self.store = SessionStore(self.redis, self.settings)
    def test_session_stores_encrypted_password_not_plaintext(self):
        session_id, csrf_token, record = self.store.create("NV001", "plain-secret", {"user": {"username": "NV001"}, "permissions": ["home"]})
        self.assertTrue(session_id)
        self.assertTrue(csrf_token)
        self.assertNotIn("plain-secret", record["encrypted_sql_password"])
        self.assertEqual(decrypt_sql_password(record["encrypted_sql_password"], self.key), "plain-secret")
        self.redis.setex.assert_called_once()
    def test_rate_limit_checks_existing_failures_without_incrementing(self):
        self.redis.get.return_value = "5"
        self.assertTrue(self.store.is_login_rate_limited("NV001", "127.0.0.1"))
        self.redis.incr.assert_not_called()

if __name__ == "__main__": unittest.main()
