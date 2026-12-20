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

    def test_new_database_defines_each_table_and_index_once(self):
        self.assertIn("IF DB_ID(N'CSDLQLNHASACH') IS NOT NULL", self.script)
        self.assertNotIn("IF OBJECT_ID(", self.script)
        self.assertNotIn("FROM sys.indexes", self.script)
        for pattern in (r"CREATE TABLE dbo\.(\w+)", r"CREATE (?:UNIQUE )?INDEX (\w+)"):
            declarations = re.findall(pattern, self.script, re.IGNORECASE)
            self.assertTrue(declarations)
            self.assertEqual(len(declarations), len(set(declarations)))

    def test_audit_inventory_matches_the_installation(self):
        audit = (ROOT / "scripts" / "audit_schema.sql").read_text(encoding="utf-8-sig")
        inventory = audit.split("SELECT TEN FROM (VALUES", 1)[1].split(") V(TEN)", 1)[0]
        self.assertCountEqual(re.findall(r"\('([A-Z_]+)'\)", inventory),
                              re.findall(r"CREATE TABLE dbo\.(\w+)", self.script))

    def test_chat_has_one_owner_and_returns_store_the_order_only_in_the_header(self):
        def table(name):
            return self.script.split("CREATE TABLE dbo." + name + " (", 1)[1].split(");", 1)[0]

        for old in ("TIN_NHAN_DON_ONLINE", "MADH_CU", "sp_GuiTinNhanDonOnline", "vw_TinNhanDonOnline"):
            self.assertNotIn(old, self.script + self.objects)
        messages = table("TIN_NHAN_HO_TRO")
        self.assertIn("PRIMARY KEY (MATIN)", messages)
        self.assertIn("REFERENCES dbo.KHACH_HANG(MAKH)", messages)
        self.assertNotIn("MADH", messages)
        self.assertIn("KHOA_GUI CHAR(32) NOT NULL", messages)
        self.assertIn("PRIMARY KEY (MAYC)", table("YEU_CAU_TRA_HANG_ONLINE"))
        lines = table("CHI_TIET_TRA_HANG_ONLINE")
        self.assertIn("PRIMARY KEY (MAYC, MASP)", lines)
        self.assertIn("REFERENCES dbo.YEU_CAU_TRA_HANG_ONLINE(MAYC)", lines)
        self.assertNotIn("MADH", lines)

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
            "ANH_SAN_PHAM", "KHACH_HANG", "DIA_CHI_KHACH_HANG", "TINH_THANH", "QUAN_HUYEN", "PHUONG_XA",
            "GHN_DON_HANG", "GHN_VAN_DON",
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
        end = self.script.index(");", start)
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
        self.assertIn("IDEMPOTENCY_KEY CHAR(64) NULL", self.script)

    def test_address_references_a_single_ward_and_orders_keep_the_snapshot(self):
        def table(name):
            return self.script.split("CREATE TABLE dbo." + name + " (", 1)[1].split(");", 1)[0]

        province, ward = table("TINH_THANH"), table("PHUONG_XA")
        address, order = table("DIA_CHI_KHACH_HANG"), table("DON_HANG_ONLINE")
        self.assertIn("PRIMARY KEY (MATT)", province)
        self.assertIn("PRIMARY KEY (MAPX)", ward)
        self.assertIn("PRIMARY KEY (MAQH)", table("QUAN_HUYEN"))
        self.assertIn("REFERENCES dbo.QUAN_HUYEN(MAQH)", ward)
        self.assertIn("MA_GHN VARCHAR(32)", ward)
        self.assertIn("TENTT NVARCHAR(100) NOT NULL", province)
        self.assertIn("TENPX NVARCHAR(120) NOT NULL", ward)
        self.assertIn("REFERENCES dbo.TINH_THANH(MATT)", table("QUAN_HUYEN"))
        self.assertNotIn("MATT", ward)
        self.assertIn("MAPX INT IDENTITY(1,1)", ward)
        self.assertIn("MAQH INT NOT NULL", ward)
        self.assertIn("UNIQUE (MAQH, MA_GHN)", ward)
        self.assertNotIn("CACH_GHI_TINH", self.script)
        for relation in (address, order):
            self.assertIn("MAPX INT NOT NULL", relation)
            self.assertIn("REFERENCES dbo.PHUONG_XA(MAPX)", relation)
            self.assertNotRegex(relation, r"\b(MATT|TENTT|TENPX)\b")
        self.assertNotIn("MADC", order)
        for removed in ("PHIEN_BAN_TINH", "PHIEN_BAN_PHUONG", "PB_PHUONG_ID", "PB_TINH_ID",
                        "MOI_TRUONG", "PROVINCE_ID", "WARD_ID", "sp_ChotDiaGioi"):
            self.assertNotIn(removed, self.script + self.objects)
        self.assertIn("CREATE OR ALTER PROCEDURE dbo.sp_LuuDiaGioi", self.objects)
        self.assertNotRegex(self.objects, r"UPDATE dbo\.(TINH_THANH|PHUONG_XA)\b")
        for redundant in ("QUAN_HUYEN", "MA_TINH", "MA_XA", "MA_BUU_CHINH", "TIEN_HANG", "TIEN_GIAM"):
            self.assertNotIn(redundant, address + order)
        self.assertIn("DIACHI_CHI_TIET NVARCHAR(255) NOT NULL", self.script)
        self.assertNotIn("DON_VI_HANH_CHINH_", self.script + self.objects)
        self.assertNotIn("@CommuneCatalog", self.script)
        self.assertIn("CREATE OR ALTER PROCEDURE dbo.sp_DongBoGHN", self.objects)
        shipment = self.script.split("CREATE TABLE dbo.GHN_DON_HANG", 1)[1].split(");", 1)[0]
        for field in ("TENTT", "TENPX", "MATT", "MAPX"):
            self.assertNotIn(field, shipment)

    def test_historical_order_totals_are_derived_from_detail_lines(self):
        order = self.script.split("CREATE TABLE dbo.DON_HANG_ONLINE", 1)[1].split(");", 1)[0]
        for column in ("TIEN_HANG", "TIEN_GIAM", "TONG_THANH_TOAN"):
            self.assertNotIn(column, order)
        view = self.objects.split("CREATE OR ALTER VIEW dbo.vw_TongTienDonHangOnline", 1)[1].split("\nGO", 1)[0]
        self.assertIn("SUM(CAST(CT.DONGIA * CT.SOLUONG", view)
        self.assertIn("SUM(CAST(CT.TIEN_GIAM", view)
        self.assertIn("D.PHI_VAN_CHUYEN", view)

    def test_fresh_install_does_not_include_a_legacy_address_upgrade(self):
        self.assertFalse((ROOT / "database" / "address_administrative_upgrade.sql").exists())
        self.assertNotIn("COL_LENGTH(", self.objects)
        self.assertNotIn("ALTER TABLE dbo.", self.objects)
        self.assertIn("CREATE TABLE dbo.THUOC_DMS", self.script)
        self.assertNotIn("MADMS VARCHAR(20) NULL", self.script)
        self.assertIn("CREATE OR ALTER VIEW dbo.vw_DanhSachPhieuNhap", self.objects)

    def test_payment_and_order_statuses_include_expiry_and_refund_states(self):
        order = self.script.split("CREATE TABLE dbo.DON_HANG_ONLINE", 1)[1].split(");", 1)[0]
        payment = self.script.split("CREATE TABLE dbo.GIAO_DICH_THANH_TOAN", 1)[1].split(");", 1)[0]
        self.assertIn("'CHO_XAC_NHAN'", order)
        self.assertIn("'HET_HAN'", order)
        self.assertIn("'THANH_CONG'", payment)
        self.assertIn("'HET_HAN'", payment)
        self.assertIn("'CHO_HOAN_TIEN'", payment)
        self.assertIn("'DA_HOAN_TIEN'", payment)

    def test_reservation_does_not_directly_decrement_stock(self):
        reservation = self.script.split("CREATE TABLE dbo.GIU_HANG_DON_HANG", 1)[1]
        reservation = reservation.split(");", 1)[0]
        self.assertNotIn("SOLUONG_GIU", reservation)
        self.assertIn("REFERENCES dbo.CHI_TIET_DON_HANG_ONLINE(MADH, MASP)", reservation)
        self.assertIn("SUM(CONVERT(BIGINT, C.SOLUONG)) AS GIU", self.objects)
        self.assertNotRegex(reservation, r"UPDATE\s+dbo\.SAN_PHAM")
        self.assertIn("IX_GIU_HANG_DH_MASP_TT", self.script)
        order = self.script.split("CREATE TABLE dbo.DON_HANG_ONLINE", 1)[1].split(");", 1)[0]
        for field in ("HAN_GIU", "NGAY_NHAP_LAI"):
            self.assertNotIn(field, reservation)
            self.assertIn(field + " DATETIME2(3)", order)

    def test_payment_has_one_method_and_one_external_reference(self):
        self.assertNotIn("CONG_THANH_TOAN", self.script)
        self.assertIn("ON dbo.GIAO_DICH_THANH_TOAN(PHUONG_THUC, MA_GIAO_DICH_NCC)", self.script)
        self.assertIn("WHERE MA_GIAO_DICH_NCC IS NOT NULL", self.script)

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
        self.assertNotRegex(self.objects, grant)
        self.assertIn("GRANT SELECT ON dbo.THUOC_DMS TO rl_OnlineStoreApi", self.script)
        self.assertNotIn("GRANT SELECT ON dbo.THUOC_DMS TO rl_OnlineStoreApi", self.objects)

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
        self.assertNotIn("SLUG", self.script)
        table = self.script.split("CREATE TABLE dbo.SAN_PHAM (", 1)[1].split(");", 1)[0]
        procedure = self.objects.split("CREATE OR ALTER PROCEDURE dbo.sp_LuuSanPham", 1)[1].split("\nGO", 1)[0]
        for column in (
            "MO_TA_NGAN", "MO_TA_CHI_TIET",
            "HIEN_THI_ONLINE", "NGAY_CAP_NHAT_WEB",
            "KHOI_LUONG_G", "DAI_MM", "RONG_MM", "CAO_MM",
        ):
            self.assertIn(column, table)
            self.assertIn(column, procedure)
        self.assertNotIn("DONG_GOI_SAN_PHAM", self.script + self.objects)
        self.assertRegex(self.script, r"GRANT SELECT \([^)]*KHOI_LUONG_G, DAI_MM, RONG_MM, CAO_MM\s*\)"
                         r" ON dbo\.SAN_PHAM TO rl_OnlineStoreApi")
        self.assertIn("SET ISBN = @ISBN", procedure)
        self.assertIn("@HIEN_THI_ONLINE BIT = NULL", procedure)
        self.assertNotIn("ALTER TABLE dbo.SAN_PHAM", self.script)
        for role in ("rl_QuanLy", "rl_NhanVienKho"):
            self.assertIn(f"GRANT EXECUTE ON dbo.sp_LuuSanPham TO {role}", self.objects)
            self.assertNotIn(f"GRANT UPDATE ON dbo.SACH (ISBN) TO {role}", self.script)
            self.assertIn(f"GRANT UPDATE (SLTON) ON dbo.SAN_PHAM TO {role}", self.objects)
        self.assertIn("GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.ANH_SAN_PHAM TO rl_QuanLy", self.script)
        self.assertIn("GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.ANH_SAN_PHAM TO rl_NhanVienKho", self.script)
        self.assertIn("GRANT SELECT ON dbo.ANH_SAN_PHAM TO rl_ThuNgan", self.script)

    def test_online_catalog_indexes_are_installed(self):
        for index_name in (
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
