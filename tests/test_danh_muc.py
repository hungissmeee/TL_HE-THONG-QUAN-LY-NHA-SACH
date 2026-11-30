"""Repository and service tests for catalog Stored Procedure integration."""

import unittest

from core.danh_muc.repository import CatalogRepository
from core.danh_muc.service import CatalogService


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

    def repository(self, catalog_type="authors", rows=None, one=None):
        cursor = self.CaptureCursor(rows=rows, one=one)
        connection = self.CaptureConnection(cursor)
        repository = CatalogRepository(connection, catalog_type)
        return repository, cursor, connection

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
                repository, cursor, _ = self.repository(
                    catalog_type=catalog_type, rows=[row]
                )
                results = repository.list_records(" key ")
                self.assertEqual(results, [dict(zip(columns, row))])
                self.assertEqual(
                    cursor.calls,
                    [(
                        "EXEC dbo.sp_DanhSachDanhMuc ?, ?",
                        (catalog_type, "key"),
                    )],
                )

    def test_unknown_catalog_type_is_rejected_when_repository_is_created(self):
        cursor = self.CaptureCursor()
        connection = self.CaptureConnection(cursor)
        with self.assertRaisesRegex(ValueError, "Loại danh mục"):
            CatalogRepository(connection, "arbitrary_table")
        self.assertEqual(cursor.calls, [])

    def test_code_preview_uses_configured_type_and_shared_procedure(self):
        repository, cursor, connection = self.repository(
            catalog_type="publishers", one=("NXB004",)
        )
        self.assertEqual(repository.preview_next_code(), "NXB004")
        self.assertEqual(
            cursor.calls,
            [(
                "EXEC dbo.sp_DuKienMaDanhMuc ?, ?",
                ("publishers", 0),
            )],
        )
        self.assertEqual(connection.commits, 1)
        self.assertEqual(connection.rollbacks, 0)

    def test_service_and_repository_share_the_same_method_contract(self):
        repository, cursor, _ = self.repository(
            catalog_type="genres",
            rows=[("TL001", "Văn học")],
            one=("TL002",),
        )
        service = CatalogService(repository)

        self.assertEqual(
            service.list_records(" văn "),
            [{"MATL": "TL001", "TENTL": "Văn học"}],
        )
        self.assertEqual(service.preview_next_code(), "TL002")
        self.assertEqual(
            cursor.calls,
            [
                (
                    "EXEC dbo.sp_DanhSachDanhMuc ?, ?",
                    ("genres", "văn"),
                ),
                (
                    "EXEC dbo.sp_DuKienMaDanhMuc ?, ?",
                    ("genres", 0),
                ),
            ],
        )

    def test_soft_delete_permission_comes_from_procedure(self):
        repository, cursor, _ = self.repository(one=(1,))
        self.assertTrue(repository.can_soft_delete())
        self.assertEqual(
            cursor.calls,
            [("EXEC dbo.sp_QuyenXoaMemDanhMuc", ())],
        )


if __name__ == "__main__":
    unittest.main()
