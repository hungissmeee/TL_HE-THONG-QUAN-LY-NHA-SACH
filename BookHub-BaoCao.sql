-- Chọn CSDLQLNHASACH trong SSMS và chạy toàn bộ tệp.
-- Chỉ cập nhật ba thủ tục đọc báo cáo. Giữ nguyên bảng, chứng từ và quyền hiện có.
IF @@TRANCOUNT <> 0 THROW 54035, N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.', 1;
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR OBJECT_ID(N'dbo.vw_ChungTuBanTaiQuay', N'V') IS NULL
   OR COL_LENGTH(N'dbo.PHIEU_NHAP', N'SHDNCC') IS NULL
   OR OBJECT_ID(N'dbo.sp_BaoCaoBanHangNgay', N'P') IS NULL
   OR OBJECT_ID(N'dbo.sp_BaoCaoChiTietDoiTra', N'P') IS NULL
   OR OBJECT_ID(N'dbo.sp_BaoCaoChiTietNhap', N'P') IS NULL
    THROW 54035, N'Cần chọn đúng CSDL BookHub đã có báo cáo và thanh toán tại quầy.', 1;

SET ANSI_NULLS, QUOTED_IDENTIFIER ON;
SET XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoBanHangNgay
    @TuNgay DATE,
    @DenNgay DATE,
    @MANV VARCHAR(20) = NULL,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54001, N''Khoảng ngày báo cáo bán hàng không hợp lệ.'', 1;

    SELECT T.MA_CT, T.NGAY, T.SL, T.TIEN_HANG, T.GIAM,
        CASE WHEN T.TRANGTHAI = 1 THEN T.TIEN_HANG - T.GIAM ELSE 0 END, T.HOAN,
        CASE WHEN T.TRANGTHAI = 1 THEN T.TIEN_HANG - T.GIAM - T.HOAN ELSE 0 END,
        CASE WHEN NV.SO_TRUNG > 1 THEN CONCAT(TRIM(NV.TENNV), N'' · '', NV.MANV)
             ELSE COALESCE(NV.TENNV, T.MANV, N'''') END,
        CASE WHEN C.SOCA IS NULL THEN N''—'' ELSE CONCAT(N''Ca '', C.SOCA) END,
        CASE WHEN T.TRANGTHAI = 1 THEN N''Hợp lệ'' ELSE N''Đã hủy'' END,
        CASE WHEN T.BAN = 1 THEN N''Bán hàng'' ELSE CONCAT(N''Đổi trả · '', T.MAHD) END,
        T.HINH_THUC, T.MA_GIAO_DICH, T.THU_TIEN_MAT, T.THU_CHUYEN_KHOAN
    FROM dbo.vw_ChungTuBanTaiQuay T
    LEFT JOIN (
        SELECT MANV, TENNV, COUNT(*) OVER (PARTITION BY TRIM(TENNV)) AS SO_TRUNG
        FROM dbo.NHAN_VIEN
    ) NV ON NV.MANV = T.MANV
    LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = T.MACA
    WHERE T.NGAY >= @TuNgay AND T.NGAY < DATEADD(DAY, 1, @DenNgay)
      AND (@MANV IS NULL OR T.MANV = @MANV)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''''
           OR T.MA_CT LIKE N''%'' + @TuKhoa + N''%''
           OR T.HINH_THUC LIKE N''%'' + @TuKhoa + N''%''
           OR T.MA_GIAO_DICH LIKE N''%'' + @TuKhoa + N''%''
           OR T.THAM_CHIEU LIKE N''%'' + @TuKhoa + N''%''
           OR T.MAHD LIKE N''%'' + @TuKhoa + N''%''
           OR NV.TENNV LIKE N''%'' + @TuKhoa + N''%''
           OR T.MANV LIKE N''%'' + @TuKhoa + N''%''
           OR CONVERT(NVARCHAR(20), T.MACA) LIKE N''%'' + @TuKhoa + N''%'')
    ORDER BY T.NGAY DESC, T.MA_CT DESC;
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoChiTietDoiTra
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54010, N''Khoảng ngày báo cáo đổi trả không hợp lệ.'', 1;

    SELECT PDT.MAPDT, PDT.NGAY_DOI_TRA, COALESCE(PDT.MAHD, N''''),
        CASE WHEN NV.SO_TRUNG > 1 THEN CONCAT(TRIM(NV.TENNV), N'' · '', NV.MANV)
             ELSE COALESCE(NV.TENNV, N'''') END, COALESCE(PDT.LY_DO, N''''),
        COALESCE(D.SO_DONG, 0), COALESCE(D.SL_HOAN, 0),
        COALESCE(D.SL_DOI, 0), COALESCE(D.SL_NGUYEN, 0),
        COALESCE(D.SL_HONG, 0), COALESCE(PDT.TONG_TIEN_HOAN, 0)
    FROM dbo.PHIEU_DOI_TRA PDT
    LEFT JOIN (
        SELECT MANV, TENNV, COUNT(*) OVER (PARTITION BY TRIM(TENNV)) AS SO_TRUNG
        FROM dbo.NHAN_VIEN
    ) NV ON NV.MANV = PDT.MANV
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
      AND (@TuKhoa IS NULL OR @TuKhoa = N''''
           OR PDT.MAPDT LIKE N''%'' + @TuKhoa + N''%''
           OR PDT.MAHD LIKE N''%'' + @TuKhoa + N''%''
           OR PDT.MANV LIKE N''%'' + @TuKhoa + N''%''
           OR NV.TENNV LIKE N''%'' + @TuKhoa + N''%'')
    ORDER BY PDT.NGAY_DOI_TRA DESC, PDT.MAPDT DESC;
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoChiTietNhap
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54011, N''Khoảng ngày báo cáo phiếu nhập không hợp lệ.'', 1;

    SELECT PN.MAPN, PN.NGAYNHAP, COALESCE(PN.LOAIPHIEUNHAP, N''''),
        CASE WHEN NCC.SO_TRUNG > 1 THEN CONCAT(TRIM(NCC.TENNCC), N'' · '', NCC.MANCC)
             ELSE COALESCE(NCC.TENNCC, PN.MANCC, N'''') END, CT.MASP,
        COALESCE(SP.TENSP, N''''), COALESCE(SP.DVT, N''''),
        COALESCE(CT.SOLUONG, 0), COALESCE(CT.DONGIA, 0),
        COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0),
        COALESCE(PN.SHDNCC, N''''), CASE WHEN NV.SO_TRUNG > 1 THEN CONCAT(TRIM(NV.TENNV), N'' · '', NV.MANV)
             ELSE COALESCE(NV.TENNV, PN.MANV, N'''') END
    FROM dbo.PHIEU_NHAP PN
    INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
    LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
    LEFT JOIN (
        SELECT MANCC, TENNCC, COUNT(*) OVER (PARTITION BY TRIM(TENNCC)) AS SO_TRUNG
        FROM dbo.NHA_CUNG_CAP
    ) NCC ON NCC.MANCC = PN.MANCC
    LEFT JOIN (
        SELECT MANV, TENNV, COUNT(*) OVER (PARTITION BY TRIM(TENNV)) AS SO_TRUNG
        FROM dbo.NHAN_VIEN
    ) NV ON NV.MANV = PN.MANV
    WHERE ISNULL(PN.TRANGTHAI, 1) = 1
      AND PN.NGAYNHAP >= @TuNgay
      AND PN.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''''
           OR PN.MAPN LIKE N''%'' + @TuKhoa + N''%''
           OR CT.MASP LIKE N''%'' + @TuKhoa + N''%''
           OR SP.TENSP LIKE N''%'' + @TuKhoa + N''%''
           OR NCC.TENNCC LIKE N''%'' + @TuKhoa + N''%''
           OR NV.TENNV LIKE N''%'' + @TuKhoa + N''%'')
    ORDER BY PN.NGAYNHAP DESC, PN.MAPN, SP.TENSP;
END;';
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
