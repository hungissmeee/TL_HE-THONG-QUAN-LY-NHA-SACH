import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.online_database import connect_online_database
from backend.online_security import StoreSessionStore

ROOT = Path(__file__).resolve().parents[1]

class OnlineDatabaseSetupTests(unittest.TestCase):
    def test_missing_credentials_fail_before_odbc_connect(self):
        with patch.dict(os.environ, {"BOOKSTORE_ONLINE_SQL_USER":"", "BOOKSTORE_ONLINE_SQL_PASSWORD":""}), patch("backend.online_database.pyodbc.connect") as connect:
            with self.assertRaisesRegex(RuntimeError, "BOOKSTORE_ONLINE_SQL_USER/BOOKSTORE_ONLINE_SQL_PASSWORD"):
                connect_online_database()
            connect.assert_not_called()

    def test_api_returns_actionable_configuration_message(self):
        app = create_app()
        app.state.online_db_factory = lambda: (_ for _ in ()).throw(RuntimeError("missing config"))
        response = TestClient(app).get("/api/v1/storefront/products")
        self.assertEqual(response.status_code, 503)
        self.assertIn("bookhub_online_api", response.json()["detail"])
        self.assertIn("rl_OnlineStoreApi", response.json()["detail"])

    def test_invalid_customer_password_returns_422_not_database_503(self):
        app = create_app()
        connection = Mock()
        app.state.online_db_factory = Mock(return_value=connection)
        app.state.store_sessions = StoreSessionStore()
        client = TestClient(app)

        session = client.get("/api/v1/storefront/session")
        self.assertEqual(session.status_code, 200, session.text)
        csrf = session.json()["csrf_token"]

        response = client.post(
            "/api/v1/storefront/auth/register",
            headers={"X-CSRF-Token": csrf},
            json={
                "full_name": "Test Customer",
                "email": "customer@example.test",
                "phone": "0912345678",
                "password": "short",
            },
        )

        self.assertEqual(response.status_code, 422, response.text)
        self.assertIn("string_too_short", response.text)
        app.state.online_db_factory.assert_called_once()
        connection.close.assert_called_once()

    def test_sql_setup_script_uses_least_privilege_role(self):
        script = (ROOT / "database" / "setup_online_login.sql").read_text(encoding="utf-8")
        self.assertIn("CREATE LOGIN [bookhub_online_api]", script)
        self.assertIn("ALTER ROLE [rl_OnlineStoreApi] ADD MEMBER", script)
        self.assertNotIn("db_owner", script)

    def test_read_only_database_verification_script_checks_migration_and_least_privilege(self):
        script = (ROOT / "scripts" / "verify_online_database.sql").read_text(encoding="utf-8")
        self.assertIn("BOOKHUB_WEB_SESSION", script)
        self.assertIn("BOOKHUB_STOREFRONT_SESSION", script)
        self.assertIn("BOOKHUB_RATE_LIMIT", script)
        self.assertIn("rl_OnlineStoreApi", script)
        self.assertIn("EXECUTE AS USER = N'bookhub_online_api'", script)
        self.assertIn("REVERT;", script)
        self.assertIn("HAS_PERMS_BY_NAME", script)
        self.assertNotIn("CREATE TABLE", script)
        self.assertNotIn("ALTER TABLE", script)
        self.assertNotIn("DROP TABLE", script)
        self.assertIn("IS_ROLEMEMBER(N'db_owner'", script)
        self.assertIn("IS_ROLEMEMBER(N'db_datareader'", script)
        self.assertIn("IS_ROLEMEMBER(N'db_datawriter'", script)
        self.assertIn("IS_ROLEMEMBER(N'db_ddladmin'", script)
        self.assertIn("HAS_PERMS_BY_NAME(N'dbo.HOA_DON'", script)
        self.assertIn("N'GIANHAP', N'COLUMN'", script)

    def test_start_script_writes_utf8_without_bom(self):
        script = (ROOT / "start.ps1").read_text(encoding="utf-8")
        self.assertIn("UTF8Encoding", script)
        self.assertIn("WriteAllText", script)

if __name__ == "__main__":
    unittest.main()
