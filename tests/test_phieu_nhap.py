"""Unit tests for phieu nhap functionality."""

import unittest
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

    def test_import_requires_employee_for_non_admin(self):
        data = self.valid_payload()
        data["employee_code"] = ""
        data["is_admin"] = False

        with self.assertRaisesRegex(ValueError, "Không xác định được nhân viên"):
            self.service.create_import(data)

        self.assertIsNone(self.repository.created)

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

    def test_create_import_requires_active_supplier_under_transaction_lock(self):
        import inspect

        source = inspect.getsource(PhieuNhapRepository.create_import)
        supplier_check = source.index('FROM dbo.NHA_CUNG_CAP WITH (UPDLOCK, HOLDLOCK)')
        voucher_insert = source.index('INSERT INTO dbo.PHIEU_NHAP')
        self.assertLess(supplier_check, voucher_insert)
        self.assertIn('WHERE MANCC = ? AND ISNULL(IS_DELETED, 0) = 0', source)
        self.assertIn('Nhà cung cấp không tồn tại hoặc đã ngừng sử dụng.', source)

    def test_cancel_import_locks_products_before_history_check_and_reverses_import_value(self):
        import inspect

        source = inspect.getsource(PhieuNhapRepository.cancel_import)
        lock_position = source.index('FROM dbo.SAN_PHAM WITH (UPDLOCK, HOLDLOCK)')
        history_position = source.index('self._has_later_stock_movement(')
        update_position = source.index('UPDATE dbo.SAN_PHAM')
        self.assertLess(lock_position, history_position)
        self.assertLess(history_position, update_position)
        self.assertIn('SUM(ISNULL(SOLUONG, 0) * ISNULL(DONGIA, 0))', source)
        self.assertIn('Decimal(current_stock) * current_average - import_value', source)
        self.assertIn('ROUND_HALF_UP', source)
        self.assertNotIn('OUTER APPLY', source)
        self.assertNotIn('AVG_COST', source)

    def test_cancel_import_normalizes_code(self):
        self.assertTrue(self.service.cancel_import(" PN000001 ", "NV001", ""))
        self.assertEqual(self.repository.cancelled, "PN000001")


if __name__ == "__main__":
    unittest.main()
