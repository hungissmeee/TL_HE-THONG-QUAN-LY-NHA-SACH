/*
    Migration 020 - Chuyển các truy vấn đọc, lookup và quyền sản phẩm sang SP.
    Chạy sau migration 019_move_employee_reads_to_sql_objects.sql.
    Các Stored Procedure dùng CREATE OR ALTER để có thể chạy lại an toàn.
*/
USE CSDLQLNHASACH;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachSanPhamXoaMemChoHoan
    @MaSanPhamJson NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;

    IF ISJSON(@MaSanPhamJson) <> 1
        THROW 51831, N'Danh sách mã sản phẩm không phải JSON hợp lệ.', 1;

    DECLARE @Codes TABLE (MASP VARCHAR(20) NOT NULL PRIMARY KEY);

    INSERT INTO @Codes (MASP)
    SELECT DISTINCT CONVERT(VARCHAR(20), [value])
    FROM OPENJSON(@MaSanPhamJson)
    WHERE NULLIF(LTRIM(RTRIM([value])), N'') IS NOT NULL;

    SELECT SP.MASP, SP.TENSP
    FROM dbo.SAN_PHAM SP
    INNER JOIN @Codes C ON C.MASP = SP.MASP
    WHERE ISNULL(SP.IS_DELETED, 0) = 1
    ORDER BY SP.TENSP, SP.MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        MASP, TENSP, LOAI_SAN_PHAM, DVT,
        GIANHAP, GIABAN, SLTON, VAT, BARCODE
    FROM dbo.vw_ThongTinSanPham
    WHERE MASP = @MASP AND IS_DELETED = 0;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinSanPhamChoSua
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        MASP, TENSP, DVT, GIANHAP, GIABAN, SLTON, VAT,
        LOAI_SAN_PHAM, ISBN, NAMXB, MANXB,
        NGAYSX, MATH, BARCODE
    FROM dbo.vw_ThongTinSanPham
    WHERE MASP = @MASP AND IS_DELETED = 0;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTacGiaCuaSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT MATG
    FROM dbo.THUOC_TG
    WHERE MASP = @MASP
    ORDER BY MATG;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTheLoaiCuaSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT MATL
    FROM dbo.THUOC_TL
    WHERE MASP = @MASP
    ORDER BY MATL;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhaXuatBanChoSanPham
    @MANXB_DangChon VARCHAR(20) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MANXB, TENNXB, ISNULL(IS_DELETED, 0)
    FROM dbo.NHA_XUAT_BAN
    WHERE ISNULL(IS_DELETED, 0) = 0
       OR (@MANXB_DangChon IS NOT NULL AND MANXB = @MANXB_DangChon)
    ORDER BY TENNXB;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTacGiaChoSanPham
    @SelectedAuthorsJson NVARCHAR(MAX) = N'[]'
AS
BEGIN
    SET NOCOUNT ON;
    IF ISJSON(@SelectedAuthorsJson) <> 1
        THROW 53230, N'Danh sách tác giả đã chọn không phải JSON hợp lệ.', 1;

    SELECT TG.MATG, TG.TENTG, ISNULL(TG.IS_DELETED, 0)
    FROM dbo.TAC_GIA TG
    WHERE ISNULL(TG.IS_DELETED, 0) = 0
       OR EXISTS (
            SELECT 1
            FROM OPENJSON(@SelectedAuthorsJson) J
            WHERE TRY_CONVERT(VARCHAR(20), J.[value]) = TG.MATG
       )
    ORDER BY TG.TENTG;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTheLoaiChoSanPham
    @SelectedGenresJson NVARCHAR(MAX) = N'[]'
