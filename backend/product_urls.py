"""Generate readable storefront product URLs without storing a slug in SQL Server."""

from __future__ import annotations

import re
import unicodedata

_PRODUCT_CODE_RE = re.compile(r"SP[0-9]{1,18}", re.IGNORECASE | re.ASCII)
_LEGACY_KEY_RE = re.compile(r"[0-9a-f]{2,160}", re.IGNORECASE | re.ASCII)


def product_name_slug(name: str) -> str:
    """Convert a Vietnamese product title into a URL-safe ASCII segment."""
    value = str(name or "").strip().lower().replace("đ", "d")
    value = unicodedata.normalize("NFKD", value)
    value = "".join(character for character in value if not unicodedata.combining(character))
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value[:140].rstrip("-") or "san-pham"


def build_product_url(product_code: str, product_name: str) -> str:
    """Build a collision-safe path from product name and primary product code."""
    code = str(product_code or "").strip()
    if not code or len(code) > 20 or not code.isprintable():
        raise ValueError("Mã sản phẩm phải có từ 1 đến 20 ký tự hợp lệ.")
    # Imported VARCHAR(20) keys can contain hyphens, even a trailing -SP001.
    # A tagged, reversible suffix keeps them distinct from generated codes.
    suffix = code.lower() if _PRODUCT_CODE_RE.fullmatch(code) else "~" + code.encode().hex()
    return f"/products/{product_name_slug(product_name)}-{suffix}"


def product_code_from_url_key(product_key: str) -> str | None:
    """Resolve generated URL keys and legacy bare SP codes."""
    suffix = str(product_key or "").strip().rsplit("-", 1)[-1]
    if _PRODUCT_CODE_RE.fullmatch(suffix):
        return suffix.upper()
    if not suffix.startswith("~") or not _LEGACY_KEY_RE.fullmatch(suffix[1:]):
        return None
    try:
        code = bytes.fromhex(suffix[1:]).decode()
    except ValueError:
        return None
    return code if code.strip() and len(code) <= 20 and code.isprintable() else None
