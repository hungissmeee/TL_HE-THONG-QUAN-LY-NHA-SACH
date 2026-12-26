"""Static checks for Caddy HTTPS Shop and public HTTPS Admin deployment."""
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

    def test_caddy_serves_shop_and_admin_over_the_same_https_host(self):
        caddy = (ROOT / "Caddyfile").read_text(encoding="utf-8")
        self.assertIn("admin off", caddy)
        self.assertIn("hungissmeee.ddns.net", caddy)
        self.assertIn("redir /admin /admin/ 308", caddy)
        self.assertIn("@api path /api/*", caddy)
        self.assertIn("reverse_proxy 127.0.0.1:8000", caddy)
        self.assertIn("handle_path /admin/*", caddy)
        self.assertIn("reverse_proxy 127.0.0.1:12345", caddy)
        self.assertIn("root * ./web/dist-shop", caddy)
        self.assertIn("try_files {path} /storefront.html", caddy)
        self.assertIn('X-Frame-Options "DENY"', caddy)

    def test_start_script_builds_admin_and_shop_and_starts_loopback_admin_server(self):
        script = (ROOT / "start.ps1").read_text(encoding="utf-8")
        for launcher in ("start.ps1", "start-with-caddy.ps1"):
            with self.subTest(launcher=launcher):
                commands = (ROOT / launcher).read_text(encoding="utf-8")
                self.assertIn("npm run build\n", commands)
                self.assertIn("if (-not $NoWatch)", commands)
                self.assertLess(commands.index("Get-NetTCPConnection"), commands.index("npm run build"))
                self.assertLess(commands.index("npm run build"), commands.index("npm run watch:public"))
                self.assertNotIn("npm run dev", commands)
        self.assertIn("serve_admin.py", script)
        self.assertIn("https://hungissmeee.ddns.net/admin/", script)
        self.assertIn("Get-NetTCPConnection -State Listen", script)
        self.assertNotIn("npm run dev:admin", script)
        self.assertIn("$RequiredPorts = @(8000, 12345)", script)
        self.assertEqual(script.count("Start-Process"), 3)
        self.assertNotIn("caddy", script.lower())

    def test_admin_static_server_binds_loopback_and_disables_directory_listing(self):
        server = (ROOT / "scripts" / "serve_admin.py").read_text(encoding="utf-8")
        self.assertIn('HOST = "127.0.0.1"', server)
        self.assertIn("PORT = 12345", server)
        self.assertIn("Directory listing is disabled", server)
        self.assertIn('self.path = "/index.html"', server)

    def test_admin_build_uses_the_public_path_prefix_only_for_production(self):
        vite = (ROOT / "web" / "vite.config.ts").read_text(encoding="utf-8")
        self.assertIn('base: command === "build" ? "/admin/" : "/"', vite)

    def test_deployment_document_publishes_admin_only_through_caddy_tls(self):
        guide = (ROOT / "docs" / "WEB_PUBLIC_DEPLOYMENT.md").read_text(encoding="utf-8")
        self.assertIn("https://hungissmeee.ddns.net/admin/", guide)
        self.assertIn("127.0.0.1:12345", guide)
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
