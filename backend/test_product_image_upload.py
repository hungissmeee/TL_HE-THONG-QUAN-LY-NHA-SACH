import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import backend.app
from fastapi import HTTPException, Response
from fastapi.testclient import TestClient

from backend.routes import products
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


class ProductImageRevisionTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(products, "PRODUCT_IMAGE_DIRECTORY", self.directory))
        self.addCleanup(products._image_revision.cache_clear)

    def test_revision_tracks_new_overwritten_and_deleted_images_without_listing_them(self):
        path = self.directory / "SP502.webp"
        empty = products._image_revision(self.directory, 0)
        path.write_bytes(b"first")
        first = products._image_revision(self.directory, 1)
        self.assertNotEqual(first, empty)
        path.write_bytes(b"other")
        os.utime(path, (1234567890, 1234567890))
        self.assertEqual(products._image_revision(self.directory, 1), first)
        second = products._image_revision(self.directory, 2)
        self.assertNotEqual(second, first)
        with TestClient(backend.app.app) as client:
            response = client.get("/api/v1/products/images/revision")
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.json()["files"], second)
            self.assertNotIn(path.name, response.text)
        path.unlink()
        self.assertEqual(products._image_revision(self.directory, 3), empty)

    def test_uploaded_file_is_readable_and_published_without_restarting(self):
        app = backend.app.create_app()
        context = Mock(principal={"permissions": ["products"]})
        app.dependency_overrides[backend.app.get_authenticated_context] = lambda: context
        service = self.enterContext(patch.object(products, "_service")).return_value
        service.get_permissions.return_value = {"can_edit": True}
        service.get_product_detail.return_value = {"tensp": "Komi"}
        db = context.db.get_connection.return_value
        cursor = db.cursor.return_value
        cursor.fetchone.side_effect = [(0, 0, 0), (101,)]
        data = b"RIFF\x00\x00\x00\x00WEBPsample"
        with TestClient(app) as client:
            initial = client.get("/api/v1/products/images/revision").json()
            result = client.post("/api/v1/products/SP502/images", files={
                "file": ("SP502.webp", data, "image/webp"),
            })
            self.assertEqual(result.status_code, 201)
            db.commit.assert_called_once()
            self.assertTrue(result.json()["is_primary"])
            url = result.json()["image_url"]
            self.assertEqual(client.get(url).content, data)
            self.assertNotEqual(client.get("/api/v1/products/images/revision").json()["catalog"],
                                initial["catalog"])
            cursor.fetchone.side_effect = [(url, True), None, (0,)]
            self.assertEqual(client.delete("/api/v1/products/SP502/images/101").status_code, 200)
            self.assertEqual(client.get(url).status_code, 404)

    def test_primary_switch_signals_other_tabs_after_commit_only(self):
        os.utime(self.directory, (1234567890, 1234567890))
        before = products.product_image_revision(Response())
        db = Mock()
        self.enterContext(patch.object(products, "require_page"))
        self.enterContext(patch.object(products, "_service"))
        self.enterContext(patch.object(products.SanPhamRepository, "_connection", return_value=db))
        db.cursor.return_value.fetchone.return_value = (False,)
        db.commit.side_effect = RuntimeError("commit failed")
        with self.assertLogs(products.logger, level="ERROR"), self.assertRaises(HTTPException):
            products.make_product_image_primary("SP502", 1, Mock())
        self.assertEqual(products.product_image_revision(Response()), before)
        db.commit.side_effect = None
        products.make_product_image_primary("SP502", 1, Mock())
        after = products.product_image_revision(Response())
        self.assertEqual(before["files"], after["files"])
        self.assertNotEqual(before["catalog"], after["catalog"])


    def test_single_scan_on_concurrent_cold_requests(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        barrier = Barrier(16)
        def read(_):
            barrier.wait()
            return products.product_image_revision(Response())
        products._image_revision.cache_clear()
        with patch.object(products.time, "monotonic", return_value=2), ThreadPoolExecutor(16) as pool:
            snapshots = list(pool.map(read, range(16)))
        self.assertEqual(snapshots, [snapshots[0]] * 16)
        self.assertEqual(products._image_revision.cache_info().misses, 1)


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
            description="Nội dung",
            show_online=False,
        )
        payload = _product_payload(product)
        self.assertEqual(payload["description"], "Nội dung")
        self.assertNotIn("slug", payload)
        self.assertIs(payload["show_online"], False)

    def test_product_write_accepts_online_catalog_metadata(self):
        product = ProductWrite(
            tensp="Sách kiểm thử",
            dvt="quyển",
            giaban="25000",
            product_type="book",
            manxb="NXB001",
            description="Mô tả chi tiết",
            show_online=True,
        )
        self.assertNotIn("short_description", ProductWrite.model_fields)
        self.assertNotIn("slug", ProductWrite.model_fields)
        self.assertTrue(product.show_online)


if __name__ == "__main__":
    unittest.main()
