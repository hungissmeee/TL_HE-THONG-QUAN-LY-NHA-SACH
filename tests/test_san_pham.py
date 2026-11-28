"""Unit tests for san pham."""

import unittest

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

    def test_product_list_columns_do_not_include_type_specific_fields(self):
        from ui.san_pham.danh_sach import PRODUCT_TABLE_HEADERS

        self.assertEqual(len(PRODUCT_TABLE_HEADERS), 9)
        self.assertNotIn("ISBN", PRODUCT_TABLE_HEADERS)
        self.assertIn("Mã vạch", PRODUCT_TABLE_HEADERS)
        self.assertIn("Loại sản phẩm", PRODUCT_TABLE_HEADERS)

    def test_isbn_remains_searchable_and_visible_in_book_details(self):
        import inspect
        from core.san_pham.repository import SanPhamRepository
        from ui.san_pham.chi_tiet import ProductDetailDialog

        repository_source = inspect.getsource(SanPhamRepository.list_products)
        detail_source = inspect.getsource(ProductDetailDialog.setup_ui)

        # ISBN is part of the search predicate, not the product-list SELECT.
        list_query = repository_source.split('query = """', 1)[1].split(
            '"""', 1
        )[0]
        self.assertIn("S2.ISBN LIKE ?", repository_source)
        self.assertNotIn("S.ISBN", list_query)

        # The detail service result still supplies ISBN to the visible field.
        self.assertIn("detail.get('isbn')", detail_source)
        self.assertIn("'ISBN:'", detail_source)


class ProductTableWidgetTests(unittest.TestCase):
    """Các bảng sản phẩm của hóa đơn, phiếu nhập và đổi trả dùng chung cấu hình."""

    def test_product_table_keeps_insertion_order_and_native_headers(self):
        from PySide6.QtWidgets import QHeaderView
        from ui.product_table import ProductTableWidget

        table = ProductTableWidget(
            ["Mã SP", "Tên sản phẩm", "Số lượng"],
            stretch_column=1,
        )

        self.assertFalse(table.isSortingEnabled())
        self.assertFalse(table.horizontalHeader().sectionsClickable())
        self.assertFalse(table.horizontalHeader().isSortIndicatorShown())
        self.assertEqual(
            table.horizontalHeader().minimumSectionSize(),
            DEFAULT_MIN_SECTION_SIZE,
        )

        codes = ["SP003", "SP001", "SP002"]
        for code in codes:
            row = table.insert_product_row()
            table.setItem(row, 0, SortableTableWidgetItem(code))

        self.assertEqual(
            [table.item(row, 0).text() for row in range(table.rowCount())],
            codes,
        )
        self.assertEqual(table.rowHeight(0), ProductTableWidget.DEFAULT_ROW_HEIGHT)
        self.assertEqual(
            table.horizontalHeader().sectionResizeMode(1),
            QHeaderView.ResizeMode.Stretch,
        )
        table.close()

    def test_product_table_supports_workflow_specific_fixed_columns(self):
        from PySide6.QtWidgets import QHeaderView
        from ui.product_table import ProductTableWidget

        table = ProductTableWidget(
            ["Mã SP", "Tên sản phẩm", "Đã mua", "Số lượng"],
            stretch_column=1,
            fixed_column_widths={3: 100},
        )

        self.assertEqual(table.columnWidth(3), 100)
        self.assertEqual(
            table.horizontalHeader().sectionResizeMode(3),
            QHeaderView.ResizeMode.Fixed,
        )
        table.close()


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


if __name__ == "__main__":
    unittest.main()
