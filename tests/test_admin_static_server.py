"""Tests for the loopback-only static Admin server."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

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
        (assets / "app.js").write_text("console.log('admin');", encoding="utf-8")
        handler = partial(AdminStaticHandler, directory=str(self.root))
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
        with urlopen(self.base_url + "/assets/app.js", timeout=3) as response:
            self.assertEqual(response.read().decode("utf-8"), "console.log('admin');")
            self.assertEqual(
                response.headers.get("Cache-Control"),
                "public, max-age=31536000, immutable",
            )

    def test_directory_listing_is_disabled(self):
        with self.assertRaises(HTTPError) as captured:
            urlopen(self.base_url + "/assets/", timeout=3)
        self.assertEqual(captured.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
