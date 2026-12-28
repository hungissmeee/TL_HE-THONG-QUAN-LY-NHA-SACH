"""Static contract tests for the consolidated SQL Server install files."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_FILE = ROOT / "database" / "script.sql"
OBJECTS_FILE = ROOT / "database" / "sql_objects.sql"
REPOSITORIES = (
    "core/hoa_don/repository.py",
    "core/phieu_nhap/repository.py",
    "core/doi_tra/repository.py",
    "core/ca_lam_viec/repository.py",
    "core/san_pham/repository.py",
    "core/nha_cung_cap/repository.py",
    "core/khuyen_mai/repository.py",
    "core/danh_muc/repository.py",
    "core/nhan_vien/repository.py",
    "core/bao_cao/repository.py",
)


def read_sql(path):
    return path.read_text(encoding="utf-8-sig")


class SqlServerObjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = read_sql(SCRIPT_FILE)
        cls.sql = read_sql(OBJECTS_FILE)
        cls.repository_sources = {
            path: (ROOT / path).read_text(encoding="utf-8-sig")
            for path in REPOSITORIES
        }

    @staticmethod
    def _procedure(source, name):
        pattern = (
            r"CREATE\s+OR\s+ALTER\s+PROCEDURE\s+dbo\."
            + re.escape(name)
            + r"\b(.*?)(?=\nGO\b)"
        )
        match = re.search(pattern, source, re.IGNORECASE | re.DOTALL)
        if not match:
            raise AssertionError(f"Missing stored procedure: {name}")
        return match.group(1)

    def test_installation_uses_only_the_two_consolidated_sql_files(self):
        database_dir = SCRIPT_FILE.parent
        scripts = {p.relative_to(database_dir).as_posix() for p in database_dir.rglob("*.sql")}
        self.assertEqual(scripts, {"script.sql", "sql_objects.sql"})
        self.assertIn("CREATE DATABASE CSDLQLNHASACH", self.script)
        self.assertIn("CREATE TABLE dbo.THUOC_DMS", self.script)
        book = self.script.split("CREATE TABLE dbo.SACH", 1)[1].split(");", 1)[0]
        self.assertNotRegex(book, r"\bMADMS\b")
        self.assertIn("USE CSDLQLNHASACH;", self.script)
        self.assertIn("USE CSDLQLNHASACH;", self.sql)
        self.assertNotIn("CREATE OR ALTER VIEW", self.script)
        self.assertNotIn("CREATE OR ALTER TRIGGER", self.script)
        self.assertIn("CREATE OR ALTER VIEW", self.sql)
        self.assertIn("CREATE OR ALTER TRIGGER", self.sql)
        self.assertIn("CREATE OR ALTER PROCEDURE", self.sql)
        self.assertIn("@BookCategoriesJson NVARCHAR(MAX)", self.sql)
        self.assertIn("OPENJSON(@BookCategoriesJson)", self.sql)
        self.assertIn("INSERT INTO dbo.THUOC_DMS", self.sql)

    def test_fresh_install_creates_base_and_online_tables(self):
        created = {
            name.upper()
            for name in re.findall(
                r"CREATE\s+TABLE\s+dbo\.(\w+)", self.script, re.IGNORECASE
            )
        }
        expected = {
            "CA_LAM_VIEC", "CHUONG_TRINH_KM", "NHA_CUNG_CAP",
            "NHA_XUAT_BAN", "NHAN_VIEN", "SAN_PHAM", "TAC_GIA",
            "THE_LOAI", "DANH_MUC_SACH", "THUONG_HIEU", "HOA_DON", "LAMCA",
            "PHIEU_NHAP", "SACH", "SAN_PHAM_KHAC", "CHI_TIET_HOA_DON",
            "CHI_TIET_PHIEU_NHAP", "PHIEU_DOI_TRA", "THUOC_TG",
            "THUOC_TL", "CHI_TIET_DOI_TRA", "ANH_SAN_PHAM",
            "KHACH_HANG", "DIA_CHI_KHACH_HANG", "GIO_HANG",
            "CHI_TIET_GIO_HANG", "DON_HANG_ONLINE",
            "CHI_TIET_DON_HANG_ONLINE", "LICH_SU_DON_HANG",
            "GIU_HANG_DON_HANG", "GIAO_DICH_THANH_TOAN", "VAN_DON",
            "LICH_SU_VAN_DON", "BOOKHUB_WEB_SESSION",
            "BOOKHUB_STOREFRONT_SESSION",
            "BOOKHUB_CUSTOMER_AUTH_TOKEN",
        }
        self.assertTrue(expected.issubset(created), expected - created)

    def test_script_creates_employee_and_storefront_principals(self):
        for role in (
            "rl_ThuNgan", "rl_QuanLy", "rl_NhanVienKho",
            "rl_KeToan", "rl_OnlineStoreApi",
        ):
            self.assertRegex(
                self.script,
                rf"CREATE ROLE\s+{re.escape(role)}\b",
            )
        self.assertIn("CREATE LOGIN [admin]", self.script)
        self.assertIn("CREATE LOGIN [bookhub_online_api]", self.script)
        self.assertIn("CREATE USER [bookhub_online_api] FOR LOGIN [bookhub_online_api]", self.script)
        self.assertIn("ALTER ROLE [rl_OnlineStoreApi] ADD MEMBER [bookhub_online_api]", self.script)
        self.assertIn("ALTER ROLE db_owner ADD MEMBER admin", self.script)
        for parameter in ("AdminPassword", "ServicePassword"):
            self.assertIn(f"DECLARE @{parameter} NVARCHAR(4000) = NULL;", self.script)
            self.assertIn(f"QUOTENAME(@{parameter},", self.script)
        self.assertEqual(self.script.count("WITH PASSWORD = "), 2)
        self.assertEqual(self.script.count("WITH PASSWORD = ' + QUOTENAME("), 2)
        self.assertIn("SET NOEXEC OFF;", self.script)

    def test_customer_accounts_are_stored_in_the_customer_profile(self):
        start = self.script.index("CREATE TABLE dbo.KHACH_HANG")
        end = self.script.index(");", start)
        customer = self.script[start:end]
        self.assertIn("MATKHAU_HASH VARCHAR(255) NULL", customer)
        self.assertIn("EMAIL_DA_XAC_THUC", customer)
        self.assertIn("YEU_CAU_XAC_THUC_EMAIL", customer)
        self.assertIn("LAN_DANG_NHAP_CUOI", customer)
        self.assertNotIn("CREATE TABLE dbo.TAI_KHOAN_KHACH_HANG", self.script)

    def test_online_order_amounts_are_derived_instead_of_repeated_columns(self):
        order = self.script.split("CREATE TABLE dbo.DON_HANG_ONLINE", 1)[1].split(");", 1)[0]
        detail = self.script.split("CREATE TABLE dbo.CHI_TIET_DON_HANG_ONLINE", 1)[1].split(");", 1)[0]
        self.assertNotRegex(order, r"\b(?:TIEN_HANG|TIEN_GIAM|TONG_THANH_TOAN)\s+DECIMAL")
        self.assertNotRegex(detail, r"\bTHANH_TIEN\s+DECIMAL")
        amount_view = self.sql.split("CREATE OR ALTER VIEW dbo.vw_TongTienDonHangOnline", 1)[1].split("\nGO", 1)[0]
        self.assertIn("SUM(CAST(CT.DONGIA * CT.SOLUONG", amount_view)
        self.assertIn("SUM(CAST(CT.TIEN_GIAM", amount_view)
        self.assertIn("D.PHI_VAN_CHUYEN", amount_view)

    def test_online_order_schema_contains_final_session_and_payment_states(self):
        order = self.script.split("CREATE TABLE dbo.DON_HANG_ONLINE", 1)[1].split(");", 1)[0]
        payment = self.script.split("CREATE TABLE dbo.GIAO_DICH_THANH_TOAN", 1)[1].split(");", 1)[0]
        self.assertIn("IDEMPOTENCY_KEY CHAR(64) NULL", order)
        self.assertIn("SESSION_KEY VARCHAR(64) NULL", order)
        self.assertIn("CK_DH_ONLINE_CHU_SO_HUU", order)
        self.assertIn("REQUEST_FINGERPRINT CHAR(64) NULL", order)
        self.assertIn("'HET_HAN'", order)
        self.assertIn("'HET_HAN'", payment)
        self.assertIn("'CHO_HOAN_TIEN'", payment)
        self.assertIn("UX_DH_ONLINE_IDEMPOTENCY_KEY", self.script)

    def test_fresh_install_scripts_do_not_contain_schema_migrations(self):
        self.assertNotIn("COL_LENGTH(", self.sql)
        self.assertNotRegex(self.sql, r"(?im)^\s*ALTER\s+TABLE\s+dbo\.")
        self.assertNotRegex(self.script, r"(?im)^\s*ALTER\s+TABLE\s+dbo\.")
        purchase = self.script.split("CREATE TABLE dbo.PHIEU_NHAP", 1)[1].split(");", 1)[0]
        self.assertNotIn("TONGTRIGIA", purchase)
        self.assertIn("vw_DanhSachPhieuNhap", self.sql)
        self.assertIn("vw_TongTienDonHangOnline", self.sql)

    def test_shift_hours_are_configurable_per_shift_record(self):
        self.assertNotIn("CK_CA_LAM_VIEC_CA_CO_DINH", self.script)
        self.assertIn("CK_CA_LAM_VIEC_KHUNG_GIO_HOP_LE CHECK (TGMO <> TGDONG)", self.script)
        procedure = self._procedure(self.sql, "sp_TaoCa")
        self.assertNotIn("Khung giờ không khớp với ca cố định", procedure)
        self.assertNotIn("07:00:00", procedure)
        self.assertIn("@TGMO = @TGDONG", procedure)
        self.assertNotIn("DROP CONSTRAINT CK_CA_LAM_VIEC_CA_CO_DINH", self.sql)

    def test_shift_upgrades_match_the_fresh_install(self):
        from scripts.export_return_pickup_upgrade import shift_upgrade_sql, upgrade_sql

        for filename, generated in (("BookHub-CaLamViec.sql", shift_upgrade_sql()),
                                    ("BookHub-CapNhat.sql", upgrade_sql(include_shifts=True))):
            with self.subTest(filename=filename):
                self.assertEqual(read_sql(ROOT / filename), generated)
                for name in ("sp_TaoCa", "sp_DangKyCa"):
                    self.assertEqual(self._procedure(generated, name), self._procedure(self.sql, name))
                self.assertIn("GRANT EXECUTE ON dbo.sp_DangKyCa TO rl_QuanLy", generated)
        self.assertNotIn("sp_TaoCa", upgrade_sql())

    def test_payment_upgrade_matches_consolidated_schema(self):
        from scripts.export_invoice_payment_upgrade import upgrade_sql
        self.assertEqual(read_sql(ROOT / "BookHub-ThanhToan.sql"), upgrade_sql())

    def test_report_upgrade_only_replaces_the_three_document_reports(self):
        from scripts.export_invoice_payment_upgrade import report_upgrade_sql
        script = read_sql(ROOT / "BookHub-BaoCao.sql")
        self.assertEqual(script, report_upgrade_sql())
        self.assertEqual(script.count("CREATE OR ALTER PROCEDURE"), 3)
        self.assertNotRegex(script, r"(?i)\b(?:INSERT|UPDATE|DELETE|DROP|ALTER TABLE)\b")

    def test_invoice_creation_uses_absolute_shift_window_for_overnight_ca(self):
        procedure = self._procedure(self.sql, "sp_TaoHoaDon")
        self.assertIn("INNER JOIN dbo.vw_ThongTinCaLamViec C ON C.MACA = L.MACA", procedure)
        self.assertIn("@Now >= C.StartAt", procedure)
        self.assertIn("@Now < C.EndAt", procedure)
        self.assertNotIn("CAST(C.NGAYLAM AS DATE) = CAST(SYSDATETIME() AS DATE)", procedure)
        self.assertNotIn("CAST(SYSDATETIME() AS TIME)", procedure)
        self.assertIn("GRANT SELECT ON dbo.vw_ThongTinCaLamViec TO rl_ThuNgan", self.sql)

    def test_views_triggers_and_stored_procedures_are_installed(self):
        views = set(re.findall(
            r"CREATE\s+OR\s+ALTER\s+VIEW\s+dbo\.(\w+)", self.sql, re.IGNORECASE
        ))
        triggers = set(re.findall(
            r"CREATE\s+OR\s+ALTER\s+TRIGGER\s+dbo\.(\w+)", self.sql, re.IGNORECASE
        ))
        procedures = set(re.findall(
            r"CREATE\s+OR\s+ALTER\s+PROCEDURE\s+dbo\.(\w+)", self.sql, re.IGNORECASE
        ))
        self.assertGreaterEqual(len(views), 11)
        self.assertIn("trg_Sach_KiemTraLoai", triggers)
        self.assertIn("trg_SanPhamKhac_KiemTraLoai", triggers)
        self.assertGreaterEqual(len(procedures), 50)
        for name in (
            "vw_ThongTinSanPham", "vw_DanhSachHoaDon",
            "vw_DanhSachPhieuNhap", "vw_ThongTinCaLamViec",
            "vw_DanhSachKhuyenMai", "VW_ONLINE_KHACH_HANG_TAO",
            "VW_ONLINE_DON_HANG_TAO",
        ):
            self.assertIn(name, views)
        self.assertIn("trg_CTHD_TruTonKho", triggers)
        self.assertIn("trg_CTDT_KiemTraSoLuongTra", triggers)
        self.assertIn(
            "GRANT EXECUTE ON OBJECT::dbo.sp_CapNhatHoSoKhachHang\n    TO rl_OnlineStoreApi;",
            self.sql,
        )
        self.assertIn(
            "GRANT EXECUTE ON OBJECT::dbo.sp_GhiNhanDangNhapKhachHang\n    TO rl_OnlineStoreApi;",
            self.sql,
        )
        self.assertIn(
            "REVOKE UPDATE ON OBJECT::dbo.KHACH_HANG FROM rl_OnlineStoreApi;",
            self.sql,
        )
        self.assertNotRegex(
            self.sql,
            r"GRANT SELECT \(YEU_CAU_XAC_THUC_EMAIL\)\s+ON dbo\.KHACH_HANG TO rl_OnlineStoreApi;",
        )
        self.assertRegex(
            self.script,
            r"GRANT SELECT \([^)]*\bYEU_CAU_XAC_THUC_EMAIL\b[^)]*\) ON dbo\.KHACH_HANG TO rl_OnlineStoreApi;",
        )
        self.assertRegex(
            self.sql,
            r"GRANT EXECUTE ON OBJECT::dbo\.sp_DoiMatKhauKhachHang\s+TO rl_OnlineStoreApi",
        )
        self.assertIn("SESSION_HASH <> @SESSION_HASH_HIEN_TAI", self.sql)
        for procedure in (
            "sp_TaoTokenKhachHang", "sp_XacThucEmailKhachHang",
            "sp_DatLaiMatKhauKhachHang",
        ):
            self.assertIn(
                f"GRANT EXECUTE ON OBJECT::dbo.{procedure} TO rl_OnlineStoreApi",
                self.sql,
            )
        self.assertNotRegex(
            self.sql,
            r"GRANT (?:SELECT|INSERT|UPDATE|DELETE).*BOOKHUB_CUSTOMER_AUTH_TOKEN",
        )
        for name in (
            "sp_TaoHoaDon", "sp_TaoPhieuNhap", "sp_TaoPhieuDoiTra",
            "sp_ThongKeDoanhThu", "sp_BaoCaoBanHangNgay",
            "sp_BaoCaoTheKho", "sp_HuyDonHangOnline_KhachHang",
            "sp_CapNhatHoSoKhachHang", "sp_GhiNhanDangNhapKhachHang",
            "sp_DoiMatKhauKhachHang", "sp_TaoTokenKhachHang",
            "sp_XacThucEmailKhachHang", "sp_DatLaiMatKhauKhachHang",
        ):
            self.assertIn(name, procedures)

    def test_every_repository_procedure_call_has_a_definition(self):
        definitions = {
            name.lower()
            for name in re.findall(
                r"CREATE\s+OR\s+ALTER\s+PROCEDURE\s+dbo\.(\w+)",
                self.sql,
                re.IGNORECASE,
            )
        }
        called = set()
        for source in self.repository_sources.values():
            called.update(
                name.lower()
                for name in re.findall(r"\bEXEC\s+dbo\.(\w+)", source, re.IGNORECASE)
            )
        self.assertTrue(called)
        self.assertEqual(called - definitions, set())

    def test_core_repositories_do_not_write_directly_to_business_tables(self):
        direct_dml = re.compile(
            r"\b(?:INSERT\s+INTO\s+dbo\.|UPDATE\s+dbo\.|DELETE\s+FROM\s+dbo\.)",
            re.IGNORECASE,
        )
        for path, source in self.repository_sources.items():
            with self.subTest(path=path):
                self.assertIsNone(direct_dml.search(source))

    def test_report_procedures_are_installed_and_granted(self):
        names = (
            "sp_BaoCaoBanHangNgay", "sp_BaoCaoDoanhSoTheoKy",
            "sp_BaoCaoDongTien", "sp_BaoCaoDoanhThuTheoCa",
            "sp_BaoCaoBanTheoKenh", "sp_BaoCaoDonDaGiao", "sp_BaoCaoHangBanChay",
            "sp_BaoCaoDonHuyOnline", "sp_BaoCaoTraHangOnline",
            "sp_BaoCaoDoanhSoNhanVien", "sp_BaoCaoDoanhSoSanPham",
            "sp_BaoCaoKhuyenMai", "sp_BaoCaoChiTietDoiTra",
            "sp_BaoCaoChiTietNhap", "sp_BaoCaoNhapTheoSanPham",
            "sp_BaoCaoNhapTheoNhaCungCap", "sp_BaoCaoTonKho",
            "sp_BaoCaoBienDongKho", "sp_BaoCaoTheKho", "sp_BaoCaoCaLamViec",
        )
        for name in names:
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO rl_QuanLy", self.sql)
                self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO rl_KeToan", self.sql)

    def test_shift_operations_share_the_same_boundary_calculation(self):
        for name in ("sp_DangKyCa", "sp_ChotCa", "sp_XoaCa"):
            procedure = self._procedure(self.sql, name)
            self.assertIn("dbo.vw_ThongTinCaLamViec WITH (UPDLOCK, HOLDLOCK)", procedure)
            self.assertNotIn("DATEDIFF(SECOND", procedure)

    def test_purchase_history_has_one_rule_for_preview_update_and_cancel(self):
        for procedure in ("sp_HuyPhieuNhap", "sp_SuaChiTietPhieuNhap", "sp_KiemTraLichSuKhoSauPhieuNhap"):
            body = self.sql.split("CREATE OR ALTER PROCEDURE dbo." + procedure, 1)[1].split("\nGO", 1)[0]
            self.assertIn("dbo.fn_BienDongSauNhap(@NgayNhap,", body)
        movements = self.sql.split("CREATE OR ALTER FUNCTION dbo.fn_BienDongSauNhap", 1)[1].split("\nGO", 1)[0]
        for table in ("PHIEU_NHAP", "HOA_DON", "GIU_HANG_DON_HANG", "PHIEU_DOI_TRA"):
            self.assertIn("dbo." + table, movements)
        self.assertIn("COALESCE(D.NGAY_NHAP_LAI, G.NGAYCAPNHAT)", movements)

    def test_inventory_and_return_triggers_enforce_integrity(self):
        invoice_trigger = self.sql.split(
            "CREATE OR ALTER TRIGGER dbo.trg_CTHD_TruTonKho", 1
        )[1].split("\nGO", 1)[0]
        return_trigger = self.sql.split(
            "CREATE OR ALTER TRIGGER dbo.trg_CTDT_KiemTraSoLuongTra", 1
        )[1].split("\nGO", 1)[0]
        self.assertIn("WITH (UPDLOCK, HOLDLOCK)", invoice_trigger)
        self.assertIn("THROW 51021", invoice_trigger)
        self.assertIn("SUM(CT.SOLUONG)", return_trigger)

    def test_product_write_procedure_enforces_warehouse_sale_price_rule(self):
        procedure = self._procedure(self.sql, "sp_LuuSanPham")
        self.assertIn("@IsCreate", procedure)
        self.assertIn("@IsManager", procedure)
        self.assertIn("@IsWarehouse", procedure)
        self.assertIn("@GIABAN <> 0", procedure)
        self.assertIn("THROW 53217", procedure)

    def test_online_dispatch_keeps_column_limited_stock_update_for_fulfilment_roles(self):
        self.assertIn("GRANT UPDATE (SLTON) ON dbo.SAN_PHAM TO rl_QuanLy", self.sql)
        self.assertIn("GRANT UPDATE (SLTON) ON dbo.SAN_PHAM TO rl_NhanVienKho", self.sql)

    def test_online_insert_views_are_the_only_insert_route_for_customer_and_order(self):
        for table in ("KHACH_HANG", "DON_HANG_ONLINE"):
            self.assertIn(
                f"REVOKE INSERT ON OBJECT::dbo.{table} FROM rl_OnlineStoreApi",
                self.sql,
            )
        for view in ("VW_ONLINE_KHACH_HANG_TAO", "VW_ONLINE_DON_HANG_TAO"):
            self.assertIn(f"GRANT INSERT ON OBJECT::dbo.{view} TO rl_OnlineStoreApi", self.sql)

    def test_simple_read_procedure_wrappers_are_not_reintroduced(self):
        definitions = {
            name.lower()
            for name in re.findall(
                r"CREATE\s+OR\s+ALTER\s+PROCEDURE\s+dbo\.(\w+)",
                self.sql,
                re.IGNORECASE,
            )
        }
        removed = (
            "sp_DanhSachSanPham", "sp_DanhSachHoaDon", "sp_DanhSachPhieuNhap",
            "sp_DanhSachPhieuDoiTra", "sp_DanhSachDanhMuc",
            "sp_DuKienMaSanPham", "sp_DuKienMaDanhMuc",
            "sp_DuKienMaKhuyenMai", "sp_DuKienMaNhaCungCap",
        )
        for name in removed:
            self.assertNotIn(name.lower(), definitions)


if __name__ == "__main__":
    unittest.main()
