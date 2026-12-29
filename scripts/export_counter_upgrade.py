"""Bản nâng cấp một bước cho BookHub có nhãn và hạng hội viên (#18 trở đi)."""
import re

from scripts.export_return_pickup_upgrade import DATABASE, object_batches, section


def stock_tables():
    return f"""IF OBJECT_ID(N'dbo.PHIEU_XUAT',N'U') IS NULL AND OBJECT_ID(N'dbo.CHI_TIET_PHIEU_XUAT',N'U') IS NULL
BEGIN
{section('script.sql', 'STOCK_ISSUE_TABLES')}
END;
IF OBJECT_ID(N'dbo.PHIEU_XUAT',N'U') IS NULL OR OBJECT_ID(N'dbo.CHI_TIET_PHIEU_XUAT',N'U') IS NULL
    THROW 51817,N'Kiểm tra cấu trúc hai bảng phiếu xuất.',1;"""


def stock_columns():
    return """IF COL_LENGTH('dbo.PHIEU_XUAT','PHIEN_BAN') IS NULL
    ALTER TABLE dbo.PHIEU_XUAT ADD PHIEN_BAN INT NOT NULL CONSTRAINT DF_PXK_PHIEN_BAN DEFAULT 1 WITH VALUES;
IF COLUMNPROPERTY(OBJECT_ID('dbo.PHIEU_XUAT'),'LY_DO','AllowsNull')=0
BEGIN
    -- Bản cũ để SQL Server tự đặt tên ràng buộc trên cột LY_DO.
    DECLARE @CheckLyDo SYSNAME;
    SELECT @CheckLyDo=name FROM sys.check_constraints
    WHERE parent_object_id=OBJECT_ID('dbo.PHIEU_XUAT') AND is_system_named=1
      AND parent_column_id=COLUMNPROPERTY(parent_object_id,'LY_DO','ColumnId');
    IF @CheckLyDo IS NOT NULL
    BEGIN
        DECLARE @DropCheck NVARCHAR(400)=N'ALTER TABLE dbo.PHIEU_XUAT DROP CONSTRAINT '+QUOTENAME(@CheckLyDo);
        EXEC sys.sp_executesql @DropCheck;
    END;
    ALTER TABLE dbo.PHIEU_XUAT ALTER COLUMN LY_DO NVARCHAR(255) NULL;
END;
IF OBJECT_ID('dbo.CK_PXK_LY_DO','C') IS NULL
    ALTER TABLE dbo.PHIEU_XUAT WITH CHECK ADD CONSTRAINT CK_PXK_LY_DO
        CHECK (LOAI<>'KHAC' OR NULLIF(LTRIM(RTRIM(LY_DO)),N'') IS NOT NULL);"""


def issue_upgrade_sql():
    return f"""-- Sao lưu, dừng API, chọn CSDLQLNHASACH và chạy toàn bộ trong cửa sổ SSMS mới.
-- Giữ phiếu cũ và tồn kho. Có thể chạy lại.
IF @@TRANCOUNT<>0 THROW 51818,N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.',1;
IF DB_NAME()<>N'CSDLQLNHASACH' OR OBJECT_ID('dbo.PHIEU_XUAT','U') IS NULL
   OR OBJECT_ID('dbo.sp_TaoPhieuXuat','P') IS NULL OR OBJECT_ID('dbo.vw_BienDongKho','V') IS NULL
    THROW 51842,N'Cần nâng cấp chức năng xuất kho trước.',1;
SET ANSI_NULLS, QUOTED_IDENTIFIER, XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
{stock_columns()}
{_compile([section("sql_objects.sql", key) for key in ("STOCK_ISSUE", "EDIT_ISSUE")])}
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


def employee_upgrade_sql():
    return f"""-- Sao lưu, chọn CSDLQLNHASACH trong cửa sổ SSMS mới và chạy toàn bộ tệp.
-- Chỉ bổ sung thủ tục sửa họ tên, số điện thoại và quyền thực thi. Có thể chạy lại.
IF @@TRANCOUNT<>0 THROW 51818,N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.',1;
IF DB_NAME()<>N'CSDLQLNHASACH' OR OBJECT_ID('dbo.NHAN_VIEN','U') IS NULL
   OR DATABASE_PRINCIPAL_ID('rl_QuanLy') IS NULL
    THROW 53407,N'Cần chọn cơ sở dữ liệu BookHub có chức năng nhân viên.',1;
