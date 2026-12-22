"""Xuất bản nâng cấp trả hàng online, có thể kèm thủ tục tự đánh số ca."""
import argparse
from pathlib import Path
import re


DATABASE = Path(__file__).resolve().parents[1] / "database"


def section(filename, name="RETURN_PICKUP"):
    sql = (DATABASE / filename).read_text(encoding="utf-8-sig")
    start, end = f"-- BEGIN {name}", f"-- END {name}"
    if sql.count(start) != 1 or sql.count(end) != 1:
        raise ValueError(f"Kiểm tra phần {name} trong {filename}.")
    return sql.split(start)[1].split(end)[0].strip()


def object_batches(include_shifts):
    sql = (DATABASE / "sql_objects.sql").read_text(encoding="utf-8-sig")
    names = ["fn_BienDongSauNhap", "vw_BienDongKho", "sp_DeXuatNhapHang",
             "sp_BaoCaoLoiNhuanThucTe", "sp_BaoCaoBanTheoKenh", "sp_BaoCaoTraHangOnline"]
    if include_shifts:
        names.append("sp_TaoCa")
    for name in names:
        matches = re.findall(
            rf"^CREATE OR ALTER (?:VIEW|FUNCTION|PROCEDURE) dbo\.{name}\b.*?^GO$",
            sql, flags=re.MULTILINE | re.DOTALL)
        if len(matches) != 1:
            raise ValueError(f"Kiểm tra batch {name} trong sql_objects.sql.")
        yield matches[0]


def upgrade_sql(*, include_shifts=False):
    objects = "\n".join(object_batches(include_shifts))
    return f"""-- Sao lưu, chọn CSDLQLNHASACH trong SSMS và chạy toàn bộ tệp ở cửa sổ mới.
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR OBJECT_ID('dbo.sp_DuyetTraHangOnline','P') IS NULL
   OR OBJECT_ID('dbo.GHN_VAN_DON','U') IS NULL
   OR OBJECT_ID('dbo.vw_ViecCanXuLyDonOnline','V') IS NULL
   OR OBJECT_ID('dbo.fn_MoiTruongGHN','FN') IS NULL
   OR OBJECT_ID('dbo.vw_TongTienDonHangOnline','V') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
   OR (SELECT COUNT(*) FROM sys.tables WHERE schema_id=SCHEMA_ID('dbo')
       AND name IN ('GHN_TRA_HANG','GUI_TRA_HANG_ONLINE')) NOT IN (0,2)
   OR (SELECT COUNT(*) FROM sys.tables WHERE schema_id=SCHEMA_ID('dbo')
       AND name IN ('BIEN_BAN_TRA_ONLINE','CHI_TIET_KIEM_TRA_ONLINE','HOAN_TIEN_ONLINE')) NOT IN (0,3)
BEGIN
    RAISERROR(N'Cần chọn đúng CSDL BookHub đã có chức năng duyệt phiếu trả online và kiểm tra các bảng trả hàng.',16,1);
    SET NOEXEC ON;
END;
GO
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
BEGIN TRANSACTION;
IF OBJECT_ID('dbo.GHN_TRA_HANG','U') IS NULL
BEGIN
{section("script.sql")}
END;
IF COL_LENGTH('dbo.GHN_TRA_HANG','BEN_TRA_PHI') IS NULL
    ALTER TABLE dbo.GHN_TRA_HANG ADD BEN_TRA_PHI VARCHAR(6) NOT NULL DEFAULT 'seller'
        CHECK (BEN_TRA_PHI IN ('seller','buyer'));
IF COL_LENGTH('dbo.GHN_TRA_HANG','MO_PHONG') IS NULL
    ALTER TABLE dbo.GHN_TRA_HANG ADD MO_PHONG BIT NOT NULL DEFAULT 0;
IF OBJECT_ID('dbo.BIEN_BAN_TRA_ONLINE','U') IS NULL
BEGIN
{section("script.sql", "RETURN_SETTLEMENT")}
END;
COMMIT;
GO
{section("sql_objects.sql")}
{section("sql_objects.sql", "FULL_ORDER_RETURN")}
{section("sql_objects.sql", "RETURN_SETTLEMENT")}
{section("sql_objects.sql", "PICKUP_QUEUE")}
{objects}
SET NOEXEC OFF;
GO
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--include-shifts", action="store_true", help="Cập nhật cả sp_TaoCa.")
    args = parser.parse_args()
    args.output.write_text(upgrade_sql(include_shifts=args.include_shifts), encoding="utf-8-sig")
