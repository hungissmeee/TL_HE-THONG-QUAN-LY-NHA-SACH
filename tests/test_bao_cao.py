"""Unit tests for bao cao functionality."""

import unittest
from pathlib import Path
from tests._test_support import *


class FakeReportRepository(BaoCaoRepository):
    def __init__(self):
        self.calls = []

    def employees(self):
        self.calls.append(("employees",))
        return [("NV01", "Thu ngân 1")]

    def daily_sales_report(self, start, end, employee=None, keyword=""):
        self.calls.append(("daily_sales_report", start, end, employee, keyword))
        return []

    def sales_by_period_report(self, start, end, period="day"):
        self.calls.append(("sales_by_period_report", start, end, period))
        return []

    def sales_by_employee_report(self, start, end, keyword=""):
        self.calls.append(("sales_by_employee_report", start, end, keyword))
        return []

    def sales_by_product_report(self, start, end, keyword=""):
        self.calls.append(("sales_by_product_report", start, end, keyword))
        return []

    def promotion_report(self, start, end, keyword=""):
        self.calls.append(("promotion_report", start, end, keyword))
        return []

    def return_detail_report(self, start, end, keyword=""):
        self.calls.append(("return_detail_report", start, end, keyword))
        return []

    def import_detail_report(self, start, end, keyword=""):
        self.calls.append(("import_detail_report", start, end, keyword))
        return []

    def import_product_report(self, start, end, keyword=""):
        self.calls.append(("import_product_report", start, end, keyword))
        return []

    def import_supplier_report(self, start, end, keyword=""):
        self.calls.append(("import_supplier_report", start, end, keyword))
        return []

    def current_inventory_report(self, threshold, status="all", keyword=""):
        self.calls.append(("current_inventory_report", threshold, status, keyword))
        return []

    def stock_movement_report(self, start, end, keyword=""):
        self.calls.append(("stock_movement_report", start, end, keyword))
        return []

    def stock_card_report(self, start, end, keyword=""):
        self.calls.append(("stock_card_report", start, end, keyword))
        return []

    def cash_flow_report(self, start, end, period="day"):
        self.calls.append(("cash_flow_report", start, end, period))
        return []

    def revenue_report(self, start, end, period="day"):
        self.calls.append(("revenue_report", start, end, period))
        return []

    def revenue_by_shift_report(self, start, end):
        self.calls.append(("revenue_by_shift_report", start, end))
        return []

    def shift_report(self, start, end):
        self.calls.append(("shift_report", start, end))
        return []


class ReportServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeReportRepository()
        self.service = BaoCaoService(self.repository)

    def test_service_exposes_defined_report_methods(self):
        for method in (
            "daily_sales_report", "sales_by_period_report", "cash_flow_report",
            "revenue_report", "revenue_by_shift_report",
            "sales_by_employee_report", "sales_by_product_report",
            "promotion_report", "return_detail_report",
            "import_detail_report", "import_product_report", "import_supplier_report",
            "current_inventory_report", "stock_movement_report",
            "stock_card_report", "shift_report",
        ):
            self.assertTrue(callable(getattr(self.service, method)))
        self.assertFalse(hasattr(self.service, "fetch_all"))
        self.assertFalse(hasattr(self.service, "fetch_one"))

    def test_report_service_validates_date_range(self):
        with self.assertRaisesRegex(ValueError, "không được lớn hơn"):
            self.service.daily_sales_report("2026-12-02", "2026-12-01")

    def test_report_service_rejects_invalid_date(self):
        with self.assertRaisesRegex(ValueError, "không hợp lệ"):
            self.service.shift_report("today", "2026-12-01")

    def test_daily_sales_passes_employee_and_keyword_filters(self):
        self.service.daily_sales_report(
            "2026-11-01", "2026-11-30", "NV01", "HD001"
        )
        self.assertEqual(
            self.repository.calls[-1],
            ("daily_sales_report", "2026-11-01", "2026-11-30", "NV01", "HD001"),
        )

    def test_period_report_accepts_only_supported_periods(self):
        for period in ("day", "month", "year"):
            self.service.sales_by_period_report("2026-01-01", "2026-01-31", period)
        self.assertEqual(
            self.repository.calls[-3:],
            [
                ("sales_by_period_report", "2026-01-01", "2026-01-31", "day"),
                ("sales_by_period_report", "2026-01-01", "2026-01-31", "month"),
                ("sales_by_period_report", "2026-01-01", "2026-01-31", "year"),
            ],
        )
        with self.assertRaisesRegex(ValueError, "thời gian"):
            self.service.sales_by_period_report(
                "2026-01-01", "2026-01-31", "day; DROP TABLE HOA_DON"
            )

    def test_cash_flow_report_delegates_and_validates_period(self):
        self.service.cash_flow_report("2026-01-01", "2026-01-31", "month")
        self.assertEqual(
            self.repository.calls[-1],
            ("cash_flow_report", "2026-01-01", "2026-01-31", "month"),
        )
        with self.assertRaisesRegex(ValueError, "thời gian"):
            self.service.cash_flow_report(
                "2026-01-01", "2026-01-31", "invalid"
            )

    def test_revenue_report_delegates_and_validates_period(self):
        self.service.revenue_report("2026-01-01", "2026-01-31", "month")
        self.assertEqual(
            self.repository.calls[-1],
            ("revenue_report", "2026-01-01", "2026-01-31", "month"),
        )
        with self.assertRaisesRegex(ValueError, "thời gian"):
            self.service.revenue_report(
                "2026-01-01", "2026-01-31", "invalid"
            )

    def test_keyword_length_is_limited(self):
        with self.assertRaisesRegex(ValueError, "100 ký tự"):
            self.service.sales_by_product_report(
                "2026-01-01", "2026-01-31", "x" * 101
            )

    def test_import_product_report_delegates_with_validated_dates_and_keyword(self):
        self.service.import_product_report(
            "2026-11-01", "2026-11-30", "BARCODE01"
        )
        self.assertEqual(
            self.repository.calls[-1],
            ("import_product_report", "2026-11-01", "2026-11-30", "BARCODE01"),
        )
        with self.assertRaisesRegex(ValueError, "không được lớn hơn"):
            self.service.import_product_report("2026-11-30", "2026-11-01")

    def test_current_inventory_validates_threshold_and_status(self):
        self.service.current_inventory_report(10, "low", "book")
        self.assertEqual(
            self.repository.calls[-1],
            ("current_inventory_report", 10, "low", "book"),
        )
        with self.assertRaises(ValueError):
            self.service.current_inventory_report(0, "low")
        with self.assertRaises(ValueError):
            self.service.current_inventory_report(5, "unknown")

    def test_stock_and_shift_reports_delegate_with_validated_dates(self):
        self.service.stock_movement_report("2026-01-01", "2026-01-31", "SP")
        self.service.stock_card_report("2026-01-01", "2026-01-31", "SP")
        self.service.shift_report("2026-01-01", "2026-01-31")
        self.assertEqual(
            self.repository.calls[-3:],
            [
                ("stock_movement_report", "2026-01-01", "2026-01-31", "SP"),
                ("stock_card_report", "2026-01-01", "2026-01-31", "SP"),
                ("shift_report", "2026-01-01", "2026-01-31"),
            ],
        )


