"""Unit tests for nha cung cap functionality and permissions."""

import unittest
from tests._test_support import *


class FakeSupplierRepository(NhaCungCapRepository):
    def __init__(self):
        self.saved = None
        self.status = None

    def save_supplier(self, data, supplier_code=None):
        self.saved = (data, supplier_code)
        return supplier_code or "NCC001"

    def set_supplier_status(self, supplier_code, inactive):
        self.status = (supplier_code, inactive)
        return True


class SupplierServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeSupplierRepository()
        self.service = NhaCungCapService(self.repository)

    def test_supplier_fields_are_trimmed_and_optional_values_become_none(self):
        code = self.service.save_supplier({
            "name": "  Nhà cung cấp A  ",
            "phone": "  ",
            "address": "  Huế  ",
            "tax": "",
        })
        self.assertEqual(code, "NCC001")
        self.assertEqual(self.repository.saved[0], {
            "name": "Nhà cung cấp A",
            "phone": None,
            "address": "Huế",
            "tax": None,
        })

    def test_supplier_update_preserves_code(self):
        self.service.save_supplier({"name": "A"}, supplier_code="NCC010")
        self.assertEqual(self.repository.saved[1], "NCC010")

    def test_supplier_name_is_required(self):
        with self.assertRaisesRegex(ValueError, "tên nhà cung cấp"):
            self.service.save_supplier({"name": " "})

    def test_supplier_fields_respect_database_lengths(self):
        with self.assertRaisesRegex(ValueError, "Số điện thoại"):
            self.service.save_supplier({"name": "A", "phone": "1" * 16})

    def test_supplier_status_delegates_normalized_code(self):
        self.assertTrue(self.service.set_supplier_status(" NCC001 ", True))
        self.assertEqual(self.repository.status, ("NCC001", True))


class SupplierPagePermissionTests(unittest.TestCase):
    """Đảm bảo Thu ngân không truy vấn bảng nhà cung cấp khi khởi tạo trang."""

    def test_cashier_cannot_view_suppliers(self):
        self.assertFalse(can_view_suppliers("NV02", "Thu ngân"))

    def test_warehouse_manager_and_accounting_can_view_suppliers(self):
        for role in ("Nhân viên kho", "Quản lý", "Kế toán"):
            with self.subTest(role=role):
                self.assertTrue(can_view_suppliers("NV01", role))

    def test_admin_can_view_suppliers(self):
        self.assertTrue(can_view_suppliers("admin", ""))


if __name__ == "__main__":
    unittest.main()

class SupplierManagementPermissionTests(unittest.TestCase):
    """Chỉ Admin/Quản lý được thay đổi thông tin nhà cung cấp."""

    def test_only_admin_and_manager_can_manage_suppliers(self):
        import inspect
        from ui.nha_cung_cap.danh_sach import SupplierWindow

        source = inspect.getsource(SupplierWindow.__init__)
        self.assertIn(
            'self.can_manage = self.is_admin or self.employee_role.casefold() == "quản lý"',
            source,
        )
