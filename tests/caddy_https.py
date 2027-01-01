"""Local HTTPS rehearsal. Build both sites first, then run python -m unittest tests.caddy_https."""
import ipaddress
import logging
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

import httpx
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from backend.app import create_app
from backend.online_security import StoreSessionStore
from backend.vnpay import sign

from tests.sqlserver_integration import ROOT, payment_environment
from tests.test_ghn import ghn_settings

HOST = "127.0.0.1"
STORE = "/api/v1/storefront"


def local_certificate(directory):
    """Trust only this short-lived certificate in the test client, never in the OS."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, HOST)])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(HOST))]), False)
            .sign(key, hashes.SHA256()))
    (directory / "key.pem").write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (directory / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return ssl.create_default_context(cafile=str(directory / "cert.pem"))


class CaddyHttpsTests(unittest.TestCase):
    def test_local_shop_admin_and_callbacks(self):
        caddy = shutil.which("caddy")
        self.assertIsNotNone(caddy, "Add Caddy to PATH before running the HTTPS rehearsal")
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        context = local_certificate(folder)
        env = {**ghn_settings(), **payment_environment(), "BOOKSTORE_LOG_DIR": str(folder),
               "BOOKSTORE_SESSION_ENCRYPTION_KEY": ""}
        self.enterContext(patch.dict(os.environ, env))
        app = create_app()

        @app.middleware("http")
        async def record_client_ip(request, call_next):
            response = await call_next(request)
            response.headers["X-Test-Client-IP"] = request.client.host
            return response

        # Release the test log before TemporaryDirectory cleans up on Windows.
        logger = logging.getLogger("bookstore")
        for handler in logger.handlers:
            if Path(getattr(handler, "baseFilename", "")).parent == folder:
                self.addCleanup(handler.close)
                self.addCleanup(logger.removeHandler, handler)
        app.state.store_sessions = StoreSessionStore()
        db = Mock()
        db.cursor.return_value.fetchone.return_value = None
        app.state.online_db_factory = lambda: db
        api = self.enterContext(socket.socket())
        api.bind((HOST, 0))
        server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False,
                                              proxy_headers=True, forwarded_allow_ips=HOST))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [api]}, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(setattr, server, "should_exit", True)
        with socket.socket() as reservation:
            reservation.bind((HOST, 0))
            port = reservation.getsockname()[1]
        url = f"https://{HOST}:{port}"
        images = folder / "web/public/assets/products"
        images.mkdir(parents=True)
        config = (ROOT / "Caddyfile").read_text(encoding="utf-8")
        self.assertEqual(config.count("hungissmeee.ddns.net {"), 1)
        config = (config.replace("admin off", "admin off\n    auto_https disable_redirects")
                  .replace("hungissmeee.ddns.net {", url + " {\n    bind 127.0.0.1\n    tls cert.pem key.pem")
                  .replace("127.0.0.1:8000", f"{HOST}:{api.getsockname()[1]}")
                  .replace("{$BOOKHUB_RELEASE:./web}", (ROOT / "web").as_posix())
                  .split("qhung.ddns.net {")[0])
        (folder / "Caddyfile").write_text(config, encoding="utf-8")
        log = self.enterContext((folder / "proxy.log").open("wb"))
        proxy = subprocess.Popen([caddy, "run", "--config", "Caddyfile"], cwd=folder, stdout=log, stderr=log,
                                 env={**os.environ, "XDG_DATA_HOME": str(folder), "XDG_CONFIG_HOME": str(folder)})
        self.addCleanup(proxy.wait, 10)
        self.addCleanup(proxy.terminate)
        # A separate loopback source distinguishes the client address from the proxy.
        transport = httpx.HTTPTransport(verify=context, local_address="127.0.0.2", trust_env=False)
        client = self.enterContext(httpx.Client(base_url=url, transport=transport, timeout=4))
        for _ in range(100):
            if proxy.poll() is not None:
                self.fail((folder / "proxy.log").read_text(encoding="utf-8")[-1200:])
            try:
                if server.started and client.get("/").status_code == 200:
                    break
            except httpx.ConnectError:
                pass
            time.sleep(0.1)
        else:
            self.fail("Caddy or Uvicorn failed to start")
        for path, fallback, prefix in [("/", "/account", "/assets/"), ("/admin/", "/admin/orders", "/admin/assets/")]:
            page = client.get(path)
            self.assertEqual(page.status_code, 200)
            self.assertEqual(page.headers["strict-transport-security"], "max-age=31536000")
            camera = "(self)" if path == "/admin/" else "()"
            self.assertEqual(page.headers["permissions-policy"], f"camera={camera}, microphone=(), geolocation=()")
            self.assertEqual(page.content, client.get(fallback).content)
            script = re.search(r'src="([^"]+\.js)"', page.text).group(1)
            self.assertTrue(script.startswith(prefix))
            self.assertEqual(page.headers["x-content-type-options"], "nosniff")
            self.assertEqual(page.headers["x-frame-options"], "DENY")
            self.assertEqual(page.headers["referrer-policy"], "strict-origin-when-cross-origin")
            self.assertEqual(client.head(fallback).headers["cache-control"], "no-store")
            asset = client.get(script, headers={"Accept-Encoding": "identity"})
            self.assertIn("javascript", asset.headers["content-type"])
            self.assertIn("immutable", asset.headers["cache-control"])
            meta = client.head(script, headers={"Accept-Encoding": "identity"})
            self.assertEqual(meta.content, b"")
            self.assertEqual(int(meta.headers["content-length"]), len(asset.content))
            self.assertEqual(meta.headers["etag"], asset.headers["etag"])
            check = client.get(script, headers={"If-None-Match": asset.headers["etag"], "Accept-Encoding": "identity"})
            self.assertEqual(check.status_code, 304)
            compressed = client.get(script, headers={"Accept-Encoding": "gzip"})
            self.assertEqual(compressed.headers["content-encoding"], "gzip")
            self.assertEqual(compressed.content, asset.content)
        image = images / "SP502.webp"
        for prefix in ("/", "/admin/"):
            for asset in ("assets/missing-A1B2C3D4.js", "missing.css", "assets/products/missing.jpg"):
                missing = client.get(prefix + asset)
                self.assertEqual(missing.status_code, 404)
                self.assertNotIn("text/html", missing.headers.get("content-type", ""))
                self.assertNotIn("immutable", missing.headers.get("cache-control", ""))
            self.assertEqual(client.get(prefix).headers["cache-control"], "no-store")
        self.assertEqual(client.get("/api").status_code, 404)
        path = "/assets/products/SP502.webp"
        self.assertEqual(client.get(path).status_code, 404)
        validators = {}
        for content in (b"first", b"other"):
            image.write_bytes(content)
            result = client.get(path, headers=validators)
            validators = {"If-None-Match": result.headers["etag"], "If-Modified-Since": result.headers["last-modified"]}
            self.assertEqual(client.get("/admin" + path, headers=validators).content, content)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.headers["content-type"], "image/webp")
            self.assertEqual(result.headers["cache-control"], "no-store")
            self.assertEqual(result.content, content)
        image.unlink()
        self.assertEqual(client.get(path + "?v=2").status_code, 404)
        (images / "README.md").write_text("private")
        self.assertEqual(client.get("/assets/products/README.md").status_code, 404)
        redirect = client.get("/admin")
        self.assertEqual((redirect.status_code, redirect.headers["location"]), (308, "/admin/"))
        self.assertEqual(client.get("/api/v1/health/live").json()["status"], "ok")
        session = client.get(STORE + "/session")
        self.assertEqual(session.status_code, 200)
        self.assertTrue(any("bookstore_store_session=" in cookie and "HttpOnly" in cookie
                            for cookie in session.headers.get_list("set-cookie")))
        self.assertTrue(all(cookie.secure for cookie in client.cookies.jar))
        headers = {"X-CSRF-Token": session.json()["csrf_token"]}
        stores = app.state.store_sessions
        for _ in range(6):
            lookup = client.post(STORE + "/orders/lookup", headers=headers,
                                 json={"order_code": "CI-HTTPS", "receiver_phone": "0912345709"})
            self.assertEqual(lookup.status_code, 404)
            self.assertEqual(lookup.headers["X-Test-Client-IP"], "127.0.0.2")
            self.assertNotIn("retry-after", lookup.headers)

        # A small SSE frame must arrive immediately through the HTTPS compression proxy.
        token, csrf, _ = stores.create("KH-HTTPS")
        with httpx.Client(base_url=url, verify=context, trust_env=False, timeout=3,
                          cookies={"bookstore_store_session": token, "bookstore_store_csrf": csrf}) as chat:
            with chat.stream("GET", STORE + "/chat/events") as events:
                self.assertEqual(events.status_code, 200)
                self.assertTrue(events.headers["content-type"].startswith("text/event-stream"))
                lines = events.iter_lines()
                self.assertEqual([next(lines), next(lines), next(lines)], ["retry: 1500", "data: sync", ""])
                db.cursor.return_value.fetchone.return_value = ("sent", 1, "KH-HTTPS")
                sent = chat.post(STORE + "/chat/messages", headers={"X-CSRF-Token": csrf},
                                 json={"text": "Tin thử riêng tư", "client_id": "b" * 32})
                self.assertEqual(sent.status_code, 200)
                self.assertEqual(next(lines), "data: sync")
                db.cursor.return_value.fetchone.return_value = None

        callback = STORE + "/shipping/ghn/webhook"
        payload = {"ShopID": 12345, "OrderCode": "CI-HTTPS"}
        self.assertEqual(client.post(callback, json=payload).status_code, 403)
        secret = env["BOOKSTORE_GHN_WEBHOOK_SECRET"]
        event = client.post(callback, json=payload, headers={"X-BookHub-GHN": secret})
        self.assertEqual(event.json(), {"updated": False})
        ipn = STORE + "/payments/vnpay/ipn"
        params = {"vnp_TmnCode": env["BOOKSTORE_VNPAY_TMN_CODE"], "vnp_Amount": "100", "vnp_TxnRef": "123"}
        self.assertEqual(client.get(ipn, params=params).json()["RspCode"], "97")
        params["vnp_SecureHash"] = sign(params, env["BOOKSTORE_VNPAY_HASH_SECRET"])
        db.cursor.return_value.fetchone.side_effect = [(0,), None]
        self.assertEqual(client.get(ipn, params=params).json()["RspCode"], "01")
        returned = client.get(STORE + "/payments/vnpay/return", params={
            "vnp_TxnRef": "private-ref", "vnp_ResponseCode": "private-code", "vnp_TransactionStatus": "private-status"
        })
        self.assertEqual(returned.status_code, 302)
        # A proxy error must not dump the signed query, session cookies or custom headers.
        server.should_exit = True
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(client.get(ipn, params=params, headers={"X-BookHub-GHN": secret}).status_code, 502)
        logs = "".join(path.read_text(encoding="utf-8") for path in folder.glob("*.log"))
        self.assertIn("/payments/vnpay/ipn", logs)
        for value in ("private-ref", "private-code", "private-status", secret, params["vnp_SecureHash"], headers["X-CSRF-Token"],
                      client.cookies["bookstore_store_session"], "0912345709"):
            self.assertFalse(value in logs, "Private test data appeared in operational logs")
