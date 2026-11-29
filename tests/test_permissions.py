"""Kiểm thử quyền truy cập các trang và liên kết tham chiếu."""

import unittest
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

    def test_warehouse_role_has_inventory_pages_not_sales_or_reports(self):
        self.assertTrue(can_access_page("nv03", "Nhân viên kho", "imports"))
        self.assertTrue(can_access_page("nv03", "Nhân viên kho", "suppliers"))
        self.assertFalse(can_access_page("nv03", "Nhân viên kho", "invoices"))
        self.assertFalse(can_access_page("nv03", "Nhân viên kho", "report_center"))

if __name__ == "__main__":
    unittest.main()
