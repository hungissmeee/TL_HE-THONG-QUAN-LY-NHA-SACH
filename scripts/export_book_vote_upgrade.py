"""Xuất bản nâng cấp SSMS cho CSDL đã cài BookHub, dùng chung mã SQL với bản cài mới."""
from pathlib import Path
import sys

DATABASE = Path(__file__).resolve().parents[1] / "database"


def section(name, marker="BOOK_VOTE"):
    sql = (DATABASE / name).read_text(encoding="utf-8-sig")
    start, end = f"-- BEGIN {marker}", f"-- END {marker}"
    if sql.count(start) != 1 or sql.count(end) != 1:
        raise ValueError(f"Không tìm được phần bình chọn trong {name}.")
    return sql.split(start)[1].split(end)[0].strip()


def upgrade_sql():
    tables = section("script.sql")
    if not tables.endswith("\nGO") or "\nGO\n" in tables:
        raise ValueError("Các bảng bình chọn cần nằm trong một batch.")
    return f"""-- Chọn đúng CSDLQLNHASACH của BookHub trong SSMS rồi chạy toàn bộ tệp.
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_QuanLy') IS NULL
   OR COL_LENGTH('dbo.SAN_PHAM','HIEN_THI_ONLINE') IS NULL
   OR OBJECT_ID(N'dbo.KHACH_HANG',N'U') IS NULL
   OR (SELECT COUNT(*) FROM sys.tables WHERE schema_id=SCHEMA_ID('dbo')
       AND name IN ('BINH_CHON_SACH','CAP_BINH_CHON','PHIEU_BINH_CHON')) NOT IN (0,3)
BEGIN
    RAISERROR(N'Kiểm tra CSDL BookHub và các bảng bình chọn trước khi nâng cấp.',16,1);
    SET NOEXEC ON;
END;
GO
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
BEGIN TRANSACTION;
IF OBJECT_ID('dbo.BINH_CHON_SACH','U') IS NULL
BEGIN
{tables[:-3]}
END;
IF OBJECT_ID('dbo.VONG_BINH_CHON','U') IS NULL
BEGIN
{section("script.sql", "VOTE_ROUNDS")}
    -- Chỉ biết chính xác ngày mở vòng đầu của các cuộc bình chọn cũ.
    INSERT dbo.VONG_BINH_CHON (MA_CUOC,VONG,BAT_DAU)
        SELECT MA_CUOC,1,NGAY_TAO FROM dbo.BINH_CHON_SACH;
END;
IF COL_LENGTH('dbo.BINH_CHON_SACH','CACH_DONG') IS NULL
BEGIN
    ALTER TABLE dbo.BINH_CHON_SACH ADD {section("script.sql", "VOTE_CLOSURE")};
END;
COMMIT;
GO
{section("sql_objects.sql")}

SET NOEXEC OFF;
GO
"""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python -m scripts.export_book_vote_upgrade <duong-dan.sql>")
    Path(sys.argv[1]).write_text(upgrade_sql(), encoding="utf-8-sig")
