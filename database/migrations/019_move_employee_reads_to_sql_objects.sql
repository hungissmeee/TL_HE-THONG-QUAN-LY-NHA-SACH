/*
    Migration 019 - Chuyển truy vấn nhân viên và metadata tài khoản SQL sang SP.
    Chạy sau migration 018_move_supplier_promotion_reads_to_sql_objects.sql.
    Các Stored Procedure dùng CREATE OR ALTER để hỗ trợ chạy lại an toàn.
*/
USE CSDLQLNHASACH;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DuKienMaNhanVien
    @KhoaBang BIT = 0
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @LastNumber BIGINT;
    IF @KhoaBang = 1
    BEGIN
        SELECT @LastNumber = COALESCE(
            MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANV, 3, 18))), 0
        )
        FROM dbo.NHAN_VIEN WITH (TABLOCKX, HOLDLOCK)
        WHERE UPPER(LEFT(MANV, 2)) = 'NV'
          AND TRY_CONVERT(BIGINT, SUBSTRING(MANV, 3, 18)) IS NOT NULL;
    END
    ELSE
    BEGIN
        SELECT @LastNumber = COALESCE(
            MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANV, 3, 18))), 0
        )
        FROM dbo.NHAN_VIEN
        WHERE UPPER(LEFT(MANV, 2)) = 'NV'
          AND TRY_CONVERT(BIGINT, SUBSTRING(MANV, 3, 18)) IS NOT NULL;
    END;

    DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
    DECLARE @Code VARCHAR(20) = 'NV' + CASE
        WHEN LEN(@Number) < 3
            THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
        ELSE @Number
    END;

    IF LEN(@Code) > 20
        THROW 53601, N'Mã nhân viên vượt quá 20 ký tự.', 1;

    SELECT @Code AS MANV;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhanVienTrongCa
    @MACA INT
AS
BEGIN
    SET NOCOUNT ON;
    SELECT NV.MANV, NV.TENNV, NV.VAITRO, NV.SDT
    FROM dbo.LAMCA LC
    INNER JOIN dbo.NHAN_VIEN NV ON NV.MANV = LC.MANV
    WHERE LC.MACA = @MACA
    ORDER BY NV.MANV;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinNhanVienVaCaHienTai
    @MANV VARCHAR(20),
    @LaAdmin BIT = 0
AS
BEGIN
    SET NOCOUNT ON;

    IF @LaAdmin = 1
    BEGIN
        SELECT
            NV.MANV,
            CASE
                WHEN NV.MANV IS NULL THEN N'Admin'
                ELSE COALESCE(NV.TENNV, NV.MANV)
            END AS TENNV,
            COALESCE(NV.VAITRO, N'Quản trị hệ thống') AS VAITRO,
            CAST(NULL AS INT) AS MACA,
            CAST(NULL AS INT) AS SOCA,
            CAST(NULL AS DATETIME) AS NGAYLAM,
            CAST(NULL AS TIME) AS TGMO,
            CAST(NULL AS TIME) AS TGDONG
        FROM (VALUES (1)) AS V(N)
        LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = @MANV;
        RETURN;
    END;

    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    SELECT TOP (1)
        NV.MANV, NV.TENNV, NV.VAITRO,
        C.MACA, C.SOCA, C.NGAYLAM, C.TGMO, C.TGDONG
    FROM dbo.NHAN_VIEN NV
    INNER JOIN dbo.LAMCA L ON L.MANV = NV.MANV
    INNER JOIN dbo.vw_ThongTinCaLamViec C ON C.MACA = L.MACA
    WHERE NV.MANV = @MANV
      AND C.NGAYLAM_NGAY = CONVERT(DATE, @Now)
      AND @Now >= C.StartAt
      AND @Now < C.EndAt
      AND C.TMCUOICA IS NULL
    ORDER BY C.SOCA;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinQuyenTaiKhoanNhanVien
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        NV.MANV, NV.TENNV, NV.VAITRO, NV.SDT,
        CASE WHEN SP.principal_id IS NOT NULL THEN 1 ELSE 0 END AS ACCOUNT_EXISTS,
        CASE WHEN SP.principal_id IS NOT NULL
                   AND SP.is_disabled = 0 THEN 1 ELSE 0 END AS ACCOUNT_ENABLED
    FROM dbo.NHAN_VIEN NV
    LEFT JOIN sys.server_principals SP
        ON LOWER(SP.name) = LOWER(NV.MANV)
       AND SP.type = 'S'
    WHERE NV.MANV = @MANV;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachVaiTroCSDLNhanVien
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT R.name
    FROM sys.database_role_members DRM
    INNER JOIN sys.database_principals R
        ON R.principal_id = DRM.role_principal_id
    INNER JOIN sys.database_principals U
        ON U.principal_id = DRM.member_principal_id
    WHERE LOWER(U.name) = LOWER(@MANV)
    ORDER BY R.name;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_KiemTraTaiKhoanSQLNhanVien
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        CASE WHEN EXISTS (
            SELECT 1 FROM sys.server_principals WHERE name = @MANV
        ) THEN 1 ELSE 0 END AS SERVER_PRINCIPAL_EXISTS,
        CASE WHEN EXISTS (
            SELECT 1 FROM sys.database_principals WHERE name = @MANV
        ) THEN 1 ELSE 0 END AS DATABASE_PRINCIPAL_EXISTS,
        CASE WHEN EXISTS (
            SELECT 1
            FROM sys.server_principals
            WHERE name = @MANV AND type = 'S'
        ) THEN 1 ELSE 0 END AS SQL_LOGIN_EXISTS,
        (
            SELECT TOP (1) is_disabled
            FROM sys.server_principals
            WHERE name = @MANV AND type = 'S'
        ) AS IS_DISABLED;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_LayTenCSDLHienTai
AS
BEGIN
    SET NOCOUNT ON;
    SELECT DB_NAME() AS DATABASE_NAME;
END;
GO

-- Các vai trò ứng dụng được phép xem hồ sơ nhân viên.
GRANT EXECUTE ON dbo.sp_DanhSachNhanVien TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhanVien TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachNhanVien TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachNhanVien TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinNhanVien TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinNhanVien TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ThongTinNhanVien TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ThongTinNhanVien TO rl_KeToan;
GO
