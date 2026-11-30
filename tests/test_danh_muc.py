"""Repository tests for catalog Stored Procedure integration."""

import unittest

from core.danh_muc.repository import DanhMucRepository


class CatalogRepositoryProcedureTests(unittest.TestCase):
    class CaptureCursor:
        def __init__(self, rows=None, one=None):
            self.rows = list(rows or [])
            self.one = one
            self.calls = []

        def execute(self, sql, *params):
            self.calls.append((sql, params))
            return self

        def fetchall(self):
            return self.rows

        def fetchone(self):
            return self.one

        def close(self):
            pass

    class CaptureConnection:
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

    def repository(self, rows=None, one=None):
        cursor = self.CaptureCursor(rows=rows, one=one)
        connection = self.CaptureConnection(cursor)
        return DanhMucRepository(connection), cursor, connection

    def test_each_catalog_type_maps_its_result_columns(self):
        cases = [
            ("authors", ("MATG", "TENTG"), ("TG001", "Tác giả")),
            ("genres", ("MATL", "TENTL"), ("TL001", "Thể loại")),
            ("publishers", ("MANXB", "TENNXB", "DIACHI"),
             ("NXB001", "Nhà xuất bản", "Hà Nội")),
            ("brands", ("MATH", "TENTH", "XUATXU"),
             ("TH001", "Thương hiệu", "Việt Nam")),
        ]
        for catalog_type, columns, row in cases:
            with self.subTest(catalog_type=catalog_type):
                repository, cursor, _ = self.repository(rows=[row])
                results = repository.list_records(catalog_type, " key ")
                self.assertEqual(
                    results,
                    [dict(zip(columns, row))],
                )
                self.assertEqual(
                    cursor.calls,
                    [(
                        "EXEC dbo.sp_DanhSachDanhMuc ?, ?",
                        (catalog_type, "key"),
                    )],
                )

    def test_unknown_catalog_type_is_rejected_without_query(self):
        repository, cursor, _ = self.repository()
        with self.assertRaisesRegex(ValueError, "Loại danh mục"):
            repository.list_records("arbitrary_table")
        self.assertEqual(cursor.calls, [])

    def test_code_preview_uses_shared_procedure_and_commits(self):
        repository, cursor, connection = self.repository(one=("NXB004",))
        self.assertEqual(repository.preview_next_code("publishers"), "NXB004")
        self.assertEqual(
            cursor.calls,
            [(
                "EXEC dbo.sp_DuKienMaDanhMuc ?, ?",
                ("publishers", 0),
            )],
        )
        self.assertEqual(connection.commits, 1)
        self.assertEqual(connection.rollbacks, 0)

    def test_unknown_code_preview_type_is_rejected_without_query(self):
        repository, cursor, _ = self.repository()
        with self.assertRaisesRegex(ValueError, "Loại danh mục"):
            repository.preview_next_code("other")
        self.assertEqual(cursor.calls, [])

    def test_soft_delete_permission_comes_from_procedure(self):
        repository, cursor, _ = self.repository(one=(1,))
        self.assertTrue(repository.can_soft_delete())
        self.assertEqual(
            cursor.calls,
            [("EXEC dbo.sp_QuyenXoaMemDanhMuc", ())],
        )


if __name__ == "__main__":
    unittest.main()
