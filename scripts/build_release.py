"""Build both SPAs outside the serving tree and publish one immutable directory."""
import argparse
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone
import uuid

WEB = Path(__file__).resolve().parents[1] / "web"
RELEASES = WEB / ".releases"
ENTRIES = {"admin": "index.html", "shop": "storefront.html"}
HASHED = re.compile(r".+-[a-zA-Z0-9_-]{8,}\.(?:js|css|woff2?|svg|webp|png)")


def check_tree(root):
    # lstat also covers Windows junctions on Python 3.11.
    meta = root.lstat()
    if stat.S_ISLNK(meta.st_mode) or getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Linked path is not allowed: {root}")
    if stat.S_ISDIR(meta.st_mode):
        for item in root.iterdir():
            check_tree(item)


def verify(path):
    check_tree(path)
    for site, entry in ENTRIES.items():
        folder = path / f"dist-{site}"
        html = (folder / entry).read_text(encoding="utf-8")
        assets = re.findall(r'(?:src|href)="(?:/admin)?/(assets/[^"]+\.(?:js|css))"', html)
        if not assets or not all((folder / asset).is_file() for asset in assets):
            raise ValueError(f"Incomplete release: {site}")


def publish(reuse=None):
    check_tree(WEB / "public")
    RELEASES.mkdir(exist_ok=True)
    if RELEASES.is_symlink() or getattr(RELEASES.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Invalid release root")
    if reuse:
        if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{12}", reuse):
            raise ValueError("Invalid release ID")
        verify(RELEASES / reuse)
        return RELEASES / reuse
    tag = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:12]
    staging = RELEASES / ("." + tag)
    staging.mkdir()
    try:
        previous = sorted(RELEASES.glob("2???????-??????-????????????"), reverse=True)[:2]
        for site in ENTRIES:
            dest = staging / f"dist-{site}"
            subprocess.run([shutil.which("npm") or "npm", "run", f"build:{site}", "--",
                            "--outDir", str(dest)], cwd=WEB, check=True, stdout=sys.stderr)
            assets = dest / "assets"
            # Keep only native chunks of earlier builds, not their inherited copies.
            own = sorted(f.name for f in assets.iterdir() if HASHED.fullmatch(f.name))
            (staging / f"{site}.txt").write_text("\n".join(own), encoding="utf-8")
            for old in previous:
                verify(old)
                for name in (old / f"{site}.txt").read_text(encoding="utf-8").splitlines():
                    if Path(name).name != name or not HASHED.fullmatch(name):
                        raise ValueError("Invalid asset name")
                    if not (assets / name).exists():
                        shutil.copy2(old / dest.name / "assets" / name, assets / name)
        verify(staging)
        os.replace(staging, RELEASES / tag)
        return RELEASES / tag
    finally:
        if staging.exists():
            shutil.rmtree(staging)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse")
    print(publish(parser.parse_args().reuse))

