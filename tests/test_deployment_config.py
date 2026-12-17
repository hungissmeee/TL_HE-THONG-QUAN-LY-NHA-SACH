"""Static checks keeping local Web ports synchronized across configs."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DeploymentConfigTests(unittest.TestCase):
    def test_admin_port_is_consistently_12345(self):
        expected = {
            ".env.example": "BOOKSTORE_VITE_PORT=12345",
            "web/vite.config.ts": "envPort(env.BOOKSTORE_VITE_PORT, 12345)",
            "start.ps1": "https://hungissmeee.ddns.net/admin/",
            "docs/WEB_PUBLIC_DEPLOYMENT.md": "127.0.0.1:12345",
            "web/README.md": "127.0.0.1:12345",
            ".github/workflows/online-web-build.yml": "http://127.0.0.1:12345/",
            "backend/settings.py": "http://localhost:12345",
        }
        for relative_path, expected_text in expected.items():
            with self.subTest(path=relative_path):
                content = (ROOT / relative_path).read_text(encoding="utf-8")
                self.assertIn(expected_text, content)
                if relative_path != "start.ps1":
                    self.assertNotIn("8081", content)

    def test_start_script_migrates_only_the_previous_default_port(self):
        script = (ROOT / "start.ps1").read_text(encoding="utf-8")
        self.assertIn(r"^\s*BOOKSTORE_VITE_PORT\s*=\s*8081", script)
        self.assertIn("$Line = $Line.Replace('8081', '12345')", script)
        self.assertIn("Migrate only the previous default Admin port", script)
        self.assertNotIn("'112345$2'", script)

    def test_start_script_has_no_incomplete_powershell_expressions(self):
        script = (ROOT / "start.ps1").read_text(encoding="utf-8")
        self.assertNotIn("$1http://", script)
        self.assertNotIn("MatchEvaluator", script)
        self.assertIn("$CurrentEnv = @($UpdatedLines) -join [Environment]::NewLine", script)
        self.assertNotIn("$UpdatedLines.ToArray()", script)
        self.assertIn("[System.IO.File]::WriteAllText", script)

    def test_start_script_migrates_public_hostname_and_vnpay_test_endpoint(self):
        script = (ROOT / "start.ps1").read_text(encoding="utf-8")
        self.assertIn(r"(?i)\b[A-Za-z0-9-]+\.ddns\.net\b", script)
        self.assertIn("'hungissmeee.ddns.net'", script)
        self.assertIn(r"(?i)sandbox\.vnpayment\.vn", script)
        self.assertIn("'sandbox.vnpaytest.vn'", script)

    def test_session_encryption_key_is_generated_once_and_not_committed(self):
        script = (ROOT / "start.ps1").read_text(encoding="utf-8")
        environment = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("BOOKSTORE_SESSION_ENCRYPTION_KEY=", environment)
        self.assertIn("RandomNumberGenerator", script)
        self.assertIn("BOOKSTORE_SESSION_ENCRYPTION_KEY", script)
        self.assertIn(".env", (ROOT / ".gitignore").read_text(encoding="utf-8"))

    def test_backup_script_verifies_database_before_retention_cleanup(self):
        script = (ROOT / "scripts" / "backup_database.ps1").read_text(encoding="utf-8")
        self.assertIn("BACKUP DATABASE", script)
        self.assertIn("RESTORE VERIFYONLY", script)
        self.assertLess(script.index("RESTORE VERIFYONLY"), script.index("Remove-Item"))
        self.assertIn("CHECKSUM", script)

    def test_restore_test_script_uses_isolated_database_and_checkdb(self):
        script = (ROOT / "scripts" / "restore_database_test.ps1").read_text(encoding="utf-8")
        self.assertIn("RESTORE FILELISTONLY", script)
        self.assertIn("RESTORE DATABASE ", script)
        self.assertIn("DBCC CHECKDB", script)
        self.assertIn("DB_ID(@TargetDatabase) IS NOT NULL", script)
        self.assertIn("IF @RestoredHere = 1 AND DB_ID(@TargetDatabase) IS NOT NULL", script)
        self.assertLess(script.index("EXEC sys.sp_executesql @RestoreSql"), script.index("SET @RestoredHere = 1"))
        self.assertIn("SET SINGLE_USER WITH ROLLBACK IMMEDIATE", script)
        self.assertIn("KeepRestoredDatabase", script)
        self.assertIn("-S $SqlServer -E -b -r 1 -d master -Q $query", script)
        self.assertIn("RESTORE_TEST_SUCCESS", script)
        self.assertIn("THROW;", script)


if __name__ == "__main__":
    unittest.main()
