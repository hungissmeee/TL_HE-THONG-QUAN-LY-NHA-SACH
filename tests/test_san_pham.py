"""Unit tests for san pham va danh muc functionality."""

import re
import unittest
from datetime import date
from tests._test_support import *


class FakeProductRepository(SanPhamRepository):
    """Repository giả để kiểm tra service mà không mở kết nối database."""

    def __init__(self):
        self.saved = None

    def save_product(self, data, product_code=None):
        self.saved = (data, product_code)
        return product_code or "SP001"


class ProductServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeProductRepository()
        self.service = SanPhamService(self.repository)

    def valid_book(self):
        return {
            "tensp": "Sách kiểm thử",
            "dvt": "Quyển",
            "giaban": "125000.50",
            "vat": "8",
            "barcode": "8930000000001",
            "product_type": "book",
            "isbn": "9786040000000",
            "namxb": "2025",
            "manxb": "NXB001",
            "book_categories": ["DMS001", "DMS002", "DMS001"],
            "authors": ["TG001", "TG001", "TG002"],
            "genres": ["TL001"],
        }

    def test_save_book_normalizes_values(self):
        code = self.service.save_product(self.valid_book())
        self.assertEqual(code, "SP001")
        payload, product_code = self.repository.saved
        self.assertIsNone(product_code)
        self.assertEqual(payload["giaban"], Decimal("125000.50"))
        self.assertEqual(payload["vat"], Decimal("8"))
        self.assertEqual(payload["authors"], ["TG001", "TG002"])
        self.assertEqual(payload["genres"], ["TL001"])
        self.assertEqual(payload["book_categories"], ["DMS001", "DMS002"])

    def test_save_edit_passes_existing_product_code(self):
        code = self.service.save_product(self.valid_book(), product_code="SP023")
        self.assertEqual(code, "SP023")
        self.assertEqual(self.repository.saved[1], "SP023")

    def test_rejects_missing_name(self):
        data = self.valid_book()
        data["tensp"] = "  "
        with self.assertRaisesRegex(ValueError, "tên sản phẩm"):
            self.service.save_product(data)

    def test_rejects_negative_price(self):
        data = self.valid_book()
        data["giaban"] = "-1"
        with self.assertRaisesRegex(ValueError, "Giá bán"):
            self.service.save_product(data)

    def test_rejects_vat_above_100(self):
        data = self.valid_book()
        data["vat"] = "101"
        with self.assertRaisesRegex(ValueError, "VAT"):
            self.service.save_product(data)

    def test_rejects_missing_publisher_for_book(self):
        data = self.valid_book()
        data["manxb"] = None
        with self.assertRaisesRegex(ValueError, "nhà xuất bản"):
            self.service.save_product(data)

    def test_rejects_missing_brand_for_other_product(self):
        data = self.valid_book()
        data["product_type"] = "other"
        data["math"] = ""
        with self.assertRaisesRegex(ValueError, "thương hiệu"):
            self.service.save_product(data)

    def test_other_product_preserves_manufacturing_date(self):
        data = self.valid_book()
        data["product_type"] = "other"
        data["math"] = "TH001"
        data["ngaysx"] = date(2026, 1, 2)
        self.service.save_product(data)
        self.assertEqual(self.repository.saved[0]["ngaysx"], date(2026, 1, 2))


class ProductListColumnTests(unittest.TestCase):
    """Bảng danh sách chỉ hiển thị những trường chung của sản phẩm."""

    def test_isbn_remains_searchable_and_visible_in_book_details(self):
        import inspect
        from core.san_pham.repository import SanPhamRepository
        from ui.san_pham.chi_tiet import ProductDetailDialog

        repository_source = inspect.getsource(SanPhamRepository.list_products)
        detail_source = inspect.getsource(ProductDetailDialog.setup_ui)
        from pathlib import Path

        self.assertIn("FROM dbo.vw_ThongTinSanPham", repository_source)
        self.assertIn("SELECT", repository_source.upper())

        sql_source = (
            Path(__file__).resolve().parents[1] / "database" / "sql_objects.sql"
        ).read_text(encoding="utf-8-sig")
        self.assertNotIn("CREATE OR ALTER PROCEDURE dbo.sp_DanhSachSanPham", sql_source)
        self.assertIn("V.ISBN LIKE N'%' + @Keyword", repository_source)
        self.assertIn("V.MANXB LIKE N'%' + @Keyword", repository_source)
        self.assertIn("V.MATH LIKE N'%' + @Keyword", repository_source)
        self.assertIn("THUOC_TG", repository_source)
        self.assertIn("THUOC_TL", repository_source)

        self.assertIn("detail.get('isbn')", detail_source)
        self.assertIn("'ISBN:'", detail_source)