AS
BEGIN
    SET NOCOUNT ON;
    IF ISJSON(@SelectedGenresJson) <> 1
        THROW 53231, N'Danh sách thể loại đã chọn không phải JSON hợp lệ.', 1;

    SELECT TL.MATL, TL.TENTL, ISNULL(TL.IS_DELETED, 0)
    FROM dbo.THE_LOAI TL
    WHERE ISNULL(TL.IS_DELETED, 0) = 0
       OR EXISTS (
            SELECT 1
            FROM OPENJSON(@SelectedGenresJson) J
            WHERE TRY_CONVERT(VARCHAR(20), J.[value]) = TL.MATL
       )
    ORDER BY TL.TENTL;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachThuongHieuChoSanPham
    @MATH_DangChon VARCHAR(20) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MATH, TENTH, ISNULL(IS_DELETED, 0)
    FROM dbo.THUONG_HIEU
    WHERE ISNULL(IS_DELETED, 0) = 0
       OR (@MATH_DangChon IS NOT NULL AND MATH = @MATH_DangChon)
    ORDER BY TENTH;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietSachSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT S.ISBN, S.NAMXB, NXB.TENNXB
    FROM dbo.SACH S
    LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
    WHERE S.MASP = @MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTenTacGiaCuaSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT TG.TENTG
    FROM dbo.THUOC_TG TTG
    INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
    WHERE TTG.MASP = @MASP
    ORDER BY TG.TENTG;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTenTheLoaiCuaSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT TL.TENTL
    FROM dbo.THUOC_TL TTL
    INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
    WHERE TTL.MASP = @MASP
    ORDER BY TL.TENTL;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietSanPhamKhac
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT SPK.NGAYSX, TH.TENTH, TH.XUATXU
    FROM dbo.SAN_PHAM_KHAC SPK
    LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
    WHERE SPK.MASP = @MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_QuyenSanPhamHienTai
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
    DECLARE @CanEditSalePrice BIT = 0;

    IF LOWER(@Login) = N'admin'
       OR (
           IS_ROLEMEMBER(N'rl_QuanLy') = 1
           AND EXISTS (
               SELECT 1
               FROM dbo.NHAN_VIEN
               WHERE LOWER(MANV) = LOWER(@Login)
                 AND VAITRO = N'Quản lý'
           )
       )
        SET @CanEditSalePrice = 1;

    SELECT
        CASE WHEN HAS_PERMS_BY_NAME(
            'dbo.sp_LuuSanPham', 'OBJECT', 'EXECUTE'
        ) = 1 THEN 1 ELSE 0 END AS CAN_ADD,
        CASE WHEN HAS_PERMS_BY_NAME(
            'dbo.sp_LuuSanPham', 'OBJECT', 'EXECUTE'
        ) = 1 THEN 1 ELSE 0 END AS CAN_EDIT,
        CASE WHEN HAS_PERMS_BY_NAME(
            'dbo.sp_XoaMemSanPham', 'OBJECT', 'EXECUTE'
        ) = 1 THEN 1 ELSE 0 END AS CAN_DELETE,
        @CanEditSalePrice AS CAN_EDIT_SALE_PRICE;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DuKienMaSanPham
    @KhoaBang BIT = 0
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @LastNumber BIGINT;
    IF @KhoaBang = 1
    BEGIN
        SELECT @LastNumber = COALESCE(
            MAX(TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18))), 0
        )
        FROM dbo.SAN_PHAM WITH (TABLOCKX, HOLDLOCK)
        WHERE UPPER(LEFT(MASP, 2)) = 'SP'
          AND TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18)) IS NOT NULL;
    END
    ELSE
    BEGIN
        SELECT @LastNumber = COALESCE(
            MAX(TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18))), 0
        )
        FROM dbo.SAN_PHAM
        WHERE UPPER(LEFT(MASP, 2)) = 'SP'
          AND TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18)) IS NOT NULL;
    END;

    DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
    DECLARE @Code VARCHAR(20) = 'SP' + CASE
        WHEN LEN(@Number) < 3
            THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
        ELSE @Number
    END;

    IF LEN(@Code) > 20
        THROW 53232, N'Mã sản phẩm vượt quá 20 ký tự.', 1;

    SELECT @Code AS MASP;
END;
GO

-- Quyền truy vấn sản phẩm, lookup và xem trước mã.
GRANT EXECUTE ON dbo.sp_DanhSachSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachSanPham TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinSanPham TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ThongTinSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ThongTinSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinSanPhamChoSua TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinSanPhamChoSua TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTacGiaCuaSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTacGiaCuaSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTheLoaiCuaSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTheLoaiCuaSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachNhaXuatBanChoSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhaXuatBanChoSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTacGiaChoSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTacGiaChoSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTheLoaiChoSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTheLoaiChoSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachThuongHieuChoSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachThuongHieuChoSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ChiTietSachSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietSachSanPham TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ChiTietSachSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ChiTietSachSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DanhSachTenTacGiaCuaSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTenTacGiaCuaSanPham TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachTenTacGiaCuaSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTenTacGiaCuaSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DanhSachTenTheLoaiCuaSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTenTheLoaiCuaSanPham TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachTenTheLoaiCuaSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTenTheLoaiCuaSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ChiTietSanPhamKhac TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietSanPhamKhac TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ChiTietSanPhamKhac TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ChiTietSanPhamKhac TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DuKienMaSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DuKienMaSanPham TO rl_NhanVienKho;
GO
