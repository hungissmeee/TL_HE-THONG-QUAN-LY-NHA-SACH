"""Unit tests for san pham va danh muc functionality and permissions."""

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


class DatabasePermissionScriptTests(unittest.TestCase):
    """Đảm bảo script database mới đồng bộ quyền cập nhật mã vạch."""

    def test_fresh_setup_grants_barcode_update_and_enforces_uniqueness(self):
        from pathlib import Path

        script_path = Path(__file__).resolve().parents[1] / "database" / "script.sql"
        script = script_path.read_text(encoding="utf-8-sig")

        self.assertRegex(
            script,
            r"GRANT UPDATE ON dbo\.SAN_PHAM \([^;]*\bBARCODE\b[^;]*\) TO rl_QuanLy;",
        )
        self.assertRegex(
            script,
            r"GRANT UPDATE ON dbo\.SAN_PHAM \([^;]*\bBARCODE\b[^;]*\) TO rl_NhanVienKho;",
        )
        self.assertIn("CREATE UNIQUE INDEX UX_SAN_PHAM_BARCODE", script)
        self.assertIn("WHERE BARCODE IS NOT NULL AND BARCODE <> ''", script)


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

class ProductCatalogRolePermissionTests(unittest.TestCase):
    """Sản phẩm và danh mục chỉ hiển thị theo các vai trò được cấp quyền."""

    def test_product_and_catalog_pages_follow_role_matrix(self):
        access = MainWindow.ROLE_PAGE_ACCESS
        catalog_pages = ("authors", "genres", "publishers", "brands")

        for role in ("Quản lý", "Thu ngân", "Nhân viên kho", "Kế toán"):
            with self.subTest(role=role):
                self.assertIn("products", access[role])

        for role in ("Quản lý", "Nhân viên kho"):
            for page in catalog_pages:
                with self.subTest(role=role, page=page):
                    self.assertIn(page, access[role])

        for role in ("Thu ngân", "Kế toán"):
            for page in catalog_pages:
                with self.subTest(role=role, page=page):
                    self.assertNotIn(page, access[role])