class ReportRepositoryProcedureTests(unittest.TestCase):
    """Repository báo cáo chỉ gọi thủ tục; tham số giữ đúng thứ tự."""

    class CaptureRepository(BaoCaoRepository):
        def __init__(self):
            self.calls = []

        def _fetch_all(self, sql, params=()):
            self.calls.append((sql, tuple(params)))
            return []

    def setUp(self):
        self.repository = self.CaptureRepository()

    def assertProcedureCall(self, method, args, procedure, params):
        getattr(self.repository, method)(*args)
        expected_sql = f"EXEC dbo.{procedure}"
        if params:
            expected_sql += " " + ", ".join("?" for _ in params)
        self.assertEqual(
            self.repository.calls[-1],
            (expected_sql, tuple(params)),
        )

    def test_all_report_queries_are_delegated_to_procedures(self):
        cases = [
            ("employees", (), "sp_DanhSachNhanVienBaoCao", ()),
            ("daily_sales_report", ("2026-01-01", "2026-01-31", "NV01", "HD"),
             "sp_BaoCaoBanHangNgay", ("2026-01-01", "2026-01-31", "NV01", "HD")),
            ("sales_by_period_report", ("2026-01-01", "2026-01-31", "month"),
             "sp_BaoCaoDoanhSoTheoKy", ("2026-01-01", "2026-01-31", "month")),
            ("cash_flow_report", ("2026-01-01", "2026-01-31", "year"),
             "sp_BaoCaoDongTien", ("2026-01-01", "2026-01-31", "year")),
            ("revenue_report", ("2026-01-01", "2026-01-31", "day"),
             "sp_ThongKeDoanhThu", ("2026-01-01", "2026-01-31", "day")),
            ("revenue_by_shift_report", ("2026-01-01", "2026-01-31"),
             "sp_BaoCaoDoanhThuTheoCa", ("2026-01-01", "2026-01-31")),
            ("sales_by_employee_report", ("2026-01-01", "2026-01-31", "NV"),
             "sp_BaoCaoDoanhSoNhanVien", ("2026-01-01", "2026-01-31", "NV")),
            ("sales_by_product_report", ("2026-01-01", "2026-01-31", "BOOK"),
             "sp_BaoCaoDoanhSoSanPham", ("2026-01-01", "2026-01-31", "BOOK")),
            ("promotion_report", ("2026-01-01", "2026-01-31", "KM"),
             "sp_BaoCaoKhuyenMai", ("2026-01-01", "2026-01-31", "KM")),
            ("return_detail_report", ("2026-01-01", "2026-01-31", "PDT"),
             "sp_BaoCaoChiTietDoiTra", ("2026-01-01", "2026-01-31", "PDT")),
            ("import_detail_report", ("2026-01-01", "2026-01-31", "PN"),
             "sp_BaoCaoChiTietNhap", ("2026-01-01", "2026-01-31", "PN")),
            ("import_product_report", ("2026-01-01", "2026-01-31", "BOOK"),
             "sp_BaoCaoNhapTheoSanPham", ("2026-01-01", "2026-01-31", "BOOK")),
            ("import_supplier_report", ("2026-01-01", "2026-01-31", "NCC"),
             "sp_BaoCaoNhapTheoNhaCungCap", ("2026-01-01", "2026-01-31", "NCC")),
            ("current_inventory_report", (10, "low", "BOOK"),
             "sp_BaoCaoTonKho", (10, "low", "BOOK")),
            ("stock_movement_report", ("2026-01-01", "2026-01-31", "BOOK"),
             "sp_BaoCaoBienDongKho", ("2026-01-01", "2026-01-31", "BOOK")),
            ("stock_card_report", ("2026-01-01", "2026-01-31", "BOOK"),
             "sp_BaoCaoTheKho", ("2026-01-01", "2026-01-31", "BOOK")),
            ("shift_report", ("2026-01-01", "2026-01-31"),
             "sp_BaoCaoCaLamViec", ("2026-01-01", "2026-01-31")),
        ]
        for method, args, procedure, params in cases:
            with self.subTest(method=method):
                before = len(self.repository.calls)
                self.assertProcedureCall(method, args, procedure, params)
                self.assertEqual(len(self.repository.calls), before + 1)

    def test_empty_optional_filters_are_passed_as_null(self):
        self.repository.daily_sales_report("2026-01-01", "2026-01-31")
        self.assertEqual(
            self.repository.calls[-1],
            (
                "EXEC dbo.sp_BaoCaoBanHangNgay ?, ?, ?, ?",
                ("2026-01-01", "2026-01-31", None, None),
            ),
        )
        self.repository.current_inventory_report()
        self.assertEqual(
            self.repository.calls[-1],
            ("EXEC dbo.sp_BaoCaoTonKho ?, ?, ?", (5, "all", None)),
        )

    def test_report_repository_contains_no_inline_business_selects(self):
        source = Path(__file__).resolve().parents[1] / "core" / "bao_cao" / "repository.py"
        code = source.read_text(encoding="utf-8-sig").upper()
        self.assertNotIn("FROM DBO.", code)
        self.assertNotIn("WITH INVOICETOTALS", code)
        self.assertNotIn("WITH BOUNDS", code)
        self.assertIn("EXEC DBO.SP_BAOCAOTHEKHO", code)


