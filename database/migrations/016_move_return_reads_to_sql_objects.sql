/*
    Migration 016 - Chuyển truy vấn đọc và xác thực quyền đổi trả sang Stored Procedure.
    Chạy sau migration 015_move_invoice_reads_to_sql_objects.sql.
    Có thể chạy độc lập sau migration 010 mới nhất do dùng CREATE OR ALTER.
*/
USE CSDLQLNHASACH;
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

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachHoaDonDuDieuKienDoiTra
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Today DATE = CONVERT(DATE, SYSDATETIME());

    SELECT MAHD, NGAYLAP
    FROM dbo.HOA_DON
    WHERE ISNULL(TRANGTHAI, 0) = 1
      AND NGAYLAP >= @Today
      AND NGAYLAP < DATEADD(DAY, 1, @Today)
    ORDER BY NGAYLAP DESC, MAHD DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinHoaDonDoiTra
    @MAHD VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Today DATE = CONVERT(DATE, SYSDATETIME());

    SELECT HD.NGAYLAP, COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM
    FROM dbo.HOA_DON HD
    LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
    WHERE HD.MAHD = @MAHD
      AND ISNULL(HD.TRANGTHAI, 0) = 1
      AND HD.NGAYLAP >= @Today
      AND HD.NGAYLAP < DATEADD(DAY, 1, @Today);
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DongHangHoaDonDoiTra
    @MAHD VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        CT.MASP,
        COALESCE(SP.TENSP, N'(Sản phẩm không còn trong danh mục)'),
        COALESCE(SP.DVT, N''),
        COALESCE(CT.SOLUONG, 0),
        COALESCE(R.DA_XU_LY, 0),
        COALESCE(R.DA_HOAN_TIEN, 0),
        COALESCE(CT.DONGIA, 0)
    FROM dbo.CHI_TIET_HOA_DON CT
    LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
    OUTER APPLY (
        SELECT
            SUM(COALESCE(CTDT.SOLUONG, 0)) AS DA_XU_LY,
            SUM(
                CASE WHEN ISNULL(CTDT.HINH_THUC_XU_LY, 0) = 0
                     THEN COALESCE(CTDT.SOLUONG, 0)
                     ELSE 0 END
            ) AS DA_HOAN_TIEN
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        WHERE PDT.MAHD = CT.MAHD
          AND CTDT.MASP = CT.MASP
    ) R
    WHERE CT.MAHD = @MAHD
    ORDER BY CT.MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachPhieuDoiTra
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 51830, N'Khoảng ngày lọc phiếu đổi trả không hợp lệ.', 1;

    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    SELECT
        PDT.MAPDT, PDT.NGAY_DOI_TRA, COALESCE(PDT.MAHD, ''),
        COALESCE(NV.TENNV, PDT.MANV, ''), COALESCE(PDT.LY_DO, ''),
        COALESCE(CT.TONG_SOLUONG, 0), COALESCE(PDT.TONG_TIEN_HOAN, 0)
    FROM dbo.PHIEU_DOI_TRA PDT
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PDT.MANV
    OUTER APPLY (
        SELECT SUM(COALESCE(CTDT.SOLUONG, 0)) AS TONG_SOLUONG
        FROM dbo.CHI_TIET_DOI_TRA CTDT
        WHERE CTDT.MAPDT = PDT.MAPDT
    ) CT
    WHERE PDT.NGAY_DOI_TRA >= @TuNgay
      AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
      AND (
          @TuKhoa IS NULL
          OR PDT.MAPDT LIKE N'%' + @TuKhoa + N'%'
          OR PDT.MAHD LIKE N'%' + @TuKhoa + N'%'
          OR PDT.MANV LIKE N'%' + @TuKhoa + N'%'
          OR NV.TENNV LIKE N'%' + @TuKhoa + N'%'
          OR PDT.LY_DO LIKE N'%' + @TuKhoa + N'%'
      )
    ORDER BY PDT.NGAY_DOI_TRA DESC, PDT.MAPDT DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinPhieuDoiTra
    @MAPDT VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        PDT.MAPDT, PDT.NGAY_DOI_TRA, PDT.LY_DO,
        PDT.TONG_TIEN_HOAN, PDT.MAHD, PDT.MANV,
        COALESCE(NV.TENNV, N''), HD.NGAYLAP
    FROM dbo.PHIEU_DOI_TRA PDT
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PDT.MANV
    LEFT JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
    WHERE PDT.MAPDT = @MAPDT;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietDongDoiTra
    @MAPDT VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        CT.MASP,
        COALESCE(SP.TENSP, N'(Sản phẩm không còn trong danh mục)'),
        CT.SOLUONG, CT.TINHTRANGHANG, CT.HINH_THUC_XU_LY
    FROM dbo.CHI_TIET_DOI_TRA CT
    LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
    WHERE CT.MAPDT = @MAPDT
    ORDER BY CT.MASP;
END;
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

-- Quyền chạy tra cứu, xem chi tiết và xác thực quy trình đổi trả.
GRANT EXECUTE ON dbo.sp_KiemTraQuyenQuanLyDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachHoaDonDuDieuKienDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinHoaDonDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DongHangHoaDonDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachPhieuDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachPhieuDoiTra TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinPhieuDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinPhieuDoiTra TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ChiTietDongDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietDongDoiTra TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DanhSachSanPhamXoaMemChoHoan TO rl_QuanLy;
GO
