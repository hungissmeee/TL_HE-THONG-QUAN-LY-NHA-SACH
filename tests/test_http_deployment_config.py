"""Static checks for HTTP Shop/Admin and split VNPay Return/IPN requirements."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HttpDeploymentConfigTests(unittest.TestCase):
    def test_environment_uses_http_for_bookhub_and_https_for_payment_gateway(self):
        env = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertNotIn("BOOKSTORE_DOMAIN=", env)
        self.assertIn("BOOKSTORE_WEB_ALLOWED_ORIGINS=http://qhung.ddns.net", env)
        self.assertIn("BOOKSTORE_STOREFRONT_URL=http://qhung.ddns.net", env)
        self.assertIn(
            "BOOKSTORE_VNPAY_RETURN_URL=http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return",
            env,
        )
        self.assertIn(
            "BOOKSTORE_VNPAY_IPN_URL=https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn",
            env,
        )
        self.assertIn(
            "BOOKSTORE_VNPAY_PAYMENT_URL=https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
            env,
        )
        self.assertIn("BOOKSTORE_COOKIE_SECURE=false", env)
        self.assertIn("BOOKSTORE_API_PROXY_HEADERS=false", env)

    def test_start_script_migrates_previous_https_proxy_settings_to_http(self):
        script = (ROOT / "start.ps1").read_text(encoding="utf-8")
        self.assertIn("BOOKSTORE_DOMAIN", script)
        self.assertIn("BOOKSTORE_API_PROXY_HEADERS=false", script)
        self.assertIn("BOOKSTORE_COOKIE_SECURE=false", script)
        self.assertIn("BOOKSTORE_(WEB_ALLOWED_ORIGINS|STOREFRONT_URL)", script)
        self.assertNotIn("VNPAY_RETURN_URL", script)
        self.assertNotIn("VNPAY_IPN_URL", script)
        self.assertIn("$Line.Replace('https://', 'http://')", script)

    def test_deployment_document_uses_only_http_listeners(self):
        guide = (ROOT / "docs" / "WEB_PUBLIC_DEPLOYMENT.md").read_text(encoding="utf-8")
        self.assertIn("http://qhung.ddns.net", guide)
        self.assertIn("0.0.0.0:80", guide)
        self.assertIn("0.0.0.0:12345", guide)
        self.assertIn("127.0.0.1:8000", guide)
        self.assertIn("RemoteAddress LocalSubnet", guide)
        self.assertIn("không forward", guide.lower())
        self.assertNotIn("Caddyfile", guide)
        self.assertNotIn("start-caddy.ps1", guide)

    def test_legacy_caddy_files_are_removed(self):
        removed_paths = (
            "deploy/Caddyfile",
            "deploy/start-caddy.ps1",
            "deploy/manage-caddy-task.ps1",
            "tests/test_https_deployment_config.py",
        )
        for relative in removed_paths:
            with self.subTest(path=relative):
                self.assertFalse((ROOT / relative).exists())

    def test_web_readme_and_build_workflow_do_not_reference_caddy(self):
        readme = (ROOT / "web" / "README.md").read_text(encoding="utf-8")
        workflow = (ROOT / ".github" / "workflows" / "online-web-build.yml").read_text(encoding="utf-8")
        self.assertIn("Triển khai HTTP", readme)
        self.assertNotIn("Caddy", readme)
        self.assertNotIn("Caddy", workflow)
        self.assertNotIn("caddy:2-alpine", workflow)

    def test_vnpay_return_uses_http_but_ipn_requires_public_https(self):
        guide = (ROOT / "docs" / "VNPAY_SANDBOX_SETUP.md").read_text(encoding="utf-8")
        self.assertIn("http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return", guide)
        self.assertIn("https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn", guide)
        self.assertIn("IPN URL cần có SSL", guide)
        self.assertIn("HMAC-SHA512", guide)
        self.assertIn("Return URL: chuyển hướng trình duyệt", guide)


if __name__ == "__main__":
    unittest.main()
