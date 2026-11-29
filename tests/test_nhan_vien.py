"""Unit tests for nhan vien functionality."""

import unittest
from tests._test_support import *


class FakeEmployeeRepository(NhanVienRepository):
    def __init__(self):
        self.created = None
        self.updated_role = None
        self.account_status = None
        self.deleted = None

    def create_employee(self, data):
        self.created = data
        return "NV003"

    def update_employee_role(self, employee_code, role):
        self.updated_role = (employee_code, role)
        return True

    def set_account_enabled(self, employee_code, enabled):
        self.account_status = (employee_code, enabled)
        return True

    def delete_account(self, employee_code):
        self.deleted = employee_code
        return True


class EmployeeServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeEmployeeRepository()
        self.service = NhanVienService(self.repository)

    def valid_data(self):
        return {
            "name": "Nguyễn Văn A",
            "role": "Thu ngân",
            "phone": "0901234567",
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
        }

    def test_create_employee_normalizes_and_delegates_data(self):
        code = self.service.create_employee(self.valid_data())
        self.assertEqual(code, "NV003")
        self.assertEqual(self.repository.created["name"], "Nguyễn Văn A")
        self.assertEqual(self.repository.created["role"], "Thu ngân")
        self.assertEqual(self.repository.created["phone"], "0901234567")
        self.assertNotIn("confirm_password", self.repository.created)

    def test_create_employee_rejects_missing_name(self):
        data = self.valid_data()
        data["name"] = "  "
        with self.assertRaisesRegex(ValueError, "họ tên"):
            self.service.create_employee(data)

    def test_create_employee_rejects_invalid_role(self):
        data = self.valid_data()
        data["role"] = "Admin"
        with self.assertRaisesRegex(ValueError, "vai trò"):
            self.service.create_employee(data)

    def test_create_employee_rejects_password_mismatch(self):
        data = self.valid_data()
        data["confirm_password"] = "different"
        with self.assertRaisesRegex(ValueError, "không khớp"):
            self.service.create_employee(data)

    def test_create_employee_rejects_invalid_phone(self):
        data = self.valid_data()
        data["phone"] = "phone-number"
        with self.assertRaisesRegex(ValueError, "Số điện thoại"):
            self.service.create_employee(data)

    def test_create_employee_rejects_name_over_100_characters(self):
        data = self.valid_data()
        data["name"] = "A" * 101
        with self.assertRaisesRegex(ValueError, "100 ký tự"):
            self.service.create_employee(data)

    def test_create_employee_rejects_password_over_128_characters(self):
        data = self.valid_data()
        data["password"] = "P" * 129
        data["confirm_password"] = data["password"]
        with self.assertRaisesRegex(ValueError, "128 ký tự"):
            self.service.create_employee(data)

    def test_update_role_normalizes_employee_code(self):
        self.service.update_employee_role(" NV003 ", "Kế toán")
        self.assertEqual(self.repository.updated_role, ("NV003", "Kế toán"))

    def test_account_status_requires_boolean(self):
        with self.assertRaisesRegex(ValueError, "Trạng thái"):
            self.service.set_account_enabled("NV003", 1)

    def test_account_status_delegates_valid_value(self):
        self.service.set_account_enabled(" NV003 ", False)
        self.assertEqual(self.repository.account_status, ("NV003", False))

    def test_delete_account_normalizes_code(self):
        self.service.delete_account(" NV003 ")
        self.assertEqual(self.repository.deleted, "NV003")


class FakeCursor:
    def __init__(self, disabled_state=None):
        self.disabled_state = disabled_state
        self.commands = []
        self.closed = False

    def execute(self, sql, *params):
        self.commands.append((sql, params))
        return self

    def fetchone(self):
        if self.disabled_state is None:
            return None
        return (self.disabled_state,)

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class EmployeeAccountStatusTests(unittest.TestCase):
    def make_database(self, disabled_state):
        cursor = FakeCursor(disabled_state)
        connection = FakeConnection(cursor)
        db = Database()
        db.username = "admin"
        db.conn = connection
        return db, cursor, connection

    def test_disable_account_uses_alter_login_disable(self):
        db, cursor, connection = self.make_database(0)

        NhanVienRepository(db).set_account_enabled("NV001", False)

        self.assertIn(
            ("ALTER LOGIN [NV001] DISABLE", ()),
            cursor.commands,
        )
        self.assertEqual(connection.commits, 1)
        self.assertEqual(connection.rollbacks, 0)
        self.assertTrue(cursor.closed)

    def test_enable_account_uses_alter_login_enable(self):
        db, cursor, connection = self.make_database(1)

        NhanVienRepository(db).set_account_enabled("NV001", True)

        self.assertIn(
            ("ALTER LOGIN [NV001] ENABLE", ()),
            cursor.commands,
        )
        self.assertEqual(connection.commits, 1)

    def test_missing_sql_login_is_rejected(self):
        db, cursor, connection = self.make_database(None)

        with self.assertRaisesRegex(Exception, "không tồn tại"):
            NhanVienRepository(db).set_account_enabled("NV999", False)

        self.assertEqual(connection.rollbacks, 1)
        self.assertTrue(cursor.closed)


if __name__ == "__main__":
    unittest.main()