SET ANSI_NULLS, QUOTED_IDENTIFIER, XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
{_compile([section("sql_objects.sql", "EMPLOYEE_PROFILE")])}
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


def pos_customer():
    return """IF COL_LENGTH('dbo.KHACH_HANG','TAO_TAI_QUAY') IS NULL
BEGIN
    ALTER TABLE dbo.KHACH_HANG ADD
        TAO_TAI_QUAY BIT NOT NULL CONSTRAINT DF_KH_QUAY DEFAULT 0 WITH VALUES;
    EXEC(N'ALTER TABLE dbo.KHACH_HANG ADD CONSTRAINT CK_KH_QUAY CHECK
        (TAO_TAI_QUAY=0 OR EMAIL IS NOT NULL OR SDT IS NOT NULL);');
END;
IF COL_LENGTH('dbo.HOA_DON','MAKH') IS NULL
    ALTER TABLE dbo.HOA_DON ADD MAKH VARCHAR(20) NULL CONSTRAINT FK_HD_KH REFERENCES dbo.KHACH_HANG(MAKH);
IF COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','MAKH_QUAY') IS NULL
BEGIN
    ALTER TABLE dbo.GIAO_DICH_THANH_TOAN ADD MAKH_QUAY VARCHAR(20) NULL
        CONSTRAINT FK_GDTT_KH_QUAY REFERENCES dbo.KHACH_HANG(MAKH);
    EXEC(N'ALTER TABLE dbo.GIAO_DICH_THANH_TOAN ADD CONSTRAINT CK_GDTT_KH_QUAY CHECK (MAKH_QUAY IS NULL OR MADH IS NULL);');
END;
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID('dbo.HOA_DON') AND name='IX_HD_HOIVIEN')
    EXEC(N'CREATE INDEX IX_HD_HOIVIEN ON dbo.HOA_DON(MAKH,NGAYLAP) WHERE MAKH IS NOT NULL AND TRANGTHAI=1;');"""


def _compile(batches):
    return "\n".join("EXEC(N'" + sql.strip().replace("'", "''") + "');"
                           for sql in re.split(r"(?m)^GO$", "\n".join(batches)) if sql.strip())


def customer_schema():
    fields = section("script.sql", "PENDING_COUNTER_REGISTRATION").rstrip(",")
    log = section("script.sql", "CUSTOMER_MERGE_LOG")
    return f"""IF COL_LENGTH('dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN','MATKHAU_CHO') IS NULL
    ALTER TABLE dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN ADD {fields};
IF OBJECT_ID('dbo.LICH_SU_GOP_KHACH','U') IS NULL
BEGIN
{log}
END;"""


def customer_email_index():
    return """EXEC(N'CREATE UNIQUE INDEX UX_KHACH_HANG_ACCOUNT_EMAIL ON dbo.KHACH_HANG(EMAIL)
           WHERE EMAIL IS NOT NULL WITH (DROP_EXISTING=ON);');"""


def customers_sql():
    sql = _compile([section('sql_objects.sql', 'CUSTOMER_MANAGEMENT')])
    return f"""-- Cài lại trang Khách hàng sau khi đã gộp hồ sơ tại quầy và Shop.
-- Sao lưu và chọn CSDLQLNHASACH trong SSMS. Chỉ cài đối tượng tra cứu và quyền thực thi.
IF @@TRANCOUNT<>0 THROW 51818,N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.',1;
IF DB_NAME()<>N'CSDLQLNHASACH' OR OBJECT_ID('dbo.LICH_SU_GOP_KHACH','U') IS NULL
   OR COL_LENGTH('dbo.HOA_DON','MAKH') IS NULL OR OBJECT_ID('dbo.sp_HoiVienTaiQuay','P') IS NULL
   OR OBJECT_ID('dbo.vw_HoiVien','V') IS NULL OR DATABASE_PRINCIPAL_ID('rl_QuanLy') IS NULL
    THROW 51822,N'Cần chạy BookHub-GopKhachHang.sql trước.',1;
SET ANSI_NULLS, QUOTED_IDENTIFIER, XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
{sql}
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


def shop_history_sql():
    batches = [*object_batches(["vw_HoaDonHoiVien"]), section("sql_objects.sql", "SHOP_ORDER_HISTORY")]
    return f"""-- BookHub từ #24. Sao lưu, chọn CSDLQLNHASACH trong cửa sổ SSMS mới và chạy toàn bộ tệp.
