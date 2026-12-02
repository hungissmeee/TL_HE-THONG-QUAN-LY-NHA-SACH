/*
    Migration 015 - Chuyển truy vấn đọc và xác thực hóa đơn sang Stored Procedure.
    Chạy sau migration 014_move_shift_reads_to_sql_objects.sql.
    Có thể chạy độc lập sau migration 010 mới nhất vì các đối tượng dùng CREATE OR ALTER.
*/
USE CSDLQLNHASACH;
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

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachHoaDon
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 51128, N'Khoảng ngày lọc hóa đơn không hợp lệ.', 1;

    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    SELECT
        V.MAHD, V.NGAYLAP, V.MANV, V.TENNV,
        V.MACA, V.SOCA, V.TIENKHACHDUA,
        V.TONG_THANH_TOAN, V.TRANGTHAI
    FROM dbo.vw_DanhSachHoaDon V
    WHERE V.NGAYLAP >= @TuNgay
      AND V.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
      AND (
          @TuKhoa IS NULL
          OR V.MAHD LIKE N'%' + @TuKhoa + N'%'
          OR V.MANV LIKE N'%' + @TuKhoa + N'%'
          OR V.TENNV LIKE N'%' + @TuKhoa + N'%'
          OR CONVERT(NVARCHAR(20), V.MACA) LIKE N'%' + @TuKhoa + N'%'
          OR CONVERT(NVARCHAR(20), V.SOCA) LIKE N'%' + @TuKhoa + N'%'
          OR V.MAKM LIKE N'%' + @TuKhoa + N'%'
          OR V.TENKM LIKE N'%' + @TuKhoa + N'%'
          OR EXISTS (
              SELECT 1
              FROM dbo.CHI_TIET_HOA_DON CT
              INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
              WHERE CT.MAHD = V.MAHD
                AND (CT.MASP LIKE N'%' + @TuKhoa + N'%'
                     OR SP.TENSP LIKE N'%' + @TuKhoa + N'%')
          )
      )
    ORDER BY V.NGAYLAP DESC, V.MAHD DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinHoaDon
    @MAHD VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        HD.MAHD, HD.NGAYLAP, HD.TIENKHACHDUA,
        HD.TRANGTHAI, HD.MANV, NV.TENNV, NV.VAITRO,
        HD.MACA, C.SOCA, C.NGAYLAM, C.TGMO, C.TGDONG,
        HD.MAKM, KM.TENKM, KM.TYLEGIAM
    FROM dbo.HOA_DON HD
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = HD.MANV
    LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
    LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
    WHERE HD.MAHD = @MAHD;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietDongHoaDon
    @MAHD VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        CT.MASP, SP.TENSP, SP.DVT,
        CT.DONGIA, CT.SOLUONG, CT.VAT
    FROM dbo.CHI_TIET_HOA_DON CT
    LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
    WHERE CT.MAHD = @MAHD
    ORDER BY CT.MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_KiemTraGiaVaVATHoaDon
    @ChiTietJson NVARCHAR(MAX),
    @MAKM VARCHAR(20) = NULL,
    @TyLeGiamDuKien DECIMAL(5,2) = 0