class ProductRepositoryProcedureTests(unittest.TestCase):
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
            self.commits = 0
            self.rollbacks = 0

        def cursor(self):
            return self._cursor

        def commit(self):
            self.commits += 1

        def rollback(self):
            self.rollbacks += 1

    def repository(self, one_results=None, all_results=None):
        cursor = self.CaptureCursor(one_results, all_results)
        connection = self.CaptureConnection(cursor)
        return SanPhamRepository(connection), cursor, connection

    def product_row(self, loai="Sách"):
        return (
            "SP001", "Sách thử", loai, "Cuốn",
            Decimal("50000"), Decimal("75000"), 2,
            Decimal("8"), "893001",
        )


    def test_product_list_uses_procedure_and_detail_uses_shared_view(self):
        repository, cursor, _ = self.repository(
            all_results=[[self.product_row()]],
            one_results=[self.product_row()],
        )
        rows = repository.list_products(" Sách ")
        self.assertEqual(rows[0]["masp"], "SP001")
        self.assertIn("FROM dbo.vw_ThongTinSanPham", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("Sách",))
        detail = repository.get_product("SP001")
        self.assertEqual(detail["masp"], "SP001")
        self.assertIn("FROM dbo.vw_ThongTinSanPham", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("SP001",))

    def test_product_edit_loads_link_codes_using_direct_selects(self):
        edit_row = (
            "SP001", "Sách thử", "Cuốn", Decimal("50000"), Decimal("75000"),
            2, Decimal("8"), "Sách", "9786040000000", 2025,
            "NXB001", None, None, "893001",
        )
        repository, cursor, _ = self.repository(
            one_results=[edit_row],
            all_results=[[("TG001",)], [("TL001",)], [("DMS001",), ("DMS002",)]],
        )
        result = repository.get_product_for_edit("SP001")
        self.assertEqual(result["selected_author_codes"], {"TG001"})
        self.assertEqual(result["selected_genre_codes"], {"TL001"})
        self.assertEqual(result["selected_book_category_codes"], {"DMS001", "DMS002"})
        self.assertIn("FROM dbo.vw_ThongTinSanPham", cursor.calls[0][0])
        self.assertEqual(cursor.calls[0][1], ("SP001",))
        self.assertIn("SELECT MATG FROM dbo.THUOC_TG", cursor.calls[1][0])
        self.assertIn("SELECT MATL FROM dbo.THUOC_TL", cursor.calls[2][0])
        self.assertIn("SELECT MADMS FROM dbo.THUOC_DMS", cursor.calls[3][0])

    def test_lookup_data_uses_json_for_selected_soft_deleted_links(self):
        repository, cursor, _ = self.repository(
            all_results=[
                [("NXB001", "NXB A", 1)],
                [("TG001", "Tác giả cũ", 1)],
                [("TL001", "Thể loại cũ", 1)],
                [("DMS001", "Danh mục sách cũ", 1)],
                [("TH001", "Thương hiệu", 0)],
            ]
        )
        result = repository.get_lookup_data(
            selected_publisher="NXB001",
            selected_brand="TH001",
            selected_authors={"TG001"},
            selected_genres={"TL001"},
            selected_book_categories={"DMS001"},
        )
        self.assertEqual(result["publishers"][0][2], 1)
        self.assertEqual(result["authors"][0][0], "TG001")
        self.assertEqual(result["genres"][0][0], "TL001")
        self.assertEqual(result["book_categories"][0][0], "DMS001")
        self.assertEqual(result["brands"][0][0], "TH001")
        self.assertIn("FROM dbo.NHA_XUAT_BAN", cursor.calls[0][0])
        self.assertIn("OPENJSON(@SelectedAuthorsJson)", cursor.calls[1][0])
        self.assertIn("OPENJSON(@SelectedGenresJson)", cursor.calls[2][0])
        self.assertIn("OPENJSON(@SelectedBookCategoriesJson)", cursor.calls[3][0])
        self.assertIn("FROM dbo.THUONG_HIEU", cursor.calls[4][0])
        self.assertEqual(cursor.calls[1][1], ('["TG001"]',))
        self.assertEqual(cursor.calls[2][1], ('["TL001"]',))
        self.assertEqual(cursor.calls[0][1], ("NXB001", "NXB001"))
        self.assertEqual(cursor.calls[3][1], ('["DMS001"]',))
        self.assertEqual(cursor.calls[4][1], ("TH001", "TH001"))

    def test_book_details_use_direct_selects(self):
        repository, cursor, _ = self.repository(
            one_results=[
                self.product_row("Sách"),
                ("9786040000000", 2025, "NXB A"),
            ],
            all_results=[[("Tác giả A",)], [("Trinh thám",)]],
        )
        result = repository.get_product_detail("SP001")
        self.assertEqual(result["isbn"], "9786040000000")
        self.assertEqual(result["authors"], ["Tác giả A"])
        self.assertEqual(result["genres"], ["Trinh thám"])
        self.assertIn("FROM dbo.vw_ThongTinSanPham", cursor.calls[0][0])
        self.assertIn("FROM dbo.vw_ThongTinSanPham", cursor.calls[1][0])
        self.assertIn("FROM dbo.THUOC_TG TTG", cursor.calls[2][0])
        self.assertIn("FROM dbo.THUOC_TL TTL", cursor.calls[3][0])

    def test_other_product_detail_uses_shared_view(self):
        repository, cursor, _ = self.repository(
            one_results=[
                self.product_row("Sản phẩm khác"),
                (date(2026, 1, 2), "Thương hiệu A", "Việt Nam"),
            ]
        )
        result = repository.get_product_detail("SP002")
        self.assertEqual(result["brand_name"], "Thương hiệu A")
        self.assertEqual(result["brand_origin"], "Việt Nam")
        self.assertIn("FROM dbo.vw_ThongTinSanPham", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("SP002",))
    def test_permissions_and_code_preview_use_procedures(self):
        repository, cursor, connection = self.repository(
            one_results=[
                (1, 1, 0, 1),
                ("SP124",),
            ]
        )
        self.assertEqual(repository.get_permissions(), {
            "can_add": True, "can_edit": True,
            "can_delete": False, "can_edit_sale_price": True,
        })
        self.assertEqual(
            cursor.calls[-1],
            ("EXEC dbo.sp_QuyenSanPhamHienTai", ()),
        )
        self.assertEqual(repository.preview_next_product_code(), "SP124")
        self.assertIn("FROM dbo.SAN_PHAM", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ())
        self.assertEqual(connection.commits, 1)


