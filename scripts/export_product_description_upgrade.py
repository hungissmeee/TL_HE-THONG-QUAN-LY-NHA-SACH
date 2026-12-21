"""Xuất tệp nâng cấp mô tả từ view và thủ tục của bộ cài hiện tại."""
from pathlib import Path
import sys


def upgrade_sql():
    source = Path(__file__).resolve().parents[1] / "database" / "sql_objects.sql"
    sql = source.read_text(encoding="utf-8-sig")

    def definition(name):
        # CREATE OR ALTER phải đứng đầu batch riêng, trong cùng giao dịch nâng cấp.
        start = "CREATE OR ALTER " + name + "\n"
        if sql.count(start) != 1:
            raise ValueError(f"Kiểm tra {name} trong {source.name}")
        batch = start + sql.split(start)[1].split("\nGO\n", 1)[0]
        return batch.replace("'", "''")

    return f"""-- Sao lưu trước khi chạy. Chọn CSDLQLNHASACH trong SSMS và chạy toàn bộ tệp.
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_QuanLy') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_NhanVienKho') IS NULL
   OR COL_LENGTH('dbo.SAN_PHAM','HIEN_THI_ONLINE') IS NULL
   OR COL_LENGTH('dbo.SAN_PHAM','KHOI_LUONG_G') IS NULL
   OR OBJECT_ID('dbo.vw_ThongTinSanPham', 'V') IS NULL
   OR OBJECT_ID('dbo.sp_LuuSanPham', 'P') IS NULL
    THROW 53543, N'Kiểm tra CSDL BookHub và phiên bản quản lý sản phẩm trước khi nâng cấp.', 1;

IF COL_LENGTH('dbo.SAN_PHAM','MO_TA') = -1
   AND COL_LENGTH('dbo.SAN_PHAM','MO_TA_NGAN') IS NULL
   AND COL_LENGTH('dbo.SAN_PHAM','MO_TA_CHI_TIET') IS NULL
BEGIN
    PRINT N'Đã gộp mô tả sản phẩm.';
    RETURN;
END;
IF COL_LENGTH('dbo.SAN_PHAM','MO_TA') IS NOT NULL
   OR COL_LENGTH('dbo.SAN_PHAM','MO_TA_NGAN') IS NULL
   OR COL_LENGTH('dbo.SAN_PHAM','MO_TA_CHI_TIET') IS NULL
    THROW 53544, N'Cấu trúc mô tả sản phẩm không khớp. Chưa thay đổi dữ liệu.', 1;

BEGIN TRY
    BEGIN TRANSACTION;
    ALTER TABLE dbo.SAN_PHAM ADD MO_TA NVARCHAR(MAX) NULL;
    EXEC(N'UPDATE dbo.SAN_PHAM SET MO_TA =
        CASE WHEN NULLIF(LTRIM(RTRIM(MO_TA_NGAN)), N'''') IS NULL THEN MO_TA_CHI_TIET
             WHEN NULLIF(LTRIM(RTRIM(MO_TA_CHI_TIET)), N'''') IS NULL THEN MO_TA_NGAN
             WHEN MO_TA_NGAN COLLATE Latin1_General_100_BIN2 = MO_TA_CHI_TIET THEN MO_TA_CHI_TIET
             ELSE CONVERT(NVARCHAR(MAX), MO_TA_NGAN) + NCHAR(10) + NCHAR(10) + MO_TA_CHI_TIET END;');
    EXEC(N'{definition("VIEW dbo.vw_ThongTinSanPham")}');
    EXEC(N'{definition("PROCEDURE dbo.sp_LuuSanPham")}');
    EXEC(N'GRANT SELECT (MO_TA) ON dbo.SAN_PHAM TO rl_OnlineStoreApi;
           REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (MO_TA) FROM rl_QuanLy;
           REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (MO_TA) FROM rl_NhanVienKho;');
    ALTER TABLE dbo.SAN_PHAM DROP COLUMN MO_TA_NGAN, MO_TA_CHI_TIET;
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python -m scripts.export_product_description_upgrade <duong-dan.sql>")
    Path(sys.argv[1]).write_text(upgrade_sql(), encoding="utf-8-sig")
