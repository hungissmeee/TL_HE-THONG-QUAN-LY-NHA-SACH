"""Unit tests for hoa don functionality."""

import json
import unittest
from decimal import Decimal

from core.hoa_don.repository import HoaDonRepository
from core.hoa_don.service import HoaDonService


class FakeInvoiceRepository(HoaDonRepository):
    def __init__(self):
        self.created = None
        self.cancelled = None

    def create_invoice(self, payload, is_admin=False):
        self.created = payload
        return "HD000001"

    def cancel_invoice(self, invoice_code, username, role, is_admin=False):
        self.cancelled = invoice_code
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
        payload = self.repository.created
        self.assertEqual(code, "HD000001")
        self.assertEqual(payload["subtotal"], Decimal("250.50"))
        self.assertEqual(payload["discount"], Decimal("25.05"))
        self.assertEqual(payload["total"], Decimal("225.45"))
        self.assertEqual(payload["change"], Decimal("74.55"))
        self.assertEqual(payload["cart"]["SP001"]["price"], Decimal("100.25"))

    def test_transfer_uses_the_exact_discounted_total_and_never_issues_change(self):
        data = {**self.valid_payload(), "cash": None, "payment_method": "CHUYEN_KHOAN"}
        self.service.create_invoice(data)
        self.assertEqual(self.repository.created["cash"], Decimal("225.45"))
        self.assertEqual(self.repository.created["change"], Decimal("0.00"))
        with self.assertRaisesRegex(ValueError, "nguyên đồng"):
            self.service.create_invoice({**data, "payment_method": "VNPAY"})
        with self.assertRaisesRegex(ValueError, "lớn hơn 0"):
            self.service.create_invoice({**data, "discount_rate": 100})

    def test_invoice_rounds_half_cent_discount_up_before_subtraction(self):
        data = self.valid_payload()
        data["cart"] = {"SP001": {"quantity": 1, "price": "2", "vat": "0", "stock": 1}}
        data["discount_rate"] = "0.25"
        self.service.create_invoice(data)
        self.assertEqual(self.repository.created["discount"], Decimal("0.01"))
        self.assertEqual(self.repository.created["total"], Decimal("1.99"))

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
            " HD000001 ", "NV001", ""
        ))
        self.assertEqual(self.repository.cancelled, "HD000001")


class InvoiceCostSnapshotTests(unittest.TestCase):
    def test_invoice_delegates_atomic_creation_to_sql_procedure(self):
        class FakeCursor:
            def __init__(self):
                self.calls = []
                self.last_sql = ""

            def execute(self, sql, *params):
                self.last_sql = sql
                self.calls.append((sql, params))
                return self

            def fetchone(self):
                if "EXEC dbo.sp_TaoHoaDon" in self.last_sql:
                    return ("HD000001",)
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
            "employee": {"manv": "NV001"},
            "active_shift": {"maca": 10},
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
        })

        self.assertEqual(code, "HD000001")
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)
        self.assertEqual(len(connection.fake_cursor.calls), 1)
        sql, params = connection.fake_cursor.calls[0]
        self.assertIn("EXEC dbo.sp_TaoHoaDon", sql)
        self.assertEqual(params[0], "NV001")
        self.assertEqual(params[1], 10)
        self.assertEqual(params[2], Decimal("200.50"))
        self.assertIsNone(params[3])
        details = json.loads(params[4])
        self.assertEqual(details, [{
            "product_code": "SP001",
            "quantity": 2,
            "price": "100.25",
            "vat": "8.00",
        }])

