"""Static checks for Caddy HTTPS Shop and LAN-only Admin deployment."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HttpsDeploymentConfigTests(unittest.TestCase):
    def test_environment_uses_https_public_shop_and_secure_proxy_headers(self):
        env = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("BOOKSTORE_API_PROXY_HEADERS=true", env)
        self.assertIn("BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1", env)
        self.assertIn("BOOKSTORE_SHOP_VITE_HOST=127.0.0.1", env)
        self.assertIn("BOOKSTORE_SHOP_VITE_PORT=5173", env)
        self.assertIn("BOOKSTORE_WEB_ALLOWED_ORIGINS=https://hungissmeee.ddns.net", env)
        self.assertIn("BOOKSTORE_STOREFRONT_URL=https://hungissmeee.ddns.net", env)
        self.assertIn(
            "BOOKSTORE_VNPAY_PAYMENT_URL=https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html",
            env,
        )
        self.assertIn(
            "BOOKSTORE_VNPAY_RETURN_URL=https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/return",
            env,
        )
        self.assertIn(
            "BOOKSTORE_VNPAY_IPN_URL=https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn",
            env,
        )
        self.assertNotIn("BOOKSTORE_COOKIE_SECURE=", env)

    def test_caddy_serves_static_shop_and_proxies_api(self):
        caddy = (ROOT / "Caddyfile").read_text(encoding="utf-8")
        self.assertIn("hungissmeee.ddns.net", caddy)
        self.assertIn("@api path /api/*", caddy)
        self.assertIn("reverse_proxy 127.0.0.1:8000", caddy)
        self.assertIn("root * ./web/dist-shop", caddy)
        self.assertIn("try_files {path} /storefront.html", caddy)

    def test_start_script_builds_shop_and_starts_caddy(self):
        script = (ROOT / "start.ps1").read_text(encoding="utf-8")
        self.assertIn("npm run build:shop", script)
        self.assertIn("caddy.exe", script)
        self.assertIn("validate --config", script)
        self.assertIn(" run --config ", script)
        self.assertIn("BOOKSTORE_API_PROXY_HEADERS=true", script)
        self.assertIn("BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1", script)
        self.assertIn("hungissmeee.ddns.net", script)
        self.assertIn("sandbox.vnpaytest.vn", script)
        self.assertIn("ddns\\.net", script)

    def test_deployment_document_keeps_admin_private_and_forwards_only_web_ports(self):
        guide = (ROOT / "docs" / "WEB_PUBLIC_DEPLOYMENT.md").read_text(encoding="utf-8")
        self.assertIn("https://hungissmeee.ddns.net", guide)
        self.assertIn("localsubnet", guide.lower())
        self.assertIn("admin", guide.lower())
        self.assertIn("port 80", guide)
        self.assertIn("port 443", guide)
        self.assertIn("Không forward 12345", guide)

    def test_vnpay_return_and_ipn_both_use_https(self):
        guide = (ROOT / "docs" / "VNPAY_SANDBOX_SETUP.md").read_text(encoding="utf-8")
        self.assertIn(
            "https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/return",
            guide,
        )
        self.assertIn(
            "https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn",
            guide,
        )
        self.assertIn("HMAC-SHA512", guide)
        self.assertIn("Return URL", guide)
        self.assertIn("IPN URL", guide)


if __name__ == "__main__":
    unittest.main()
