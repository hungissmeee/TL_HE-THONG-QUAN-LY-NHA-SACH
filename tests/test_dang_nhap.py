"""Unit tests for dang nhap functionality."""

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

    def test_login_rejects_missing_credentials_before_connecting(self):
        from unittest.mock import Mock

        db = SimpleNamespace(connect=Mock())
        window = LoginWindow(db)
        self.addCleanup(window.close)

        with patch("ui.login.QMessageBox.warning") as warning:
            window.login()

        db.connect.assert_not_called()
        warning.assert_called_once()

    def test_login_errors_cover_expired_and_forced_password_change(self):
        cases = (
            (
                Exception("[28000] Login failed. Password has expired. (18487)"),
                "Mật khẩu đã hết hạn",
            ),
            (
                Exception("[28000] Login failed. Must be changed. (18488)"),
                "yêu cầu đổi mật khẩu",
            ),
            (
                Exception("IM002", "[IM002] Data source name not found"),
                "driver ODBC",
            ),
        )
        for error, expected in cases:
            with self.subTest(error=str(error)):
                self.assertIn(
                    expected.casefold(),
                    LoginWindow.login_error_message(error).casefold(),
                )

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


if __name__ == "__main__":
    unittest.main()
