"""Unit tests for phieu nhap functionality."""

import unittest
from pathlib import Path
from tests._test_support import *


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
        history_check = procedure.index("FROM dbo.HOA_DON HD")
        stock_reversal = procedure.index("UPDATE SP")
        self.assertLess(product_lock, history_check)
        self.assertIn("SP.SLTON < D.SOLUONG", procedure)
        self.assertLess(history_check, stock_reversal)
        self.assertIn("GIA_TRI_NHAP", procedure)
        self.assertIn("GIA_TRI_CON_LAI", procedure)
        self.assertIn("GIANHAP_MOI", procedure)
        self.assertIn("ROLLBACK TRANSACTION", procedure)

    def test_cancel_import_normalizes_code(self):
        self.assertTrue(self.service.cancel_import(" PN000001 ", "NV001", ""))
        self.assertEqual(self.repository.cancelled, "PN000001")


if __name__ == "__main__":
    unittest.main()
