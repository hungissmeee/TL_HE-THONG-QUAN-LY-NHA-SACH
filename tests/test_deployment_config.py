"""Static checks keeping local Web ports synchronized across configs."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DeploymentConfigTests(unittest.TestCase):
    def test_admin_port_is_consistently_12345(self):
        expected = {
            ".env.example": "BOOKSTORE_VITE_PORT=12345",
            "web/vite.config.ts": "envPort(env.BOOKSTORE_VITE_PORT, 12345)",
            "start.ps1": "http://localhost:12345 (BOOKSTORE_VITE_PORT)",
            "docs/WEB_PUBLIC_DEPLOYMENT.md": "http://127.0.0.1:12345",
            "web/README.md": "http://localhost:12345",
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
        self.assertIn(r"(?im)^(\s*BOOKSTORE_VITE_PORT\s*=\s*)8081", script)
        self.assertIn("MatchEvaluator", script)
        self.assertIn('$Match.Groups[1].Value + "12345" + $Match.Groups[2].Value', script)


if __name__ == "__main__":
    unittest.main()
