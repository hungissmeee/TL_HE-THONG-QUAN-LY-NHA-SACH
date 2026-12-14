/*
    Migration 024 - Move remaining simple read queries to application repositories.

    The application version using parameterized SELECT statements must be deployed
    before this migration is applied. This migration removes obsolete read wrappers
    only; it does not modify business data or write permissions.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

BEGIN TRY
    BEGIN TRANSACTION;

    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachNhanVienBaoCao;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachDanhMuc;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachHoaDon;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachPhieuNhap;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachPhieuDoiTra;
    DROP PROCEDURE IF EXISTS dbo.sp_DongHangHoaDonDoiTra;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachKhuyenMai;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachCaNhanVien;
    DROP PROCEDURE IF EXISTS dbo.sp_TomTatCaLamViecQuanLy;
    DROP PROCEDURE IF EXISTS dbo.sp_LichSuCaLamViec;
    DROP PROCEDURE IF EXISTS dbo.sp_ThongTinNhanVienVaCaHienTai;

    COMMIT TRANSACTION;
    PRINT N'Migration 024 completed: read-only query procedures removed.';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
