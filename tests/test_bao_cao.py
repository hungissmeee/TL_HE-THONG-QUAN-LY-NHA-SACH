"""Unit tests for bao cao."""

import unittest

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

    def test_revenue_by_shift_report_delegates_and_validates_dates(self):
        self.service.revenue_by_shift_report("2026-01-01", "2026-01-31")
        self.assertEqual(
            self.repository.calls[-1],
            ("revenue_by_shift_report", "2026-01-01", "2026-01-31"),
        )
        with self.assertRaisesRegex(ValueError, "không được lớn hơn"):
            self.service.revenue_by_shift_report("2026-01-31", "2026-01-01")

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

    def test_report_repository_exposes_only_private_fetch_helpers(self):
        import inspect
        source = inspect.getsource(BaoCaoRepository)
        self.assertIn("def _fetch_all(", source)
        self.assertIn("def _fetch_one(", source)
        self.assertNotIn("\n    def fetch_all(", source)
        self.assertNotIn("\n    def fetch_one(", source)

    def test_daily_sales_sql_uses_invoice_level_refund_total_and_outer_alias(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.daily_sales_report(
            "2026-01-01", "2026-01-31", "NV01", "HD"
        )
        self.assertIn("ReturnHeaders AS", repository.sql)
        self.assertIn("I.TENNV LIKE ?", repository.sql)
        self.assertNotIn("NV.TENNV LIKE ?", repository.sql)
        self.assertIn("SUM(COALESCE(TONG_TIEN_HOAN, 0))", repository.sql)
        self.assertNotIn("ReturnLines AS", repository.sql)
        self.assertNotIn("SO_PHIEU_TRA", repository.sql)
        self.assertEqual(
            repository.params,
            ("2026-01-01", "2026-01-31", "NV01",
             "%HD%", "%HD%", "%HD%", "%HD%"),
        )

    def test_daily_sales_projection_matches_pos_report_column_order(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.daily_sales_report("2026-01-01", "2026-01-31", None, "NV01")
        select = repository.sql.split("FROM InvoiceLines I", 1)[0]
        ordered_tokens = [
            "SELECT I.MAHD, I.NGAYLAP, I.SO_LUONG, I.TIEN_HANG,",
            "ROUND(I.TIEN_HANG * I.TYLEGIAM / 100.0, 2)",
            "AS THUC_THU",
            "COALESCE(RH.TIEN_HOAN, 0)",
            "AS DOANH_THU_SAU_HOAN",
            "I.TENNV,",
            "N'Bán hàng'",
        ]
        positions = [select.index(token) for token in ordered_tokens]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("AS TIEN_THUA", select)
        self.assertNotIn("SO_DONG", select)
        self.assertEqual(
            repository.params,
            ("2026-01-01", "2026-01-31",
             "%NV01%", "%NV01%", "%NV01%", "%NV01%"),
        )



    def test_import_detail_projection_puts_product_and_amount_before_extra_fields(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                return []

        repository = CaptureRepository()
        repository.import_detail_report("2026-01-01", "2026-01-31")
        select = repository.sql.split("FROM dbo.PHIEU_NHAP PN", 1)[0]
        ordered_tokens = [
            "SELECT PN.MAPN, PN.NGAYNHAP",
            "COALESCE(NCC.TENNCC, PN.MANCC, N''), CT.MASP",
            "COALESCE(SP.TENSP, N''), COALESCE(SP.DVT, N''),",
            "COALESCE(CT.SOLUONG, 0), COALESCE(CT.DONGIA, 0)",
            "COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0)",
            "COALESCE(PN.SHDNCC, N''), COALESCE(NV.TENNV, PN.MANV, N'')",
        ]
        positions = [select.index(token) for token in ordered_tokens]
        self.assertEqual(positions, sorted(positions))

    def test_current_inventory_projection_starts_with_quantity_and_stock_value(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.current_inventory_report(5, "all", "BOOK")
        self.assertIn("ROW_NUMBER() OVER", repository.sql)
        self.assertIn("AS STT", repository.sql)
        self.assertIn(
            "COALESCE(SP.SLTON, 0) * COALESCE(SP.GIANHAP, 0)",
            repository.sql,
        )
        self.assertEqual(
            repository.params,
            (5, "%BOOK%", "%BOOK%", "%BOOK%"),
        )

    def test_import_product_report_uses_only_persisted_purchase_values(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.import_product_report(
            "2026-01-01", "2026-01-31", "BOOK"
        )
        self.assertIn("SUM(CT.SOLUONG)", repository.sql)
        self.assertIn("SUM(CT.SOLUONG * CT.DONGIA)", repository.sql)
        self.assertIn("COUNT(DISTINCT PN.MAPN)", repository.sql)
        self.assertIn("PN.TRANGTHAI", repository.sql)
        self.assertNotIn("CHIETKHAU", repository.sql.upper())
        self.assertNotIn("TRALAI", repository.sql.upper())
        self.assertEqual(
            repository.params,
            ("2026-01-01", "2026-01-31",
             "%BOOK%", "%BOOK%", "%BOOK%", "%BOOK%"),
        )

    def test_sales_product_projection_matches_product_report_column_order(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = ()

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.sales_by_product_report("2026-01-01", "2026-01-31")
        select = repository.sql.split("FROM dbo.SAN_PHAM SP", 1)[0]
        self.assertIn(
            "SELECT SP.MASP, COALESCE(SP.TENSP, N''), COALESCE(SP.DVT, N''),",
            select,
        )
        self.assertIn(
            "COALESCE(SP.BARCODE, N''), COALESCE(BK.ISBN, N'')",
            select,
        )
        self.assertIn("InvoiceLineBase AS", repository.sql)
        self.assertIn("InvoiceLineRunning AS", repository.sql)
        self.assertIn("InvoiceLineDiscount AS", repository.sql)
        self.assertIn("AllocatedDiscount AS", repository.sql)
        self.assertIn(
            "ROUND(TIEN_HANG_HD * TYLEGIAM / 100.0, 2) AS TIEN_GIAM_HD",
            repository.sql,
        )
        self.assertIn("TIEN_HANG_LUY_KE", repository.sql)
        self.assertIn("TIEN_HANG_TRUOC", repository.sql)
        self.assertIn("CAST(TIEN_GIAM_HD AS DECIMAL(18, 2))", repository.sql)
        self.assertIn("SUM(TIEN_HANG_DONG - TIEN_GIAM_DONG) AS DOANH_THU_THUAN", repository.sql)
        self.assertIn("SUM(SO_LUONG) AS SL_BAN", repository.sql)
        self.assertNotIn(
            "COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0)\n                        * (1 - COALESCE(KM.TYLEGIAM, 0) / 100.0)",
            repository.sql,
        )
        self.assertEqual(repository.sql.count("?"), 4)
        self.assertEqual(
            repository.params,
            ("2026-01-01", "2026-01-31", "2026-01-01", "2026-01-31"),
        )

    def test_stock_movement_uses_historical_opening_and_return_date_adjustments(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.stock_movement_report(
            "2026-11-01", "2026-11-28", "SP001"
        )
        self.assertIn("M.NGAY < B.START_DATE", repository.sql)
        self.assertIn("N'Phiếu đổi trả' AS LOAI_CHUNG_TU", repository.sql)
        self.assertIn("PDT.NGAY_DOI_TRA", repository.sql)
        self.assertIn("CT.GIAVON", repository.sql)
        self.assertIn("CTHD.GIAVON", repository.sql)
        self.assertIn("CTDT.HINH_THUC_XU_LY = 0", repository.sql)
        self.assertIn("CTDT.TINHTRANGHANG = 1", repository.sql)
        self.assertIn("CTDT.HINH_THUC_XU_LY = 1", repository.sql)
        self.assertIn("COALESCE(M.TON_DAU, 0)", repository.sql)
        self.assertIn("+ COALESCE(M.SL_NHAP, 0)", repository.sql)
        self.assertIn("- COALESCE(M.SL_XUAT, 0)", repository.sql)
        self.assertNotIn("SP.SLTON", repository.sql)
        self.assertNotIn("ReturnByInvoiceProduct", repository.sql)
        self.assertEqual(
            repository.params,
            ("2026-11-01", "2026-11-28", "%SP001%", "%SP001%", "%SP001%"),
        )



    def test_stock_card_returns_opening_balance_row_with_pre_period_stock_value(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.stock_card_report("2026-11-01", "2026-11-28", "SP001")
        self.assertIn("N'Số dư đầu kỳ' AS DIEN_GIAI", repository.sql)
        self.assertIn("O.TON_DAU AS TON_SAU", repository.sql)
        self.assertIn("O.TON_DAU * COALESCE(SP.GIANHAP, 0) AS GT_TON", repository.sql)
        self.assertIn("0 AS SORT_ORDER", repository.sql)
        self.assertIn("UNION ALL", repository.sql)
        self.assertNotIn("SP.SLTON", repository.sql)
        self.assertEqual(
            repository.params,
            ("2026-11-01", "2026-11-28", "%SP001%", "%SP001%", "%SP001%"),
        )




    def test_shift_report_binds_all_six_date_placeholders(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.shift_report("2026-11-01", "2026-11-30")
        self.assertEqual(repository.sql.count("?"), 6)
        self.assertEqual(
            repository.params,
            (
                "2026-11-01", "2026-11-30",
                "2026-11-01", "2026-11-30",
                "2026-11-01", "2026-11-30",
            ),
        )
        self.assertIn("FROM dbo.CA_LAM_VIEC C", repository.sql)
        self.assertIn("LEFT JOIN Sales S ON S.MACA = C.MACA", repository.sql)
        self.assertIn("LEFT JOIN Returns R ON R.MACA = C.MACA", repository.sql)

    def test_cash_flow_report_aggregates_sales_imports_and_refunds(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.cash_flow_report("2026-01-01", "2026-01-31", "month")
        self.assertIn("FROM dbo.HOA_DON HD", repository.sql)
        self.assertIn("PN.TONGTRIGIA", repository.sql)
        self.assertIn("FROM dbo.PHIEU_DOI_TRA PDT", repository.sql)
        self.assertIn("PDT.TONG_TIEN_HOAN", repository.sql)
        self.assertIn("ISNULL(PN.TRANGTHAI, 1) = 1", repository.sql)
        self.assertNotIn("TIENKHACHDUA", repository.sql)
        self.assertEqual(repository.sql.count("?"), 6)
        self.assertEqual(
            repository.params,
            (
                "2026-01-01", "2026-01-31",
                "2026-01-01", "2026-01-31",
                "2026-01-01", "2026-01-31",
            ),
        )

    def test_revenue_report_returns_only_seven_requested_columns(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.revenue_report("2026-01-01", "2026-01-31", "month")
        sales_cte = repository.sql.split("Sales AS (", 1)[1].split("ReturnDetails AS (", 1)[0]
        self.assertIn("DATEFROMPARTS(YEAR(NGAYLAP), MONTH(NGAYLAP), 1)", sales_cte)
        self.assertNotIn("HD.NGAYLAP", sales_cte)
        self.assertIn("SUM(COALESCE(CT.SOLUONG, 0)) AS SL_BAN", repository.sql)
        self.assertIn("CT.DONGIA", repository.sql)
        self.assertIn("CT.GIAVON", repository.sql)
        self.assertIn("CTHD.GIAVON", repository.sql)
        self.assertNotIn("SP.GIANHAP", repository.sql)
        self.assertIn("CTDT.TINHTRANGHANG", repository.sql)
        self.assertIn("AS GT_HANG_HONG", repository.sql)
        self.assertIn("PDT.TONG_TIEN_HOAN", repository.sql)
        self.assertIn("AS LOI_NHUAN_UOC_TINH", repository.sql)
        self.assertIn("CTDT.HINH_THUC_XU_LY", repository.sql)
        self.assertNotIn("ShiftCash AS", repository.sql)
        self.assertNotIn("TIEN_MAT_THUC_TE", repository.sql)
        select_start = repository.sql.index("SELECT KY, SL_BAN")
        projection = repository.sql[select_start:repository.sql.index("FROM Totals", select_start)]
        ordered_tokens = [
            "SELECT KY, SL_BAN, DOANH_THU_BAN, GIA_VON,",
            "GT_HANG_HONG, TIEN_HOAN,",
            "DOANH_THU_BAN - GIA_VON - GT_HANG_HONG - TIEN_HOAN",
            "AS LOI_NHUAN_UOC_TINH",
        ]
        positions = [projection.index(token) for token in ordered_tokens]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(repository.sql.count("?"), 6)
        self.assertEqual(
            repository.params,
            (
                "2026-01-01", "2026-01-31",
                "2026-01-01", "2026-01-31",
                "2026-01-01", "2026-01-31",
            ),
        )


    def test_revenue_by_shift_groups_invoices_and_returns_by_original_invoice_shift(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.revenue_by_shift_report("2026-01-01", "2026-01-31")
        self.assertIn("HD.MACA", repository.sql)
        self.assertIn("C.SOCA", repository.sql)
        self.assertIn("PDT.MAHD", repository.sql)
        self.assertIn("INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD", repository.sql)
        self.assertIn("CT.GIAVON", repository.sql)
        self.assertIn("CTHD.GIAVON", repository.sql)
        self.assertNotIn("SP.GIANHAP", repository.sql)
        self.assertIn("CAST(PDT.NGAY_DOI_TRA AS date)", repository.sql)
        self.assertIn("CTDT.TINHTRANGHANG", repository.sql)
        self.assertIn("CTDT.HINH_THUC_XU_LY", repository.sql)
        self.assertIn("P.DOANH_THU - P.GIA_VON", repository.sql)
        self.assertEqual(repository.sql.count("?"), 6)
        self.assertEqual(
            repository.params,
            (
                "2026-01-01", "2026-01-31",
                "2026-01-01", "2026-01-31",
                "2026-01-01", "2026-01-31",
            ),
        )

    def test_employee_report_does_not_multiply_return_header_amounts(self):
        class CaptureRepository(BaoCaoRepository):
            def __init__(self):
                self.sql = ""
                self.params = None

            def _fetch_all(self, sql, params=()):
                self.sql = sql
                self.params = params
                return []

        repository = CaptureRepository()
        repository.sales_by_employee_report("2026-01-01", "2026-01-31")
        self.assertIn("ReturnHeaders AS", repository.sql)
        self.assertNotIn("ReturnLines AS", repository.sql)
        self.assertIn("SUM(COALESCE(PDT.TONG_TIEN_HOAN, 0))", repository.sql)
        self.assertIn("INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD", repository.sql)
        self.assertIn("GROUP BY HD.MANV", repository.sql)
        self.assertEqual(
            repository.params,
            ("2026-01-01", "2026-01-31",
             "2026-01-01", "2026-01-31"),
        )


class ReportCenterTests(unittest.TestCase):
    """Kiểm tra trung tâm báo cáo thống nhất và danh mục POS."""

    def test_employee_return_totals_are_attributed_to_original_invoice_seller(self):
        import inspect
        from core.bao_cao.repository import BaoCaoRepository

        source = inspect.getsource(BaoCaoRepository.sales_by_employee_report)
        self.assertIn("SELECT HD.MANV", source)
        self.assertIn("FROM dbo.PHIEU_DOI_TRA PDT", source)
        self.assertIn("INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD", source)
        self.assertIn("GROUP BY HD.MANV", source)
        self.assertNotIn(
            "SELECT MANV, SUM(COALESCE(TONG_TIEN_HOAN, 0))",
            source,
        )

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

    def test_report_filters_keep_keyword_search_without_employee_selector(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage, REPORTS

        source = inspect.getsource(ReportCenterPage)
        self.assertNotIn("employee_combo", source)
        self.assertIn("self.search_input = QLineEdit()", source)
        self.assertIn('filter_layout.addWidget(self.search_input, 1)', source)
        self.assertIn("QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed", source)
        self.assertNotIn("self.search_input.setMaximumWidth", source)
        self.assertIn('daily_sales_report(start, end, None, keyword)', source)
        self.assertTrue(REPORTS["daily_sales"]["search"])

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

    def test_period_selector_refreshes_period_label_and_wrapped_table_headers(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        source = inspect.getsource(ReportCenterPage)
        self.assertIn("def _on_period_changed(self, *_):", source)
        self.assertIn("self._build_table_headers(REPORTS[self.current_report])", source)
        self.assertIn("period_date_fmt", source)
        build_ui = inspect.getsource(ReportCenterPage._build_ui)
        self.assertIn("setMinimumHeight(46)", build_ui)
        self.assertNotIn("horizontalHeader().setWordWrap", build_ui)

    def test_group_header_and_search_input_use_aligned_expanding_layout(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        source = inspect.getsource(ReportCenterPage._build_ui)
        self.assertIn("filter_layout.addWidget(self.search_input, 1)", source)
        self.assertIn("border: none; selection-background-color: #3B526E", source)
        sync_source = inspect.getsource(ReportCenterPage._sync_footer_widths)
        self.assertIn("self.group_header.setColumnWidth(col, width)", sync_source)

    def test_stock_card_opening_balance_row_merges_all_columns_and_shows_only_product(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        fill_table_source = inspect.getsource(ReportCenterPage._fill_table)
        self.assertIn('str(values[5] or "") == "Số dư đầu kỳ"', fill_table_source)
        self.assertIn("display_value = f\"{product_code} - {product_name}\"", fill_table_source)
        self.assertIn("self.table.setSpan(row, 0, 1, 14)", fill_table_source)
        self.assertNotIn("Số dư đầu kỳ —", fill_table_source)
        self.assertIn("self.table.setSortingEnabled(self.current_report != \"stock_card\")", fill_table_source)

        workbook_source = inspect.getsource(ReportCenterPage._write_workbook)
        self.assertIn("worksheet.merge_range(", workbook_source)
        self.assertIn("row_index, 0, row_index, last_col, label", workbook_source)
        self.assertNotIn("for col in (12, 13)", workbook_source)

    def test_report_center_uses_shared_native_combo_style(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        source = inspect.getsource(ReportCenterPage._build_ui)
        self.assertIn("reportCategoryCombo", source)
        self.assertIn("reportTypeCombo", source)
        self.assertIn("QComboBox", source)
        self.assertNotIn("QToolButton", source)
        self.assertNotIn("QMenu", source)
        self.assertNotIn("QComboBox#", source)
        self.assertNotIn("QComboBox, QDateEdit", source)
        self.assertNotIn("background: #FFFFFF", source)
        self.assertIn("self.report_category_combo.setMinimumWidth(135)", source)
        self.assertIn("self.report_combo.setMinimumWidth(185)", source)
        self.assertIn("QSizePolicy.Policy.Preferred", source)
        self.assertIn("self.report_category_combo.currentIndexChanged.connect", source)
        self.assertIn("self.report_combo.currentIndexChanged.connect", source)
        self.assertNotIn("QTreeWidget", source)
        self.assertIn("ScrollBarAsNeeded", source)

    def test_report_center_does_not_fix_table_or_filter_widths(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        source = inspect.getsource(ReportCenterPage)
        self.assertNotIn("setFixedWidth(", source)
        self.assertNotIn("table_width", source)
        self.assertIn("QSizePolicy.Policy.Ignored", source)
        self.assertIn("self.report_table_frame.setMinimumSize(0, 0)", source)
        self.assertIn("self.table.setMinimumSize(0, 0)", source)

    def test_report_total_is_joined_to_table_in_one_zero_spacing_frame(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        source = inspect.getsource(ReportCenterPage._build_ui)
        self.assertIn("self.report_table_frame = QFrame()", source)
        self.assertIn("report_table_layout.setSpacing(0)", source)
        self.assertIn("report_table_layout.addWidget(self.table, 1)", source)
        self.assertIn("report_table_layout.addWidget(self.footer)", source)
        self.assertNotIn("right.addWidget(self.footer)", source)

    def test_ui_uses_readable_font_sizes_and_hides_implementation_notes(self):
        import inspect
        from ui.styles import MAIN_WINDOW_STYLESHEET
        from ui.bao_cao.trung_tam_bao_cao import REPORTS, ReportCenterPage
        from ui.login import LoginWindow
        from ui.doi_mat_khau import ChangePasswordDialog

        self.assertIn("font-size: 13px;", MAIN_WINDOW_STYLESHEET)
        self.assertNotIn("font-size: 10px;", MAIN_WINDOW_STYLESHEET)
        self.assertNotIn("font-size: 11px;", MAIN_WINDOW_STYLESHEET)
        self.assertTrue(all("description" not in report for report in REPORTS.values()))

        report_ui = inspect.getsource(ReportCenterPage._build_ui)
        self.assertNotIn("description_label", report_ui)
        self.assertNotIn("filter_note", report_ui)

        login_ui = inspect.getsource(LoginWindow.__init__)
        self.assertNotIn("SQL Server", login_ui)
        password_ui = inspect.getsource(ChangePasswordDialog.__init__)
        self.assertNotIn("SQL SERVER", password_ui)

    def test_report_horizontal_scroll_keeps_group_header_and_footer_aligned_at_right_edge(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        build_ui = inspect.getsource(ReportCenterPage._build_ui)
        self.assertGreaterEqual(
            build_ui.count("QAbstractItemView.ScrollMode.ScrollPerPixel"), 3
        )
        self.assertIn("self.table.horizontalHeader().geometriesChanged.connect", build_ui)

        margins_source = inspect.getsource(
            ReportCenterPage._sync_auxiliary_viewport_margins
        )
        self.assertIn("vertical_bar.width() or vertical_bar.sizeHint().width()", margins_source)
        self.assertIn("target.setViewportMargins(0, 0, gutter, 0)", margins_source)

        range_source = inspect.getsource(
            ReportCenterPage._sync_horizontal_scroll_range
        )
        self.assertIn("self.table.horizontalHeader().offset()", range_source)
        self.assertIn("target.horizontalHeader().setOffset(source_offset)", range_source)
        self.assertIn("scrollbar.setRange(source_minimum, source_maximum)", range_source)

        value_source = inspect.getsource(ReportCenterPage._sync_horizontal_scroll)
        self.assertIn("target.horizontalHeader().setOffset(source_offset)", value_source)
        self.assertIn("scrollbar.setValue(value)", value_source)


if __name__ == "__main__":
    unittest.main()
