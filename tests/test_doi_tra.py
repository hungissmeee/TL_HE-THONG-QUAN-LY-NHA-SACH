"""Unit tests for doi tra functionality and permissions."""

import unittest
from tests._test_support import *


class FakeReturnRepository(ReturnRepository):
    def __init__(self):
        self.created = None
        self.deleted = None

    def create_return(self, payload, username, is_admin=False):
        self.created = (payload, username, is_admin)
        return {
            "return_code": "PDT000001",
            "invoice_code": payload["invoice_code"],
            "total_refund": Decimal("180.00"),
        }

    def delete_return(self, return_code, username, is_admin=False):
        self.deleted = (return_code, username, is_admin)
        return True


class ReturnServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeReturnRepository()
        self.service = ReturnService(self.repository)

    def valid_payload(self):
        return {
            "invoice_code": " HD000001 ",
            "reason": "Sản phẩm bị lỗi",
            "items": [
                {"product_code": "SP001", "quantity": 2, "condition": 1, "action": 0},
                {"product_code": "SP002", "quantity": 1, "condition": 0, "action": 1},
            ],
        }

    def test_return_payload_is_normalized_and_validated(self):
        result = self.service.create_return(self.valid_payload(), "NV001")
        payload, username, is_admin = self.repository.created
        self.assertEqual(result["return_code"], "PDT000001")
        self.assertEqual(payload["invoice_code"], "HD000001")
        self.assertEqual(username, "NV001")
        self.assertFalse(is_admin)
        self.assertEqual(len(payload["items"]), 2)

    def test_admin_can_create_return_without_employee_profile(self):
        self.service.create_return(self.valid_payload(), "admin", is_admin=True)
        self.assertTrue(self.repository.created[2])

    def test_return_rejects_missing_invoice_or_reason(self):
        for key, value in (("invoice_code", ""), ("reason", "  ")):
            data = self.valid_payload()
            data[key] = value
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.service.create_return(data, "NV001")

    def test_return_rejects_empty_items(self):
        data = self.valid_payload()
        data["items"] = []
        with self.assertRaisesRegex(ValueError, "ít nhất một"):
            self.service.create_return(data, "NV001")

    def test_return_rejects_non_positive_quantity(self):
        data = self.valid_payload()
        data["items"][0]["quantity"] = 0
        with self.assertRaisesRegex(ValueError, "lớn hơn 0"):
            self.service.create_return(data, "NV001")

    def test_return_rejects_exchange_of_intact_goods(self):
        data = self.valid_payload()
        data["items"][0]["action"] = 1
        with self.assertRaisesRegex(ValueError, "hàng trả đã hỏng"):
            self.service.create_return(data, "NV001")

    def test_return_rejects_duplicate_product_lines(self):
        data = self.valid_payload()
        data["items"].append(dict(data["items"][0]))
        with self.assertRaisesRegex(ValueError, "nhiều lần"):
            self.service.create_return(data, "NV001")

    def test_return_delete_normalizes_code(self):
        self.assertTrue(self.service.delete_return(" PDT000001 ", "NV001"))
        self.assertEqual(self.repository.deleted, ("PDT000001", "NV001", False))

    def test_refund_is_difference_between_original_and_hypothetical_invoice(self):
        items = [{
            "product_code": "SP001",
            "purchased": 3,
            "processed": 0,
            "refunded": 0,
            "original_price": Decimal("5555.00"),
        }]
        first = self.service.calculate_invoice_refund(
            items,
            [{"product_code": "SP001", "quantity": 1, "condition": 1, "action": 0}],
            Decimal("10.00"),
        )
        self.assertEqual(first["before_total"], Decimal("14998.50"))
        self.assertEqual(first["after_total"], Decimal("9999.00"))
        self.assertEqual(first["total_refund"], Decimal("4999.50"))

        # Lần trả sau phải lấy hóa đơn còn lại làm số dư trước khi trả.
        items[0]["processed"] = 1
        items[0]["refunded"] = 1
        second = self.service.calculate_invoice_refund(
            items,
            [{"product_code": "SP001", "quantity": 1, "condition": 1, "action": 0}],
            Decimal("10.00"),
        )
        self.assertEqual(second["before_total"], Decimal("9999.00"))
        self.assertEqual(second["after_total"], Decimal("4999.50"))
        self.assertEqual(second["total_refund"], Decimal("4999.50"))

        # Trả sản phẩm cuối cùng: hoàn đúng phần còn lại.
        items[0]["processed"] = 2
        items[0]["refunded"] = 2
        last = self.service.calculate_invoice_refund(
            items,
            [{"product_code": "SP001", "quantity": 1, "condition": 1, "action": 0}],
            Decimal("10.00"),
        )
        self.assertEqual(last["before_total"], Decimal("4999.50"))
        self.assertEqual(last["after_total"], Decimal("0.00"))
        self.assertEqual(last["total_refund"], Decimal("4999.50"))
        self.assertEqual(
            first["total_refund"] + second["total_refund"] + last["total_refund"],
            Decimal("14998.50"),
        )

    def test_full_return_refunds_exact_original_discounted_total(self):
        result = self.service.calculate_invoice_refund(
            [
                {
                    "product_code": "SP001",
                    "purchased": 2,
                    "processed": 0,
                    "refunded": 0,
                    "original_price": Decimal("0.05"),
                },
                {
                    "product_code": "SP002",
                    "purchased": 1,
                    "processed": 0,
                    "refunded": 0,
                    "original_price": Decimal("5.555"),
                },
            ],
            [
                {"product_code": "SP001", "quantity": 2, "condition": 1, "action": 0},
                {"product_code": "SP002", "quantity": 1, "condition": 1, "action": 0},
            ],
            Decimal("10.00"),
        )
        self.assertEqual(result["after_total"], Decimal("0.00"))
        self.assertEqual(result["total_refund"], result["before_total"])

    def test_exchange_does_not_reduce_hypothetical_invoice_total(self):
        result = self.service.calculate_invoice_refund(
            [{
                "product_code": "SP001",
                "purchased": 2,
                "processed": 0,
                "refunded": 0,
                "original_price": Decimal("100.00"),
            }],
            [{"product_code": "SP001", "quantity": 1, "condition": 0, "action": 1}],
            Decimal("10.00"),
        )
        self.assertEqual(result["before_total"], Decimal("180.00"))
        self.assertEqual(result["after_total"], Decimal("180.00"))
        self.assertEqual(result["total_refund"], Decimal("0.00"))


