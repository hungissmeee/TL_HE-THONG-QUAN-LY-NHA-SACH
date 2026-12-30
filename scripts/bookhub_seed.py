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


# Number of rows after file 02 on a new installation, then Table 5.5 in the report.
REPORT_COUNTS = {
    "CA_LAM_VIEC": (120, 122),
    "CHUONG_TRINH_KM": (3, 10),
    "NHA_CUNG_CAP": (5, 10),
    "NHA_XUAT_BAN": (2, 10),
    "NHAN_VIEN": (1, 10),
    "SAN_PHAM": (500, 552),
    "CHI_TIET_VOUCHER": (0, 13),
    "TAC_GIA": (89, 91),
    "THE_LOAI": (34, 34),
    "THUONG_HIEU": (4, 10),
    "DANH_MUC_SACH": (10, 10),
    "SACH": (470, 510),
    "SAN_PHAM_KHAC": (30, 42),
    "THUOC_TG": (555, 595),
    "THUOC_TL": (470, 510),
    "THUOC_DMS": (470, 511),
    "LAMCA": (120, 123),
    "KHACH_HANG": (150, 163),
    "LICH_SU_GOP_KHACH": (0, 10),
    "HOA_DON": (600, 633),
    "CHI_TIET_HOA_DON": (1500, 1573),
    "PHIEU_NHAP": (25, 32),
    "CHI_TIET_PHIEU_NHAP": (500, 547),
    "PHIEU_XUAT": (0, 10),
    "CHI_TIET_PHIEU_XUAT": (0, 10),
    "PHIEU_DOI_TRA": (30, 31),
    "CHI_TIET_DOI_TRA": (30, 31),
    "ANH_SAN_PHAM": (0, 543),
    "TINH_THANH": (1, 34),
    "PHUONG_XA": (1, 3321),
    "DIA_CHI_KHACH_HANG": (150, 154),
    "GIO_HANG": (75, 102),
    "CHI_TIET_GIO_HANG": (225, 238),
    "DON_HANG_ONLINE": (300, 337),
    "CHI_TIET_DON_HANG_ONLINE": (600, 644),
    "LICH_SU_DON_HANG": (1500, 1678),
    "YEU_CAU_HUY_DON": (0, 10),
    "YEU_CAU_TRA_HANG_ONLINE": (0, 20),
    "CHI_TIET_TRA_HANG_ONLINE": (0, 20),
    "TIN_NHAN_HO_TRO": (0, 43),
    "GIU_HANG_DON_HANG": (600, 644),
    "GIAO_DICH_THANH_TOAN": (300, 347),
    "CHI_TIET_VNPAY_QUAY": (0, 10),
    "VAN_DON": (240, 265),
    "LICH_SU_VAN_DON": (975, 1021),
    "GHN_DON_HANG": (0, 12),
    "GHN_VAN_DON": (0, 10),
    "GHN_TRA_HANG": (0, 10),
    "GUI_TRA_HANG_ONLINE": (0, 10),
    "BIEN_BAN_TRA_ONLINE": (0, 19),
    "CHI_TIET_KIEM_TRA_ONLINE": (0, 19),
    "HOAN_TIEN_ONLINE": (0, 19),
    "BOOKHUB_WEB_SESSION": (0, 10),
    "BOOKHUB_CUSTOMER_AUTH_TOKEN": (0, 10),
    "BOOKHUB_STOREFRONT_SESSION": (0, 15),
    "BINH_CHON_SACH": (0, 10),
    "CAP_BINH_CHON": (0, 36),
    "PHIEU_BINH_CHON": (0, 31),
    "VONG_BINH_CHON": (0, 15),
    "NHOM_SAN_PHAM": (0, 21),
    "THANH_VIEN_NHOM": (0, 406),
    "NHAN_SAN_PHAM_SHOP": (0, 10),
}


def report_sql() -> str:
    """Extend a staging demo, validating both the input and the final database."""
    # Table names are fixed source constants, never user input.
    counts = "\n    UNION ALL ".join(
        f"SELECT '{name}', {before}, {after}, COUNT_BIG(*) FROM dbo.{name} WITH (HOLDLOCK)"
        for name, (before, after) in REPORT_COUNTS.items()
    )
    return render("report.sql.in", BEFORE=counts, AFTER=counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Thư mục xuất bên ngoài Git")
    parser.add_argument("--demo", action="store_true", help="Tạo thêm dữ liệu thử nghiệm và bộ mẫu báo cáo")
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(ROOT):
        parser.error("Chọn thư mục ngoài dự án để tránh đưa tài khoản mẫu lên Git.")
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "01_BookHub_DanhMuc_CaiMoi.sql").write_text(catalog_sql(), encoding="utf-8-sig")
    if args.demo:
        report = report_sql()
        sql = demo_sql(getpass("Mật khẩu tài khoản thử nghiệm: "))
        (args.output / "02_BookHub_ThuNghiem_CaiMoi.sql").write_text(sql, encoding="utf-8-sig")
        (args.output / "03_BookHub_BaoCao.sql").write_text(report, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
