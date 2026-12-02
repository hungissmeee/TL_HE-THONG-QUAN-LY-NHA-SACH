/*
    Migration 018 - Đưa phân hệ khuyến mãi và nhà cung cấp về View/Stored Procedure.
    Chạy sau migration 017_move_import_reads_to_sql_objects.sql.
    Cũng có thể chạy sau bản migration 010 mới nhất; các đối tượng dùng CREATE OR ALTER.
*/
USE CSDLQLNHASACH;
GO

CREATE OR ALTER VIEW dbo.vw_DanhSachKhuyenMai
AS
SELECT
    KM.MAKM, KM.TENKM, KM.TYLEGIAM, KM.NGAYBD, KM.NGAYKT,
    ISNULL(KM.IS_DELETED, 0) AS IS_DELETED,
    CASE
        WHEN ISNULL(KM.IS_DELETED, 0) = 1 THEN N'Đã xóa'
        WHEN KM.NGAYBD > SYSDATETIME() THEN N'Sắp diễn ra'
        WHEN KM.NGAYKT < SYSDATETIME() THEN N'Đã kết thúc'
        ELSE N'Đang áp dụng'
    END AS TRANGTHAI
FROM dbo.CHUONG_TRINH_KM KM;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachKhuyenMaiDangApDung
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    SELECT MAKM, TENKM, TYLEGIAM
    FROM dbo.vw_DanhSachKhuyenMai
    WHERE NGAYBD <= @Now
      AND NGAYKT >= @Now
      AND IS_DELETED = 0
    ORDER BY TENKM;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_KiemTraQuyenQuanLyDoiTra
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT CAST(
        CASE
            WHEN USER_NAME() = N'admin' THEN 1
            WHEN IS_ROLEMEMBER(N'rl_QuanLy') = 1
             AND EXISTS (
                 SELECT 1
                 FROM dbo.NHAN_VIEN
                 WHERE MANV = USER_NAME()
                   AND MANV = @MANV
                   AND VAITRO = N'Quản lý'
             )
            THEN 1 ELSE 0
        END AS BIT
    ) AS IS_MANAGER;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachKhuyenMaiDangApDung
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    SELECT MAKM, TENKM, TYLEGIAM
    FROM dbo.vw_DanhSachKhuyenMai
    WHERE NGAYBD <= @Now
      AND NGAYKT >= @Now
      AND IS_DELETED = 0
    ORDER BY TENKM;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinKhuyenMai
    @MAKM VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        MAKM, TENKM, TYLEGIAM, NGAYBD, NGAYKT,
        IS_DELETED, TRANGTHAI
    FROM dbo.vw_DanhSachKhuyenMai
    WHERE MAKM = @MAKM;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DuKienMaKhuyenMai
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @LastNumber BIGINT;
    SELECT @LastNumber = COALESCE(
        MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAKM, 3, 18))), 0
    )
    FROM dbo.CHUONG_TRINH_KM WITH (TABLOCKX, HOLDLOCK)
    WHERE UPPER(LEFT(MAKM, 2)) = 'KM'
      AND TRY_CONVERT(BIGINT, SUBSTRING(MAKM, 3, 18)) IS NOT NULL;

    DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
    DECLARE @Code VARCHAR(20) = 'KM' + CASE
        WHEN LEN(@Number) < 6
            THEN REPLICATE('0', 6 - LEN(@Number)) + @Number
        ELSE @Number
    END;

    IF LEN(@Code) > 20
        THROW 52501, N'Mã khuyến mãi vượt quá 20 ký tự.', 1;

    SELECT @Code AS MAKM;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhaCungCapChoPhieuNhap
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MANCC, TENNCC
    FROM dbo.NHA_CUNG_CAP
    WHERE ISNULL(IS_DELETED, 0) = 0
    ORDER BY TENNCC, MANCC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinNhaCungCap
    @MANCC VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MANCC, TENNCC, SDT, DIACHI, MST, ISNULL(IS_DELETED, 0)
    FROM dbo.NHA_CUNG_CAP
    WHERE MANCC = @MANCC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DuKienMaNhaCungCap
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @LastNumber BIGINT;
    SELECT @LastNumber = COALESCE(
        MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANCC, 4, 17))), 0
    )
    FROM dbo.NHA_CUNG_CAP
    WHERE UPPER(LEFT(MANCC, 3)) = 'NCC'
      AND TRY_CONVERT(BIGINT, SUBSTRING(MANCC, 4, 17)) IS NOT NULL;

    DECLARE @Number VARCHAR(17) = CONVERT(VARCHAR(17), @LastNumber + 1);
    DECLARE @Code VARCHAR(20) = 'NCC' + CASE
        WHEN LEN(@Number) < 3
            THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
        ELSE @Number
    END;

    IF LEN(@Code) > 20
        THROW 52502, N'Mã nhà cung cấp đã vượt quá 20 ký tự.', 1;

    SELECT @Code AS MANCC;
END;
GO

-- Quyền cho các View/Stored Procedure mới.
GRANT SELECT ON dbo.vw_DanhSachKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_KiemTraQuyenQuanLy TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DuKienMaKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinNhaCungCap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinNhaCungCap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ThongTinNhaCungCap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DuKienMaNhaCungCap TO rl_QuanLy;
GO
