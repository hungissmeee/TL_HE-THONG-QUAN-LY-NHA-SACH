"""Unit tests for phieu nhap."""

import unittest

from tests._test_support import *


class FakeImportRepository(PhieuNhapRepository):
    def __init__(self):
        self.created = None
        self.cancelled = None
        self.updated_header = None
        self.updated_details = None
        self.import_detail_read = None

    def get_employee(self, username, is_admin=False):
        roles = {
            "warehouse": "Nhân viên kho",
            "manager": "Quản lý",
            "accountant": "Kế toán",
        }
        return {"manv": username, "tennv": username, "vaitro": roles.get(username, "")}

    def get_import_detail(self, import_code, include_return_history=True):
        self.import_detail_read = (import_code, include_return_history)
        return {"header": {}, "items": []}

    def create_import(self, payload):
        self.created = payload
        return "PN000001"

    def update_import_header(self, import_code, supplier_code, supplier_invoice, username, role, is_admin=False):
        self.updated_header = (
            import_code, supplier_code, supplier_invoice, username, role, is_admin
        )
        return True

    def update_import_details(self, import_code, items, total, username, role, is_admin=False):
        self.updated_details = (import_code, items, total, username, role, is_admin)
        return True

    def cancel_import(self, import_code, username, role, is_admin=False):
        self.cancelled = (import_code, username, role, is_admin)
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

    def test_admin_can_create_import_without_employee_profile(self):
        data = self.valid_payload()
        data["employee_code"] = None
        data["is_admin"] = True
        self.assertEqual(self.service.create_import(data), "PN000001")
        self.assertIsNone(self.repository.created["employee_code"])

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

    def test_get_import_detail_reads_return_history_for_warehouse(self):
        self.service.get_import_detail(" PN000001 ", "warehouse")
        self.assertEqual(
            self.repository.import_detail_read,
            ("PN000001", True),
        )

    def test_get_import_detail_reads_return_history_for_manager(self):
        self.service.get_import_detail(" PN000001 ", "manager")
        self.assertEqual(
            self.repository.import_detail_read,
            ("PN000001", True),
        )

    def test_update_import_header_normalizes_and_delegates(self):
        self.assertTrue(
            self.service.update_import_header(
                " PN000001 ", " NCC001 ", " INV-01 ",
                "NV001", "Quản lý"
            )
        )
        self.assertEqual(
            self.repository.updated_header,
            ("PN000001", "NCC001", "INV-01", "NV001", "Quản lý", False),
        )

    def test_header_edit_permissions_allow_warehouse_and_manager(self):
        PhieuNhapRepository._assert_header_edit_permission(
            1, "warehouse", "Nhân viên kho"
        )
        PhieuNhapRepository._assert_header_edit_permission(
            1, "manager", "Quản lý"
        )

    def test_warehouse_can_edit_import_details_without_five_minute_limit(self):
        PhieuNhapRepository._assert_modify_permission(
            (1, "OTHER-EMPLOYEE", 0), "warehouse", "Nhân viên kho"
        )

    def test_detail_edit_permission_rejects_other_roles_and_cancelled_vouchers(self):
        with self.assertRaises(PermissionError):
            PhieuNhapRepository._assert_modify_permission(
                (1, "NV001", 1), "accountant", "Kế toán"
            )
        with self.assertRaisesRegex(ValueError, "đã bị hủy"):
            PhieuNhapRepository._assert_modify_permission(
                (0, "warehouse", 1), "warehouse", "Nhân viên kho"
            )

    def test_header_edit_permission_rejects_other_roles_and_cancelled_vouchers(self):
        with self.assertRaises(PermissionError):
            PhieuNhapRepository._assert_header_edit_permission(
                1, "accountant", "Kế toán"
            )
        with self.assertRaisesRegex(ValueError, "đã bị hủy"):
            PhieuNhapRepository._assert_header_edit_permission(
                0, "warehouse", "Nhân viên kho"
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

    def test_later_stock_movement_query_can_skip_unreadable_return_tables(self):
        class CaptureCursor:
            def __init__(self):
                self.sql = ""
                self.params = ()

            def execute(self, sql, *params):
                self.sql = sql
                self.params = params

            def fetchone(self):
                return None

        cursor = CaptureCursor()
        PhieuNhapRepository._has_later_stock_movement(
            cursor, "PN000001", "SP001", datetime(2026, 11, 1), False
        )
        self.assertNotIn("PHIEU_DOI_TRA", cursor.sql)
        self.assertNotIn("CHI_TIET_DOI_TRA", cursor.sql)
        self.assertEqual(len(cursor.params), 5)

        PhieuNhapRepository._has_later_stock_movement(
            cursor, "PN000001", "SP001", datetime(2026, 11, 1), True
        )
        self.assertIn("PHIEU_DOI_TRA", cursor.sql)
        self.assertIn("CHI_TIET_DOI_TRA", cursor.sql)
        self.assertEqual(len(cursor.params), 7)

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
        self.assertTrue(self.service.cancel_import(" PN000001 ", "admin", "Quản lý", True))
        self.assertEqual(
            self.repository.cancelled,
            ("PN000001", "admin", "Quản lý", True),
        )


class ImportPagePermissionTests(unittest.TestCase):
    """Đảm bảo vai trò không có quyền nhập hàng không tải dữ liệu phiếu nhập."""

    def test_cashier_cannot_view_import_page(self):
        self.assertFalse(can_view_imports("NV02", "Thu ngân"))

    def test_warehouse_manager_accounting_can_view_import_page(self):
        for role in ("Nhân viên kho", "Quản lý", "Kế toán"):
            with self.subTest(role=role):
                self.assertTrue(can_view_imports("NV01", role))

    def test_admin_can_view_import_page(self):
        self.assertTrue(can_view_imports("admin", ""))


class ImportDialogLayoutTests(unittest.TestCase):
    """Đảm bảo xem và chỉnh sửa phiếu nhập là hai thao tác riêng."""

    def test_import_edit_action_is_inside_detail_dialog_not_list(self):
        import inspect
        from ui.phieu_nhap.danh_sach import ImportWindow
        from ui.phieu_nhap.chi_tiet import ImportDetailDialog

        list_ui = inspect.getsource(ImportWindow._build_ui)
        detail_ui = inspect.getsource(ImportDetailDialog._build_ui)
        edit_handler = inspect.getsource(ImportDetailDialog.edit_import)

        self.assertNotIn('QPushButton("Chỉnh sửa")', list_ui)
        self.assertNotIn("open_selected_import_edit", inspect.getsource(ImportWindow))
        self.assertIn('QPushButton("Chỉnh sửa")', detail_ui)
        self.assertIn("self.edit_button.clicked.connect(self.edit_import)", detail_ui)
        self.assertIn("EditImportDialog(", edit_handler)

    def test_import_detail_dialog_is_read_only_again(self):
        import inspect
        from ui.phieu_nhap.chi_tiet import ImportDetailDialog

        source = inspect.getsource(ImportDetailDialog._build_ui)
        self.assertIn('"In phiếu nhập"', source)
        self.assertIn('"Đóng"', source)
        self.assertNotIn("Chỉnh sửa thông tin chung", source)
        self.assertNotIn("Sửa chi tiết hàng hóa", source)
        self.assertNotIn("self.supplier_combo", source)

    def test_separate_import_editor_keeps_detail_lock_and_header_edit(self):
        import inspect
        from ui.phieu_nhap.tao_bieu_mau import EditImportDialog

        source = inspect.getsource(EditImportDialog)
        self.assertIn("def save_import_header", source)
        self.assertIn("self.save_header_button", source)
        self.assertIn("if not self.allow_edit_details", source)
        self.assertIn("self.cart_table.setEnabled(False)", source)


if __name__ == "__main__":
    unittest.main()
