"""Unit tests for nha cung cap functionality."""

import unittest

from core.nha_cung_cap.repository import NhaCungCapRepository
from core.nha_cung_cap.service import NhaCungCapService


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


class SupplierRepositoryProcedureTests(unittest.TestCase):
    class CaptureCursor:
        def __init__(self, one_results=None, all_results=None):
            self.one_results = list(one_results or [])
            self.all_results = list(all_results or [])
            self.calls = []

        def execute(self, sql, *params):
            self.calls.append((sql, params))
            return self

        def fetchone(self):
            return self.one_results.pop(0) if self.one_results else None

        def fetchall(self):
            return self.all_results.pop(0) if self.all_results else []

        def close(self):
            pass

    class CaptureConnection:
        def __init__(self, cursor):
            self._cursor = cursor
            self.committed = False
            self.rolled_back = False

        def cursor(self):
            return self._cursor

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

    def repository(self, one_results=None, all_results=None):
        cursor = self.CaptureCursor(one_results, all_results)
        connection = self.CaptureConnection(cursor)
        return NhaCungCapRepository(connection), cursor, connection


    def test_employee_role_uses_direct_select_but_admin_is_local(self):
        repository, cursor, _ = self.repository(one_results=[("Nhân viên kho",)])
        self.assertEqual(repository.get_employee_role("NV01"), "Nhân viên kho")
        self.assertIn("SELECT VAITRO FROM dbo.NHAN_VIEN", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("NV01",))
        self.assertEqual(repository.get_employee_role("admin"), "Quản lý")
        self.assertEqual(len(cursor.calls), 1)
    def test_supplier_list_passes_search_and_inactive_flag(self):
        repository, cursor, _ = self.repository(
            all_results=[[
                ("NCC001", "Nhà cung cấp A", "0900000000", "Huế", "MST01", 0)
            ]]
        )
        rows = repository.list_suppliers(" NCC ", show_inactive=True)
        self.assertEqual(rows[0][0], "NCC001")
        self.assertIn("FROM dbo.NHA_CUNG_CAP", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("NCC", 1))


    def test_supplier_detail_uses_direct_select(self):
        row = ("NCC001", "Nhà cung cấp A", "0900000000", "Huế", "MST01", 0)
        repository, cursor, _ = self.repository(one_results=[row])
        self.assertEqual(repository.get_supplier("NCC001"), row)
        self.assertIn("FROM dbo.NHA_CUNG_CAP", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("NCC001",))
    def test_preview_supplier_code_uses_procedure(self):
        repository, cursor, connection = self.repository(
            one_results=[("NCC124",)]
        )
        self.assertEqual(repository.preview_next_code(), "NCC124")
        self.assertEqual(len(cursor.calls), 1)
        self.assertIn("FROM dbo.NHA_CUNG_CAP", cursor.calls[0][0])
        self.assertEqual(cursor.calls[0][1], ())
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)


if __name__ == "__main__":
    unittest.main()
