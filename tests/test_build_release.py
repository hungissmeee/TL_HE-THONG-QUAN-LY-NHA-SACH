import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import build_release as release


class BuildReleaseTests(unittest.TestCase):
    def test_publish_reuse_failure_and_old_chunks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "public").mkdir()
            self.enterContext(patch.object(release, "WEB", root))
            self.enterContext(patch.object(release, "RELEASES", root / ".releases"))
            chunk = "app-oldvalue.js"

            def build(cmd, **kwargs):
                dest = Path(cmd[-1])
                (dest / "assets").mkdir(parents=True)
                (dest / "assets" / chunk).write_text("ok")
                entry = "index.html" if dest.name == "dist-admin" else "storefront.html"
                (dest / entry).write_text(f'<script src="/assets/{chunk}"></script>')

            with patch.object(release.subprocess, "run", side_effect=build):
                first = release.publish()
                chunk = "app-newvalue.js"
                second = release.publish()
                self.assertNotEqual(first, second)
                self.assertTrue((second / "dist-admin/assets/app-oldvalue.js").exists())
                self.assertEqual(release.publish(first.name), first)
                with self.assertRaises(ValueError):
                    release.publish("../")
            with patch.object(release.subprocess, "run", side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    release.publish()
            self.assertEqual(set(release.RELEASES.iterdir()), {first, second})
            self.assertEqual(release.publish(first.name), first)

