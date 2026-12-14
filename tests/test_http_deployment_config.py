"""Static checks for the public HTTP Shop and LAN-only Admin deployment."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HttpDeploymentConfigTests(unittest.TestCase):
    def test_environment_uses_http_shop_and_loopback_api(self):
        env = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("BOOKSTORE_SHOP_SERVER_HOST=0.0.0.0", env)
        self.assertIn("BOOKSTORE_SHOP_SERVER_PORT=80", env)
        self.assertIn("BOOKSTORE_API_HOST=127.0.0.1", env)
        self.assertIn("BOOKSTORE_API_PROXY_HEADERS=true", env)
        self.assertIn("BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1", env)
        self.assertIn("BOOKSTORE_STOREFRONT_URL=http://qhung.ddns.net", env)
        self.assertIn(
            "BOOKSTORE_VNPAY_RETURN_URL=http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return",
            env,
        )
        self.assertIn(
            "BOOKSTORE_VNPAY_IPN_URL=https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn",
            env,
        )

    def test_shop_http_server_proxies_api_and_uses_spa_fallback(self):
        server = (ROOT / "web" / "shop-server.mjs").read_text(encoding="utf-8")
        self.assertIn('path.resolve(WEB_ROOT, "dist-shop")', server)
        self.assertIn('pathname.startsWith("/api/")', server)
        self.assertIn('path.join(DIST_ROOT, "storefront.html")', server)
        self.assertIn('"x-forwarded-proto": "http"', server)
        self.assertIn("API_TARGET.hostname", server)
        self.assertIn("BOOKSTORE_SHOP_SERVER_PORT", server)
        self.assertNotIn("Caddy", server)

    def test_start_script_builds_and_starts_shop_http_without_caddy(self):
        script = (ROOT / "start.ps1").read_text(encoding="utf-8")
        self.assertIn("npm run build:shop", script)
        self.assertIn("shop-server.mjs", script)
        self.assertIn('$env:BOOKSTORE_SHOP_SERVER_PORT = "80"', script)
        self.assertIn("http://qhung.ddns.net (HTTP port 80)", script)
        self.assertIn("npm run dev:admin", script)
        self.assertIn("http://localhost:12345 (BOOKSTORE_VITE_PORT)", script)
        self.assertNotIn("caddy.exe", script.lower())
        self.assertNotIn("$CaddyCommand", script)

    def test_deployment_document_keeps_admin_private_and_forwards_http_only(self):
        guide = (ROOT / "docs" / "WEB_PUBLIC_DEPLOYMENT.md").read_text(encoding="utf-8")
        self.assertIn("http://qhung.ddns.net", guide)
        self.assertIn("localsubnet", guide.lower())
        self.assertIn("admin", guide.lower())
        self.assertIn("port 80", guide.lower())
        self.assertIn("Không forward 12345", guide)
        self.assertIn("HSTS", guide)

    def test_vnpay_return_http_and_ipn_requires_https(self):
        guide = (ROOT / "docs" / "VNPAY_SANDBOX_SETUP.md").read_text(encoding="utf-8")
        self.assertIn(
            "http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return",
            guide,
        )
        self.assertIn(
            "https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn",
            guide,
        )
        self.assertIn("HMAC-SHA512", guide)
        self.assertIn("Return URL", guide)
        self.assertIn("IPN URL", guide)
        self.assertIn("HTTPS", guide)


if __name__ == "__main__":
    unittest.main()
