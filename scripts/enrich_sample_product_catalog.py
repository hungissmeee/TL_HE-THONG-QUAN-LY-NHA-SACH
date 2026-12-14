"""Populate sample-product ISBNs and image URLs from public indexes.

Run from the repository root:
    python scripts/enrich_sample_product_catalog.py
    python scripts/enrich_sample_product_catalog.py --apply

The default run is a dry-run and writes a CSV review report.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import getpass
import html
import json
import os
import re
import sys
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "data" / "sample_product_catalog.tsv"
DEFAULT_REPORT = ROOT / "reports" / "sample_product_metadata_preview.csv"
GOOGLE_BOOKS_URL = "https://www.googleapis.com/books/v1/volumes"
BING_IMAGES_URL = "https://www.bing.com/images/search"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
VARIANT_SUFFIX = re.compile(
    r"\s*[-–—]\s*(?:mực\b.*|hộp\b.*|loại\s*a[45]\b.*)$",
    flags=re.IGNORECASE,
)
VOLUME_SUFFIX = re.compile(
    r"(?<![a-z0-9])(?:tập|tap|vol(?:ume)?\.?)\s*0*(\d+)"
    r"(?=$|[\s:–—,(])",
    flags=re.IGNORECASE,
)


@dataclass(frozen=True)
class ProductRow:
    product_code: str
    name: str
    is_book: bool
    current_isbn: str | None
    publisher: str | None
    has_image: bool


@dataclass(frozen=True)
class BookMatch:
    isbn: str
    image_url: str | None
    title: str
    publisher: str | None
    language: str | None
    year: int
    score: float
    source: str


@dataclass(frozen=True)
class ImageMatch:
    url: str
    title: str
    source_url: str
    source: str


def normalize_text(value: str | None) -> str:
    value = unicodedata.normalize("NFKD", str(value or "").casefold())
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.replace("đ", "d")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def clean_isbn(value: str | None) -> str:
    return re.sub(r"[^0-9Xx]", "", str(value or "")).upper()


def valid_isbn(value: str | None) -> bool:
    isbn = clean_isbn(value)
    if len(isbn) == 13 and isbn.isdigit():
        total = sum(
            int(ch) * (1 if index % 2 == 0 else 3)
            for index, ch in enumerate(isbn[:12])
        )
        return (10 - total % 10) % 10 == int(isbn[-1])
    if len(isbn) == 10 and re.fullmatch(r"[0-9]{9}[0-9X]", isbn):
        total = sum(
            (10 - index) * (10 if ch == "X" else int(ch))
            for index, ch in enumerate(isbn)
        )
        return total % 11 == 0
    return False


def split_series_volume(title: str) -> tuple[str, int | None]:
    text = str(title or "").strip()
    match = VOLUME_SUFFIX.search(text)
    if not match:
        return text, None
    series = text[:match.start()].strip(" -–—:,")
    return series, int(match.group(1))


OFFICIAL_BOOK_ISBNS = {
    ("one piece", 1): {
        "isbn": "9786042403900",
        "title": "One Piece Tập 1: Romance dawn - Bình minh của cuộc phiêu lưu",
        "publisher": "Kim Đồng",
        "year": 2026,
        "source": "Cục Xuất bản - lưu chiểu 30/06/2026 (trang 923)",
        "source_url": "https://ppdvn.gov.vn/en_GB/web/guest/tra-cuu-luu-chieu?p=923",
    },
    ("one piece", 2): {
        "isbn": "9786042323543",
        "title": "One Piece Tập 2",
        "publisher": "Kim Đồng",
        "year": 2023,
        "source": "Cục Xuất bản - lưu chiểu 14/06/2023 (trang 12287)",
        "source_url": "https://ppdvn.gov.vn/en_GB/web/guest/tra-cuu-luu-chieu?p=12287",
    },
    ("one piece", 3): {
        "isbn": "9786042323550",
        "title": "One Piece Tập 3",
        "publisher": "Kim Đồng",
        "year": 2023,
        "source": "Cục Xuất bản - lưu chiểu 14/06/2023 (trang 12287)",
        "source_url": "https://ppdvn.gov.vn/en_GB/web/guest/tra-cuu-luu-chieu?p=12287",
    },
}


def find_official_vietnamese_book(
    product_name: str,
    publisher_hint: str | None,
) -> BookMatch | None:
    series, volume = split_series_volume(product_name)
    record = OFFICIAL_BOOK_ISBNS.get((normalize_text(series), volume))
    publisher = normalize_text(publisher_hint)
    if not record or "kim dong" not in publisher:
        return None
    isbn = record["isbn"]
    if not valid_isbn(isbn):
        raise ValueError(f"ISBN trong danh mục nguồn không hợp lệ: {isbn}")
    return BookMatch(
        isbn=isbn,
        image_url=None,
        title=record["title"],
        publisher=record["publisher"],
        language="vi",
        year=record["year"],
        score=1.0,
        source=f'{record["source"]} | {record["source_url"]}',
    )


def canonical_image_query(title: str) -> str:
    """Collapse sample variations such as ink color and pack-size suffixes."""
    base = VARIANT_SUFFIX.sub("", str(title or "").strip())
    return base or str(title or "").strip()


def requires_edition_confirmation(product_name: str) -> bool:
    """Generic Doraemon/Conan volume names do not identify a specific edition."""
    series, volume = split_series_volume(product_name)
    if volume is None:
        return False
    return normalize_text(series) in {
        "doraemon",
        "tham tu lung danh conan",
    }


def image_candidate_matches(
    product_name: str,
    candidate_text: str,
    is_book: bool,
) -> bool:
    """Require a visible title/model match before accepting an image result."""
    candidate = normalize_text(candidate_text)
    if not candidate:
        return False

    if is_book:
        if requires_edition_confirmation(product_name):
            return False
        series, volume = split_series_volume(product_name)
        required_words = normalize_text(series).split()
        if not required_words or not all(word in candidate.split() for word in required_words):
            return False
        if volume is not None:
            volume_patterns = (
                f"tap {volume}",
                f"tap {volume:02d}",
                f"vol {volume}",
                f"volume {volume}",
            )
            if not any(pattern in candidate for pattern in volume_patterns):
                return False
        return True

    base_name = canonical_image_query(product_name)
    base_normalized = normalize_text(base_name)
    source_tokens = set(base_normalized.split())
    candidate_tokens = set(candidate.split())

    model_match = re.search(
        r"(?i)(?<![a-z0-9])([a-z]{1,8}[- ]?\\d{2,}[a-z0-9-]*)(?![a-z0-9])",
        base_name,
    )
    if model_match:
        model_code = normalize_text(model_match.group(1))
        return bool(model_code and model_code in candidate)

    informative = {
        token for token in source_tokens
        if token not in {"but", "bi", "san", "pham", "hop", "muc", "loai"}
        and len(token) > 1
    }
    if not informative:
        return False
    overlap = len(informative & candidate_tokens) / len(informative)
    return overlap >= 0.8



def _request_text(url: str, timeout: int = 15) -> str | None:
    request = Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json,text/html,*/*"},
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except (HTTPError, URLError, TimeoutError, OSError):
        return None


def _request_image_is_available(url: str) -> bool:
    if len(url) > 1000 or urlparse(url).scheme not in {"http", "https"}:
        return False
    request = Request(
        url,
        headers={"User-Agent": USER_AGENT, "Range": "bytes=0-1023"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=10) as response:
            content_type = str(response.headers.get("Content-Type", "")).casefold()
            return content_type.startswith("image/")
    except (HTTPError, URLError, TimeoutError, OSError):
        return False


def _google_candidate_score(
    product_name: str,
    info: dict[str, Any],
    publisher_hint: str | None = None,
) -> float | None:
    target_series, target_volume = split_series_volume(product_name)
    candidate_title = str(info.get("title") or "").strip()
    if not candidate_title:
        return None

    candidate_series, candidate_volume = split_series_volume(candidate_title)
    if target_volume is not None and candidate_volume != target_volume:
        return None
    if target_volume is None and candidate_volume is not None:
        return None

    target = normalize_text(target_series)
    candidate = normalize_text(candidate_series)
    if not target or not candidate:
        return None

    ratio = difflib.SequenceMatcher(None, target, candidate).ratio()
    target_tokens = set(target.split())
    candidate_tokens = set(candidate.split())
    coverage = len(target_tokens & candidate_tokens) / max(1, len(target_tokens))
    if ratio < 0.82 or coverage < 0.9:
        return None

    language = str(info.get("language") or "").casefold()
    if language and language != "vi":
        return None

    score = ratio * 0.85 + coverage * 0.15
    publisher_match = False
    if publisher_hint:
        expected = normalize_text(publisher_hint)
        actual = normalize_text(str(info.get("publisher") or ""))
        publisher_match = bool(
            expected and actual and (expected in actual or actual in expected)
        )
        if publisher_match:
            score += 0.04

    # Google Books sometimes omits language for Vietnamese editions. Accept
    # that metadata gap only when the title/volume and publisher both match.
    if not language and not publisher_match:
        return None
    return min(1.0, score)


def google_results_contain_isbn(items: list[dict[str, Any]], isbn: str | None) -> bool:
    expected = clean_isbn(isbn)
    if not expected:
        return False
    for item in items:
        for record in (item.get("volumeInfo") or {}).get("industryIdentifiers") or []:
            if clean_isbn(record.get("identifier")) == expected:
                return True
    return False


def choose_google_book_match(
    product_name: str,
    items: list[dict[str, Any]],
    publisher_hint: str | None = None,
) -> BookMatch | None:
    candidates: list[BookMatch] = []
    for item in items:
        info = item.get("volumeInfo") or {}
        score = _google_candidate_score(product_name, info, publisher_hint)
        if score is None or score < 0.84:
            continue

        identifiers = info.get("industryIdentifiers") or []
        isbn_values = {
            str(record.get("type") or "").upper(): clean_isbn(record.get("identifier"))
            for record in identifiers
        }
        isbn = isbn_values.get("ISBN_13") or isbn_values.get("ISBN_10")
        if not valid_isbn(isbn):
            continue

        image_links = info.get("imageLinks") or {}
        image_url = image_links.get("thumbnail") or image_links.get("smallThumbnail")
        if image_url:
            image_url = str(image_url).replace("http://", "https://", 1)
            image_url = image_url.replace("&amp;", "&")
        year_match = re.match(r"(\d{4})", str(info.get("publishedDate") or ""))
        year = int(year_match.group(1)) if year_match else 0
        candidates.append(BookMatch(
            isbn=isbn,
            image_url=image_url,
            title=str(info.get("title") or ""),
            publisher=info.get("publisher"),
            language=info.get("language"),
            year=year,
            score=score,
            source="Google Books",
        ))

    if not candidates:
        return None

    candidates.sort(key=lambda value: (value.score, value.year), reverse=True)
    best = candidates[0]
    close = [
        item for item in candidates[1:]
        if item.isbn != best.isbn
        and abs(item.score - best.score) < 0.025
        and item.year == best.year
    ]
    if close:
        return None
    return best


class MetadataLookup:
    def __init__(self, delay: float = 0.15):
        self.delay = max(0.0, delay)
        self.book_cache: dict[str, BookMatch | None] = {}
        self.image_cache: dict[str, str | None] = {}

    def _google_search(
        self,
        query: str,
        *,
        restrict_vietnamese: bool = True,
    ) -> list[dict[str, Any]]:
        params = {
            "q": query,
            "printType": "books",
            "maxResults": 40,
        }
        if restrict_vietnamese:
            params["langRestrict"] = "vi"
        raw = _request_text(f"{GOOGLE_BOOKS_URL}?{urlencode(params)}")
        time.sleep(self.delay)
        if not raw:
            return []
        try:
            return list((json.loads(raw) or {}).get("items") or [])
        except (ValueError, TypeError):
            return []

    def find_book(self, product_name: str, publisher: str | None = None) -> BookMatch | None:
        cache_key = normalize_text(product_name) + "|" + normalize_text(publisher)
        if cache_key in self.book_cache:
            return self.book_cache[cache_key]

        series, volume = split_series_volume(product_name)
        if volume is None:
            queries = [f'intitle:"{series}"']
        else:
            queries = [
                f'intitle:"{series}" "Tập {volume}"',
                f'"{series}" "Tập {volume}" Eiichiro Oda Kim Đồng',
                f'{series} {volume} Kim Đồng Eiichiro Oda',
            ]

        match = None
        for query in queries:
            for restrict_vietnamese in (True, False):
                items = self._google_search(
                    query,
                    restrict_vietnamese=restrict_vietnamese,
                )
                match = choose_google_book_match(product_name, items, publisher)
                if match is not None:
                    break
            if match is not None:
                break

        self.book_cache[cache_key] = match
        return match

    def find_cover_by_isbn(self, isbn: str) -> ImageMatch | None:
        cleaned = clean_isbn(isbn)
        if not valid_isbn(cleaned):
            return None
        items = self._google_search("isbn:" + cleaned, restrict_vietnamese=False)
        for item in items:
            info = item.get("volumeInfo") or {}
            if not google_results_contain_isbn([item], cleaned):
                continue
            links = info.get("imageLinks") or {}
            candidate = str(
                links.get("thumbnail") or links.get("smallThumbnail") or ""
            ).replace("http://", "https://", 1)
            if candidate and _request_image_is_available(candidate):
                return ImageMatch(
                    url=candidate,
                    title=str(info.get("title") or ""),
                    source_url=f"https://books.google.com/books?vid=ISBN{cleaned}",
                    source="Google Books ISBN match",
                )
        return None

    def find_image(self, product_name: str, is_book: bool) -> ImageMatch | None:
        # Book covers are only accepted from an ISBN-specific catalog match.
        if is_book:
            return None

        query_name = canonical_image_query(product_name)
        cache_key = normalize_text(query_name) + "|product"
        if cache_key in self.image_cache:
            return self.image_cache[cache_key]

        if normalize_text(query_name) in {"test", "san pham", "product"}:
            self.image_cache[cache_key] = None
            return None

        params = urlencode({"q": f'"{query_name}" sản phẩm', "form": "HDRSC2"})
        raw = _request_text(f"{BING_IMAGES_URL}?{params}", timeout=20)
        image_match = None

        if raw:
            for match in re.finditer(r'\bm="([^"]+)"', raw):
                payload = html.unescape(match.group(1))
                try:
                    data = json.loads(payload)
                except (ValueError, TypeError):
                    continue

                title = str(data.get("t") or data.get("title") or "")
                description = str(data.get("desc") or data.get("description") or "")
                page_url = str(data.get("purl") or data.get("sourceUrl") or "")
                candidate_text = " ".join((title, description, page_url))
                if not image_candidate_matches(product_name, candidate_text, False):
                    continue

                candidate = str(
                    data.get("murl") or data.get("contentUrl") or ""
                ).replace("&amp;", "&")
                if candidate.startswith(("https://", "http://")):
                    if _request_image_is_available(candidate):
                        image_match = ImageMatch(
                            url=candidate,
                            title=title or description,
                            source_url=page_url,
                            source="Bing Images title/model match",
                        )
                        break

        time.sleep(self.delay)
        self.image_cache[cache_key] = image_match
        return image_match


def read_manifest(path: Path) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        for line_number, raw in enumerate(stream, start=1):
            text = raw.strip()
            if not text:
                continue
            pieces = text.split("\t", 1)
            if len(pieces) != 2:
                raise ValueError(f"Dòng {line_number} trong manifest không có tab phân cách.")
            code, name = (part.strip() for part in pieces)
            if not re.fullmatch(r"SP\d{3,8}", code) or not name:
                raise ValueError(f"Dòng {line_number} có mã hoặc tên sản phẩm không hợp lệ.")
            rows.append((code, name))
    return rows


def connect_database():
    try:
        import pyodbc
    except ImportError as exc:
        raise RuntimeError("Thiếu pyodbc. Hãy cài dependencies của dự án trước.") from exc

    server = os.getenv("BOOKSTORE_SQL_SERVER", "localhost")
    database = os.getenv("BOOKSTORE_SQL_DATABASE", "CSDLQLNHASACH")
    driver = os.getenv("BOOKSTORE_SQL_DRIVER", "ODBC Driver 18 for SQL Server")
    encrypt = os.getenv("BOOKSTORE_SQL_ENCRYPT", "yes")
    trust = os.getenv("BOOKSTORE_TRUST_SERVER_CERTIFICATE", "yes")
    username = os.getenv("BOOKSTORE_CATALOG_SQL_USER") or input("SQL Login quản lý: ").strip()
    password = os.getenv("BOOKSTORE_CATALOG_SQL_PASSWORD") or getpass.getpass("SQL Password: ")

    def odbc_value(value: str) -> str:
        return "{" + str(value).replace("}", "}}") + "}"

    connection_string = (
        f"DRIVER={odbc_value(driver)};"
        f"SERVER={odbc_value(server)};"
        f"DATABASE={odbc_value(database)};"
        f"UID={odbc_value(username)};"
        f"PWD={odbc_value(password)};"
        f"Encrypt={encrypt};"
        f"TrustServerCertificate={trust};"
    )
    return pyodbc.connect(connection_string, timeout=10, autocommit=False)


def load_database_product(cursor, product_code: str) -> ProductRow | None:
    cursor.execute("""
        SELECT
            SP.MASP, SP.TENSP,
            CASE WHEN S.MASP IS NULL THEN 0 ELSE 1 END AS IS_BOOK,
            S.ISBN,
            NXB.TENNXB,
            CASE WHEN EXISTS (
                SELECT 1 FROM dbo.ANH_SAN_PHAM A WHERE A.MASP = SP.MASP
            ) THEN 1 ELSE 0 END AS HAS_IMAGE
        FROM dbo.SAN_PHAM SP
        LEFT JOIN dbo.SACH S ON S.MASP = SP.MASP
        LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
        WHERE SP.MASP = ? AND ISNULL(SP.IS_DELETED, 0) = 0;
    """, product_code)
    row = cursor.fetchone()
    if row is None:
        return None
    return ProductRow(
        product_code=str(row[0]),
        name=str(row[1]),
        is_book=bool(row[2]),
        current_isbn=str(row[3]).strip() if row[3] else None,
        publisher=str(row[4]).strip() if row[4] else None,
        has_image=bool(row[5]),
    )


def write_report(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "product_code", "manifest_name", "database_name", "status",
        "current_isbn", "proposed_isbn", "isbn_result", "image_url",
        "image_result", "image_match_title", "image_source_url",
        "image_source", "source", "match_title", "publisher", "score",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Tra ISBN và ảnh cho danh sách sản phẩm mẫu.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--apply", action="store_true", help="Ghi thay đổi vào SQL Server; mặc định chỉ xem trước.")
    parser.add_argument("--limit", type=int, default=0, help="Giới hạn số sản phẩm để chạy thử.")
    parser.add_argument("--skip-images", action="store_true", help="Chỉ tra và cập nhật ISBN.")
    parser.add_argument("--skip-isbn", action="store_true", help="Chỉ tra và cập nhật ảnh.")
    parser.add_argument("--force-isbn", action="store_true", help="Cho phép thay ISBN có checksum hợp lệ nhưng chưa xác minh được.")
    parser.add_argument("--delay", type=float, default=0.35, help="Khoảng nghỉ giữa các truy vấn HTTP.")
    args = parser.parse_args()

    manifest = read_manifest(args.manifest)
    if args.limit > 0:
        manifest = manifest[:args.limit]
    if not manifest:
        raise RuntimeError("Manifest không có sản phẩm.")

    connection = connect_database()
    cursor = connection.cursor()
    lookup = MetadataLookup(delay=args.delay)
    report: list[dict[str, Any]] = []
    changed_isbns = 0
    added_images = 0

    try:
        for index, (product_code, manifest_name) in enumerate(manifest, start=1):
            product = load_database_product(cursor, product_code)
            row: dict[str, Any] = {
                "product_code": product_code,
                "manifest_name": manifest_name,
                "database_name": product.name if product else "",
                "status": "not_found" if product is None else "",
                "current_isbn": product.current_isbn if product else "",
                "proposed_isbn": "",
                "isbn_result": "not_applicable",
                "image_url": "",
                "image_result": "not_checked",
                "image_match_title": "",
                "image_source_url": "",
                "image_source": "",
                "source": "",
                "match_title": "",
                "publisher": product.publisher if product else "",
                "score": "",
            }
            if product is None:
                report.append(row)
                print(f"[{index}/{len(manifest)}] {product_code}: không có trong database")
                continue

            if normalize_text(product.name) != normalize_text(manifest_name):
                row["status"] = "name_mismatch"
                row["database_name"] = product.name
                report.append(row)
                print(f"[{index}/{len(manifest)}] {product_code}: tên DB khác manifest, bỏ qua")
                continue

            book_match = None
            has_valid_current_isbn = bool(
                product.current_isbn and valid_isbn(product.current_isbn)
            )
            replace_allowed = not has_valid_current_isbn

            if product.is_book and not args.skip_isbn:
                official_match = find_official_vietnamese_book(
                    manifest_name,
                    product.publisher,
                )
                if official_match is not None:
                    book_match = official_match
                    row["proposed_isbn"] = official_match.isbn
                    row["match_title"] = official_match.title
                    row["publisher"] = official_match.publisher or product.publisher or ""
                    row["score"] = "1.000"
                    row["source"] = official_match.source
                    if clean_isbn(product.current_isbn) == official_match.isbn:
                        row["isbn_result"] = "verified_existing"
                        replace_allowed = False
                    elif has_valid_current_isbn and not args.force_isbn:
                        row["isbn_result"] = "candidate_found_existing_valid_unverified"
                        replace_allowed = False
                    else:
                        row["isbn_result"] = "official_catalog_match"
                        replace_allowed = True

                if book_match is None and has_valid_current_isbn:
                    current_isbn = clean_isbn(product.current_isbn)
                    query_items = lookup._google_search("isbn:" + current_isbn)
                    exact_isbn_found = google_results_contain_isbn(query_items, current_isbn)
                    verified = choose_google_book_match(
                        manifest_name, query_items, product.publisher
                    )
                    if exact_isbn_found and verified:
                        book_match = verified
                        replace_allowed = False
                        row["isbn_result"] = "verified_existing"
                        row["proposed_isbn"] = current_isbn
                        row["match_title"] = verified.title
                        row["publisher"] = verified.publisher or product.publisher or ""
                        row["score"] = f"{verified.score:.3f}"
                        row["source"] = verified.source
                    elif exact_isbn_found:
                        replace_allowed = True
                        row["isbn_result"] = "existing_isbn_mismatch"
                    else:
                        replace_allowed = False
                        row["isbn_result"] = "existing_isbn_not_verifiable"

                if book_match is None and requires_edition_confirmation(manifest_name):
                    row["isbn_result"] = (
                        "existing_isbn_not_verifiable"
                        if has_valid_current_isbn
                        else "edition_required"
                    )
                elif book_match is None:
                    candidate = lookup.find_book(manifest_name, product.publisher)
                    if candidate:
                        book_match = candidate
                        row["proposed_isbn"] = candidate.isbn
                        row["match_title"] = candidate.title
                        row["publisher"] = candidate.publisher or product.publisher or ""
                        row["score"] = f"{candidate.score:.3f}"
                        row["source"] = candidate.source
                        if has_valid_current_isbn and not replace_allowed and not args.force_isbn:
                            row["isbn_result"] = "candidate_found_existing_valid_unverified"
                        else:
                            row["isbn_result"] = "matched"
                    elif has_valid_current_isbn and not replace_allowed:
                        row["isbn_result"] = "existing_isbn_not_verifiable"
                    else:
                        row["isbn_result"] = "unresolved"

                can_replace = (
                    book_match is not None
                    and clean_isbn(book_match.isbn) != clean_isbn(product.current_isbn)
                    and (replace_allowed or args.force_isbn)
                )
                if can_replace:
                    if not product.current_isbn:
                        row["isbn_result"] = (
                            "filled_from_official_source"
                            if book_match.source.startswith("Cục Xuất bản")
                            else "filled_from_lookup"
                        )
                    else:
                        row["isbn_result"] = "replace_invalid_or_mismatched"
                    if args.apply:
                        cursor.execute(
                            "UPDATE dbo.SACH SET ISBN = ? WHERE MASP = ?;",
                            book_match.isbn, product_code,
                        )
                    changed_isbns += 1

            image_match = None
            if not args.skip_images and not product.has_image:
                if product.is_book and requires_edition_confirmation(manifest_name) and book_match is None:
                    row["image_result"] = "edition_required"
                else:
                    if book_match and book_match.image_url and _request_image_is_available(book_match.image_url):
                        image_match = ImageMatch(
                            url=book_match.image_url,
                            title=book_match.title,
                            source_url=book_match.source,
                            source="Verified book catalog record",
                        )
                    elif product.is_book and book_match:
                        image_match = lookup.find_cover_by_isbn(book_match.isbn)
                    elif not product.is_book:
                        image_match = lookup.find_image(manifest_name, False)

                    if image_match:
                        row["image_url"] = image_match.url
                        row["image_match_title"] = image_match.title
                        row["image_source_url"] = image_match.source_url
                        row["image_source"] = image_match.source
                        row["image_result"] = (
                            "google_books_cover"
                            if "Google Books" in image_match.source
                            else "verified_catalog_cover"
                            if image_match.source == "Verified book catalog record"
                            else "image_search_verified"
                        )
                        if args.apply:
                            cursor.execute("""
                                INSERT INTO dbo.ANH_SAN_PHAM
                                    (MASP, URL_ANH, ALT, THUTU, LA_ANH_DAI_DIEN)
                                SELECT ?, ?, ?, 0,
                                    CASE WHEN EXISTS (
                                        SELECT 1 FROM dbo.ANH_SAN_PHAM
                                        WHERE MASP = ? AND LA_ANH_DAI_DIEN = 1
                                    ) THEN 0 ELSE 1 END
                                WHERE NOT EXISTS (
                                    SELECT 1 FROM dbo.ANH_SAN_PHAM
                                    WHERE MASP = ? AND URL_ANH = ?
                                );
                            """, product_code, image_match.url, manifest_name, product_code, product_code, image_match.url)
                        added_images += 1
                    elif row["image_result"] != "edition_required":
                        row["image_result"] = "unresolved"
            elif product.has_image:
                row["image_result"] = "existing_image"

            if row["isbn_result"] in {"unresolved", "edition_required", "existing_isbn_mismatch", "existing_isbn_not_verifiable", "candidate_found_existing_valid_unverified"} or row["image_result"] in {"unresolved", "edition_required"}:
                row["status"] = "review"
            else:
                row["status"] = "ready"
            report.append(row)
            print(
                f"[{index}/{len(manifest)}] {product_code}: "
                f"ISBN={row['isbn_result']} | Ảnh={row['image_result']}"
            )

        if args.apply:
            connection.commit()
            print("Đã ghi thay đổi vào SQL Server.")
        else:
            connection.rollback()
            print("Chế độ xem trước: chưa ghi thay đổi vào SQL Server.")
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()

    write_report(args.report, report)
    matched = sum(
        row["isbn_result"] in {
            "matched", "verified_existing", "replace_invalid_or_mismatched"
        }
        for row in report
    )
    unresolved = sum(
        row["isbn_result"] in {
            "unresolved", "edition_required", "existing_isbn_not_verifiable",
            "candidate_found_existing_valid_unverified",
        }
        for row in report
    )
    image_count = sum(bool(row["image_url"]) for row in report)
    print(f"Tổng sản phẩm trong manifest: {len(manifest)}")
    print(f"Sách có ISBN xác minh/đề xuất: {matched}")
    print(f"Sách cần kiểm tra ISBN: {unresolved}")
    print(f"Ảnh sản phẩm đề xuất mới: {image_count}")
    print(f"ISBN sẽ cập nhật: {changed_isbns}")
    print(f"Ảnh sẽ thêm: {added_images}")
    print(f"Báo cáo: {args.report}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        raise SystemExit(1)
