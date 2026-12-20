"""Xuất nâng cấp nhóm và ảnh sản phẩm từ cùng lược đồ với bản cài mới."""
from pathlib import Path
import sys


def upgrade_sql():
    database = Path(__file__).resolve().parents[1] / "database"

    def section(name, source="script.sql"):
        sql = (database / source).read_text(encoding="utf-8-sig")
        start, end = f"-- BEGIN {name}", f"-- END {name}"
        if sql.count(start) != 1 or sql.count(end) != 1:
            raise ValueError(f"Kiểm tra phần {name} trong database/{source}.")
        return sql.split(start)[1].split(end)[0].strip()

    definition, access = section("PRODUCT_SORT", "sql_objects.sql").split("\nGO\n")
    # CREATE FUNCTION phải là câu lệnh đầu tiên trong batch của nó.
    create_sort_key = definition.replace("'", "''")
    return f"""-- Sao lưu và chọn CSDLQLNHASACH trong SSMS. Chạy toàn bộ tệp trong cửa sổ mới.
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_QuanLy') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_NhanVienKho') IS NULL
   OR COL_LENGTH('dbo.SAN_PHAM','HIEN_THI_ONLINE') IS NULL
   OR COL_LENGTH('dbo.ANH_SAN_PHAM','LA_ANH_DAI_DIEN') IS NULL
   OR (SELECT COUNT(*) FROM sys.tables WHERE schema_id=SCHEMA_ID('dbo')
       AND name IN ('NHOM_SAN_PHAM','THANH_VIEN_NHOM')) NOT IN (0,2)
    THROW 53542, N'Kiểm tra CSDL BookHub và các bảng nhóm sản phẩm trước khi nâng cấp.', 1;

BEGIN TRANSACTION;
IF OBJECT_ID('dbo.NHOM_SAN_PHAM','U') IS NULL
BEGIN
{section("PRODUCT_GROUPS")}
END
ELSE IF COL_LENGTH('dbo.NHOM_SAN_PHAM','MO_TA') IS NULL
    ALTER TABLE dbo.NHOM_SAN_PHAM ADD MO_TA NVARCHAR(4000) NULL;
-- Nhóm cũ giữ nguyên THUTU. Khi chưa chọn sao, dùng thành viên hiển thị đầu tiên.
IF COL_LENGTH('dbo.THANH_VIEN_NHOM','LA_DAI_DIEN') IS NULL
    ALTER TABLE dbo.THANH_VIEN_NHOM ADD LA_DAI_DIEN BIT NOT NULL
        CONSTRAINT DF_THANH_VIEN_NHOM_DAI_DIEN DEFAULT (0) WITH VALUES;
IF NOT EXISTS (
    SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID('dbo.THANH_VIEN_NHOM')
        AND name='UX_THANH_VIEN_NHOM_DAI_DIEN'
)
    EXEC(N'{section("GROUP_COVER_INDEX")}');
{section("PRODUCT_GROUP_ACCESS")}

EXEC(N'{create_sort_key}');
{access}

-- MASP được lặp ở ảnh thường. Mỗi sản phẩm có tối đa một ảnh đại diện.
IF NOT EXISTS (
    SELECT 1 FROM sys.indexes I
    WHERE I.object_id=OBJECT_ID('dbo.ANH_SAN_PHAM') AND I.name='UX_ANH_SAN_PHAM_DAI_DIEN'
      AND I.is_unique=1 AND I.has_filter=1 AND I.is_disabled=0
      AND INDEX_COL('dbo.ANH_SAN_PHAM', I.index_id, 1)='MASP'
      AND INDEX_COL('dbo.ANH_SAN_PHAM', I.index_id, 2)='LA_ANH_DAI_DIEN'
)
BEGIN
    DROP INDEX IF EXISTS UX_ANH_SAN_PHAM_DAI_DIEN ON dbo.ANH_SAN_PHAM;
{section("COVER_INDEX")}
END;
COMMIT TRANSACTION;
GO
"""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python -m scripts.export_product_groups_upgrade <duong-dan.sql>")
    Path(sys.argv[1]).write_text(upgrade_sql(), encoding="utf-8-sig")
