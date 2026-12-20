"""Xuất nâng cấp vận đơn ngược từ cùng các batch SQL với bản cài mới."""
from pathlib import Path
import sys


def section(filename, name="RETURN_PICKUP"):
    path = Path(__file__).resolve().parents[1] / "database" / filename
    sql = path.read_text(encoding="utf-8-sig")
    start, end = f"-- BEGIN {name}", f"-- END {name}"
    if sql.count(start) != 1 or sql.count(end) != 1:
        raise ValueError(f"Kiểm tra phần {name} trong {filename}.")
    return sql.split(start)[1].split(end)[0].strip()


def upgrade_sql():
    return f"""-- Sao lưu, chọn CSDLQLNHASACH trong SSMS và chạy toàn bộ tệp ở cửa sổ mới.
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR OBJECT_ID('dbo.sp_DuyetTraHangOnline','P') IS NULL
   OR OBJECT_ID('dbo.GHN_VAN_DON','U') IS NULL
   OR OBJECT_ID('dbo.vw_ViecCanXuLyDonOnline','V') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
   OR (SELECT COUNT(*) FROM sys.tables WHERE schema_id=SCHEMA_ID('dbo')
       AND name IN ('GHN_TRA_HANG','GUI_TRA_HANG_ONLINE')) NOT IN (0,2)
BEGIN
    RAISERROR(N'Cần chọn đúng CSDL BookHub đã có chức năng duyệt phiếu trả online.',16,1);
    SET NOEXEC ON;
END;
GO
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
IF OBJECT_ID('dbo.GHN_TRA_HANG','U') IS NULL
BEGIN
    BEGIN TRANSACTION;
{section("script.sql")}
    COMMIT;
END;
GO
{section("sql_objects.sql")}
{section("sql_objects.sql", "PICKUP_QUEUE")}
SET NOEXEC OFF;
GO
"""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python -m scripts.export_return_pickup_upgrade <duong-dan.sql>")
    Path(sys.argv[1]).write_text(upgrade_sql(), encoding="utf-8-sig")
