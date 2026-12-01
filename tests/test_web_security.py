"""Unit tests for web session encryption and role-to-page policy."""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from cryptography.fernet import Fernet
from backend.permissions import permissions_for
from backend.settings import Settings
from backend.session_store import SessionConfigurationError, SessionStore, decrypt_sql_password, encrypt_sql_password
from database.connection import Database

class BookstoreEnvironmentTests(unittest.TestCase):
    @patch.dict(os.environ, {
        "BOOKSTORE_REDIS_URL": "redis://redis-host:6379/3",
        "BOOKSTORE_SESSION_ENCRYPTION_KEY": "fernet-key",
        "BOOKSTORE_SESSION_COOKIE": "custom_session",
        "BOOKSTORE_CSRF_COOKIE": "custom_csrf",
        "BOOKSTORE_SESSION_IDLE_SECONDS": "900",
        "BOOKSTORE_SESSION_ABSOLUTE_SECONDS": "7200",
        "BOOKSTORE_COOKIE_SECURE": "true",
        "BOOKSTORE_WEB_ALLOWED_ORIGINS": "https://example.test, https://admin.example.test",
    }, clear=True)
    def test_backend_reads_bookstore_environment_names(self):
        settings = Settings.from_env()
        self.assertEqual(settings.redis_url, "redis://redis-host:6379/3")
        self.assertEqual(settings.session_encryption_key, "fernet-key")
        self.assertEqual(settings.session_cookie_name, "custom_session")
        self.assertEqual(settings.csrf_cookie_name, "custom_csrf")
        self.assertEqual(settings.session_idle_seconds, 900)
        self.assertEqual(settings.session_absolute_seconds, 7200)
        self.assertTrue(settings.cookie_secure)
        self.assertEqual(settings.allowed_origins, ("https://example.test", "https://admin.example.test"))

    @patch.dict(os.environ, {
        "BOOKSTORE_SQL_SERVER": "sql-host",
        "BOOKSTORE_SQL_DATABASE": "BookstoreTest",
        "BOOKSTORE_SQL_DRIVER": "Test ODBC Driver",
        "BOOKSTORE_SQL_ENCRYPT": "no",
        "BOOKSTORE_TRUST_SERVER_CERTIFICATE": "no",
    }, clear=True)
    def test_database_reads_bookstore_sql_environment_names(self):
        database = Database()
        self.assertEqual(database.server, "sql-host")
        self.assertEqual(database.database, "BookstoreTest")
        self.assertEqual(database.driver, "Test ODBC Driver")
        self.assertEqual(database.encrypt, "no")
        self.assertEqual(database.trust_server_certificate, "no")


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
        self.assertTrue(self.redis.setex.call_args.args[0].startswith("bookstore:web:session:"))
    def test_rate_limit_checks_existing_failures_without_incrementing(self):
        self.redis.get.return_value = "5"
        self.assertTrue(self.store.is_login_rate_limited("NV001", "127.0.0.1"))
        key = self.store._failure_key("NV001", "127.0.0.1")
        self.assertTrue(key.startswith("bookstore:web:login-failures:"))
        self.redis.incr.assert_not_called()

if __name__ == "__main__": unittest.main()
