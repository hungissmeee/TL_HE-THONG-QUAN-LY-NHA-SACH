/*
    Migration 013 - Chuyển các truy vấn báo cáo từ Python Repository
    sang Stored Procedure trên SQL Server.

    Chạy sau migration 010_install_views_procedures_triggers.sql.
    Có thể chạy lại an toàn vì các thủ tục dùng CREATE OR ALTER.
*/
USE CSDLQLNHASACH;
GO

/* =========================================================
   4. REPORT READ MODELS - STORED PROCEDURES
   Tập trung truy vấn báo cáo ở SQL Server; giữ nguyên hợp đồng
   cột đang được ReportCenterPage sử dụng.
   ========================================================= */

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhanVienBaoCao
AS
BEGIN
    SET NOCOUNT ON;
    SELECT MANV, COALESCE(TENNV, N'')
    FROM dbo.NHAN_VIEN
    ORDER BY TENNV, MANV;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoBanHangNgay
    @TuNgay DATE,
    @DenNgay DATE,
    @MANV VARCHAR(20) = NULL,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54001, N'Khoảng ngày báo cáo bán hàng không hợp lệ.', 1;

    ;WITH InvoiceLines AS (
        SELECT HD.MAHD, HD.NGAYLAP, HD.MANV, HD.MACA,
            HD.TRANGTHAI,
            COALESCE(NV.TENNV, HD.MANV, N'') AS TENNV,
            C.SOCA,
            COALESCE(SUM(CT.SOLUONG), 0) AS SO_LUONG,
            COALESCE(SUM(COALESCE(CT.DONGIA, 0)
                * COALESCE(CT.SOLUONG, 0)), 0) AS TIEN_HANG,
            COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM
        FROM dbo.HOA_DON HD
        LEFT JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = HD.MANV
        LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
          AND (@MANV IS NULL OR HD.MANV = @MANV)
        GROUP BY HD.MAHD, HD.NGAYLAP, HD.MANV, HD.MACA,
                 HD.TRANGTHAI, NV.TENNV, C.SOCA, KM.TYLEGIAM
    ),
    ReturnHeaders AS (
        SELECT MAHD, SUM(COALESCE(TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA
        GROUP BY MAHD
    )
    SELECT I.MAHD, I.NGAYLAP, I.SO_LUONG, I.TIEN_HANG,
        ROUND(I.TIEN_HANG * I.TYLEGIAM / 100.0, 2) AS TIEN_GIAM,
        CASE WHEN I.TRANGTHAI = 1
            THEN I.TIEN_HANG - ROUND(I.TIEN_HANG * I.TYLEGIAM / 100.0, 2)
            ELSE 0 END AS THUC_THU,
        COALESCE(RH.TIEN_HOAN, 0),
        CASE WHEN I.TRANGTHAI = 1
            THEN I.TIEN_HANG - ROUND(I.TIEN_HANG * I.TYLEGIAM / 100.0, 2)
                 - COALESCE(RH.TIEN_HOAN, 0) ELSE 0 END AS DOANH_THU_SAU_HOAN,
        I.TENNV,
        CASE WHEN I.SOCA IS NULL THEN N'—' ELSE CONCAT(N'Ca ', I.SOCA) END,
        CASE WHEN I.TRANGTHAI = 1 THEN N'Hợp lệ' ELSE N'Đã hủy' END,
        N'Bán hàng'
    FROM InvoiceLines I
    LEFT JOIN ReturnHeaders RH ON RH.MAHD = I.MAHD
    WHERE @TuKhoa IS NULL OR @TuKhoa = N''
       OR I.MAHD LIKE N'%' + @TuKhoa + N'%'
       OR I.TENNV LIKE N'%' + @TuKhoa + N'%'
       OR I.MANV LIKE N'%' + @TuKhoa + N'%'
       OR CONVERT(NVARCHAR(20), I.MACA) LIKE N'%' + @TuKhoa + N'%'
    ORDER BY I.NGAYLAP DESC, I.MAHD DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDoanhSoTheoKy
    @TuNgay DATE,
    @DenNgay DATE,
    @NhomTheo VARCHAR(10) = 'day'
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54002, N'Khoảng ngày báo cáo doanh số không hợp lệ.', 1;
    IF @NhomTheo NOT IN ('day', 'month', 'year')
        THROW 54003, N'Kiểu nhóm thời gian phải là day, month hoặc year.', 1;

    ;WITH InvoiceTotals AS (
        SELECT HD.MAHD, HD.NGAYLAP, HD.TRANGTHAI,
            CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(HD.NGAYLAP), MONTH(HD.NGAYLAP), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(HD.NGAYLAP), 1, 1)
                ELSE CAST(HD.NGAYLAP AS DATE)
            END AS KY,
            COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM,
            COALESCE(SUM(COALESCE(CT.DONGIA, 0)
                * COALESCE(CT.SOLUONG, 0)), 0) AS TIEN_HANG
        FROM dbo.HOA_DON HD
        LEFT JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MAHD, HD.NGAYLAP, HD.TRANGTHAI, KM.TYLEGIAM
    ),
    Sales AS (
        SELECT KY,
            COUNT(CASE WHEN TRANGTHAI = 1 THEN 1 END) AS SO_HOA_DON,
            SUM(CASE WHEN TRANGTHAI = 1 THEN TIEN_HANG ELSE 0 END) AS TIEN_HANG,
            SUM(CASE WHEN TRANGTHAI = 1
                THEN ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2) ELSE 0 END) AS TIEN_GIAM,
            SUM(CASE WHEN TRANGTHAI = 1
                THEN TIEN_HANG - ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2)
                ELSE 0 END) AS DOAN_SO
        FROM InvoiceTotals
        GROUP BY KY
    ),
    ReturnHeaders AS (
        SELECT
            CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), MONTH(NGAY_DOI_TRA), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), 1, 1)
                ELSE CAST(NGAY_DOI_TRA AS DATE)
            END AS KY,
            SUM(COALESCE(TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA
        WHERE NGAY_DOI_TRA >= @TuNgay
          AND NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CASE @NhomTheo
            WHEN 'month' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), MONTH(NGAY_DOI_TRA), 1)
            WHEN 'year' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), 1, 1)
            ELSE CAST(NGAY_DOI_TRA AS DATE)
        END
    )
    SELECT COALESCE(S.KY, H.KY), COALESCE(S.SO_HOA_DON, 0),
        COALESCE(S.TIEN_HANG, 0), COALESCE(S.TIEN_GIAM, 0),
        COALESCE(S.DOAN_SO, 0), COALESCE(H.TIEN_HOAN, 0),
        COALESCE(S.DOAN_SO, 0) - COALESCE(H.TIEN_HOAN, 0)
    FROM Sales S
    FULL OUTER JOIN ReturnHeaders H ON H.KY = S.KY
    ORDER BY 1;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDongTien
    @TuNgay DATE,
    @DenNgay DATE,
    @NhomTheo VARCHAR(10) = 'day'
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54004, N'Khoảng ngày báo cáo dòng tiền không hợp lệ.', 1;
    IF @NhomTheo NOT IN ('day', 'month', 'year')
        THROW 54005, N'Kiểu nhóm thời gian phải là day, month hoặc year.', 1;

    ;WITH InvoiceTotals AS (
        SELECT HD.MAHD, HD.NGAYLAP,
            CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(HD.NGAYLAP), MONTH(HD.NGAYLAP), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(HD.NGAYLAP), 1, 1)
                ELSE CAST(HD.NGAYLAP AS DATE)
            END AS KY,
            COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM,
            COALESCE(SUM(COALESCE(CT.DONGIA, 0)
                * COALESCE(CT.SOLUONG, 0)), 0) AS TIEN_HANG
        FROM dbo.HOA_DON HD
        LEFT JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.TRANGTHAI = 1
          AND HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MAHD, HD.NGAYLAP, KM.TYLEGIAM
    ),
    Receipts AS (
        SELECT KY,
            SUM(TIEN_HANG - ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2)) AS TIEN_THU
        FROM InvoiceTotals
        GROUP BY KY
    ),
    Purchases AS (
        SELECT
            CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(PN.NGAYNHAP), MONTH(PN.NGAYNHAP), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(PN.NGAYNHAP), 1, 1)
                ELSE CAST(PN.NGAYNHAP AS DATE)
            END AS KY,
            SUM(COALESCE(PN.TONGTRIGIA, 0)) AS TIEN_CHI_NHAP
        FROM dbo.PHIEU_NHAP PN
        WHERE ISNULL(PN.TRANGTHAI, 1) = 1
          AND PN.NGAYNHAP >= @TuNgay
          AND PN.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CASE @NhomTheo
            WHEN 'month' THEN DATEFROMPARTS(YEAR(PN.NGAYNHAP), MONTH(PN.NGAYNHAP), 1)
            WHEN 'year' THEN DATEFROMPARTS(YEAR(PN.NGAYNHAP), 1, 1)
            ELSE CAST(PN.NGAYNHAP AS DATE)
        END
    ),
    Refunds AS (
        SELECT
            CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), MONTH(PDT.NGAY_DOI_TRA), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), 1, 1)
                ELSE CAST(PDT.NGAY_DOI_TRA AS DATE)
            END AS KY,
            SUM(COALESCE(PDT.TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA PDT
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CASE @NhomTheo
            WHEN 'month' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), MONTH(PDT.NGAY_DOI_TRA), 1)
            WHEN 'year' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), 1, 1)
            ELSE CAST(PDT.NGAY_DOI_TRA AS DATE)
        END
    ),
    Periods AS (
        SELECT KY FROM Receipts
        UNION SELECT KY FROM Purchases
        UNION SELECT KY FROM Refunds
    )
    SELECT P.KY, COALESCE(R.TIEN_THU, 0),
        COALESCE(PU.TIEN_CHI_NHAP, 0), COALESCE(F.TIEN_HOAN, 0),
        COALESCE(PU.TIEN_CHI_NHAP, 0) + COALESCE(F.TIEN_HOAN, 0),
        COALESCE(R.TIEN_THU, 0) - COALESCE(PU.TIEN_CHI_NHAP, 0)
            - COALESCE(F.TIEN_HOAN, 0)
    FROM Periods P
    LEFT JOIN Receipts R ON R.KY = P.KY
    LEFT JOIN Purchases PU ON PU.KY = P.KY
    LEFT JOIN Refunds F ON F.KY = P.KY
    ORDER BY P.KY;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDoanhThuTheoCa
    @TuNgay DATE,
    @DenNgay DATE
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54006, N'Khoảng ngày báo cáo doanh thu theo ca không hợp lệ.', 1;

    ;WITH InvoiceTotals AS (
        SELECT CAST(HD.NGAYLAP AS DATE) AS NGAY,
            HD.MAHD, HD.MACA, C.SOCA,
            COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM,
            SUM(COALESCE(CT.SOLUONG, 0)) AS SL_BAN,
            SUM(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0)) AS TIEN_HANG,
            SUM(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.GIAVON, 0)) AS GIA_VON
        FROM dbo.HOA_DON HD
        INNER JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.TRANGTHAI = 1
          AND HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CAST(HD.NGAYLAP AS DATE), HD.MAHD, HD.MACA, C.SOCA, KM.TYLEGIAM
    ),
    Sales AS (
        SELECT NGAY, MACA, SOCA,
            SUM(SL_BAN) AS SL_BAN,
            SUM(TIEN_HANG - ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2)) AS DOANH_THU,
            SUM(GIA_VON) AS GIA_VON
        FROM InvoiceTotals
        GROUP BY NGAY, MACA, SOCA
    ),
    ReturnDetails AS (
        SELECT CAST(PDT.NGAY_DOI_TRA AS DATE) AS NGAY,
            HD.MACA, C.SOCA,
            SUM(CASE WHEN ISNULL(CTDT.TINHTRANGHANG, 1) = 0
                THEN COALESCE(CTDT.SOLUONG, 0) * COALESCE(CTHD.GIAVON, 0)
                ELSE 0 END) AS GT_HANG_HONG,
            SUM(
                CASE
                    WHEN ISNULL(CTDT.TINHTRANGHANG, 1) = 0
                      OR (ISNULL(CTDT.HINH_THUC_XU_LY, 0) = 0
                          AND ISNULL(CTDT.TINHTRANGHANG, 1) = 1)
                    THEN -COALESCE(CTDT.SOLUONG, 0) * COALESCE(CTHD.GIAVON, 0)
                    ELSE 0
                END
                + CASE WHEN ISNULL(CTDT.HINH_THUC_XU_LY, 0) = 1
                       THEN COALESCE(CTDT.SOLUONG, 0) * COALESCE(CTHD.GIAVON, 0)
                       ELSE 0 END
            ) AS DIEU_CHINH_GIA_VON
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
        LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        INNER JOIN dbo.CHI_TIET_HOA_DON CTHD
            ON CTHD.MAHD = HD.MAHD AND CTHD.MASP = CTDT.MASP
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CAST(PDT.NGAY_DOI_TRA AS DATE), HD.MACA, C.SOCA
    ),
    Refunds AS (
        SELECT CAST(PDT.NGAY_DOI_TRA AS DATE) AS NGAY,
            HD.MACA, C.SOCA,
            SUM(COALESCE(PDT.TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
        LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CAST(PDT.NGAY_DOI_TRA AS DATE), HD.MACA, C.SOCA
    ),
    Periods AS (
        SELECT NGAY, MACA, SOCA FROM Sales
        UNION SELECT NGAY, MACA, SOCA FROM ReturnDetails
        UNION SELECT NGAY, MACA, SOCA FROM Refunds
    ),
    Totals AS (
        SELECT P.NGAY, P.MACA, P.SOCA,
            COALESCE(S.SL_BAN, 0) AS SL_BAN,
            COALESCE(S.DOANH_THU, 0) AS DOANH_THU,
            COALESCE(S.GIA_VON, 0) + COALESCE(D.DIEU_CHINH_GIA_VON, 0) AS GIA_VON,
            COALESCE(D.GT_HANG_HONG, 0) AS GT_HANG_HONG,
            COALESCE(F.TIEN_HOAN, 0) AS TIEN_HOAN
        FROM Periods P
        LEFT JOIN Sales S ON S.NGAY = P.NGAY
            AND (S.MACA = P.MACA OR (S.MACA IS NULL AND P.MACA IS NULL))
        LEFT JOIN ReturnDetails D ON D.NGAY = P.NGAY
            AND (D.MACA = P.MACA OR (D.MACA IS NULL AND P.MACA IS NULL))
        LEFT JOIN Refunds F ON F.NGAY = P.NGAY
            AND (F.MACA = P.MACA OR (F.MACA IS NULL AND P.MACA IS NULL))
    )
    SELECT P.NGAY,
        CASE WHEN P.MACA IS NULL THEN N'Chưa xác định' ELSE CONCAT(N'Ca ', P.SOCA) END AS CA,
        P.SL_BAN, P.DOANH_THU, P.GIA_VON, P.GT_HANG_HONG, P.TIEN_HOAN,
        P.DOANH_THU - P.GIA_VON - P.GT_HANG_HONG - P.TIEN_HOAN AS LOI_NHUAN
    FROM Totals P
    ORDER BY P.NGAY, P.SOCA, P.MACA;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDoanhSoNhanVien
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54007, N'Khoảng ngày báo cáo nhân viên không hợp lệ.', 1;

    ;WITH InvoiceTotals AS (
        SELECT HD.MAHD, HD.MANV, COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM,
            COALESCE(SUM(COALESCE(CT.DONGIA, 0) * COALESCE(CT.SOLUONG, 0)), 0) AS TIEN_HANG
        FROM dbo.HOA_DON HD
        LEFT JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.TRANGTHAI = 1
          AND HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MAHD, HD.MANV, KM.TYLEGIAM
    ),
    Sales AS (
        SELECT MANV, COUNT(*) AS SO_HD, SUM(TIEN_HANG) AS TIEN_HANG,
            SUM(ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2)) AS TIEN_GIAM,
            SUM(TIEN_HANG - ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2)) AS DOAN_SO
        FROM InvoiceTotals GROUP BY MANV
    ),
    ReturnHeaders AS (
        SELECT HD.MANV, SUM(COALESCE(PDT.TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MANV
    )
    SELECT COALESCE(NV.MANV, S.MANV, H.MANV), COALESCE(NV.TENNV, N''),
        COALESCE(S.SO_HD, 0), COALESCE(S.TIEN_HANG, 0),
        COALESCE(S.TIEN_GIAM, 0), COALESCE(S.DOAN_SO, 0),
        COALESCE(H.TIEN_HOAN, 0)
    FROM Sales S
    FULL OUTER JOIN ReturnHeaders H ON H.MANV = S.MANV
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = COALESCE(S.MANV, H.MANV)
    WHERE @TuKhoa IS NULL OR @TuKhoa = N''
       OR NV.MANV LIKE N'%' + @TuKhoa + N'%'
       OR NV.TENNV LIKE N'%' + @TuKhoa + N'%'
    ORDER BY COALESCE(S.DOAN_SO, 0) DESC, NV.TENNV;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDoanhSoSanPham
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54008, N'Khoảng ngày báo cáo sản phẩm không hợp lệ.', 1;

    ;WITH InvoiceLineBase AS (
        SELECT HD.MAHD, CT.MASP,
            COALESCE(CT.SOLUONG, 0) AS SO_LUONG,
            CAST(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0) AS DECIMAL(28, 2)) AS TIEN_HANG_DONG,
            COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM
        FROM dbo.HOA_DON HD
        INNER JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.TRANGTHAI = 1
          AND HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
    ),
    InvoiceLineRunning AS (
        SELECT MAHD, MASP, SO_LUONG, TIEN_HANG_DONG, TYLEGIAM,
            SUM(TIEN_HANG_DONG) OVER (PARTITION BY MAHD) AS TIEN_HANG_HD,
            SUM(TIEN_HANG_DONG) OVER (
                PARTITION BY MAHD ORDER BY MASP
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            ) AS TIEN_HANG_LUY_KE,
            COALESCE(SUM(TIEN_HANG_DONG) OVER (
                PARTITION BY MAHD ORDER BY MASP
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
            ), 0) AS TIEN_HANG_TRUOC
        FROM InvoiceLineBase
    ),
    InvoiceLineDiscount AS (
        SELECT MAHD, MASP, SO_LUONG, TIEN_HANG_DONG,
            TIEN_HANG_HD, TIEN_HANG_LUY_KE, TIEN_HANG_TRUOC,
            ROUND(TIEN_HANG_HD * TYLEGIAM / 100.0, 2) AS TIEN_GIAM_HD
        FROM InvoiceLineRunning
    ),
    AllocatedDiscount AS (
        SELECT MAHD, MASP, SO_LUONG, TIEN_HANG_DONG,
            CASE WHEN TIEN_HANG_HD > 0 THEN
                ROUND(
                    CAST(TIEN_GIAM_HD AS DECIMAL(18, 2))
                    * CAST(TIEN_HANG_LUY_KE AS DECIMAL(18, 2))
                    / NULLIF(CAST(TIEN_HANG_HD AS DECIMAL(18, 2)), 0), 2
                )
                - ROUND(
                    CAST(TIEN_GIAM_HD AS DECIMAL(18, 2))
                    * CAST(TIEN_HANG_TRUOC AS DECIMAL(18, 2))
                    / NULLIF(CAST(TIEN_HANG_HD AS DECIMAL(18, 2)), 0), 2
                )
            ELSE 0 END AS TIEN_GIAM_DONG
        FROM InvoiceLineDiscount
    ),
    Sales AS (
        SELECT MASP, COUNT(DISTINCT MAHD) AS SO_HD,
            SUM(SO_LUONG) AS SL_BAN,
            SUM(TIEN_HANG_DONG) AS DOANH_SO,
            SUM(TIEN_HANG_DONG - TIEN_GIAM_DONG) AS DOANH_THU_THUAN
        FROM AllocatedDiscount GROUP BY MASP
    ),
    Returns AS (
        SELECT CTDT.MASP,
            SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 THEN CTDT.SOLUONG ELSE 0 END) AS SL_HOAN,
            SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 1 THEN CTDT.SOLUONG ELSE 0 END) AS SL_DOI
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CTDT.MASP
    )
    SELECT SP.MASP, COALESCE(SP.TENSP, N''), COALESCE(SP.DVT, N''),
        COALESCE(S.SL_BAN, 0), COALESCE(S.DOANH_SO, 0),
        COALESCE(S.DOANH_THU_THUAN, 0),
        COALESCE(SP.BARCODE, N''), COALESCE(BK.ISBN, N''),
        COALESCE(S.SO_HD, 0), COALESCE(R.SL_HOAN, 0),
        COALESCE(R.SL_DOI, 0), COALESCE(SP.SLTON, 0)
    FROM dbo.SAN_PHAM SP
    LEFT JOIN Sales S ON S.MASP = SP.MASP
    LEFT JOIN Returns R ON R.MASP = SP.MASP
    LEFT JOIN dbo.SACH BK ON BK.MASP = SP.MASP
    WHERE (COALESCE(SP.IS_DELETED, 0) = 0 OR S.MASP IS NOT NULL OR R.MASP IS NOT NULL)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR SP.MASP LIKE N'%' + @TuKhoa + N'%'
           OR SP.TENSP LIKE N'%' + @TuKhoa + N'%'
           OR SP.BARCODE LIKE N'%' + @TuKhoa + N'%'
           OR BK.ISBN LIKE N'%' + @TuKhoa + N'%')
    ORDER BY COALESCE(S.SL_BAN, 0) DESC, SP.TENSP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoKhuyenMai
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54009, N'Khoảng ngày báo cáo khuyến mãi không hợp lệ.', 1;

    ;WITH InvoiceTotals AS (
        SELECT HD.MAHD, HD.MAKM,
            COALESCE(KM.TENKM, N'Không áp dụng') AS TENKM,
            COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM,
            COALESCE(SUM(COALESCE(CT.DONGIA, 0) * COALESCE(CT.SOLUONG, 0)), 0) AS TIEN_HANG
        FROM dbo.HOA_DON HD
        LEFT JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.TRANGTHAI = 1
          AND HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MAHD, HD.MAKM, KM.TENKM, KM.TYLEGIAM
    ),
    Returns AS (
        SELECT MAHD, SUM(COALESCE(TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA GROUP BY MAHD
    ),
    Sales AS (
        SELECT I.MAKM, I.TENKM, I.TYLEGIAM, COUNT(*) AS SO_HD,
            SUM(I.TIEN_HANG) AS TIEN_HANG,
            SUM(ROUND(I.TIEN_HANG * I.TYLEGIAM / 100.0, 2)) AS TIEN_GIAM,
            SUM(I.TIEN_HANG - ROUND(I.TIEN_HANG * I.TYLEGIAM / 100.0, 2)) AS DOAN_SO,
            SUM(COALESCE(R.TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM InvoiceTotals I
        LEFT JOIN Returns R ON R.MAHD = I.MAHD
        GROUP BY I.MAKM, I.TENKM, I.TYLEGIAM
    )
    SELECT S.MAKM, S.TENKM, S.TYLEGIAM, S.SO_HD, S.TIEN_HANG,
        S.TIEN_GIAM, S.DOAN_SO, S.TIEN_HOAN, S.DOAN_SO - S.TIEN_HOAN
    FROM Sales S
    LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = S.MAKM
    WHERE @TuKhoa IS NULL OR @TuKhoa = N''
       OR KM.MAKM LIKE N'%' + @TuKhoa + N'%'
       OR KM.TENKM LIKE N'%' + @TuKhoa + N'%'
    ORDER BY S.DOAN_SO DESC, S.TENKM;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoChiTietDoiTra
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54010, N'Khoảng ngày báo cáo đổi trả không hợp lệ.', 1;

    SELECT PDT.MAPDT, PDT.NGAY_DOI_TRA, COALESCE(PDT.MAHD, N''),
        COALESCE(NV.TENNV, N''), COALESCE(PDT.LY_DO, N''),
        COALESCE(D.SO_DONG, 0), COALESCE(D.SL_HOAN, 0),
        COALESCE(D.SL_DOI, 0), COALESCE(D.SL_NGUYEN, 0),
        COALESCE(D.SL_HONG, 0), COALESCE(PDT.TONG_TIEN_HOAN, 0)
    FROM dbo.PHIEU_DOI_TRA PDT
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PDT.MANV
    OUTER APPLY (
        SELECT COUNT(*) AS SO_DONG,
            SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 THEN CTDT.SOLUONG ELSE 0 END) AS SL_HOAN,
            SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 1 THEN CTDT.SOLUONG ELSE 0 END) AS SL_DOI,
            SUM(CASE WHEN CTDT.TINHTRANGHANG = 1 THEN CTDT.SOLUONG ELSE 0 END) AS SL_NGUYEN,
            SUM(CASE WHEN CTDT.TINHTRANGHANG = 0 THEN CTDT.SOLUONG ELSE 0 END) AS SL_HONG
        FROM dbo.CHI_TIET_DOI_TRA CTDT
        WHERE CTDT.MAPDT = PDT.MAPDT
    ) D
    WHERE PDT.NGAY_DOI_TRA >= @TuNgay
      AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR PDT.MAPDT LIKE N'%' + @TuKhoa + N'%'
           OR PDT.MAHD LIKE N'%' + @TuKhoa + N'%'
           OR PDT.MANV LIKE N'%' + @TuKhoa + N'%'
           OR NV.TENNV LIKE N'%' + @TuKhoa + N'%')
    ORDER BY PDT.NGAY_DOI_TRA DESC, PDT.MAPDT DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoChiTietNhap
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54011, N'Khoảng ngày báo cáo phiếu nhập không hợp lệ.', 1;

    SELECT PN.MAPN, PN.NGAYNHAP, COALESCE(PN.LOAIPHIEUNHAP, N''),
        COALESCE(NCC.TENNCC, PN.MANCC, N''), CT.MASP,
        COALESCE(SP.TENSP, N''), COALESCE(SP.DVT, N''),
        COALESCE(CT.SOLUONG, 0), COALESCE(CT.DONGIA, 0),
        COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0),
        COALESCE(PN.SHDNCC, N''), COALESCE(NV.TENNV, PN.MANV, N'')
    FROM dbo.PHIEU_NHAP PN
    INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
    LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
    LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PN.MANV
    WHERE ISNULL(PN.TRANGTHAI, 1) = 1
      AND PN.NGAYNHAP >= @TuNgay
      AND PN.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR PN.MAPN LIKE N'%' + @TuKhoa + N'%'
           OR CT.MASP LIKE N'%' + @TuKhoa + N'%'
           OR SP.TENSP LIKE N'%' + @TuKhoa + N'%'
           OR NCC.TENNCC LIKE N'%' + @TuKhoa + N'%'
           OR NV.TENNV LIKE N'%' + @TuKhoa + N'%')
    ORDER BY PN.NGAYNHAP DESC, PN.MAPN, SP.TENSP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoNhapTheoSanPham
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54012, N'Khoảng ngày báo cáo nhập theo sản phẩm không hợp lệ.', 1;

    SELECT SP.MASP, COALESCE(SP.TENSP, N''), COALESCE(SP.DVT, N''),
        COALESCE(SUM(CT.SOLUONG), 0) AS SL_MUA,
        COALESCE(SUM(CT.SOLUONG * CT.DONGIA), 0) AS GIA_TRI_MUA,
        CASE WHEN SUM(CT.SOLUONG) > 0
            THEN SUM(CT.SOLUONG * CT.DONGIA) / SUM(CT.SOLUONG)
            ELSE 0 END AS DON_GIA_BINH_QUAN,
        COUNT(DISTINCT PN.MAPN) AS SO_PHIEU_NHAP,
        COALESCE(SP.BARCODE, N''), COALESCE(BK.ISBN, N'')
    FROM dbo.PHIEU_NHAP PN
    INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
    INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
    LEFT JOIN dbo.SACH BK ON BK.MASP = SP.MASP
    WHERE ISNULL(PN.TRANGTHAI, 1) = 1
      AND PN.NGAYNHAP >= @TuNgay
      AND PN.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR SP.MASP LIKE N'%' + @TuKhoa + N'%'
           OR SP.TENSP LIKE N'%' + @TuKhoa + N'%'
           OR SP.BARCODE LIKE N'%' + @TuKhoa + N'%'
           OR BK.ISBN LIKE N'%' + @TuKhoa + N'%')
    GROUP BY SP.MASP, SP.TENSP, SP.DVT, SP.BARCODE, BK.ISBN
    ORDER BY SUM(CT.SOLUONG * CT.DONGIA) DESC, SP.TENSP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoNhapTheoNhaCungCap
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54013, N'Khoảng ngày báo cáo nhập theo nhà cung cấp không hợp lệ.', 1;

    SELECT PN.MANCC, COALESCE(NCC.TENNCC, PN.MANCC, N''),
        COALESCE(NCC.SDT, N''), COUNT(*) AS SO_PHIEU_NHAP,
        COALESCE(SUM(D.SO_LUONG), 0), COALESCE(SUM(PN.TONGTRIGIA), 0)
    FROM dbo.PHIEU_NHAP PN
    LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC
    OUTER APPLY (
        SELECT SUM(COALESCE(CT.SOLUONG, 0)) AS SO_LUONG
        FROM dbo.CHI_TIET_PHIEU_NHAP CT WHERE CT.MAPN = PN.MAPN
    ) D
    WHERE ISNULL(PN.TRANGTHAI, 1) = 1
      AND PN.NGAYNHAP >= @TuNgay
      AND PN.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR NCC.MANCC LIKE N'%' + @TuKhoa + N'%'
           OR NCC.TENNCC LIKE N'%' + @TuKhoa + N'%')
    GROUP BY PN.MANCC, NCC.TENNCC, NCC.SDT
    ORDER BY SUM(PN.TONGTRIGIA) DESC, NCC.TENNCC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoTonKho
    @Nguong INT = 5,
    @TrangThai VARCHAR(10) = 'all',
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @Nguong IS NULL OR @Nguong < 1 OR @Nguong > 100000
        THROW 54014, N'Ngưỡng sắp hết hàng phải từ 1 đến 100000.', 1;
    IF @TrangThai NOT IN ('all', 'low', 'out')
        THROW 54015, N'Tình trạng tồn kho không hợp lệ.', 1;

    SELECT ROW_NUMBER() OVER (ORDER BY COALESCE(SP.TENSP, N''), SP.MASP) AS STT,
        SP.MASP, COALESCE(SP.TENSP, N''),
        COALESCE(SP.DVT, N''), COALESCE(SP.SLTON, 0),
        COALESCE(SP.SLTON, 0) * COALESCE(SP.GIANHAP, 0),
        COALESCE(SP.GIANHAP, 0), COALESCE(SP.GIABAN, 0),
        COALESCE(SP.BARCODE, N''),
        CASE WHEN COALESCE(SP.SLTON, 0) <= 0 THEN N'Hết hàng'
             WHEN SP.SLTON <= @Nguong THEN N'Sắp hết' ELSE N'Còn hàng' END
    FROM dbo.SAN_PHAM SP
    WHERE COALESCE(SP.IS_DELETED, 0) = 0
      AND (
          @TrangThai = 'all'
          OR (@TrangThai = 'low' AND COALESCE(SP.SLTON, 0) > 0 AND SP.SLTON <= @Nguong)
          OR (@TrangThai = 'out' AND COALESCE(SP.SLTON, 0) <= 0)
      )
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR SP.MASP LIKE N'%' + @TuKhoa + N'%'
           OR SP.TENSP LIKE N'%' + @TuKhoa + N'%'
           OR SP.BARCODE LIKE N'%' + @TuKhoa + N'%')
    ORDER BY COALESCE(SP.TENSP, N''), SP.MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoBienDongKho
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54016, N'Khoảng ngày báo cáo biến động kho không hợp lệ.', 1;

    ;WITH Bounds AS (
        SELECT CONVERT(DATE, @TuNgay) AS START_DATE,
            DATEADD(DAY, 1, CONVERT(DATE, @DenNgay)) AS END_EXCLUSIVE
    ),
    Movements AS (
        SELECT CT.MASP, PN.NGAYNHAP AS NGAY, PN.MAPN AS CHUNG_TU,
            N'Phiếu nhập' AS LOAI_CHUNG_TU, N'Nhập hàng' AS LOAI,
            SUM(COALESCE(CT.SOLUONG, 0)) AS SL_NHAP,
            SUM(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0)) AS GT_NHAP,
            CAST(0 AS BIGINT) AS SL_XUAT,
            CAST(0 AS DECIMAL(18, 2)) AS GT_XUAT
        FROM dbo.PHIEU_NHAP PN
        INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
        WHERE ISNULL(PN.TRANGTHAI, 1) = 1
        GROUP BY CT.MASP, PN.NGAYNHAP, PN.MAPN

        UNION ALL

        SELECT CT.MASP, HD.NGAYLAP, HD.MAHD,
            N'Hóa đơn', N'Bán hàng',
            CAST(0 AS BIGINT), CAST(0 AS DECIMAL(18, 2)),
            SUM(COALESCE(CT.SOLUONG, 0)),
            SUM(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.GIAVON, 0))
        FROM dbo.HOA_DON HD
        INNER JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        WHERE HD.TRANGTHAI = 1
        GROUP BY CT.MASP, HD.NGAYLAP, HD.MAHD

        UNION ALL

        SELECT CTDT.MASP, PDT.NGAY_DOI_TRA, PDT.MAPDT,
            N'Phiếu đổi trả', N'Đối trừ hàng trả / xuất hàng đổi',
            CAST(0 AS BIGINT), CAST(0 AS DECIMAL(18, 2)),
            SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 1
                     THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
              - SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 AND CTDT.TINHTRANGHANG = 1
                         THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END),
            (
                SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 1
                         THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
                - SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 AND CTDT.TINHTRANGHANG = 1
                           THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
            ) * COALESCE(CTHD.GIAVON, 0)
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        INNER JOIN dbo.CHI_TIET_HOA_DON CTHD
            ON CTHD.MAHD = PDT.MAHD AND CTHD.MASP = CTDT.MASP
        GROUP BY CTDT.MASP, PDT.NGAY_DOI_TRA, PDT.MAPDT, CTHD.GIAVON
    ),
    MovementSummary AS (
        SELECT M.MASP,
            SUM(CASE WHEN M.NGAY < B.START_DATE THEN M.SL_NHAP - M.SL_XUAT ELSE 0 END) AS TON_DAU,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.SL_NHAP ELSE 0 END) AS SL_NHAP,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.GT_NHAP ELSE 0 END) AS GT_NHAP,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.SL_XUAT ELSE 0 END) AS SL_XUAT,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.GT_XUAT ELSE 0 END) AS GT_XUAT
        FROM Movements M
        CROSS JOIN Bounds B
        GROUP BY M.MASP
    )
    SELECT SP.MASP, COALESCE(SP.TENSP, N''), COALESCE(SP.DVT, N''),
        COALESCE(M.TON_DAU, 0),
        COALESCE(M.TON_DAU, 0) * COALESCE(SP.GIANHAP, 0),
        COALESCE(M.SL_NHAP, 0), COALESCE(M.GT_NHAP, 0),
        COALESCE(M.SL_XUAT, 0), COALESCE(M.GT_XUAT, 0),
        COALESCE(M.TON_DAU, 0) + COALESCE(M.SL_NHAP, 0) - COALESCE(M.SL_XUAT, 0),
        (COALESCE(M.TON_DAU, 0) + COALESCE(M.SL_NHAP, 0) - COALESCE(M.SL_XUAT, 0))
            * COALESCE(SP.GIANHAP, 0)
    FROM dbo.SAN_PHAM SP
    LEFT JOIN MovementSummary M ON M.MASP = SP.MASP
    WHERE (COALESCE(SP.IS_DELETED, 0) = 0 OR M.MASP IS NOT NULL)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR SP.MASP LIKE N'%' + @TuKhoa + N'%'
           OR SP.TENSP LIKE N'%' + @TuKhoa + N'%'
           OR SP.BARCODE LIKE N'%' + @TuKhoa + N'%')
    ORDER BY SP.TENSP, SP.MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoTheKho
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54017, N'Khoảng ngày báo cáo thẻ kho không hợp lệ.', 1;

    ;WITH Bounds AS (
        SELECT CONVERT(DATE, @TuNgay) AS START_DATE,
            DATEADD(DAY, 1, CONVERT(DATE, @DenNgay)) AS END_EXCLUSIVE
    ),
    Movements AS (
        SELECT CT.MASP, PN.NGAYNHAP AS NGAY, PN.MAPN AS CHUNG_TU,
            N'Phiếu nhập' AS LOAI_CHUNG_TU, N'Nhập hàng' AS LOAI,
            SUM(COALESCE(CT.SOLUONG, 0)) AS SL_NHAP,
            SUM(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0)) AS GT_NHAP,
            CAST(0 AS BIGINT) AS SL_XUAT,
            CAST(0 AS DECIMAL(18, 2)) AS GT_XUAT
        FROM dbo.PHIEU_NHAP PN
        INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
        WHERE ISNULL(PN.TRANGTHAI, 1) = 1
        GROUP BY CT.MASP, PN.NGAYNHAP, PN.MAPN

        UNION ALL

        SELECT CT.MASP, HD.NGAYLAP, HD.MAHD,
            N'Hóa đơn', N'Bán hàng',
            CAST(0 AS BIGINT), CAST(0 AS DECIMAL(18, 2)),
            SUM(COALESCE(CT.SOLUONG, 0)),
            SUM(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.GIAVON, 0))
        FROM dbo.HOA_DON HD
        INNER JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        WHERE HD.TRANGTHAI = 1
        GROUP BY CT.MASP, HD.NGAYLAP, HD.MAHD

        UNION ALL

        SELECT CTDT.MASP, PDT.NGAY_DOI_TRA, PDT.MAPDT,
            N'Phiếu đổi trả', N'Đối trừ hàng trả / xuất hàng đổi',
            CAST(0 AS BIGINT), CAST(0 AS DECIMAL(18, 2)),
            SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 1
                     THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
              - SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 AND CTDT.TINHTRANGHANG = 1
                         THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END),
            (
                SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 1
                         THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
                - SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 AND CTDT.TINHTRANGHANG = 1
                           THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
            ) * COALESCE(CTHD.GIAVON, 0)
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        INNER JOIN dbo.CHI_TIET_HOA_DON CTHD
            ON CTHD.MAHD = PDT.MAHD AND CTHD.MASP = CTDT.MASP
        GROUP BY CTDT.MASP, PDT.NGAY_DOI_TRA, PDT.MAPDT, CTHD.GIAVON
    ),
    Opening AS (
        SELECT SP.MASP,
            COALESCE(SUM(CASE WHEN M.NGAY < B.START_DATE
                THEN M.SL_NHAP - M.SL_XUAT ELSE 0 END), 0) AS TON_DAU
        FROM dbo.SAN_PHAM SP
        CROSS JOIN Bounds B
        LEFT JOIN Movements M ON M.MASP = SP.MASP
        GROUP BY SP.MASP
    ),
    PeriodMovements AS (
        SELECT M.*
        FROM Movements M
        CROSS JOIN Bounds B
        WHERE M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE
    ),
    RunningMovements AS (
        SELECT P.*,
            O.TON_DAU + SUM(P.SL_NHAP - P.SL_XUAT) OVER (
                PARTITION BY P.MASP
                ORDER BY P.NGAY, P.CHUNG_TU, P.LOAI_CHUNG_TU
                ROWS UNBOUNDED PRECEDING
            ) AS TON_SAU
        FROM PeriodMovements P
        INNER JOIN Opening O ON O.MASP = P.MASP
    ),
    AllRows AS (
        SELECT SP.MASP, COALESCE(SP.TENSP, N'') AS TENSP,
            CAST(NULL AS DATETIME) AS NGAY,
            CAST(NULL AS VARCHAR(20)) AS CHUNG_TU,
            CAST(N'' AS NVARCHAR(100)) AS LOAI_CHUNG_TU,
            N'Số dư đầu kỳ' AS DIEN_GIAI,
            COALESCE(SP.DVT, N'') AS DVT,
            COALESCE(SP.GIANHAP, 0) AS DON_GIA,
            CAST(0 AS BIGINT) AS SL_NHAP,
            CAST(0 AS DECIMAL(18, 2)) AS GT_NHAP,
            CAST(0 AS BIGINT) AS SL_XUAT,
            CAST(0 AS DECIMAL(18, 2)) AS GT_XUAT,
            O.TON_DAU AS TON_SAU,
            O.TON_DAU * COALESCE(SP.GIANHAP, 0) AS GT_TON,
            COALESCE(SP.BARCODE, N'') AS BARCODE,
            0 AS SORT_ORDER
        FROM Opening O
        INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = O.MASP
        WHERE (
            COALESCE(SP.IS_DELETED, 0) = 0
            OR EXISTS (SELECT 1 FROM Movements M WHERE M.MASP = SP.MASP)
        )
          AND EXISTS (
              SELECT 1
              FROM PeriodMovements PM
              WHERE PM.MASP = SP.MASP
                AND NULLIF(LTRIM(RTRIM(CONVERT(NVARCHAR(100), PM.CHUNG_TU))), N'') IS NOT NULL
          )

        UNION ALL

        SELECT P.MASP, COALESCE(SP.TENSP, N''),
            P.NGAY, P.CHUNG_TU, P.LOAI_CHUNG_TU, P.LOAI,
            COALESCE(SP.DVT, N''),
            CASE
                WHEN P.SL_NHAP > 0 THEN P.GT_NHAP / NULLIF(P.SL_NHAP, 0)
                WHEN P.SL_XUAT > 0 THEN P.GT_XUAT / NULLIF(P.SL_XUAT, 0)
                ELSE COALESCE(SP.GIANHAP, 0)
            END,
            P.SL_NHAP, P.GT_NHAP, P.SL_XUAT, P.GT_XUAT,
            P.TON_SAU, P.TON_SAU * COALESCE(SP.GIANHAP, 0),
            COALESCE(SP.BARCODE, N''), 1 AS SORT_ORDER
        FROM RunningMovements P
        INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = P.MASP
        WHERE NULLIF(LTRIM(RTRIM(CONVERT(NVARCHAR(100), P.CHUNG_TU))), N'') IS NOT NULL
    )
    SELECT A.MASP, A.TENSP, A.NGAY, A.CHUNG_TU,
        A.LOAI_CHUNG_TU, A.DIEN_GIAI, A.DVT, A.DON_GIA,
        A.SL_NHAP, A.GT_NHAP, A.SL_XUAT, A.GT_XUAT,
        A.TON_SAU, A.GT_TON
    FROM AllRows A
    WHERE @TuKhoa IS NULL OR @TuKhoa = N''
       OR A.MASP LIKE N'%' + @TuKhoa + N'%'
       OR A.TENSP LIKE N'%' + @TuKhoa + N'%'
       OR A.BARCODE LIKE N'%' + @TuKhoa + N'%'
    ORDER BY A.MASP, A.SORT_ORDER, A.NGAY, A.CHUNG_TU, A.LOAI_CHUNG_TU;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoCaLamViec
    @TuNgay DATE,
    @DenNgay DATE
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54018, N'Khoảng ngày báo cáo ca làm việc không hợp lệ.', 1;

    ;WITH InvoiceTotals AS (
        SELECT HD.MAHD, HD.MACA,
            COALESCE(SUM(CT.SOLUONG), 0) AS SL_BAN,
            COALESCE(SUM(COALESCE(CT.DONGIA, 0) * COALESCE(CT.SOLUONG, 0)), 0) AS TIEN_HANG,
            COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM
        FROM dbo.HOA_DON HD
        LEFT JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.TRANGTHAI = 1
          AND HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MAHD, HD.MACA, KM.TYLEGIAM
    ),
    Sales AS (
        SELECT MACA, COUNT(*) AS SO_HD, SUM(SL_BAN) AS SL_BAN,
            SUM(TIEN_HANG - ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2)) AS DOAN_SO
        FROM InvoiceTotals GROUP BY MACA
    ),
    Employees AS (
        SELECT MACA, COUNT(*) AS LUOT_NHAN_VIEN
        FROM dbo.LAMCA GROUP BY MACA
    ),
    Returns AS (
        SELECT HD.MACA, COUNT(DISTINCT PDT.MAPDT) AS SO_PHIEU_TRA,
            SUM(COALESCE(PDT.TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MACA
    )
    SELECT C.MACA, CAST(C.NGAYLAM AS DATE), C.SOCA, C.TGMO, C.TGDONG,
        COALESCE(E.LUOT_NHAN_VIEN, 0), COALESCE(S.SO_HD, 0),
        COALESCE(S.SL_BAN, 0), COALESCE(S.DOAN_SO, 0),
        COALESCE(R.SO_PHIEU_TRA, 0), COALESCE(R.TIEN_HOAN, 0),
        COALESCE(C.TMDAUCA, 0), C.TMCUOICA,
        CASE WHEN C.TMCUOICA IS NULL THEN N'Chưa chốt' ELSE N'Đã chốt' END
    FROM dbo.CA_LAM_VIEC C
    LEFT JOIN Sales S ON S.MACA = C.MACA
    LEFT JOIN Employees E ON E.MACA = C.MACA
    LEFT JOIN Returns R ON R.MACA = C.MACA
    WHERE C.NGAYLAM >= @TuNgay
      AND C.NGAYLAM < DATEADD(DAY, 1, @DenNgay)
    ORDER BY C.NGAYLAM DESC, C.SOCA, C.MACA;
END;
GO

-- Chỉ quản lý và kế toán được chạy các báo cáo quản trị.
GRANT EXECUTE ON dbo.sp_DanhSachNhanVienBaoCao TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhanVienBaoCao TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoBanHangNgay TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoBanHangNgay TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoDoanhSoTheoKy TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoDoanhSoTheoKy TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoDongTien TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoDongTien TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoDoanhThuTheoCa TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoDoanhThuTheoCa TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoDoanhSoNhanVien TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoDoanhSoNhanVien TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoDoanhSoSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoDoanhSoSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoKhuyenMai TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoChiTietDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoChiTietDoiTra TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoChiTietNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoChiTietNhap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoNhapTheoSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoNhapTheoSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoNhapTheoNhaCungCap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoNhapTheoNhaCungCap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoTonKho TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoTonKho TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoBienDongKho TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoBienDongKho TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoTheKho TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoTheKho TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoCaLamViec TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoCaLamViec TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_LuuSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LuuSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_XoaMemSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LuuNhaCungCap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DoiTrangThaiNhaCungCap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_TaoKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DoiTenKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_XoaMemKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThemDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThemDanhMuc TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_SuaDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_SuaDanhMuc TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_XoaMemDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_TaoPhieuDoiTra TO rl_QuanLy;
GO
