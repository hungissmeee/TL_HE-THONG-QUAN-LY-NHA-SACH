"""Unit tests for nhan vien functionality."""

import secrets
import unittest

from core.nhan_vien.repository import NhanVienRepository
from core.nhan_vien.service import NhanVienService
from database.connection import Database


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
        password = secrets.token_urlsafe(24)
        return {
            "name": "Nguyễn Văn A",
            "role": "Thu ngân",
            "phone": "0901234567",
            "password": password,
            "confirm_password": password,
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
        return (0, 1, 1, self.disabled_state)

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
            ("EXEC dbo.sp_KiemTraTaiKhoanSQLNhanVien ?", ("NV001",)),
            cursor.commands,
        )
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
            ("EXEC dbo.sp_KiemTraTaiKhoanSQLNhanVien ?", ("NV001",)),
            cursor.commands,
        )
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



class EmployeeRepositoryProcedureTests(unittest.TestCase):
    class CaptureCursor:
        def __init__(self, one_results=None, all_results=None):
            self.one_results = list(one_results or [])
            self.all_results = list(all_results or [])
            self.commands = []
            self.closed = False

        def execute(self, sql, *params):
            self.commands.append((sql, params))
            return self

        def fetchone(self):
            return self.one_results.pop(0) if self.one_results else None

        def fetchall(self):
            return self.all_results.pop(0) if self.all_results else []

        def close(self):
            self.closed = True

    class CaptureConnection:
        def __init__(self, cursor, database="CSDLQLNHASACH"):
            self._cursor = cursor
            self.database = database
            self.commits = 0
            self.rollbacks = 0

        def cursor(self):
            return self._cursor

        def commit(self):
            self.commits += 1

        def rollback(self):
            self.rollbacks += 1

    def repository(self, one_results=None, all_results=None, database="CSDLQLNHASACH"):
        cursor = self.CaptureCursor(one_results, all_results)
        conn = self.CaptureConnection(cursor, database)
        conn.username = "admin"
        return NhanVienRepository(conn), cursor, conn


    def test_employee_list_uses_procedure_and_detail_is_parameterized(self):
        repository, cursor, _ = self.repository(
            all_results=[[
                ("NV001", "Nguyễn Văn A", "Thu ngân", "0900")
            ]],
            one_results=[("NV001", "Nguyễn Văn A", "Thu ngân", "0900")],
        )
        rows = repository.list_employees(" Nguyễn ")
        self.assertEqual(rows[0][0], "NV001")
        self.assertEqual(cursor.commands[-1][0], "EXEC dbo.sp_DanhSachNhanVien ?")
        self.assertEqual(cursor.commands[-1][1], ("Nguyễn",))
        detail = repository.get_employee(" NV001 ")
        self.assertEqual(detail[0], "NV001")
        self.assertIn("FROM dbo.NHAN_VIEN", cursor.commands[-1][0])
        self.assertEqual(cursor.commands[-1][1], ("NV001",))
    def test_preview_employee_code_uses_procedure(self):
        repository, cursor, conn = self.repository(one_results=[("NV004",)])
        self.assertEqual(repository.preview_next_employee_code(), "NV004")
        self.assertEqual(len(cursor.commands), 1)
        self.assertEqual(cursor.commands[0], ("EXEC dbo.sp_DuKienMaNhanVien ?", (0,)))
        self.assertEqual(conn.commits, 1)

    def test_employee_permissions_uses_two_metadata_procedures(self):
        repository, cursor, _ = self.repository(
            one_results=[("NV001", "Nguyễn Văn A", "Thu ngân", "0900", 1, 1)],
            all_results=[[("rl_QuanLy",), ("public",)]],
        )
        info = repository.get_employee_permissions(" NV001 ")
        self.assertEqual(info, {
            "manv": "NV001", "tennv": "Nguyễn Văn A", "vaitro": "Quản lý",
            "sdt": "0900", "account_exists": True, "account_enabled": True,
        })
        self.assertEqual(
            cursor.commands,
            [
                ("EXEC dbo.sp_ThongTinQuyenTaiKhoanNhanVien ?", ("NV001",)),
                ("EXEC dbo.sp_DanhSachVaiTroCSDLNhanVien ?", ("NV001",)),
            ],
        )

    def test_create_employee_uses_locked_code_and_metadata_check_before_ddl(self):
        repository, cursor, conn = self.repository(
            one_results=[
                ("NV003",),
                (0, 0, 0, None),
                ("NV003",),
            ],
        )
        code = repository.create_employee({
            "name": "Nguyễn Văn C", "role": "Thu ngân",
            "phone": None, "password": secrets.token_urlsafe(24),
        })
        self.assertEqual(code, "NV003")
        self.assertEqual(cursor.commands[0], (
            "EXEC dbo.sp_DuKienMaNhanVien ?", (1,)
        ))
        self.assertEqual(cursor.commands[1], (
            "EXEC dbo.sp_KiemTraTaiKhoanSQLNhanVien ?", ("NV003",)
        ))
        commands = [sql for sql, _ in cursor.commands]
        self.assertTrue(any("CREATE LOGIN [NV003]" in sql for sql in commands))
        self.assertIn("CREATE USER [NV003] FOR LOGIN [NV003];", commands)
        self.assertIn("ALTER ROLE [rl_ThuNgan] ADD MEMBER [NV003];", commands)
        self.assertTrue(any("EXEC dbo.sp_LuuHoSoNhanVien" in sql for sql in commands))
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_create_employee_rejects_existing_login_without_running_ddl(self):
        repository, cursor, conn = self.repository(
            one_results=[("NV003",), (1, 0, 1, 0)]
        )
        with self.assertRaisesRegex(ValueError, "Tài khoản SQL đã tồn tại"):
            repository.create_employee({
                "name": "Nguyễn Văn C", "role": "Thu ngân",
                "phone": None, "password": secrets.token_urlsafe(24),
            })
        self.assertFalse(any("CREATE LOGIN" in sql for sql, _ in cursor.commands))
        self.assertEqual(conn.rollbacks, 1)

    def test_role_update_uses_database_role_procedures_and_keeps_ddl(self):
        repository, cursor, conn = self.repository(
            one_results=[(0, 1, 1, 0), ("NV001",)],
            all_results=[[("rl_ThuNgan",)]],
        )
        repository.update_employee_role("NV001", "Kế toán")
        self.assertIn(
            ("EXEC dbo.sp_KiemTraTaiKhoanSQLNhanVien ?", ("NV001",)),
            cursor.commands,
        )
        self.assertIn(
            ("EXEC dbo.sp_DanhSachVaiTroCSDLNhanVien ?", ("NV001",)),
            cursor.commands,
        )
        self.assertIn(
            ("ALTER ROLE [rl_ThuNgan] DROP MEMBER [NV001]", ()),
            cursor.commands,
        )
        self.assertIn(
            ("ALTER ROLE [rl_KeToan] ADD MEMBER [NV001]", ()),
            cursor.commands,
        )
        self.assertEqual(conn.commits, 1)

    def test_delete_account_uses_metadata_procedure_then_keeps_drop_ddl(self):
        repository, cursor, conn = self.repository(
            one_results=[(1, 1, 1, 0)]
        )
        repository.delete_account("NV001")
        self.assertIn(
            ("EXEC dbo.sp_KiemTraTaiKhoanSQLNhanVien ?", ("NV001",)),
            cursor.commands,
        )
        self.assertIn(("DROP USER [NV001]", ()), cursor.commands)
        self.assertIn(("DROP LOGIN [NV001]", ()), cursor.commands)
        self.assertEqual(conn.commits, 1)


if __name__ == "__main__":
    unittest.main()
