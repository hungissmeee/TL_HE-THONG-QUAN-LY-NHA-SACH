"""Security/configuration tests for the web backend without external session services."""
import os
import unittest
from unittest.mock import patch

from backend.permissions import permissions_for
from backend.settings import Settings
from backend.session_store import SessionStore
from database.connection import Database


class BookstoreEnvironmentTests(unittest.TestCase):
    @patch.dict(os.environ, {
        "BOOKSTORE_SESSION_COOKIE": "custom_session",
        "BOOKSTORE_CSRF_COOKIE": "custom_csrf",
        "BOOKSTORE_SESSION_IDLE_SECONDS": "900",
        "BOOKSTORE_SESSION_ABSOLUTE_SECONDS": "7200",
        "BOOKSTORE_COOKIE_SECURE": "true",
        "BOOKSTORE_WEB_ALLOWED_ORIGINS": "https://example.test, https://admin.example.test",
    }, clear=True)
    def test_backend_reads_bookstore_session_environment_names(self):
        settings = Settings.from_env()
        self.assertEqual(settings.session_cookie_name, "custom_session")
        self.assertEqual(settings.csrf_cookie_name, "custom_csrf")
        self.assertEqual(settings.session_idle_seconds, 900)
        self.assertEqual(settings.session_absolute_seconds, 7200)
        self.assertTrue(settings.cookie_secure)
        self.assertEqual(
            settings.allowed_origins,
            ("https://example.test", "https://admin.example.test"),
        )
        self.assertFalse(hasattr(settings, "redis_url"))
        self.assertFalse(hasattr(settings, "session_encryption_key"))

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


class PermissionPolicyTests(unittest.TestCase):
    def test_admin_receives_all_pages(self):
        self.assertIn("employees", permissions_for("ADMIN", "Quản trị hệ thống"))
        self.assertIn("report_center", permissions_for("admin", "Quản trị hệ thống"))

    def test_cashier_receives_only_sales_and_shift_pages(self):
        self.assertEqual(
            permissions_for("NV001", "Thu ngân"),
            ["home", "invoices", "products", "shifts"],
        )

    def test_staff_permissions_follow_job_responsibilities(self):
        cases = (
            ("Quản lý", {"invoices", "report_center", "online_orders", "chat"}, {"employees"}),
            ("Nhân viên kho", {"imports", "suppliers", "online_orders", "chat"}, {"invoices", "report_center", "employees"}),
            ("Kế toán", {"report_center", "returns"}, {"promotions", "employees", "online_orders", "chat"}),
        )
        for role, allowed, denied in cases:
            with self.subTest(role=role):
                pages = set(permissions_for("NV001", role))
                self.assertTrue(allowed <= pages)
                self.assertFalse(denied & pages)

    def test_unknown_role_is_restricted_to_home(self):
        self.assertEqual(permissions_for("NV001", "Vai trò lạ"), ["home"])


class InMemorySessionSecurityTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(
            session_cookie_name="bookstore_session",
            csrf_cookie_name="bookstore_csrf",
            session_idle_seconds=1800,
            session_absolute_seconds=28800,
            cookie_secure=False,
            allowed_origins=(),
        )
        self.store = SessionStore(self.settings)
        self.principal = {
            "user": {"username": "NV001"},
            "permissions": ["home"],
        }

    def test_session_keeps_password_only_in_server_memory(self):
        session_id, csrf_token, record = self.store.create(
            "NV001", "plain-secret", self.principal
        )
        self.assertTrue(session_id)
        self.assertTrue(csrf_token)
        self.assertEqual(record["sql_password"], "plain-secret")
        self.assertEqual(self.store.load(session_id)["sql_password"], "plain-secret")

    def test_sessions_are_not_shared_between_store_instances(self):
        session_id, _, _ = self.store.create(
            "NV001", "plain-secret", self.principal
        )
        another_process_store = SessionStore(self.settings)
        self.assertIsNone(another_process_store.load(session_id))

    def test_login_rate_limit_uses_username_and_ip(self):
        for _ in range(5):
            self.store.register_login_failure("NV001", "127.0.0.1")
        self.assertTrue(self.store.is_login_rate_limited("NV001", "127.0.0.1"))
        self.assertFalse(self.store.is_login_rate_limited("NV001", "127.0.0.2"))


if __name__ == "__main__":
    unittest.main()
