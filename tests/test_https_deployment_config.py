"""Static checks for HTTPS, Caddy routing, and VNPay callback configuration."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HttpsDeploymentConfigTests(unittest.TestCase):
    def test_caddy_routes_public_shop_and_api_but_keeps_admin_private(self):
        caddyfile = (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")
        self.assertIn("{$BOOKSTORE_DOMAIN}", caddyfile)
        self.assertIn("handle /api/*", caddyfile)
        self.assertIn("reverse_proxy 127.0.0.1:8000", caddyfile)
        self.assertIn("{$BOOKSTORE_SHOP_DIST}", caddyfile)
        self.assertIn("try_files {path} /storefront.html", caddyfile)
        self.assertIn("http://:12345", caddyfile)
        self.assertIn("remote_ip private_ranges", caddyfile)
        self.assertIn('respond @outside_private_network "Forbidden" 403', caddyfile)
        self.assertIn("{$BOOKSTORE_ADMIN_DIST}", caddyfile)
        self.assertNotIn("reverse_proxy 127.0.0.1:12345", caddyfile)

    def test_caddy_launcher_validates_builds_and_uses_no_secret(self):
        launcher = (ROOT / "deploy" / "start-caddy.ps1").read_text(encoding="utf-8")
        self.assertIn("validate --config", launcher)
        self.assertIn("run --config", launcher)
        self.assertIn("BOOKSTORE_DOMAIN", launcher)
        self.assertIn("dist-shop", launcher)
        self.assertIn("dist-admin", launcher)
        self.assertIn("[string]$CaddyPath", launcher)
        self.assertIn("Tee-Object -FilePath $LogFile -Append", launcher)
        self.assertNotIn("BOOKSTORE_VNPAY_HASH_SECRET", launcher)


    def test_caddy_task_installs_startup_task_without_storing_secrets(self):
        manager = (ROOT / "deploy" / "manage-caddy-task.ps1").read_text(encoding="utf-8")
        self.assertIn('New-ScheduledTaskTrigger -AtStartup', manager)
        self.assertIn('New-ScheduledTaskPrincipal', manager)
        self.assertIn('-UserId "SYSTEM"', manager)
        self.assertIn('Register-ScheduledTask', manager)
        self.assertIn('Start-ScheduledTask', manager)
        self.assertIn('Unregister-ScheduledTask', manager)
        self.assertIn('Get-ScheduledTaskInfo', manager)
        self.assertIn('caddy-task.log', manager)
        self.assertNotIn('BOOKSTORE_VNPAY_HASH_SECRET', manager)
        self.assertNotIn('BOOKSTORE_VNPAY_TMN_CODE', manager)

    def test_environment_uses_one_https_hostname_for_storefront_and_vnpay(self):
        env = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("BOOKSTORE_DOMAIN=qhung.ddns.net", env)
        self.assertIn("BOOKSTORE_STOREFRONT_URL=https://qhung.ddns.net", env)
        self.assertIn(
            "BOOKSTORE_VNPAY_RETURN_URL=https://qhung.ddns.net/api/v1/storefront/payments/vnpay/return",
            env,
        )
        self.assertIn(
            "BOOKSTORE_VNPAY_IPN_URL=https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn",
            env,
        )
        self.assertRegex(env, r"(?m)^BOOKSTORE_VNPAY_TMN_CODE=$")
        self.assertRegex(env, r"(?m)^BOOKSTORE_VNPAY_HASH_SECRET=$")

    def test_vnpay_guide_separates_return_and_ipn(self):
        guide = (ROOT / "docs" / "VNPAY_SANDBOX_SETUP.md").read_text(encoding="utf-8")
        self.assertIn("/payments/vnpay/return", guide)
        self.assertIn("/payments/vnpay/ipn", guide)
        self.assertIn("Return URL", guide)
        self.assertIn("IPN URL", guide)
        self.assertIn("HMAC-SHA512", guide)
        self.assertIn("BOOKSTORE_COOKIE_SECURE=true", guide)
        self.assertIn("secret giả lập", guide)
        self.assertIn("manage-caddy-task.ps1", guide)
        self.assertIn("Task Scheduler", guide)


if __name__ == "__main__":
    unittest.main()
