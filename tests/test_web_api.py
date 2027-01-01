"""HTTP-level tests for the authentication/session API using mocked SQL."""
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.settings import Settings
from backend.session_store import SessionStore
from backend.sql_identity import IdentityError


class FakeDatabase:
    def __init__(self):
        self.close = Mock()
        self.change_password = Mock()


class WebApiTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(
            session_cookie_name="bookstore_session",
            csrf_cookie_name="bookstore_csrf",
            session_idle_seconds=1800,
            session_absolute_seconds=28800,
            cookie_secure=False,
            allowed_origins=("http://localhost:5173",),
        )
        self.session_store = SessionStore(self.settings)
        self.app = create_app(self.settings, self.session_store)
        self.client = TestClient(self.app)
        self.db = FakeDatabase()
        self.principal = {
            "user": {"username": "NV001", "employee_code": "NV001",
                     "employee_name": "Nhân viên thử nghiệm", "role": "Thu ngân",
                     "phone": None},
            "permissions": ["home", "invoices", "products", "shifts"],
        }

    def _successful_login(self):
        with patch("backend.app.connect_as_sql_login", return_value=self.db) as connect, patch(
            "backend.app.read_sql_principal", return_value=self.principal
        ):
            response = self.client.post(
                "/api/v1/auth/login",
                json={"username": "NV001", "password": "correct-password"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        return response, connect

    def test_access_log_uses_server_id_and_route_template_instead_of_customer_data(self):
        with self.assertLogs("bookstore.access", level="INFO") as captured:
            response = self.client.get("/api/v1/storefront/orders/0912345678?vnp_SecureHash=private",
                                       headers={"X-Request-ID": "private-request", "Cookie": "sample=private-cookie"})
            self.client.get("/unmatched/private-path")
        self.assertRegex(response.headers["x-request-id"], r"^[a-f0-9]{32}$")
        logs = "\n".join(captured.output)
        self.assertIn("/api/v1/storefront/orders/{order_code}", logs)
        self.assertIn("complete=1", logs)
        self.assertIn("headers_ms=", logs)
        self.assertNotIn("0912345678", logs)
        self.assertNotIn("private", logs)

    def test_operational_log_preserves_exception_type_without_raw_provider_or_sql_details(self):
        import logging
        from backend.operational_logging import SafeFormatter

        with self.assertLogs("bookstore.web", level="ERROR") as logged:
            try:
                raise RuntimeError("private-address")
            except RuntimeError:
                logging.getLogger("bookstore.web").exception("Store operation failed for %s", "private-phone")
        output = SafeFormatter("%(message)s", use_colors=False).format(logged.records[0])
        self.assertIn("RuntimeError", output)
        self.assertNotIn("private", output)

    def test_login_sets_httponly_session_and_never_returns_password(self):
        response, connect = self._successful_login()
        self.assertTrue(response.json()["authenticated"])
        self.assertEqual(response.json()["csrf_cookie_name"], "bookstore_csrf")
        self.assertNotIn("correct-password", response.text)
        self.assertIn("bookstore_session", response.cookies)
        self.assertIn("bookstore_csrf", response.cookies)
        self.assertIn("httponly", response.headers["set-cookie"].casefold())
        self.assertNotIn("; secure", response.headers["set-cookie"].casefold())
        connect.assert_called_once_with("NV001", "correct-password")
        self.db.close.assert_called_once()

    def test_https_request_sets_secure_session_and_csrf_cookies(self):
        secure_client = TestClient(self.app, base_url="https://testserver")
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", return_value=self.principal
        ):
            response = secure_client.post(
                "/api/v1/auth/login",
                json={"username": "NV001", "password": "correct-password"},
            )

        self.assertEqual(response.status_code, 200, response.text)
        set_cookie = response.headers["set-cookie"].casefold()
        self.assertIn("bookstore_session=", set_cookie)
        self.assertIn("bookstore_csrf=", set_cookie)
        self.assertEqual(set_cookie.count("; secure"), 2)

    def test_configurable_csrf_cookie_name_is_returned_and_accepted(self):
        custom = Settings(
            session_cookie_name="bookstore_session", csrf_cookie_name="custom_csrf",
            session_idle_seconds=1800, session_absolute_seconds=28800,
            cookie_secure=False, allowed_origins=("http://localhost:5173",),
        )
        client = TestClient(create_app(custom, SessionStore(custom)))
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", return_value=self.principal
        ):
            response = client.post(
                "/api/v1/auth/login",
                json={"username": "NV001", "password": "correct-password"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        token = client.cookies.get("custom_csrf")
        self.assertEqual(response.json()["csrf_cookie_name"], "custom_csrf")
        self.assertEqual(
            client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": token}).status_code,
            200,
        )

    def test_me_reopens_sql_connection_as_same_login(self):
        self._successful_login()
        with patch("backend.app.connect_as_sql_login", return_value=self.db) as connect, patch(
            "backend.app.read_sql_principal", return_value=self.principal
        ):
            response = self.client.get("/api/v1/auth/me")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["user"]["username"], "NV001")
        connect.assert_called_once_with("NV001", "correct-password")
        self.db.close.assert_called()

    def test_system_clock_requires_staff_session_and_returns_uncached_vietnam_time(self):
        path = "/api/v1/system/time"
        self.assertEqual(self.client.get(path).status_code, 401)
        self._successful_login()
        now = datetime(2026, 12, 31, 17, 0, 0, 123000)
        with patch.object(self.session_store, "sql_time_for_session", return_value=now) as clock:
            response = self.client.get(path)
            clock.assert_called_once_with(self.client.cookies["bookstore_session"])
            self.assertEqual(response.headers["cache-control"], "no-store")
            stamp = datetime.fromisoformat(response.json()["server_time"])
            self.assertEqual(stamp.utcoffset(), timedelta(hours=7))
            self.assertEqual(stamp.replace(tzinfo=None), now)
            clock.return_value = None
            self.assertEqual(self.client.get(path).status_code, 401)
            clock.side_effect = RuntimeError("database offline")
            with self.assertLogs("bookstore.web", level="ERROR"):
                self.assertEqual(self.client.get(path).status_code, 503)

    def test_logout_requires_csrf_and_revokes_session(self):
        self._successful_login()
        self.assertEqual(self.client.post("/api/v1/auth/logout").status_code, 403)
        csrf = self.client.cookies.get("bookstore_csrf")
        logged_out = self.client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
        self.assertEqual(logged_out.status_code, 200, logged_out.text)
        self.assertFalse(logged_out.json()["authenticated"])
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code, 401)

    def test_login_rejects_unmapped_sql_login_without_creating_session(self):
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", side_effect=IdentityError("role mismatch")
        ):
            response = self.client.post(
                "/api/v1/auth/login",
                json={"username": "NV001", "password": "correct-password"},
            )
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("bookstore_session", response.cookies)
        self.assertEqual(self.session_store._sessions, {})

    def test_staff_login_accepts_correct_password_immediately_after_repeated_failures(self):
        error = Exception("[28000] Login failed for user 'NV001'. (18456)")
        with patch("backend.app.connect_as_sql_login", side_effect=error):
            for _ in range(6):
                response = self.client.post(
                    "/api/v1/auth/login",
                    json={"username": "NV001", "password": "wrong-password"},
                )
                self.assertEqual(response.status_code, 401, response.text)
                self.assertNotIn("bookstore_session", response.cookies)
        response, _ = self._successful_login()
        self.assertTrue(response.json()["authenticated"])

    def test_disabled_sql_login_revokes_existing_session(self):
        self._successful_login()
        session_id = self.client.cookies.get("bookstore_session")
        with patch("backend.app.connect_as_sql_login",
                   side_effect=Exception("[28000] Login failed for user 'NV001'. (18470)")):
            response = self.client.get("/api/v1/auth/me")
        self.assertEqual(response.status_code, 401)
        self.assertIsNone(self.session_store.load(session_id))

    def test_csrf_cookie_and_header_must_match(self):
        self._successful_login()
        session_id = self.client.cookies.get("bookstore_session")
        response = self.client.post("/api/v1/auth/logout",
                                    headers={"X-CSRF-Token": "incorrect"})
        self.assertEqual(response.status_code, 403)
        self.assertIsNotNone(self.session_store.load(session_id))

    def test_change_password_updates_session_credential(self):
        self._successful_login()
        session_id = self.client.cookies.get("bookstore_session")
        csrf = self.client.cookies.get("bookstore_csrf")
        with patch("backend.app.connect_as_sql_login", return_value=self.db) as connect, patch(
            "backend.app.read_sql_principal", return_value=self.principal
        ):
            response = self.client.post(
                "/api/v1/auth/change-password",
                headers={"X-CSRF-Token": csrf},
                json={"current_password": "correct-password",
                      "new_password": "new-correct-password",
                      "confirm_password": "new-correct-password"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.db.change_password.assert_called_once_with("correct-password", "new-correct-password")
        self.assertEqual(connect.call_args_list[-1].args, ("NV001", "new-correct-password"))
        self.assertEqual(
            self.session_store.load(session_id)["sql_password"], "new-correct-password"
        )

    def test_change_password_rejects_confirmation_mismatch(self):
        self._successful_login()
        csrf = self.client.cookies.get("bookstore_csrf")
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", return_value=self.principal
        ):
            response = self.client.post(
                "/api/v1/auth/change-password",
                headers={"X-CSRF-Token": csrf},
                json={"current_password": "correct-password", "new_password": "new-password",
                      "confirm_password": "different-password"},
            )
        self.assertEqual(response.status_code, 422)
        self.db.change_password.assert_not_called()

    def test_invalid_request_fields_return_actionable_vietnamese_validation_detail(self):
        response = self.client.post(
            "/api/v1/auth/login",
            json={"username": "", "password": ""},
        )

        self.assertEqual(response.status_code, 422, response.text)
        detail = response.json()["detail"]
        self.assertIsInstance(detail, str)
        self.assertIn("Vui lòng kiểm tra lại thông tin", detail)
        self.assertIn("Tài khoản", detail)
        self.assertIn("Mật khẩu", detail)
        self.assertNotIn("String should have at least", detail)

    def test_health_endpoints(self):
        self.assertEqual(self.client.get("/api/v1/health/live").status_code, 200)
        ready = self.client.get("/api/v1/health/ready")
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.json()["session_store"], "injected")


if __name__ == "__main__":
    unittest.main()
