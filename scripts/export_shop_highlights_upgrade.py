"""Xuất bản cập nhật nhãn Shop từ các định nghĩa dùng khi cài mới."""
from pathlib import Path
import sys


def _section(filename):
    sql = (Path(__file__).resolve().parents[1] / "database" / filename).read_text(encoding="utf-8-sig")
    start, end = "-- BEGIN SHOP_HIGHLIGHTS", "-- END SHOP_HIGHLIGHTS"
    if sql.count(start) != 1 or sql.count(end) != 1:
        raise ValueError(f"Kiểm tra phần nhãn Shop trong {filename}.")
    return sql.split(start)[1].split(end)[0].strip()


def upgrade_sql():
    # Tách batch cho CREATE OR ALTER nhưng giữ toàn bộ cập nhật trong cùng giao dịch.
    batches = _section("sql_objects.sql").split("\nGO")
    objects = "\n".join("EXEC(N'" + sql.strip().replace("'", "''") + "');" for sql in batches if sql.strip())
    return f"""-- Sao lưu, chọn CSDLQLNHASACH trong SSMS và chạy toàn bộ tệp trong cửa sổ mới.
SET XACT_ABORT ON;
SET ANSI_NULLS, QUOTED_IDENTIFIER ON;
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR OBJECT_ID(N'dbo.vw_DonGiaoBaoCao',N'V') IS NULL
   OR OBJECT_ID(N'dbo.THANH_VIEN_NHOM',N'U') IS NULL
   OR OBJECT_ID(N'dbo.BIEN_BAN_TRA_ONLINE',N'U') IS NULL
   OR OBJECT_ID(N'dbo.HOAN_TIEN_ONLINE',N'U') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
    THROW 53543, N'Kiểm tra CSDL BookHub, nhóm sản phẩm và báo cáo đơn đã giao trước khi nâng cấp.', 1;

BEGIN TRY
    BEGIN TRANSACTION;
    IF OBJECT_ID(N'dbo.RA_MAT_SHOP',N'U') IS NULL
    BEGIN
{_section("script.sql")}
        -- Không gán ngày cập nhật giá hoặc ngày nâng cấp cho hàng đã mở bán.
        INSERT dbo.RA_MAT_SHOP(MASP, NGAY_UTC)
        SELECT P.MASP, NULL FROM dbo.SAN_PHAM P WITH (HOLDLOCK)
        WHERE P.HIEN_THI_ONLINE=1 OR EXISTS (
            SELECT 1 FROM dbo.CHI_TIET_DON_HANG_ONLINE C WHERE C.MASP=P.MASP
        );
    END;
{objects}
    COMMIT;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK;
    THROW;
END CATCH;
GO
"""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python -m scripts.export_shop_highlights_upgrade <duong-dan.sql>")
    Path(sys.argv[1]).write_text(upgrade_sql(), encoding="utf-8-sig")
