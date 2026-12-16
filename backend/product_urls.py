"""Generate readable storefront product URLs without storing a slug in SQL Server."""

from __future__ import annotations

import re
import unicodedata

_PRODUCT_CODE_RE = re.compile(r"SP[0-9]{1,18}", re.IGNORECASE)


def product_name_slug(name: str) -> str:
    """Convert a Vietnamese product title into a URL-safe ASCII segment."""
    value = str(name or "").strip().lower().replace("đ", "d")
    value = unicodedata.normalize("NFKD", value)
    value = "".join(character for character in value if not unicodedata.combining(character))
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value[:140].rstrip("-") or "san-pham"


def build_product_url(product_code: str, product_name: str) -> str:
    """Build a collision-safe path from product name and primary product code."""
    code = str(product_code or "").strip().upper()
    if not _PRODUCT_CODE_RE.fullmatch(code):
        raise ValueError("Mã sản phẩm không đúng định dạng SP.")
    return f"/products/{product_name_slug(product_name)}-{code.lower()}"


def product_code_from_url_key(product_key: str) -> str | None:
    """Resolve generated URL keys and legacy bare product codes."""
    key = str(product_key or "").strip()
    if _PRODUCT_CODE_RE.fullmatch(key):
        return key.upper()
    match = re.search(r"(?:^|-)(SP[0-9]{1,18})$", key, re.IGNORECASE)
    return match.group(1).upper() if match else None