-- Bổ sung lịch sử hai kênh trên Shop. Có thể chạy lại, không thay đổi chứng từ.
IF @@TRANCOUNT<>0 THROW 51818,N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.',1;
IF DB_NAME()<>N'CSDLQLNHASACH' OR OBJECT_ID('dbo.LICH_SU_GOP_KHACH','U') IS NULL
   OR COL_LENGTH('dbo.HOA_DON','MAKH') IS NULL OR COL_LENGTH('dbo.KHACH_HANG','SDT_QUAY') IS NOT NULL
   OR OBJECT_ID('dbo.vw_DanhSachHoaDon','V') IS NULL OR DATABASE_PRINCIPAL_ID('rl_OnlineStoreApi') IS NULL
    THROW 51834,N'Cần nâng cấp bằng BookHub-GopKhachHang.sql trước.',1;
SET ANSI_NULLS, QUOTED_IDENTIFIER, XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
{_compile(batches)}
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


def upgrade_sql():
    batches = list(object_batches([
        "vw_VnpayQuay", "vw_DanhSachHoaDon", "vw_HoiVien", "sp_TaoHoaDon", "sp_IpnVnpayQuay",
        "fn_BienDongSauNhap", "vw_BienDongKho",
    ]))
    batches.extend(section('sql_objects.sql', key) for key in ("POS_MEMBER", "STOCK_ISSUE", "EDIT_ISSUE", "SHOP_LABELS", "CUSTOMER_REGISTRATION"))
    batches.extend(section('sql_objects.sql', key) for key in ("CUSTOMER_MANAGEMENT", "SHOP_ORDER_HISTORY"))
    statements = _compile(batches)
    return f"""-- Từ BookHub #18, #19 hoặc bản đã xếp nhãn. Sao lưu, dừng API, chọn CSDLQLNHASACH và chạy toàn bộ tệp.
-- Giữ nguyên hóa đơn cũ, hồ sơ và nhãn. Không tự gán khách cho chứng từ cũ.
IF @@TRANCOUNT<>0 THROW 51818,N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.',1;
IF DB_NAME()<>N'CSDLQLNHASACH' OR OBJECT_ID(N'dbo.vw_NhanShop',N'V') IS NULL
    OR COL_LENGTH('dbo.CHUONG_TRINH_KM','HANG_AP_DUNG') IS NULL
    OR COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','THAM_CHIEU') IS NULL
    OR OBJECT_ID(N'dbo.vw_SoLuongGiuOnline',N'V') IS NULL
    THROW 51819,N'Cần CSDL BookHub có thanh toán quầy, nhãn Shop và hội viên.',1;

SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
{stock_tables()}
{stock_columns()}
IF COL_LENGTH('dbo.KHACH_HANG','MAKH_SHOP') IS NOT NULL OR COL_LENGTH('dbo.KHACH_HANG','SDT_QUAY') IS NOT NULL
    THROW 51824,N'Bản đã có hội viên tại quầy cần chạy BookHub-GopKhachHang.sql.',1;
{pos_customer()}
{customer_schema()}
{customer_email_index()}
{statements}
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


if __name__ == "__main__":
    (DATABASE.parent / "BookHub-NhanVien.sql").write_text(employee_upgrade_sql(), encoding="utf-8-sig")
    (DATABASE.parent / "BookHub-PhieuXuat.sql").write_text(issue_upgrade_sql(), encoding="utf-8-sig")
    (DATABASE.parent / "BookHub-LichSuDonShop.sql").write_text(shop_history_sql(), encoding="utf-8-sig")
    (DATABASE.parent / "BookHub-KhachHang.sql").write_text(customers_sql(), encoding="utf-8-sig")
    (DATABASE.parent / "BookHub-XuatKhoVaHoiVien.sql").write_text(upgrade_sql(), encoding="utf-8-sig")
