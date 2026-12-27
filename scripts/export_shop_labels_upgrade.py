"""Xuất bản nâng cấp nhãn từ chính định nghĩa dùng cho cài mới."""
from pathlib import Path
import argparse


def _batches(filename):
    sql = (Path(__file__).resolve().parents[1] / "database" / filename).read_text(encoding="utf-8-sig")
    return sql.split("-- BEGIN SHOP_LABELS\n")[1].split("\n-- END SHOP_LABELS")[0].removesuffix("\nGO").split("\nGO\n")


def _view_upgrade():
    # Biên dịch GRANT sau khi view cũ đã có các cột thứ tự.
    return "\n".join("EXEC(N'" + batch.replace("'", "''") + "');" for batch in _batches("sql_objects.sql"))


def ranking_upgrade_sql():
    return f"""-- BookHub từ PR #18 hoặc #19. Sao lưu và chọn CSDLQLNHASACH trong SSMS.
-- Chỉ cập nhật view nhãn và quyền đọc thứ tự. Có thể chạy lại.
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
IF DB_NAME() <> N'CSDLQLNHASACH'
    OR OBJECT_ID(N'dbo.NHAN_SAN_PHAM_SHOP', N'U') IS NULL
    OR OBJECT_ID(N'dbo.vw_NhanShop', N'V') IS NULL
    THROW 53546, N'Kiểm tra CSDL BookHub. Nếu chưa cài nhãn, dùng BookHub-NhanVaHoiVien.sql.', 1;

BEGIN TRY
    BEGIN TRANSACTION;
{_view_upgrade()}
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


def upgrade_sql():
    from scripts.export_counter_upgrade import pos_customer
    table, write_access = _batches("script.sql")
    objects = (Path(__file__).resolve().parents[1] / "database/sql_objects.sql").read_text(encoding="utf-8-sig")
    updates = []
    for obj in ("VIEW dbo.vw_DanhSachHoaDon", "VIEW dbo.vw_HoiVien", "PROCEDURE dbo.sp_BaoCaoHoiVien", "VIEW dbo.vw_DanhSachKhuyenMai",
                "TRIGGER dbo.trg_KhoaDieuKienKhuyenMai", "PROCEDURE dbo.sp_TraVoucherShop", "PROCEDURE dbo.sp_TaoKhuyenMai"):
        start = objects.index("CREATE OR ALTER " + obj)
        definition = objects[start:objects.index("\nGO\n", start)].replace("'", "''")
        updates.append(f"EXEC(N'{definition}');")
    membership = "\n".join(updates)
    return f"""-- Nhãn Shop, hạng hội viên trong năm và voucher theo hạng. Sao lưu, chọn CSDLQLNHASACH trong SSMS và chạy toàn bộ tệp.
-- Có thể chạy lại. Các ngoại lệ đã lưu được giữ nguyên.
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
IF DB_NAME() <> N'CSDLQLNHASACH'
    OR DATABASE_PRINCIPAL_ID(N'rl_QuanLy') IS NULL
    OR DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
    OR COL_LENGTH('dbo.CHUONG_TRINH_KM','HANG_TOI_THIEU') IS NULL
    OR COL_LENGTH('dbo.THANH_VIEN_NHOM','LA_DAI_DIEN') IS NULL
    OR OBJECT_ID(N'dbo.vw_DonGiaoBaoCao', N'V') IS NULL
    THROW 53545, N'Kiểm tra CSDL BookHub, nhóm sản phẩm và báo cáo đơn giao trước khi chạy.', 1;

BEGIN TRY
    BEGIN TRANSACTION;
    IF COL_LENGTH('dbo.CHUONG_TRINH_KM','HANG_AP_DUNG') IS NULL
        ALTER TABLE dbo.CHUONG_TRINH_KM ADD
            HANG_AP_DUNG TINYINT NOT NULL CONSTRAINT DF_KM_HANG_AP_DUNG DEFAULT 0,
            CONSTRAINT CK_KM_HANG_AP_DUNG CHECK (HANG_AP_DUNG=0 OR
                (HANG_AP_DUNG BETWEEN 1 AND 15 AND HANG_TOI_THIEU=0 AND PHAM_VI IN ('shop','items','shipping')));
{pos_customer()}
{membership}

    IF OBJECT_ID(N'dbo.NHAN_SAN_PHAM_SHOP', N'U') IS NULL
    BEGIN
{table}
    END;
{write_access}
{_view_upgrade()}
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ranking-only", action="store_true", help="Chỉ nâng cấp thứ tự nhãn từ PR #18 hoặc #19")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(ranking_upgrade_sql() if args.ranking_only else upgrade_sql(), encoding="utf-8-sig")
