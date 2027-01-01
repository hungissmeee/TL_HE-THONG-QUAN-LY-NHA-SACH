"""Loopback-only production static server for the built Admin frontend."""
from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ADMIN_DIST = Path(os.environ.get("BOOKHUB_RELEASE", PROJECT_ROOT / "web")) / "dist-admin"
PRODUCT_IMAGES = PROJECT_ROOT / "web" / "public" / "assets" / "products"
IMAGE_PREFIX = "/assets/products/"
HOST = "127.0.0.1"
PORT = 12345


class AdminStaticHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".webp": "image/webp"}

    def __init__(self, *args, directory: str | None = None, images: Path = PRODUCT_IMAGES, **kwargs):
        self.static_root = Path(directory or ADMIN_DIST).resolve()
        self.images = images.resolve()
        super().__init__(*args, directory=str(self.static_root), **kwargs)

    def _product_image(self, filename: str):
        # Do not let a missing image fall through to an old build or index.html.
        if not re.fullmatch(r"placeholder\.svg|[a-z0-9][a-z0-9._-]*\.(?:jpe?g|png|webp)",
                            filename, re.IGNORECASE | re.ASCII):
            self.send_error(404)
            return None
        path = self.images / filename
        if not path.is_file() or path.is_symlink():
            self.send_error(404)
            return None
        try:
            stream = path.open("rb")
        except OSError:
            self.send_error(404)
            return None
        try:
            self.send_response(200)
            self.send_header("Content-Type", self.guess_type(str(path)))
            self.send_header("Content-Length", str(os.fstat(stream.fileno()).st_size))
            self.end_headers()
            return stream
        except Exception:
            stream.close()
            raise

    def send_head(self):
        request_path = unquote(urlsplit(self.path).path)
        if request_path.startswith(IMAGE_PREFIX):
            return self._product_image(request_path[len(IMAGE_PREFIX):])
        candidate = Path(self.translate_path(request_path)).resolve()
        try:
            candidate.relative_to(self.static_root)
        except ValueError:
            self.send_error(404, "Not found")
            return None

        if candidate.is_dir():
            if request_path in {"", "/"}:
                self.path = "/index.html"
            else:
                self.send_error(404, "Directory listing is disabled")
                return None
        elif not candidate.is_file():
            if request_path.startswith("/assets/") or Path(request_path).suffix:
                self.send_error(404, "Admin build entry was not found")
                return None
            self.path = "/index.html"
        return super().send_head()

    def list_directory(self, path):
        self.send_error(404, "Directory listing is disabled")
        return None

    def end_headers(self):
        request_path = unquote(urlsplit(self.path).path)
        if re.fullmatch(r"/assets/[^/]+-[A-Za-z0-9_-]{8,}\.(?:js|css|woff2?|svg|webp|png)", request_path) and Path(self.translate_path(request_path)).is_file():
            self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        else:
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        super().end_headers()

    def log_message(self, format_string, *args):
        # Avoid default request-line logging, which can include query strings.
        return


def create_server(host: str = HOST, port: int = PORT, directory: Path = ADMIN_DIST):
    static_root = Path(directory).resolve()
    if not (static_root / "index.html").is_file():
        raise FileNotFoundError(
            f"Khong tim thay {static_root / 'index.html'}. Hay chay npm run build:admin truoc."
        )
    handler = partial(AdminStaticHandler, directory=str(static_root))
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server


def main() -> None:
    server = create_server()
    print(f"BookHub Admin production server dang nghe tai http://{HOST}:{PORT}")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("Dang dung Admin static server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
