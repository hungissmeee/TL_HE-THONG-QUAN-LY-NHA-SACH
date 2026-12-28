"""Xuất bản nâng cấp thanh toán và bản riêng cho các thủ tục báo cáo chứng từ."""
from scripts.export_return_pickup_upgrade import DATABASE, object_batches, section


def _batch(sql):
    # Compile after the preceding schema changes. A compile error here is
    # catchable by the outer TRY, so SSMS cannot continue with half a migration.
    return "EXEC sys.sp_executesql N'" + sql.strip().replace("'", "''") + "';"


def upgrade_sql():
    from scripts.export_counter_upgrade import pos_customer
    objects = "\n".join(_batch(batch.removesuffix("GO")) for batch in object_batches([
        "vw_GiaoDichShop", "vw_VnpayQuay",
        "vw_SoLuongGiuOnline", "vw_DanhSachHoaDon", "sp_CapMaHoaDon",
        "sp_TaoHoaDon", "sp_GiaoDichVnpayQuay", "sp_IpnVnpayQuay",
        "vw_ThuHoaDonTaiQuay", "vw_PhieuTraTheoCa", "vw_ChungTuBanTaiQuay",
        "sp_BaoCaoBanHangNgay", "sp_BaoCaoDoanhSoTheoKy", "sp_BaoCaoDongTien",
        "sp_ThongKeDoanhThu", "sp_BaoCaoDoanhThuTheoCa", "sp_BaoCaoDoanhSoNhanVien",
        "sp_BaoCaoCaLamViec", "sp_BaoCaoVnpayQuay",
    ]))
    fields = section("script.sql", "GDTT_POS_FIELDS").rstrip(",")
    rules = section("script.sql", "GDTT_POS_RULES")
    indexes = section("script.sql", "GDTT_POS_INDEXES")
    items = section("script.sql", "GDTT_POS_ITEMS")
    migrate = """
        IF EXISTS (SELECT 1 FROM dbo.VNPAY_TAI_QUAY V JOIN dbo.GIAO_DICH_THANH_TOAN G
                   ON G.PHUONG_THUC='VNPAY' AND G.MA_GIAO_DICH_NCC=V.MA_GIAO_DICH)
            THROW 54032, N'Trùng số giao dịch VNPAY giữa Shop và quầy. Đối soát trước khi nâng cấp.', 1;
        DECLARE @SoGD BIGINT=(SELECT COUNT_BIG(*) FROM dbo.VNPAY_TAI_QUAY);
        INSERT dbo.GIAO_DICH_THANH_TOAN
            (MADH, PHUONG_THUC, MA_GIAO_DICH_NCC, SOTIEN, TRANGTHAI, NGAYTAO, NGAYCAPNHAT,
             MAHD, THAM_CHIEU, TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, HAN_GIU)
        SELECT NULL, 'VNPAY', MA_GIAO_DICH, SOTIEN, TRANGTHAI, NGAY_TAO, NGAY_IPN,
               MAHD, THAM_CHIEU, TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, HAN_GIU
        FROM dbo.VNPAY_TAI_QUAY;
        IF ROWCOUNT_BIG() <> @SoGD THROW 54033, N'Chưa chuyển đủ giao dịch quầy.', 1;

        INSERT #DongQuay (MATT, MASP, SOLUONG, DONGIA, VAT)
        SELECT G.MATT, C.MASP, C.SOLUONG, C.DONGIA, C.VAT
        FROM dbo.CHI_TIET_VNPAY_QUAY C JOIN dbo.GIAO_DICH_THANH_TOAN G ON G.THAM_CHIEU=C.THAM_CHIEU;
        IF (SELECT COUNT_BIG(*) FROM #DongQuay) <> (SELECT COUNT_BIG(*) FROM dbo.CHI_TIET_VNPAY_QUAY)
            THROW 54034, N'Chưa chuyển đủ chi tiết giỏ hàng tại quầy.', 1;
        DROP TABLE dbo.CHI_TIET_VNPAY_QUAY;
        DROP TABLE dbo.VNPAY_TAI_QUAY;
    """
    return f"""-- Sao lưu CSDL, dừng API, chọn CSDLQLNHASACH và chạy cả tệp trong cửa sổ SSMS mới.
-- Tệp XÓA nhật ký chỉnh sửa khuyến mãi. Chương trình, voucher và chứng từ được giữ lại.
-- Hóa đơn lập trước khi có cột PHUONG_THUC được ghi nhận là tiền mặt.
IF @@TRANCOUNT <> 0 THROW 54031, N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.', 1;
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR OBJECT_ID('dbo.sp_TaoHoaDon','P') IS NULL
   OR OBJECT_ID('dbo.vw_ThongTinCaLamViec','V') IS NULL
   OR OBJECT_ID('dbo.vw_SoLuongGiuOnline','V') IS NULL
   OR COL_LENGTH('dbo.CHUONG_TRINH_KM','DON_TOI_THIEU') IS NULL
   OR COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','MATT') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
    THROW 54031, N'Cần chọn đúng CSDL BookHub đã có ca, voucher và thanh toán Shop.', 1;

SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
    IF COL_LENGTH('dbo.HOA_DON','PHUONG_THUC') IS NULL
        ALTER TABLE dbo.HOA_DON ADD PHUONG_THUC VARCHAR(20) NOT NULL
            CONSTRAINT DF_HD_PHUONG_THUC DEFAULT 'TIEN_MAT' WITH VALUES
            CONSTRAINT CK_HD_PHUONG_THUC CHECK (PHUONG_THUC IN ('TIEN_MAT','CHUYEN_KHOAN'));

    IF COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','THAM_CHIEU') IS NULL
    BEGIN
        IF (SELECT COUNT(*) FROM sys.tables WHERE schema_id=SCHEMA_ID('dbo')
            AND name IN ('VNPAY_TAI_QUAY','CHI_TIET_VNPAY_QUAY')) NOT IN (0,2)
            THROW 54031, N'Thiếu bảng thanh toán hoặc chi tiết quầy cũ.', 1;
        -- Giữ nguyên khóa MATT của Shop và mọi liên kết hoàn tiền.
        ALTER TABLE dbo.GIAO_DICH_THANH_TOAN DROP CONSTRAINT CK_GDTT_TRANGTHAI, FK_GDTT_DON_HANG;
        DROP INDEX IX_GDTT_MADH_NGAYTAO ON dbo.GIAO_DICH_THANH_TOAN;
        ALTER TABLE dbo.GIAO_DICH_THANH_TOAN ALTER COLUMN MADH VARCHAR(24) NULL;
        ALTER TABLE dbo.GIAO_DICH_THANH_TOAN ADD {fields};
        ALTER TABLE dbo.GIAO_DICH_THANH_TOAN WITH CHECK ADD CONSTRAINT FK_GDTT_DON_HANG
            FOREIGN KEY (MADH) REFERENCES dbo.DON_HANG_ONLINE(MADH);
        CREATE INDEX IX_GDTT_MADH_NGAYTAO ON dbo.GIAO_DICH_THANH_TOAN(MADH, NGAYTAO DESC);
        {_batch("ALTER TABLE dbo.GIAO_DICH_THANH_TOAN WITH CHECK ADD " + rules + ";")}
        {_batch(indexes)}
        CREATE TABLE #DongQuay(MATT BIGINT, MASP VARCHAR(20), SOLUONG INT, DONGIA DECIMAL(15,2), VAT DECIMAL(5,2));
        IF OBJECT_ID('dbo.VNPAY_TAI_QUAY','U') IS NOT NULL
        BEGIN
            {_batch(migrate)}
        END;
        {_batch(items)}
        {_batch("INSERT dbo.CHI_TIET_VNPAY_QUAY (MATT,MASP,SOLUONG,DONGIA,VAT) SELECT MATT,MASP,SOLUONG,DONGIA,VAT FROM #DongQuay;")}
        DROP TABLE #DongQuay;
    END;
    IF COL_LENGTH('dbo.CHI_TIET_VNPAY_QUAY','MATT') IS NULL OR OBJECT_ID('dbo.VNPAY_TAI_QUAY','U') IS NOT NULL
        THROW 54031, N'Cấu trúc thanh toán chưa đồng nhất.', 1;

    REVOKE SELECT, INSERT, UPDATE ON dbo.GIAO_DICH_THANH_TOAN FROM rl_OnlineStoreApi;
    REVOKE SELECT ON dbo.GIAO_DICH_THANH_TOAN FROM rl_QuanLy, rl_NhanVienKho;
    REVOKE UPDATE (TRANGTHAI, NGAYCAPNHAT) ON dbo.GIAO_DICH_THANH_TOAN FROM rl_QuanLy;

{pos_customer()}
{objects}
{_batch(section('sql_objects.sql', 'POS_GRANTS'))}

    DROP TRIGGER IF EXISTS dbo.trg_NhatKyMatHangVoucher, dbo.trg_NhatKyKhuyenMai;
    DROP TABLE IF EXISTS dbo.NHAT_KY_KHUYEN_MAI;
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


def report_upgrade_sql():
    procedures = ("sp_BaoCaoBanHangNgay", "sp_BaoCaoChiTietDoiTra", "sp_BaoCaoChiTietNhap")
    batches = "\n".join(_batch(sql.removesuffix("GO")) for sql in object_batches(procedures))
    return f"""-- Chọn CSDLQLNHASACH trong SSMS và chạy toàn bộ tệp.