class ProductLookupTests(unittest.TestCase):
    """Kiểm thử tra cứu sản phẩm bằng mã sản phẩm, barcode và ISBN."""

    def setUp(self):
        self.products = {
            "SP001": {
                "tensp": "Yuru Camp - Tập 1",
                "barcode": "8931234567890",
                "isbn": "9786041234567",
            },
            "SP002": {
                "tensp": "Sổ tay",
                "barcode": "8939876543210",
                "isbn": "",
            },
        }

    def test_lookup_by_exact_barcode(self):
        self.assertEqual(
            find_matching_product_codes(self.products, "8931234567890"),
            ["SP001"],
        )

    def test_lookup_book_by_exact_isbn(self):
        self.assertEqual(
            find_matching_product_codes(self.products, "9786041234567"),
            ["SP001"],
        )

    def test_lookup_by_partial_barcode(self):
        self.assertEqual(
            find_matching_product_codes(self.products, "893987"),
            ["SP002"],
        )

    def test_lookup_ignores_case_and_outer_spaces(self):
        self.assertEqual(
            find_matching_product_codes(self.products, "  yuru camp  "),
            ["SP001"],
        )

    def test_empty_lookup_returns_no_products(self):
        self.assertEqual(find_matching_product_codes(self.products, "  "), [])


class CatalogAddDialogTests(unittest.TestCase):
    """Kiểm thử popup thêm danh mục dùng chung."""

    def test_add_dialog_builds_fields_and_preserves_auto_generated_code(self):
        from ui.danh_muc import CatalogAddDialog

        dialog = CatalogAddDialog(
            CATALOGS["publishers"],
            code_preview="NXB012",
        )
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.windowTitle(), "Thêm nhà xuất bản")
        self.assertEqual(dialog.inputs["MANXB"].text(), "NXB012")
        self.assertTrue(dialog.inputs["MANXB"].isReadOnly())

        dialog.inputs["TENNXB"].setText("Nhà xuất bản thử nghiệm")
        dialog.inputs["DIACHI"].setText("Huế")
        self.assertEqual(
            dialog.get_values(),
            ["NXB012", "Nhà xuất bản thử nghiệm", "Huế"],
        )

    def test_add_dialog_reuses_one_generic_form_for_each_catalog(self):
        from ui.danh_muc import CatalogAddDialog

        for catalog_type, config in CATALOGS.items():
            with self.subTest(catalog_type=catalog_type):
                dialog = CatalogAddDialog(config)
                self.assertEqual(
                    set(dialog.inputs),
                    {field[0] for field in config["fields"]},
                )
                self.assertTrue(dialog.inputs[config["id_column"]].isReadOnly())
                dialog.close()


class ProductInputValidationTests(unittest.TestCase):
    """Kiểm thử các quy tắc chuyển đổi số và kiểm tra dữ liệu đầu vào."""

    def test_product_decimal_accepts_comma_decimal_separator(self):
        self.assertEqual(
            ProductFormDialog.parse_decimal("12,50", "Giá bán"),
            Decimal("12.50"),
        )

    def test_product_decimal_rejects_negative_value(self):
        with self.assertRaisesRegex(ValueError, "không được âm"):
            ProductFormDialog.parse_decimal("-1", "Giá bán")


if __name__ == "__main__":
    unittest.main()
