/*
    Migration 021 - Chuyển danh mục dùng chung sang Stored Procedure.
    Chạy sau migration 020_move_product_reads_to_sql_objects.sql.
    Danh sách loại danh mục được whitelist cố định trong SQL Server.
*/
USE CSDLQLNHASACH;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachDanhMuc
    @Loai VARCHAR(20),
    @TuKhoa NVARCHAR(200) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    IF @Loai = 'authors'
    BEGIN
        SELECT MATG, TENTG
        FROM dbo.TAC_GIA
        WHERE ISNULL(IS_DELETED, 0) = 0
          AND (@TuKhoa IS NULL OR MATG LIKE N'%' + @TuKhoa + N'%'
               OR TENTG LIKE N'%' + @TuKhoa + N'%')
        ORDER BY MATG;
        RETURN;
    END;

    IF @Loai = 'genres'
    BEGIN
        SELECT MATL, TENTL
        FROM dbo.THE_LOAI
        WHERE ISNULL(IS_DELETED, 0) = 0
          AND (@TuKhoa IS NULL OR MATL LIKE N'%' + @TuKhoa + N'%'
               OR TENTL LIKE N'%' + @TuKhoa + N'%')
        ORDER BY MATL;
        RETURN;
    END;

    IF @Loai = 'publishers'
    BEGIN
        SELECT MANXB, TENNXB, DIACHI
        FROM dbo.NHA_XUAT_BAN
        WHERE ISNULL(IS_DELETED, 0) = 0
          AND (@TuKhoa IS NULL OR MANXB LIKE N'%' + @TuKhoa + N'%'
               OR TENNXB LIKE N'%' + @TuKhoa + N'%'
               OR DIACHI LIKE N'%' + @TuKhoa + N'%')
        ORDER BY MANXB;
        RETURN;
    END;

    IF @Loai = 'brands'
    BEGIN
        SELECT MATH, TENTH, XUATXU
        FROM dbo.THUONG_HIEU
        WHERE ISNULL(IS_DELETED, 0) = 0
          AND (@TuKhoa IS NULL OR MATH LIKE N'%' + @TuKhoa + N'%'
               OR TENTH LIKE N'%' + @TuKhoa + N'%'
               OR XUATXU LIKE N'%' + @TuKhoa + N'%')
        ORDER BY MATH;
        RETURN;
    END;

    THROW 53701, N'Loại danh mục không hợp lệ.', 1;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DuKienMaDanhMuc
    @Loai VARCHAR(20),
    @KhoaBang BIT = 0
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @Prefix VARCHAR(3);
    DECLARE @LastNumber BIGINT = 0;

    IF @Loai = 'authors'
    BEGIN
        SET @Prefix = 'TG';
        IF @KhoaBang = 1
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18))), 0)
            FROM dbo.TAC_GIA WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MATG, 2)) = 'TG'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18)) IS NOT NULL;
        ELSE
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18))), 0)
            FROM dbo.TAC_GIA
            WHERE UPPER(LEFT(MATG, 2)) = 'TG'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18)) IS NOT NULL;
    END
    ELSE IF @Loai = 'genres'
    BEGIN
        SET @Prefix = 'TL';
        IF @KhoaBang = 1
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATL, 3, 18))), 0)
            FROM dbo.THE_LOAI WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MATL, 2)) = 'TL'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATL, 3, 18)) IS NOT NULL;
        ELSE
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATL, 3, 18))), 0)
            FROM dbo.THE_LOAI
            WHERE UPPER(LEFT(MATL, 2)) = 'TL'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATL, 3, 18)) IS NOT NULL;
    END
    ELSE IF @Loai = 'publishers'
    BEGIN
        SET @Prefix = 'NXB';
        IF @KhoaBang = 1
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANXB, 4, 17))), 0)
            FROM dbo.NHA_XUAT_BAN WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MANXB, 3)) = 'NXB'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MANXB, 4, 17)) IS NOT NULL;
        ELSE
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANXB, 4, 17))), 0)
            FROM dbo.NHA_XUAT_BAN
            WHERE UPPER(LEFT(MANXB, 3)) = 'NXB'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MANXB, 4, 17)) IS NOT NULL;
    END
    ELSE IF @Loai = 'brands'
    BEGIN
        SET @Prefix = 'TH';
        IF @KhoaBang = 1
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATH, 3, 18))), 0)
            FROM dbo.THUONG_HIEU WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MATH, 2)) = 'TH'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATH, 3, 18)) IS NOT NULL;
        ELSE
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATH, 3, 18))), 0)
            FROM dbo.THUONG_HIEU
            WHERE UPPER(LEFT(MATH, 2)) = 'TH'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATH, 3, 18)) IS NOT NULL;
    END
    ELSE
        THROW 53702, N'Loại danh mục không hợp lệ.', 1;

    DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
    DECLARE @Code VARCHAR(20) = @Prefix + CASE
        WHEN LEN(@Number) < 3
            THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
        ELSE @Number
    END;

    IF LEN(@Code) > 20
        THROW 53703, N'Mã danh mục vượt quá 20 ký tự.', 1;

    SELECT @Code AS MA;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_QuyenXoaMemDanhMuc
AS
BEGIN
    SET NOCOUNT ON;
    SELECT CASE WHEN HAS_PERMS_BY_NAME(
        'dbo.sp_XoaMemDanhMuc', 'OBJECT', 'EXECUTE'
    ) = 1 THEN 1 ELSE 0 END AS CAN_SOFT_DELETE;
END;
GO

-- Quyền đọc danh mục, sinh mã dự kiến và kiểm tra quyền xóa mềm.
GRANT EXECUTE ON dbo.sp_DanhSachDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachDanhMuc TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachDanhMuc TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachDanhMuc TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DuKienMaDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DuKienMaDanhMuc TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_QuyenXoaMemDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_QuyenXoaMemDanhMuc TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_QuyenXoaMemDanhMuc TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_QuyenXoaMemDanhMuc TO rl_KeToan;
GO
