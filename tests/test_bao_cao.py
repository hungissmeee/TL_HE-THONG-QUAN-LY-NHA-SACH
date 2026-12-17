"""Unit tests for bao cao functionality."""

import unittest
from pathlib import Path

from core.bao_cao.repository import BaoCaoRepository
from core.bao_cao.service import BaoCaoService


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
        self.assertIn("FROM DBO.NHAN_VIEN", code)
        self.assertNotIn("WITH INVOICETOTALS", code)
        self.assertNotIn("WITH BOUNDS", code)
        self.assertIn("EXEC DBO.SP_BAOCAOTHEKHO", code)


if __name__ == "__main__":
    unittest.main()