class InvoiceReadRepositoryTests(unittest.TestCase):
    class CaptureCursor:
        def __init__(self, one=None, many=None):
            self.one = one
            self.many = many or []
            self.calls = []

        def execute(self, sql, *params):
            self.calls.append((sql, params))
            return self

        def fetchone(self):
            return self.one

        def fetchall(self):
            return self.many

        def close(self):
            pass

    class CaptureConnection:
        def __init__(self, cursor):
            self._cursor = cursor

        def cursor(self):
            return self._cursor

    def make_repository(self, one=None, many=None):
        cursor = self.CaptureCursor(one=one, many=many)
        return HoaDonRepository(self.CaptureConnection(cursor)), cursor

    def test_employee_and_active_shift_supports_overnight_schedule_windows(self):
        row = (
            "NV01", "Nhân viên A", "Thu ngân",
            12, 2, "2026-11-30", "12:00", "17:00",
        )
        repository, cursor = self.make_repository(one=row)
        result = repository.get_employee_and_active_shift("NV01")
        self.assertEqual(
            result,
            {
                "employee": {"manv": "NV01", "tennv": "Nhân viên A", "vaitro": "Thu ngân"},
                "active_shift": {
                    "maca": 12, "soca": 2, "ngaylam": "2026-11-30",
                    "tgmo": "12:00", "tgdong": "17:00",
                },
            },
        )
        self.assertIn("FROM dbo.NHAN_VIEN NV", cursor.calls[0][0])
        self.assertIn("dbo.vw_ThongTinCaLamViec C", cursor.calls[0][0])
        self.assertIn("@Now >= C.StartAt", cursor.calls[0][0])
        self.assertIn("@Now < C.EndAt", cursor.calls[0][0])
        self.assertNotIn("CAST(C.NGAYLAM AS DATE) = CONVERT(DATE, @Now)", cursor.calls[0][0])
        self.assertEqual(cursor.calls[0][1], ("NV01",))

    def test_admin_without_employee_record_gets_system_fallback(self):
        repository, cursor = self.make_repository(
            one=(None, "Admin", "Quản trị hệ thống", None, None, None, None, None)
        )
        result = repository.get_employee_and_active_shift("admin", is_admin=True)
        self.assertEqual(
            result,
            {
                "employee": {
                    "manv": None, "tennv": "Admin", "vaitro": "Quản trị hệ thống"
                },
                "active_shift": None,
            },
        )
        self.assertEqual(cursor.calls[0][1], ("admin",))

    def test_missing_active_shift_rejects_invoice_creation(self):
        repository, _ = self.make_repository(one=None)
        with self.assertRaisesRegex(PermissionError, "chưa đăng ký ca"):
            repository.get_employee_and_active_shift("NV01")


    def test_employee_role_uses_select_and_promotions_keep_procedure(self):
        repository, cursor = self.make_repository(one=("Quản lý",))
        self.assertEqual(repository.get_employee_role("NV01"), "Quản lý")
        self.assertIn("SELECT VAITRO FROM dbo.NHAN_VIEN", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("NV01",))
        cursor.many = [("KM01", "Khuyến mãi", Decimal("10.00"))]
        self.assertEqual(
            repository.list_active_promotions(),
            [("KM01", "Khuyến mãi", Decimal("10.00"))],
        )
        self.assertIn("FROM dbo.CHUONG_TRINH_KM", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ())

    def test_invoice_detail_uses_payment_and_line_views(self):
        header = (
            "HD000001", "2026-11-30", Decimal("200.00"), 1,
            "NV01", "Nhân viên A", "Thu ngân",
            12, 2, "2026-11-30", "12:00", "17:00",
            "KM01", "Giảm giá", Decimal("10.00"), "CHUYEN_KHOAN", "POS1", "12345",
        )
        line = ("SP001", "Sách", "Cuốn", Decimal("100.00"), 2, Decimal("8.00"),
                None, None, None, None, None, None, None, None, None, "0012345678905")
        repository, cursor = self.make_repository(one=header, many=[line])
        result = repository.get_invoice_detail("HD000001")
        self.assertEqual(result["header"]["mahd"], "HD000001")
        self.assertEqual(result["header"]["payment_method"], "CHUYEN_KHOAN")
        self.assertEqual(result["header"]["transaction_no"], "12345")
        self.assertEqual(result["header"]["discount_rate"], Decimal("10.00"))
        self.assertEqual(
            result["items"],
            [{
                "masp": "SP001", "tensp": "Sách", "dvt": "Cuốn",
                "price": Decimal("100.00"), "quantity": 2, "vat": Decimal("8.00"),
                "isbn": None, "publication_year": None, "publisher": None,
                "authors": None, "genres": None, "manufactured_at": None,
                "brand": None, "brand_origin": None, "image_url": None,
                "barcode": "0012345678905",
            }],
        )
        self.assertIn("FROM dbo.vw_DanhSachHoaDon HD", cursor.calls[0][0])
        self.assertEqual(cursor.calls[0][1], ("HD000001",))
        self.assertIn("FROM dbo.vw_ChiTietHoaDon", cursor.calls[1][0])
        self.assertIn("V.BARCODE", cursor.calls[1][0])
        self.assertEqual(cursor.calls[1][1], ("HD000001",))

    def test_invoice_list_reads_shared_sql_view(self):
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
        self.assertIn("FROM dbo.vw_DanhSachHoaDon", sql)
        self.assertEqual(
            connection.query_cursor.params,
            ("2026-11-01", "2026-11-29", None),
        )


if __name__ == "__main__":
    unittest.main()
