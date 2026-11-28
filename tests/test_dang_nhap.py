"""Unit tests for dang nhap functionality and permissions."""

import unittest
from tests._test_support import *


class LoginWindowTests(unittest.TestCase):
    """Kiểm thử thông báo đăng nhập và phím Enter."""

    def test_login_errors_are_mapped_to_friendly_messages(self):
        cases = [
            (
                Exception(
                    "[28000] [Microsoft][ODBC Driver 18 for SQL Server] "
                    "[SQL Server]Login failed for user 'NV001'. (18456)"
                ),
                "Tài khoản hoặc mật khẩu không chính xác.",
            ),
            (
                Exception(
                    "[28000] [Microsoft][SQL Server]Login failed for user 'NV001'. "
                    "Reason: The account is disabled. (18470)"
                ),
                "Tài khoản đã bị vô hiệu hóa.",
            ),
            (
                Exception("[42000] [SQL Server]Cannot open database requested by the login. (4060)"),
                "không thể truy cập cơ sở dữ liệu",
            ),
            (
                Exception("HYT00", "[HYT00] Login timeout expired"),
                "Không thể kết nối đến SQL Server.",
            ),
        ]
        for error, expected in cases:
            with self.subTest(error=str(error)):
                self.assertIn(
                    expected.casefold(),
                    LoginWindow.login_error_message(error).casefold(),
                )

    def test_unknown_sql_error_does_not_leak_raw_diagnostics(self):
        error = Exception("[42000] internal SQL detail with server path")
        message = LoginWindow.login_error_message(error)
        self.assertNotIn("internal SQL detail", message)
        self.assertNotIn("server path", message)
        self.assertIn("liên hệ quản trị viên", message.casefold())

    def test_enter_from_password_submits_login(self):
        with patch.object(LoginWindow, "login") as login:
            window = LoginWindow(SimpleNamespace())
            self.addCleanup(window.close)
            window.password.setText("secret")
            window.show()
            window.password.setFocus()
            _APP.processEvents()
            QTest.keyClick(window.password, Qt.Key.Key_Return)
            login.assert_called_once_with()

    def test_enter_from_username_moves_focus_to_password(self):
        window = LoginWindow(SimpleNamespace())
        self.addCleanup(window.close)
        window.username.setText("NV001")
        window.password.clear()
        window.show()
        window.username.setFocus()
        _APP.processEvents()
        QTest.keyClick(window.username, Qt.Key.Key_Return)
        self.assertIs(window.focusWidget(), window.password)


class RoleNavigationPermissionTests(unittest.TestCase):
    """Kiểm thử các quy tắc chuyển đổi số và kiểm tra dữ liệu đầu vào."""

    def test_role_navigation_contains_expected_pages_for_each_role(self):
        self.assertIn("invoices", MainWindow.ROLE_PAGE_ACCESS["Thu ngân"])
        self.assertIn("imports", MainWindow.ROLE_PAGE_ACCESS["Nhân viên kho"])
        self.assertIn("returns", MainWindow.ROLE_PAGE_ACCESS["Quản lý"])
        self.assertIn("returns", MainWindow.ROLE_PAGE_ACCESS["Kế toán"])
        self.assertIn("report_center", MainWindow.ROLE_PAGE_ACCESS["Quản lý"])
        self.assertIn("report_center", MainWindow.ROLE_PAGE_ACCESS["Kế toán"])
        self.assertNotIn("report_center", MainWindow.ROLE_PAGE_ACCESS["Thu ngân"])
        self.assertNotIn("report_center", MainWindow.ROLE_PAGE_ACCESS["Nhân viên kho"])

    def test_admin_is_recognized_case_insensitively(self):
        self.assertTrue(is_admin_account("admin"))
        self.assertTrue(is_admin_account(" ADMIN "))
        self.assertFalse(is_admin_account("NV01"))

    def test_admin_can_access_every_registered_page(self):
        all_pages = {
            "home", "products", "employees", "suppliers", "imports",
            "invoices", "returns", "shifts", "authors", "genres",
            "publishers", "brands", "report_center",
        }
        allowed = allowed_pages_for_user(
            "admin", "", MainWindow.ROLE_PAGE_ACCESS, all_pages
        )
        self.assertEqual(allowed, all_pages)

    def test_non_admin_keeps_role_based_page_restrictions(self):
        all_pages = {"home", "products", "invoices", "returns", "reports"}
        allowed = allowed_pages_for_user(
            "NV01", "Thu ngân", MainWindow.ROLE_PAGE_ACCESS, all_pages
        )
        self.assertEqual(allowed, set(MainWindow.ROLE_PAGE_ACCESS["Thu ngân"]))
        self.assertNotIn("returns", allowed)
        self.assertNotIn("reports", allowed)


if __name__ == "__main__":
    unittest.main()