class ReportCenterTests(unittest.TestCase):
    """Kiểm tra trung tâm báo cáo thống nhất và danh mục POS."""

    def test_daily_sales_totals_skip_cancelled_invoices_without_hiding_rows(self):
        import inspect
        from types import SimpleNamespace
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        valid_row = ("HD000001", None, 2, 200, 0, 200, 0, 200, "NV01", "Ca 1", "Hợp lệ", "Bán hàng")
        cancelled_row = ("HD000002", None, 3, 300, 0, 0, 0, 0, "NV01", "Ca 1", "Đã hủy", "Bán hàng")
        page = SimpleNamespace(
            current_report="daily_sales",
            rows=[valid_row, cancelled_row],
        )

        rows_for_totals = ReportCenterPage._rows_for_totals(page)
        self.assertEqual(rows_for_totals, [valid_row])
        self.assertEqual(len(page.rows), 2)  # Dòng hóa đơn hủy vẫn được giữ để tra cứu.

        workbook_source = inspect.getsource(ReportCenterPage._write_workbook)
        self.assertIn("SUMIF", workbook_source)
        self.assertIn("Hợp lệ", workbook_source)
        self.assertIn("self._rows_for_totals()", workbook_source)

    def test_report_center_uses_one_report_page_and_xlsx_export(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage, REPORTS

        self.assertTrue(callable(ReportCenterPage.refresh_data))
        self.assertTrue(callable(ReportCenterPage.export_xlsx))
        self.assertIn("stock_movement", REPORTS)
        self.assertIn("stock_card", REPORTS)
        self.assertIn("daily_sales", REPORTS)
        self.assertIn("sales_time", REPORTS)
        self.assertIn("revenue", REPORTS)
        self.assertIn("revenue_by_shift", REPORTS)
        self.assertIn("shift", REPORTS)
        self.assertEqual(REPORTS["shift"]["method"], "shift_report")
        self.assertEqual(len(REPORTS["shift"]["headers"]), 14)
        self.assertNotIn("cash_flow", REPORTS)
        self.assertIn("import_product", REPORTS)
        source = inspect.getsource(ReportCenterPage.export_xlsx)
        self.assertIn(".xlsx", source)
        self.assertNotIn(".csv", source)

    def test_every_report_menu_item_has_a_report_definition(self):
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage, REPORTS

        menu_keys = {
            key
            for _group_name, items in ReportCenterPage.GROUPS
            for key, _title in items
        }
        self.assertTrue(menu_keys)
        self.assertEqual(menu_keys - set(REPORTS), set())

    def test_report_column_orders_prioritize_operational_fields(self):
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage, REPORTS

        self.assertEqual(
            REPORTS["daily_sales"]["headers"][:6],
            [
                "Mã chứng từ", "Thời gian", "SL sản phẩm",
                "Doanh thu", "Giảm giá", "Thực thu",
            ],
        )
        self.assertNotIn("Tiền thừa", REPORTS["daily_sales"]["headers"])
        self.assertNotIn("Số dòng", REPORTS["daily_sales"]["headers"])
        self.assertEqual(len(REPORTS["daily_sales"]["headers"]), 12)
        self.assertEqual(
            REPORTS["current_inventory"]["headers"],
            [
                "STT", "Mã hàng", "Tên hàng hóa", "ĐVT", "Số lượng tồn",
                "Giá trị tồn*", "Giá nhập hiện tại", "Giá bán", "Mã vạch",
                "Tình trạng",
            ],
        )
        self.assertEqual(
            REPORTS["import_detail"]["headers"],
            [
                "Mã phiếu nhập", "Ngày nhập", "Loại phiếu", "Nhà cung cấp",
                "Mã hàng", "Tên hàng", "ĐVT", "Số lượng",
                "Đơn giá nhập", "Thành tiền", "Số HĐ NCC", "Nhân viên lập",
            ],
        )
        self.assertEqual(
            REPORTS["sales_product"]["headers"][:6],
            [
                "Mã hàng", "Tên hàng", "ĐVT", "Số lượng bán",
                "Doanh số bán", "Doanh thu thuần",
            ],
        )
        self.assertEqual(
            REPORTS["import_product"]["headers"][:6],
            [
                "Mã hàng", "Tên hàng", "ĐVT", "Số lượng mua",
                "Giá trị mua", "Đơn giá bình quân",
            ],
        )
        self.assertEqual(
            REPORTS["stock_movement"]["headers"],
            [
                "Mã hàng", "Tên hàng", "ĐVT",
                "Số lượng", "Giá trị*",
                "Số lượng", "Giá trị",
                "Số lượng", "Giá trị*",
                "Số lượng", "Giá trị*",
            ],
        )
        self.assertEqual(
            REPORTS["stock_movement"]["group_headers"],
            [
                (0, 2, "Thông tin hàng hóa"),
                (3, 4, "Đầu kỳ"),
                (5, 6, "Nhập kho trong kỳ"),
                (7, 8, "Xuất kho trong kỳ"),
                (9, 10, "Cuối kỳ"),
            ],
        )
        self.assertEqual(
            REPORTS["stock_card"]["headers"],
            [
                "Mã hàng", "Tên hàng", "Ngày chứng từ", "Số chứng từ",
                "Loại chứng từ", "Diễn giải", "ĐVT", "Đơn giá",
                "Số lượng", "Giá trị", "Số lượng", "Giá trị",
                "Số lượng", "Giá trị*",
            ],
        )
        self.assertEqual(
            REPORTS["stock_card"]["group_headers"],
            [
                (0, 1, "Thông tin hàng hóa"),
                (2, 7, "Thông tin chứng từ"),
                (8, 9, "Nhập kho"),
                (10, 11, "Xuất kho"),
                (12, 13, "Tồn kho"),
            ],
        )
        self.assertEqual(
            REPORTS["sales_time"]["headers"],
            [
                "Thời gian", "SL đơn bán", "Tổng tiền hàng",
                "Giảm giá HĐ", "Doanh số", "Tiền hoàn",
                "Doanh số sau hoàn theo kỳ",
            ],
        )
        self.assertTrue(REPORTS["revenue"]["period"])
        self.assertEqual(
            REPORTS["revenue"]["headers"],
            [
                "Ngày", "Số lượng", "Doanh thu", "Giá vốn",
                "Giá trị hàng hỏng", "Tiền hoàn", "Lợi nhuận",
            ],
        )
        self.assertEqual(REPORTS["revenue"]["money_cols"], [2, 3, 4, 5, 6])
        self.assertEqual(REPORTS["revenue"]["number_cols"], [1])
        self.assertEqual(REPORTS["revenue"]["date_cols"], [0])
        self.assertEqual(REPORTS["revenue"]["sum_cols"], [1, 2, 3, 4, 5, 6])
        self.assertEqual(
            REPORTS["revenue_by_shift"]["headers"],
            [
                "Ngày", "Ca", "Số lượng", "Doanh thu",
                "Giá vốn", "Giá trị hàng hỏng", "Tiền hoàn", "Lợi nhuận",
            ],
        )
        self.assertEqual(
            REPORTS["revenue_by_shift"]["sum_cols"], [2, 3, 4, 5, 6, 7]
        )
        self.assertNotIn("period", REPORTS["revenue_by_shift"])
        self.assertIn(
            ("revenue_by_shift", "Doanh thu theo ca"),
            dict(ReportCenterPage.GROUPS)["BÁO CÁO DOANH THU"],
        )
        self.assertEqual(
            REPORTS["revenue"]["group_headers"],
            [
                (1, 2, "BÁN HÀNG"),
                (3, 5, "GIÁ VỐN & HOÀN TRẢ"),
                (6, 6, "KẾT QUẢ"),
            ],
        )


class ReportSearchFunctionTests(unittest.TestCase):
    """Bộ lọc từ khóa hỗ trợ tra cứu dữ liệu báo cáo."""

    def test_daily_sales_report_keeps_keyword_filter(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage, REPORTS

        source = inspect.getsource(ReportCenterPage)
        self.assertIn("self.search_input = QLineEdit()", source)
        self.assertIn("daily_sales_report(start, end, None, keyword)", source)
        self.assertTrue(REPORTS["daily_sales"]["search"])


if __name__ == "__main__":
    unittest.main()
