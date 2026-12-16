"""Static contract tests for the consolidated BookHub Online schema."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "database" / "script.sql"
OBJECTS = ROOT / "database" / "sql_objects.sql"


class BookHubOnlineSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = SCRIPT.read_text(encoding="utf-8-sig")
        cls.objects = OBJECTS.read_text(encoding="utf-8-sig")

    def test_install_files_contain_the_complete_online_schema(self):
        self.assertIn("CREATE TABLE dbo.DON_HANG_ONLINE", self.script)
        self.assertIn("CREATE TABLE dbo.GIAO_DICH_THANH_TOAN", self.script)
        self.assertIn("CREATE TABLE dbo.VAN_DON", self.script)
        self.assertIn("CREATE TABLE dbo.ANH_SAN_PHAM", self.script)
        self.assertIn("CREATE TABLE dbo.BOOKHUB_WEB_SESSION", self.script)
        self.assertIn("CREATE TABLE dbo.BOOKHUB_STOREFRONT_SESSION", self.script)
        self.assertIn("CREATE TABLE dbo.BOOKHUB_RATE_LIMIT", self.script)
        self.assertIn("CREATE OR ALTER VIEW dbo.VW_ONLINE_KHACH_HANG_TAO", self.objects)
        self.assertIn("CREATE OR ALTER VIEW dbo.VW_ONLINE_DON_HANG_TAO", self.objects)
        self.assertIn("CREATE OR ALTER PROCEDURE dbo.sp_HuyDonHangOnline_KhachHang", self.objects)
        self.assertNotIn("database/migrations", self.script.lower())
        self.assertNotIn("database/migrations", self.objects.lower())

    def test_online_install_keeps_counter_sales_tables_separate(self):
        self.assertNotRegex(
            self.script,
            r"ALTER\s+TABLE\s+dbo\.(?:HOA_DON|CHI_TIET_HOA_DON)\b",
        )
        self.assertIn("CREATE TABLE dbo.HOA_DON", self.script)
        self.assertIn("CREATE TABLE dbo.CHI_TIET_HOA_DON", self.script)
        self.assertIn("CREATE TABLE dbo.DON_HANG_ONLINE", self.script)

    def test_required_online_tables_are_created(self):
        expected = {
            "ANH_SAN_PHAM", "KHACH_HANG", "DIA_CHI_KHACH_HANG",
            "DON_VI_HANH_CHINH_TINH", "DON_VI_HANH_CHINH_XA",
            "GIO_HANG", "CHI_TIET_GIO_HANG", "DON_HANG_ONLINE",
            "CHI_TIET_DON_HANG_ONLINE", "LICH_SU_DON_HANG",
            "GIU_HANG_DON_HANG", "GIAO_DICH_THANH_TOAN",
            "VAN_DON", "LICH_SU_VAN_DON",
            "BOOKHUB_WEB_SESSION", "BOOKHUB_STOREFRONT_SESSION",
            "BOOKHUB_RATE_LIMIT",
        }
        created = set(re.findall(
            r"CREATE\s+TABLE\s+dbo\.([A-Z_]+)",
            self.script,
            re.IGNORECASE,
        ))
        self.assertTrue(expected.issubset(created), expected - created)

    def test_customer_login_is_stored_in_customer_profile_table(self):
        start = self.script.index("CREATE TABLE dbo.KHACH_HANG")
        end = self.script.index("END;", start)
        customer = self.script[start:end]
        self.assertIn("MATKHAU_HASH VARCHAR(255) NULL", customer)
        self.assertIn("EMAIL_DA_XAC_THUC", customer)
        self.assertIn("LAN_DANG_NHAP_CUOI", customer)
        self.assertNotIn("CREATE TABLE dbo.TAI_KHOAN_KHACH_HANG", self.script)

    def test_orders_support_guest_checkout_and_snapshot_shipping_details(self):
        self.assertIn("MAKH VARCHAR(20) NULL", self.script)
        self.assertIn("TEN_NGUOI_NHAN NVARCHAR(150) NOT NULL", self.script)
        self.assertIn("DIA_CHI_GIAO_HANG NVARCHAR(255) NOT NULL", self.script)
        self.assertIn("TENSP_TAI_THOI_DIEM_DAT NVARCHAR(150) NOT NULL", self.script)
        self.assertIn("REQUEST_FINGERPRINT CHAR(64) NULL", self.script)
        self.assertIn("IDEMPOTENCY_KEY VARCHAR(80) NULL", self.script)

    def test_address_model_uses_two_administrative_levels_and_stable_codes(self):
        for table in ("DIA_CHI_KHACH_HANG", "DON_HANG_ONLINE"):
            with self.subTest(table=table):
                definition = self.script.split(f"CREATE TABLE dbo.{table}", 1)[1].split("END;", 1)[0]
                self.assertIn("MA_TINH CHAR(2) NULL", definition)
                self.assertIn("MA_XA CHAR(5) NULL", definition)
                self.assertIn("QUAN_HUYEN NVARCHAR(100) NULL", definition)
        self.assertIn("CREATE TABLE dbo.DON_VI_HANH_CHINH_TINH", self.script)
        self.assertIn("CREATE TABLE dbo.DON_VI_HANH_CHINH_XA", self.script)
        self.assertIn("FK_DIA_CHI_KH_DVHC_XA", self.script)
        self.assertIn("FK_DH_ONLINE_DVHC_XA", self.script)
        self.assertIn("GRANT SELECT ON dbo.DON_VI_HANH_CHINH_TINH TO rl_OnlineStoreApi", self.script)
        self.assertIn("GRANT SELECT ON dbo.DON_VI_HANH_CHINH_XA TO rl_OnlineStoreApi", self.script)
        self.assertIn("GRANT SELECT ON dbo.DON_VI_HANH_CHINH_TINH TO rl_OnlineStoreApi", self.objects)
        self.assertIn("GRANT SELECT ON dbo.DON_VI_HANH_CHINH_XA TO rl_OnlineStoreApi", self.objects)
        order_select_grant = self.script.split(
            "/* Orders: grant only the columns used by storefront checkout/account/IPN. */", 1
        )[1].split("GRANT UPDATE", 1)[0]
        for column in ("MA_TINH", "MA_XA", "MA_BUU_CHINH"):
            self.assertIn(column, order_select_grant)
        order_read_grant = (
            r"GRANT SELECT\s*\(MA_TINH,\s*MA_XA,\s*MA_BUU_CHINH\)\s+"
            r"ON dbo\.DON_HANG_ONLINE TO rl_OnlineStoreApi"
        )
        self.assertRegex(self.objects, order_read_grant)
        order_view = self.objects.split(
            "CREATE OR ALTER VIEW dbo.VW_ONLINE_DON_HANG_TAO", 1
        )[1].split("\nGO", 1)[0]
        for column in ("MA_TINH", "MA_XA", "MA_BUU_CHINH"):
            self.assertIn(column, order_view)
        self.assertIn("OPENJSON(@ProvinceCatalog)", self.script)
        self.assertIn("OPENJSON(@CommuneCatalog)", self.script)

    def test_existing_database_has_a_separate_safe_address_upgrade_script(self):
        upgrade = (ROOT / "database" / "address_administrative_upgrade.sql").read_text(encoding="utf-8-sig")
        self.assertIn("IF DB_ID(N'CSDLQLNHASACH') IS NULL", upgrade)
        self.assertIn("CREATE TABLE dbo.DON_VI_HANH_CHINH_TINH", upgrade)
        self.assertIn("CREATE TABLE dbo.DON_VI_HANH_CHINH_XA", upgrade)
        for table in ("DIA_CHI_KHACH_HANG", "DON_HANG_ONLINE"):
            self.assertIn(f"ALTER TABLE dbo.{table} ADD MA_TINH CHAR(2) NULL", upgrade)
            self.assertIn(f"ALTER TABLE dbo.{table} ADD MA_XA CHAR(5) NULL", upgrade)
        self.assertIn("FK_DIA_CHI_KH_DVHC_XA", upgrade)
        self.assertIn("FK_DH_ONLINE_DVHC_XA", upgrade)
        self.assertIn("OPENJSON(@ProvinceCatalog)", upgrade)
        self.assertIn("OPENJSON(@CommuneCatalog)", upgrade)
        self.assertIn("This file does not drop or rewrite legacy address values or historical orders.", upgrade)
        self.assertNotIn("UPDATE dbo.DIA_CHI_KHACH_HANG", upgrade)
        self.assertNotIn("UPDATE dbo.DON_HANG_ONLINE", upgrade)

    def test_payment_and_order_statuses_include_expiry_and_refund_states(self):
        order = self.script.split("CREATE TABLE dbo.DON_HANG_ONLINE", 1)[1].split("END;", 1)[0]
        payment = self.script.split("CREATE TABLE dbo.GIAO_DICH_THANH_TOAN", 1)[1].split("END;", 1)[0]
        self.assertIn("'CHO_XAC_NHAN'", order)
        self.assertIn("'HET_HAN'", order)
        self.assertIn("'THANH_CONG'", payment)
        self.assertIn("'HET_HAN'", payment)
        self.assertIn("'CHO_HOAN_TIEN'", payment)
        self.assertIn("'DA_HOAN_TIEN'", payment)

    def test_reservation_does_not_directly_decrement_stock(self):
        reservation = self.script.split("CREATE TABLE dbo.GIU_HANG_DON_HANG", 1)[1]
        reservation = reservation.split("END;", 1)[0]
        self.assertIn("SOLUONG_GIU", reservation)
        self.assertNotRegex(reservation, r"UPDATE\s+dbo\.SAN_PHAM")
        self.assertIn("IX_GIU_HANG_DH_MASP_TT_HAN", self.script)

    def test_customer_and_service_accounts_have_separate_permissions(self):
        self.assertIn("CREATE LOGIN [bookhub_online_api]", self.script)
        self.assertIn("CREATE USER [bookhub_online_api] FOR LOGIN [bookhub_online_api]", self.script)
        self.assertIn("ALTER ROLE [rl_OnlineStoreApi] ADD MEMBER [bookhub_online_api]", self.script)
        self.assertIn("GRANT SELECT", self.script)
        self.assertIn("TO rl_OnlineStoreApi", self.script)
        self.assertIn("SQL_PASSWORD_CIPHER VARCHAR(1024) NOT NULL", self.script)
        self.assertIn("SESSION_HASH CHAR(64) NOT NULL", self.script)
        self.assertNotIn("TAI_KHOAN_KHACH_HANG", self.script)

    def test_storefront_has_least_privilege_read_access_to_book_categories(self):
        grant = (
            r"GRANT SELECT\s*\(MADMS,\s*TENDMS\)\s+"
            r"ON dbo\.DANH_MUC_SACH TO rl_OnlineStoreApi"
        )
        self.assertRegex(self.script, grant)
        self.assertRegex(self.objects, grant)

    def test_online_customer_insert_is_limited_by_updatable_views(self):
        for table in ("KHACH_HANG", "DON_HANG_ONLINE"):
            self.assertIn(
                f"REVOKE INSERT ON OBJECT::dbo.{table} FROM rl_OnlineStoreApi",
                self.objects,
            )
        for view in ("VW_ONLINE_KHACH_HANG_TAO", "VW_ONLINE_DON_HANG_TAO"):
            self.assertIn(f"GRANT INSERT ON OBJECT::dbo.{view} TO rl_OnlineStoreApi", self.objects)

    def test_persistent_sessions_and_rate_limit_store_only_hashed_identities(self):
        for table in (
            "BOOKHUB_WEB_SESSION",
            "BOOKHUB_STOREFRONT_SESSION",
            "BOOKHUB_RATE_LIMIT",
        ):
            self.assertIn(f"CREATE TABLE dbo.{table}", self.script)
            self.assertIn(f"ON dbo.{table} TO rl_OnlineStoreApi", self.script)
        self.assertIn("SQL_PASSWORD_CIPHER", self.script)
        self.assertIn("SESSION_HASH CHAR(64)", self.script)
        self.assertIn("BUCKET_HASH CHAR(64)", self.script)
        self.assertNotIn("CLIENT_IP VARCHAR", self.script.upper())

    def test_addresses_tracking_and_shipping_roles_are_configured(self):
        self.assertIn("ON dbo.DIA_CHI_KHACH_HANG TO rl_OnlineStoreApi", self.script)
        self.assertIn("GRANT SELECT ON dbo.VAN_DON TO rl_OnlineStoreApi", self.script)
        self.assertIn("GRANT SELECT ON dbo.LICH_SU_VAN_DON TO rl_OnlineStoreApi", self.script)
        for role in ("rl_QuanLy", "rl_NhanVienKho"):
            self.assertIn(f"GRANT INSERT ON dbo.VAN_DON TO {role}", self.script)
            self.assertIn(f"GRANT INSERT ON dbo.LICH_SU_VAN_DON TO {role}", self.script)
            self.assertIn(f"ON dbo.VAN_DON TO {role}", self.script)

    def test_customer_cod_cancellation_checks_ownership_payment_and_shipment(self):
        procedure = self.objects.split(
            "CREATE OR ALTER PROCEDURE dbo.sp_HuyDonHangOnline_KhachHang", 1
        )[1].split("\nGO", 1)[0]
        self.assertIn("D.MAKH = @MAKH", procedure)
        self.assertIn("@Resource = N'BookHubOnline:StockReservation'", procedure)
        self.assertIn("@CurrentStatus NOT IN ('CHO_XAC_NHAN', 'DA_XAC_NHAN')", procedure)
        self.assertIn("@CurrentPaymentStatus <> 'COD_CHO_THU'", procedure)
        self.assertIn("FROM dbo.VAN_DON", procedure)
        self.assertIn("TRANGTHAI = 'DA_GIAI_PHONG'", procedure)
        self.assertIn("NGUON_CAP_NHAT", procedure)
        self.assertIn("NGUOI_CAP_NHAT", procedure)
        self.assertIn("GHICHU", procedure)
        self.assertRegex(
            self.objects,
            r"GRANT EXECUTE ON OBJECT::dbo\.sp_HuyDonHangOnline_KhachHang\s+TO rl_OnlineStoreApi",
        )

    def test_product_online_metadata_and_image_roles_are_in_the_install_script(self):
        for column in (
            "MO_TA_NGAN", "MO_TA_CHI_TIET", "SLUG",
            "HIEN_THI_ONLINE", "NGAY_CAP_NHAT_WEB",
        ):
            self.assertIn(column, self.script)
        self.assertIn("GRANT UPDATE ON dbo.SACH (ISBN) TO rl_QuanLy", self.script)
        self.assertIn("GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.ANH_SAN_PHAM TO rl_QuanLy", self.script)
        self.assertIn("GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.ANH_SAN_PHAM TO rl_NhanVienKho", self.script)
        self.assertIn("GRANT SELECT ON dbo.ANH_SAN_PHAM TO rl_ThuNgan", self.script)

    def test_online_catalog_indexes_are_installed(self):
        for index_name in (
            "UX_SAN_PHAM_SLUG",
            "UX_ANH_SAN_PHAM_DAI_DIEN",
            "UX_KHACH_HANG_ACCOUNT_EMAIL",
            "UX_DH_ONLINE_IDEMPOTENCY_KEY",
            "IX_DH_ONLINE_TRANGTHAI_NGAYDAT",
            "IX_GDTT_MADH_NGAYTAO",
            "IX_VAN_DON_MADH_NGAYTAO",
        ):
            with self.subTest(index=index_name):
                self.assertIn(index_name, self.script)


if __name__ == "__main__":
    unittest.main()
