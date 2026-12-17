"""Unit tests for phieu nhap functionality."""

import unittest
from decimal import Decimal
from pathlib import Path

from core.phieu_nhap.repository import PhieuNhapRepository
from core.phieu_nhap.service import PhieuNhapService


class FakeImportRepository(PhieuNhapRepository):
    def __init__(self):
        self.created = None
        self.cancelled = None
        self.updated_header = None
        self.updated_details = None
    def create_import(self, payload):
        self.created = payload
        return "PN000001"

    def update_import_header(self, import_code, supplier_code, supplier_invoice, username, role, is_admin=False):
        self.updated_header = (import_code, supplier_code, supplier_invoice)
        return True

    def update_import_details(self, import_code, items, total, username, role, is_admin=False):
        self.updated_details = (import_code, items, total)
        return True

    def cancel_import(self, import_code, username, role, is_admin=False):
        self.cancelled = import_code
        return True


class ImportServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeImportRepository()
        self.service = PhieuNhapService(self.repository)

    def valid_payload(self):
        return {
            "supplier_code": "NCC001",
            "supplier_invoice": "HD-01",
            "employee_code": "NV001",
            "import_type": "Nhập mua",
            "items": [
                {"product_code": "SP001", "quantity": 2, "price": "100.25", "vat": "8"},
                {"product_code": "SP002", "quantity": 1, "price": "50", "vat": "0"},
            ],
        }

    def test_import_total_is_recalculated_by_service(self):
        code = self.service.create_import(self.valid_payload())
        self.assertEqual(code, "PN000001")
        self.assertEqual(self.repository.created["total"], Decimal("250.50"))
        self.assertEqual(self.repository.created["items"][0]["price"], Decimal("100.25"))

    def test_import_rejects_missing_supplier(self):
        data = self.valid_payload()
        data["supplier_code"] = ""
        with self.assertRaisesRegex(ValueError, "nhà cung cấp"):
            self.service.create_import(data)

    def test_import_rejects_empty_items(self):
        data = self.valid_payload()
        data["items"] = []
        with self.assertRaisesRegex(ValueError, "chưa có sản phẩm"):
            self.service.create_import(data)

    def test_import_rejects_non_positive_quantity(self):
        data = self.valid_payload()
        data["items"][0]["quantity"] = 0
        with self.assertRaisesRegex(ValueError, "lớn hơn 0"):
            self.service.create_import(data)

    def test_import_rejects_zero_price(self):
        data = self.valid_payload()
        data["items"][0]["price"] = 0
        with self.assertRaisesRegex(ValueError, "Đơn giá"):
            self.service.create_import(data)

    def test_import_rejects_invalid_vat(self):
        data = self.valid_payload()
        data["items"][0]["vat"] = 101
        with self.assertRaisesRegex(ValueError, "VAT"):
            self.service.create_import(data)

    def test_import_rejects_duplicate_product_lines(self):
        data = self.valid_payload()
        data["items"][1]["product_code"] = "SP001"
        with self.assertRaisesRegex(ValueError, "bị lặp"):
            self.service.create_import(data)

    def test_update_import_header_normalizes_and_delegates(self):
        self.assertTrue(
            self.service.update_import_header(
                " PN000001 ", " NCC001 ", " INV-01 ",
                "NV001", ""
            )
        )
        self.assertEqual(
            self.repository.updated_header,
            ("PN000001", "NCC001", "INV-01"),
        )

    def test_update_import_header_requires_supplier(self):
        with self.assertRaisesRegex(ValueError, "nhà cung cấp"):
            self.service.update_import_header(
                "PN000001", "", None, "NV001", "Quản lý"
            )

    def test_update_import_details_recalculates_total_and_normalizes_values(self):
        items = [
            {"product_code": "SP001", "quantity": 2, "price": "100.255", "vat": "8"},
            {"product_code": "SP002", "quantity": 1, "price": "50", "vat": "0"},
        ]
        self.assertTrue(
            self.service.update_import_details(
                " PN000001 ", items, "NV001", "Quản lý"
            )
        )
        self.assertEqual(self.repository.updated_details[0], "PN000001")
        self.assertEqual(self.repository.updated_details[1][0]["price"], Decimal("100.26"))
        self.assertEqual(self.repository.updated_details[2], Decimal("250.52"))

    def test_update_import_details_rejects_duplicate_products(self):
        items = [
            {"product_code": "SP001", "quantity": 1, "price": "10", "vat": 0},
            {"product_code": "SP001", "quantity": 1, "price": "10", "vat": 0},
        ]
        with self.assertRaisesRegex(ValueError, "bị lặp"):
            self.service.update_import_details(
                "PN000001", items, "NV001", "Quản lý"
            )

    def test_create_import_calls_procedure_with_supplier_and_inventory_checks(self):
        import inspect

        repository_source = inspect.getsource(PhieuNhapRepository.create_import)
        self.assertIn("EXEC dbo.sp_TaoPhieuNhap", repository_source)
        self.assertIn("json.dumps", repository_source)

        sql_path = Path(__file__).resolve().parents[1] / "database" / "sql_objects.sql"
        sql = sql_path.read_text(encoding="utf-8-sig")
        procedure = sql.split(
            "CREATE OR ALTER PROCEDURE dbo.sp_TaoPhieuNhap", 1
        )[1].split("\nGO", 1)[0]
        self.assertIn("FROM dbo.NHA_CUNG_CAP WITH (UPDLOCK, HOLDLOCK)", procedure)
        self.assertIn("WHERE MANCC = @MANCC AND IS_DELETED = 0", procedure)
        self.assertIn("BEGIN TRANSACTION", procedure)
        self.assertIn("UPDATE SP", procedure)
        self.assertIn("GIANHAP", procedure)
        self.assertIn("SLTON = SP.SLTON + I.SOLUONG", procedure)

    def test_cancel_import_calls_procedure_that_locks_products_and_reverses_average_cost(self):
        import inspect

        repository_source = inspect.getsource(PhieuNhapRepository.cancel_import)
        self.assertIn("EXEC dbo.sp_HuyPhieuNhap", repository_source)

        sql_path = Path(__file__).resolve().parents[1] / "database" / "sql_objects.sql"
        sql = sql_path.read_text(encoding="utf-8-sig")
        procedure = sql.split(
            "CREATE OR ALTER PROCEDURE dbo.sp_HuyPhieuNhap", 1
        )[1].split("\nGO", 1)[0]
        product_lock = procedure.index(
            "LEFT JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)"
        )
        history_check = procedure.index("JOIN dbo.fn_BienDongSauNhap(@NgayNhap, 1)")
        stock_reversal = procedure.index("UPDATE SP")
        self.assertLess(product_lock, history_check)
        self.assertIn("SP.SLTON - COALESCE(H.GIU, 0) < D.SOLUONG", procedure)
        self.assertLess(history_check, stock_reversal)
        self.assertIn("GIA_TRI_NHAP", procedure)
        self.assertIn("GIA_TRI_CON_LAI", procedure)
        self.assertIn("GIANHAP_MOI", procedure)
        self.assertIn("ROLLBACK TRANSACTION", procedure)

    def test_cancel_import_normalizes_code(self):
        self.assertTrue(self.service.cancel_import(" PN000001 ", "NV001", ""))
        self.assertEqual(self.repository.cancelled, "PN000001")


