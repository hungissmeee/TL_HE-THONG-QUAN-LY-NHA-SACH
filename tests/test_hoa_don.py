"""Unit tests for hoa don."""

import unittest

from tests._test_support import *


class FakeInvoiceRepository(HoaDonRepository):
    def __init__(self):
        self.created = None
        self.cancelled = None

    def create_invoice(self, payload, is_admin=False):
        self.created = (payload, is_admin)
        return "HD000001"

    def cancel_invoice(self, invoice_code, username, role, is_admin=False):
        self.cancelled = (invoice_code, username, role, is_admin)
        return True


class InvoiceServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeInvoiceRepository()
        self.service = HoaDonService(self.repository)

    def valid_payload(self):
        return {
            "employee": {"manv": "NV001", "tennv": "Thu ngân A"},
            "active_shift": {"maca": 10},
            "cart": {
                "SP001": {"quantity": 2, "price": "100.25", "vat": "8", "stock": 5},
                "SP002": {"quantity": 1, "price": "50", "vat": "0", "stock": 3},
            },
            "promotion_code": "KM01",
            "discount_rate": "10",
            "cash": "300",
        }

    def test_invoice_total_discount_and_change_are_calculated(self):
        code = self.service.create_invoice(self.valid_payload())
        payload, is_admin = self.repository.created
        self.assertEqual(code, "HD000001")
        self.assertFalse(is_admin)
        self.assertEqual(payload["subtotal"], Decimal("250.50"))
        self.assertEqual(payload["discount"], Decimal("25.05"))
        self.assertEqual(payload["total"], Decimal("225.45"))
        self.assertEqual(payload["change"], Decimal("74.55"))
        self.assertEqual(payload["cart"]["SP001"]["price"], Decimal("100.25"))

    def test_admin_can_create_invoice_without_employee_or_shift(self):
        data = self.valid_payload()
        data["employee"] = {"manv": None, "tennv": "Admin"}
        data["active_shift"] = None
        code = self.service.create_invoice(data, is_admin=True)
        payload, is_admin = self.repository.created
        self.assertEqual(code, "HD000001")
        self.assertTrue(is_admin)
        self.assertIsNone(payload["employee"]["manv"])
        self.assertIsNone(payload["active_shift"])

    def test_non_admin_requires_active_shift(self):
        data = self.valid_payload()
        data["active_shift"] = None
        with self.assertRaisesRegex(PermissionError, "ca làm việc"):
            self.service.create_invoice(data)

    def test_invoice_rejects_empty_cart(self):
        data = self.valid_payload()
        data["cart"] = {}
        with self.assertRaisesRegex(ValueError, "chưa có sản phẩm"):
            self.service.create_invoice(data)

    def test_invoice_rejects_insufficient_stock(self):
        data = self.valid_payload()
        data["cart"]["SP001"]["stock"] = 1
        with self.assertRaisesRegex(ValueError, "không đủ tồn kho"):
            self.service.create_invoice(data)

    def test_invoice_rejects_insufficient_cash(self):
        data = self.valid_payload()
        data["cash"] = "100"
        with self.assertRaisesRegex(ValueError, "chưa đủ tiền"):
            self.service.create_invoice(data)

    def test_invoice_rejects_discount_without_promotion(self):
        data = self.valid_payload()
        data["promotion_code"] = None
        with self.assertRaisesRegex(ValueError, "chưa chọn khuyến mãi"):
            self.service.create_invoice(data)

    def test_invoice_rejects_discount_above_one_hundred_percent(self):
        data = self.valid_payload()
        data["discount_rate"] = "101"
        with self.assertRaisesRegex(ValueError, "không được vượt quá"):
            self.service.create_invoice(data)

    def test_invoice_rejects_non_positive_quantity(self):
        data = self.valid_payload()
        data["cart"]["SP001"]["quantity"] = 0
        with self.assertRaisesRegex(ValueError, "phải lớn hơn 0"):
            self.service.create_invoice(data)

    def test_invoice_rejects_invalid_price(self):
        data = self.valid_payload()
        data["cart"]["SP001"]["price"] = "-1"
        with self.assertRaisesRegex(ValueError, "Đơn giá"):
            self.service.create_invoice(data)

    def test_invoice_rejects_vat_above_one_hundred(self):
        data = self.valid_payload()
        data["cart"]["SP001"]["vat"] = "101"
        with self.assertRaisesRegex(ValueError, "không được vượt quá"):
            self.service.create_invoice(data)

    def test_cancel_invoice_normalizes_code(self):
        self.assertTrue(self.service.cancel_invoice(
            " HD000001 ", "NV001", "Thu ngân"
        ))
        self.assertEqual(
            self.repository.cancelled,
            ("HD000001", "NV001", "Thu ngân", False),
        )