class ReturnPagePermissionTests(unittest.TestCase):
    """Kế toán chỉ được xem lịch sử đổi trả, không có quyền lập/xóa phiếu."""

    def test_accountant_can_view_return_history(self):
        self.assertTrue(ReturnWindow.can_view_returns("KT01", "Kế toán"))

    def test_only_manager_and_admin_can_manage_returns(self):
        self.assertFalse(ReturnWindow.can_view_returns("TN01", "Thu ngân"))
        self.assertFalse(ReturnWindow.can_view_returns("KHO01", "Nhân viên kho"))
        self.assertTrue(ReturnWindow.can_view_returns("QL01", "Quản lý"))
        self.assertTrue(ReturnWindow.can_view_returns("admin", ""))


class ReturnDialogInputTests(unittest.TestCase):
    """Kiểm thử nhập mã hóa đơn và số lượng trong form đổi trả."""

    def test_invoice_search_resolves_exact_invoice_code_case_insensitively(self):
        from PySide6.QtWidgets import QComboBox

        combo = QComboBox()
        combo.setEditable(True)
        combo.addItem("HD000001 | 27/11/2026", "HD000001")
        combo.addItem("HD000002 | 27/11/2026", "HD000002")

        self.assertEqual(
            CreateReturnDialog._find_invoice_index(combo, "hd000002"),
            1,
        )
        self.assertEqual(
            CreateReturnDialog._find_invoice_index(combo, "HD999999"),
            -1,
        )
        combo.close()

    def test_quantity_input_accepts_integer_and_empty_as_zero(self):
        self.assertEqual(CreateReturnDialog._parse_quantity_input("5"), 5)
        self.assertEqual(CreateReturnDialog._parse_quantity_input("0"), 0)
        self.assertEqual(CreateReturnDialog._parse_quantity_input(""), 0)

    def test_quantity_input_rejects_negative_and_non_numeric_values(self):
        for value in ("-1", "1.5", "abc"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    CreateReturnDialog._parse_quantity_input(value)


class InventoryRestorationTests(unittest.TestCase):
    """Kiểm thử hoàn tồn kho đồng thời kích hoạt lại sản phẩm đã xóa mềm."""

    def test_restore_and_activate_product_adds_stock_and_clears_soft_delete(self):
        from core.sql_support import restore_and_activate_product

        class RecordingCursor:
            rowcount = 1

            def execute(self, sql, *params):
                self.sql = sql
                self.params = params
                return self

        cursor = RecordingCursor()
        restored = restore_and_activate_product(cursor, "SP001", 3)

        self.assertTrue(restored)
        self.assertIn("SET IS_DELETED = 0", cursor.sql)
        self.assertIn("SLTON = ISNULL(SLTON, 0) + ?", cursor.sql)
        self.assertIn("WHERE MASP = ?", cursor.sql)
        self.assertEqual(cursor.params, (3, "SP001"))

    def test_restore_and_activate_product_reports_missing_product(self):
        from core.sql_support import restore_and_activate_product

        class MissingProductCursor:
            rowcount = 0

            def execute(self, sql, *params):
                self.sql = sql
                self.params = params
                return self

        cursor = MissingProductCursor()
        self.assertFalse(restore_and_activate_product(cursor, "SP404", 1))


class ReturnVoucherDeletionTests(unittest.TestCase):
    """Kiểm thử tính toán biến động tồn kho khi xóa phiếu đổi trả."""

    def test_delete_refunded_intact_goods_reverses_stock_decrease(self):
        actions = ReturnRepository.build_inventory_reversal_actions([
            ("SP001", 2, 1, 0),
        ])
        self.assertEqual(actions, [("SP001", 2, "SUBTRACT")])

    def test_delete_refunded_damaged_goods_does_not_change_stock(self):
        actions = ReturnRepository.build_inventory_reversal_actions([
            ("SP002", 3, 0, 0),
        ])
        self.assertEqual(actions, [])

    def test_delete_exchanged_damaged_goods_restores_replacement_stock(self):
        actions = ReturnRepository.build_inventory_reversal_actions([
            ("SP003", 1, 0, 1),
        ])
        self.assertEqual(actions, [("SP003", 1, "ADD")])

    def test_only_intact_refund_lines_require_stock_in_and_restore_check(self):
        items = [
            {"product_code": "SP003", "condition": 1, "action": 0},
            {"product_code": "SP002", "condition": 0, "action": 0},
            {"product_code": "SP004", "condition": 0, "action": 1},
            {"product_code": "SP001", "condition": 1, "action": 0},
            {"product_code": "SP003", "condition": 1, "action": 0},
        ]
        self.assertEqual(
            ReturnRepository.get_stock_in_product_codes(items),
            ["SP001", "SP003"],
        )

    def test_delete_multiple_return_lines_builds_all_reversals(self):
        actions = ReturnRepository.build_inventory_reversal_actions([
            ("SP001", 2, 1, 0),
            ("SP002", 1, 0, 0),
            ("SP003", 4, 0, 1),
        ])
        self.assertEqual(actions, [
            ("SP001", 2, "SUBTRACT"),
            ("SP003", 4, "ADD"),
        ])

    def test_delete_refuses_invalid_quantity_or_return_state(self):
        invalid_details = [
            ("SP001", 0, 1, 0),
            ("SP001", -1, 0, 1),
            ("SP001", 1, None, 0),
            ("SP001", 1, 1, None),
            ("SP001", 1, 1, 1),
        ]
        for detail in invalid_details:
            with self.subTest(detail=detail):
                with self.assertRaises(ValueError):
                    ReturnRepository.build_inventory_reversal_actions([detail])


class ReturnAdminPermissionTests(unittest.TestCase):
    """Hủy cứng phiếu đổi trả chỉ được phép đối với Admin."""

    def test_only_admin_can_hard_delete_return_voucher(self):
        self.assertTrue(ReturnWindow.can_delete_return("ADMIN"))
        self.assertFalse(ReturnWindow.can_delete_return("QL01"))
        self.assertFalse(ReturnWindow.can_delete_return("KT01"))

    def test_return_repository_requires_admin_sql_login_for_hard_delete(self):
        import inspect
        source = inspect.getsource(ReturnRepository.delete_return)
        self.assertIn("USER_NAME() = N'admin'", source)
        self.assertNotIn("self.ensure_manager(", source)

    def test_accountant_role_has_read_only_access_to_return_documents(self):
        script = (Path(__file__).resolve().parents[1] / "database" / "script.sql").read_text(encoding="utf-8")
        self.assertIn("GRANT SELECT ON dbo.PHIEU_DOI_TRA TO rl_KeToan", script)
        self.assertIn("GRANT SELECT ON dbo.CHI_TIET_DOI_TRA TO rl_KeToan", script)
        self.assertNotIn("GRANT SELECT, INSERT, UPDATE ON dbo.PHIEU_DOI_TRA TO rl_KeToan", script)
        self.assertNotIn("GRANT SELECT, INSERT, UPDATE ON dbo.CHI_TIET_DOI_TRA TO rl_KeToan", script)



if __name__ == "__main__":
    unittest.main()
