"""Tests for the loopback-only static Admin server."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from scripts.serve_admin import AdminStaticHandler


class AdminStaticServerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "index.html").write_text(
            '<!doctype html><title>BookHub Admin</title>', encoding="utf-8"
        )
        assets = self.root / "assets"
        assets.mkdir()
        (assets / "app-A1B2C3D4.js").write_text("console.log('admin');", encoding="utf-8")
        self.images = self.root / "live"
        self.images.mkdir()
        handler = partial(AdminStaticHandler, directory=str(self.root), images=self.images)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp_dir.cleanup()

    def test_root_and_unknown_routes_return_admin_entry(self):
        for route in ("/", "/unknown/module"):
            with self.subTest(route=route):
                with urlopen(self.base_url + route, timeout=3) as response:
                    body = response.read().decode("utf-8")
                    self.assertEqual(response.status, 200)
                    self.assertIn("BookHub Admin", body)
                    self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_asset_is_served_with_immutable_cache_header(self):
        with urlopen(self.base_url + "/assets/app-A1B2C3D4.js", timeout=3) as response:
            self.assertEqual(response.read().decode("utf-8"), "console.log('admin');")
            self.assertEqual(
                response.headers.get("Cache-Control"),
                "public, max-age=31536000, immutable",
            )

    def test_directory_listing_is_disabled(self):
        with self.assertRaises(HTTPError) as captured:
            urlopen(self.base_url + "/assets/", timeout=3)
        self.assertEqual(captured.exception.code, 404)

    def test_live_images_ignore_built_copies_and_old_cache_validators(self):
        built = self.root / "assets/products"
        built.mkdir()
        (built / "SP502.webp").write_bytes(b"old build")
        image = self.images / "SP502.webp"
        url = self.base_url + "/assets/products/SP502.webp?v=test"
        for content in (None, b"first", b"other", None):
            if content is None:
                image.unlink(missing_ok=True)
                with self.assertRaises(HTTPError) as error:
                    urlopen(url, timeout=3)
                self.assertEqual(error.exception.code, 404)
                self.assertEqual(error.exception.headers["Cache-Control"], "no-store")
                continue
            image.write_bytes(content)
            request = Request(url, headers={"If-Modified-Since": "Wed, 01 Jan 2031 00:00:00 GMT"})
            with urlopen(request, timeout=3) as response:
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual(response.headers["Content-Type"], "image/webp")
                self.assertEqual(response.read(), content)

    def test_only_supported_images_and_placeholder_are_served(self):
        for name in ("cover.JPEG", "SP502.png", "placeholder.svg"):
            (self.images / name).write_bytes(b"image")
            with urlopen(self.base_url + "/assets/products/" + name, timeout=3) as response:
                self.assertEqual(response.read(), b"image")
        (self.images / "README.md").write_text("private")
        (self.root / "outside.jpg").write_bytes(b"outside")
        for name in ("", "README.md", "../outside.jpg", "%2e%2e%2foutside.jpg", "file.svg"):
            with self.subTest(name=name), self.assertRaises(HTTPError) as error:
                urlopen(self.base_url + "/assets/products/" + name, timeout=3)
            self.assertEqual(error.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