class InvoiceCostSnapshotTests(unittest.TestCase):
    def test_invoice_persists_cost_captured_under_product_lock(self):
        class FakeCursor:
            def __init__(self):
                self.calls = []
                self.last_sql = ""
                self.rowcount = 1

            def execute(self, sql, *params):
                self.last_sql = sql
                self.calls.append((sql, params))
                return self

            def fetchone(self):
                if "ORIGINAL_LOGIN()" in self.last_sql:
                    return ("admin",)
                if "SELECT GIABAN, VAT, GIANHAP" in self.last_sql:
                    return (Decimal("100.25"), Decimal("8.00"), Decimal("50.75"))
                if "MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAHD" in self.last_sql:
                    return (0,)
                return None

            def close(self):
                pass

        class FakeConnection:
            def __init__(self):
                self.fake_cursor = FakeCursor()
                self.committed = False
                self.rolled_back = False

            def cursor(self):
                return self.fake_cursor

            def commit(self):
                self.committed = True

            def rollback(self):
                self.rolled_back = True

        connection = FakeConnection()
        repository = HoaDonRepository(connection)
        code = repository.create_invoice({
            "employee": {"manv": None},
            "active_shift": None,
            "cart": {
                "SP001": {
                    "quantity": 2,
                    "price": Decimal("100.25"),
                    "vat": Decimal("8.00"),
                }
            },
            "promotion_code": None,
            "discount_rate": Decimal("0"),
            "cash": Decimal("200.50"),
        }, is_admin=True)

        self.assertEqual(code, "HD000001")
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)
        sql_calls = connection.fake_cursor.calls
        cost_read = next(call for call in sql_calls if "SELECT GIABAN, VAT, GIANHAP" in call[0])
        self.assertIn("UPDLOCK, HOLDLOCK", cost_read[0])
        detail_insert = next(call for call in sql_calls if "INSERT INTO dbo.CHI_TIET_HOA_DON" in call[0])
        self.assertIn("GIAVON", detail_insert[0])
        self.assertEqual(detail_insert[1][-1], Decimal("50.75"))