-- Chỉ cập nhật ba thủ tục đọc báo cáo. Giữ nguyên bảng, chứng từ và quyền hiện có.
IF @@TRANCOUNT <> 0 THROW 54035, N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.', 1;
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR OBJECT_ID(N'dbo.vw_ChungTuBanTaiQuay', N'V') IS NULL
   OR COL_LENGTH(N'dbo.PHIEU_NHAP', N'SHDNCC') IS NULL
   OR OBJECT_ID(N'dbo.sp_BaoCaoBanHangNgay', N'P') IS NULL
   OR OBJECT_ID(N'dbo.sp_BaoCaoChiTietDoiTra', N'P') IS NULL
   OR OBJECT_ID(N'dbo.sp_BaoCaoChiTietNhap', N'P') IS NULL
    THROW 54035, N'Cần chọn đúng CSDL BookHub đã có báo cáo và thanh toán tại quầy.', 1;

SET ANSI_NULLS, QUOTED_IDENTIFIER ON;
SET XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
{batches}
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


if __name__ == "__main__":
    (DATABASE.parent / "BookHub-ThanhToan.sql").write_text(upgrade_sql(), encoding="utf-8-sig")
    (DATABASE.parent / "BookHub-BaoCao.sql").write_text(report_upgrade_sql(), encoding="utf-8-sig")
