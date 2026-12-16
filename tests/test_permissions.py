"""Kiểm thử quyền truy cập các trang và liên kết tham chiếu."""

import unittest
from pathlib import Path

if not (Path(__file__).resolve().parents[1] / "ui").is_dir():
    raise unittest.SkipTest("Desktop UI is absent on the web branch")

from unittest.mock import patch

from ui.permissions import (
    allowed_pages_for_user,
    can_access_page,
    can_view_reference,
)


class FakeDatabase:
    def __init__(self, username):
        self.username = username


class PagePermissionTests(unittest.TestCase):
    def test_manager_can_access_business_pages_but_not_employee_management(self):
        self.assertTrue(can_access_page("nv01", "Quản lý", "invoices"))
        self.assertTrue(can_access_page("nv01", "Quản lý", "report_center"))
        self.assertFalse(can_access_page("nv01", "Quản lý", "employees"))

    def test_cashier_only_has_sales_and_shift_pages(self):
        self.assertTrue(can_access_page("nv02", "Thu ngân", "invoices"))
        self.assertTrue(can_access_page("nv02", "Thu ngân", "products"))
        self.assertFalse(can_access_page("nv02", "Thu ngân", "returns"))
        self.assertFalse(can_access_page("nv02", "Thu ngân", "suppliers"))

    def test_warehouse_role_has_inventory_pages_not_sales_or_reports(self):
        self.assertTrue(can_access_page("nv03", "Nhân viên kho", "imports"))
        self.assertTrue(can_access_page("nv03", "Nhân viên kho", "suppliers"))
        self.assertFalse(can_access_page("nv03", "Nhân viên kho", "invoices"))
        self.assertFalse(can_access_page("nv03", "Nhân viên kho", "report_center"))

    def test_accountant_has_finance_pages_but_not_promotion_management(self):
        self.assertTrue(can_access_page("nv04", "Kế toán", "returns"))
        self.assertTrue(can_access_page("nv04", "Kế toán", "report_center"))
        self.assertFalse(can_access_page("nv04", "Kế toán", "promotions"))
        self.assertFalse(can_access_page("nv04", "Kế toán", "employees"))

    def test_admin_can_access_employee_page_and_all_declared_pages(self):
        all_pages = {"home", "products", "employees", "report_center"}
        self.assertEqual(
            allowed_pages_for_user("ADMIN", "", {}, all_pages),
            all_pages,
        )
        self.assertTrue(can_access_page("admin", "", "employees"))

    def test_unknown_role_defaults_to_home_only(self):
        self.assertTrue(can_access_page("nv99", "Vai trò lạ", "home"))
        self.assertFalse(can_access_page("nv99", "Vai trò lạ", "invoices"))

    def test_reference_link_requires_destination_page_permission(self):
        db = FakeDatabase("nv01")
        with patch("ui.permissions.current_employee_role", return_value="Quản lý"):
            self.assertTrue(can_view_reference(db, "invoices"))
            self.assertFalse(can_view_reference(db, "employees"))

    def test_missing_shift_id_is_never_a_valid_link_target(self):
        db = FakeDatabase("nv01")
        with patch("ui.permissions.current_employee_role", return_value="Quản lý"):
            self.assertFalse(can_view_reference(db, "shifts", None))


if __name__ == "__main__":
    unittest.main()