AS
BEGIN
    SET NOCOUNT ON;

    IF ISJSON(@ChiTietJson) <> 1
        THROW 51120, N'Danh sách kiểm tra giỏ hàng không phải JSON hợp lệ.', 1;
    IF @TyLeGiamDuKien IS NULL OR @TyLeGiamDuKien < 0 OR @TyLeGiamDuKien > 100
        THROW 51121, N'Tỷ lệ giảm dự kiến không hợp lệ.', 1;

    DECLARE @Items TABLE (
        MASP VARCHAR(20) NOT NULL PRIMARY KEY,
        DONGIA DECIMAL(15,2) NOT NULL,
        VAT DECIMAL(5,2) NOT NULL
    );
    DECLARE @CurrentProducts TABLE (
        MASP VARCHAR(20) NOT NULL PRIMARY KEY,
        GIANHAP DECIMAL(15,2) NOT NULL
    );

    INSERT INTO @Items (MASP, DONGIA, VAT)
    SELECT MASP, DONGIA, VAT
    FROM OPENJSON(@ChiTietJson)
    WITH (
        MASP VARCHAR(20) '$.product_code',
        DONGIA DECIMAL(15,2) '$.price',
        VAT DECIMAL(5,2) '$.vat'
    );

    IF (SELECT COUNT(*) FROM @Items) <> (SELECT COUNT(*) FROM OPENJSON(@ChiTietJson))
        THROW 51122, N'Giỏ hàng có mã sản phẩm trùng hoặc thiếu dữ liệu.', 1;
    IF EXISTS (SELECT 1 FROM @Items WHERE DONGIA <= 0 OR VAT < 0 OR VAT > 100)
        THROW 51123, N'Giá bán hoặc VAT trong giỏ hàng không hợp lệ.', 1;

    INSERT INTO @CurrentProducts (MASP, GIANHAP)
    SELECT SP.MASP, SP.GIANHAP
    FROM @Items I
    INNER JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)
        ON SP.MASP = I.MASP
    WHERE ISNULL(SP.IS_DELETED, 0) = 0
      AND SP.GIABAN = I.DONGIA
      AND SP.VAT = I.VAT;

    IF (SELECT COUNT(*) FROM @CurrentProducts) <> (SELECT COUNT(*) FROM @Items)
        THROW 51124, N'Sản phẩm không còn hoạt động hoặc giá bán/VAT đã thay đổi. Hãy tải lại giỏ hàng.', 1;

    IF @MAKM IS NULL
    BEGIN
        IF @TyLeGiamDuKien <> 0
            THROW 51125, N'Không có mã khuyến mãi nhưng tỷ lệ giảm dự kiến khác 0.', 1;
    END
    ELSE
    BEGIN
        DECLARE @CurrentDiscount DECIMAL(5,2);
        DECLARE @Now DATETIME2(7) = SYSDATETIME();

        SELECT @CurrentDiscount = TYLEGIAM
        FROM dbo.CHUONG_TRINH_KM WITH (UPDLOCK, HOLDLOCK)
        WHERE MAKM = @MAKM
          AND NGAYBD <= @Now
          AND NGAYKT >= @Now
          AND ISNULL(IS_DELETED, 0) = 0;

        IF @CurrentDiscount IS NULL OR @CurrentDiscount <> @TyLeGiamDuKien
            THROW 51126, N'Chương trình khuyến mãi đã hết hạn hoặc thay đổi tỷ lệ giảm. Hãy tải lại biểu mẫu trước khi thanh toán.', 1;
    END;

    SELECT MASP, GIANHAP
    FROM @CurrentProducts
    ORDER BY MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_XacNhanCaHienTai
    @MANV VARCHAR(20),
    @MACA INT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    IF NOT EXISTS (
        SELECT 1
        FROM dbo.NHAN_VIEN NV WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN dbo.LAMCA L WITH (UPDLOCK, HOLDLOCK)
            ON L.MANV = NV.MANV
        INNER JOIN dbo.CA_LAM_VIEC C WITH (UPDLOCK, HOLDLOCK)
            ON C.MACA = L.MACA
        CROSS APPLY (
            SELECT
                DATEADD(
                    SECOND,
                    DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGMO),
                    CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                ) AS StartAt,
                DATEADD(
                    SECOND,
                    DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGDONG),
                    DATEADD(
                        DAY,
                        CASE WHEN C.TGDONG <= C.TGMO THEN 1 ELSE 0 END,
                        CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                    )
                ) AS EndAt
        ) AS ShiftTime
        WHERE NV.MANV = @MANV
          AND C.MACA = @MACA
          AND C.NGAYLAM >= CONVERT(DATE, @Now)
          AND C.NGAYLAM < DATEADD(DAY, 1, CONVERT(DATE, @Now))
          AND @Now >= ShiftTime.StartAt
          AND @Now < ShiftTime.EndAt
          AND C.TMCUOICA IS NULL
    )
        THROW 51127, N'Ca làm việc đã kết thúc, đã được chốt hoặc nhân viên không còn đăng ký hiệu lực.', 1;

    SELECT CAST(1 AS BIT) AS SUCCESS;
END;
GO

-- Quyền đọc hóa đơn, khuyến mãi và xác thực thao tác lập hóa đơn.
GRANT EXECUTE ON dbo.sp_ThongTinNhanVienVaCaHienTai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinNhanVienVaCaHienTai TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachKhuyenMaiDangApDung TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachKhuyenMaiDangApDung TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachHoaDon TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachHoaDon TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachHoaDon TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinHoaDon TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinHoaDon TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ThongTinHoaDon TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ChiTietDongHoaDon TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietDongHoaDon TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ChiTietDongHoaDon TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_KiemTraGiaVaVATHoaDon TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_KiemTraGiaVaVATHoaDon TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_XacNhanCaHienTai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_XacNhanCaHienTai TO rl_ThuNgan;
GO
