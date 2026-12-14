/*
    Migration 014 - Chuyển truy vấn đọc ca làm việc về View/Stored Procedure.
    Chạy sau migration 013 (hoặc sau migration 010 đã được cập nhật).
    Dùng CREATE OR ALTER nên có thể chạy lại an toàn.
*/
USE CSDLQLNHASACH;
GO

CREATE OR ALTER VIEW dbo.vw_ThongTinCaLamViec
AS
SELECT
    C.MACA, C.SOCA, C.NGAYLAM,
    CAST(C.NGAYLAM AS DATE) AS NGAYLAM_NGAY,
    C.TGMO, C.TGDONG,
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
    ) AS EndAt,
    C.TMDAUCA, C.TMCUOICA
FROM dbo.CA_LAM_VIEC C;
GO

/* =========================================================
   3. WORK SHIFT READ MODELS - STORED PROCEDURES
   ========================================================= */

CREATE OR ALTER PROCEDURE dbo.sp_LayVaiTroNhanVien
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT VAITRO
    FROM dbo.NHAN_VIEN
    WHERE MANV = @MANV;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_LayThoiGianMayChu
AS
BEGIN
    SET NOCOUNT ON;
    SELECT SYSDATETIME();
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachCaNhanVien
    @MANV VARCHAR(20),
    @LaKeToan BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    SELECT
        C.MACA,
        C.SOCA,
        C.NGAYLAM_NGAY,
        C.TGMO,
        C.TGDONG,
        COUNT(DISTINCT L.MANV) AS EmployeeCount,
        CASE
            WHEN MAX(CASE WHEN L.MANV = @MANV THEN 1 ELSE 0 END) = 1
            THEN 1 ELSE 0
        END AS IsRegistered,
        C.TMCUOICA,
        CASE WHEN @Now >= C.EndAt THEN 1 ELSE 0 END AS IsEnded
    FROM dbo.vw_ThongTinCaLamViec C
    LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
    WHERE C.TGMO IS NOT NULL
      AND C.TGDONG IS NOT NULL
      AND (
            (@Now >= C.StartAt AND @Now < C.EndAt)
            OR (@LaKeToan = 1 AND @Now >= C.EndAt AND C.TMCUOICA IS NULL)
      )
    GROUP BY C.MACA, C.SOCA, C.NGAYLAM_NGAY, C.TGMO, C.TGDONG,
             C.TMCUOICA, C.EndAt
    ORDER BY C.NGAYLAM_NGAY DESC, C.SOCA;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_TomTatCaLamViecQuanLy
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Now DATETIME2(7) = SYSDATETIME();
    DECLARE @Today DATE = CONVERT(DATE, @Now);

    SELECT
        @Now AS SERVER_TIME,
        COUNT(DISTINCT C.MACA) AS ACTIVE_SHIFTS,
        COUNT(DISTINCT L.MANV) AS ACTIVE_EMPLOYEES,
        (
            SELECT COUNT(*)
            FROM dbo.CA_LAM_VIEC
            WHERE NGAYLAM >= @Today
              AND NGAYLAM < DATEADD(DAY, 1, @Today)
        ) AS TODAY_SHIFTS
    FROM dbo.vw_ThongTinCaLamViec C
    LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
    WHERE @Now >= C.StartAt AND @Now < C.EndAt;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachCaDangDienRa
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    SELECT
        C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG,
        COUNT(DISTINCT L.MANV), C.TMCUOICA
    FROM dbo.vw_ThongTinCaLamViec C
    LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
    WHERE @Now >= C.StartAt AND @Now < C.EndAt
    GROUP BY C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG, C.TMCUOICA
    ORDER BY C.SOCA;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_LichSuCaLamViec
    @Period VARCHAR(10),
    @StartDate DATE = NULL,
    @EndDate DATE = NULL,
    @Keyword NVARCHAR(200) = N''
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Now DATETIME2(7) = SYSDATETIME();
    DECLARE @Today DATE = CONVERT(DATE, @Now);
    SET @Keyword = COALESCE(@Keyword, N'');

    IF @Period IS NULL OR @Period NOT IN (
        'all', 'today', 'yesterday', '7days', '30days',
        'this_week', 'this_month', 'last_month', 'this_year', 'custom'
    )
        THROW 52301, N'Khoảng thời gian lịch sử ca không hợp lệ.', 1;

    IF @Period = 'custom'
       AND (@StartDate IS NULL OR @EndDate IS NULL OR @StartDate > @EndDate)
        THROW 52302, N'Ngày lọc lịch sử ca không hợp lệ.', 1;

    SELECT
        C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG,
        COUNT(DISTINCT L.MANV), C.TMDAUCA, C.TMCUOICA,
        CASE
            WHEN @Now >= C.StartAt AND @Now < C.EndAt
                THEN N'Đang diễn ra'
            WHEN @Now < C.StartAt
                THEN N'Sắp bắt đầu'
            ELSE N'Đã kết thúc'
        END AS ShiftStatus
    FROM dbo.vw_ThongTinCaLamViec C
    LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
    WHERE (
        @Period = 'all'
        OR (
            @Period = 'today'
            AND C.NGAYLAM >= @Today
            AND C.NGAYLAM < DATEADD(DAY, 1, @Today)
        )
        OR (
            @Period = 'yesterday'
            AND C.NGAYLAM >= DATEADD(DAY, -1, @Today)
            AND C.NGAYLAM < @Today
        )
        OR (
            @Period = '7days'
            AND C.NGAYLAM >= DATEADD(DAY, -6, @Today)
            AND C.NGAYLAM < DATEADD(DAY, 1, @Today)
        )
        OR (
            @Period = '30days'
            AND C.NGAYLAM >= DATEADD(DAY, -29, @Today)
            AND C.NGAYLAM < DATEADD(DAY, 1, @Today)
        )
        OR (
            @Period = 'this_week'
            AND C.NGAYLAM >= DATEADD(
                DAY,
                -(DATEDIFF(DAY, DATEFROMPARTS(1900, 1, 1), @Today) % 7),
                @Today
            )
            AND C.NGAYLAM < DATEADD(DAY, 1, @Today)
        )
        OR (
            @Period = 'this_month'
            AND C.NGAYLAM >= DATEFROMPARTS(YEAR(@Now), MONTH(@Now), 1)
            AND C.NGAYLAM < DATEADD(DAY, 1, @Today)
        )
        OR (
            @Period = 'last_month'
            AND C.NGAYLAM >= DATEADD(
                MONTH, -1, DATEFROMPARTS(YEAR(@Now), MONTH(@Now), 1)
            )
            AND C.NGAYLAM < DATEFROMPARTS(YEAR(@Now), MONTH(@Now), 1)
        )
        OR (
            @Period = 'this_year'
            AND C.NGAYLAM >= DATEFROMPARTS(YEAR(@Now), 1, 1)
            AND C.NGAYLAM < DATEADD(DAY, 1, @Today)
        )
        OR (
            @Period = 'custom'
            AND C.NGAYLAM >= @StartDate
            AND C.NGAYLAM < DATEADD(DAY, 1, @EndDate)
        )
    )
    AND (
        @Keyword = N''
        OR CAST(C.MACA AS NVARCHAR(50)) LIKE N'%' + @Keyword + N'%'
        OR CAST(C.SOCA AS NVARCHAR(10)) LIKE N'%' + @Keyword + N'%'
        OR EXISTS (
            SELECT 1
            FROM dbo.LAMCA LS
            INNER JOIN dbo.NHAN_VIEN NV ON NV.MANV = LS.MANV
            WHERE LS.MACA = C.MACA
              AND (
                  CAST(NV.MANV AS NVARCHAR(50)) LIKE N'%' + @Keyword + N'%'
                  OR COALESCE(NV.TENNV, N'') LIKE N'%' + @Keyword + N'%'
              )
        )
    )
    GROUP BY C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG,
             C.TMDAUCA, C.TMCUOICA, C.StartAt, C.EndAt
    ORDER BY C.NGAYLAM DESC, C.SOCA DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietCaLamViec
    @MACA INT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    SELECT
        C.MACA, C.SOCA, C.NGAYLAM_NGAY,
        C.TGMO, C.TGDONG,
        COUNT(DISTINCT L.MANV),
        C.TMDAUCA, C.TMCUOICA,
        CASE
            WHEN C.TMCUOICA IS NOT NULL THEN N'Đã chốt'
            WHEN @Now < C.StartAt THEN N'Sắp bắt đầu'
            WHEN @Now < C.EndAt THEN N'Đang diễn ra'
            ELSE N'Đã kết thúc'
        END
    FROM dbo.vw_ThongTinCaLamViec C
    LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
    WHERE C.MACA = @MACA
    GROUP BY C.MACA, C.SOCA, C.NGAYLAM_NGAY, C.TGMO, C.TGDONG,
             C.TMDAUCA, C.TMCUOICA, C.StartAt, C.EndAt;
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

GRANT SELECT ON dbo.vw_ThongTinCaLamViec TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LayVaiTroNhanVien TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LayVaiTroNhanVien TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_LayVaiTroNhanVien TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_LayVaiTroNhanVien TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_LayThoiGianMayChu TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LayThoiGianMayChu TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_LayThoiGianMayChu TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_LayThoiGianMayChu TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DanhSachCaNhanVien TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachCaNhanVien TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachCaNhanVien TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachCaNhanVien TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_TomTatCaLamViecQuanLy TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachCaDangDienRa TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LichSuCaLamViec TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietCaLamViec TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhanVienTrongCa TO rl_QuanLy;
GO
