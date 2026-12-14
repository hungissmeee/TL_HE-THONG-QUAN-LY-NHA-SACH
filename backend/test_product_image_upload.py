import unittest

from backend.app import create_app
from backend.routes.products import (
    ProductWrite,
    _local_product_asset_filename,
    _product_image_extension,
    _product_payload,
)


class ProductImageValidationTests(unittest.TestCase):
    def test_accepts_only_local_product_asset_paths(self):
        self.assertEqual(
            _local_product_asset_filename("/assets/products/SP001.webp"),
            "SP001.webp",
        )
        self.assertEqual(
            _local_product_asset_filename("/assets/products/book-cover.final.JPG"),
            "book-cover.final.JPG",
        )

    def test_rejects_external_and_unsafe_asset_paths(self):
        invalid_paths = (
            "https://example.com/SP001.webp",
            "//example.com/SP001.webp",
            "/assets/products/../secret.webp",
            "/assets/banners/home.webp",
            "/api/v1/products/images/0123456789abcdef0123456789abcdef.webp",
            "/assets/products/cover.svg",
            "/assets/products/cover.webp?download=1",
        )
        for path in invalid_paths:
            with self.subTest(path=path):
                self.assertIsNone(_local_product_asset_filename(path))

    def test_accepts_jpeg_png_and_webp_signatures(self):
        self.assertEqual(
            _product_image_extension(b"\xff\xd8\xff" + b"jpeg-data"),
            (".jpg", "image/jpeg"),
        )
        self.assertEqual(
            _product_image_extension(b"\x89PNG\r\n\x1a\n" + b"png-data"),
            (".png", "image/png"),
        )
        self.assertEqual(
            _product_image_extension(b"RIFF\x00\x00\x00\x00WEBP" + b"webp-data"),
            (".webp", "image/webp"),
        )

    def test_rejects_file_without_supported_image_signature(self):
        self.assertIsNone(_product_image_extension(b"not-an-image"))

    def test_omitted_online_metadata_is_not_written_as_empty_defaults(self):
        product = ProductWrite(
            tensp="Sách kiểm thử",
            dvt="quyển",
            giaban="25000",
            product_type="book",
            manxb="NXB001",
        )
        payload = _product_payload(product)
        self.assertNotIn("short_description", payload)
        self.assertNotIn("description", payload)
        self.assertNotIn("slug", payload)
        self.assertNotIn("show_online", payload)

    def test_explicit_online_metadata_is_included(self):
        product = ProductWrite(
            tensp="Sách kiểm thử",
            dvt="quyển",
            giaban="25000",
            product_type="book",
            manxb="NXB001",
            short_description="",
            description="Nội dung",
            slug="sach-kiem-thu",
            show_online=False,
        )
        payload = _product_payload(product)
        self.assertIn("short_description", payload)
        self.assertEqual(payload["short_description"], "")
        self.assertEqual(payload["description"], "Nội dung")
        self.assertEqual(payload["slug"], "sach-kiem-thu")
        self.assertIs(payload["show_online"], False)

    def test_product_write_accepts_online_catalog_metadata(self):
        product = ProductWrite(
            tensp="Sách kiểm thử",
            dvt="quyển",
            giaban="25000",
            product_type="book",
            manxb="NXB001",
            short_description="Mô tả ngắn",
            description="Mô tả chi tiết",
            slug="sach-kiem-thu",
            show_online=True,
        )
        self.assertEqual(product.short_description, "Mô tả ngắn")
        self.assertEqual(product.slug, "sach-kiem-thu")
        self.assertTrue(product.show_online)


if __name__ == "__main__":
    unittest.main()
