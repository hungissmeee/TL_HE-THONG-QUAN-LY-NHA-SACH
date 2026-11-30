/*
    Migration 022 - Replace simple read-only stored procedures with SELECT/View.

    The application now issues parameterized SELECT statements for these
    read-only operations. Business writes, reporting, authorization checks,
    transaction validation, and security metadata remain in stored procedures.
    This migration only removes obsolete read wrappers; it does not change data.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    DROP PROCEDURE IF EXISTS dbo.sp_LayVaiTroNhanVien;
    DROP PROCEDURE IF EXISTS dbo.sp_LayThoiGianMayChu;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachCaDangDienRa;
    DROP PROCEDURE IF EXISTS dbo.sp_ChiTietCaLamViec;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachNhanVienTrongCa;
    DROP PROCEDURE IF EXISTS dbo.sp_LayTenCSDLHienTai;
    DROP PROCEDURE IF EXISTS dbo.sp_ThongTinHoaDon;
    DROP PROCEDURE IF EXISTS dbo.sp_ChiTietDongHoaDon;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachHoaDonDuDieuKienDoiTra;
    DROP PROCEDURE IF EXISTS dbo.sp_ThongTinHoaDonDoiTra;
    DROP PROCEDURE IF EXISTS dbo.sp_ThongTinPhieuDoiTra;
    DROP PROCEDURE IF EXISTS dbo.sp_ChiTietDongDoiTra;
    DROP PROCEDURE IF EXISTS dbo.sp_NhanVienLapPhieuNhap;
    DROP PROCEDURE IF EXISTS dbo.sp_ThongTinPhieuNhap;
    DROP PROCEDURE IF EXISTS dbo.sp_ChiTietPhieuNhap;
    DROP PROCEDURE IF EXISTS dbo.sp_ThongTinNhaCungCap;
    DROP PROCEDURE IF EXISTS dbo.sp_ThongTinNhanVien;
    DROP PROCEDURE IF EXISTS dbo.sp_ThongTinKhuyenMai;
    DROP PROCEDURE IF EXISTS dbo.sp_ThongTinSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_ThongTinSanPhamChoSua;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachTacGiaCuaSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachTheLoaiCuaSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachNhaXuatBanChoSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachThuongHieuChoSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_ChiTietSachSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachTenTacGiaCuaSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachTenTheLoaiCuaSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_ChiTietSanPhamKhac;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachSanPhamXoaMemChoHoan;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachTacGiaChoSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_DanhSachTheLoaiChoSanPham;

    COMMIT TRANSACTION;
    PRINT N'Migration 022 completed: obsolete read-only procedures removed.';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
