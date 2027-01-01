"""SQL identity mapping tests; no live SQL Server connection is required."""

import unittest
from unittest.mock import Mock

from backend.sql_identity import IdentityError, read_sql_principal


class FakeCursor:
    def __init__(self, identity, employee):
        self.rows = [identity + (employee or (None,) * 4) if identity else None]
        self.index = -1
        self.close = Mock()

    def execute(self, *_args, **_kwargs):
        self.index += 1
        return self

    def fetchone(self):
        return self.rows[self.index]


class FakeDatabase:
    def __init__(self, identity, employee):
        self.fake_cursor = FakeCursor(identity, employee)
        self.connection = Mock()
        self.connection.cursor.return_value = self.fake_cursor

    def get_connection(self):
        return self.connection


class SqlIdentityTests(unittest.TestCase):
    def test_employee_role_must_match_database_role(self):
        db = FakeDatabase(("NV001", 0, 0, 1, 0, 0), ("NV001", "Nhân viên A", "Thu ngân", "0900000000"))
        principal = read_sql_principal(db, "NV001")
        self.assertEqual(principal["user"]["role"], "Thu ngân")
        self.assertIn("invoices", principal["permissions"])
        db.fake_cursor.close.assert_called_once()

    def test_mismatched_employee_role_is_rejected(self):
        db = FakeDatabase(("NV001", 0, 1, 0, 0, 0), ("NV001", "Nhân viên A", "Thu ngân", None))
        with self.assertRaisesRegex(IdentityError, "không khớp"):
            read_sql_principal(db, "NV001")
        db.fake_cursor.close.assert_called_once()

    def test_login_with_multiple_application_roles_is_rejected(self):
        db = FakeDatabase(("NV001", 0, 1, 1, 0, 0), ("NV001", "Nhân viên A", "Quản lý", None))
        with self.assertRaisesRegex(IdentityError, "đúng một"):
            read_sql_principal(db, "NV001")

    def test_admin_must_have_admin_employee_profile(self):
        db = FakeDatabase(("admin", 1, 0, 0, 0, 0), ("admin", "Quản trị viên", "Quản lý", None))
        with self.assertRaisesRegex(IdentityError, "không khớp"):
            read_sql_principal(db, "admin")

    def test_admin_with_owner_role_and_matching_profile_is_accepted(self):
        db = FakeDatabase(("admin", 1, 0, 0, 0, 0), ("admin", "Quản trị viên", "Quản trị hệ thống", None))
        principal = read_sql_principal(db, "admin")
        self.assertEqual(principal["user"]["role"], "Quản trị hệ thống")
        self.assertIn("employees", principal["permissions"])


if __name__ == "__main__":
    unittest.main()
