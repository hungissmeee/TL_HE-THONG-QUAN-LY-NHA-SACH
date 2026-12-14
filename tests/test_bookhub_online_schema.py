"""Static contract tests for the BookHub Online schema migration."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "database" / "migrations" / "027_bookhub_online_foundation.sql"


class BookHubOnlineSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = MIGRATION.read_text(encoding="utf-8-sig")

    def test_migration_is_additive_and_keeps_offline_invoice_tables_untouched(self):
        self.assertIn("ALTER TABLE dbo.SAN_PHAM ADD", self.sql)
        self.assertNotRegex(
            self.sql,
            r"ALTER\s+TABLE\s+dbo\.(?:HOA_DON|CHI_TIET_HOA_DON)\b",
        )
        self.assertIn("dbo.DON_HANG_ONLINE", self.sql)
        self.assertIn("Khong sua HOA_DON", self.sql)  # Offline invoice flow remains separate.

    def test_required_online_tables_are_created_idempotently(self):
        expected = {
            "ANH_SAN_PHAM",
            "KHACH_HANG",
            "DIA_CHI_KHACH_HANG",
            "GIO_HANG",
            "CHI_TIET_GIO_HANG",
            "DON_HANG_ONLINE",
            "CHI_TIET_DON_HANG_ONLINE",
            "LICH_SU_DON_HANG",
            "GIU_HANG_DON_HANG",
            "GIAO_DICH_THANH_TOAN",
            "VAN_DON",
            "LICH_SU_VAN_DON",
        }
        created = set(re.findall(
            r"IF\s+OBJECT_ID\(N'dbo\.([A-Z_]+)',\s*N'U'\)\s+IS\s+NULL\s+BEGIN\s+CREATE TABLE",
            self.sql,
            re.IGNORECASE,
        ))
        self.assertEqual(expected, created)

    def test_orders_support_guest_checkout_and_snapshot_shipping_details(self):
        self.assertIn("MAKH VARCHAR(20) NULL", self.sql)
        self.assertIn("TEN_NGUOI_NHAN NVARCHAR(150) NOT NULL", self.sql)
        self.assertIn("DIA_CHI_GIAO_HANG NVARCHAR(255) NOT NULL", self.sql)
        self.assertIn("TENSP_TAI_THOI_DIEM_DAT NVARCHAR(150) NOT NULL", self.sql)

    def test_payment_and_order_statuses_are_separate(self):
        self.assertIn("TRANGTHAI VARCHAR(30) NOT NULL", self.sql)
        self.assertIn("TRANGTHAI_THANH_TOAN VARCHAR(30) NOT NULL", self.sql)
        self.assertIn("'CHO_XAC_NHAN'", self.sql)
        self.assertIn("'THANH_CONG'", self.sql)
        self.assertIn("'DA_HOAN_TIEN'", self.sql)

    def test_reservation_does_not_directly_decrement_stock(self):
        reservation = self.sql.split("CREATE TABLE dbo.GIU_HANG_DON_HANG", 1)[1]
        reservation = reservation.split("END;", 1)[0]
        self.assertIn("SOLUONG_GIU", reservation)
        self.assertNotRegex(reservation, r"UPDATE\s+dbo\.SAN_PHAM")
        self.assertIn("IX_GIU_HANG_DH_MASP_TT_HAN", self.sql)

    def test_customer_login_is_stored_in_customer_profile_table(self):
        start = self.sql.index("CREATE TABLE dbo.KHACH_HANG")
        end = self.sql.index("END;", start)
        customer_ddl = self.sql[start:end]
        self.assertIn("MATKHAU_HASH", customer_ddl)
        self.assertIn("EMAIL_DA_XAC_THUC", customer_ddl)
        self.assertIn("LAN_DANG_NHAP_CUOI", customer_ddl)
        self.assertNotIn("CREATE TABLE dbo.TAI_KHOAN_KHACH_HANG", self.sql)

    def test_customer_password_is_stored_as_hash_and_payment_has_no_card_fields(self):
        self.assertIn("MATKHAU_HASH VARCHAR(255) NULL", self.sql)
        self.assertIn("MATKHAU_HASH IS NULL", self.sql)
        self.assertNotIn("CREATE TABLE dbo.TAI_KHOAN_KHACH_HANG", self.sql)
        self.assertNotIn("SO_THE", self.sql.upper())
        self.assertNotIn("CVV", self.sql.upper())
        self.assertNotIn("MAT_KHAU", self.sql.upper())

    def test_catalog_and_operational_indexes_are_present(self):
        for index_name in (
            "UX_SAN_PHAM_SLUG",
            "UX_ANH_SAN_PHAM_DAI_DIEN",
            "UX_KHACH_HANG_ACCOUNT_EMAIL",
            "IX_DH_ONLINE_TRANGTHAI_NGAYDAT",
            "IX_GDTT_MADH_NGAYTAO",
            "IX_VAN_DON_MADH_NGAYTAO",
        ):
            with self.subTest(index=index_name):
                self.assertIn(index_name, self.sql)


    def test_online_api_column_limited_inserts_use_updatable_views(self):
        migration28 = (
            ROOT / "database" / "migrations" / "028_online_store_api_role.sql"
        ).read_text(encoding="utf-8-sig")
        migration29 = (
            ROOT / "database" / "migrations" / "029_consolidate_customer_account.sql"
        ).read_text(encoding="utf-8-sig")
        migration31 = (
            ROOT / "database" / "migrations" / "031_online_store_insert_views.sql"
        ).read_text(encoding="utf-8-sig")
        for migration in (migration28, migration29, migration31):
            self.assertNotIn("GRANT INSERT (", migration.upper())
        self.assertIn("CREATE OR ALTER VIEW dbo.VW_ONLINE_KHACH_HANG_TAO", migration28)
        self.assertIn("CREATE OR ALTER VIEW dbo.VW_ONLINE_DON_HANG_TAO", migration28)
        self.assertIn("GRANT INSERT ON OBJECT::dbo.VW_ONLINE_KHACH_HANG_TAO", migration28)
        self.assertIn("GRANT INSERT ON OBJECT::dbo.VW_ONLINE_DON_HANG_TAO", migration28)
        self.assertIn("REVOKE INSERT ON OBJECT::dbo.KHACH_HANG", migration31)
        self.assertIn("REVOKE INSERT ON OBJECT::dbo.DON_HANG_ONLINE", migration31)


    def test_expired_vnpay_state_can_be_reconciled_after_a_late_ipn(self):
        migration = (
            ROOT / "database" / "migrations"
            / "035_expire_vnpay_orders.sql"
        ).read_text(encoding="utf-8-sig")
        install_script = (ROOT / "database" / "script.sql").read_text(encoding="utf-8-sig")
        self.assertIn("'HET_HAN'", migration)
        self.assertIn("CK_DH_ONLINE_TT_THANH_TOAN", migration)
        self.assertIn("CK_GDTT_TRANGTHAI", migration)
        self.assertIn("CHO_HOAN_TIEN", migration)
        self.assertIn("Migration 035 - Expire unpaid VNPay orders", install_script)


    def test_persistent_session_and_rate_limit_migration_uses_hashed_tokens(self):
        migration = (
            ROOT / "database" / "migrations"
            / "034_persistent_sessions_and_rate_limits.sql"
        ).read_text(encoding="utf-8-sig")
        install_script = (ROOT / "database" / "script.sql").read_text(encoding="utf-8-sig")
        for table in (
            "BOOKHUB_WEB_SESSION",
            "BOOKHUB_STOREFRONT_SESSION",
            "BOOKHUB_RATE_LIMIT",
        ):
            with self.subTest(table=table):
                self.assertIn(f"CREATE TABLE dbo.{table}", migration)
                self.assertIn(f"ON dbo.{table} TO rl_OnlineStoreApi", migration)
        self.assertIn("SQL_PASSWORD_CIPHER", migration)
        self.assertIn("SESSION_HASH CHAR(64)", migration)
        self.assertNotIn("CLIENT_IP VARCHAR", migration.upper())
        self.assertIn("Migration 034 - Persistent BookHub sessions", install_script)

    def test_storefront_customer_addresses_and_order_reads_have_least_privilege_grants(self):
        migration = (
            ROOT / "database" / "migrations"
            / "033_storefront_customer_addresses_and_order_reads.sql"
        ).read_text(encoding="utf-8-sig")
        install_script = (ROOT / "database" / "script.sql").read_text(encoding="utf-8-sig")
        self.assertIn(
            "GRANT SELECT, INSERT, UPDATE, DELETE",
            migration,
        )
        self.assertIn("ON dbo.DIA_CHI_KHACH_HANG TO rl_OnlineStoreApi", migration)
        self.assertIn("GRANT SELECT ON dbo.VAN_DON TO rl_OnlineStoreApi", migration)
        self.assertIn("GRANT SELECT ON dbo.LICH_SU_VAN_DON TO rl_OnlineStoreApi", migration)
        self.assertIn("Migration 033 - Storefront customer address", install_script)


    def test_online_shipment_permissions_are_limited_to_fulfilment_roles(self):
        migration = (
            ROOT / "database" / "migrations"
            / "036_online_order_shipping_permissions.sql"
        ).read_text(encoding="utf-8-sig")
        install_script = (ROOT / "database" / "script.sql").read_text(encoding="utf-8-sig")
        for role in ("rl_QuanLy", "rl_NhanVienKho"):
            with self.subTest(role=role):
                self.assertIn(f"GRANT INSERT ON dbo.VAN_DON TO {role}", migration)
                self.assertIn(f"GRANT INSERT ON dbo.LICH_SU_VAN_DON TO {role}", migration)
                self.assertIn(f"ON dbo.VAN_DON TO {role}", migration)
        self.assertIn("Migration 036 - Allow warehouse and managers", install_script)

    def test_customer_cancellation_uses_owned_cod_order_procedure(self):
        migration = (
            ROOT / "database" / "migrations"
            / "037_customer_cancel_cod_order.sql"
        ).read_text(encoding="utf-8-sig")
        install_script = (ROOT / "database" / "script.sql").read_text(encoding="utf-8-sig")
        self.assertIn("sp_HuyDonHangOnline_KhachHang", migration)
        self.assertIn("D.MAKH = @MAKH", migration)
        self.assertIn("@Resource = N'BookHubOnline:StockReservation'", migration)
        self.assertIn("@CurrentStatus NOT IN ('CHO_XAC_NHAN', 'DA_XAC_NHAN')", migration)
        self.assertIn("@CurrentPaymentStatus <> 'COD_CHO_THU'", migration)
        self.assertIn("TRANGTHAI = 'DA_GIAI_PHONG'", migration)
        self.assertIn("NGUON_CAP_NHAT", migration)
        self.assertIn("NGUOI_CAP_NHAT", migration)
        self.assertIn("GHICHU", migration)
        self.assertIn("TO rl_OnlineStoreApi", migration)
        self.assertIn("Migration 037 - Customer cancellation", install_script)

    def test_signed_shipping_webhook_uses_idempotent_owner_procedure(self):
        migration = (ROOT / "database" / "migrations" / "038_signed_shipping_webhooks.sql").read_text(encoding="utf-8-sig")
        install_script = (ROOT / "database" / "script.sql").read_text(encoding="utf-8-sig")
        self.assertIn("BOOKHUB_SHIPPING_WEBHOOK_EVENT", migration)
        self.assertIn("PRIMARY KEY (PROVIDER_CODE, EVENT_ID)", migration)
        self.assertIn("WITH EXECUTE AS OWNER", migration)
        self.assertIn("sp_BookHub_ApDungWebhookVanDon", migration)
        self.assertIn("GRANT EXECUTE ON OBJECT::dbo.sp_BookHub_ApDungWebhookVanDon", migration)
        self.assertNotIn("GRANT UPDATE ON dbo.VAN_DON TO rl_OnlineStoreApi", migration)
        self.assertIn("Migration 038 - Signed and idempotent shipping status webhooks", install_script)

    def test_customer_account_migration_fails_closed_and_is_atomic(self):
        migration = (
            ROOT / "database" / "migrations" / "029_consolidate_customer_account.sql"
        ).read_text(encoding="utf-8-sig")
        for error_number in ("52901", "52902", "52903", "52904", "52905", "52906", "52907"):
            with self.subTest(error=error_number):
                self.assertIn(f"THROW {error_number}", migration)
        self.assertIn("BEGIN TRANSACTION", migration)
        self.assertIn("DROP TABLE dbo.TAI_KHOAN_KHACH_HANG", migration)
        self.assertLess(
            migration.index("BEGIN TRANSACTION"),
            migration.index("DROP TABLE dbo.TAI_KHOAN_KHACH_HANG"),
        )
        self.assertLess(
            migration.index("DROP TABLE dbo.TAI_KHOAN_KHACH_HANG"),
            migration.index("COMMIT TRANSACTION"),
        )
        self.assertIn("ROLLBACK TRANSACTION", migration)


if __name__ == "__main__":
    unittest.main()
