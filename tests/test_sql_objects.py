"""Static contract tests for the SQL Server data-access migration."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SQL_FILE = ROOT / "database" / "sql_objects.sql"
MIGRATION_FILE = (
    ROOT / "database" / "migrations" / "010_install_views_procedures_triggers.sql"
)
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
        cls.sql = read_sql(SQL_FILE)
        cls.repository_sources = {
            path: (ROOT / path).read_text(encoding="utf-8-sig")
            for path in REPOSITORIES
        }

    def test_expected_views_triggers_and_procedures_are_installed(self):
        views = set(re.findall(
            r"CREATE\s+OR\s+ALTER\s+VIEW\s+dbo\.(\w+)",
            self.sql,
            re.IGNORECASE,
        ))
        triggers = set(re.findall(
            r"CREATE\s+OR\s+ALTER\s+TRIGGER\s+dbo\.(\w+)",
            self.sql,
            re.IGNORECASE,
        ))
        procedures = set(re.findall(
            r"CREATE\s+OR\s+ALTER\s+PROCEDURE\s+dbo\.(\w+)",
            self.sql,
            re.IGNORECASE,
        ))

        self.assertGreaterEqual(len(views), 9)
        self.assertEqual(len(triggers), 2)
        self.assertGreaterEqual(len(procedures), 20)
        self.assertIn("vw_ThongTinSanPham", views)
        self.assertIn("vw_DanhSachHoaDon", views)
        self.assertIn("vw_DanhSachPhieuNhap", views)
        self.assertIn("vw_ThongTinCaLamViec", views)
        self.assertIn("vw_DanhSachKhuyenMai", views)
        self.assertIn("trg_CTHD_TruTonKho", triggers)
        self.assertIn("trg_CTDT_KiemTraSoLuongTra", triggers)
        self.assertIn("sp_TaoHoaDon", procedures)
        self.assertIn("sp_TaoPhieuNhap", procedures)
        self.assertIn("sp_TaoPhieuDoiTra", procedures)
        self.assertIn("sp_ThongKeDoanhThu", procedures)

    def test_every_repository_procedure_call_has_a_definition(self):
        procedures = {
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
        self.assertEqual(called - procedures, set())

    def test_core_repositories_do_not_write_directly_to_business_tables(self):
        direct_dml = re.compile(
            r"\b(?:INSERT\s+INTO\s+dbo\.|UPDATE\s+dbo\.|"
            r"DELETE\s+FROM\s+dbo\.)",
            re.IGNORECASE,
        )
        for path, source in self.repository_sources.items():
            with self.subTest(path=path):
                self.assertIsNone(direct_dml.search(source))

    def test_report_procedures_are_installed_and_granted(self):
        names = (
            "sp_DanhSachNhanVienBaoCao",
            "sp_BaoCaoBanHangNgay",
            "sp_BaoCaoDoanhSoTheoKy",
            "sp_BaoCaoDongTien",
            "sp_BaoCaoDoanhThuTheoCa",
            "sp_BaoCaoDoanhSoNhanVien",
            "sp_BaoCaoDoanhSoSanPham",
            "sp_BaoCaoKhuyenMai",
            "sp_BaoCaoChiTietDoiTra",
            "sp_BaoCaoChiTietNhap",
            "sp_BaoCaoNhapTheoSanPham",
            "sp_BaoCaoNhapTheoNhaCungCap",
            "sp_BaoCaoTonKho",
            "sp_BaoCaoBienDongKho",
            "sp_BaoCaoTheKho",
            "sp_BaoCaoCaLamViec",
        )
        for name in names:
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO rl_QuanLy", self.sql)
                self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO rl_KeToan", self.sql)

        migration = read_sql(
            ROOT / "database" / "migrations" / "013_move_reports_to_stored_procedures.sql"
        )
        for name in names:
            with self.subTest(migration=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)

    def test_report_repository_uses_procedures_instead_of_inline_selects(self):
        source = self.repository_sources["core/bao_cao/repository.py"]
        self.assertNotRegex(source, r"\bFROM\s+dbo\.")
        called = set(re.findall(r"\bEXEC\s+dbo\.(\w+)", source, re.IGNORECASE))
        expected = {
            "sp_DanhSachNhanVienBaoCao",
            "sp_BaoCaoBanHangNgay",
            "sp_BaoCaoDoanhSoTheoKy",
            "sp_BaoCaoDongTien",
            "sp_BaoCaoDoanhThuTheoCa",
            "sp_BaoCaoDoanhSoNhanVien",
            "sp_BaoCaoDoanhSoSanPham",
            "sp_BaoCaoKhuyenMai",
            "sp_BaoCaoChiTietDoiTra",
            "sp_BaoCaoChiTietNhap",
            "sp_BaoCaoNhapTheoSanPham",
            "sp_BaoCaoNhapTheoNhaCungCap",
            "sp_BaoCaoTonKho",
            "sp_BaoCaoBienDongKho",
            "sp_BaoCaoTheKho",
            "sp_BaoCaoCaLamViec",
            "sp_ThongKeDoanhThu",
        }
        self.assertEqual(called, expected)

    def test_report_procedures_keep_critical_accounting_and_stock_rules(self):
        daily = self._procedure(self.sql, "sp_BaoCaoBanHangNgay")
        self.assertIn("ReturnHeaders AS", daily)
        self.assertIn("SUM(COALESCE(TONG_TIEN_HOAN, 0))", daily)
        self.assertIn("CASE WHEN I.TRANGTHAI = 1", daily)
        self.assertIn("@MANV IS NULL OR HD.MANV = @MANV", daily)

        product = self._procedure(self.sql, "sp_BaoCaoDoanhSoSanPham")
        self.assertIn("TIEN_HANG_LUY_KE", product)
        self.assertIn("TIEN_HANG_TRUOC", product)
        self.assertIn("TIEN_GIAM_DONG", product)
        self.assertIn("HINH_THUC_XU_LY = 0", product)
        self.assertIn("HINH_THUC_XU_LY = 1", product)

        shift_revenue = self._procedure(self.sql, "sp_BaoCaoDoanhThuTheoCa")
        self.assertIn("DIEU_CHINH_GIA_VON", shift_revenue)
        self.assertIn("CTHD.GIAVON", shift_revenue)
        self.assertIn("P.DOANH_THU - P.GIA_VON", shift_revenue)

        stock_card = self._procedure(self.sql, "sp_BaoCaoTheKho")
        self.assertIn("M.NGAY < B.START_DATE", stock_card)
        self.assertIn("FROM PeriodMovements PM", stock_card)
        self.assertIn("N'Số dư đầu kỳ' AS DIEN_GIAI", stock_card)
        self.assertIn("P.TON_SAU", stock_card)

    def test_shift_read_procedures_are_installed_and_granted(self):
        names_for_all_roles = ("sp_DanhSachCaNhanVien",)
        names_for_manager = (
            "sp_TomTatCaLamViecQuanLy",
            "sp_LichSuCaLamViec",
        )
        for name in names_for_all_roles:
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                for role in ("rl_QuanLy", "rl_ThuNgan", "rl_NhanVienKho", "rl_KeToan"):
                    self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO {role}", self.sql)

        for name in names_for_manager:
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO rl_QuanLy", self.sql)

        view = self.sql.split(
            "CREATE OR ALTER VIEW dbo.vw_ThongTinCaLamViec", 1
        )[1].split("\nGO", 1)[0]
        self.assertIn("AS StartAt", view)
        self.assertIn("AS EndAt", view)
        self.assertIn("CASE WHEN C.TGDONG <= C.TGMO THEN 1 ELSE 0 END", view)

        migration = read_sql(
            ROOT / "database" / "migrations" / "014_move_shift_reads_to_sql_objects.sql"
        )
        self.assertIn("CREATE OR ALTER VIEW dbo.vw_ThongTinCaLamViec", migration)
        for name in (
            "sp_LayVaiTroNhanVien",
            "sp_LayThoiGianMayChu",
            "sp_DanhSachCaDangDienRa",
            "sp_ChiTietCaLamViec",
            "sp_DanhSachNhanVienTrongCa",
            "sp_DanhSachCaNhanVien",
            "sp_TomTatCaLamViecQuanLy",
            "sp_LichSuCaLamViec",
        ):
            self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)

    def test_shift_repository_uses_direct_reads_and_keeps_complex_procedures(self):
        source = self.repository_sources["core/ca_lam_viec/repository.py"]
        self.assertIn("SELECT SYSDATETIME()", source)
        self.assertIn("FROM dbo.vw_ThongTinCaLamViec", source)
        self.assertIn("FROM dbo.LAMCA", source)
        expected = {
            "sp_DanhSachCaNhanVien",
            "sp_TomTatCaLamViecQuanLy",
            "sp_LichSuCaLamViec",
            "sp_DangKyCa",
            "sp_ChotCa",
            "sp_TaoCa",
            "sp_XoaCa",
        }
        called = set(re.findall(r"\bEXEC\s+dbo\.(\w+)", source, re.IGNORECASE))
        self.assertEqual(called, expected)
    def test_shift_read_procedures_preserve_accountant_and_history_rules(self):
        employee_shifts = self._procedure(self.sql, "sp_DanhSachCaNhanVien")
        self.assertIn("@LaKeToan = 1", employee_shifts)
        self.assertIn("@Now >= C.EndAt", employee_shifts)
        self.assertIn("C.TMCUOICA IS NULL", employee_shifts)
        self.assertIn("@Now >= C.StartAt AND @Now < C.EndAt", employee_shifts)
        self.assertIn("MAX(CASE WHEN L.MANV = @MANV THEN 1 ELSE 0 END)", employee_shifts)

        history = self._procedure(self.sql, "sp_LichSuCaLamViec")
        for period in (
            "'all'", "'today'", "'yesterday'", "'7days'", "'30days'",
            "'this_week'", "'this_month'", "'last_month'", "'this_year'", "'custom'",
        ):
            self.assertIn(period, history)
        self.assertIn("@StartDate > @EndDate", history)
        self.assertIn("NV.MANV", history)
        self.assertIn("NV.TENNV", history)
        self.assertIn("N'Đang diễn ra'", history)
        self.assertIn("N'Sắp bắt đầu'", history)
        self.assertIn("N'Đã kết thúc'", history)

        summary = self._procedure(self.sql, "sp_TomTatCaLamViecQuanLy")
        self.assertIn("SERVER_TIME", summary)
        self.assertIn("ACTIVE_SHIFTS", summary)
        self.assertIn("ACTIVE_EMPLOYEES", summary)
        self.assertIn("TODAY_SHIFTS", summary)


    def test_invoice_read_procedures_are_installed_and_granted(self):
        roles = {
            "sp_ThongTinNhanVienVaCaHienTai": ("rl_QuanLy", "rl_ThuNgan"),
            "sp_DanhSachHoaDon": ("rl_QuanLy", "rl_ThuNgan", "rl_KeToan"),
            "sp_KiemTraGiaVaVATHoaDon": ("rl_QuanLy", "rl_ThuNgan"),
            "sp_XacNhanCaHienTai": ("rl_QuanLy", "rl_ThuNgan"),
        }
        migration = read_sql(
            ROOT / "database" / "migrations" / "015_move_invoice_reads_to_sql_objects.sql"
        )
        for name, allowed_roles in roles.items():
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                for role in allowed_roles:
                    self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO {role}", self.sql)
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)

        self.assertNotIn(
            "CREATE OR ALTER PROCEDURE dbo.sp_DanhSachKhuyenMaiDangApDung",
            self.sql,
        )
        self.assertIn(
            "CREATE OR ALTER PROCEDURE dbo.sp_DanhSachKhuyenMaiDangApDung",
            migration,
        )
        migration_023 = read_sql(
            ROOT / "database" / "migrations" / "023_merge_promotion_supplier_list_procedures.sql"
        )
        self.assertIn(
            "DROP PROCEDURE IF EXISTS dbo.sp_DanhSachKhuyenMaiDangApDung",
            migration_023,
        )

        for name in ("sp_ThongTinHoaDon", "sp_ChiTietDongHoaDon"):
            self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)

        employee = self._procedure(self.sql, "sp_ThongTinNhanVienVaCaHienTai")
        self.assertIn("@LaAdmin = 1", employee)
        self.assertIn("vw_ThongTinCaLamViec", employee)
        self.assertIn("C.TMCUOICA IS NULL", employee)

        active_promotions = self._procedure(self.sql, "sp_DanhSachKhuyenMai")
        self.assertIn("@ChiDangApDung BIT = 0", active_promotions)
        self.assertIn("IF @ChiDangApDung = 1", active_promotions)
        self.assertIn("SELECT MAKM, TENKM, TYLEGIAM", active_promotions)
        self.assertIn("IS_ROLEMEMBER(N'rl_QuanLy')", active_promotions)
        self.assertIn(
            "GRANT EXECUTE ON dbo.sp_DanhSachKhuyenMai TO rl_ThuNgan",
            self.sql,
        )

        check_cart = self._procedure(self.sql, "sp_KiemTraGiaVaVATHoaDon")
        self.assertIn("WITH (UPDLOCK, HOLDLOCK)", check_cart)
        self.assertIn("SP.GIABAN = I.DONGIA", check_cart)
        self.assertIn("SP.VAT = I.VAT", check_cart)
        self.assertIn("@TyLeGiamDuKien", check_cart)
        self.assertIn("THROW 51126", check_cart)

        check_shift = self._procedure(self.sql, "sp_XacNhanCaHienTai")
        self.assertIn("WITH (UPDLOCK, HOLDLOCK)", check_shift)
        self.assertIn("C.TMCUOICA IS NULL", check_shift)

    def test_invoice_repository_uses_direct_detail_reads_and_keeps_transaction_procedures(self):
        source = self.repository_sources["core/hoa_don/repository.py"]
        called = set(re.findall(r"\bEXEC\s+dbo\.(\w+)", source, re.IGNORECASE))
        expected = {
            "sp_ThongTinNhanVienVaCaHienTai",
            "sp_DanhSachKhuyenMai",
            "sp_DanhSachHoaDon",
            "sp_KiemTraGiaVaVATHoaDon",
            "sp_XacNhanCaHienTai",
            "sp_TaoHoaDon",
            "sp_HuyHoaDon",
        }
        self.assertEqual(called, expected)
        self.assertIn("@ChiDangApDung = 1", source)
        self.assertIn("FROM dbo.HOA_DON HD", source)
        self.assertIn("FROM dbo.vw_ChiTietHoaDon", source)
    def test_return_read_procedures_are_installed_and_granted(self):
        roles = {
            "sp_KiemTraQuyenQuanLyDoiTra": ("rl_QuanLy",),
            "sp_DongHangHoaDonDoiTra": ("rl_QuanLy",),
            "sp_DanhSachPhieuDoiTra": ("rl_QuanLy", "rl_KeToan"),
        }
        migration = read_sql(
            ROOT / "database" / "migrations" / "016_move_return_reads_to_sql_objects.sql"
        )
        for name, allowed_roles in roles.items():
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                for role in allowed_roles:
                    self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO {role}", self.sql)
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)

        manager = self._procedure(self.sql, "sp_KiemTraQuyenQuanLyDoiTra")
        self.assertIn("USER_NAME() = N'admin'", manager)
        self.assertIn("IS_ROLEMEMBER(N'rl_QuanLy') = 1", manager)
        self.assertIn("VAITRO = N'Quản lý'", manager)

        invoice_items = self._procedure(self.sql, "sp_DongHangHoaDonDoiTra")
        self.assertIn("SUM(COALESCE(CTDT.SOLUONG, 0)) AS DA_XU_LY", invoice_items)
        self.assertIn("DA_HOAN_TIEN", invoice_items)
        self.assertIn("OUTER APPLY", invoice_items)

        for name in (
            "sp_DanhSachHoaDonDuDieuKienDoiTra",
            "sp_ThongTinHoaDonDoiTra",
            "sp_ThongTinPhieuDoiTra",
            "sp_ChiTietDongDoiTra",
            "sp_DanhSachSanPhamXoaMemChoHoan",
        ):
            self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)

        source = self.repository_sources["core/doi_tra/repository.py"]
        self.assertIn("OPENJSON(@MaSanPhamJson)", source)
        self.assertIn("FROM dbo.SAN_PHAM SP", source)

    def test_return_repository_uses_direct_reads_for_simple_return_details(self):
        source = self.repository_sources["core/doi_tra/repository.py"]
        called = set(re.findall(r"\bEXEC\s+dbo\.(\w+)", source, re.IGNORECASE))
        expected = {
            "sp_KiemTraQuyenQuanLyDoiTra",
            "sp_DongHangHoaDonDoiTra",
            "sp_DanhSachPhieuDoiTra",
            "sp_TaoPhieuDoiTra",
            "sp_XoaPhieuDoiTra",
        }
        self.assertEqual(called, expected)
        self.assertIn("FROM dbo.HOA_DON", source)
        self.assertIn("FROM dbo.PHIEU_DOI_TRA PDT", source)
        self.assertIn("FROM dbo.vw_ChiTietDoiTra", source)
    def test_return_dialog_routes_authorization_through_service(self):
        source = (ROOT / "ui" / "doi_tra" / "tao_bieu_mau.py").read_text(encoding="utf-8-sig")
        self.assertNotIn(".cursor()", source)
        self.assertIn("self.service.ensure_manager", source)


    def test_import_read_procedures_are_installed_and_granted(self):
        roles = {
            "sp_DanhSachPhieuNhap": ("rl_QuanLy", "rl_NhanVienKho", "rl_KeToan"),
            "sp_KiemTraLichSuKhoSauPhieuNhap": ("rl_QuanLy", "rl_NhanVienKho", "rl_KeToan"),
        }
        migration = read_sql(
            ROOT / "database" / "migrations" / "017_move_import_reads_to_sql_objects.sql"
        )
        for name, allowed_roles in roles.items():
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                for role in allowed_roles:
                    self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO {role}", self.sql)
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)

        self.assertNotIn(
            "CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhaCungCapChoPhieuNhap",
            self.sql,
        )
        self.assertIn(
            "CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhaCungCapChoPhieuNhap",
            migration,
        )
        migration_023 = read_sql(
            ROOT / "database" / "migrations" / "023_merge_promotion_supplier_list_procedures.sql"
        )
        self.assertIn(
            "DROP PROCEDURE IF EXISTS dbo.sp_DanhSachNhaCungCapChoPhieuNhap",
            migration_023,
        )

        supplier_list = self._procedure(self.sql, "sp_DanhSachNhaCungCap")
        self.assertIn("@ChiChoPhieuNhap BIT = 0", supplier_list)
        self.assertIn("IS_ROLEMEMBER(N'rl_QuanLy')", supplier_list)
        self.assertIn("IS_ROLEMEMBER(N'rl_NhanVienKho')", supplier_list)
        self.assertIn("WHERE ISNULL(IS_DELETED, 0) = 0", supplier_list)

        source = self.repository_sources["core/phieu_nhap/repository.py"]
        self.assertIn("EXEC dbo.sp_DanhSachNhaCungCap @ChiChoPhieuNhap = 1", source)
        self.assertIn("IF @IsAdmin = 1", source)
        self.assertIn("LEFT JOIN dbo.NHAN_VIEN", source)
        self.assertIn("FROM dbo.vw_ChiTietPhieuNhap", source)

        history = self._procedure(self.sql, "sp_KiemTraLichSuKhoSauPhieuNhap")
        self.assertIn("PN.NGAYNHAP > @NgayNhap", history)
        self.assertIn("HD.NGAYLAP > @NgayNhap", history)
        self.assertIn("@KiemTraDoiTra = 1", history)
        self.assertIn("PDT.NGAY_DOI_TRA > @NgayNhap", history)
        self.assertIn("ISNULL(CT_DT.TINHTRANGHANG, 0) = 1", history)
        self.assertIn("ISNULL(CT_DT.HINH_THUC_XU_LY, 0) = 1", history)

    def test_promotion_and_supplier_read_objects_are_installed_and_granted(self):
        promotion_roles = {
            "sp_KiemTraQuyenQuanLy": ("rl_QuanLy",),
            "sp_DanhSachKhuyenMai": ("rl_QuanLy", "rl_ThuNgan"),
            "sp_DuKienMaKhuyenMai": ("rl_QuanLy",),
        }
        supplier_roles = {
            "sp_DanhSachNhaCungCap": ("rl_QuanLy", "rl_NhanVienKho", "rl_KeToan"),
            "sp_DuKienMaNhaCungCap": ("rl_QuanLy",),
        }
        migration = read_sql(
            ROOT / "database" / "migrations" / "018_move_supplier_promotion_reads_to_sql_objects.sql"
        )
        migration_023 = read_sql(
            ROOT / "database" / "migrations" / "023_merge_promotion_supplier_list_procedures.sql"
        )
        self.assertIn("USE CSDLQLNHASACH;", migration_023)
        self.assertIn("CREATE OR ALTER VIEW dbo.vw_DanhSachKhuyenMai", self.sql)
        self.assertIn("GRANT SELECT ON dbo.vw_DanhSachKhuyenMai TO rl_QuanLy", self.sql)
        self.assertIn("CREATE OR ALTER VIEW dbo.vw_DanhSachKhuyenMai", migration)

        for name, roles in {**promotion_roles, **supplier_roles}.items():
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)
                for role in roles:
                    self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO {role}", self.sql)

        for name in ("sp_ThongTinKhuyenMai", "sp_ThongTinNhaCungCap"):
            self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)

        for obsolete in (
            "sp_DanhSachKhuyenMaiDangApDung",
            "sp_DanhSachNhaCungCapChoPhieuNhap",
        ):
            self.assertNotIn(
                f"CREATE OR ALTER PROCEDURE dbo.{obsolete}", self.sql
            )
            self.assertIn(f"DROP PROCEDURE IF EXISTS dbo.{obsolete}", migration_023)

        active = self._procedure(self.sql, "sp_DanhSachKhuyenMai")
        self.assertIn("@ChiDangApDung BIT = 0", active)
        self.assertIn("IF @ChiDangApDung = 1", active)
        self.assertIn("SELECT MAKM, TENKM, TYLEGIAM", active)
        self.assertIn("NGAYBD <= @Now", active)
        self.assertIn("NGAYKT >= @Now", active)
        self.assertIn("IS_ROLEMEMBER(N'rl_QuanLy')", active)
        self.assertIn(
            "GRANT EXECUTE ON dbo.sp_DanhSachKhuyenMai TO rl_ThuNgan",
            self.sql,
        )

        permission = self._procedure(self.sql, "sp_KiemTraQuyenQuanLy")
        self.assertIn("USER_NAME() = N'admin'", permission)
        self.assertIn("IS_ROLEMEMBER(N'rl_QuanLy') = 1", permission)

        next_promotion = self._procedure(self.sql, "sp_DuKienMaKhuyenMai")
        self.assertIn("TABLOCKX, HOLDLOCK", next_promotion)
        self.assertIn("SUBSTRING(MAKM, 3, 18)", next_promotion)
        next_supplier = self._procedure(self.sql, "sp_DuKienMaNhaCungCap")
        self.assertIn("SUBSTRING(MANCC, 4, 17)", next_supplier)
        self.assertNotIn("TABLOCKX", next_supplier)
    def test_promotion_repository_uses_direct_detail_reads(self):
        source = self.repository_sources["core/khuyen_mai/repository.py"]
        called = set(re.findall(r"\bEXEC\s+dbo\.(\w+)", source, re.IGNORECASE))
        self.assertEqual(called, {
            "sp_KiemTraQuyenQuanLy",
            "sp_DanhSachKhuyenMai",
            "sp_DuKienMaKhuyenMai",
            "sp_TaoKhuyenMai",
            "sp_DoiTenKhuyenMai",
            "sp_XoaMemKhuyenMai",
        })
        self.assertIn("SELECT VAITRO FROM dbo.NHAN_VIEN", source)
        self.assertIn("FROM dbo.vw_DanhSachKhuyenMai", source)

    def test_supplier_repository_uses_direct_supplier_detail_reads(self):
        source = self.repository_sources["core/nha_cung_cap/repository.py"]
        called = set(re.findall(r"\bEXEC\s+dbo\.(\w+)", source, re.IGNORECASE))
        self.assertEqual(called, {
            "sp_DanhSachNhaCungCap",
            "sp_DuKienMaNhaCungCap",
            "sp_LuuNhaCungCap",
            "sp_DoiTrangThaiNhaCungCap",
        })
        self.assertIn("SELECT VAITRO FROM dbo.NHAN_VIEN", source)
        self.assertIn("FROM dbo.NHA_CUNG_CAP", source)
    def test_employee_read_and_account_metadata_procedures_are_installed(self):
        names = (
            "sp_DuKienMaNhanVien",
            "sp_ThongTinQuyenTaiKhoanNhanVien",
            "sp_DanhSachVaiTroCSDLNhanVien",
            "sp_KiemTraTaiKhoanSQLNhanVien",
        )
        migration = read_sql(
            ROOT / "database" / "migrations" / "019_move_employee_reads_to_sql_objects.sql"
        )
        for name in names:
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)
        for name in ("sp_DanhSachNhanVien", "sp_ThongTinNhanVien", "sp_LayTenCSDLHienTai"):
            self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)

        next_code = self._procedure(self.sql, "sp_DuKienMaNhanVien")
        self.assertIn("IF @KhoaBang = 1", next_code)
        self.assertIn("WITH (TABLOCKX, HOLDLOCK)", next_code)
        account = self._procedure(self.sql, "sp_KiemTraTaiKhoanSQLNhanVien")
        for column in (
            "SERVER_PRINCIPAL_EXISTS", "DATABASE_PRINCIPAL_EXISTS",
            "SQL_LOGIN_EXISTS", "IS_DISABLED",
        ):
            self.assertIn(column, account)

        account_permissions = self._procedure(
            self.sql, "sp_ThongTinQuyenTaiKhoanNhanVien"
        )
        self.assertIn("sys.server_principals", account_permissions)
        self.assertIn("SP.is_disabled = 0", account_permissions)
        role_membership = self._procedure(
            self.sql, "sp_DanhSachVaiTroCSDLNhanVien"
        )
        self.assertIn("sys.database_role_members", role_membership)
        self.assertIn("sys.database_principals", role_membership)

    def test_employee_repository_uses_direct_profile_reads_and_keeps_admin_metadata_procedures(self):
        source = self.repository_sources["core/nhan_vien/repository.py"]
        self.assertIn("SELECT DB_NAME()", source)
        self.assertIn("FROM dbo.NHAN_VIEN", source)
        called = set(re.findall(r"\bEXEC\s+dbo\.(\w+)", source, re.IGNORECASE))
        self.assertEqual(called, {
            "sp_DuKienMaNhanVien",
            "sp_ThongTinQuyenTaiKhoanNhanVien",
            "sp_DanhSachVaiTroCSDLNhanVien",
            "sp_KiemTraTaiKhoanSQLNhanVien",
            "sp_LuuHoSoNhanVien",
            "sp_CapNhatVaiTroNhanVien",
        })
        for ddl in (
            "CREATE LOGIN", "CREATE USER", "ALTER ROLE",
            "ALTER LOGIN", "DROP USER", "DROP LOGIN",
        ):
            self.assertIn(ddl, source)
    def test_product_read_and_lookup_procedures_are_installed_and_granted(self):
        all_roles = ("rl_QuanLy", "rl_ThuNgan", "rl_NhanVienKho", "rl_KeToan")
        code_roles = ("rl_QuanLy", "rl_NhanVienKho")
        expected = {
            "sp_DanhSachSanPham": all_roles,
            "sp_QuyenSanPhamHienTai": all_roles,
            "sp_DuKienMaSanPham": code_roles,
        }
        migration = read_sql(
            ROOT / "database" / "migrations" / "020_move_product_reads_to_sql_objects.sql"
        )
        for name, roles in expected.items():
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)
                for role in roles:
                    self.assertIn(f"GRANT EXECUTE ON dbo.{name} TO {role}", self.sql)

        listing = self._procedure(self.sql, "sp_DanhSachSanPham")
        self.assertIn("vw_ThongTinSanPham", listing)
        self.assertIn("V.ISBN LIKE", listing)
        self.assertIn("THUOC_TG", listing)
        self.assertIn("THUOC_TL", listing)

        permissions = self._procedure(self.sql, "sp_QuyenSanPhamHienTai")
        self.assertIn("HAS_PERMS_BY_NAME", permissions)
        self.assertIn("IS_ROLEMEMBER(N'rl_QuanLy')", permissions)
        self.assertIn("VAITRO = N'Quản lý'", permissions)

        code = self._procedure(self.sql, "sp_DuKienMaSanPham")
        self.assertIn("IF @KhoaBang = 1", code)
        self.assertIn("WITH (TABLOCKX, HOLDLOCK)", code)

        source = self.repository_sources["core/san_pham/repository.py"]
        self.assertIn("OPENJSON(@SelectedAuthorsJson)", source)
        self.assertIn("OPENJSON(@SelectedGenresJson)", source)
        self.assertIn("WHERE MASP = ? AND IS_DELETED = 0", source)

    def test_product_repository_uses_direct_reads_and_retains_procedure_only_writes(self):
        source = self.repository_sources["core/san_pham/repository.py"]
        expected = {
            "sp_DanhSachSanPham",
            "sp_QuyenSanPhamHienTai",
            "sp_DuKienMaSanPham",
            "sp_LuuSanPham",
            "sp_XoaMemSanPham",
        }
        called = set(re.findall(r"\bEXEC\s+dbo\.(\w+)", source, re.IGNORECASE))
        self.assertEqual(called, expected)
        self.assertIn("FROM dbo.vw_ThongTinSanPham", source)
        self.assertIn("FROM dbo.THUOC_TG", source)
        self.assertIn("FROM dbo.THUOC_TL", source)
        self.assertIn("FROM dbo.TAC_GIA TG", source)
        self.assertIn("FROM dbo.THE_LOAI TL", source)
    def test_invoice_shift_validation_migration_uses_computed_shift_times(self):
        migration = read_sql(
            ROOT / "database" / "migrations" / "015_move_invoice_reads_to_sql_objects.sql"
        )
        procedure = self._procedure(migration, "sp_XacNhanCaHienTai")
        self.assertIn("CROSS APPLY", procedure)
        self.assertIn("ShiftTime.StartAt", procedure)
        self.assertIn("ShiftTime.EndAt", procedure)
        self.assertNotIn("C.StartAt", procedure)
        self.assertNotIn("C.EndAt", procedure)

    def test_shared_catalog_read_procedures_are_installed_and_granted(self):
        names = ("sp_DanhSachDanhMuc", "sp_DuKienMaDanhMuc", "sp_QuyenXoaMemDanhMuc")
        migration = read_sql(
            ROOT / "database" / "migrations" / "021_move_catalog_reads_to_sql_objects.sql"
        )
        for name in names:
            with self.subTest(procedure=name):
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", self.sql)
                self.assertIn(f"CREATE OR ALTER PROCEDURE dbo.{name}", migration)

        for role in ("rl_QuanLy", "rl_ThuNgan", "rl_NhanVienKho", "rl_KeToan"):
            self.assertIn(
                f"GRANT EXECUTE ON dbo.sp_DanhSachDanhMuc TO {role}", self.sql
            )
        for role in ("rl_QuanLy", "rl_NhanVienKho"):
            self.assertIn(
                f"GRANT EXECUTE ON dbo.sp_DuKienMaDanhMuc TO {role}", self.sql
            )

        listing = self._procedure(self.sql, "sp_DanhSachDanhMuc")
        for catalog in ("authors", "genres", "publishers", "brands"):
            self.assertIn(f"@Loai = '{catalog}'", listing)
        self.assertIn("THROW 53701", listing)
        self.assertIn("ISNULL(IS_DELETED, 0) = 0", listing)

        code = self._procedure(self.sql, "sp_DuKienMaDanhMuc")
        for prefix in ("'TG'", "'TL'", "'NXB'", "'TH'"):
            self.assertIn(prefix, code)
        self.assertIn("WITH (TABLOCKX, HOLDLOCK)", code)
        self.assertIn("IF @KhoaBang = 1", code)

        permission = self._procedure(self.sql, "sp_QuyenXoaMemDanhMuc")
        self.assertIn("HAS_PERMS_BY_NAME", permission)
        for role in ("rl_QuanLy", "rl_ThuNgan", "rl_NhanVienKho", "rl_KeToan"):
            self.assertIn(
                f"GRANT EXECUTE ON dbo.sp_QuyenXoaMemDanhMuc TO {role}", self.sql
            )

    def test_catalog_repository_does_not_keep_inline_reads_or_dynamic_table_names(self):
        source = self.repository_sources["core/danh_muc/repository.py"]
        self.assertNotRegex(source, r"\bSELECT\b")
        self.assertNotRegex(source, r"\b(?:FROM|JOIN)\s+dbo\.")
        self.assertIn("EXEC dbo.sp_DanhSachDanhMuc", source)
        self.assertIn("EXEC dbo.sp_DuKienMaDanhMuc", source)
        self.assertIn("EXEC dbo.sp_QuyenXoaMemDanhMuc", source)
        self.assertIn('"authors"', source)
        self.assertIn('"genres"', source)
        self.assertIn('"publishers"', source)
        self.assertIn('"brands"', source)

    def test_inventory_triggers_enforce_stock_and_return_limits(self):
        stock_trigger = self.sql.split(
            "CREATE OR ALTER TRIGGER dbo.trg_CTHD_TruTonKho", 1
        )[1].split("\nGO", 1)[0]
        return_trigger = self.sql.split(
            "CREATE OR ALTER TRIGGER dbo.trg_CTDT_KiemTraSoLuongTra", 1
        )[1].split("\nGO", 1)[0]
        self.assertIn("SUM(SOLUONG)", stock_trigger)
        self.assertIn("SP.SLTON >= CT.SOLUONG", stock_trigger)
        self.assertIn("THROW", stock_trigger)
        self.assertIn("SOLUONG_DA_XU_LY", return_trigger)
        self.assertIn("R.SOLUONG_DA_XU_LY > HD.SOLUONG", return_trigger)
        self.assertIn("THROW", return_trigger)

    def test_procedure_only_write_permissions_are_enforced(self):
        self.assertIn(
            "REVOKE INSERT ON OBJECT::dbo.HOA_DON FROM rl_ThuNgan",
            self.sql,
        )
        self.assertIn(
            "REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (SLTON) FROM rl_ThuNgan",
            self.sql,
        )
        self.assertIn(
            "GRANT EXECUTE ON dbo.sp_TaoHoaDon TO rl_ThuNgan",
            self.sql,
        )
        self.assertIn(
            "GRANT EXECUTE ON dbo.sp_TaoPhieuNhap TO rl_NhanVienKho",
            self.sql,
        )

    def test_fresh_install_script_and_initial_migration_have_separate_lifecycles(self):
        initial_migration = read_sql(MIGRATION_FILE)
        self.assertIn(
            "CREATE OR ALTER PROCEDURE dbo.sp_LayVaiTroNhanVien",
            initial_migration,
        )
        self.assertIn(
            "CREATE OR ALTER PROCEDURE dbo.sp_DanhSachKhuyenMaiDangApDung",
            initial_migration,
        )
        self.assertNotIn(
            "CREATE OR ALTER PROCEDURE dbo.sp_LayVaiTroNhanVien",
            self.sql,
        )
        self.assertNotEqual(read_sql(SQL_FILE), initial_migration)

    def test_removed_simple_read_procedures_are_dropped_by_migration_022(self):
        names = (
            "sp_LayVaiTroNhanVien",
            "sp_LayThoiGianMayChu",
            "sp_DanhSachCaDangDienRa",
            "sp_ChiTietCaLamViec",
            "sp_DanhSachNhanVienTrongCa",
            "sp_LayTenCSDLHienTai",
            "sp_ThongTinHoaDon",
            "sp_ChiTietDongHoaDon",
            "sp_DanhSachHoaDonDuDieuKienDoiTra",
            "sp_ThongTinHoaDonDoiTra",
            "sp_ThongTinPhieuDoiTra",
            "sp_ChiTietDongDoiTra",
            "sp_NhanVienLapPhieuNhap",
            "sp_ThongTinPhieuNhap",
            "sp_ChiTietPhieuNhap",
            "sp_ThongTinNhaCungCap",
            "sp_ThongTinNhanVien",
            "sp_ThongTinKhuyenMai",
            "sp_ThongTinSanPham",
            "sp_ThongTinSanPhamChoSua",
            "sp_DanhSachTacGiaCuaSanPham",
            "sp_DanhSachTheLoaiCuaSanPham",
            "sp_DanhSachNhaXuatBanChoSanPham",
            "sp_DanhSachThuongHieuChoSanPham",
            "sp_ChiTietSachSanPham",
            "sp_DanhSachTenTacGiaCuaSanPham",
            "sp_DanhSachTenTheLoaiCuaSanPham",
            "sp_ChiTietSanPhamKhac",
            "sp_DanhSachSanPhamXoaMemChoHoan",
            "sp_DanhSachTacGiaChoSanPham",
            "sp_DanhSachTheLoaiChoSanPham",
        )
        migration = read_sql(
            ROOT / "database" / "migrations" / "022_replace_simple_read_procedures_with_select.sql"
        )
        self.assertIn("USE CSDLQLNHASACH;", migration)
        for name in names:
            with self.subTest(procedure=name):
                self.assertNotRegex(
                    self.sql,
                    rf"CREATE\s+OR\s+ALTER\s+PROCEDURE\s+dbo\.{name}\b",
                )
                self.assertIn(f"DROP PROCEDURE IF EXISTS dbo.{name}", migration)


    def test_read_migrations_are_database_scoped_and_app_deploy_order_is_documented(self):
        migration_022 = read_sql(
            ROOT / "database" / "migrations" / "022_replace_simple_read_procedures_with_select.sql"
        )
        migration_023 = read_sql(
            ROOT / "database" / "migrations" / "023_merge_promotion_supplier_list_procedures.sql"
        )
        readme = read_sql(ROOT / "README.md")

        self.assertIn("USE CSDLQLNHASACH;", migration_022)
        self.assertIn("USE CSDLQLNHASACH;", migration_023)
        self.assertIn(
            "Không áp dụng migration 022 trước khi cập nhật mã nguồn ứng dụng.",
            readme,
        )
        self.assertIn(
            "Không áp dụng migration 023 trước khi cập nhật mã ứng dụng",
            readme,
        )
        self.assertLess(
            readme.index("022_replace_simple_read_procedures_with_select.sql"),
            readme.index("023_merge_promotion_supplier_list_procedures.sql"),
        )

    @staticmethod
    def _procedure(sql, name):
        declaration = re.search(
            rf"^CREATE\s+OR\s+ALTER\s+PROCEDURE\s+dbo\.{re.escape(name)}(?=\s|$)",
            sql,
            re.IGNORECASE | re.MULTILINE,
        )
        if declaration is None:
            raise AssertionError(f"Không tìm thấy Stored Procedure dbo.{name}.")
        end = sql.index("\nGO", declaration.start())
        return sql[declaration.start():end]

    def test_document_codes_use_transaction_scoped_locks_before_row_locks(self):
        cases = {
            "sp_TaoHoaDon": "WITH (UPDLOCK, HOLDLOCK)",
            "sp_TaoPhieuNhap": "WITH (UPDLOCK, HOLDLOCK)",
            "sp_TaoPhieuDoiTra": "WITH (UPDLOCK, HOLDLOCK)",
        }
        for name, row_lock in cases.items():
            with self.subTest(procedure=name):
                source = self._procedure(self.sql, name)
                self.assertIn("sys.sp_getapplock", source)
                self.assertLess(source.index("sys.sp_getapplock"), source.index(row_lock))
                self.assertNotIn("TABLOCKX", source)
                self.assertIn("@LockOwner = 'Transaction'", source)

    def test_product_code_generation_does_not_take_a_table_exclusive_lock(self):
        source = self._procedure(self.sql, "sp_LuuSanPham")
        self.assertIn("sys.sp_getapplock", source)
        self.assertNotIn("TABLOCKX", source)
        self.assertLess(
            source.index("sys.sp_getapplock"),
            source.index("WHERE BARCODE = @BARCODE"),
        )

    def test_purchase_mutations_share_a_lock_before_the_import_header_lock(self):
        names = (
            "sp_TaoPhieuNhap",
            "sp_HuyPhieuNhap",
            "sp_SuaThongTinPhieuNhap",
            "sp_SuaChiTietPhieuNhap",
        )
        for name in names:
            with self.subTest(procedure=name):
                source = self._procedure(self.sql, name)
                self.assertIn("@Resource = N'CSDLQLNHASACH:PhieuNhap'", source)
                lock_pos = source.index("sys.sp_getapplock")
                row_pos = source.find("FROM dbo.PHIEU_NHAP WITH (UPDLOCK, HOLDLOCK)")
                self.assertGreaterEqual(row_pos, 0)
                self.assertLess(lock_pos, row_pos)

    def test_return_create_and_delete_share_one_lock(self):
        for name in ("sp_TaoPhieuDoiTra", "sp_XoaPhieuDoiTra"):
            with self.subTest(procedure=name):
                source = self._procedure(self.sql, name)
                self.assertIn("@Resource = N'CSDLQLNHASACH:PhieuDoiTra'", source)
                self.assertLess(
                    source.index("sys.sp_getapplock"),
                    source.find("FROM dbo.PHIEU_DOI_TRA WITH (UPDLOCK, HOLDLOCK)")
                    if "FROM dbo.PHIEU_DOI_TRA WITH (UPDLOCK, HOLDLOCK)" in source
                    else source.find("FROM dbo.HOA_DON HD WITH (UPDLOCK, HOLDLOCK)"),
                )

    def test_return_flags_are_validated_before_bit_conversion(self):
        source = self._procedure(self.sql, "sp_TaoPhieuDoiTra")
        validation = source.index("FROM OPENJSON(@ChiTietJson) AS Item")
        insert_items = source.index("INSERT INTO @Items", validation)
        validation_source = source[validation:insert_items]

        self.assertIn("[type] = 2", validation_source)
        self.assertIn("[value] IN (N'0', N'1')", validation_source)
        self.assertIn("CONDITION_COUNT", validation_source)
        self.assertIn("ACTION_COUNT", validation_source)
        self.assertLess(validation, insert_items)

    def test_shift_creation_enforces_three_fixed_shift_numbers_and_hours(self):
        source = self._procedure(self.sql, "sp_TaoCa")
        self.assertIn("@SOCA IS NULL", source)
        self.assertIn("@SOCA <= 0", source)
        self.assertIn("@TGMO >= @TGDONG", source)
        self.assertIn("@SOCA NOT IN (1, 2, 3)", source)
        self.assertIn("@TGMO = CAST('07:00:00' AS TIME(7))", source)
        self.assertIn("@TGDONG = CAST('12:00:00' AS TIME(7))", source)
        self.assertIn("@TGMO = CAST('12:00:00' AS TIME(7))", source)
        self.assertIn("@TGDONG = CAST('17:00:00' AS TIME(7))", source)
        self.assertIn("@TGMO = CAST('17:00:00' AS TIME(7))", source)
        self.assertIn("@TGDONG = CAST('22:00:00' AS TIME(7))", source)
        self.assertIn("THROW 52205", source)

    def test_fixed_shift_table_constraint_exists_for_fresh_install_and_upgrade(self):
        fresh_schema = read_sql(ROOT / "database" / "script.sql")
        migration = read_sql(
            ROOT / "database" / "migrations" / "012_restore_fixed_shift_schedule.sql"
        )
        self.assertIn("CK_CA_LAM_VIEC_CA_CO_DINH", fresh_schema)
        self.assertIn("CK_CA_LAM_VIEC_CA_CO_DINH", migration)
        self.assertIn("THROW 51202", migration)

    def test_return_deletion_rejects_invalid_same_product_exchange_data(self):
        source = self._procedure(self.sql, "sp_XoaPhieuDoiTra")
        validation = source.index("HINH_THUC_XU_LY = 1")
        stock_reversal = source.index("UPDATE SP", validation)
        validation_source = source[validation:stock_reversal]
        self.assertIn("TINHTRANGHANG <> 0", validation_source)
        self.assertIn("THROW 51908", validation_source)

    def test_restore_fixed_shift_migration_reinstates_original_constraints(self):
        migration = ROOT / "database" / "migrations" / "012_restore_fixed_shift_schedule.sql"
        source = migration.read_text(encoding="utf-8-sig")
        self.assertIn("CHECK (TGMO < TGDONG)", source)
        self.assertIn("CHECK (SOCA > 0)", source)
        self.assertIn("CK_CA_LAM_VIEC_CA_CO_DINH", source)
        self.assertIn("THROW 51202", source)
        self.assertIn("TGMO >= TGDONG", source)

    def test_product_save_serializes_new_and_existing_product_writes(self):
        source = self._procedure(self.sql, "sp_LuuSanPham")
        self.assertIn("@Resource = N'CSDLQLNHASACH:SanPham'", source)
        self.assertLess(
            source.index("sys.sp_getapplock"),
            source.index("IF @BARCODE IS NOT NULL AND EXISTS"),
        )
        self.assertNotIn("TABLOCKX", source)

    def test_sql_procedures_enforce_service_level_business_validation(self):
        invoice = self._procedure(self.sql, "sp_TaoHoaDon")
        purchase = self._procedure(self.sql, "sp_TaoPhieuNhap")
        product = self._procedure(self.sql, "sp_LuuSanPham")

        self.assertRegex(invoice, r"DONGIA\s*<=\s*0")
        self.assertIn(
            "NULLIF(LTRIM(RTRIM(@LOAIPHIEUNHAP)), N'') IS NULL",
            purchase,
        )
        self.assertIn("ISNULL(NXB.IS_DELETED, 0) = 0", product)
        self.assertIn("ISNULL(T.IS_DELETED, 0) = 1", product)
        self.assertIn("TTG.MASP = @MASP AND TTG.MATG = A.MATG", product)
        self.assertIn("TTL.MASP = @MASP AND TTL.MATL = G.MATL", product)
        self.assertIn("SPK.MASP = @MASP AND SPK.MATH = @MATH", product)

if __name__ == "__main__":
    unittest.main()