class InvoiceSafetyTests(unittest.TestCase):
    """Kiểm thử các quy tắc chống hoàn kho trùng và xác thực ca khi lưu."""

    class ShiftCursor:
        def __init__(self, result):
            self.result = result
            self.sql = None
            self.params = None

        def execute(self, sql, *params):
            self.sql = sql
            self.params = params
            return self

        def fetchone(self):
            return self.result

    def test_invoice_cancel_rejects_existing_return_voucher(self):
        InvoiceWindow._assert_no_return_vouchers(False)
        with self.assertRaises(RuntimeError):
            InvoiceWindow._assert_no_return_vouchers(True)

    def test_invoice_list_rounds_discount_before_subtracting(self):
        class CapturingCursor:
            def __init__(self):
                self.sql = None
                self.params = None

            def execute(self, sql, *params):
                self.sql = sql
                self.params = params
                return self

            def fetchall(self):
                return []

            def close(self):
                pass

        class FakeConnection:
            def __init__(self):
                self.query_cursor = CapturingCursor()

            def cursor(self):
                return self.query_cursor

        connection = FakeConnection()
        repository = HoaDonRepository(connection)
        self.assertEqual(
            repository.list_invoices("2026-11-01", "2026-11-29"),
            [],
        )

        sql = connection.query_cursor.sql
        self.assertIn(
            "COALESCE(SUM(CT.DONGIA * CT.SOLUONG), 0)\n"
            "                        - ROUND(",
            sql,
        )
        self.assertIn(
            "COALESCE(KM.TYLEGIAM, 0) / 100.0,\n"
            "                            2",
            sql,
        )
        self.assertIn(") AS TOTAL_AMOUNT", sql)
        self.assertNotIn(
            "* (1 - COALESCE(KM.TYLEGIAM, 0) / 100.0)",
            sql,
        )
        self.assertEqual(
            connection.query_cursor.params,
            ("2026-11-01", "2026-11-29"),
        )

    def test_invoice_list_rounding_matches_half_up_discount_calculation(self):
        subtotal = Decimal("2.00")
        discount_rate = Decimal("0.25")
        discount = (
            subtotal * discount_rate / Decimal("100")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total = (subtotal - discount).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        self.assertEqual(discount, Decimal("0.01"))
        self.assertEqual(total, Decimal("1.99"))

    def test_cart_price_and_vat_are_revalidated_before_invoice_save(self):
        class SequentialCursor:
            def __init__(self, rows):
                self.rows = iter(rows)
                self.sql = []

            def execute(self, sql, *params):
                self.sql.append((sql, params))
                return self

            def fetchone(self):
                return next(self.rows)

        cursor = SequentialCursor([
            ("100.00", "8.00", "50.00"),
            ("15.00",),
        ])
        cart = {
            "SP001": {"price": Decimal("100.00"), "vat": Decimal("8.00")}
        }

        CreateInvoiceDialog._assert_cart_prices_unchanged(
            cursor, cart, "KM01", Decimal("15.00")
        )
        self.assertEqual(len(cursor.sql), 2)
        self.assertIn("ISNULL(IS_DELETED, 0) = 0", cursor.sql[0][0])
        self.assertIn("SYSDATETIME()", cursor.sql[1][0])

    def test_cart_price_change_rejects_invoice_save(self):
        class SequentialCursor:
            def execute(self, sql, *params):
                return self

            def fetchone(self):
                return ("125.00", "8.00")

        cart = {
            "SP001": {"price": Decimal("100.00"), "vat": Decimal("8.00")}
        }
        with self.assertRaises(RuntimeError):
            CreateInvoiceDialog._assert_cart_prices_unchanged(
                SequentialCursor(), cart, None, Decimal("0")
            )

    def test_expired_promotion_rejects_invoice_save(self):
        class SequentialCursor:
            def __init__(self):
                self.calls = 0

            def execute(self, sql, *params):
                self.calls += 1
                return self

            def fetchone(self):
                return None

        with self.assertRaises(RuntimeError):
            CreateInvoiceDialog._assert_cart_prices_unchanged(
                SequentialCursor(), {}, "KM01", Decimal("10.00")
            )

    def test_active_shift_validation_queries_current_database_state(self):
        cursor = self.ShiftCursor((12,))
        employee = {"manv": "NV01"}
        shift = {"maca": 12}

        CreateInvoiceDialog._assert_active_shift(cursor, employee, shift)

        self.assertEqual(cursor.params, ("NV01", 12))
        self.assertIn("SYSDATETIME()", cursor.sql)
        self.assertIn("C.TMCUOICA IS NULL", cursor.sql)
        self.assertIn("dbo.LAMCA", cursor.sql)

    def test_active_shift_validation_rejects_expired_or_unregistered_shift(self):
        cursor = self.ShiftCursor(None)
        with self.assertRaises(RuntimeError):
            CreateInvoiceDialog._assert_active_shift(
                cursor, {"manv": "NV01"}, {"maca": 12}
            )

    def test_active_shift_validation_rejects_missing_cached_shift(self):
        cursor = self.ShiftCursor((12,))
        with self.assertRaises(RuntimeError):
            CreateInvoiceDialog._assert_active_shift(
                cursor, {"manv": "NV01"}, None
            )
        self.assertIsNone(cursor.sql)

    def test_odbc_values_escape_closing_braces(self):
        self.assertEqual(Database._odbc_value("pass}word"), "{pass}}word}")

    def test_report_navigation_has_only_one_report_center(self):
        import inspect

        all_roles = [
            page
            for pages in MainWindow.ROLE_PAGE_ACCESS.values()
            for page in pages
        ]
        self.assertEqual(all_roles.count("report_center"), 2)
        for old_page in (
            "report_overview", "report_revenue", "report_invoice",
            "report_import", "report_return", "report_inventory",
            "report_product", "report_shifts",
        ):
            self.assertNotIn(old_page, all_roles)

        source = inspect.getsource(MainWindow.__init__)
        self.assertIn('"key": "reports"', source)
        self.assertIn('"pages": ["report_center"]', source)
        self.assertNotIn('"standalone_page": "report_center"', source)


if __name__ == "__main__":
    unittest.main()
