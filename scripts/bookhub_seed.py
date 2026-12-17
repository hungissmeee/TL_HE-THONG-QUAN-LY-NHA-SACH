"""Render standalone SQL for BookHub. Customer credentials stay out of source control."""
from __future__ import annotations

import argparse
import csv
import uuid
from getpass import getpass
from pathlib import Path
from random import Random
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SEEDS = ROOT / "database" / "seeds"
MEASUREMENT_LIMITS = {"KHOI_LUONG_G": 19999, "DAI_MM": 2000, "RONG_MM": 2000, "CAO_MM": 2000}


def valid_code(value: str) -> bool:
    return (
        len(value) == 13 and value.isascii() and value.isdigit()
        and sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(value)) % 10 == 0
    )


def read_catalog() -> list[dict[str, str]]:
    with (SEEDS / "catalog.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 500:
        raise ValueError("Expected 500 catalog rows.")
    for key in ("id", "title", "isbn", "barcode"):
        values = [r[key].casefold() for r in rows if r[key]]
        if len(values) != len(set(values)):
            raise ValueError(f"Duplicate {key} in catalog")
    for n, row in enumerate(rows, 1):
        source = urlsplit(row["url"])
        for field, limit in MEASUREMENT_LIMITS.items():
            value = (row.get(field) or "").strip()
            if value and not (value.isascii() and value.isdecimal() and 1 <= int(value) <= limit):
                raise ValueError(f"Invalid {field} on row {n + 1}")
            row[field] = value
        if (row["id"] != f"SP{n:03d}" or not 0 < len(row["title"]) <= 150
                or int(row["price"]) <= 0 or source.scheme != "https" or not source.hostname
                or row["url"].count("://") != 1 or any(c.isspace() for c in row["url"])
                or bool(row["publisher"]) == bool(row["brand"])
                or (row["publisher"] and not all(row[k] for k in ("author", "category", "genre")))
                or any(row[k] and not valid_code(row[k]) for k in ("isbn", "barcode"))):
            raise ValueError(f"Invalid product on row {n + 1}")
    return rows


def sql_values(rows) -> str:
    def literal(value):
        if value is None or value == "":
            return "NULL"
        if isinstance(value, int):
            return str(value)
        return "N'" + value.replace("'", "''") + "'"
    return ",\n".join("    (" + ", ".join(map(literal, row)) + ")" for row in rows)


def render(template: str, **tokens: str) -> str:
    sql = (SEEDS / template).read_text(encoding="utf-8")
    header, footer = (SEEDS / "transaction.sql.in").read_text(encoding="utf-8").split("/*BODY*/")
    sql = sql.replace("/*BEGIN*/", header).replace("/*END*/", footer)
    for key, value in tokens.items():
        marker = f"/*{key}*/"
        if sql.count(marker) != 1:
            raise ValueError(f"Missing or duplicate marker {marker}")
        sql = sql.replace(marker, value)
    return sql


def measurements(row: dict[str, str]) -> tuple[int | None, ...]:
    return tuple(int(row[k]) if row[k] else None for k in MEASUREMENT_LIMITS)


def catalog_sql() -> str:
    return render("catalog.sql.in", PRODUCTS=sql_values(
        (r["id"], r["title"], r["unit"], int(r["price"]), r["category"], r["genre"],
         r["author"], r["publisher"], r["brand"], int(r["year"]) if r["year"] else None,
         r["isbn"], r["barcode"], r["variant"], r["url"], *measurements(r)) for r in read_catalog()
    ))


def measurements_sql() -> str:
    return render("measurements.sql.in", MEASUREMENTS=sql_values(
        (r["id"], r["title"], r["unit"], int(bool(r["publisher"])), *measurements(r))
        for r in read_catalog()
    ))


def names(count: int, seed: int) -> list[str]:
    family = "Nguyễn Trần Phạm Lê Hoàng Đỗ Huỳnh Vũ Phan Đặng Bùi Lý".split()
    given = ("Minh Châu|Ngọc Anh|Hoài An|Tuấn Kiệt|Khánh Linh|Bảo Long|Hải Đăng|Thanh Trúc|"
             "Thùy Dương|Quang Minh|Gia Hân|Phương Nam|Nhật Hạ|Hữu Tài|Hồng Nhung|Thành Đạt|"
             "Xuân Mai|Trọng Nghĩa|Ngọc Hà|Hải Yến|Thu Thảo|Thế Huy|Tú Uyên|Kim Ngân").split("|")
    return Random(seed).sample([f"{a} {b}" for a in family for b in given], count)


def demo_sql(password: str) -> str:
    from backend.online_security import hash_password

    if not password:
        raise ValueError("Cần mật khẩu cho tài khoản thử nghiệm.")
    # Same UUID4 prefixes and lengths as customer registration and checkout.
    return render(
        "demo.sql.in",
        ORDER_CODES=sql_values((n, "DH" + uuid.uuid4().hex[:20].upper()) for n in range(1, 301)),
        EXPECTED=sql_values(
            (n, r["id"], r["title"], int(r["price"])) for n, r in enumerate(read_catalog(), 1)
        ),
        CUSTOMERS=sql_values(
            (n, "KH" + uuid.uuid4().hex[:18].upper(), name, f"kh{n:03d}@bookhub.test", f"000500{n:04d}",
             hash_password(password)) for n, name in enumerate(names(150, 2026), 1)
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Thư mục xuất bên ngoài Git")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="Tạo thêm file thử nghiệm")
    mode.add_argument("--measurements-only", action="store_true",
                      help="Chỉ tạo tệp bổ sung số đo còn thiếu cho danh mục đã nạp")
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(ROOT):
        parser.error("Chọn thư mục ngoài dự án để tránh đưa tài khoản mẫu lên Git.")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.measurements_only:
        path = args.output / "BoSungSoDo.sql"
        path.write_text(measurements_sql(), encoding="utf-8-sig")
        print(path.resolve())
        return
    (args.output / "01_BookHub_DanhMuc.sql").write_text(catalog_sql(), encoding="utf-8-sig")
    if args.demo:
        sql = demo_sql(getpass("Mật khẩu tài khoản thử nghiệm: "))
        (args.output / "02_BookHub_ThuNghiem.sql").write_text(sql, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