class ImportRepositoryProcedureTests(unittest.TestCase):
    class CaptureCursor:
        def __init__(self, one_results=None, all_results=None):
            self.one_results = list(one_results or [])
            self.all_results = list(all_results or [])
            self.calls = []

        def execute(self, sql, *params):
            self.calls.append((sql, params))
            return self

        def fetchone(self):
            return self.one_results.pop(0) if self.one_results else None

        def fetchall(self):
            return self.all_results.pop(0) if self.all_results else []

        def close(self):
            pass

    class CaptureConnection:
        def __init__(self, cursor):
            self._cursor = cursor

        def cursor(self):
            return self._cursor

    def repository(self, one_results=None, all_results=None):
        cursor = self.CaptureCursor(one_results, all_results)
        return PhieuNhapRepository(self.CaptureConnection(cursor)), cursor


    def test_get_employee_uses_direct_select_and_preserves_admin_fallback(self):
        repository, cursor = self.repository(
            one_results=[("NV01", "Nhân viên A", "Nhân viên kho")]
        )
        self.assertEqual(
            repository.get_employee("NV01"),
            {"manv": "NV01", "tennv": "Nhân viên A", "vaitro": "Nhân viên kho"},
        )
        self.assertIn("LEFT JOIN dbo.NHAN_VIEN", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("NV01", 0))

        repository, cursor = self.repository(
            one_results=[(None, "Admin", "Quản lý")]
        )
        self.assertEqual(
            repository.get_employee("admin", is_admin=True),
            {"manv": None, "tennv": "Admin", "vaitro": "Quản lý"},
        )
        self.assertEqual(cursor.calls[0][1], ("admin", 1))
    def test_get_employee_rejects_missing_non_admin_profile(self):
        repository, _ = self.repository(one_results=[None])
        with self.assertRaisesRegex(LookupError, "chưa có hồ sơ"):
            repository.get_employee("NV404", is_admin=False)

    def test_supplier_and_import_lists_call_procedures(self):
        repository, cursor = self.repository(
            all_results=[
                [("NCC01", "Nhà cung cấp A")],
                [("PN000001", "2026-11-30", "NV01", "Nhân viên A",
                  "NCC01", "Nhà cung cấp A", "Nhập mua", "HD001",
                  Decimal("200.00"), 1)],
            ]
        )
        self.assertEqual(
            repository.list_suppliers_for_import(),
            [("NCC01", "Nhà cung cấp A")],
        )
        self.assertEqual(
            cursor.calls[-1],
            ("EXEC dbo.sp_DanhSachNhaCungCap @ChiChoPhieuNhap = 1", ()),
        )

        rows = repository.list_imports("2026-11-01", "2026-11-30", " PN ")
        self.assertEqual(rows[0][0], "PN000001")
        self.assertIn("FROM dbo.vw_DanhSachPhieuNhap", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("2026-11-01", "2026-11-30", "PN"))


    def test_import_detail_maps_header_items_and_later_stock_flags(self):
        header = (
            "PN000001", "2026-11-01", "Nhập mua", "HD001",
            Decimal("200.00"), "NV01", "Nhân viên A", "NCC01",
            "Nhà cung cấp A", "0900000000", "Địa chỉ", "MST01", 1,
        )
        detail = [
            ("SP001", "Sách A", "Cuốn", 2, Decimal("100.00"), Decimal("8.00")),
            ("SP002", "Sách B", "Cuốn", 1, Decimal("0.00"), Decimal("0.00")),
        ]
        history = [("SP001", True), ("SP002", False)]
        repository, cursor = self.repository(
            one_results=[header], all_results=[detail, history]
        )
        result = repository.get_import_detail("PN000001")
        self.assertEqual(result["header"]["mapn"], "PN000001")
        self.assertEqual(result["header"]["tenncc"], "Nhà cung cấp A")
        self.assertTrue(result["header"]["has_later_stock_movement"])
        self.assertEqual(
            [item["has_later_movement"] for item in result["items"]],
            [True, False],
        )
        self.assertIn("FROM dbo.PHIEU_NHAP PN", cursor.calls[0][0])
        self.assertEqual(cursor.calls[0][1], ("PN000001",))
        self.assertIn("FROM dbo.vw_ChiTietPhieuNhap", cursor.calls[1][0])
        self.assertEqual(cursor.calls[1][1], ("PN000001",))
        self.assertEqual(
            cursor.calls[2],
            (
                "EXEC dbo.sp_KiemTraLichSuKhoSauPhieuNhap ?, ?",
                ("PN000001", 1),
            ),
        )
    def test_import_detail_conservatively_locks_when_return_history_is_hidden(self):
        header = (
            "PN000001", "2026-11-01", "Nhập mua", "HD001",
            Decimal("200.00"), "NV01", "Nhân viên A", "NCC01",
            "Nhà cung cấp A", "0900000000", "Địa chỉ", "MST01", 1,
        )
        detail = [
            ("SP001", "Sách A", "Cuốn", 2, Decimal("100.00"), Decimal("8.00"))
        ]
        repository, cursor = self.repository(
            one_results=[header],
            all_results=[detail, [("SP001", False)]],
        )
        result = repository.get_import_detail(
            "PN000001", include_return_history=False
        )
        self.assertFalse(result["items"][0]["has_later_movement"])
        self.assertTrue(result["header"]["history_check_incomplete"])
        self.assertTrue(result["header"]["has_later_stock_movement"])
        self.assertEqual(cursor.calls[-1][1], ("PN000001", 0))


    def test_cancelled_import_does_not_query_stock_history(self):
        header = (
            "PN000001", "2026-11-01", "Nhập mua", "HD001",
            Decimal("200.00"), "NV01", "Nhân viên A", "NCC01",
            "Nhà cung cấp A", "0900000000", "Địa chỉ", "MST01", 0,
        )
        detail = [
            ("SP001", "Sách A", "Cuốn", 2, Decimal("100.00"), Decimal("8.00"))
        ]
        repository, cursor = self.repository(
            one_results=[header], all_results=[detail]
        )
        result = repository.get_import_detail("PN000001")
        self.assertFalse(result["header"]["has_later_stock_movement"])
        self.assertFalse(result["items"][0]["has_later_movement"])
        self.assertEqual(len(cursor.calls), 2)
        self.assertIn("FROM dbo.PHIEU_NHAP PN", cursor.calls[0][0])
        self.assertIn("FROM dbo.vw_ChiTietPhieuNhap", cursor.calls[1][0])
    def test_missing_import_raises_lookup_error(self):
        repository, cursor = self.repository(one_results=[None])
        with self.assertRaisesRegex(LookupError, "Không tìm thấy phiếu nhập"):
            repository.get_import_detail("PN404")
        self.assertEqual(len(cursor.calls), 1)


if __name__ == "__main__":
    unittest.main()
