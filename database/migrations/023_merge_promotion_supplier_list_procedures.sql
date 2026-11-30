/*
    Migration 023 - Merge promotion and supplier lookup list procedures.

    Result columns remain the same for each call mode. Role checks preserve the
    former permissions on the two specialized list procedures.
    Apply only after deploying the application version that calls the new modes.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO
CREATE OR ALTER PROCEDURE dbo.sp_DanhSachKhuyenMai
    @TuKhoa NVARCHAR(200) = NULL,
    @HienThiDaXoa BIT = 0,
    @ChiDangApDung BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');
    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    IF @ChiDangApDung = 1
    BEGIN
        SELECT MAKM, TENKM, TYLEGIAM
        FROM dbo.vw_DanhSachKhuyenMai
        WHERE NGAYBD <= @Now
          AND NGAYKT >= @Now
          AND IS_DELETED = 0
        ORDER BY TENKM;
        RETURN;
    END;

    IF USER_NAME() <> N'admin'
       AND ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'), 0) <> 1
        THROW 52551, N'Chỉ quản lý được phép xem toàn bộ danh sách khuyến mãi.', 1;

    SELECT
        MAKM, TENKM, TYLEGIAM, NGAYBD, NGAYKT,
        IS_DELETED, TRANGTHAI
    FROM dbo.vw_DanhSachKhuyenMai
    WHERE (@HienThiDaXoa = 1 OR IS_DELETED = 0)
      AND (
          @TuKhoa IS NULL
          OR MAKM LIKE N'%' + @TuKhoa + N'%'
          OR TENKM LIKE N'%' + @TuKhoa + N'%'
      )
    ORDER BY
        CASE WHEN IS_DELETED = 0 THEN 0 ELSE 1 END,
        NGAYBD DESC, MAKM DESC;
END;
GO
CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhaCungCap
    @TuKhoa NVARCHAR(200) = NULL,
    @HienThiNgung BIT = 0,
    @ChiChoPhieuNhap BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    IF @ChiChoPhieuNhap = 1
    BEGIN
        IF USER_NAME() <> N'admin'
           AND ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'), 0) <> 1
           AND ISNULL(IS_ROLEMEMBER(N'rl_NhanVienKho'), 0) <> 1
            THROW 52552, N'Không có quyền xem nhà cung cấp cho phiếu nhập.', 1;

        SELECT MANCC, TENNCC
        FROM dbo.NHA_CUNG_CAP
        WHERE ISNULL(IS_DELETED, 0) = 0
        ORDER BY TENNCC, MANCC;
        RETURN;
    END;

    SELECT
        MANCC, TENNCC, SDT, DIACHI, MST, IS_DELETED
    FROM dbo.NHA_CUNG_CAP
    WHERE (@HienThiNgung = 1 OR ISNULL(IS_DELETED, 0) = 0)
      AND (
          @TuKhoa IS NULL
          OR MANCC LIKE N'%' + @TuKhoa + N'%'
          OR TENNCC LIKE N'%' + @TuKhoa + N'%'
          OR SDT LIKE N'%' + @TuKhoa + N'%'
          OR DIACHI LIKE N'%' + @TuKhoa + N'%'
          OR MST LIKE N'%' + @TuKhoa + N'%'
      )
    ORDER BY
        CASE WHEN ISNULL(IS_DELETED, 0) = 0 THEN 0 ELSE 1 END,
        TENNCC, MANCC;
END;
GO
GRANT EXECUTE ON dbo.sp_DanhSachKhuyenMai TO rl_ThuNgan;
GO
DROP PROCEDURE IF EXISTS dbo.sp_DanhSachKhuyenMaiDangApDung;
DROP PROCEDURE IF EXISTS dbo.sp_DanhSachNhaCungCapChoPhieuNhap;
GO
