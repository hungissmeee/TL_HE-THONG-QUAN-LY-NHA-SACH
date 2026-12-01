"""HTTP-level tests for the authentication/session API using mocked SQL and Redis."""

import json
import unittest
from unittest.mock import Mock, patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.settings import Settings
from backend.session_store import decrypt_sql_password
from backend.sql_identity import IdentityError


class MemoryRedis:
    def __init__(self):
        self.data, self.ttls = {}, {}
    def setex(self, key, seconds, value):
        self.data[key], self.ttls[key] = value, seconds
        return True
    def get(self, key): return self.data.get(key)
    def expire(self, key, seconds):
        if key not in self.data: return False
        self.ttls[key] = seconds
        return True
    def delete(self, key):
        self.ttls.pop(key, None)
        return int(self.data.pop(key, None) is not None)
    def incr(self, key):
        value = int(self.data.get(key, 0)) + 1
        self.data[key] = str(value)
        return value
    def ping(self): return True


class FakeDatabase:
    def __init__(self):
        self.close = Mock()
        self.change_password = Mock()


class WebApiTests(unittest.TestCase):
    def setUp(self):
        self.key = Fernet.generate_key().decode("ascii")
        self.settings = Settings(
            redis_url="redis://unused", session_encryption_key=self.key,
            session_cookie_name="bookstore_session", csrf_cookie_name="bookstore_csrf",
            session_idle_seconds=1800, session_absolute_seconds=28800,
            cookie_secure=False, allowed_origins=("http://localhost:5173",),
        )
        self.redis = MemoryRedis()
        self.app = create_app(self.settings, self.redis)
        self.client = TestClient(self.app)
        self.db = FakeDatabase()
        self.principal = {"user": {"username": "NV001", "employee_code": "NV001", "employee_name": "Nhân viên thử nghiệm", "role": "Thu ngân", "phone": None}, "permissions": ["home", "invoices", "products", "shifts"]}

    def _successful_login(self):
        with patch("backend.app.connect_as_sql_login", return_value=self.db) as connect, patch("backend.app.read_sql_principal", return_value=self.principal):
            response = self.client.post("/api/v1/auth/login", json={"username": "NV001", "password": "correct-password"})
        self.assertEqual(response.status_code, 200, response.text)
        return response, connect

    def test_login_sets_httponly_session_and_never_returns_password(self):
        response, connect = self._successful_login()
        self.assertTrue(response.json()["authenticated"])
        self.assertEqual(response.json()["csrf_cookie_name"], "bookstore_csrf")
        self.assertNotIn("correct-password", response.text)
        self.assertIn("bookstore_session", response.cookies)
        self.assertIn("bookstore_csrf", response.cookies)
        self.assertIn("httponly", response.headers["set-cookie"].casefold())
        connect.assert_called_once_with("NV001", "correct-password")
        self.db.close.assert_called_once()

    def test_configurable_csrf_cookie_name_is_returned_and_accepted(self):
        custom = Settings(
            redis_url="redis://unused", session_encryption_key=self.key,
            session_cookie_name="bookstore_session", csrf_cookie_name="custom_csrf",
            session_idle_seconds=1800, session_absolute_seconds=28800,
            cookie_secure=False, allowed_origins=("http://localhost:5173",),
        )
        client = TestClient(create_app(custom, MemoryRedis()))
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch("backend.app.read_sql_principal", return_value=self.principal):
            response = client.post("/api/v1/auth/login", json={"username": "NV001", "password": "correct-password"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["csrf_cookie_name"], "custom_csrf")
        token = client.cookies.get("custom_csrf")
        logged_out = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": token})
        self.assertEqual(logged_out.status_code, 200, logged_out.text)

    def test_me_reopens_sql_connection_as_same_login(self):
        self._successful_login()
        with patch("backend.app.connect_as_sql_login", return_value=self.db) as connect, patch("backend.app.read_sql_principal", return_value=self.principal):
            response = self.client.get("/api/v1/auth/me")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["user"]["username"], "NV001")
        connect.assert_called_once_with("NV001", "correct-password")
        self.db.close.assert_called()

    def test_logout_requires_csrf_and_revokes_session(self):
        self._successful_login()
        self.assertEqual(self.client.post("/api/v1/auth/logout").status_code, 403)
        csrf = self.client.cookies.get("bookstore_csrf")
        logged_out = self.client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
        self.assertEqual(logged_out.status_code, 200, logged_out.text)
        self.assertFalse(logged_out.json()["authenticated"])
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code, 401)

    def test_login_rejects_unmapped_sql_login_without_creating_session(self):
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch("backend.app.read_sql_principal", side_effect=IdentityError("role mismatch")):
            response = self.client.post("/api/v1/auth/login", json={"username": "NV001", "password": "correct-password"})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("bookstore_session", response.cookies)
        self.assertEqual(self.redis.data, {})

    def test_invalid_sql_password_returns_401_then_rate_limits_after_five(self):
        error = Exception("[28000] Login failed for user 'NV001'. (18456)")
        with patch("backend.app.connect_as_sql_login", side_effect=error):
            responses = [self.client.post("/api/v1/auth/login", json={"username": "NV001", "password": "wrong-password"}) for _ in range(5)]
            limited = self.client.post("/api/v1/auth/login", json={"username": "NV001", "password": "wrong-password"})
        self.assertTrue(all(item.status_code == 401 for item in responses))
        self.assertEqual(limited.status_code, 429)

    def test_disabled_sql_login_revokes_existing_session(self):
        self._successful_login()
        with patch("backend.app.connect_as_sql_login", side_effect=Exception("[28000] Login failed for user 'NV001'. (18470)")):
            response = self.client.get("/api/v1/auth/me")
        self.assertEqual(response.status_code, 401)
        self.assertFalse(any(key.startswith("bookstore:web:session:") for key in self.redis.data))

    def test_csrf_cookie_and_header_must_match(self):
        self._successful_login()
        response = self.client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "incorrect"})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(any(key.startswith("bookstore:web:session:") for key in self.redis.data))

    def test_change_password_updates_encrypted_session_credential(self):
        self._successful_login()
        session_id = self.client.cookies.get("bookstore_session")
        csrf = self.client.cookies.get("bookstore_csrf")
        with patch("backend.app.connect_as_sql_login", return_value=self.db) as connect, patch("backend.app.read_sql_principal", return_value=self.principal):
            response = self.client.post("/api/v1/auth/change-password", headers={"X-CSRF-Token": csrf}, json={"current_password": "correct-password", "new_password": "new-correct-password", "confirm_password": "new-correct-password"})
        self.assertEqual(response.status_code, 200, response.text)
        self.db.change_password.assert_called_once_with("correct-password", "new-correct-password")
        self.assertEqual(connect.call_args_list[-1].args, ("NV001", "new-correct-password"))
        record = json.loads(self.redis.get(f"bookstore:web:session:{session_id}"))
        self.assertEqual(decrypt_sql_password(record["encrypted_sql_password"], self.key), "new-correct-password")

    def test_change_password_rejects_confirmation_mismatch(self):
        self._successful_login()
        csrf = self.client.cookies.get("bookstore_csrf")
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch("backend.app.read_sql_principal", return_value=self.principal):
            response = self.client.post("/api/v1/auth/change-password", headers={"X-CSRF-Token": csrf}, json={"current_password": "correct-password", "new_password": "new-password", "confirm_password": "different-password"})
        self.assertEqual(response.status_code, 422)
        self.db.change_password.assert_not_called()

    def test_health_endpoints(self):
        self.assertEqual(self.client.get("/api/v1/health/live").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/health/ready").status_code, 200)


if __name__ == "__main__":
    unittest.main()
