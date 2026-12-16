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
        self.assertEqual(response.json()["code"], "VALIDATION_ERROR")
        self.assertIn("Mật khẩu", response.json()["detail"])
        self.assertIn("ít nhất 8 ký tự", response.json()["detail"])
        self.assertNotIn("string_too_short", response.text)
        app.state.online_db_factory.assert_called_once()
        connection.close.assert_called_once()

    def test_consolidated_sql_script_creates_least_privilege_storefront_login(self):
        script = (ROOT / "database" / "script.sql").read_text(encoding="utf-8-sig")
        self.assertIn("CREATE TABLE dbo.DANH_MUC_SACH", script)
        self.assertIn("CREATE TABLE dbo.THUOC_DMS", script)
        self.assertNotIn("MADMS VARCHAR(20) NULL", script)
        self.assertIn("CREATE LOGIN [bookhub_online_api]", script)
        self.assertIn("CREATE USER [bookhub_online_api] FOR LOGIN [bookhub_online_api]", script)
        self.assertIn("ALTER ROLE [rl_OnlineStoreApi] ADD MEMBER [bookhub_online_api]", script)
        self.assertIn("ALTER ROLE db_owner ADD MEMBER admin", script)
        self.assertNotIn("ALTER ROLE db_owner ADD MEMBER [bookhub_online_api]", script)
        self.assertIn("BOOKHUB_WEB_SESSION", script)
        self.assertIn("BOOKHUB_STOREFRONT_SESSION", script)
        self.assertIn("BOOKHUB_RATE_LIMIT", script)

    def test_sql_objects_enforce_customer_insert_views_and_cod_cancellation(self):
        script = (ROOT / "database" / "sql_objects.sql").read_text(encoding="utf-8-sig")
        self.assertIn("CREATE OR ALTER VIEW dbo.VW_ONLINE_KHACH_HANG_TAO", script)
        self.assertIn("CREATE OR ALTER VIEW dbo.VW_ONLINE_DON_HANG_TAO", script)
        self.assertIn("REVOKE INSERT ON OBJECT::dbo.KHACH_HANG FROM rl_OnlineStoreApi", script)
        self.assertIn("REVOKE INSERT ON OBJECT::dbo.DON_HANG_ONLINE FROM rl_OnlineStoreApi", script)
        self.assertIn(
            "REVOKE UPDATE ON OBJECT::dbo.KHACH_HANG",
            script,
        )
        self.assertIn("GRANT INSERT ON OBJECT::dbo.VW_ONLINE_KHACH_HANG_TAO TO rl_OnlineStoreApi", script)
        self.assertIn("GRANT EXECUTE ON OBJECT::dbo.sp_GhiNhanDangNhapKhachHang", script)
        self.assertIn("GRANT EXECUTE ON OBJECT::dbo.sp_CapNhatHoSoKhachHang", script)
        self.assertIn("GRANT INSERT ON OBJECT::dbo.VW_ONLINE_DON_HANG_TAO TO rl_OnlineStoreApi", script)
        self.assertIn("CREATE OR ALTER PROCEDURE dbo.sp_HuyDonHangOnline_KhachHang", script)
        self.assertIn("GRANT EXECUTE ON OBJECT::dbo.sp_HuyDonHangOnline_KhachHang", script)

    def test_install_pair_is_the_only_database_setup_entrypoint(self):
        database_dir = ROOT / "database"
        self.assertTrue((database_dir / "script.sql").is_file())
        self.assertTrue((database_dir / "sql_objects.sql").is_file())
        self.assertFalse((database_dir / "migrations").exists())
        self.assertTrue((database_dir / "remove_product_slug.sql").is_file())
        self.assertFalse((database_dir / "address_administrative_upgrade.sql").exists())
        self.assertFalse((database_dir / "setup_online_login.sql").exists())
        self.assertFalse((database_dir / "rollback_shipping_webhook.sql").exists())
        self.assertFalse((ROOT / "scripts" / "verify_online_database.sql").exists())

    def test_start_script_writes_utf8_without_bom(self):
        script = (ROOT / "start.ps1").read_text(encoding="utf-8")
        self.assertIn("UTF8Encoding", script)
        self.assertIn("WriteAllText", script)

if __name__ == "__main__":
    unittest.main()
