import unittest

from backend.app import create_app  # Initialize the app and register routers before importing one directly.
from fastapi import HTTPException

from backend.routes.products import (
    MAX_PRODUCT_IMAGES,
    ProductWrite,
    _insert_product_image,
    _local_product_asset_filename,
    _product_image_extension,
    _product_payload,
    _uploaded_product_image_filename,
    router as products_router,
)


class FakeImageCursor:
    def __init__(self, *, next_order=0, has_primary=0, image_count=0, image_id=101):
        self.aggregate = (next_order, has_primary, image_count)
        self.image_id = image_id
        self.statements = []
        self.result = None

    def execute(self, statement, *parameters):
        self.statements.append((statement, parameters))
        if "OUTPUT INSERTED.MAANH" in statement:
            self.result = (self.image_id,)
        else:
            self.result = self.aggregate
        return self

    def fetchone(self):
        return self.result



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

    def test_uploaded_image_path_accepts_only_generated_uuid_names(self):
        self.assertEqual(
            _uploaded_product_image_filename(
                "/api/v1/products/images/0123456789abcdef0123456789abcdef.webp"
            ),
            "0123456789abcdef0123456789abcdef.webp",
        )
        for path in (
            "/api/v1/products/images/../secret.webp",
            "/api/v1/products/images/not-a-uuid.webp",
            "/assets/products/SP001.webp",
            "https://example.com/0123456789abcdef0123456789abcdef.webp",
        ):
            with self.subTest(path=path):
                self.assertIsNone(_uploaded_product_image_filename(path))

    def test_first_product_image_becomes_primary(self):
        cursor = FakeImageCursor(next_order=0, has_primary=0, image_count=0)
        image_id, is_primary = _insert_product_image(
            cursor, "SP001", "/api/v1/products/images/0123456789abcdef0123456789abcdef.webp",
            "Ảnh bìa", False,
        )
        self.assertEqual(image_id, 101)
        self.assertTrue(is_primary)
        insert = next(statement for statement in cursor.statements if "OUTPUT INSERTED.MAANH" in statement[0])
        self.assertEqual(insert[1][-1], True)
        self.assertTrue(any("UPDATE dbo.ANH_SAN_PHAM" in statement[0] for statement in cursor.statements))

    def test_additional_image_does_not_replace_existing_primary(self):
        cursor = FakeImageCursor(next_order=1, has_primary=1, image_count=1)
        _, is_primary = _insert_product_image(
            cursor, "SP001", "/api/v1/products/images/1123456789abcdef0123456789abcdef.jpg",
            "Ảnh mặt sau", False,
        )
        self.assertFalse(is_primary)
        insert = next(statement for statement in cursor.statements if "OUTPUT INSERTED.MAANH" in statement[0])
        self.assertEqual(insert[1][-1], False)
        self.assertFalse(any("UPDATE dbo.ANH_SAN_PHAM" in statement[0] for statement in cursor.statements))

    def test_explicit_primary_switch_clears_the_previous_primary(self):
        cursor = FakeImageCursor(next_order=1, has_primary=1, image_count=1)
        _, is_primary = _insert_product_image(
            cursor, "SP001", "/api/v1/products/images/2123456789abcdef0123456789abcdef.png",
            "Ảnh bên trong", True,
        )
        self.assertTrue(is_primary)
        self.assertTrue(any("UPDATE dbo.ANH_SAN_PHAM" in statement[0] for statement in cursor.statements))
        insert = next(statement for statement in cursor.statements if "OUTPUT INSERTED.MAANH" in statement[0])
        self.assertEqual(insert[1][-1], True)

    def test_product_image_limit_is_enforced_before_insert(self):
        cursor = FakeImageCursor(next_order=MAX_PRODUCT_IMAGES, has_primary=1, image_count=MAX_PRODUCT_IMAGES)
        with self.assertRaises(HTTPException) as raised:
            _insert_product_image(
                cursor, "SP001", "/api/v1/products/images/3123456789abcdef0123456789abcdef.webp",
                "Ảnh vượt giới hạn", False,
            )
        self.assertEqual(raised.exception.status_code, 422)
        self.assertFalse(any("INSERT INTO dbo.ANH_SAN_PHAM" in statement[0] for statement in cursor.statements))

    def test_product_image_management_routes_are_registered(self):
        routes = {
            (route.path, method)
            for route in products_router.routes
            for method in (route.methods or set())
        }
        expected = (
            ("/api/v1/products/{product_code}/images", "GET"),
            ("/api/v1/products/{product_code}/images", "POST"),
            ("/api/v1/products/{product_code}/images/{image_id}/primary", "PATCH"),
            ("/api/v1/products/{product_code}/images/{image_id}", "DELETE"),
            ("/api/v1/products/{product_code}/images/primary", "PUT"),
        )
        for item in expected:
            with self.subTest(route=item):
                self.assertIn(item, routes)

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
