/*
    Bước 2. Chạy toàn bộ tệp sau khi database/script.sql hoàn tất.
    Tạo view, hàm, thủ tục, trigger và cấp quyền trên các đối tượng đó.
*/
USE CSDLQLNHASACH;
GO

-- Dừng các batch tiếp theo trong SSMS nếu chưa có đủ cấu trúc và quyền cơ sở.
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
   OR OBJECT_ID(N'dbo.BOOKHUB_RATE_LIMIT', N'U') IS NULL
   OR NOT EXISTS (
       SELECT 1 FROM sys.foreign_keys
       WHERE parent_object_id = OBJECT_ID(N'dbo.DON_HANG_ONLINE')
         AND referenced_object_id = OBJECT_ID(N'dbo.PHUONG_XA')
         AND is_disabled = 0 AND is_not_trusted = 0
   )
   OR NOT EXISTS (SELECT 1 FROM sys.extended_properties WHERE class = 0 AND name = N'BookHub.GHN_ENV')
   OR NOT EXISTS (
       SELECT 1 FROM sys.check_constraints
       WHERE parent_object_id = OBJECT_ID(N'dbo.DON_HANG_ONLINE')
         AND name = N'CK_DH_ONLINE_CHU_SO_HUU' AND is_disabled = 0 AND is_not_trusted = 0
   )
BEGIN
    RAISERROR(N'Chưa cài đủ cấu trúc BookHub. Kiểm tra kết quả database/script.sql.', 16, 1);
    SET NOEXEC ON;
    RETURN;
END;

IF CONVERT(INT, SERVERPROPERTY('ProductMajorVersion')) < 14
   OR (SELECT compatibility_level FROM sys.databases WHERE database_id = DB_ID()) < 130
BEGIN
    RAISERROR(N'Cần SQL Server 2017 trở lên và compatibility level tối thiểu 130 cho STRING_AGG và OPENJSON.', 16, 1);
    SET NOEXEC ON;
    RETURN;
END;
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
GO

IF OBJECT_ID('dbo.CHI_TIET_VOUCHER', 'U') IS NULL
    OR (SELECT COUNT(*) FROM sys.columns WHERE object_id=OBJECT_ID('dbo.CHUONG_TRINH_KM')
        AND name IN ('DON_TOI_THIEU','PHAM_VI','GIAM_TOI_DA','GIOI_HAN_LUOT','NGAN_SACH',
            'GIOI_HAN_TAI_KHOAN','CONG_KHAI','SL_TOI_THIEU','DU_BO')) <> 9
    OR OBJECT_ID('dbo.NHAT_KY_KHUYEN_MAI','U') IS NULL
    OR NOT EXISTS (SELECT 1 FROM sys.columns WHERE object_id=OBJECT_ID('dbo.DON_HANG_ONLINE') AND name='GIAM_VAN_CHUYEN')
    OR NOT EXISTS (SELECT 1 FROM sys.columns WHERE object_id=OBJECT_ID('dbo.CHUONG_TRINH_KM') AND name='MAKM' AND max_length=32)
BEGIN
    RAISERROR(N'Thiếu cấu trúc voucher. Kiểm tra kết quả database/script.sql.', 16, 1);
    SET NOEXEC ON;
    RETURN;
END;
GO

-- Shop không được đọc mã nhân viên hay tự khai người gửi.
CREATE OR ALTER VIEW dbo.vw_TinNhanHoTro AS
SELECT MAKH, MATIN, NOI_DUNG, NGAY_GUI, CASE WHEN MANV IS NULL THEN 0 ELSE 1 END AS NHAN_VIEN
FROM dbo.TIN_NHAN_HO_TRO;
GO
GRANT SELECT ON dbo.vw_TinNhanHoTro TO rl_OnlineStoreApi, rl_NhanVienKho, rl_QuanLy;
GO

-- Chỉ hộp thư nội bộ được đối chiếu người gửi từng tin với hồ sơ nhân viên.
CREATE OR ALTER VIEW dbo.vw_TinNhanHoTroNoiBo AS
SELECT T.MAKH, T.MATIN, T.NOI_DUNG, T.NGAY_GUI, T.MANV, N.TENNV
FROM dbo.TIN_NHAN_HO_TRO T
LEFT JOIN dbo.NHAN_VIEN N ON N.MANV = T.MANV;
GO
GRANT SELECT ON dbo.vw_TinNhanHoTroNoiBo TO rl_QuanLy, rl_NhanVienKho;
GO

-- Chỉ nhân viên được xem danh sách khách đã nhắn tin.
CREATE OR ALTER VIEW dbo.vw_HopThuHoTro AS
SELECT K.MAKH, K.HOTEN, T.MATIN, T.NGAY_GUI, LEFT(T.NOI_DUNG, 120) AS TRICH_DOAN,
       CASE WHEN T.MANV IS NULL THEN 1 ELSE 0 END AS CHO_TRA_LOI, T.MANV, T.TENNV
FROM dbo.KHACH_HANG K
CROSS APPLY (
    SELECT TOP (1) MATIN, NGAY_GUI, NOI_DUNG, MANV, TENNV
    FROM dbo.vw_TinNhanHoTroNoiBo WHERE MAKH = K.MAKH ORDER BY MATIN DESC
) T;
GO
GRANT SELECT ON dbo.vw_HopThuHoTro TO rl_QuanLy, rl_NhanVienKho;
GO

CREATE OR ALTER PROCEDURE dbo.sp_GuiTinNhanHoTro
    @MaKH VARCHAR(20), @Khoa CHAR(32), @NoiDung NVARCHAR(1000)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @Khach VARCHAR(20), @MaNV VARCHAR(20), @MaTin INT, @KetQua VARCHAR(20) = 'sent';
    IF IS_ROLEMEMBER('rl_OnlineStoreApi') <> 1 SET @MaNV = USER_NAME();

    BEGIN TRANSACTION;
    -- Tuần tự hóa cả tin đầu tiên và các lần thử lại trong cùng một hội thoại.
    SELECT @Khach = MAKH FROM dbo.KHACH_HANG WITH (UPDLOCK, HOLDLOCK)
    WHERE MAKH = @MaKH AND TRANGTHAI = 'HOAT_DONG' AND MATKHAU_HASH IS NOT NULL;
    IF NULLIF(@Khoa, '') IS NULL SET @KetQua = 'conflict';
    ELSE IF @Khach IS NULL OR (@MaNV IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM dbo.TIN_NHAN_HO_TRO WHERE MAKH = @Khach AND MANV IS NULL
    )) SET @KetQua = 'missing';
    ELSE IF EXISTS (SELECT 1 FROM dbo.TIN_NHAN_HO_TRO
                    WHERE MAKH = @Khach AND KHOA_GUI = @Khoa)
    BEGIN
        SELECT @MaTin = MATIN FROM dbo.TIN_NHAN_HO_TRO
        WHERE MAKH = @Khach AND KHOA_GUI = @Khoa
          AND NOI_DUNG COLLATE Latin1_General_100_BIN2 = @NoiDung
          AND (MANV = @MaNV OR (MANV IS NULL AND @MaNV IS NULL));
        SET @KetQua = CASE WHEN @MaTin IS NULL THEN 'conflict' ELSE 'replay' END;
    END
    ELSE IF @MaNV IS NULL AND (SELECT COUNT(*) FROM dbo.TIN_NHAN_HO_TRO
        WHERE MAKH = @Khach AND MANV IS NULL AND NGAY_GUI > DATEADD(MINUTE, -1, SYSUTCDATETIME())) >= 20
        SET @KetQua = 'limited';
    ELSE
    BEGIN
        INSERT dbo.TIN_NHAN_HO_TRO (MAKH, MANV, KHOA_GUI, NOI_DUNG) VALUES (@Khach, @MaNV, @Khoa, @NoiDung);
        SET @MaTin = SCOPE_IDENTITY();
    END;
    COMMIT TRANSACTION;
    SELECT @KetQua AS RESULT, @MaTin AS MATIN, @Khach AS MAKH;
END;
GO
GRANT EXECUTE ON dbo.sp_GuiTinNhanHoTro TO rl_OnlineStoreApi, rl_QuanLy, rl_NhanVienKho;
GO

-- Shop chỉ đọc thông tin công khai của yêu cầu. Nhân viên ghi qua thủ tục.
GRANT SELECT (MADH, MAYC, NGAY_YEU_CAU, LY_DO, TRANGTHAI, NGAY_DUYET, PHAN_HOI)
    ON dbo.YEU_CAU_TRA_HANG_ONLINE TO rl_OnlineStoreApi;
GRANT SELECT (MADH, MAYC, NGAY_YEU_CAU, LY_DO, TRANGTHAI, NGAY_DUYET, PHAN_HOI, MANV_LAP, MANV_DUYET, KENH)
    ON dbo.YEU_CAU_TRA_HANG_ONLINE TO rl_QuanLy, rl_NhanVienKho;
GRANT SELECT ON dbo.CHI_TIET_TRA_HANG_ONLINE TO rl_QuanLy, rl_NhanVienKho, rl_OnlineStoreApi;
GO

CREATE OR ALTER PROCEDURE dbo.sp_LapYeuCauTraHangOnline
    @MADH VARCHAR(24), @Khoa VARCHAR(50), @DauVanTay CHAR(64), @LyDo NVARCHAR(500),
    @ChiTiet NVARCHAR(MAX), @SoNgay INT, @Kenh VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @TrangThai VARCHAR(30), @Giao DATETIME2(3), @MaYC INT, @Cu CHAR(64),
            @KetQua VARCHAR(20) = 'created', @BayGio DATETIME2(3);
    DECLARE @Dong TABLE (MASP NVARCHAR(100), SOLUONG INT);
    INSERT INTO @Dong SELECT product_code, quantity FROM OPENJSON(@ChiTiet)
        WITH (product_code NVARCHAR(100), quantity INT);

    BEGIN TRANSACTION;
    -- Tuần tự hóa theo đơn, kể cả khi hai nhân viên cùng tiếp nhận.
    SELECT @TrangThai = TRANGTHAI FROM dbo.DON_HANG_ONLINE WITH (UPDLOCK, HOLDLOCK) WHERE MADH = @MADH;
    SELECT @MaYC = MAYC, @Cu = DAU_VAN_TAY FROM dbo.YEU_CAU_TRA_HANG_ONLINE
        WHERE MADH = @MADH AND KHOA_GUI = @Khoa;
    SELECT @Giao = V.NGAY_GIAO_THANH_CONG FROM (
        SELECT TOP (1) TRANGTHAI, MA_VAN_DON, NGAY_GIAO_THANH_CONG
        FROM dbo.VAN_DON WITH (HOLDLOCK) WHERE MADH = @MADH ORDER BY MAVD DESC
    ) V WHERE V.TRANGTHAI = 'GIAO_THANH_CONG' AND NULLIF(LTRIM(RTRIM(V.MA_VAN_DON)), '') IS NOT NULL;
    SET @BayGio = SYSUTCDATETIME();

    IF @TrangThai IS NULL SET @KetQua = 'missing';
    ELSE IF @MaYC IS NOT NULL SET @KetQua = CASE WHEN @Cu = @DauVanTay THEN 'replay' ELSE 'conflict' END;
    ELSE IF @TrangThai NOT IN ('DA_GIAO','DA_HOAN_TAT') OR @Giao IS NULL OR @Giao > @BayGio
        SET @KetQua = 'undelivered';
    ELSE IF @SoNgay IS NULL OR @SoNgay NOT BETWEEN 1 AND 365 OR @BayGio > DATEADD(DAY, @SoNgay, @Giao)
        SET @KetQua = 'expired';
    ELSE IF @Kenh = 'CHAT' AND NOT EXISTS (
        SELECT 1 FROM dbo.DON_HANG_ONLINE D JOIN dbo.TIN_NHAN_HO_TRO T ON T.MAKH = D.MAKH
        WHERE D.MADH = @MADH AND T.MANV IS NULL
          AND T.NGAY_GUI >= D.NGAYDAT
    ) SET @KetQua = 'no_contact';
    ELSE IF NOT EXISTS (SELECT 1 FROM @Dong)
        OR EXISTS (SELECT MASP FROM @Dong GROUP BY MASP HAVING COUNT(*) > 1)
        OR EXISTS (
            SELECT 1 FROM @Dong D
            LEFT JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = @MADH AND C.MASP = D.MASP
            OUTER APPLY (
                SELECT SUM(T.SOLUONG) AS DA_YEU_CAU
                FROM dbo.CHI_TIET_TRA_HANG_ONLINE T
                JOIN dbo.YEU_CAU_TRA_HANG_ONLINE Y ON Y.MAYC = T.MAYC
                WHERE Y.MADH = @MADH AND T.MASP = C.MASP AND Y.TRANGTHAI <> 'TU_CHOI'
            ) A
            WHERE C.MASP IS NULL OR D.SOLUONG IS NULL OR D.SOLUONG < 1
               OR D.SOLUONG > C.SOLUONG - COALESCE(A.DA_YEU_CAU, 0)
        ) SET @KetQua = 'quantity';
    ELSE
    BEGIN
        INSERT dbo.YEU_CAU_TRA_HANG_ONLINE (MADH, MANV_LAP, KHOA_GUI, DAU_VAN_TAY, LY_DO, NGAY_YEU_CAU, KENH)
            VALUES (@MADH, USER_NAME(), @Khoa, @DauVanTay, @LyDo, @BayGio, @Kenh);
        SET @MaYC = SCOPE_IDENTITY();
        INSERT dbo.CHI_TIET_TRA_HANG_ONLINE (MAYC, MASP, SOLUONG)
            SELECT @MaYC, C.MASP, D.SOLUONG FROM @Dong D
            JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = @MADH AND C.MASP = D.MASP;
    END;
    COMMIT TRANSACTION;
    SELECT @KetQua AS RESULT, @MaYC AS MAYC;
END;
GO
GRANT EXECUTE ON dbo.sp_LapYeuCauTraHangOnline TO rl_QuanLy, rl_NhanVienKho;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DuyetTraHangOnline
    @MADH VARCHAR(24), @MaYC INT, @TrangThai VARCHAR(20), @PhanHoi NVARCHAR(500)
AS
BEGIN
    SET NOCOUNT ON;
    UPDATE dbo.YEU_CAU_TRA_HANG_ONLINE
       SET TRANGTHAI = @TrangThai, MANV_DUYET = USER_NAME(), NGAY_DUYET = SYSUTCDATETIME(), PHAN_HOI = @PhanHoi
     WHERE MADH = @MADH AND MAYC = @MaYC AND TRANGTHAI = 'CHO_DUYET'
       AND @TrangThai IN ('CHO_NHAN_HANG', 'TU_CHOI');
    SELECT @@ROWCOUNT AS UPDATED;
END;
GO
GRANT EXECUTE ON dbo.sp_DuyetTraHangOnline TO rl_QuanLy;
GO

GRANT SELECT, INSERT ON dbo.YEU_CAU_HUY_DON TO rl_QuanLy;
REVOKE DELETE ON dbo.YEU_CAU_HUY_DON FROM rl_QuanLy;
GRANT SELECT (MADH, LY_DO) ON dbo.YEU_CAU_HUY_DON TO rl_NhanVienKho;
GO

-- Chỉ công bố lý do khi đơn đã hủy. Không trả mã nhân viên hoặc ghi chú đối soát.
CREATE OR ALTER VIEW dbo.vw_LyDoHuyDon
AS
SELECT Y.MADH, Y.LY_DO
FROM dbo.YEU_CAU_HUY_DON Y
JOIN dbo.DON_HANG_ONLINE D ON D.MADH = Y.MADH
WHERE D.TRANGTHAI = 'DA_HUY';
GO
GRANT SELECT ON dbo.vw_LyDoHuyDon TO rl_OnlineStoreApi;
GO

-- Mỗi đơn chỉ xuất hiện một lần trong từng nhóm, có thể đồng thời chờ nhập kho và hoàn tiền.
-- Dùng mốc của chính nghiệp vụ để việc xử lý nhóm này không đặt lại thời gian chờ của nhóm khác.
CREATE OR ALTER VIEW dbo.vw_ViecCanXuLyDonOnline
AS
WITH Pending AS (
    SELECT D.MADH, D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN, D.NGAY_NHAP_LAI,
           COALESCE(D.NGAYCAPNHAT, D.NGAYDAT) AS NGAYCAPNHAT, Y.NGAY_YEU_CAU,
           V.TRANGTHAI AS VAN_DON, V.MA_VAN_DON, G.TRANGTHAI_GHN, G.DONG_BO_LAN_CUOI,
           CASE WHEN EXISTS (SELECT 1 FROM dbo.GIU_HANG_DON_HANG H
               WHERE H.MADH=D.MADH AND H.TRANGTHAI='DA_XUAT') THEN 1 ELSE 0 END AS DA_XUAT,
           (SELECT MAX(L.NGAYCAPNHAT) FROM dbo.LICH_SU_VAN_DON L
               WHERE L.MAVD=V.MAVD AND L.TRANGTHAI='DA_HOAN_VE') AS NGAY_HOAN_VE,
           (SELECT MIN(COALESCE(T.NGAYCAPNHAT,T.NGAYTAO)) FROM dbo.GIAO_DICH_THANH_TOAN T
               WHERE T.MADH=D.MADH AND T.TRANGTHAI='CHO_HOAN_TIEN') AS NGAY_CHO_HOAN
    FROM dbo.DON_HANG_ONLINE D
    LEFT JOIN dbo.YEU_CAU_HUY_DON Y ON Y.MADH=D.MADH
    OUTER APPLY (
        SELECT TOP (1) MAVD, TRANGTHAI, MA_VAN_DON FROM dbo.VAN_DON
        WHERE MADH=D.MADH ORDER BY MAVD DESC
    ) V
    LEFT JOIN dbo.GHN_VAN_DON G ON G.MAVD=V.MAVD
    WHERE D.TRANGTHAI IN ('DANG_CHUAN_BI','DANG_GIAO','YEU_CAU_HOAN_TRA')
       OR (D.TRANGTHAI='DA_HUY' AND D.NGAY_NHAP_LAI IS NULL)
       OR D.TRANGTHAI_THANH_TOAN IN ('CHO_HOAN_TIEN','COD_CHO_THU')
)
SELECT P.MADH, A.LOAI, A.CHO_TU, P.DONG_BO_LAN_CUOI
FROM Pending P CROSS APPLY (VALUES
    ('cancel', CASE WHEN P.TRANGTHAI IN ('DANG_CHUAN_BI','DANG_GIAO') AND P.VAN_DON='CHO_LAY_HANG'
         AND P.TRANGTHAI_GHN IN ('ready_to_pick','picking','money_collect_picking') THEN P.NGAY_YEU_CAU END),
    ('missing', CASE WHEN P.TRANGTHAI IN ('DANG_CHUAN_BI','DANG_GIAO')
         AND P.DA_XUAT=1 AND NULLIF(P.MA_VAN_DON,'') IS NULL THEN P.NGAYCAPNHAT END),
    ('restock', CASE WHEN P.TRANGTHAI IN ('YEU_CAU_HOAN_TRA','DA_HUY')
         AND P.VAN_DON='DA_HOAN_VE' AND P.NGAY_NHAP_LAI IS NULL AND P.DA_XUAT=1
         THEN COALESCE(P.NGAY_HOAN_VE,P.NGAYCAPNHAT) END),
    ('cod', CASE WHEN P.TRANGTHAI IN ('DA_GIAO','DA_HOAN_TAT')
         AND P.TRANGTHAI_THANH_TOAN='COD_CHO_THU' THEN P.NGAYCAPNHAT END),
    ('refund', CASE WHEN P.TRANGTHAI_THANH_TOAN='CHO_HOAN_TIEN'
         THEN COALESCE(P.NGAY_CHO_HOAN,P.NGAYCAPNHAT) END)
) A(LOAI, CHO_TU) WHERE A.CHO_TU IS NOT NULL
UNION ALL
SELECT MADH, 'returns', MIN(NGAY_YEU_CAU), NULL
FROM dbo.YEU_CAU_TRA_HANG_ONLINE WHERE TRANGTHAI = 'CHO_DUYET' GROUP BY MADH;
GO
GRANT SELECT ON dbo.vw_ViecCanXuLyDonOnline TO rl_QuanLy;
GO

/* =========================================================
   1. READ MODELS - VIEWS
   ========================================================= */

-- Dùng cùng một số lượng đang giữ cho quầy, Shop và giao dịch kho.
CREATE OR ALTER VIEW dbo.vw_SoLuongGiuOnline
AS
SELECT G.MASP, SUM(CONVERT(BIGINT, C.SOLUONG)) AS GIU
FROM dbo.GIU_HANG_DON_HANG G
JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = G.MADH AND C.MASP = G.MASP
JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
WHERE G.TRANGTHAI = 'DANG_GIU' AND (D.HAN_GIU IS NULL OR D.HAN_GIU > SYSUTCDATETIME())
GROUP BY G.MASP;
GO
GRANT SELECT ON dbo.vw_SoLuongGiuOnline TO rl_OnlineStoreApi, rl_ThuNgan, rl_QuanLy, rl_NhanVienKho;
GRANT UPDATE (GIAVON_XUAT) ON dbo.GIU_HANG_DON_HANG TO rl_QuanLy, rl_NhanVienKho;
DENY SELECT (GIAVON_XUAT) ON dbo.GIU_HANG_DON_HANG TO rl_OnlineStoreApi;
DENY UPDATE (GIAVON_XUAT) ON dbo.GIU_HANG_DON_HANG TO rl_OnlineStoreApi;
GO

CREATE OR ALTER VIEW dbo.vw_ThongTinSanPham
AS
SELECT
    SP.MASP, SP.TENSP, SP.DVT, SP.GIANHAP, SP.GIABAN,
    SP.SLTON, SP.VAT, SP.IS_DELETED, SP.BARCODE,
    CASE WHEN S.MASP IS NOT NULL THEN N'Sách'
         WHEN SPK.MASP IS NOT NULL THEN N'Sản phẩm khác'
         ELSE N'Chưa phân loại' END AS LOAI_SAN_PHAM,
    S.ISBN, S.NAMXB, S.MANXB, NXB.TENNXB,
    DMS.TENDMS,
    SPK.NGAYSX, SPK.MATH, TH.TENTH, TH.XUATXU,
    SP.MO_TA_NGAN, SP.MO_TA_CHI_TIET, SP.HIEN_THI_ONLINE, SP.NGAY_CAP_NHAT_WEB,
    SP.SLTON - COALESCE(H.GIU, 0) AS SL_KHA_DUNG,
    SP.KHOI_LUONG_G, SP.DAI_MM, SP.RONG_MM, SP.CAO_MM
FROM dbo.SAN_PHAM SP
LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = SP.MASP
LEFT JOIN dbo.SACH S ON S.MASP = SP.MASP
LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = SP.MASP
LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
OUTER APPLY (
    SELECT STRING_AGG(D.TENDMS, N', ') AS TENDMS
    FROM dbo.THUOC_DMS TD
    JOIN dbo.DANH_MUC_SACH D ON D.MADMS = TD.MADMS
    WHERE TD.MASP = SP.MASP
) DMS;
GO

CREATE OR ALTER VIEW dbo.vw_DanhSachHoaDon
AS
SELECT
    HD.MAHD, HD.NGAYLAP, HD.TIENKHACHDUA, HD.TRANGTHAI,
    HD.MANV, NV.TENNV, HD.MACA, C.SOCA,
    HD.MAKM, KM.TENKM, KM.TYLEGIAM,
    COALESCE(T.TIEN_HANG, 0) AS TIEN_HANG,
    ROUND(COALESCE(T.TIEN_HANG, 0) * COALESCE(KM.TYLEGIAM, 0) / 100.0, 2) AS TIEN_GIAM,
    COALESCE(T.TIEN_HANG, 0)
      - ROUND(COALESCE(T.TIEN_HANG, 0) * COALESCE(KM.TYLEGIAM, 0) / 100.0, 2) AS TONG_THANH_TOAN
FROM dbo.HOA_DON HD
LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = HD.MANV
LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
OUTER APPLY (
    SELECT SUM(CT.DONGIA * CT.SOLUONG) AS TIEN_HANG
    FROM dbo.CHI_TIET_HOA_DON CT
    WHERE CT.MAHD = HD.MAHD
) T;
GO

CREATE OR ALTER VIEW dbo.vw_ChiTietHoaDon
AS
SELECT
    HD.MAHD, HD.NGAYLAP, HD.TRANGTHAI,
    HD.MANV, NV.TENNV, HD.MACA, C.SOCA,
    HD.MAKM, KM.TENKM, KM.TYLEGIAM,
    CT.MASP, SP.TENSP, SP.DVT,
    CT.DONGIA, CT.SOLUONG, CT.VAT, CT.GIAVON,
    CAST(CT.DONGIA * CT.SOLUONG AS DECIMAL(28,2)) AS THANH_TIEN_TRUOC_GIAM
FROM dbo.HOA_DON HD
INNER JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = HD.MANV
LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM;
GO

CREATE OR ALTER VIEW dbo.vw_DanhSachPhieuNhap
AS
SELECT
    PN.MAPN, PN.NGAYNHAP, PN.LOAIPHIEUNHAP, PN.SHDNCC,
    COALESCE(T.TONGTRIGIA, 0) AS TONGTRIGIA,
    PN.TRANGTHAI, PN.MANV, NV.TENNV, PN.MANCC, NCC.TENNCC
FROM dbo.PHIEU_NHAP PN
LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PN.MANV
LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC
OUTER APPLY (
    SELECT SUM(CAST(CT.SOLUONG * CT.DONGIA AS DECIMAL(28,2))) AS TONGTRIGIA
    FROM dbo.CHI_TIET_PHIEU_NHAP CT WHERE CT.MAPN = PN.MAPN
) T;
GO

CREATE OR ALTER VIEW dbo.vw_ChiTietPhieuNhap
AS
SELECT
    PN.MAPN, PN.NGAYNHAP, PN.TRANGTHAI, PN.MANCC, NCC.TENNCC,
    PN.MANV, NV.TENNV, PN.LOAIPHIEUNHAP,
    CT.MASP, SP.TENSP, SP.DVT,
    CT.SOLUONG, CT.DONGIA, CT.VAT,
    CAST(CT.SOLUONG * CT.DONGIA AS DECIMAL(28,2)) AS THANH_TIEN
FROM dbo.PHIEU_NHAP PN
INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC
LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PN.MANV;
GO

CREATE OR ALTER VIEW dbo.vw_TinhHinhTonKho
AS
SELECT
    SP.MASP, SP.TENSP, SP.DVT, SP.GIANHAP, SP.GIABAN,
    SP.SLTON, SP.VAT, SP.IS_DELETED, SP.BARCODE,
    CAST(SP.SLTON * SP.GIANHAP AS DECIMAL(28,2)) AS GIA_TRI_TON,
    CASE WHEN SP.SLTON = 0 THEN N'Hết hàng'
         WHEN SP.SLTON <= 5 THEN N'Sắp hết'
         ELSE N'Còn hàng' END AS TINH_TRANG
FROM dbo.SAN_PHAM SP;
GO

CREATE OR ALTER VIEW dbo.vw_ChiTietDoiTra
AS
SELECT
    PDT.MAPDT, PDT.NGAY_DOI_TRA, PDT.LY_DO,
    PDT.TONG_TIEN_HOAN, PDT.MAHD, HD.NGAYLAP,
    PDT.MANV, NV.TENNV,
    CT.MASP, SP.TENSP, CT.SOLUONG,
    CT.TINHTRANGHANG, CT.HINH_THUC_XU_LY
FROM dbo.PHIEU_DOI_TRA PDT
INNER JOIN dbo.CHI_TIET_DOI_TRA CT ON CT.MAPDT = PDT.MAPDT
LEFT JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PDT.MANV
LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP;
GO

CREATE OR ALTER VIEW dbo.vw_ThongTinCaLamViec
AS
SELECT
    C.MACA, C.SOCA, C.NGAYLAM,
    C.TGMO, C.TGDONG,
    -- TIME chuyển sang DATETIME2 có ngày gốc 1900-01-01. Cộng số ngày để giữ cả phần lẻ giây.
    DATEADD(DAY, DATEDIFF(DAY, '19000101', C.NGAYLAM), CAST(C.TGMO AS DATETIME2)) AS StartAt,
    DATEADD(DAY, DATEDIFF(DAY, '19000101', C.NGAYLAM) + CASE WHEN C.TGDONG < C.TGMO THEN 1 ELSE 0 END,
            CAST(C.TGDONG AS DATETIME2)) AS EndAt,
    C.TMDAUCA, C.TMCUOICA
FROM dbo.CA_LAM_VIEC C;
GO

-- Hạn mức được tính từ chứng từ còn hiệu lực. Hủy đơn tự trả lượt và tiền đúng một lần.
CREATE OR ALTER VIEW dbo.vw_SuDungVoucherShop
AS
SELECT D.MAKM, COUNT_BIG(*) AS LUOT_DUNG, SUM(CAST(COALESCE(L.GIAM,0) AS DECIMAL(28,2)) + D.GIAM_VAN_CHUYEN) AS DA_GIAM
FROM dbo.DON_HANG_ONLINE D
OUTER APPLY (
    SELECT SUM(C.TIEN_GIAM) AS GIAM FROM dbo.CHI_TIET_DON_HANG_ONLINE C WHERE C.MADH=D.MADH
) L
WHERE D.MAKM IS NOT NULL AND D.TRANGTHAI <> 'DA_HUY'
GROUP BY D.MAKM;
GO

CREATE OR ALTER VIEW dbo.vw_DanhSachKhuyenMai
AS
SELECT
    KM.MAKM, KM.TENKM, KM.TYLEGIAM, KM.NGAYBD, KM.NGAYKT,
    ISNULL(KM.IS_DELETED, 0) AS IS_DELETED,
    CASE
        WHEN ISNULL(KM.IS_DELETED, 0) = 1 THEN N'Đã xóa'
        WHEN KM.NGAYBD > DATEADD(HOUR,7,SYSUTCDATETIME()) THEN N'Sắp diễn ra'
        WHEN KM.NGAYKT < DATEADD(HOUR,7,SYSUTCDATETIME()) THEN N'Đã kết thúc'
        ELSE N'Đang áp dụng'
    END AS TRANGTHAI, KM.PHAM_VI, KM.DON_TOI_THIEU,
    CONVERT(BIT, CASE WHEN EXISTS (SELECT 1 FROM dbo.HOA_DON H WHERE H.MAKM=KM.MAKM)
                        OR EXISTS (SELECT 1 FROM dbo.DON_HANG_ONLINE D WHERE D.MAKM=KM.MAKM)
                      THEN 1 ELSE 0 END) AS DA_SU_DUNG, KM.GIAM_TOI_DA, KM.GIOI_HAN_LUOT, KM.NGAN_SACH,
    COALESCE(U.LUOT_DUNG,0) AS LUOT_DUNG, COALESCE(U.DA_GIAM,0) AS DA_GIAM,
    KM.GIOI_HAN_TAI_KHOAN, KM.CONG_KHAI, KM.SL_TOI_THIEU, KM.DU_BO
FROM dbo.CHUONG_TRINH_KM KM
LEFT JOIN dbo.vw_SuDungVoucherShop U ON U.MAKM=KM.MAKM;
GO

-- Hóa đơn hoặc đơn Shop đã hủy vẫn là chứng từ lịch sử.
CREATE OR ALTER VIEW dbo.vw_MatHangVoucher AS
SELECT V.MAKM, V.MASP, V.LOAI, V.GIA_TRI, S.TENSP,
       CONVERT(BIT, CASE WHEN EXISTS (
           SELECT 1 FROM dbo.DON_HANG_ONLINE D
           JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=D.MADH
           WHERE D.MAKM=V.MAKM AND C.MASP=V.MASP AND C.TIEN_GIAM>0
       ) THEN 1 ELSE 0 END) AS DA_SU_DUNG
FROM dbo.CHI_TIET_VOUCHER V JOIN dbo.SAN_PHAM S ON S.MASP=V.MASP;
GO
GRANT SELECT ON dbo.vw_MatHangVoucher TO rl_QuanLy;
GO

CREATE OR ALTER TRIGGER dbo.trg_KhoaDieuKienKhuyenMai ON dbo.CHUONG_TRINH_KM
AFTER UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF (UPDATE(MAKM) OR UPDATE(TYLEGIAM) OR UPDATE(NGAYBD) OR UPDATE(NGAYKT) OR UPDATE(IS_DELETED)
        OR UPDATE(PHAM_VI) OR UPDATE(DON_TOI_THIEU) OR UPDATE(GIAM_TOI_DA)
        OR UPDATE(GIOI_HAN_LUOT) OR UPDATE(NGAN_SACH) OR UPDATE(GIOI_HAN_TAI_KHOAN)
        OR UPDATE(CONG_KHAI) OR UPDATE(SL_TOI_THIEU) OR UPDATE(DU_BO))
       AND EXISTS (SELECT 1 FROM inserted I JOIN dbo.vw_DanhSachKhuyenMai K ON K.MAKM=I.MAKM WHERE K.DA_SU_DUNG=1)
        THROW 52610, N'Đã có chứng từ. Chỉ được đổi tên và điều chỉnh mặt hàng chưa dùng mã.', 1;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_KhoaMatHangVoucher ON dbo.CHI_TIET_VOUCHER
AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT 1 FROM deleted V JOIN dbo.DON_HANG_ONLINE D ON D.MAKM=V.MAKM
        JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=D.MADH AND C.MASP=V.MASP
        WHERE C.TIEN_GIAM>0
    )
        THROW 52611, N'Mặt hàng đã được giảm bằng mã này. Hãy tải lại danh sách trước khi sửa.', 1;
END;
GO

-- Nhật ký dùng tài khoản SQL thực hiện thao tác, cùng giao dịch với thay đổi.
CREATE OR ALTER TRIGGER dbo.trg_NhatKyKhuyenMai ON dbo.CHUONG_TRINH_KM
AFTER INSERT, UPDATE AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @DoiMa BIT=0;
    IF UPDATE(MAKM) AND EXISTS (SELECT MAKM FROM deleted EXCEPT SELECT MAKM FROM inserted)
    BEGIN
        IF (SELECT COUNT(*) FROM inserted)<>1
            THROW 52614, N'Chỉ đổi từng mã khuyến mãi một.', 1;
        SET @DoiMa=1;
        UPDATE dbo.NHAT_KY_KHUYEN_MAI SET MAKM=(SELECT MAKM FROM inserted) WHERE MAKM=(SELECT MAKM FROM deleted);
    END;
    INSERT dbo.NHAT_KY_KHUYEN_MAI(MAKM, THAO_TAC, TRUOC, SAU)
    SELECT I.MAKM, CASE WHEN D.MAKM IS NULL THEN 'create'
                         WHEN D.IS_DELETED=0 AND I.IS_DELETED=1 THEN 'stop' ELSE 'edit' END,
           J.TRUOC, J.SAU
    FROM inserted I LEFT JOIN deleted D ON D.MAKM=I.MAKM OR @DoiMa=1
    CROSS APPLY (SELECT
        CASE WHEN D.MAKM IS NOT NULL THEN (SELECT D.* FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES) END,
        (SELECT I.* FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES)
    ) J(TRUOC,SAU)
    WHERE D.MAKM IS NULL OR J.TRUOC COLLATE Latin1_General_100_BIN2 <> J.SAU;
END;
GO
CREATE OR ALTER TRIGGER dbo.trg_NhatKyMatHangVoucher ON dbo.CHI_TIET_VOUCHER
AFTER INSERT, UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    -- Đổi mã theo khóa ngoại đã được ghi ở chương trình.
    IF UPDATE(MAKM) AND EXISTS (SELECT 1 FROM deleted) AND EXISTS (SELECT 1 FROM inserted) RETURN;
    INSERT dbo.NHAT_KY_KHUYEN_MAI(MAKM, THAO_TAC, TRUOC, SAU)
    SELECT COALESCE(I.MAKM,D.MAKM),
           CASE WHEN I.MASP IS NULL THEN 'remove_item' WHEN D.MASP IS NULL THEN 'add_item' ELSE 'edit_item' END,
           CASE WHEN D.MASP IS NOT NULL THEN (SELECT D.MASP,D.LOAI,D.GIA_TRI FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) END,
           CASE WHEN I.MASP IS NOT NULL THEN (SELECT I.MASP,I.LOAI,I.GIA_TRI FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) END
    FROM inserted I FULL JOIN deleted D ON I.MAKM=D.MAKM AND I.MASP=D.MASP
    WHERE D.MASP IS NULL OR I.MASP IS NULL OR D.LOAI<>I.LOAI OR D.GIA_TRI<>I.GIA_TRI;
END;
GO
GRANT SELECT ON dbo.NHAT_KY_KHUYEN_MAI TO rl_QuanLy;
GO

-- NULL chỉ liệt kê mã công khai. Tra mã riêng cần cung cấp đúng mã.
CREATE OR ALTER PROCEDURE dbo.sp_TraVoucherShop @Ma VARCHAR(32), @Gio NVARCHAR(MAX), @MaKH VARCHAR(20)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    -- Kiểm tra lại khi đặt trong giao dịch đang giữ khóa BookHubOnline:StockReservation.
    SELECT K.MAKM, K.TYLEGIAM, K.PHAM_VI, C.MASP, C.LOAI, C.GIA_TRI, K.DON_TOI_THIEU, K.GIAM_TOI_DA,
           NULLIF(K.GIOI_HAN_LUOT,0) - COALESCE(U.LUOT_DUNG,0) AS LUOT_CON_LAI,
           NULLIF(K.NGAN_SACH,0) - CAST(COALESCE(U.DA_GIAM,0) AS DECIMAL(28,2)) AS NGAN_SACH_CON_LAI,
           K.GIOI_HAN_TAI_KHOAN, A.DA_DUNG, K.SL_TOI_THIEU, K.DU_BO, B.SO_MON,
           K.TENKM, K.NGAYKT, B.VI_DU
    FROM dbo.CHUONG_TRINH_KM K WITH (REPEATABLEREAD)
    LEFT JOIN dbo.vw_SuDungVoucherShop U ON U.MAKM=K.MAKM AND (K.GIOI_HAN_LUOT>0 OR K.NGAN_SACH>0)
    OUTER APPLY (
        SELECT COUNT_BIG(*) AS DA_DUNG FROM dbo.DON_HANG_ONLINE D
        WHERE K.GIOI_HAN_TAI_KHOAN>0 AND D.MAKM=K.MAKM AND D.MAKH=@MaKH AND D.TRANGTHAI<>'DA_HUY'
    ) A
    OUTER APPLY (
        SELECT COUNT(*) AS SO_MON,
            CASE WHEN @Ma IS NULL THEN (SELECT TOP (8) S.TENSP AS name
                FROM dbo.CHI_TIET_VOUCHER V JOIN dbo.SAN_PHAM S ON S.MASP=V.MASP
                WHERE V.MAKM=K.MAKM AND S.IS_DELETED=0 AND S.HIEN_THI_ONLINE=1
                ORDER BY S.MASP FOR JSON PATH) END AS VI_DU
        FROM dbo.CHI_TIET_VOUCHER M WHERE M.MAKM=K.MAKM
    ) B
    LEFT JOIN dbo.CHI_TIET_VOUCHER C WITH (REPEATABLEREAD) ON C.MAKM=K.MAKM
        AND C.MASP IN (SELECT value FROM OPENJSON(@Gio))
    WHERE ((@Ma IS NULL AND K.CONG_KHAI=1) OR K.MAKM=@Ma)
      AND K.PHAM_VI<>'pos' AND K.IS_DELETED=0
      AND DATEADD(HOUR,7,SYSUTCDATETIME()) BETWEEN K.NGAYBD AND K.NGAYKT;
END;
GO
GRANT EXECUTE ON dbo.sp_TraVoucherShop TO rl_OnlineStoreApi;
GO

CREATE OR ALTER VIEW dbo.vw_TongTienDonHangOnline
AS
SELECT D.MADH,
    CAST(COALESCE(L.TIEN_HANG, 0) AS DECIMAL(15,2)) AS TIEN_HANG,
    CAST(COALESCE(L.TIEN_GIAM, 0) AS DECIMAL(15,2)) AS TIEN_GIAM,
    CAST(COALESCE(L.TIEN_HANG, 0) - COALESCE(L.TIEN_GIAM, 0)
         + D.PHI_VAN_CHUYEN AS DECIMAL(15,2)) AS TONG_THANH_TOAN,
    D.MAKM, D.GIAM_VAN_CHUYEN
FROM dbo.DON_HANG_ONLINE D
OUTER APPLY (
    SELECT SUM(CAST(CT.DONGIA * CT.SOLUONG AS DECIMAL(28,2))) AS TIEN_HANG,
           SUM(CAST(CT.TIEN_GIAM AS DECIMAL(28,2))) AS TIEN_GIAM
    FROM dbo.CHI_TIET_DON_HANG_ONLINE CT WHERE CT.MADH = D.MADH
) L;
GO
GRANT SELECT ON dbo.vw_TongTienDonHangOnline TO rl_OnlineStoreApi;
GRANT SELECT ON dbo.vw_TongTienDonHangOnline TO rl_QuanLy;
GRANT SELECT ON dbo.vw_TongTienDonHangOnline TO rl_NhanVienKho;
GO

-- Một cấu hình cho cả CSDL. Chặn nhầm môi trường cả khi hai bên có cùng mã.
CREATE OR ALTER FUNCTION dbo.fn_MoiTruongGHN()
RETURNS VARCHAR(10)
AS
BEGIN
    RETURN (SELECT CONVERT(VARCHAR(10), value) FROM sys.extended_properties
            WHERE class = 0 AND name = N'BookHub.GHN_ENV');
END;
GO
GRANT EXECUTE ON dbo.fn_MoiTruongGHN TO rl_OnlineStoreApi, rl_QuanLy, rl_NhanVienKho;
GO

-- Đơn giữ MAPX và địa chỉ chi tiết riêng, độc lập với sổ của khách.
CREATE OR ALTER VIEW dbo.vw_DiaGioiDonHang
AS
SELECT P.MAPX, P.TENPX, T.MATT, T.TENTT
FROM dbo.PHUONG_XA P
JOIN dbo.TINH_THANH T ON T.MATT = P.MATT;
GO
CREATE OR ALTER VIEW dbo.vw_DiaChiKhachHang
AS
SELECT A.MADC, A.MAKH, A.TENNGUOINHAN, A.SDT_NGUOINHAN, A.DIACHI_CHI_TIET,
       A.MACDINH, G.MATT, A.MAPX, G.TENTT, G.TENPX
FROM dbo.DIA_CHI_KHACH_HANG A
JOIN dbo.vw_DiaGioiDonHang G ON G.MAPX = A.MAPX;
GO
GRANT SELECT ON dbo.vw_DiaChiKhachHang TO rl_OnlineStoreApi;
GO

-- Giữ khóa đọc chung trên mã đã có đến cuối giao dịch lưu địa chỉ hoặc đặt đơn.
-- Chỉ khi thiếu mã mới khóa khoảng và đọc lại, luôn theo thứ tự tỉnh rồi phường.
CREATE OR ALTER PROCEDURE dbo.sp_LuuDiaGioi
    @GhnEnv VARCHAR(20), @MATT INT, @MAPX INT, @TENTT NVARCHAR(4000), @TENPX NVARCHAR(4000)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @Env VARCHAR(10) = dbo.fn_MoiTruongGHN();
    IF NULLIF(@GhnEnv, '') IS NULL OR @Env IS NULL OR DATALENGTH(@GhnEnv) <> DATALENGTH(@Env)
       OR @GhnEnv COLLATE Latin1_General_100_BIN2 <> @Env
        THROW 54107, N'Môi trường GHN không khớp với CSDL.', 1;
    -- Nhận chuỗi rộng hơn cột để phát hiện cả dấu cách vượt quá độ dài lưu trữ.
    IF @MATT IS NULL OR @MAPX IS NULL OR @TENTT IS NULL OR @TENPX IS NULL
       OR DATALENGTH(@TENTT) NOT BETWEEN 2 AND 200 OR DATALENGTH(@TENPX) NOT BETWEEN 2 AND 240
       OR DATALENGTH(@TENTT) <> DATALENGTH(TRIM(@TENTT))
       OR DATALENGTH(@TENPX) <> DATALENGTH(TRIM(@TENPX))
        THROW 54106, N'Thiếu mã hoặc tên địa giới không hợp lệ.', 1;

    BEGIN TRANSACTION;
    DECLARE @Tinh NVARCHAR(100), @Phuong NVARCHAR(120), @TinhCuaPhuong INT;
    SELECT @Tinh = TENTT FROM dbo.TINH_THANH WITH (REPEATABLEREAD) WHERE MATT = @MATT;
    IF @Tinh IS NULL
        SELECT @Tinh = TENTT FROM dbo.TINH_THANH WITH (UPDLOCK, HOLDLOCK) WHERE MATT = @MATT;
    IF @Tinh IS NULL
        INSERT dbo.TINH_THANH (MATT, TENTT) VALUES (@MATT, @TENTT);
    ELSE IF @Tinh COLLATE Latin1_General_100_BIN2 <> @TENTT
        THROW 54106, N'Mã tỉnh/thành đã có tên khác trong danh mục.', 1;

    SELECT @Phuong = TENPX, @TinhCuaPhuong = MATT
    FROM dbo.PHUONG_XA WITH (REPEATABLEREAD) WHERE MAPX = @MAPX;
    IF @Phuong IS NULL
        SELECT @Phuong = TENPX, @TinhCuaPhuong = MATT
        FROM dbo.PHUONG_XA WITH (UPDLOCK, HOLDLOCK) WHERE MAPX = @MAPX;
    IF @Phuong IS NULL
        INSERT dbo.PHUONG_XA (MAPX, TENPX, MATT) VALUES (@MAPX, @TENPX, @MATT);
    ELSE IF @TinhCuaPhuong <> @MATT OR @Phuong COLLATE Latin1_General_100_BIN2 <> @TENPX
        THROW 54106, N'Mã phường/xã đã có tên hoặc tỉnh/thành khác trong danh mục.', 1;
    COMMIT TRANSACTION;
END;
GO
GRANT EXECUTE ON dbo.sp_LuuDiaGioi TO rl_OnlineStoreApi;
GO
GRANT SELECT ON dbo.vw_DiaGioiDonHang TO rl_OnlineStoreApi, rl_QuanLy, rl_NhanVienKho;
GO

CREATE OR ALTER VIEW dbo.VW_ONLINE_KHACH_HANG_TAO
AS
    SELECT MAKH, HOTEN, EMAIL, SDT, TRANGTHAI, MATKHAU_HASH,
           EMAIL_DA_XAC_THUC, YEU_CAU_XAC_THUC_EMAIL
    FROM dbo.KHACH_HANG;
GO
CREATE OR ALTER VIEW dbo.VW_ONLINE_DON_HANG_TAO
AS
    SELECT
        MADH, MAKH, MAKM, TRANGTHAI, TRANGTHAI_THANH_TOAN,
        TEN_NGUOI_NHAN, SDT_NGUOI_NHAN, EMAIL_NGUOI_NHAN,
        MAPX, DIA_CHI_GIAO_HANG,
        GHICHU, PHI_VAN_CHUYEN, GIAM_VAN_CHUYEN, HAN_GIU,
        IDEMPOTENCY_KEY, SESSION_KEY, REQUEST_FINGERPRINT, NGAYCAPNHAT
    FROM dbo.DON_HANG_ONLINE;
GO

REVOKE INSERT ON OBJECT::dbo.KHACH_HANG FROM rl_OnlineStoreApi;
REVOKE INSERT ON OBJECT::dbo.DON_HANG_ONLINE FROM rl_OnlineStoreApi;
GRANT INSERT ON OBJECT::dbo.VW_ONLINE_KHACH_HANG_TAO TO rl_OnlineStoreApi;
GRANT INSERT ON OBJECT::dbo.VW_ONLINE_DON_HANG_TAO TO rl_OnlineStoreApi;
GO

/* =========================================================
   2. TRIGGERS - DATA INTEGRITY
   ========================================================= */

-- MADH chỉ nằm trên phiếu trả. Bảo vệ liên kết với dòng đặt hàng ở cả ba hướng ghi.
CREATE OR ALTER TRIGGER dbo.trg_ChiTietTraOnline_KiemTraDong
ON dbo.CHI_TIET_TRA_HANG_ONLINE AFTER INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT 1 FROM inserted I
        JOIN dbo.YEU_CAU_TRA_HANG_ONLINE Y WITH (HOLDLOCK) ON Y.MAYC = I.MAYC
        WHERE NOT EXISTS (SELECT 1 FROM dbo.CHI_TIET_DON_HANG_ONLINE C WITH (HOLDLOCK)
                          WHERE C.MADH = Y.MADH AND C.MASP = I.MASP)
    ) THROW 51025, N'Sản phẩm trả không thuộc đơn hàng của phiếu.', 1;
END;
GO
CREATE OR ALTER TRIGGER dbo.trg_TraOnline_GiuDonGoc
ON dbo.YEU_CAU_TRA_HANG_ONLINE AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF UPDATE(MADH) AND EXISTS (
        SELECT 1 FROM inserted I JOIN deleted D ON D.MAYC = I.MAYC WHERE D.MADH <> I.MADH
    ) THROW 51026, N'Không thể chuyển phiếu trả sang đơn khác.', 1;
END;
GO
CREATE OR ALTER TRIGGER dbo.trg_ChiTietDonOnline_GiuDongDaTra
ON dbo.CHI_TIET_DON_HANG_ONLINE AFTER UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT 1 FROM deleted D
        JOIN dbo.YEU_CAU_TRA_HANG_ONLINE Y WITH (HOLDLOCK) ON Y.MADH = D.MADH
        JOIN dbo.CHI_TIET_TRA_HANG_ONLINE T WITH (HOLDLOCK) ON T.MAYC = Y.MAYC AND T.MASP = D.MASP
        WHERE NOT EXISTS (SELECT 1 FROM inserted I WHERE I.MADH = D.MADH AND I.MASP = D.MASP)
    ) THROW 51027, N'Không thể xóa dòng đặt hàng đã có phiếu trả.', 1;
END;
GO

-- Hai nhóm sản phẩm loại trừ nhau, kể cả khi nhập dữ liệu trực tiếp nhiều dòng.
CREATE OR ALTER TRIGGER dbo.trg_Sach_KiemTraLoai
ON dbo.SACH AFTER INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted I
               JOIN dbo.SAN_PHAM_KHAC K WITH (UPDLOCK, HOLDLOCK) ON K.MASP = I.MASP)
        THROW 51023, N'Mã sản phẩm đã được dùng cho mặt hàng không phải sách.', 1;
END;
GO
CREATE OR ALTER TRIGGER dbo.trg_SanPhamKhac_KiemTraLoai
ON dbo.SAN_PHAM_KHAC AFTER INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted I
               JOIN dbo.SACH S WITH (UPDLOCK, HOLDLOCK) ON S.MASP = I.MASP)
        THROW 51024, N'Mã sản phẩm đã được dùng cho sách.', 1;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_CTHD_TruTonKho
ON dbo.CHI_TIET_HOA_DON
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM inserted) RETURN;

    DECLARE @ExpectedProducts INT = (SELECT COUNT(DISTINCT MASP) FROM inserted);
    DECLARE @UpdatedProducts INT;

    ;WITH SoLuongCanTru AS (
        SELECT MASP, SUM(SOLUONG) AS SOLUONG
        FROM inserted
        GROUP BY MASP
    )
    UPDATE SP
       SET SP.SLTON = SP.SLTON - CT.SOLUONG
    FROM dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)
    INNER JOIN SoLuongCanTru CT ON CT.MASP = SP.MASP
    LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = SP.MASP
    WHERE SP.IS_DELETED = 0
      AND SP.SLTON - COALESCE(H.GIU, 0) >= CT.SOLUONG;

    SET @UpdatedProducts = @@ROWCOUNT;
    IF @UpdatedProducts <> @ExpectedProducts
        THROW 51021, N'Không đủ tồn kho hoặc sản phẩm đã ngừng kinh doanh. Giao dịch hóa đơn đã bị hủy.', 1;
END;
GO

CREATE OR ALTER TRIGGER dbo.trg_CTDT_KiemTraSoLuongTra
ON dbo.CHI_TIET_DOI_TRA
AFTER INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (
        SELECT 1
        FROM (
            SELECT DISTINCT PDT.MAHD, I.MASP
            FROM inserted I
            INNER JOIN dbo.PHIEU_DOI_TRA PDT ON PDT.MAPDT = I.MAPDT
        ) AS A
        LEFT JOIN dbo.CHI_TIET_HOA_DON HD WITH (UPDLOCK, HOLDLOCK)
            ON HD.MAHD = A.MAHD AND HD.MASP = A.MASP
        CROSS APPLY (
            SELECT SUM(CT.SOLUONG) AS SOLUONG_DA_XU_LY
            FROM dbo.PHIEU_DOI_TRA P
            INNER JOIN dbo.CHI_TIET_DOI_TRA CT ON CT.MAPDT = P.MAPDT
            WHERE P.MAHD = A.MAHD AND CT.MASP = A.MASP
        ) R
        WHERE HD.MASP IS NULL OR R.SOLUONG_DA_XU_LY > HD.SOLUONG
    )
        THROW 51022, N'Sản phẩm không thuộc hóa đơn hoặc số lượng đổi trả vượt quá số lượng đã bán.', 1;
END;
GO

/* =========================================================
   3. STORED PROCEDURES - CORE SALES
   ========================================================= */

CREATE OR ALTER PROCEDURE dbo.sp_TaoHoaDon
    @MANV VARCHAR(20) = NULL,
    @MACA INT = NULL,
    @TIENKHACHDUA DECIMAL(15,2),
    @MAKM VARCHAR(32) = NULL,
    @ChiTietJson NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF ISJSON(@ChiTietJson) <> 1
            THROW 51101, N'Danh sách chi tiết hóa đơn không phải JSON hợp lệ.', 1;

        DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
        DECLARE @IsAdmin BIT = CASE WHEN LOWER(@Login) = N'admin' THEN 1 ELSE 0 END;
        DECLARE @TyLeGiam DECIMAL(5,2) = NULL;
        DECLARE @DonToiThieu BIGINT = 0;
        DECLARE @TienHang DECIMAL(15,2);
        DECLARE @TienGiam DECIMAL(15,2);
        DECLARE @TongThanhToan DECIMAL(15,2);
        DECLARE @MAHD VARCHAR(20);
        DECLARE @CodeLockResult INT;
        DECLARE @Now DATETIME2(7) = SYSDATETIME();

        DECLARE @Items TABLE (
            MASP VARCHAR(20) NOT NULL PRIMARY KEY,
            SOLUONG INT NOT NULL,
            DONGIA DECIMAL(15,2) NOT NULL,
            VAT DECIMAL(5,2) NOT NULL
        );

        INSERT INTO @Items (MASP, SOLUONG, DONGIA, VAT)
        SELECT MASP, SOLUONG, DONGIA, VAT
        FROM OPENJSON(@ChiTietJson)
        WITH (
            MASP VARCHAR(20) '$.product_code',
            SOLUONG INT '$.quantity',
            DONGIA DECIMAL(15,2) '$.price',
            VAT DECIMAL(5,2) '$.vat'
        );

        IF NOT EXISTS (SELECT 1 FROM @Items)
            THROW 51102, N'Hóa đơn phải có ít nhất một sản phẩm.', 1;

        IF (SELECT COUNT(*) FROM @Items) <> (SELECT COUNT(*) FROM OPENJSON(@ChiTietJson))
            THROW 51103, N'Chi tiết hóa đơn bị trùng mã hoặc thiếu dữ liệu.', 1;

        IF EXISTS (
            SELECT 1 FROM @Items
            WHERE SOLUONG <= 0 OR DONGIA <= 0 OR VAT < 0 OR VAT > 100
        )
            THROW 51104, N'Số lượng, đơn giá hoặc VAT trong chi tiết hóa đơn không hợp lệ.', 1;

        IF @TIENKHACHDUA IS NULL OR @TIENKHACHDUA < 0
            THROW 51105, N'Tiền khách đưa không hợp lệ.', 1;

        IF @IsAdmin = 1
        BEGIN
            IF @MANV IS NOT NULL AND LOWER(@MANV) <> N'admin'
                THROW 51106, N'Tài khoản Admin không được lập hóa đơn dưới mã nhân viên khác.', 1;
            SET @MANV = CASE WHEN @MANV IS NULL THEN NULL ELSE 'admin' END;
            SET @MACA = NULL;
        END
        ELSE
        BEGIN
            IF LOWER(@Login) <> LOWER(COALESCE(@MANV, ''))
                THROW 51107, N'Tài khoản SQL Server không khớp với nhân viên lập hóa đơn.', 1;

            IF NOT (
                IS_ROLEMEMBER(N'rl_ThuNgan') = 1
                OR IS_ROLEMEMBER(N'rl_QuanLy') = 1
            )
                THROW 51108, N'Tài khoản không có quyền lập hóa đơn.', 1;

            IF NOT EXISTS (
                SELECT 1 FROM dbo.NHAN_VIEN
                WHERE MANV = @MANV
                  AND VAITRO IN (N'Thu ngân', N'Quản lý')
            )
                THROW 51109, N'Hồ sơ nhân viên không có vai trò lập hóa đơn.', 1;

            IF @MACA IS NULL OR NOT EXISTS (
                SELECT 1
                FROM dbo.LAMCA L
                INNER JOIN dbo.vw_ThongTinCaLamViec C ON C.MACA = L.MACA
                WHERE L.MANV = @MANV
                  AND C.MACA = @MACA
                  AND @Now >= C.StartAt
                  AND @Now < C.EndAt
                  AND C.TMCUOICA IS NULL
            )
                THROW 51110, N'Nhân viên chưa đăng ký ca đang diễn ra hoặc ca đã được chốt.', 1;
        END;

        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'BookHubOnline:StockReservation',
            @LockMode = 'Exclusive', @LockOwner = 'Transaction', @LockTimeout = 10000;
        IF @CodeLockResult < 0
            THROW 51130, N'Kho đang có giao dịch khác. Vui lòng thử lại.', 1;

        -- Cấp mã trước khi khóa sản phẩm/khuyến mãi để tránh đảo thứ tự khóa
        -- với sp_HuyHoaDon và các giao dịch cập nhật sản phẩm.
        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'CSDLQLNHASACH:HoaDon',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 15000;
        IF @CodeLockResult < 0
            THROW 51115, N'Không thể cấp mã hóa đơn do đang có giao dịch khác. Vui lòng thử lại.', 1;

        DECLARE @NextNumber BIGINT;
        SELECT @NextNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAHD, 3, 18))), 0) + 1
        FROM dbo.HOA_DON
        WHERE UPPER(LEFT(MAHD, 2)) = 'HD'
          AND SUBSTRING(MAHD, 3, 18) NOT LIKE '%[^0-9]%';

        IF @NextNumber > 999999999999999999
            THROW 51114, N'Đã vượt giới hạn độ dài mã hóa đơn.', 1;
        SET @MAHD = 'HD' + CASE WHEN @NextNumber < 1000000
            THEN RIGHT('000000' + CONVERT(VARCHAR(18), @NextNumber), 6)
            ELSE CONVERT(VARCHAR(18), @NextNumber) END;

        IF EXISTS (
            SELECT 1
            FROM @Items I
            LEFT JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)
                ON SP.MASP = I.MASP
            WHERE SP.MASP IS NULL
               OR SP.IS_DELETED <> 0
               OR SP.GIABAN <> I.DONGIA
               OR SP.VAT <> I.VAT
        )
            THROW 51111, N'Sản phẩm không còn hoạt động hoặc giá bán/VAT đã thay đổi. Hãy tải lại giỏ hàng.', 1;

        IF @MAKM IS NOT NULL
        BEGIN
            SELECT @TyLeGiam = TYLEGIAM, @DonToiThieu = DON_TOI_THIEU
            FROM dbo.CHUONG_TRINH_KM WITH (UPDLOCK, HOLDLOCK)
            WHERE MAKM = @MAKM AND PHAM_VI IN ('pos','both')
              AND IS_DELETED = 0
              AND DATEADD(HOUR,7,SYSUTCDATETIME()) BETWEEN NGAYBD AND NGAYKT;

            IF @TyLeGiam IS NULL
                THROW 51112, N'Khuyến mãi không tồn tại, đã ngừng hoặc hết hạn.', 1;
        END
        ELSE
            SET @TyLeGiam = 0;

        SELECT @TienHang = SUM(CAST(DONGIA * SOLUONG AS DECIMAL(28,2)))
        FROM @Items;

        IF @TienHang < @DonToiThieu
            THROW 51131, N'Tiền hàng chưa đạt giá trị tối thiểu của khuyến mãi.', 1;

        SET @TienGiam = ROUND(@TienHang * COALESCE(@TyLeGiam, 0) / 100.0, 2);
        SET @TongThanhToan = @TienHang - @TienGiam;

        IF @TIENKHACHDUA < @TongThanhToan
            THROW 51113, N'Tiền khách đưa không đủ thanh toán hóa đơn.', 1;

        INSERT INTO dbo.HOA_DON
            (MAHD, NGAYLAP, TIENKHACHDUA, TRANGTHAI, MANV, MAKM, MACA)
        VALUES
            (@MAHD, SYSDATETIME(), @TIENKHACHDUA, 1, @MANV, @MAKM, @MACA);

        INSERT INTO dbo.CHI_TIET_HOA_DON
            (MAHD, MASP, DONGIA, SOLUONG, VAT, GIAVON)
        SELECT @MAHD, I.MASP, I.DONGIA, I.SOLUONG, I.VAT, SP.GIANHAP
        FROM @Items I
        INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = I.MASP;

        COMMIT TRANSACTION;
        SELECT @MAHD AS MAHD;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_HuyHoaDon
    @MAHD VARCHAR(20),
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @CodeLockResult INT;
        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'CSDLQLNHASACH:HoaDon',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 15000;
        IF @CodeLockResult < 0
            THROW 51116, N'Không thể khóa quy trình hóa đơn do đang có giao dịch khác. Vui lòng thử lại.', 1;

        DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
        DECLARE @IsAdmin BIT = CASE WHEN LOWER(@Login) = N'admin' THEN 1 ELSE 0 END;
        DECLARE @TrangThai BIT;

        IF @IsAdmin = 0
        BEGIN
            IF LOWER(@Login) <> LOWER(COALESCE(@MANV, ''))
               OR IS_ROLEMEMBER(N'rl_QuanLy') <> 1
               OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = @MANV AND VAITRO = N'Quản lý'
               )
                THROW 51201, N'Chỉ Quản lý hoặc Admin được hủy hóa đơn.', 1;
        END;

        SELECT @TrangThai = TRANGTHAI
        FROM dbo.HOA_DON WITH (UPDLOCK, HOLDLOCK)
        WHERE MAHD = @MAHD;

        IF @TrangThai IS NULL
            THROW 51202, N'Không tìm thấy hóa đơn.', 1;
        IF @TrangThai <> 1
            THROW 51203, N'Hóa đơn đã bị hủy hoặc không còn hiệu lực.', 1;
        IF EXISTS (SELECT 1 FROM dbo.PHIEU_DOI_TRA WITH (UPDLOCK, HOLDLOCK) WHERE MAHD = @MAHD)
            THROW 51204, N'Không thể hủy hóa đơn đã phát sinh phiếu đổi trả.', 1;

        IF NOT EXISTS (SELECT 1 FROM dbo.CHI_TIET_HOA_DON WHERE MAHD = @MAHD)
            THROW 51205, N'Hóa đơn không có chi tiết sản phẩm để hoàn kho.', 1;

        ;WITH SoLuongHoan AS (
            SELECT MASP, SUM(SOLUONG) AS SOLUONG
            FROM dbo.CHI_TIET_HOA_DON WITH (UPDLOCK, HOLDLOCK)
            WHERE MAHD = @MAHD
            GROUP BY MASP
        )
        UPDATE SP
           SET SP.SLTON = SP.SLTON + CT.SOLUONG,
               SP.IS_DELETED = 0
        FROM dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN SoLuongHoan CT ON CT.MASP = SP.MASP;

        UPDATE dbo.HOA_DON
           SET TRANGTHAI = 0
        WHERE MAHD = @MAHD AND TRANGTHAI = 1;

        IF @@ROWCOUNT <> 1
            THROW 51206, N'Không thể cập nhật trạng thái hóa đơn.', 1;

        COMMIT TRANSACTION;
        SELECT CAST(1 AS BIT) AS SUCCESS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_TaoPhieuNhap
    @MANCC VARCHAR(20),
    @SHDNCC VARCHAR(50) = NULL,
    @LOAIPHIEUNHAP NVARCHAR(50),
    @MANV VARCHAR(20) = NULL,
    @ChiTietJson NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF ISJSON(@ChiTietJson) <> 1
            THROW 51401, N'Danh sách chi tiết phiếu nhập không phải JSON hợp lệ.', 1;

        DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
        DECLARE @IsAdmin BIT = CASE WHEN LOWER(@Login) = N'admin' THEN 1 ELSE 0 END;
        DECLARE @MAPN VARCHAR(20);
        DECLARE @ExpectedProducts INT;
        DECLARE @UpdatedProducts INT;
        DECLARE @CodeLockResult INT;

        DECLARE @Items TABLE (
            MASP VARCHAR(20) NOT NULL PRIMARY KEY,
            SOLUONG INT NOT NULL,
            DONGIA DECIMAL(15,2) NOT NULL,
            VAT DECIMAL(5,2) NOT NULL
        );

        INSERT INTO @Items (MASP, SOLUONG, DONGIA, VAT)
        SELECT MASP, SOLUONG, DONGIA, VAT
        FROM OPENJSON(@ChiTietJson)
        WITH (
            MASP VARCHAR(20) '$.product_code',
            SOLUONG INT '$.quantity',
            DONGIA DECIMAL(15,2) '$.price',
            VAT DECIMAL(5,2) '$.vat'
        );

        IF NOT EXISTS (SELECT 1 FROM @Items)
            THROW 51402, N'Phiếu nhập phải có ít nhất một sản phẩm.', 1;
        IF (SELECT COUNT(*) FROM @Items) <> (SELECT COUNT(*) FROM OPENJSON(@ChiTietJson))
            THROW 51403, N'Chi tiết phiếu nhập bị trùng mã hoặc thiếu dữ liệu.', 1;
        IF EXISTS (SELECT 1 FROM @Items WHERE SOLUONG <= 0 OR DONGIA <= 0 OR VAT < 0 OR VAT > 100)
            THROW 51404, N'Số lượng, đơn giá hoặc VAT của chi tiết phiếu nhập không hợp lệ.', 1;

        IF @IsAdmin = 0
        BEGIN
            IF LOWER(@Login) <> LOWER(COALESCE(@MANV, ''))
                THROW 51405, N'Tài khoản SQL Server không khớp với nhân viên lập phiếu.', 1;
            IF NOT (IS_ROLEMEMBER(N'rl_NhanVienKho') = 1 OR IS_ROLEMEMBER(N'rl_QuanLy') = 1)
                THROW 51406, N'Tài khoản không có quyền lập phiếu nhập.', 1;
            IF NOT EXISTS (
                SELECT 1 FROM dbo.NHAN_VIEN
                WHERE MANV = @MANV AND VAITRO IN (N'Nhân viên kho', N'Quản lý')
            )
                THROW 51407, N'Hồ sơ nhân viên không có vai trò lập phiếu nhập.', 1;
        END
        ELSE
            SET @MANV = CASE WHEN @MANV IS NULL THEN NULL ELSE 'admin' END;

        SET @SHDNCC = NULLIF(LTRIM(RTRIM(@SHDNCC)), '');
        IF NULLIF(LTRIM(RTRIM(@LOAIPHIEUNHAP)), N'') IS NULL
            THROW 51412, N'Loại phiếu nhập không được để trống.', 1;

        -- Cấp mã trước khi khóa nhà cung cấp, phiếu nhập và sản phẩm.
        -- Khóa ứng dụng tránh deadlock với thao tác sửa/hủy phiếu nhập.
        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'CSDLQLNHASACH:PhieuNhap',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 15000;
        IF @CodeLockResult < 0
            THROW 51413, N'Không thể cấp mã phiếu nhập do đang có giao dịch khác. Vui lòng thử lại.', 1;

        DECLARE @NextNumber BIGINT;
        SELECT @NextNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAPN, 3, 18))), 0) + 1
        FROM dbo.PHIEU_NHAP
        WHERE UPPER(LEFT(MAPN, 2)) = 'PN'
          AND SUBSTRING(MAPN, 3, 18) NOT LIKE '%[^0-9]%';

        IF @NextNumber > 999999999999999999
            THROW 51414, N'Đã vượt giới hạn độ dài mã phiếu nhập.', 1;
        SET @MAPN = 'PN' + CASE WHEN @NextNumber < 1000000
            THEN RIGHT('000000' + CONVERT(VARCHAR(18), @NextNumber), 6)
            ELSE CONVERT(VARCHAR(18), @NextNumber) END;

        IF NOT EXISTS (
            SELECT 1 FROM dbo.NHA_CUNG_CAP WITH (UPDLOCK, HOLDLOCK)
            WHERE MANCC = @MANCC AND IS_DELETED = 0
        )
            THROW 51408, N'Nhà cung cấp không tồn tại hoặc đã ngừng sử dụng.', 1;

        IF @SHDNCC IS NOT NULL AND EXISTS (
            SELECT 1 FROM dbo.PHIEU_NHAP WITH (UPDLOCK, HOLDLOCK)
            WHERE MANCC = @MANCC AND SHDNCC = @SHDNCC AND TRANGTHAI = 1
        )
            THROW 51409, N'Số hóa đơn nhà cung cấp này đã được ghi nhận.', 1;

        IF EXISTS (
            SELECT 1
            FROM @Items I
            LEFT JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK) ON SP.MASP = I.MASP
            WHERE SP.MASP IS NULL OR SP.IS_DELETED <> 0
        )
            THROW 51410, N'Có sản phẩm không tồn tại hoặc đã ngừng sử dụng.', 1;

        INSERT INTO dbo.PHIEU_NHAP
            (MAPN, NGAYNHAP, LOAIPHIEUNHAP, SHDNCC, MANV, MANCC, TRANGTHAI)
        VALUES
            (@MAPN, SYSDATETIME(), @LOAIPHIEUNHAP, @SHDNCC, @MANV, @MANCC, 1);

        SET @ExpectedProducts = (SELECT COUNT(*) FROM @Items);

        UPDATE SP
           SET GIANHAP = CAST((
                CAST(SP.SLTON AS DECIMAL(18,2)) * CAST(SP.GIANHAP AS DECIMAL(18,2))
                + CAST(I.DONGIA AS DECIMAL(18,2)) * CAST(I.SOLUONG AS DECIMAL(10,0))
            ) / NULLIF(
                CAST(SP.SLTON AS DECIMAL(18,2)) + CAST(I.SOLUONG AS DECIMAL(18,2)), 0
            ) AS DECIMAL(15,2)),
            SLTON = SP.SLTON + I.SOLUONG
        FROM dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN @Items I ON I.MASP = SP.MASP
        WHERE SP.IS_DELETED = 0;

        SET @UpdatedProducts = @@ROWCOUNT;
        IF @UpdatedProducts <> @ExpectedProducts
            THROW 51411, N'Không thể cập nhật tồn kho và giá nhập bình quân cho toàn bộ sản phẩm.', 1;

        INSERT INTO dbo.CHI_TIET_PHIEU_NHAP
            (MAPN, MASP, DONGIA, SOLUONG, VAT)
        SELECT @MAPN, MASP, DONGIA, SOLUONG, VAT
        FROM @Items;

        COMMIT TRANSACTION;
        SELECT @MAPN AS MAPN;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

-- Xem, sửa và hủy phiếu nhập dùng chung mốc phát sinh sau lần nhập.
-- Chỉ cần kiểm tra sự tồn tại. Không cộng dồn số lượng hoặc giá trị hàng.
CREATE OR ALTER FUNCTION dbo.fn_BienDongSauNhap (@NgayNhap DATETIME, @KiemTraDoiTra BIT)
RETURNS TABLE
AS RETURN (
    SELECT CT.MASP
    FROM dbo.PHIEU_NHAP PN JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
    WHERE PN.TRANGTHAI = 1 AND PN.NGAYNHAP > @NgayNhap
    UNION ALL
    SELECT CT.MASP
    FROM dbo.HOA_DON HD JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
    WHERE HD.TRANGTHAI = 1 AND HD.NGAYLAP > @NgayNhap
    UNION ALL
    SELECT G.MASP
    FROM dbo.GIU_HANG_DON_HANG G JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
    WHERE G.TRANGTHAI = 'DA_XUAT'
      AND DATEADD(hour, 7, COALESCE(D.NGAY_NHAP_LAI, G.NGAYCAPNHAT)) > @NgayNhap
    UNION ALL
    SELECT CT.MASP
    FROM dbo.PHIEU_DOI_TRA P JOIN dbo.CHI_TIET_DOI_TRA CT ON CT.MAPDT = P.MAPDT
    WHERE @KiemTraDoiTra = 1 AND P.NGAY_DOI_TRA > @NgayNhap
      AND (CT.TINHTRANGHANG = 1 OR CT.HINH_THUC_XU_LY = 1)
);
GO

CREATE OR ALTER PROCEDURE dbo.sp_HuyPhieuNhap
    @MAPN VARCHAR(20),
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @CodeLockResult INT;
        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'CSDLQLNHASACH:PhieuNhap',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 15000;
        IF @CodeLockResult < 0
            THROW 51415, N'Không thể khóa quy trình phiếu nhập do đang có giao dịch khác. Vui lòng thử lại.', 1;

        DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
        DECLARE @IsAdmin BIT = CASE WHEN LOWER(@Login) = N'admin' THEN 1 ELSE 0 END;
        DECLARE @TrangThai BIT;
        DECLARE @NgayNhap DATETIME;

        IF @IsAdmin = 0
        BEGIN
            IF LOWER(@Login) <> LOWER(COALESCE(@MANV, ''))
               OR IS_ROLEMEMBER(N'rl_QuanLy') <> 1
               OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = @MANV AND VAITRO = N'Quản lý'
               )
                THROW 51501, N'Chỉ Quản lý hoặc Admin được hủy phiếu nhập.', 1;
        END;

        SELECT @TrangThai = TRANGTHAI, @NgayNhap = NGAYNHAP
        FROM dbo.PHIEU_NHAP WITH (UPDLOCK, HOLDLOCK)
        WHERE MAPN = @MAPN;

        IF @TrangThai IS NULL
            THROW 51502, N'Không tìm thấy phiếu nhập.', 1;
        IF @TrangThai <> 1
            THROW 51503, N'Phiếu nhập đã bị hủy trước đó.', 1;

        DECLARE @Details TABLE (
            MASP VARCHAR(20) PRIMARY KEY,
            SOLUONG INT NOT NULL,
            GIA_TRI_NHAP DECIMAL(28,2) NOT NULL
        );

        INSERT INTO @Details (MASP, SOLUONG, GIA_TRI_NHAP)
        SELECT MASP, SUM(SOLUONG), SUM(CAST(SOLUONG * DONGIA AS DECIMAL(28,2)))
        FROM dbo.CHI_TIET_PHIEU_NHAP WITH (UPDLOCK, HOLDLOCK)
        WHERE MAPN = @MAPN
        GROUP BY MASP;

        IF NOT EXISTS (SELECT 1 FROM @Details)
            THROW 51504, N'Phiếu nhập không có chi tiết sản phẩm.', 1;

        IF EXISTS (
            SELECT 1
            FROM @Details D
            LEFT JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK) ON SP.MASP = D.MASP
            LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = D.MASP
            WHERE SP.MASP IS NULL OR SP.SLTON - COALESCE(H.GIU, 0) < D.SOLUONG
        )
            THROW 51505, N'Tồn kho hiện tại không đủ để hoàn tác phiếu nhập.', 1;

        IF EXISTS (
            SELECT 1
            FROM @Details D
            JOIN dbo.fn_BienDongSauNhap(@NgayNhap, 1) M ON M.MASP = D.MASP
        )
            THROW 51506, N'Không thể hủy phiếu nhập vì sản phẩm đã có giao dịch kho phát sinh sau phiếu này.', 1;

        DECLARE @Balances TABLE (
            MASP VARCHAR(20) PRIMARY KEY,
            TON_MOI INT NOT NULL,
            GIA_TRI_CON_LAI DECIMAL(28,2) NOT NULL,
            GIANHAP_MOI DECIMAL(15,2) NOT NULL
        );

        INSERT INTO @Balances (MASP, TON_MOI, GIA_TRI_CON_LAI, GIANHAP_MOI)
        SELECT
            SP.MASP,
            SP.SLTON - D.SOLUONG,
            CASE
                WHEN CAST(SP.SLTON AS DECIMAL(18,2)) * SP.GIANHAP - D.GIA_TRI_NHAP < 0
                    THEN 0
                ELSE CAST(SP.SLTON AS DECIMAL(18,2)) * SP.GIANHAP - D.GIA_TRI_NHAP
            END,
            0
        FROM dbo.SAN_PHAM SP
        INNER JOIN @Details D ON D.MASP = SP.MASP;

        IF EXISTS (
            SELECT 1 FROM @Balances B
            INNER JOIN @Details D ON D.MASP = B.MASP
            INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = B.MASP
            WHERE CAST(SP.SLTON AS DECIMAL(18,2)) * SP.GIANHAP - D.GIA_TRI_NHAP
                < -(CAST(CASE WHEN SP.SLTON > 0 THEN SP.SLTON ELSE 1 END AS DECIMAL(18,2)) * 0.005 + 0.01)
        )
            THROW 51507, N'Giá vốn hiện tại không nhất quán; không thể tính lại giá nhập bình quân.', 1;

        UPDATE B
           SET GIANHAP_MOI = CASE
                WHEN TON_MOI > 0
                    THEN CAST(ROUND(GIA_TRI_CON_LAI / TON_MOI, 2) AS DECIMAL(15,2))
                ELSE 0
           END
        FROM @Balances B;

        UPDATE SP
           SET SP.SLTON = B.TON_MOI,
               SP.GIANHAP = B.GIANHAP_MOI
        FROM dbo.SAN_PHAM SP
        INNER JOIN @Balances B ON B.MASP = SP.MASP;

        UPDATE dbo.PHIEU_NHAP
           SET TRANGTHAI = 0
        WHERE MAPN = @MAPN AND TRANGTHAI = 1;

        IF @@ROWCOUNT <> 1
            THROW 51508, N'Không thể cập nhật trạng thái phiếu nhập.', 1;

        COMMIT TRANSACTION;
        SELECT CAST(1 AS BIT) AS SUCCESS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_SuaThongTinPhieuNhap
    @MAPN VARCHAR(20),
    @MANCC VARCHAR(20),
    @SHDNCC VARCHAR(50) = NULL,
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @CodeLockResult INT;
        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'CSDLQLNHASACH:PhieuNhap',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 15000;
        IF @CodeLockResult < 0
            THROW 51415, N'Không thể khóa quy trình phiếu nhập do đang có giao dịch khác. Vui lòng thử lại.', 1;

        DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
        DECLARE @IsAdmin BIT = CASE WHEN LOWER(@Login) = N'admin' THEN 1 ELSE 0 END;
        DECLARE @TrangThai BIT;

        IF @IsAdmin = 0
        BEGIN
            IF LOWER(@Login) <> LOWER(COALESCE(@MANV, ''))
               OR NOT (
                    (IS_ROLEMEMBER(N'rl_QuanLy') = 1
                     AND EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV = @MANV AND VAITRO = N'Quản lý'))
                    OR
                    (IS_ROLEMEMBER(N'rl_NhanVienKho') = 1
                     AND EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV = @MANV AND VAITRO = N'Nhân viên kho'))
               )
                THROW 51601, N'Chỉ Quản lý, Nhân viên kho hoặc Admin được sửa thông tin phiếu nhập.', 1;
        END;

        SELECT @TrangThai = TRANGTHAI
        FROM dbo.PHIEU_NHAP WITH (UPDLOCK, HOLDLOCK)
        WHERE MAPN = @MAPN;

        IF @TrangThai IS NULL
            THROW 51602, N'Không tìm thấy phiếu nhập.', 1;
        IF @TrangThai <> 1
            THROW 51603, N'Phiếu nhập đã bị hủy, không được chỉnh sửa.', 1;

        IF NOT EXISTS (
            SELECT 1 FROM dbo.NHA_CUNG_CAP WITH (UPDLOCK, HOLDLOCK)
            WHERE MANCC = @MANCC AND IS_DELETED = 0
        )
            THROW 51604, N'Nhà cung cấp không tồn tại hoặc đã ngừng sử dụng.', 1;

        SET @SHDNCC = NULLIF(LTRIM(RTRIM(@SHDNCC)), '');
        IF @SHDNCC IS NOT NULL AND EXISTS (
            SELECT 1
            FROM dbo.PHIEU_NHAP WITH (UPDLOCK, HOLDLOCK)
            WHERE MAPN <> @MAPN AND MANCC = @MANCC
              AND SHDNCC = @SHDNCC AND TRANGTHAI = 1
        )
            THROW 51605, N'Số hóa đơn nhà cung cấp này đã được ghi nhận.', 1;

        UPDATE dbo.PHIEU_NHAP
           SET MANCC = @MANCC, SHDNCC = @SHDNCC
        WHERE MAPN = @MAPN AND TRANGTHAI = 1;

        IF @@ROWCOUNT <> 1
            THROW 51606, N'Không thể cập nhật thông tin phiếu nhập.', 1;

        COMMIT TRANSACTION;
        SELECT CAST(1 AS BIT) AS SUCCESS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_SuaChiTietPhieuNhap
    @MAPN VARCHAR(20),
    @MANV VARCHAR(20),
    @ChiTietJson NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @CodeLockResult INT;
        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'CSDLQLNHASACH:PhieuNhap',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 15000;
        IF @CodeLockResult < 0
            THROW 51415, N'Không thể khóa quy trình phiếu nhập do đang có giao dịch khác. Vui lòng thử lại.', 1;

        DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
        DECLARE @IsAdmin BIT = CASE WHEN LOWER(@Login) = N'admin' THEN 1 ELSE 0 END;
        DECLARE @TrangThai BIT;
        DECLARE @NgayNhap DATETIME;

        IF @IsAdmin = 0
        BEGIN
            IF LOWER(@Login) <> LOWER(COALESCE(@MANV, ''))
               OR NOT (
                    (IS_ROLEMEMBER(N'rl_QuanLy') = 1
                     AND EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV = @MANV AND VAITRO = N'Quản lý'))
                    OR
                    (IS_ROLEMEMBER(N'rl_NhanVienKho') = 1
                     AND EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV = @MANV AND VAITRO = N'Nhân viên kho'))
               )
                THROW 51701, N'Chỉ Quản lý, Nhân viên kho hoặc Admin được sửa chi tiết phiếu nhập.', 1;
        END;

        IF ISJSON(@ChiTietJson) <> 1
            THROW 51702, N'Danh sách chi tiết phiếu nhập không phải JSON hợp lệ.', 1;

        SELECT @TrangThai = TRANGTHAI, @NgayNhap = NGAYNHAP
        FROM dbo.PHIEU_NHAP WITH (UPDLOCK, HOLDLOCK)
        WHERE MAPN = @MAPN;

        IF @TrangThai IS NULL
            THROW 51703, N'Không tìm thấy phiếu nhập.', 1;
        IF @TrangThai <> 1
            THROW 51704, N'Phiếu nhập đã bị hủy, không được chỉnh sửa.', 1;

        DECLARE @NewItems TABLE (
            MASP VARCHAR(20) NOT NULL PRIMARY KEY,
            SOLUONG INT NOT NULL,
            DONGIA DECIMAL(15,2) NOT NULL,
            VAT DECIMAL(5,2) NOT NULL
        );
        DECLARE @OldItems TABLE (
            MASP VARCHAR(20) NOT NULL PRIMARY KEY,
            SOLUONG INT NOT NULL,
            DONGIA DECIMAL(15,2) NOT NULL
        );

        INSERT INTO @NewItems (MASP, SOLUONG, DONGIA, VAT)
        SELECT MASP, SOLUONG, DONGIA, VAT
        FROM OPENJSON(@ChiTietJson)
        WITH (
            MASP VARCHAR(20) '$.product_code',
            SOLUONG INT '$.quantity',
            DONGIA DECIMAL(15,2) '$.price',
            VAT DECIMAL(5,2) '$.vat'
        );

        IF NOT EXISTS (SELECT 1 FROM @NewItems)
            THROW 51705, N'Phiếu nhập phải có ít nhất một sản phẩm.', 1;
        IF (SELECT COUNT(*) FROM @NewItems) <> (SELECT COUNT(*) FROM OPENJSON(@ChiTietJson))
            THROW 51706, N'Chi tiết phiếu nhập bị trùng mã hoặc thiếu dữ liệu.', 1;
        IF EXISTS (SELECT 1 FROM @NewItems WHERE SOLUONG <= 0 OR DONGIA <= 0 OR VAT < 0 OR VAT > 100)
            THROW 51707, N'Số lượng, đơn giá hoặc VAT của chi tiết phiếu nhập không hợp lệ.', 1;

        INSERT INTO @OldItems (MASP, SOLUONG, DONGIA)
        SELECT MASP, SOLUONG, DONGIA
        FROM dbo.CHI_TIET_PHIEU_NHAP WITH (UPDLOCK, HOLDLOCK)
        WHERE MAPN = @MAPN;

        IF NOT EXISTS (SELECT 1 FROM @OldItems)
            THROW 51708, N'Không tìm thấy chi tiết cũ của phiếu nhập.', 1;

        DECLARE @Affected TABLE (
            MASP VARCHAR(20) NOT NULL PRIMARY KEY,
            TON_HIEN_TAI INT NOT NULL,
            GIANHAP_HIEN_TAI DECIMAL(15,2) NOT NULL,
            IS_DELETED BIT NOT NULL,
            SL_CU INT NOT NULL,
            GIA_CU DECIMAL(15,2) NOT NULL,
            SL_MOI INT NOT NULL,
            GIA_MOI DECIMAL(15,2) NOT NULL,
            VAT_MOI DECIMAL(5,2) NULL
        );

        INSERT INTO @Affected
            (MASP, TON_HIEN_TAI, GIANHAP_HIEN_TAI, IS_DELETED,
             SL_CU, GIA_CU, SL_MOI, GIA_MOI, VAT_MOI)
        SELECT
            A.MASP, SP.SLTON, SP.GIANHAP, SP.IS_DELETED,
            COALESCE(O.SOLUONG, 0), COALESCE(O.DONGIA, 0),
            COALESCE(N.SOLUONG, 0), COALESCE(N.DONGIA, 0), N.VAT
        FROM (
            SELECT MASP FROM @OldItems
            UNION
            SELECT MASP FROM @NewItems
        ) A
        INNER JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK) ON SP.MASP = A.MASP
        LEFT JOIN @OldItems O ON O.MASP = A.MASP
        LEFT JOIN @NewItems N ON N.MASP = A.MASP;

        IF (SELECT COUNT(*) FROM @Affected) <>
           (SELECT COUNT(*) FROM (SELECT MASP FROM @OldItems UNION SELECT MASP FROM @NewItems) X)
            THROW 51709, N'Không tìm thấy sản phẩm liên quan đến phiếu nhập.', 1;

        IF EXISTS (
            SELECT 1 FROM @Affected
            WHERE IS_DELETED = 1 AND SL_CU = 0
        )
            THROW 51710, N'Không thể thêm sản phẩm đã ngừng sử dụng vào phiếu nhập.', 1;

        IF EXISTS (
            SELECT 1
            FROM @Affected A
            JOIN dbo.fn_BienDongSauNhap(@NgayNhap, 1) M ON M.MASP = A.MASP
        )
            THROW 51711, N'Không thể sửa chi tiết vì sản phẩm đã có giao dịch kho phát sinh sau phiếu nhập.', 1;

        IF EXISTS (
            SELECT 1 FROM @Affected A
            LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = A.MASP
            WHERE TON_HIEN_TAI - SL_CU + SL_MOI < COALESCE(H.GIU, 0)
        )
            THROW 51712, N'Tồn khả dụng sau điều chỉnh sẽ âm.', 1;

        IF EXISTS (
            SELECT 1 FROM @Affected
            WHERE CAST(TON_HIEN_TAI AS DECIMAL(18,2)) * GIANHAP_HIEN_TAI
                    - CAST(SL_CU AS DECIMAL(18,2)) * GIA_CU
                < -(CAST(CASE WHEN TON_HIEN_TAI > 0 THEN TON_HIEN_TAI ELSE 1 END AS DECIMAL(18,2)) * 0.005 + 0.01)
        )
            THROW 51713, N'Giá vốn hiện tại không nhất quán; không thể tính lại giá nhập bình quân.', 1;

        UPDATE SP
           SET SLTON = A.TON_HIEN_TAI - A.SL_CU + A.SL_MOI,
               GIANHAP = CASE
                   WHEN A.TON_HIEN_TAI - A.SL_CU + A.SL_MOI > 0
                   THEN CAST(ROUND((
                       CASE
                           WHEN CAST(A.TON_HIEN_TAI AS DECIMAL(18,2)) * A.GIANHAP_HIEN_TAI
                                - CAST(A.SL_CU AS DECIMAL(18,2)) * A.GIA_CU < 0
                           THEN 0
                           ELSE CAST(A.TON_HIEN_TAI AS DECIMAL(18,2)) * A.GIANHAP_HIEN_TAI
                                - CAST(A.SL_CU AS DECIMAL(18,2)) * A.GIA_CU
                       END
                       + CAST(A.SL_MOI AS DECIMAL(18,2)) * A.GIA_MOI
                   ) / (A.TON_HIEN_TAI - A.SL_CU + A.SL_MOI), 2) AS DECIMAL(15,2))
                   ELSE 0
               END
        FROM dbo.SAN_PHAM SP
        INNER JOIN @Affected A ON A.MASP = SP.MASP;

        DELETE CT
        FROM dbo.CHI_TIET_PHIEU_NHAP CT
        LEFT JOIN @NewItems N ON N.MASP = CT.MASP
        WHERE CT.MAPN = @MAPN AND N.MASP IS NULL;

        UPDATE CT
           SET CT.SOLUONG = N.SOLUONG,
               CT.DONGIA = N.DONGIA,
               CT.VAT = N.VAT
        FROM dbo.CHI_TIET_PHIEU_NHAP CT
        INNER JOIN @NewItems N ON N.MASP = CT.MASP
        WHERE CT.MAPN = @MAPN;

        INSERT INTO dbo.CHI_TIET_PHIEU_NHAP (MAPN, MASP, DONGIA, SOLUONG, VAT)
        SELECT @MAPN, N.MASP, N.DONGIA, N.SOLUONG, N.VAT
        FROM @NewItems N
        WHERE NOT EXISTS (
            SELECT 1 FROM dbo.CHI_TIET_PHIEU_NHAP CT
            WHERE CT.MAPN = @MAPN AND CT.MASP = N.MASP
        );

        COMMIT TRANSACTION;
        SELECT CAST(1 AS BIT) AS SUCCESS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_TaoPhieuDoiTra
    @MAHD VARCHAR(20),
    @LY_DO NVARCHAR(255),
    @MANV VARCHAR(20),
    @ChiTietJson NVARCHAR(MAX),
    @RestoreJson NVARCHAR(MAX) = N'[]'
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
        DECLARE @IsAdmin BIT = CASE WHEN LOWER(@Login) = N'admin' THEN 1 ELSE 0 END;
        DECLARE @NgayHoaDon DATETIME;
        DECLARE @TrangThai BIT;
        DECLARE @TyLeGiam DECIMAL(5,2);
        DECLARE @TongTruoc DECIMAL(28,2);
        DECLARE @TongSau DECIMAL(28,2);
        DECLARE @TienHoan DECIMAL(15,2);
        DECLARE @MAPDT VARCHAR(20);
        DECLARE @ExpectedStockOut INT = 0;
        DECLARE @UpdatedStockOut INT = 0;
        DECLARE @CodeLockResult INT;

        IF @IsAdmin = 0
        BEGIN
            IF LOWER(@Login) <> LOWER(COALESCE(@MANV, ''))
               OR IS_ROLEMEMBER(N'rl_QuanLy') <> 1
               OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = @MANV AND VAITRO = N'Quản lý'
               )
                THROW 51801, N'Chỉ Quản lý hoặc Admin được xử lý đổi trả.', 1;
        END
        ELSE
            SET @MANV = 'admin';

        IF NULLIF(LTRIM(RTRIM(@LY_DO)), N'') IS NULL OR LEN(@LY_DO) > 255
            THROW 51802, N'Lý do đổi trả không hợp lệ.', 1;
        IF ISJSON(@ChiTietJson) <> 1 OR ISJSON(@RestoreJson) <> 1
            THROW 51803, N'Dữ liệu chi tiết hoặc danh sách khôi phục không phải JSON hợp lệ.', 1;

        -- Cấp mã phiếu trước khi khóa hóa đơn, chi tiết và tồn kho.
        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'CSDLQLNHASACH:PhieuDoiTra',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 15000;
        IF @CodeLockResult < 0
            THROW 51816, N'Không thể cấp mã phiếu đổi trả do đang có giao dịch khác. Vui lòng thử lại.', 1;

        DECLARE @NextNumber BIGINT;
        SELECT @NextNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAPDT, 4, 17))), 0) + 1
        FROM dbo.PHIEU_DOI_TRA
        WHERE UPPER(LEFT(MAPDT, 3)) = 'PDT'
          AND SUBSTRING(MAPDT, 4, 17) NOT LIKE '%[^0-9]%';

        IF @NextNumber > 99999999999999999
            THROW 51817, N'Đã vượt giới hạn độ dài mã phiếu đổi trả.', 1;
        SET @MAPDT = 'PDT' + CASE WHEN @NextNumber < 1000000
            THEN RIGHT('000000' + CONVERT(VARCHAR(18), @NextNumber), 6)
            ELSE CONVERT(VARCHAR(18), @NextNumber) END;

        SELECT
            @NgayHoaDon = HD.NGAYLAP,
            @TrangThai = HD.TRANGTHAI,
            @TyLeGiam = COALESCE(KM.TYLEGIAM, 0)
        FROM dbo.HOA_DON HD WITH (UPDLOCK, HOLDLOCK)
        LEFT JOIN dbo.CHUONG_TRINH_KM KM WITH (UPDLOCK, HOLDLOCK)
            ON KM.MAKM = HD.MAKM
        WHERE HD.MAHD = @MAHD;

        IF @NgayHoaDon IS NULL OR @TrangThai <> 1
            THROW 51804, N'Hóa đơn không tồn tại hoặc đã bị hủy.', 1;
        IF CAST(@NgayHoaDon AS DATE) <> CAST(SYSDATETIME() AS DATE)
            THROW 51805, N'Chỉ được đổi trả trong cùng ngày lập hóa đơn.', 1;

        DECLARE @Items TABLE (
            MASP VARCHAR(20) NOT NULL PRIMARY KEY,
            SOLUONG INT NOT NULL,
            TINHTRANGHANG BIT NOT NULL,
            HINH_THUC_XU_LY BIT NOT NULL
        );
        DECLARE @Restores TABLE (MASP VARCHAR(20) NOT NULL PRIMARY KEY);
        DECLARE @InvoiceLines TABLE (
            MASP VARCHAR(20) NOT NULL PRIMARY KEY,
            SOLUONG_DA_BAN INT NOT NULL,
            SOLUONG_DA_XU_LY INT NOT NULL,
            SOLUONG_DA_HOAN_TIEN INT NOT NULL,
            DONGIA DECIMAL(15,2) NOT NULL
        );

        -- Validate raw JSON tokens before conversion to BIT.
        -- SQL Server can normalize any non-zero numeric value (for example, 2) to 1.
        IF EXISTS (
            SELECT 1
            FROM OPENJSON(@ChiTietJson) AS Item
            OUTER APPLY (
                SELECT
                    SUM(CASE WHEN [key] = N'condition' THEN 1 ELSE 0 END) AS CONDITION_COUNT,
                    SUM(CASE
                        WHEN [key] = N'condition'
                         AND [type] = 2
                         AND [value] IN (N'0', N'1')
                        THEN 1 ELSE 0
                    END) AS VALID_CONDITION_COUNT,
                    SUM(CASE WHEN [key] = N'action' THEN 1 ELSE 0 END) AS ACTION_COUNT,
                    SUM(CASE
                        WHEN [key] = N'action'
                         AND [type] = 2
                         AND [value] IN (N'0', N'1')
                        THEN 1 ELSE 0
                    END) AS VALID_ACTION_COUNT
                FROM OPENJSON(
                    CASE WHEN Item.[type] = 5 THEN Item.[value] ELSE N'{}' END
                )
            ) AS Flags
            WHERE Item.[type] <> 5
               OR COALESCE(Flags.CONDITION_COUNT, 0) <> 1
               OR COALESCE(Flags.VALID_CONDITION_COUNT, 0) <> 1
               OR COALESCE(Flags.ACTION_COUNT, 0) <> 1
               OR COALESCE(Flags.VALID_ACTION_COUNT, 0) <> 1
        )
            THROW 51818, N'Tình trạng hàng và hình thức xử lý phải là số nguyên 0 hoặc 1.', 1;

        INSERT INTO @Items (MASP, SOLUONG, TINHTRANGHANG, HINH_THUC_XU_LY)
        SELECT MASP, SOLUONG, TINHTRANGHANG, HINH_THUC_XU_LY
        FROM OPENJSON(@ChiTietJson)
        WITH (
            MASP VARCHAR(20) '$.product_code',
            SOLUONG INT '$.quantity',
            TINHTRANGHANG BIT '$.condition',
            HINH_THUC_XU_LY BIT '$.action'
        );

        INSERT INTO @Restores (MASP)
        SELECT [value] FROM OPENJSON(@RestoreJson)
        WHERE NULLIF(LTRIM(RTRIM([value])), '') IS NOT NULL;

        IF NOT EXISTS (SELECT 1 FROM @Items)
            THROW 51806, N'Phiếu đổi trả phải có ít nhất một sản phẩm.', 1;
        IF (SELECT COUNT(*) FROM @Items) <> (SELECT COUNT(*) FROM OPENJSON(@ChiTietJson))
            THROW 51807, N'Chi tiết đổi trả bị trùng mã hoặc thiếu dữ liệu.', 1;
        IF EXISTS (
            SELECT 1 FROM @Items
            WHERE SOLUONG <= 0
               OR (HINH_THUC_XU_LY = 1 AND TINHTRANGHANG <> 0)
        )
            THROW 51808, N'Số lượng, tình trạng hoặc hình thức xử lý đổi trả không hợp lệ.', 1;

        INSERT INTO @InvoiceLines
            (MASP, SOLUONG_DA_BAN, SOLUONG_DA_XU_LY, SOLUONG_DA_HOAN_TIEN, DONGIA)
        SELECT
            CTHD.MASP,
            CTHD.SOLUONG,
            COALESCE(R.DA_XU_LY, 0),
            COALESCE(R.DA_HOAN_TIEN, 0),
            CTHD.DONGIA
        FROM dbo.CHI_TIET_HOA_DON CTHD WITH (UPDLOCK, HOLDLOCK)
        OUTER APPLY (
            SELECT
                SUM(CTDT.SOLUONG) AS DA_XU_LY,
                SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 THEN CTDT.SOLUONG ELSE 0 END) AS DA_HOAN_TIEN
            FROM dbo.PHIEU_DOI_TRA PDT
            INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
            WHERE PDT.MAHD = CTHD.MAHD AND CTDT.MASP = CTHD.MASP
        ) R
        WHERE CTHD.MAHD = @MAHD;

        IF NOT EXISTS (SELECT 1 FROM @InvoiceLines)
            THROW 51809, N'Hóa đơn không có sản phẩm để đổi trả.', 1;

        IF EXISTS (
            SELECT 1
            FROM @Items I
            LEFT JOIN @InvoiceLines L ON L.MASP = I.MASP
            WHERE L.MASP IS NULL
               OR L.SOLUONG_DA_XU_LY + I.SOLUONG > L.SOLUONG_DA_BAN
        )
            THROW 51810, N'Sản phẩm không thuộc hóa đơn hoặc số lượng đổi trả vượt số lượng còn lại.', 1;

        SELECT @TongTruoc = SUM(
            CAST(DONGIA AS DECIMAL(28,2))
            * CAST(SOLUONG_DA_BAN - SOLUONG_DA_HOAN_TIEN AS DECIMAL(18,2))
        )
        FROM @InvoiceLines;

        SELECT @TongSau = @TongTruoc - COALESCE(SUM(
            CASE WHEN I.HINH_THUC_XU_LY = 0
                 THEN CAST(I.SOLUONG AS DECIMAL(18,2)) * L.DONGIA
                 ELSE 0 END
        ), 0)
        FROM @Items I
        INNER JOIN @InvoiceLines L ON L.MASP = I.MASP;

        IF @TongSau < 0 OR @TongTruoc < @TongSau
            THROW 51811, N'Không thể tính tiền hoàn từ dữ liệu hóa đơn hiện tại.', 1;

        SET @TienHoan =
            (@TongTruoc - ROUND(@TongTruoc * @TyLeGiam / 100.0, 2))
            - (@TongSau - ROUND(@TongSau * @TyLeGiam / 100.0, 2));

        IF @TienHoan < 0
            THROW 51812, N'Tiền hoàn tính được không hợp lệ.', 1;

        IF EXISTS (
            SELECT 1
            FROM @Items I
            INNER JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK) ON SP.MASP = I.MASP
            WHERE I.HINH_THUC_XU_LY = 1
              AND (SP.IS_DELETED <> 0 OR SP.SLTON < I.SOLUONG)
        )
            THROW 51813, N'Sản phẩm không còn hoạt động hoặc không đủ tồn kho để đổi hàng.', 1;

        IF EXISTS (
            SELECT 1
            FROM @Items I
            INNER JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK) ON SP.MASP = I.MASP
            WHERE I.TINHTRANGHANG = 1
              AND I.HINH_THUC_XU_LY = 0
              AND SP.IS_DELETED = 1
              AND NOT EXISTS (SELECT 1 FROM @Restores R WHERE R.MASP = I.MASP)
        )
            THROW 51814, N'Sản phẩm đã xóa mềm; cần xác nhận khôi phục trước khi hoàn hàng.', 1;

        SELECT @ExpectedStockOut = COUNT(*) FROM (
            SELECT MASP FROM @Items WHERE HINH_THUC_XU_LY = 1 GROUP BY MASP
        ) ExpectedOut;

        ;WITH StockOut AS (
            SELECT MASP, SUM(SOLUONG) AS SOLUONG
            FROM @Items
            WHERE HINH_THUC_XU_LY = 1
            GROUP BY MASP
        )
        UPDATE SP
           SET SLTON = SP.SLTON - O.SOLUONG
        FROM dbo.SAN_PHAM SP
        INNER JOIN StockOut O ON O.MASP = SP.MASP
        LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = SP.MASP
        WHERE SP.IS_DELETED = 0 AND SP.SLTON - COALESCE(H.GIU, 0) >= O.SOLUONG;

        SET @UpdatedStockOut = @@ROWCOUNT;
        IF @UpdatedStockOut <> @ExpectedStockOut
            THROW 51815, N'Không đủ tồn kho để đổi sản phẩm.', 1;

        ;WITH StockIn AS (
            SELECT MASP, SUM(SOLUONG) AS SOLUONG
            FROM @Items
            WHERE TINHTRANGHANG = 1 AND HINH_THUC_XU_LY = 0
            GROUP BY MASP
        )
        UPDATE SP
           SET SLTON = SP.SLTON + I.SOLUONG,
               IS_DELETED = 0
        FROM dbo.SAN_PHAM SP
        INNER JOIN StockIn I ON I.MASP = SP.MASP;

        INSERT INTO dbo.PHIEU_DOI_TRA
            (MAPDT, NGAY_DOI_TRA, LY_DO, TONG_TIEN_HOAN, MAHD, MANV)
        VALUES
            (@MAPDT, SYSDATETIME(), @LY_DO, @TienHoan, @MAHD, @MANV);

        INSERT INTO dbo.CHI_TIET_DOI_TRA
            (MASP, MAPDT, SOLUONG, TINHTRANGHANG, HINH_THUC_XU_LY)
        SELECT MASP, @MAPDT, SOLUONG, TINHTRANGHANG, HINH_THUC_XU_LY
        FROM @Items;

        COMMIT TRANSACTION;

        SELECT
            @MAPDT AS MAPDT,
            @MAHD AS MAHD,
            @TienHoan AS TONG_TIEN_HOAN,
            (SELECT R.MASP AS MASP
             FROM @Restores R
             INNER JOIN @Items I ON I.MASP = R.MASP
             WHERE I.TINHTRANGHANG = 1 AND I.HINH_THUC_XU_LY = 0
             FOR JSON PATH) AS RESTORED_JSON;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_XoaPhieuDoiTra
    @MAPDT VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @CodeLockResult INT;
        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'CSDLQLNHASACH:PhieuDoiTra',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 15000;
        IF @CodeLockResult < 0
            THROW 51907, N'Không thể khóa quy trình đổi trả do đang có giao dịch khác. Vui lòng thử lại.', 1;

        IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
            THROW 51901, N'Chỉ Admin được xóa phiếu đổi trả.', 1;

        IF NOT EXISTS (
            SELECT 1 FROM dbo.PHIEU_DOI_TRA WITH (UPDLOCK, HOLDLOCK)
            WHERE MAPDT = @MAPDT
        )
            THROW 51902, N'Phiếu đổi trả không còn tồn tại.', 1;

        DECLARE @Details TABLE (
            MASP VARCHAR(20) NOT NULL,
            SOLUONG INT NOT NULL,
            TINHTRANGHANG BIT NOT NULL,
            HINH_THUC_XU_LY BIT NOT NULL
        );

        INSERT INTO @Details (MASP, SOLUONG, TINHTRANGHANG, HINH_THUC_XU_LY)
        SELECT MASP, SOLUONG, TINHTRANGHANG, HINH_THUC_XU_LY
        FROM dbo.CHI_TIET_DOI_TRA WITH (UPDLOCK, HOLDLOCK)
        WHERE MAPDT = @MAPDT;

        IF NOT EXISTS (SELECT 1 FROM @Details)
            THROW 51903, N'Phiếu đổi trả không có chi tiết để đảo tồn kho.', 1;

        -- Hình thức đổi sản phẩm cùng mã chỉ hợp lệ khi hàng trả bị hỏng.
        -- Kiểm tra lại dữ liệu lịch sử trước khi đảo tồn kho để tránh đảo sai.
        IF EXISTS (
            SELECT 1
            FROM @Details
            WHERE HINH_THUC_XU_LY = 1
              AND TINHTRANGHANG <> 0
        )
            THROW 51908, N'Dữ liệu phiếu đổi trả không hợp lệ: chỉ được đổi sản phẩm cùng mã khi hàng trả bị hỏng.', 1;

        IF EXISTS (
            SELECT 1
            FROM @Details D
            INNER JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK) ON SP.MASP = D.MASP
            WHERE D.TINHTRANGHANG = 1
              AND D.HINH_THUC_XU_LY = 0
              AND SP.SLTON < D.SOLUONG
        )
            THROW 51904, N'Tồn kho hiện tại không đủ để đảo lần nhập lại từ phiếu đổi trả.', 1;

        DECLARE @ExpectedReverseOut INT = (SELECT COUNT(*) FROM (
            SELECT MASP FROM @Details
            WHERE TINHTRANGHANG = 1 AND HINH_THUC_XU_LY = 0
            GROUP BY MASP
        ) ExpectedReverse);
        DECLARE @UpdatedReverseOut INT = 0;

        ;WITH ReverseStockOut AS (
            SELECT MASP, SUM(SOLUONG) AS SOLUONG
            FROM @Details
            WHERE TINHTRANGHANG = 1 AND HINH_THUC_XU_LY = 0
            GROUP BY MASP
        )
        UPDATE SP
           SET SLTON = SP.SLTON - R.SOLUONG
        FROM dbo.SAN_PHAM SP
        INNER JOIN ReverseStockOut R ON R.MASP = SP.MASP
        LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = SP.MASP
        WHERE SP.SLTON - COALESCE(H.GIU, 0) >= R.SOLUONG;

        SET @UpdatedReverseOut = @@ROWCOUNT;
        IF @UpdatedReverseOut <> @ExpectedReverseOut
            THROW 51905, N'Không thể đảo tồn kho của hàng đã hoàn.', 1;

        ;WITH ReverseStockIn AS (
            SELECT MASP, SUM(SOLUONG) AS SOLUONG
            FROM @Details
            WHERE HINH_THUC_XU_LY = 1
            GROUP BY MASP
        )
        UPDATE SP
           SET SLTON = SP.SLTON + R.SOLUONG,
               IS_DELETED = 0
        FROM dbo.SAN_PHAM SP
        INNER JOIN ReverseStockIn R ON R.MASP = SP.MASP;

        DELETE FROM dbo.CHI_TIET_DOI_TRA WHERE MAPDT = @MAPDT;
        DELETE FROM dbo.PHIEU_DOI_TRA WHERE MAPDT = @MAPDT;

        IF @@ROWCOUNT <> 1
            THROW 51906, N'Không thể xóa đầu phiếu đổi trả.', 1;

        COMMIT TRANSACTION;
        SELECT CAST(1 AS BIT) AS SUCCESS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DangKyCa
    @MACA INT,
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF LOWER(ORIGINAL_LOGIN()) <> LOWER(COALESCE(@MANV, ''))
            THROW 52001, N'Tài khoản SQL Server không khớp với mã nhân viên.', 1;

        IF NOT EXISTS (
            SELECT 1 FROM dbo.NHAN_VIEN
            WHERE MANV = @MANV
        )
            THROW 52002, N'Không tìm thấy hồ sơ nhân viên.', 1;

        DECLARE @StartAt DATETIME2;
        DECLARE @EndAt DATETIME2;
        DECLARE @Now DATETIME2 = SYSDATETIME();
        DECLARE @ClosingCash DECIMAL(15,2);

        SELECT @StartAt = StartAt, @EndAt = EndAt, @ClosingCash = TMCUOICA
        FROM dbo.vw_ThongTinCaLamViec WITH (UPDLOCK, HOLDLOCK)
        WHERE MACA = @MACA;

        IF @StartAt IS NULL OR @EndAt IS NULL
            THROW 52003, N'Không tìm thấy ca hoặc ca chưa được cấu hình giờ làm.', 1;

        IF NOT (@Now >= @StartAt AND @Now < @EndAt)
            THROW 52004, N'Chỉ được đăng ký ca đang diễn ra tại thời điểm hiện tại.', 1;
        IF @ClosingCash IS NOT NULL
            THROW 52005, N'Ca này đã được chốt, không thể đăng ký thêm.', 1;
        IF EXISTS (
            SELECT 1 FROM dbo.LAMCA WITH (UPDLOCK, HOLDLOCK)
            WHERE MANV = @MANV AND MACA = @MACA
        )
            THROW 52006, N'Bạn đã đăng ký ca này rồi.', 1;

        IF EXISTS (
            SELECT 1
            FROM dbo.LAMCA L
            INNER JOIN dbo.vw_ThongTinCaLamViec C ON C.MACA = L.MACA
            WHERE L.MANV = @MANV
              AND C.MACA <> @MACA
              AND @StartAt < C.EndAt
              AND @EndAt > C.StartAt
        )
            THROW 52007, N'Ca này bị trùng thời gian với ca bạn đã đăng ký.', 1;

        INSERT INTO dbo.LAMCA (MANV, MACA) VALUES (@MANV, @MACA);

        COMMIT TRANSACTION;
        SELECT CAST(1 AS BIT) AS SUCCESS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChotCa
    @MACA INT,
    @MANV VARCHAR(20),
    @TMCUOICA DECIMAL(15,2)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
        DECLARE @IsAdmin BIT = CASE WHEN LOWER(@Login) = N'admin' THEN 1 ELSE 0 END;
        DECLARE @EndAt DATETIME2;
        DECLARE @ExistingCash DECIMAL(15,2);

        IF @TMCUOICA IS NULL OR @TMCUOICA < 0
            THROW 52101, N'Tiền cuối ca phải là số không âm.', 1;

        IF @IsAdmin = 0
        BEGIN
            IF LOWER(@Login) <> LOWER(COALESCE(@MANV, ''))
               OR IS_ROLEMEMBER(N'rl_KeToan') <> 1
               OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = @MANV AND VAITRO = N'Kế toán'
               )
                THROW 52102, N'Chỉ Kế toán hoặc Admin được chốt tiền cuối ca.', 1;
        END;

        SELECT @EndAt = EndAt, @ExistingCash = TMCUOICA
        FROM dbo.vw_ThongTinCaLamViec WITH (UPDLOCK, HOLDLOCK)
        WHERE MACA = @MACA;

        IF @EndAt IS NULL
            THROW 52103, N'Ca làm việc không còn tồn tại hoặc thiếu thời gian hợp lệ.', 1;

        IF SYSDATETIME() < @EndAt
            THROW 52104, N'Chỉ được ghi tiền sau khi ca đã kết thúc.', 1;
        IF @ExistingCash IS NOT NULL
            THROW 52105, N'Tiền cuối ca đã được ghi. Mỗi ca chỉ được chốt một lần.', 1;

        UPDATE dbo.CA_LAM_VIEC
           SET TMCUOICA = @TMCUOICA
        WHERE MACA = @MACA AND TMCUOICA IS NULL;

        IF @@ROWCOUNT <> 1
            THROW 52106, N'Không thể chốt ca. Vui lòng tải lại dữ liệu.', 1;

        COMMIT TRANSACTION;
        SELECT CAST(1 AS BIT) AS SUCCESS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_TaoCa
    @SOCA INT,
    @TGMO TIME(7),
    @TGDONG TIME(7),
    @NGAYLAM DATE,
    @TMDAUCA DECIMAL(15,2),
    @MANV VARCHAR(20) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF @MANV IS NULL OR LTRIM(RTRIM(@MANV)) = ''
            SET @MANV = CONVERT(VARCHAR(20), ORIGINAL_LOGIN());

        IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
        BEGIN
            IF LOWER(ORIGINAL_LOGIN()) <> LOWER(@MANV)
               OR IS_ROLEMEMBER(N'rl_QuanLy') <> 1
               OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = @MANV AND VAITRO = N'Quản lý'
               )
                THROW 52201, N'Chỉ Quản lý hoặc Admin được tạo ca làm việc.', 1;
        END;

        IF @SOCA IS NULL OR @SOCA <= 0 OR @TGMO IS NULL OR @TGDONG IS NULL
           OR @NGAYLAM IS NULL OR @TMDAUCA IS NULL OR @TMDAUCA < 0
           OR @TGMO = @TGDONG
            THROW 52202, N'Thông tin ca làm việc không hợp lệ; giờ bắt đầu và kết thúc không được trùng nhau.', 1;

        IF @SOCA NOT IN (1, 2, 3)
            THROW 52204, N'Chỉ được tạo ca 1, ca 2 hoặc ca 3.', 1;

        IF EXISTS (
            SELECT 1 FROM dbo.CA_LAM_VIEC WITH (UPDLOCK, HOLDLOCK)
            WHERE NGAYLAM = @NGAYLAM AND SOCA = @SOCA
        )
            THROW 52203, N'Số ca đã tồn tại trong ngày đã chọn.', 1;

        INSERT INTO dbo.CA_LAM_VIEC
            (SOCA, TGMO, TGDONG, NGAYLAM, TMDAUCA, TMCUOICA)
        OUTPUT INSERTED.MACA
        VALUES (@SOCA, @TGMO, @TGDONG, @NGAYLAM, @TMDAUCA, NULL);

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_XoaCa
    @MACA INT,
    @MANV VARCHAR(20) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF @MANV IS NULL OR LTRIM(RTRIM(@MANV)) = ''
            SET @MANV = CONVERT(VARCHAR(20), ORIGINAL_LOGIN());

        IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
        BEGIN
            IF LOWER(ORIGINAL_LOGIN()) <> LOWER(@MANV)
               OR IS_ROLEMEMBER(N'rl_QuanLy') <> 1
               OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = @MANV AND VAITRO = N'Quản lý'
               )
                THROW 52301, N'Chỉ Quản lý hoặc Admin được xóa ca làm việc.', 1;
        END;

        DECLARE @StartAt DATETIME2;
        DECLARE @ClosingCash DECIMAL(15,2);

        SELECT @StartAt = StartAt, @ClosingCash = TMCUOICA
        FROM dbo.vw_ThongTinCaLamViec WITH (UPDLOCK, HOLDLOCK)
        WHERE MACA = @MACA;

        IF @StartAt IS NULL
            THROW 52302, N'Ca làm việc không còn tồn tại.', 1;
        IF @StartAt <= SYSDATETIME() OR @ClosingCash IS NOT NULL
            THROW 52303, N'Chỉ được xóa ca chưa bắt đầu và chưa chốt tiền cuối ca.', 1;
        IF EXISTS (
            SELECT 1 FROM dbo.HOA_DON WITH (UPDLOCK, HOLDLOCK)
            WHERE MACA = @MACA
        )
            THROW 52304, N'Không thể xóa ca vì đã có hóa đơn liên kết.', 1;

        DELETE FROM dbo.CA_LAM_VIEC WHERE MACA = @MACA;
        IF @@ROWCOUNT <> 1
            THROW 52305, N'Không thể xóa ca làm việc đã chọn.', 1;

        COMMIT TRANSACTION;
        SELECT CAST(1 AS BIT) AS SUCCESS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_LuuNhaCungCap
    @MANCC VARCHAR(20) = NULL,
    @TENNCC NVARCHAR(100),
    @SDT VARCHAR(15) = NULL,
    @DIACHI NVARCHAR(255) = NULL,
    @MST VARCHAR(20) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
           AND (
                IS_ROLEMEMBER(N'rl_QuanLy') <> 1
                OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Quản lý'
                )
           )
            THROW 52401, N'Chỉ Quản lý hoặc Admin được quản lý nhà cung cấp.', 1;

        IF NULLIF(LTRIM(RTRIM(@TENNCC)), N'') IS NULL
            THROW 52402, N'Tên nhà cung cấp không được để trống.', 1;

        IF @MANCC IS NULL
        BEGIN
            DECLARE @NextNcc BIGINT;
            SELECT @NextNcc = COALESCE(
                MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANCC, 4, 17))), 0
            ) + 1
            FROM dbo.NHA_CUNG_CAP WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MANCC, 3)) = 'NCC'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MANCC, 4, 17)) IS NOT NULL;

            SET @MANCC = 'NCC' + CASE
                WHEN @NextNcc < 1000 THEN RIGHT('000' + CONVERT(VARCHAR(17), @NextNcc), 3)
                ELSE CONVERT(VARCHAR(17), @NextNcc)
            END;

            INSERT INTO dbo.NHA_CUNG_CAP
                (MANCC, TENNCC, SDT, DIACHI, MST, IS_DELETED)
            VALUES
                (@MANCC, @TENNCC, @SDT, @DIACHI, @MST, 0);
        END
        ELSE
        BEGIN
            UPDATE dbo.NHA_CUNG_CAP
               SET TENNCC = @TENNCC, SDT = @SDT, DIACHI = @DIACHI, MST = @MST
            WHERE MANCC = @MANCC AND IS_DELETED = 0;

            IF @@ROWCOUNT <> 1
                THROW 52403, N'Nhà cung cấp không tồn tại hoặc đã ngừng hoạt động.', 1;
        END;

        COMMIT TRANSACTION;
        SELECT @MANCC AS MANCC;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DoiTrangThaiNhaCungCap
    @MANCC VARCHAR(20),
    @IS_DELETED BIT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
           AND (
                IS_ROLEMEMBER(N'rl_QuanLy') <> 1
                OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Quản lý'
                )
           )
            THROW 52501, N'Chỉ Quản lý hoặc Admin được thay đổi trạng thái nhà cung cấp.', 1;

        UPDATE dbo.NHA_CUNG_CAP
           SET IS_DELETED = @IS_DELETED
        WHERE MANCC = @MANCC
          AND IS_DELETED = CASE WHEN @IS_DELETED = 1 THEN 0 ELSE 1 END;

        DECLARE @Changed INT = @@ROWCOUNT;
        COMMIT TRANSACTION;
        SELECT CAST(CASE WHEN @Changed = 1 THEN 1 ELSE 0 END AS BIT) AS SUCCESS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

-- Thay danh sách trong cùng giao dịch. Đơn đã đặt giữ tiền giảm từng dòng.
CREATE OR ALTER PROCEDURE dbo.sp_LuuMatHangVoucher @MAKM VARCHAR(32), @MatHang NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRANSACTION;
        IF LOWER(ORIGINAL_LOGIN()) <> N'admin' AND
          (ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'),0) <> 1 OR NOT EXISTS (
               SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV=ORIGINAL_LOGIN() AND VAITRO=N'Quản lý'))
            THROW 52605, N'Không có quyền quản lý voucher.', 1;
        IF NOT EXISTS (SELECT 1 FROM dbo.CHUONG_TRINH_KM WITH (XLOCK,HOLDLOCK)
                       WHERE MAKM=@MAKM AND PHAM_VI='items' AND IS_DELETED=0)
            THROW 52606, N'Voucher mặt hàng không tồn tại hoặc đã ngừng.', 1;
        DECLARE @Lines TABLE (MASP VARCHAR(20) PRIMARY KEY, LOAI VARCHAR(10), GIA_TRI DECIMAL(15,2));
        INSERT @Lines SELECT MASP, LOAI, GIA_TRI FROM OPENJSON(@MatHang)
            WITH (MASP VARCHAR(20) '$.product_code', LOAI VARCHAR(10) '$.kind', GIA_TRI DECIMAL(15,2) '$.value');
        IF NOT EXISTS (SELECT 1 FROM @Lines) OR EXISTS (
            SELECT 1 FROM @Lines L LEFT JOIN dbo.SAN_PHAM S ON S.MASP=L.MASP
            LEFT JOIN dbo.CHI_TIET_VOUCHER V ON V.MAKM=@MAKM AND V.MASP=L.MASP
                AND V.LOAI=L.LOAI AND V.GIA_TRI=L.GIA_TRI
            WHERE V.MASP IS NULL AND (S.MASP IS NULL OR S.IS_DELETED=1 OR S.HIEN_THI_ONLINE=0 OR S.GIABAN<=0
               OR (L.LOAI='amount' AND L.GIA_TRI>=S.GIABAN)))
            THROW 52607, N'Chọn mặt hàng đang bán online và mức giảm nhỏ hơn giá bán.', 1;
        IF (SELECT COUNT(*) FROM @Lines)<2 AND EXISTS (
            SELECT 1 FROM dbo.CHUONG_TRINH_KM WHERE MAKM=@MAKM AND DU_BO=1)
            THROW 52612, N'Bộ sách phải có ít nhất hai mặt hàng.', 1;
        -- Chỉ ghi nhật ký cho dòng thực sự đổi.
        UPDATE V SET LOAI=L.LOAI, GIA_TRI=L.GIA_TRI
        FROM dbo.CHI_TIET_VOUCHER V JOIN @Lines L ON V.MASP=L.MASP
        WHERE V.MAKM=@MAKM AND (V.LOAI<>L.LOAI OR V.GIA_TRI<>L.GIA_TRI);
        DELETE V FROM dbo.CHI_TIET_VOUCHER V WHERE V.MAKM=@MAKM
            AND NOT EXISTS (SELECT 1 FROM @Lines L WHERE L.MASP=V.MASP AND L.LOAI=V.LOAI AND L.GIA_TRI=V.GIA_TRI);
        INSERT dbo.CHI_TIET_VOUCHER (MAKM,MASP,LOAI,GIA_TRI)
        SELECT @MAKM,L.MASP,L.LOAI,L.GIA_TRI FROM @Lines L
        WHERE NOT EXISTS (SELECT 1 FROM dbo.CHI_TIET_VOUCHER V WHERE V.MAKM=@MAKM AND V.MASP=L.MASP);
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO
GRANT EXECUTE ON dbo.sp_LuuMatHangVoucher TO rl_QuanLy;
GO

CREATE OR ALTER PROCEDURE dbo.sp_TaoKhuyenMai
    @TENKM NVARCHAR(100),
    @TYLEGIAM DECIMAL(5,2),
    @NGAYBD DATETIME,
    @NGAYKT DATETIME,
    @MAKM VARCHAR(32),
    @PhamVi VARCHAR(8) = 'pos',
    @MatHang NVARCHAR(MAX) = NULL,
    @DonToiThieu BIGINT = 0,
    @MaCanSua VARCHAR(32) = NULL,
    @GiamToiDa BIGINT = 0,
    @GioiHanLuot INT = 0,
    @NganSach BIGINT = 0,
    @GioiHanTaiKhoan INT = 0, @CongKhai BIT = 0, @SlToiThieu INT = 0, @DuBo BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
           AND (
                IS_ROLEMEMBER(N'rl_QuanLy') <> 1
                OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Quản lý'
                )
           )
            THROW 52601, N'Chỉ Quản lý hoặc Admin được tạo khuyến mãi.', 1;

        IF NULLIF(LTRIM(RTRIM(@TENKM)), N'') IS NULL
           OR @TYLEGIAM IS NULL OR @TYLEGIAM < 0 OR @TYLEGIAM > 100
           OR @NGAYBD IS NULL OR @NGAYKT IS NULL OR @NGAYBD >= @NGAYKT
            THROW 52602, N'Thông tin chương trình khuyến mãi không hợp lệ.', 1;

        IF @MAKM IS NULL OR LEN(@MAKM)<3 OR @MAKM COLLATE Latin1_General_100_BIN2 LIKE '%[^A-Z0-9_-]%'
            OR (@PhamVi IN ('shop','both') AND (@TYLEGIAM <= 0 OR @TYLEGIAM >= 100))
            THROW 52603, N'Mã khuyến mãi hoặc tỷ lệ giảm không hợp lệ.', 1;

        IF EXISTS (SELECT 1 FROM dbo.CHUONG_TRINH_KM WITH (UPDLOCK, HOLDLOCK)
                   WHERE MAKM=@MAKM AND (@MaCanSua IS NULL OR MAKM<>@MaCanSua))
            THROW 52604, N'Mã khuyến mãi đã được sử dụng.', 1;
        IF @MaCanSua IS NULL
        BEGIN
            INSERT INTO dbo.CHUONG_TRINH_KM
                (MAKM, TENKM, TYLEGIAM, NGAYBD, NGAYKT, IS_DELETED, PHAM_VI,
                 DON_TOI_THIEU, GIAM_TOI_DA, GIOI_HAN_LUOT, NGAN_SACH,
                 GIOI_HAN_TAI_KHOAN, CONG_KHAI, SL_TOI_THIEU, DU_BO)
            VALUES (@MAKM, @TENKM, @TYLEGIAM, @NGAYBD, @NGAYKT, 0, @PhamVi,
                    @DonToiThieu, @GiamToiDa, @GioiHanLuot, @NganSach,
                    @GioiHanTaiKhoan, @CongKhai, @SlToiThieu, @DuBo);
        END
        ELSE
        BEGIN
            UPDATE dbo.CHUONG_TRINH_KM
               SET TENKM=@TENKM, TYLEGIAM=@TYLEGIAM, NGAYBD=@NGAYBD, NGAYKT=@NGAYKT,
                   MAKM=@MAKM, PHAM_VI=@PhamVi, DON_TOI_THIEU=@DonToiThieu, GIAM_TOI_DA=@GiamToiDa,
                   GIOI_HAN_LUOT=@GioiHanLuot, NGAN_SACH=@NganSach, GIOI_HAN_TAI_KHOAN=@GioiHanTaiKhoan,
                   CONG_KHAI=@CongKhai, SL_TOI_THIEU=@SlToiThieu, DU_BO=@DuBo
            WHERE MAKM=@MaCanSua AND IS_DELETED=0;
            IF @@ROWCOUNT<>1 THROW 52609, N'Khuyến mãi không tồn tại hoặc đã ngừng.', 1;
            IF @PhamVi<>'items' DELETE FROM dbo.CHI_TIET_VOUCHER WHERE MAKM=@MAKM;
        END;
        IF @PhamVi='items' EXEC dbo.sp_LuuMatHangVoucher @MAKM, @MatHang;

        COMMIT TRANSACTION;
        SELECT @MAKM AS MAKM;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DoiTenKhuyenMai
    @MAKM VARCHAR(32),
    @TENKM NVARCHAR(100)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
       AND (
            IS_ROLEMEMBER(N'rl_QuanLy') <> 1
            OR NOT EXISTS (
                SELECT 1 FROM dbo.NHAN_VIEN
                WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Quản lý'
            )
       )
        THROW 52701, N'Chỉ Quản lý hoặc Admin được đổi tên khuyến mãi.', 1;
    IF NULLIF(LTRIM(RTRIM(@TENKM)), N'') IS NULL
        THROW 52702, N'Tên khuyến mãi không được để trống.', 1;

    UPDATE dbo.CHUONG_TRINH_KM
       SET TENKM = @TENKM
    WHERE MAKM = @MAKM AND IS_DELETED = 0;

    IF @@ROWCOUNT <> 1
        THROW 52703, N'Khuyến mãi không tồn tại hoặc đã bị xóa.', 1;

    SELECT @MAKM AS MAKM;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_XoaMemKhuyenMai
    @MAKM VARCHAR(32)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
       AND (
            IS_ROLEMEMBER(N'rl_QuanLy') <> 1
            OR NOT EXISTS (
                SELECT 1 FROM dbo.NHAN_VIEN
                WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Quản lý'
            )
       )
        THROW 52801, N'Chỉ Quản lý hoặc Admin được ngừng khuyến mãi.', 1;

    UPDATE dbo.CHUONG_TRINH_KM
       SET IS_DELETED = 1
    WHERE MAKM = @MAKM AND IS_DELETED = 0;

    IF @@ROWCOUNT <> 1
        THROW 52802, N'Khuyến mãi không tồn tại hoặc đã được ngừng áp dụng.', 1;

    SELECT @MAKM AS MAKM;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThemDanhMuc
    @Loai VARCHAR(20),
    @Ten NVARCHAR(100),
    @ThongTin NVARCHAR(255) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
           AND NOT (
                (IS_ROLEMEMBER(N'rl_QuanLy') = 1
                 AND EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Quản lý'))
                OR
                (IS_ROLEMEMBER(N'rl_NhanVienKho') = 1
                 AND EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Nhân viên kho'))
           )
            THROW 52901, N'Chỉ Quản lý, Nhân viên kho hoặc Admin được thêm danh mục.', 1;

        IF NULLIF(LTRIM(RTRIM(@Ten)), N'') IS NULL
            THROW 52902, N'Tên danh mục không được để trống.', 1;

        DECLARE @NextCode BIGINT;
        DECLARE @Code VARCHAR(20);

        IF @Loai = 'authors'
        BEGIN
            SELECT @NextCode = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18))), 0) + 1
            FROM dbo.TAC_GIA WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MATG, 2)) = 'TG'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18)) IS NOT NULL;
            SET @Code = 'TG' + CASE WHEN @NextCode < 1000 THEN RIGHT('000' + CONVERT(VARCHAR(17), @NextCode), 3) ELSE CONVERT(VARCHAR(17), @NextCode) END;
            INSERT INTO dbo.TAC_GIA (MATG, TENTG, IS_DELETED) VALUES (@Code, @Ten, 0);
        END
        ELSE IF @Loai = 'genres'
        BEGIN
            SELECT @NextCode = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATL, 3, 18))), 0) + 1
            FROM dbo.THE_LOAI WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MATL, 2)) = 'TL'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATL, 3, 18)) IS NOT NULL;
            SET @Code = 'TL' + CASE WHEN @NextCode < 1000 THEN RIGHT('000' + CONVERT(VARCHAR(17), @NextCode), 3) ELSE CONVERT(VARCHAR(17), @NextCode) END;
            INSERT INTO dbo.THE_LOAI (MATL, TENTL, IS_DELETED) VALUES (@Code, @Ten, 0);
        END
        ELSE IF @Loai = 'publishers'
        BEGIN
            SELECT @NextCode = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANXB, 4, 17))), 0) + 1
            FROM dbo.NHA_XUAT_BAN WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MANXB, 3)) = 'NXB'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MANXB, 4, 17)) IS NOT NULL;
            SET @Code = 'NXB' + CASE WHEN @NextCode < 1000 THEN RIGHT('000' + CONVERT(VARCHAR(17), @NextCode), 3) ELSE CONVERT(VARCHAR(17), @NextCode) END;
            INSERT INTO dbo.NHA_XUAT_BAN (MANXB, TENNXB, DIACHI, IS_DELETED) VALUES (@Code, @Ten, @ThongTin, 0);
        END
        ELSE IF @Loai = 'brands'
        BEGIN
            SELECT @NextCode = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATH, 3, 18))), 0) + 1
            FROM dbo.THUONG_HIEU WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MATH, 2)) = 'TH'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATH, 3, 18)) IS NOT NULL;
            SET @Code = 'TH' + CASE WHEN @NextCode < 1000 THEN RIGHT('000' + CONVERT(VARCHAR(17), @NextCode), 3) ELSE CONVERT(VARCHAR(17), @NextCode) END;
            INSERT INTO dbo.THUONG_HIEU (MATH, TENTH, XUATXU, IS_DELETED) VALUES (@Code, @Ten, @ThongTin, 0);
        END
        ELSE IF @Loai = 'book_categories'
        BEGIN
            SELECT @NextCode = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MADMS, 4, 17))), 0) + 1
            FROM dbo.DANH_MUC_SACH WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MADMS, 3)) = 'DMS'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MADMS, 4, 17)) IS NOT NULL;
            SET @Code = 'DMS' + CASE WHEN @NextCode < 1000 THEN RIGHT('000' + CONVERT(VARCHAR(17), @NextCode), 3) ELSE CONVERT(VARCHAR(17), @NextCode) END;
            INSERT INTO dbo.DANH_MUC_SACH (MADMS, TENDMS, IS_DELETED) VALUES (@Code, @Ten, 0);
        END
        ELSE
            THROW 52903, N'Loại danh mục không hợp lệ.', 1;

        COMMIT TRANSACTION;
        SELECT @Code AS MA;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_SuaDanhMuc
    @Loai VARCHAR(20),
    @Ma VARCHAR(20),
    @Ten NVARCHAR(100),
    @ThongTin NVARCHAR(255) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
       AND NOT (
            (IS_ROLEMEMBER(N'rl_QuanLy') = 1
             AND EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Quản lý'))
            OR
            (IS_ROLEMEMBER(N'rl_NhanVienKho') = 1
             AND EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Nhân viên kho'))
       )
        THROW 53001, N'Không có quyền cập nhật danh mục.', 1;

    IF NULLIF(LTRIM(RTRIM(@Ten)), N'') IS NULL
        THROW 53002, N'Tên danh mục không được để trống.', 1;

    DECLARE @Changed INT = 0;
    IF @Loai = 'authors'
        UPDATE dbo.TAC_GIA SET TENTG = @Ten WHERE MATG = @Ma AND IS_DELETED = 0;
    ELSE IF @Loai = 'genres'
        UPDATE dbo.THE_LOAI SET TENTL = @Ten WHERE MATL = @Ma AND IS_DELETED = 0;
    ELSE IF @Loai = 'publishers'
        UPDATE dbo.NHA_XUAT_BAN SET TENNXB = @Ten, DIACHI = @ThongTin WHERE MANXB = @Ma AND IS_DELETED = 0;
    ELSE IF @Loai = 'brands'
        UPDATE dbo.THUONG_HIEU SET TENTH = @Ten, XUATXU = @ThongTin WHERE MATH = @Ma AND IS_DELETED = 0;
    ELSE IF @Loai = 'book_categories'
        UPDATE dbo.DANH_MUC_SACH SET TENDMS = @Ten WHERE MADMS = @Ma AND IS_DELETED = 0;
    ELSE
        THROW 53003, N'Loại danh mục không hợp lệ.', 1;

    SET @Changed = @@ROWCOUNT;
    IF @Changed <> 1
        THROW 53004, N'Danh mục không tồn tại hoặc đã bị xóa.', 1;

    SELECT CAST(1 AS BIT) AS SUCCESS;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_XoaMemDanhMuc
    @Loai VARCHAR(20),
    @Ma VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
       AND (
            IS_ROLEMEMBER(N'rl_QuanLy') <> 1
            OR NOT EXISTS (
                SELECT 1 FROM dbo.NHAN_VIEN
                WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Quản lý'
            )
       )
        THROW 53101, N'Chỉ Quản lý hoặc Admin được xóa mềm danh mục.', 1;

    IF @Loai = 'authors'
        UPDATE dbo.TAC_GIA SET IS_DELETED = 1 WHERE MATG = @Ma AND IS_DELETED = 0;
    ELSE IF @Loai = 'genres'
        UPDATE dbo.THE_LOAI SET IS_DELETED = 1 WHERE MATL = @Ma AND IS_DELETED = 0;
    ELSE IF @Loai = 'publishers'
        UPDATE dbo.NHA_XUAT_BAN SET IS_DELETED = 1 WHERE MANXB = @Ma AND IS_DELETED = 0;
    ELSE IF @Loai = 'brands'
        UPDATE dbo.THUONG_HIEU SET IS_DELETED = 1 WHERE MATH = @Ma AND IS_DELETED = 0;
    ELSE IF @Loai = 'book_categories'
        UPDATE dbo.DANH_MUC_SACH SET IS_DELETED = 1 WHERE MADMS = @Ma AND IS_DELETED = 0;
    ELSE
        THROW 53102, N'Loại danh mục không hợp lệ.', 1;

    IF @@ROWCOUNT <> 1
        THROW 53103, N'Danh mục không tồn tại hoặc đã bị xóa.', 1;

    SELECT CAST(1 AS BIT) AS SUCCESS;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_LuuSanPham
    @MASP VARCHAR(20) = NULL,
    @LOAI VARCHAR(10),
    @TENSP NVARCHAR(150),
    @DVT NVARCHAR(30),
    @BARCODE VARCHAR(50) = NULL,
    @GIABAN DECIMAL(15,2),
    @VAT DECIMAL(5,2),
    @ISBN VARCHAR(20) = NULL,
    @NAMXB INT = NULL,
    @MANXB VARCHAR(20) = NULL,
    @BookCategoriesJson NVARCHAR(MAX) = N'[]',
    @NGAYSX DATETIME = NULL,
    @MATH VARCHAR(20) = NULL,
    @AuthorsJson NVARCHAR(MAX) = N'[]',
    @GenresJson NVARCHAR(MAX) = N'[]',
    @MO_TA_NGAN NVARCHAR(500) = NULL,
    @MO_TA_CHI_TIET NVARCHAR(MAX) = NULL,
    -- NULL giữ nguyên nội dung web khi chỉ sửa thông tin bán tại quầy.
    @HIEN_THI_ONLINE BIT = NULL,
    @LuuDongGoi BIT = 0,
    @KhoiLuongG INT = NULL, @DaiMM INT = NULL, @RongMM INT = NULL, @CaoMM INT = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @CodeLockResult INT;
        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'CSDLQLNHASACH:SanPham',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 15000;
        IF @CodeLockResult < 0
            THROW 53216, N'Không thể khóa quy trình sản phẩm do đang có giao dịch khác. Vui lòng thử lại.', 1;

        DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
        DECLARE @IsAdmin BIT = CASE WHEN LOWER(@Login) = N'admin' THEN 1 ELSE 0 END;
        DECLARE @IsManager BIT = 0;
        DECLARE @IsWarehouse BIT = 0;
        DECLARE @IsCreate BIT = CASE WHEN @MASP IS NULL OR LTRIM(RTRIM(@MASP)) = '' THEN 1 ELSE 0 END;
        DECLARE @Code VARCHAR(20);

        IF @IsAdmin = 0
        BEGIN
            IF IS_ROLEMEMBER(N'rl_QuanLy') = 1
               AND EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = @Login AND VAITRO = N'Quản lý'
               )
                SET @IsManager = 1;

            IF IS_ROLEMEMBER(N'rl_NhanVienKho') = 1
               AND EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = @Login AND VAITRO = N'Nhân viên kho'
               )
                SET @IsWarehouse = 1;

            IF @IsManager = 0 AND @IsWarehouse = 0
                THROW 53201, N'Chỉ Quản lý, Nhân viên kho hoặc Admin được lưu sản phẩm.', 1;
        END
        ELSE
            SET @IsManager = 1;

        IF NULLIF(LTRIM(RTRIM(@TENSP)), N'') IS NULL
           OR NULLIF(LTRIM(RTRIM(@DVT)), N'') IS NULL
           OR @GIABAN IS NULL OR @GIABAN < 0
           OR @VAT IS NULL OR @VAT < 0 OR @VAT > 100
            THROW 53202, N'Tên, đơn vị tính, giá bán hoặc VAT không hợp lệ.', 1;

        -- Nhân viên kho chỉ được tạo sản phẩm với giá bán 0; Quản lý/Admin thiết lập giá sau.
        IF @IsCreate = 1 AND @IsManager = 0 AND @GIABAN <> 0
            THROW 53217, N'Chỉ Quản lý hoặc Admin được thiết lập giá bán khi tạo sản phẩm.', 1;

        IF @LOAI NOT IN ('book', 'other')
            THROW 53203, N'Loại sản phẩm không hợp lệ.', 1;

        IF ISJSON(@AuthorsJson) <> 1 OR ISJSON(@GenresJson) <> 1 OR ISJSON(@BookCategoriesJson) <> 1
            THROW 53204, N'Danh sách tác giả, thể loại hoặc danh mục sách không phải JSON hợp lệ.', 1;

        IF @IsCreate = 1
        BEGIN
            DECLARE @NextProduct BIGINT;
            SELECT @NextProduct = COALESCE(
                MAX(TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18))), 0
            ) + 1
            FROM dbo.SAN_PHAM
            WHERE UPPER(LEFT(MASP, 2)) = 'SP'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18)) IS NOT NULL;

            SET @Code = 'SP' + CASE
                WHEN @NextProduct < 1000 THEN RIGHT('000' + CONVERT(VARCHAR(18), @NextProduct), 3)
                ELSE CONVERT(VARCHAR(18), @NextProduct)
            END;
        END
        ELSE
            SET @Code = @MASP;

        IF @BARCODE IS NOT NULL AND EXISTS (
            SELECT 1 FROM dbo.SAN_PHAM WITH (UPDLOCK, HOLDLOCK)
            WHERE BARCODE = @BARCODE
              AND MASP <> @Code
        )
            THROW 53205, N'Mã vạch đã được gán cho một sản phẩm khác.', 1;

        DECLARE @Authors TABLE (MATG VARCHAR(20) PRIMARY KEY);
        DECLARE @Genres TABLE (MATL VARCHAR(20) PRIMARY KEY);
        DECLARE @BookCategories TABLE (MADMS VARCHAR(20) PRIMARY KEY);

        INSERT INTO @Authors (MATG)
        SELECT DISTINCT TRY_CONVERT(VARCHAR(20), [value])
        FROM OPENJSON(@AuthorsJson)
        WHERE NULLIF(LTRIM(RTRIM([value])), '') IS NOT NULL;

        INSERT INTO @Genres (MATL)
        SELECT DISTINCT TRY_CONVERT(VARCHAR(20), [value])
        FROM OPENJSON(@GenresJson)
        WHERE NULLIF(LTRIM(RTRIM([value])), '') IS NOT NULL;

        INSERT INTO @BookCategories (MADMS)
        SELECT DISTINCT TRY_CONVERT(VARCHAR(20), [value])
        FROM OPENJSON(@BookCategoriesJson)
        WHERE NULLIF(LTRIM(RTRIM([value])), '') IS NOT NULL;

        IF @LOAI = 'book'
        BEGIN
            IF NULLIF(LTRIM(RTRIM(@MANXB)), '') IS NULL
                THROW 53206, N'Vui lòng chọn nhà xuất bản.', 1;
            IF NOT EXISTS (
                SELECT 1
                FROM dbo.NHA_XUAT_BAN NXB WITH (UPDLOCK, HOLDLOCK)
                WHERE NXB.MANXB = @MANXB
                  AND (
                      ISNULL(NXB.IS_DELETED, 0) = 0
                      OR (
                          @IsCreate = 0
                          AND EXISTS (
                              SELECT 1 FROM dbo.SACH S
                              WHERE S.MASP = @MASP AND S.MANXB = @MANXB
                          )
                      )
                  )
            )
                THROW 53207, N'Nhà xuất bản không tồn tại hoặc đã ngừng sử dụng.', 1;

            IF EXISTS (
                SELECT 1 FROM @BookCategories C
                LEFT JOIN dbo.DANH_MUC_SACH D WITH (UPDLOCK, HOLDLOCK) ON D.MADMS = C.MADMS
                WHERE D.MADMS IS NULL OR (ISNULL(D.IS_DELETED, 0) = 1 AND NOT EXISTS (
                    SELECT 1 FROM dbo.THUOC_DMS TD WHERE TD.MASP = @MASP AND TD.MADMS = C.MADMS
                ))
            )
                THROW 53218, N'Danh mục sách không tồn tại hoặc đã ngừng sử dụng; chỉ được giữ danh mục cũ.', 1;

            IF EXISTS (
                SELECT 1
                FROM @Authors A
                LEFT JOIN dbo.TAC_GIA T WITH (UPDLOCK, HOLDLOCK)
                    ON T.MATG = A.MATG
                WHERE T.MATG IS NULL
                   OR (
                       ISNULL(T.IS_DELETED, 0) = 1
                       AND NOT EXISTS (
                           SELECT 1 FROM dbo.THUOC_TG TTG
                           WHERE TTG.MASP = @MASP AND TTG.MATG = A.MATG
                       )
                   )
            )
                THROW 53208, N'Tác giả không tồn tại hoặc đã ngừng sử dụng; chỉ được giữ liên kết cũ.', 1;

            IF EXISTS (
                SELECT 1
                FROM @Genres G
                LEFT JOIN dbo.THE_LOAI T WITH (UPDLOCK, HOLDLOCK)
                    ON T.MATL = G.MATL
                WHERE T.MATL IS NULL
                   OR (
                       ISNULL(T.IS_DELETED, 0) = 1
                       AND NOT EXISTS (
                           SELECT 1 FROM dbo.THUOC_TL TTL
                           WHERE TTL.MASP = @MASP AND TTL.MATL = G.MATL
                       )
                   )
            )
                THROW 53209, N'Thể loại không tồn tại hoặc đã ngừng sử dụng; chỉ được giữ liên kết cũ.', 1;
        END
        ELSE
        BEGIN
            IF NULLIF(LTRIM(RTRIM(@MATH)), '') IS NULL
                THROW 53210, N'Vui lòng chọn thương hiệu.', 1;
            IF NOT EXISTS (
                SELECT 1
                FROM dbo.THUONG_HIEU TH WITH (UPDLOCK, HOLDLOCK)
                WHERE TH.MATH = @MATH
                  AND (
                      ISNULL(TH.IS_DELETED, 0) = 0
                      OR (
                          @IsCreate = 0
                          AND EXISTS (
                              SELECT 1 FROM dbo.SAN_PHAM_KHAC SPK
                              WHERE SPK.MASP = @MASP AND SPK.MATH = @MATH
                          )
                      )
                  )
            )
                THROW 53211, N'Thương hiệu không tồn tại hoặc đã ngừng sử dụng.', 1;
        END;

        IF (@IsCreate = 1 AND @HIEN_THI_ONLINE = 1 AND @GIABAN <= 0)
           OR (@IsCreate = 0 AND EXISTS (
               SELECT 1 FROM dbo.SAN_PHAM WITH (UPDLOCK, HOLDLOCK)
               WHERE MASP = @MASP AND COALESCE(@HIEN_THI_ONLINE, HIEN_THI_ONLINE) = 1
                 AND (CASE WHEN @IsManager = 1 THEN @GIABAN ELSE GIABAN END) <= 0
           ))
            THROW 53230, N'Cần đặt giá bán lớn hơn 0 trước khi hiển thị online.', 1;

        IF @IsCreate = 1
        BEGIN
            INSERT INTO dbo.SAN_PHAM
                (MASP, TENSP, DVT, GIANHAP, GIABAN, SLTON, VAT, IS_DELETED, BARCODE,
                 MO_TA_NGAN, MO_TA_CHI_TIET, HIEN_THI_ONLINE, NGAY_CAP_NHAT_WEB,
                 KHOI_LUONG_G, DAI_MM, RONG_MM, CAO_MM)
            VALUES
                (@Code, @TENSP, @DVT, 0, @GIABAN, 0, @VAT, 0, @BARCODE,
                 @MO_TA_NGAN, @MO_TA_CHI_TIET, COALESCE(@HIEN_THI_ONLINE, 0),
                 CASE WHEN @HIEN_THI_ONLINE IS NOT NULL THEN SYSUTCDATETIME() END,
                 CASE WHEN @LuuDongGoi = 1 THEN @KhoiLuongG END,
                 CASE WHEN @LuuDongGoi = 1 THEN @DaiMM END,
                 CASE WHEN @LuuDongGoi = 1 THEN @RongMM END,
                 CASE WHEN @LuuDongGoi = 1 THEN @CaoMM END);

            IF @LOAI = 'book'
            BEGIN
                INSERT INTO dbo.SACH (MASP, ISBN, NAMXB, MANXB)
                VALUES (@Code, @ISBN, @NAMXB, @MANXB);

                INSERT INTO dbo.THUOC_DMS (MASP, MADMS)
                SELECT @Code, MADMS FROM @BookCategories;

                INSERT INTO dbo.THUOC_TG (MATG, MASP)
                SELECT MATG, @Code FROM @Authors;

                INSERT INTO dbo.THUOC_TL (MATL, MASP)
                SELECT MATL, @Code FROM @Genres;
            END
            ELSE
            BEGIN
                INSERT INTO dbo.SAN_PHAM_KHAC (MASP, NGAYSX, MATH)
                VALUES (@Code, @NGAYSX, @MATH);
            END;
        END
        ELSE
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM dbo.SAN_PHAM WITH (UPDLOCK, HOLDLOCK)
                WHERE MASP = @Code AND IS_DELETED = 0
            )
                THROW 53212, N'Sản phẩm không tồn tại hoặc đã bị xóa mềm.', 1;

            IF @LOAI = 'book' AND NOT EXISTS (SELECT 1 FROM dbo.SACH WHERE MASP = @Code)
                THROW 53213, N'Sản phẩm không có thông tin sách tương ứng.', 1;
            IF @LOAI = 'other' AND NOT EXISTS (SELECT 1 FROM dbo.SAN_PHAM_KHAC WHERE MASP = @Code)
                THROW 53214, N'Sản phẩm không có thông tin sản phẩm khác tương ứng.', 1;

            UPDATE dbo.SAN_PHAM
               SET TENSP = @TENSP,
                   DVT = @DVT,
                   BARCODE = @BARCODE,
                   VAT = @VAT,
                   GIABAN = CASE WHEN @IsManager = 1 THEN @GIABAN ELSE GIABAN END,
                   KHOI_LUONG_G = CASE WHEN @LuuDongGoi = 1 THEN @KhoiLuongG ELSE KHOI_LUONG_G END,
                   DAI_MM = CASE WHEN @LuuDongGoi = 1 THEN @DaiMM ELSE DAI_MM END,
                   RONG_MM = CASE WHEN @LuuDongGoi = 1 THEN @RongMM ELSE RONG_MM END,
                   CAO_MM = CASE WHEN @LuuDongGoi = 1 THEN @CaoMM ELSE CAO_MM END,
                   MO_TA_NGAN = CASE WHEN @HIEN_THI_ONLINE IS NULL THEN MO_TA_NGAN ELSE @MO_TA_NGAN END,
                   MO_TA_CHI_TIET = CASE WHEN @HIEN_THI_ONLINE IS NULL THEN MO_TA_CHI_TIET ELSE @MO_TA_CHI_TIET END,
                   HIEN_THI_ONLINE = COALESCE(@HIEN_THI_ONLINE, HIEN_THI_ONLINE),
                   NGAY_CAP_NHAT_WEB = CASE WHEN @HIEN_THI_ONLINE IS NULL THEN NGAY_CAP_NHAT_WEB
                                            ELSE SYSUTCDATETIME() END
            WHERE MASP = @Code AND IS_DELETED = 0;

            IF @LOAI = 'book'
            BEGIN
                UPDATE dbo.SACH
                   SET ISBN = @ISBN,
                       NAMXB = @NAMXB,
                       MANXB = @MANXB
                WHERE MASP = @Code;

                DELETE FROM dbo.THUOC_DMS WHERE MASP = @Code;
                INSERT INTO dbo.THUOC_DMS (MASP, MADMS)
                SELECT @Code, MADMS FROM @BookCategories;

                DELETE FROM dbo.THUOC_TG WHERE MASP = @Code;
                INSERT INTO dbo.THUOC_TG (MATG, MASP)
                SELECT MATG, @Code FROM @Authors;

                DELETE FROM dbo.THUOC_TL WHERE MASP = @Code;
                INSERT INTO dbo.THUOC_TL (MATL, MASP)
                SELECT MATL, @Code FROM @Genres;
            END
            ELSE
            BEGIN
                UPDATE dbo.SAN_PHAM_KHAC
                   SET NGAYSX = @NGAYSX,
                       MATH = @MATH
                WHERE MASP = @Code;
            END;
        END;

        COMMIT TRANSACTION;
        SELECT @Code AS MASP;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_XoaMemSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
           AND (
                IS_ROLEMEMBER(N'rl_QuanLy') <> 1
                OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N'Quản lý'
                )
           )
            THROW 53301, N'Chỉ Quản lý hoặc Admin được xóa mềm sản phẩm.', 1;

        DECLARE @Name NVARCHAR(150);
        DECLARE @Stock INT;

        SELECT @Name = TENSP, @Stock = SLTON
        FROM dbo.SAN_PHAM WITH (UPDLOCK, HOLDLOCK)
        WHERE MASP = @MASP AND IS_DELETED = 0;

        IF @Name IS NULL
            THROW 53302, N'Sản phẩm không tồn tại hoặc đã được xóa trước đó.', 1;

        IF @Stock > 0
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT CAST(0 AS BIT) AS SUCCESS, @Name AS TENSP, @Stock AS SLTON;
            RETURN;
        END;

        UPDATE dbo.SAN_PHAM
           SET IS_DELETED = 1
        WHERE MASP = @MASP AND IS_DELETED = 0 AND SLTON = 0;

        IF @@ROWCOUNT <> 1
            THROW 53303, N'Không thể xóa sản phẩm. Vui lòng tải lại dữ liệu và thử lại.', 1;

        COMMIT TRANSACTION;
        SELECT CAST(1 AS BIT) AS SUCCESS, @Name AS TENSP, 0 AS SLTON;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_LuuHoSoNhanVien
    @MANV VARCHAR(20),
    @TENNV NVARCHAR(100),
    @VAITRO NVARCHAR(50),
    @SDT VARCHAR(15) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
        THROW 53401, N'Chỉ tài khoản Admin được quản lý hồ sơ nhân viên.', 1;

    IF NULLIF(LTRIM(RTRIM(@MANV)), '') IS NULL
       OR LOWER(@MANV) = N'admin'
       OR NULLIF(LTRIM(RTRIM(@TENNV)), N'') IS NULL
       OR @VAITRO NOT IN (N'Quản lý', N'Thu ngân', N'Nhân viên kho', N'Kế toán')
        THROW 53402, N'Thông tin hồ sơ nhân viên không hợp lệ.', 1;

    IF EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV = @MANV)
    BEGIN
        UPDATE dbo.NHAN_VIEN
           SET TENNV = @TENNV, VAITRO = @VAITRO, SDT = @SDT
        WHERE MANV = @MANV;
    END
    ELSE
    BEGIN
        INSERT INTO dbo.NHAN_VIEN (MANV, TENNV, VAITRO, SDT)
        VALUES (@MANV, @TENNV, @VAITRO, @SDT);
    END;

    SELECT @MANV AS MANV;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_CapNhatVaiTroNhanVien
    @MANV VARCHAR(20),
    @VAITRO NVARCHAR(50)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
        THROW 53501, N'Chỉ tài khoản Admin được thay đổi vai trò nhân viên.', 1;
    IF NULLIF(LTRIM(RTRIM(@MANV)), '') IS NULL
       OR LOWER(@MANV) = N'admin'
       OR @VAITRO NOT IN (N'Quản lý', N'Thu ngân', N'Nhân viên kho', N'Kế toán')
        THROW 53502, N'Mã nhân viên hoặc vai trò không hợp lệ.', 1;

    UPDATE dbo.NHAN_VIEN
       SET VAITRO = @VAITRO
    WHERE MANV = @MANV;

    IF @@ROWCOUNT <> 1
        THROW 53503, N'Không tìm thấy hồ sơ nhân viên để cập nhật vai trò.', 1;

    SELECT @MANV AS MANV;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongKeDoanhThu
    @TuNgay DATE,
    @DenNgay DATE,
    @NhomTheo VARCHAR(10) = 'day'
AS
BEGIN
    SET NOCOUNT ON;

    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 51301, N'Khoảng ngày thống kê không hợp lệ.', 1;
    IF @NhomTheo NOT IN ('day', 'month', 'year')
        THROW 51302, N'Kiểu nhóm thời gian phải là day, month hoặc year.', 1;

    ;WITH InvoiceTotals AS (
        SELECT
            HD.MAHD, HD.NGAYLAP,
            COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM,
            SUM(CT.SOLUONG) AS SL_BAN,
            SUM(CT.SOLUONG * CT.DONGIA) AS TIEN_HANG,
            SUM(CT.SOLUONG * CT.GIAVON) AS GIA_VON
        FROM dbo.HOA_DON HD
        INNER JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.TRANGTHAI = 1
          AND HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MAHD, HD.NGAYLAP, KM.TYLEGIAM
    ),
    Sales AS (
        SELECT
            CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(NGAYLAP), MONTH(NGAYLAP), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(NGAYLAP), 1, 1)
                ELSE CAST(NGAYLAP AS DATE)
            END AS KY,
            SUM(SL_BAN) AS SL_BAN,
            SUM(TIEN_HANG - ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2)) AS DOANH_THU_BAN,
            SUM(GIA_VON) AS GIA_VON
        FROM InvoiceTotals
        GROUP BY CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(NGAYLAP), MONTH(NGAYLAP), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(NGAYLAP), 1, 1)
                ELSE CAST(NGAYLAP AS DATE)
            END
    ),
    ReturnDetails AS (
        SELECT
            CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), MONTH(PDT.NGAY_DOI_TRA), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), 1, 1)
                ELSE CAST(PDT.NGAY_DOI_TRA AS DATE)
            END AS KY,
            SUM(CASE WHEN CTDT.TINHTRANGHANG = 0
                THEN CTDT.SOLUONG * CTHD.GIAVON ELSE 0 END) AS GT_HANG_HONG,
            SUM(
                CASE
                    WHEN CTDT.TINHTRANGHANG = 0
                      OR (CTDT.HINH_THUC_XU_LY = 0 AND CTDT.TINHTRANGHANG = 1)
                    THEN -CTDT.SOLUONG * CTHD.GIAVON
                    ELSE 0
                END
                + CASE WHEN CTDT.HINH_THUC_XU_LY = 1
                       THEN CTDT.SOLUONG * CTHD.GIAVON ELSE 0 END
            ) AS DIEU_CHINH_GIA_VON
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        INNER JOIN dbo.CHI_TIET_HOA_DON CTHD
            ON CTHD.MAHD = PDT.MAHD AND CTHD.MASP = CTDT.MASP
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), MONTH(PDT.NGAY_DOI_TRA), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), 1, 1)
                ELSE CAST(PDT.NGAY_DOI_TRA AS DATE)
            END
    ),
    Refunds AS (
        SELECT
            CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), MONTH(NGAY_DOI_TRA), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), 1, 1)
                ELSE CAST(NGAY_DOI_TRA AS DATE)
            END AS KY,
            SUM(TONG_TIEN_HOAN) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA
        WHERE NGAY_DOI_TRA >= @TuNgay
          AND NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), MONTH(NGAY_DOI_TRA), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), 1, 1)
                ELSE CAST(NGAY_DOI_TRA AS DATE)
            END
    ),
    Periods AS (
        SELECT KY FROM Sales
        UNION SELECT KY FROM ReturnDetails
        UNION SELECT KY FROM Refunds
    )
    SELECT
        P.KY,
        COALESCE(S.SL_BAN, 0) AS SL_BAN,
        COALESCE(S.DOANH_THU_BAN, 0) AS DOANH_THU_BAN,
        COALESCE(S.GIA_VON, 0) + COALESCE(D.DIEU_CHINH_GIA_VON, 0) AS GIA_VON,
        COALESCE(D.GT_HANG_HONG, 0) AS GT_HANG_HONG,
        COALESCE(R.TIEN_HOAN, 0) AS TIEN_HOAN,
        COALESCE(S.DOANH_THU_BAN, 0)
            - COALESCE(S.GIA_VON, 0)
            - COALESCE(D.DIEU_CHINH_GIA_VON, 0)
            - COALESCE(D.GT_HANG_HONG, 0)
            - COALESCE(R.TIEN_HOAN, 0) AS LOI_NHUAN_UOC_TINH
    FROM Periods P
    LEFT JOIN Sales S ON S.KY = P.KY
    LEFT JOIN ReturnDetails D ON D.KY = P.KY
    LEFT JOIN Refunds R ON R.KY = P.KY
    ORDER BY P.KY;
END;
GO

/* =========================================================
   3. RETURN READ / AUTHORIZATION PROCEDURES
   ========================================================= */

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



/* =========================================================
   3. IMPORT READ / STOCK HISTORY PROCEDURES
   ========================================================= */


CREATE OR ALTER PROCEDURE dbo.sp_KiemTraLichSuKhoSauPhieuNhap
    @MAPN VARCHAR(20),
    @KiemTraDoiTra BIT = 1
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @NgayNhap DATETIME;
    SELECT @NgayNhap = NGAYNHAP
    FROM dbo.PHIEU_NHAP
    WHERE MAPN = @MAPN;

    IF @NgayNhap IS NULL
        THROW 51431, N'Không tìm thấy phiếu nhập để kiểm tra lịch sử kho.', 1;

    SELECT CT.MASP,
           CAST(CASE WHEN EXISTS (
               SELECT 1 FROM dbo.fn_BienDongSauNhap(@NgayNhap, @KiemTraDoiTra) M
               WHERE M.MASP = CT.MASP
           ) THEN 1 ELSE 0 END AS BIT) AS HAS_LATER_MOVEMENT
    FROM dbo.CHI_TIET_PHIEU_NHAP CT
    WHERE CT.MAPN = @MAPN
    ORDER BY CT.MASP;
END;
GO


/* =========================================================
   3. SUPPLIER / PROMOTION READ PROCEDURES
   ========================================================= */

CREATE OR ALTER PROCEDURE dbo.sp_KiemTraQuyenQuanLy
AS
BEGIN
    SET NOCOUNT ON;
    SELECT CAST(
        CASE
            WHEN USER_NAME() = N'admin'
              OR IS_ROLEMEMBER(N'rl_QuanLy') = 1
            THEN 1 ELSE 0
        END AS BIT
    ) AS IS_MANAGER;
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


/* =========================================================
   3. EMPLOYEE / SQL LOGIN READ PROCEDURES
   ========================================================= */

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

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhanVien
    @TuKhoa NVARCHAR(200) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    SELECT MANV, TENNV, VAITRO, SDT
    FROM dbo.NHAN_VIEN
    WHERE @TuKhoa IS NULL
       OR MANV LIKE N'%' + @TuKhoa + N'%'
       OR TENNV LIKE N'%' + @TuKhoa + N'%'
    ORDER BY MANV;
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

/* =========================================================
   3. PRODUCT READ / LOOKUP PROCEDURES
   ========================================================= */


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



/* =========================================================
   3. CATALOG READ / CODE PREVIEW PROCEDURES
   ========================================================= */



CREATE OR ALTER PROCEDURE dbo.sp_QuyenXoaMemDanhMuc
AS
BEGIN
    SET NOCOUNT ON;
    SELECT CASE WHEN HAS_PERMS_BY_NAME(
        'dbo.sp_XoaMemDanhMuc', 'OBJECT', 'EXECUTE'
    ) = 1 THEN 1 ELSE 0 END AS CAN_SOFT_DELETE;
END;
GO

/* =========================================================
   4. REPORT READ MODELS - STORED PROCEDURES
   Tập trung truy vấn báo cáo ở SQL Server; giữ nguyên hợp đồng
   cột đang được ReportCenterPage sử dụng.
   ========================================================= */


-- Tách ngày phát sinh phiếu trả khỏi ngày bán. Không gán cho ca bán cũ.
CREATE OR ALTER VIEW dbo.vw_PhieuTraTheoCa
AS
SELECT P.MAPDT, P.MAHD, P.MANV, P.NGAY_DOI_TRA, P.TONG_TIEN_HOAN, X.MACA
FROM dbo.PHIEU_DOI_TRA P
OUTER APPLY (
    SELECT TOP (1) C.MACA
    FROM dbo.LAMCA L
    JOIN dbo.vw_ThongTinCaLamViec C ON C.MACA = L.MACA
    WHERE L.MANV = P.MANV AND P.NGAY_DOI_TRA >= C.StartAt AND P.NGAY_DOI_TRA < C.EndAt
    ORDER BY C.StartAt DESC, C.MACA
) X;
GO

-- Một dòng mỗi chứng từ, kể cả khi hóa đơn được trả nhiều lần.
CREATE OR ALTER VIEW dbo.vw_ChungTuBanTaiQuay
AS
SELECT HD.MAHD AS MA_CT, HD.MAHD, HD.NGAYLAP AS NGAY, HD.MANV, HD.MACA, HD.TRANGTHAI,
       COALESCE(T.SL, 0) AS SL, COALESCE(T.TIEN, 0) AS TIEN_HANG,
       CAST(ROUND(COALESCE(T.TIEN, 0) * COALESCE(KM.TYLEGIAM, 0) / 100.0, 2) AS DECIMAL(28,2)) AS GIAM,
       CAST(0 AS DECIMAL(28,2)) AS HOAN, 1 AS BAN
FROM dbo.HOA_DON HD
LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
OUTER APPLY (
    SELECT SUM(CONVERT(BIGINT, CT.SOLUONG)) AS SL,
           CAST(SUM(CT.SOLUONG * CT.DONGIA) AS DECIMAL(28,2)) AS TIEN
    FROM dbo.CHI_TIET_HOA_DON CT WHERE CT.MAHD = HD.MAHD
) T
UNION ALL
SELECT P.MAPDT, P.MAHD, P.NGAY_DOI_TRA, P.MANV, P.MACA, 1,
       0, 0, 0, P.TONG_TIEN_HOAN, 0
FROM dbo.vw_PhieuTraTheoCa P;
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

    SELECT T.MA_CT, T.NGAY, T.SL, T.TIEN_HANG, T.GIAM,
        CASE WHEN T.TRANGTHAI = 1 THEN T.TIEN_HANG - T.GIAM ELSE 0 END, T.HOAN,
        CASE WHEN T.TRANGTHAI = 1 THEN T.TIEN_HANG - T.GIAM - T.HOAN ELSE 0 END,
        COALESCE(NV.TENNV, T.MANV, N''),
        CASE WHEN C.SOCA IS NULL THEN N'—' ELSE CONCAT(N'Ca ', C.SOCA) END,
        CASE WHEN T.TRANGTHAI = 1 THEN N'Hợp lệ' ELSE N'Đã hủy' END,
        CASE WHEN T.BAN = 1 THEN N'Bán hàng' ELSE CONCAT(N'Đổi trả · ', T.MAHD) END
    FROM dbo.vw_ChungTuBanTaiQuay T
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = T.MANV
    LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = T.MACA
    WHERE T.NGAY >= @TuNgay AND T.NGAY < DATEADD(DAY, 1, @DenNgay)
      AND (@MANV IS NULL OR T.MANV = @MANV)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR T.MA_CT LIKE N'%' + @TuKhoa + N'%'
           OR T.MAHD LIKE N'%' + @TuKhoa + N'%'
           OR NV.TENNV LIKE N'%' + @TuKhoa + N'%'
           OR T.MANV LIKE N'%' + @TuKhoa + N'%'
           OR CONVERT(NVARCHAR(20), T.MACA) LIKE N'%' + @TuKhoa + N'%')
    ORDER BY T.NGAY DESC, T.MA_CT DESC;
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

    SELECT K.KY, SUM(T.BAN), SUM(T.TIEN_HANG), SUM(T.GIAM),
        SUM(T.TIEN_HANG - T.GIAM), SUM(T.HOAN), SUM(T.TIEN_HANG - T.GIAM - T.HOAN)
    FROM dbo.vw_ChungTuBanTaiQuay T
    CROSS APPLY (VALUES (CASE @NhomTheo
        WHEN 'month' THEN DATEFROMPARTS(YEAR(T.NGAY), MONTH(T.NGAY), 1)
        WHEN 'year' THEN DATEFROMPARTS(YEAR(T.NGAY), 1, 1)
        ELSE CAST(T.NGAY AS DATE) END)) K(KY)
    WHERE T.TRANGTHAI = 1 AND T.NGAY >= @TuNgay AND T.NGAY < DATEADD(DAY, 1, @DenNgay)
    GROUP BY K.KY ORDER BY K.KY;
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
            SUM(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0)) AS TIEN_CHI_NHAP
        FROM dbo.PHIEU_NHAP PN
        LEFT JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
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
            PDT.MACA, C.SOCA,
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
        FROM dbo.vw_PhieuTraTheoCa PDT
        LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = PDT.MACA
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        INNER JOIN dbo.CHI_TIET_HOA_DON CTHD
            ON CTHD.MAHD = PDT.MAHD AND CTHD.MASP = CTDT.MASP
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CAST(PDT.NGAY_DOI_TRA AS DATE), PDT.MACA, C.SOCA
    ),
    Refunds AS (
        SELECT CAST(PDT.NGAY_DOI_TRA AS DATE) AS NGAY,
            PDT.MACA, C.SOCA,
            SUM(COALESCE(PDT.TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.vw_PhieuTraTheoCa PDT
        LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = PDT.MACA
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CAST(PDT.NGAY_DOI_TRA AS DATE), PDT.MACA, C.SOCA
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
        FROM dbo.PHIEU_DOI_TRA
        WHERE NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY MAHD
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
        COALESCE(SUM(D.SO_LUONG), 0), COALESCE(SUM(D.TONGTRIGIA), 0)
    FROM dbo.PHIEU_NHAP PN
    LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC
    OUTER APPLY (
        SELECT SUM(COALESCE(CT.SOLUONG, 0)) AS SO_LUONG,
               SUM(CAST(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0) AS DECIMAL(28,2))) AS TONGTRIGIA
        FROM dbo.CHI_TIET_PHIEU_NHAP CT WHERE CT.MAPN = PN.MAPN
    ) D
    WHERE ISNULL(PN.TRANGTHAI, 1) = 1
      AND PN.NGAYNHAP >= @TuNgay
      AND PN.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR NCC.MANCC LIKE N'%' + @TuKhoa + N'%'
           OR NCC.TENNCC LIKE N'%' + @TuKhoa + N'%')
    GROUP BY PN.MANCC, NCC.TENNCC, NCC.SDT
    ORDER BY SUM(D.TONGTRIGIA) DESC, NCC.TENNCC;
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

    SELECT ROW_NUMBER() OVER (ORDER BY SP.TENSP, SP.MASP) AS STT,
        SP.MASP, SP.TENSP,
        SP.DVT, SP.SLTON,
        SP.GIA_TRI_TON,
        SP.GIANHAP, SP.GIABAN,
        COALESCE(SP.BARCODE, N''),
        COALESCE(H.GIU, 0), K.KHA_DUNG,
        CASE WHEN K.KHA_DUNG <= 0 THEN N'Hết hàng'
             WHEN K.KHA_DUNG <= @Nguong THEN N'Sắp hết' ELSE N'Còn hàng' END
    FROM dbo.vw_TinhHinhTonKho SP
    LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = SP.MASP
    CROSS APPLY (VALUES (SP.SLTON - COALESCE(H.GIU, 0))) K(KHA_DUNG)
    WHERE SP.IS_DELETED = 0
      AND (
          @TrangThai = 'all'
          OR (@TrangThai = 'low' AND K.KHA_DUNG > 0 AND K.KHA_DUNG <= @Nguong)
          OR (@TrangThai = 'out' AND K.KHA_DUNG <= 0)
      )
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR SP.MASP LIKE N'%' + @TuKhoa + N'%'
           OR SP.TENSP LIKE N'%' + @TuKhoa + N'%'
           OR SP.BARCODE LIKE N'%' + @TuKhoa + N'%')
    ORDER BY SP.TENSP, SP.MASP;
END;
GO

-- Thực hiện trong cùng giao dịch với quyết định nhập lại của quản lý.
CREATE OR ALTER PROCEDURE dbo.sp_NhapLaiDonOnline @MADH VARCHAR(24)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT = 0
        THROW 54101, N'Phải kiểm nhận trong giao dịch xử lý đơn.', 1;
    IF NOT EXISTS (SELECT 1 FROM dbo.DON_HANG_ONLINE WITH (UPDLOCK, HOLDLOCK)
                   WHERE MADH = @MADH AND TRANGTHAI = 'DA_HUY' AND NGAY_NHAP_LAI IS NULL)
       OR ISNULL((SELECT TOP (1) TRANGTHAI FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
                  WHERE MADH = @MADH ORDER BY MAVD DESC), '') <> 'DA_HOAN_VE'
        THROW 54102, N'Đơn chưa được vận chuyển hoàn về.', 1;

    DECLARE @Expected INT = (SELECT COUNT(*) FROM dbo.CHI_TIET_DON_HANG_ONLINE WHERE MADH = @MADH);
    IF @Expected = 0 THROW 54103, N'Đơn chưa có chi tiết.', 1;

    UPDATE SP
    SET GIANHAP = ROUND((CAST(SP.SLTON AS DECIMAL(18,2)) * SP.GIANHAP
                    + C.SOLUONG * G.GIAVON_XUAT)
                    / (SP.SLTON + C.SOLUONG), 2),
        SLTON = SP.SLTON + C.SOLUONG
    FROM dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)
    INNER JOIN dbo.GIU_HANG_DON_HANG G WITH (UPDLOCK, HOLDLOCK) ON G.MASP = SP.MASP
    INNER JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = G.MADH AND C.MASP = G.MASP
    WHERE G.MADH = @MADH AND G.TRANGTHAI = 'DA_XUAT';
    IF @@ROWCOUNT <> @Expected
        THROW 54104, N'Không đủ dòng đã xuất hoặc hàng đã nhập lại.', 1;

    -- NGAYCAPNHAT của dòng đã xuất là ngày xuất, không ghi đè khi nhập lại.
    UPDATE dbo.DON_HANG_ONLINE SET NGAY_NHAP_LAI = SYSUTCDATETIME()
    WHERE MADH = @MADH AND NGAY_NHAP_LAI IS NULL;
    IF @@ROWCOUNT <> 1 THROW 54105, N'Không thể xác nhận đủ hàng hoàn.', 1;
END;
GO
GRANT EXECUTE ON dbo.sp_NhapLaiDonOnline TO rl_QuanLy;
GO

-- Thời gian online lưu UTC. Chứng từ tại quầy sử dụng giờ Việt Nam.
-- Lấy đúng giá vốn đã chốt lúc xuất, kể cả khi giá nhập thay đổi sau đó.
CREATE OR ALTER VIEW dbo.vw_BienDongKho
AS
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
    N'Phiếu đổi trả',
    CASE WHEN CTDT.HINH_THUC_XU_LY = 1 THEN N'Xuất hàng đổi'
         WHEN CTDT.TINHTRANGHANG = 1 THEN N'Nhập lại hàng trả' ELSE N'Hàng hỏng không nhập lại' END,
    CASE WHEN CTDT.TINHTRANGHANG = 1 THEN CTDT.SOLUONG ELSE 0 END,
    CASE WHEN CTDT.TINHTRANGHANG = 1 THEN CTDT.SOLUONG * CTHD.GIAVON ELSE 0 END,
    CASE WHEN CTDT.HINH_THUC_XU_LY = 1 THEN CTDT.SOLUONG ELSE 0 END,
    CASE WHEN CTDT.HINH_THUC_XU_LY = 1 THEN CTDT.SOLUONG * CTHD.GIAVON ELSE 0 END
FROM dbo.PHIEU_DOI_TRA PDT
INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
INNER JOIN dbo.CHI_TIET_HOA_DON CTHD
    ON CTHD.MAHD = PDT.MAHD AND CTHD.MASP = CTDT.MASP

UNION ALL
SELECT G.MASP, DATEADD(hour, 7, G.NGAYCAPNHAT), G.MADH,
    N'Đơn online', N'Xuất giao hàng', 0, 0,
    C.SOLUONG, C.SOLUONG * G.GIAVON_XUAT
FROM dbo.GIU_HANG_DON_HANG G
JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = G.MADH AND C.MASP = G.MASP
WHERE G.TRANGTHAI = 'DA_XUAT'

UNION ALL
SELECT G.MASP, DATEADD(hour, 7, D.NGAY_NHAP_LAI), G.MADH,
    N'Hoàn online', N'Nhập lại hàng hoàn', C.SOLUONG,
    C.SOLUONG * G.GIAVON_XUAT, 0, 0
FROM dbo.GIU_HANG_DON_HANG G
JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = G.MADH AND C.MASP = G.MASP
JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
WHERE G.TRANGTHAI = 'DA_XUAT' AND D.NGAY_NHAP_LAI IS NOT NULL;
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
    MovementSummary AS (
        SELECT M.MASP,
            SUM(CASE WHEN M.NGAY >= B.START_DATE THEN M.SL_NHAP - M.SL_XUAT ELSE 0 END) AS BIEN_DONG,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.SL_NHAP ELSE 0 END) AS SL_NHAP,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.GT_NHAP ELSE 0 END) AS GT_NHAP,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.SL_XUAT ELSE 0 END) AS SL_XUAT,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.GT_XUAT ELSE 0 END) AS GT_XUAT
        FROM dbo.vw_BienDongKho M
        CROSS JOIN Bounds B
        GROUP BY M.MASP
    )
    SELECT SP.MASP, COALESCE(SP.TENSP, N''), COALESCE(SP.DVT, N''),
        O.TON_DAU,
        O.TON_DAU * COALESCE(SP.GIANHAP, 0),
        COALESCE(M.SL_NHAP, 0), COALESCE(M.GT_NHAP, 0),
        COALESCE(M.SL_XUAT, 0), COALESCE(M.GT_XUAT, 0),
        O.TON_DAU + COALESCE(M.SL_NHAP, 0) - COALESCE(M.SL_XUAT, 0),
        (O.TON_DAU + COALESCE(M.SL_NHAP, 0) - COALESCE(M.SL_XUAT, 0))
            * COALESCE(SP.GIANHAP, 0)
    FROM dbo.SAN_PHAM SP
    LEFT JOIN MovementSummary M ON M.MASP = SP.MASP
    -- Lùi từ số dư hiện tại để giữ cả tồn khởi tạo không có phiếu nhập.
    CROSS APPLY (VALUES (SP.SLTON - COALESCE(M.BIEN_DONG, 0))) O(TON_DAU)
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
    Opening AS (
        SELECT SP.MASP,
            SP.SLTON - COALESCE(SUM(CASE WHEN M.NGAY >= B.START_DATE
                THEN M.SL_NHAP - M.SL_XUAT ELSE 0 END), 0) AS TON_DAU
        FROM dbo.SAN_PHAM SP
        CROSS JOIN Bounds B
        LEFT JOIN dbo.vw_BienDongKho M ON M.MASP = SP.MASP
        GROUP BY SP.MASP, SP.SLTON
    ),
    PeriodMovements AS (
        SELECT M.*
        FROM dbo.vw_BienDongKho M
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
            OR EXISTS (SELECT 1 FROM dbo.vw_BienDongKho M WHERE M.MASP = SP.MASP)
        )
          AND (O.TON_DAU <> 0 OR EXISTS (SELECT 1 FROM PeriodMovements PM WHERE PM.MASP = SP.MASP))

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
    @DenNgay DATE,
    @CuoiCa BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54018, N'Khoảng ngày báo cáo ca làm việc không hợp lệ.', 1;

    ;WITH Shifts AS (
        SELECT MACA, NGAYLAM, SOCA, TGMO, TGDONG, TMDAUCA, TMCUOICA
        FROM dbo.vw_ThongTinCaLamViec
        WHERE (@CuoiCa = 0 AND NGAYLAM BETWEEN @TuNgay AND @DenNgay)
           OR (@CuoiCa = 1 AND TMCUOICA IS NOT NULL AND EndAt >= @TuNgay
               AND EndAt < DATEADD(DAY, 1, @DenNgay))
    ),
    Totals AS (
        SELECT T.MACA, SUM(T.BAN) AS SO_HD, SUM(T.SL) AS SL_BAN,
               SUM(T.TIEN_HANG - T.GIAM) AS DOANH_SO,
               SUM(1 - T.BAN) AS SO_PHIEU_TRA, SUM(T.HOAN) AS TIEN_HOAN
        FROM dbo.vw_ChungTuBanTaiQuay T
        JOIN Shifts C ON C.MACA = T.MACA
        WHERE T.TRANGTHAI = 1
        GROUP BY T.MACA
    ),
    Employees AS (
        SELECT MACA, COUNT(*) AS LUOT_NHAN_VIEN
        FROM dbo.LAMCA GROUP BY MACA
    )
    SELECT C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG,
        COALESCE(E.LUOT_NHAN_VIEN, 0), COALESCE(S.SO_HD, 0),
        COALESCE(S.SL_BAN, 0), COALESCE(S.DOANH_SO, 0),
        COALESCE(S.SO_PHIEU_TRA, 0), COALESCE(S.TIEN_HOAN, 0),
        COALESCE(C.TMDAUCA, 0), C.TMCUOICA,
        CASE WHEN C.TMCUOICA IS NULL THEN N'Chưa chốt' ELSE N'Đã chốt' END
    FROM Shifts C
    LEFT JOIN Totals S ON S.MACA = C.MACA
    LEFT JOIN Employees E ON E.MACA = C.MACA
    ORDER BY C.NGAYLAM DESC, C.SOCA, C.MACA;
END;
GO

-- Mốc giao của vận đơn gần nhất, lưu UTC. Không nhân bản đơn khi có nhiều vận đơn/giao dịch.
CREATE OR ALTER VIEW dbo.vw_DonGiaoBaoCao
AS
SELECT D.MADH, D.MAKM, V.NGAY_GIAO_THANH_CONG AS GIAO_UTC, D.PHI_VAN_CHUYEN,
       D.TRANGTHAI_THANH_TOAN
FROM dbo.DON_HANG_ONLINE D
CROSS APPLY (
    SELECT TOP (1) TRANGTHAI, NGAY_GIAO_THANH_CONG
    FROM dbo.VAN_DON WHERE MADH = D.MADH ORDER BY NGAYTAO DESC, MAVD DESC
) V
WHERE D.TRANGTHAI IN ('DA_GIAO', 'DA_HOAN_TAT')
  AND V.TRANGTHAI = 'GIAO_THANH_CONG' AND V.NGAY_GIAO_THANH_CONG IS NOT NULL;
GO

CREATE OR ALTER FUNCTION dbo.fn_DonGiaoTrongKy(@TuNgay DATE, @DenNgay DATE)
RETURNS TABLE
AS RETURN (
    SELECT D.MADH, D.MAKM, DATEADD(HOUR, 7, D.GIAO_UTC) AS NGAY_GIAO,
           T.TIEN_HANG, T.TIEN_GIAM, D.PHI_VAN_CHUYEN,
           CASE WHEN D.TRANGTHAI_THANH_TOAN = 'COD_CHO_THU' THEN T.TONG_THANH_TOAN ELSE 0 END AS COD_CHO,
           CASE WHEN D.TRANGTHAI_THANH_TOAN = 'COD_DA_THU' THEN T.TONG_THANH_TOAN ELSE 0 END AS COD_THU
    FROM dbo.vw_DonGiaoBaoCao D
    JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
    WHERE D.GIAO_UTC >= DATEADD(HOUR, -7, CAST(@TuNgay AS DATETIME2))
      AND D.GIAO_UTC < DATEADD(HOUR, 17, CAST(@DenNgay AS DATETIME2))
);
GO

-- Một dòng mỗi mặt hàng cần bổ sung. Dùng các ngày trọn vẹn trước hôm nay.
CREATE OR ALTER PROCEDURE dbo.sp_DeXuatNhapHang
    @NgayChot DATE, @SoNgay INT, @NgayDuTru INT, @DuPhong INT, @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @NgayChot IS NULL OR @SoNgay NOT BETWEEN 1 AND 365 OR @NgayDuTru NOT BETWEEN 1 AND 365
       OR @DuPhong NOT BETWEEN 0 AND 100000
        THROW 54026, N'Tham số dự trữ không hợp lệ.', 1;
    DECLARE @TuNgay DATE = DATEADD(DAY, 1 - @SoNgay, @NgayChot);

    ;WITH BienDong AS (
        SELECT C.MASP, CONVERT(BIGINT,C.SOLUONG) AS SL
        FROM dbo.HOA_DON H JOIN dbo.CHI_TIET_HOA_DON C ON H.MAHD = C.MAHD
        WHERE H.TRANGTHAI = 1 AND H.NGAYLAP >= @TuNgay AND H.NGAYLAP < DATEADD(DAY,1,@NgayChot)
        UNION ALL
        SELECT C.MASP, -CONVERT(BIGINT,C.SOLUONG)
        FROM dbo.PHIEU_DOI_TRA P JOIN dbo.CHI_TIET_DOI_TRA C ON P.MAPDT = C.MAPDT
        WHERE C.HINH_THUC_XU_LY = 0 AND P.NGAY_DOI_TRA >= @TuNgay AND P.NGAY_DOI_TRA < DATEADD(DAY,1,@NgayChot)
        UNION ALL
        SELECT C.MASP, C.SOLUONG
        FROM dbo.vw_DonGiaoBaoCao D JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = D.MADH
        WHERE D.GIAO_UTC >= DATEADD(HOUR,-7,CAST(@TuNgay AS DATETIME2))
          AND D.GIAO_UTC < DATEADD(HOUR,17,CAST(@NgayChot AS DATETIME2))
    ), Ban AS (
        SELECT MASP, SUM(SL) AS SL FROM BienDong GROUP BY MASP
    )
    SELECT S.MASP, S.TENSP, S.DVT, N.SL, CAST(N.SL * S.GIANHAP AS DECIMAL(28,2)),
           S.SLTON, COALESCE(H.GIU,0), K.KHA_DUNG, COALESCE(B.SL,0), M.MUC_TIEU, S.GIANHAP,
           CASE WHEN K.KHA_DUNG <= 0 THEN N'Hết khả dụng'
                WHEN COALESCE(B.SL,0) <= 0 THEN N'Dưới mức dự phòng' ELSE N'Thiếu theo sức bán' END
    FROM dbo.SAN_PHAM S
    LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = S.MASP
    LEFT JOIN Ban B ON B.MASP = S.MASP
    CROSS APPLY (VALUES (S.SLTON - COALESCE(H.GIU,0))) K(KHA_DUNG)
    CROSS APPLY (VALUES (@DuPhong + CASE WHEN B.SL > 0
        THEN (B.SL * @NgayDuTru + @SoNgay - 1) / @SoNgay ELSE 0 END)) M(MUC_TIEU)
    CROSS APPLY (VALUES (M.MUC_TIEU - K.KHA_DUNG)) N(SL)
    WHERE S.IS_DELETED = 0 AND N.SL > 0 AND (@TuKhoa IS NULL OR CHARINDEX(@TuKhoa,S.MASP)>0
        OR CHARINDEX(@TuKhoa,S.TENSP)>0 OR CHARINDEX(@TuKhoa,S.BARCODE)>0)
    ORDER BY CASE WHEN K.KHA_DUNG <= 0 THEN 0 ELSE 1 END, N.SL DESC, S.MASP;
END;
GO

-- Một dòng mỗi đơn để không nhân doanh số theo số mặt hàng hoặc theo số vận đơn.
CREATE OR ALTER VIEW dbo.vw_GiaVonDonHangOnline
AS
SELECT C.MADH, SUM(C.SOLUONG * G.GIAVON_XUAT) AS VON, COUNT(*) - COUNT(G.GIAVON_XUAT) AS THIEU
FROM dbo.CHI_TIET_DON_HANG_ONLINE C
LEFT JOIN dbo.GIU_HANG_DON_HANG G ON G.MADH=C.MADH AND G.MASP=C.MASP AND G.TRANGTHAI='DA_XUAT'
GROUP BY C.MADH;
GO

-- Ghi nhận tiền hoàn và điều chỉnh giá vốn đúng kỳ của phiếu. Tách tổn thất hàng hỏng.
CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoLoiNhuanThucTe
    @TuNgay DATE, @DenNgay DATE, @NhomTheo VARCHAR(10) = 'day'
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay OR @NhomTheo NOT IN ('day','month','year')
        THROW 54027, N'Kỳ báo cáo lợi nhuận không hợp lệ.', 1;
    ;WITH ChungTu AS (
        SELECT T.NGAY, N'Tại quầy' AS KENH, T.TIEN_HANG, T.GIAM, T.HOAN,
               CASE WHEN T.BAN = 1 THEN V.GIA_VON ELSE R.DIEU_CHINH END AS VON,
               COALESCE(R.HONG,0) AS HONG, 0 AS THIEU
        FROM dbo.vw_ChungTuBanTaiQuay T
        OUTER APPLY (
            SELECT SUM(C.GIAVON * C.SOLUONG) AS GIA_VON
            FROM dbo.CHI_TIET_HOA_DON C WHERE C.MAHD = T.MAHD AND T.BAN = 1
        ) V
        OUTER APPLY (
            SELECT SUM(CASE WHEN R.HINH_THUC_XU_LY = 0 THEN -C.GIAVON * R.SOLUONG ELSE 0 END) AS DIEU_CHINH,
                   SUM(CASE WHEN R.TINHTRANGHANG = 0 THEN C.GIAVON * R.SOLUONG ELSE 0 END) AS HONG
            FROM dbo.CHI_TIET_DOI_TRA R JOIN dbo.CHI_TIET_HOA_DON C ON C.MAHD=T.MAHD AND C.MASP=R.MASP
            WHERE T.BAN = 0 AND R.MAPDT = T.MA_CT
        ) R
        WHERE T.TRANGTHAI=1 AND T.NGAY >= @TuNgay AND T.NGAY < DATEADD(DAY,1,@DenNgay)
        UNION ALL
        SELECT D.NGAY_GIAO, N'Shop', D.TIEN_HANG, D.TIEN_GIAM, 0, X.VON, 0, X.THIEU
        FROM dbo.fn_DonGiaoTrongKy(@TuNgay,@DenNgay) D
        LEFT JOIN dbo.vw_GiaVonDonHangOnline X ON X.MADH=D.MADH
    ), Tong AS (
        SELECT K.KY, T.KENH, SUM(T.TIEN_HANG) AS GOC, SUM(T.GIAM) AS GIAM, SUM(T.HOAN) AS HOAN,
               CAST(SUM(T.TIEN_HANG-T.GIAM-T.HOAN) AS DECIMAL(28,2)) AS THUAN,
               CASE WHEN SUM(T.THIEU)=0 THEN CAST(SUM(COALESCE(T.VON,0)) AS DECIMAL(28,2)) END AS VON,
               CAST(SUM(T.HONG) AS DECIMAL(28,2)) AS HONG, SUM(T.THIEU) AS THIEU
        FROM ChungTu T
        CROSS APPLY (VALUES (CASE @NhomTheo
            WHEN 'month' THEN DATEFROMPARTS(YEAR(T.NGAY),MONTH(T.NGAY),1)
            WHEN 'year' THEN DATEFROMPARTS(YEAR(T.NGAY),1,1)
            ELSE CAST(T.NGAY AS DATE) END)) K(KY)
        GROUP BY K.KY,T.KENH
    )
    SELECT KY, KENH, GOC, GIAM, HOAN, THUAN, VON, HONG, L.LAI,
           CASE WHEN THUAN>0 THEN CAST(L.LAI*100.0/THUAN AS DECIMAL(28,2)) END, THIEU
    FROM Tong CROSS APPLY (VALUES (THUAN - VON - HONG)) L(LAI)
    ORDER BY KY, KENH;
END;
GO

-- Theo dõi các đơn đặt trong kỳ đến trạng thái hiện tại. Mỗi đơn chỉ tính một lần.
CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoHieuQuaVoucher
    @TuNgay DATE, @DenNgay DATE, @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54028, N'Kỳ phân tích voucher không hợp lệ.', 1;
    ;WITH Don AS (
        SELECT D.MAKM, COUNT_BIG(*) AS DAT, COUNT_BIG(G.MADH) AS GIAO,
               COUNT_BIG(CASE WHEN D.TRANGTHAI='DA_HUY' THEN 1 END) AS HUY,
               SUM(CASE WHEN G.MADH IS NOT NULL THEN T.TIEN_HANG ELSE 0 END) AS GOC,
               SUM(CASE WHEN G.MADH IS NOT NULL THEN T.TIEN_GIAM ELSE 0 END) AS GIAM,
               CAST(SUM(CASE WHEN G.MADH IS NOT NULL THEN T.TIEN_HANG-T.TIEN_GIAM ELSE 0 END) AS DECIMAL(28,2)) AS THUAN,
               CAST(SUM(COALESCE(X.VON,0)) AS DECIMAL(28,2)) AS VON,
               SUM(COALESCE(X.THIEU,0)) AS THIEU,
               SUM(CASE WHEN G.MADH IS NOT NULL THEN D.GIAM_VAN_CHUYEN ELSE 0 END) AS GIAM_VC
        FROM dbo.DON_HANG_ONLINE D
        JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH=D.MADH
        LEFT JOIN dbo.vw_DonGiaoBaoCao G ON G.MADH=D.MADH
        LEFT JOIN dbo.vw_GiaVonDonHangOnline X ON X.MADH=G.MADH AND G.MAKM IS NOT NULL
        WHERE D.NGAYDAT >= DATEADD(HOUR,-7,CAST(@TuNgay AS DATETIME2))
          AND D.NGAYDAT < DATEADD(HOUR,17,CAST(@DenNgay AS DATETIME2))
        GROUP BY D.MAKM
    ), SoSanh AS (
        SELECT MAX(CASE WHEN MAKM IS NULL THEN THUAN / NULLIF(GIAO,0) END) AS TB FROM Don
    )
    SELECT K.MAKM, K.TENKM, CASE WHEN K.PHAM_VI='shipping' THEN N'Phí giao' WHEN K.DU_BO=1 THEN N'Đủ bộ' WHEN K.PHAM_VI='items' THEN N'Mặt hàng' ELSE N'Toàn đơn' END, COALESCE(D.DAT,0), COALESCE(D.GIAO,0), COALESCE(D.HUY,0),
           CAST(D.GIAO*100.0/NULLIF(D.DAT,0) AS DECIMAL(6,2)), COALESCE(D.GOC,0),
           COALESCE(D.GIAM,0), COALESCE(D.THUAN,0), CAST(A.TB AS DECIMAL(28,2)),
           CAST(A.TB-S.TB AS DECIMAL(28,2)), CAST(D.GIAM*100.0/NULLIF(D.GOC,0) AS DECIMAL(6,2)),
           A.VON, L.LAI, CAST(L.LAI*100.0/NULLIF(D.THUAN,0) AS DECIMAL(28,2)), COALESCE(D.THIEU,0), COALESCE(D.GIAM_VC,0)
    FROM dbo.CHUONG_TRINH_KM K
    LEFT JOIN Don D ON D.MAKM=K.MAKM
    CROSS JOIN SoSanh S
    CROSS APPLY (VALUES (D.THUAN / NULLIF(D.GIAO,0),
        CASE WHEN COALESCE(D.THIEU,0)=0 THEN COALESCE(D.VON,0) END)) A(TB,VON)
    CROSS APPLY (VALUES (COALESCE(D.THUAN,0) - A.VON)) L(LAI)
    WHERE K.PHAM_VI<>'pos' AND (D.DAT>0 OR (K.NGAYBD<DATEADD(DAY,1,@DenNgay) AND K.NGAYKT>=@TuNgay))
      AND (@TuKhoa IS NULL OR CHARINDEX(@TuKhoa,K.MAKM)>0 OR CHARINDEX(@TuKhoa,K.TENKM)>0)
    ORDER BY COALESCE(D.THUAN,0) DESC, K.MAKM;
END;
GO
GRANT EXECUTE ON dbo.sp_BaoCaoLoiNhuanThucTe TO rl_QuanLy, rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoHieuQuaVoucher TO rl_QuanLy, rl_KeToan;
GRANT EXECUTE ON dbo.sp_DeXuatNhapHang TO rl_QuanLy, rl_KeToan;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoBanTheoKenh
    @TuNgay DATE, @DenNgay DATE, @NhomTheo VARCHAR(10) = 'day'
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay OR @NhomTheo NOT IN ('day', 'month', 'year')
        THROW 54021, N'Kỳ báo cáo theo kênh không hợp lệ.', 1;

    ;WITH Sales AS (
        SELECT T.NGAY, N'Tại quầy' AS KENH, T.BAN, T.TIEN_HANG, T.GIAM, T.HOAN,
               0 AS PHI, 0 AS COD_CHO, 0 AS COD_THU
        FROM dbo.vw_ChungTuBanTaiQuay T
        WHERE T.TRANGTHAI = 1 AND T.NGAY >= @TuNgay AND T.NGAY < DATEADD(DAY, 1, @DenNgay)
        UNION ALL
        SELECT NGAY_GIAO, N'Shop', 1, TIEN_HANG, TIEN_GIAM, 0, PHI_VAN_CHUYEN, COD_CHO, COD_THU
        FROM dbo.fn_DonGiaoTrongKy(@TuNgay, @DenNgay)
    )
    SELECT K.KY, S.KENH, SUM(S.BAN), SUM(S.TIEN_HANG), SUM(S.GIAM), SUM(S.TIEN_HANG - S.GIAM),
           SUM(S.HOAN), SUM(S.TIEN_HANG - S.GIAM - S.HOAN), SUM(S.PHI), SUM(S.COD_CHO), SUM(S.COD_THU)
    FROM Sales S
    CROSS APPLY (VALUES (CASE @NhomTheo
        WHEN 'month' THEN DATEFROMPARTS(YEAR(S.NGAY), MONTH(S.NGAY), 1)
        WHEN 'year' THEN DATEFROMPARTS(YEAR(S.NGAY), 1, 1)
        ELSE CAST(S.NGAY AS DATE) END)) K(KY)
    GROUP BY K.KY, S.KENH ORDER BY K.KY, S.KENH;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDonDaGiao
    @TuNgay DATE, @DenNgay DATE, @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54022, N'Kỳ báo cáo đơn đã giao không hợp lệ.', 1;

    SELECT D.MADH, D.NGAY_GIAO, L.SL, D.TIEN_HANG, D.TIEN_GIAM, D.TIEN_HANG - D.TIEN_GIAM,
           D.PHI_VAN_CHUYEN, D.COD_CHO, D.COD_THU, D.MAKM
    FROM dbo.fn_DonGiaoTrongKy(@TuNgay, @DenNgay) D
    CROSS APPLY (
        SELECT SUM(CONVERT(BIGINT, CT.SOLUONG)) AS SL
        FROM dbo.CHI_TIET_DON_HANG_ONLINE CT WHERE CT.MADH = D.MADH
    ) L
    WHERE @TuKhoa IS NULL OR D.MADH LIKE N'%' + @TuKhoa + N'%' OR D.MAKM LIKE N'%' + @TuKhoa + N'%'
    ORDER BY D.NGAY_GIAO DESC, D.MADH;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoHangBanChay
    @TuNgay DATE, @DenNgay DATE, @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54023, N'Kỳ báo cáo hàng bán chạy không hợp lệ.', 1;

    ;WITH Lines AS (
        SELECT CT.MASP, CONVERT(BIGINT, CT.SOLUONG) AS QUAY, 0 AS SHOP,
               CT.SOLUONG * CT.DONGIA AS TIEN_QUAY, 0 AS TIEN_SHOP
        FROM dbo.HOA_DON H
        JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = H.MAHD
        WHERE H.TRANGTHAI = 1 AND H.NGAYLAP >= @TuNgay AND H.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        UNION ALL
        SELECT CT.MASP, 0, CONVERT(BIGINT, CT.SOLUONG), 0, CT.SOLUONG * CT.DONGIA
        FROM dbo.vw_DonGiaoBaoCao D
        JOIN dbo.CHI_TIET_DON_HANG_ONLINE CT ON CT.MADH = D.MADH
        WHERE D.GIAO_UTC >= DATEADD(HOUR, -7, CAST(@TuNgay AS DATETIME2))
          AND D.GIAO_UTC < DATEADD(HOUR, 17, CAST(@DenNgay AS DATETIME2))
    )
    SELECT S.MASP, S.TENSP, S.DVT, SUM(L.QUAY), SUM(L.SHOP), SUM(L.QUAY + L.SHOP),
           SUM(L.TIEN_QUAY), SUM(L.TIEN_SHOP), SUM(L.TIEN_QUAY + L.TIEN_SHOP)
    FROM Lines L JOIN dbo.SAN_PHAM S ON S.MASP = L.MASP
    WHERE @TuKhoa IS NULL OR S.MASP LIKE N'%' + @TuKhoa + N'%' OR S.TENSP LIKE N'%' + @TuKhoa + N'%'
       OR S.BARCODE LIKE N'%' + @TuKhoa + N'%'
    GROUP BY S.MASP, S.TENSP, S.DVT
    ORDER BY SUM(L.QUAY + L.SHOP) DESC, SUM(L.TIEN_QUAY + L.TIEN_SHOP) DESC, S.MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDonHuyOnline
    @TuNgay DATE, @DenNgay DATE, @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54024, N'Kỳ báo cáo đơn hủy không hợp lệ.', 1;

    SELECT D.MADH, DATEADD(HOUR, 7, H.HUY_UTC), T.TONG_THANH_TOAN,
        CASE WHEN D.NGAY_NHAP_LAI IS NOT NULL THEN N'Đã nhập lại'
             WHEN EXISTS (SELECT 1 FROM dbo.VAN_DON V WHERE V.MADH = D.MADH AND V.TRANGTHAI = 'DA_HOAN_VE')
             THEN N'Chờ kiểm nhận' ELSE N'—' END,
        DATEADD(HOUR, 7, D.NGAY_NHAP_LAI),
        CASE WHEN D.TRANGTHAI_THANH_TOAN = 'CHO_HOAN_TIEN' THEN T.TONG_THANH_TOAN ELSE 0 END,
        CASE WHEN D.TRANGTHAI_THANH_TOAN = 'DA_HOAN_TIEN' THEN T.TONG_THANH_TOAN ELSE 0 END
    FROM dbo.DON_HANG_ONLINE D
    JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
    CROSS APPLY (
        SELECT MIN(NGAYCAPNHAT) AS HUY_UTC FROM dbo.LICH_SU_DON_HANG
        WHERE MADH = D.MADH AND TRANGTHAI_MOI = 'DA_HUY'
    ) H
    WHERE D.TRANGTHAI = 'DA_HUY'
      AND H.HUY_UTC >= DATEADD(HOUR, -7, CAST(@TuNgay AS DATETIME2))
      AND H.HUY_UTC < DATEADD(HOUR, 17, CAST(@DenNgay AS DATETIME2))
      AND (@TuKhoa IS NULL OR D.MADH LIKE N'%' + @TuKhoa + N'%')
    ORDER BY H.HUY_UTC DESC, D.MADH;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoTraHangOnline
    @TuNgay DATE, @DenNgay DATE, @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54025, N'Kỳ báo cáo trả hàng không hợp lệ.', 1;

    SELECT Y.MAYC, Y.MADH, DATEADD(HOUR, 7, Y.NGAY_YEU_CAU),
           CASE Y.KENH WHEN 'CHAT' THEN N'Chat' WHEN 'DIEN_THOAI' THEN N'Điện thoại' ELSE N'Trực tiếp' END,
           COUNT(*), SUM(CONVERT(BIGINT, CT.SOLUONG)),
           CASE Y.TRANGTHAI WHEN 'CHO_DUYET' THEN N'Chờ duyệt' WHEN 'TU_CHOI' THEN N'Từ chối' ELSE N'Chờ nhận hàng' END,
           DATEADD(HOUR, 7, Y.NGAY_DUYET)
    FROM dbo.YEU_CAU_TRA_HANG_ONLINE Y
    JOIN dbo.CHI_TIET_TRA_HANG_ONLINE CT ON CT.MAYC = Y.MAYC
    WHERE Y.NGAY_YEU_CAU >= DATEADD(HOUR, -7, CAST(@TuNgay AS DATETIME2))
      AND Y.NGAY_YEU_CAU < DATEADD(HOUR, 17, CAST(@DenNgay AS DATETIME2))
      AND (@TuKhoa IS NULL OR Y.MADH LIKE N'%' + @TuKhoa + N'%'
           OR CONVERT(NVARCHAR(20), Y.MAYC) = @TuKhoa)
    GROUP BY Y.MAYC, Y.MADH, Y.NGAY_YEU_CAU, Y.KENH, Y.TRANGTHAI, Y.NGAY_DUYET
    ORDER BY Y.NGAY_YEU_CAU DESC, Y.MAYC DESC;
END;
GO

/* =========================================================
   4. PERMISSIONS - VIEW / PROCEDURE
   ========================================================= */

GRANT SELECT ON dbo.vw_ThongTinCaLamViec TO rl_QuanLy;
GRANT SELECT ON dbo.vw_ThongTinCaLamViec TO rl_ThuNgan, rl_NhanVienKho, rl_KeToan;

GRANT EXECUTE ON dbo.sp_KiemTraQuyenQuanLyDoiTra TO rl_QuanLy;

GRANT SELECT ON dbo.vw_ThongTinSanPham TO rl_QuanLy;
GRANT SELECT ON dbo.vw_ThongTinSanPham TO rl_ThuNgan;
GRANT SELECT ON dbo.vw_ThongTinSanPham TO rl_NhanVienKho;
GRANT SELECT ON dbo.vw_ThongTinSanPham TO rl_KeToan;

GRANT SELECT ON dbo.vw_DanhSachHoaDon TO rl_QuanLy;
GRANT SELECT ON dbo.vw_DanhSachHoaDon TO rl_ThuNgan;
GRANT SELECT ON dbo.vw_DanhSachHoaDon TO rl_KeToan;
GRANT SELECT ON dbo.vw_ChiTietHoaDon TO rl_QuanLy;
GRANT SELECT ON dbo.vw_ChiTietHoaDon TO rl_ThuNgan;
GRANT SELECT ON dbo.vw_ChiTietHoaDon TO rl_KeToan;

GRANT SELECT ON dbo.vw_DanhSachPhieuNhap TO rl_QuanLy;
GRANT SELECT ON dbo.vw_DanhSachPhieuNhap TO rl_NhanVienKho;
GRANT SELECT ON dbo.vw_DanhSachPhieuNhap TO rl_KeToan;
GRANT SELECT ON dbo.vw_ChiTietPhieuNhap TO rl_QuanLy;
GRANT SELECT ON dbo.vw_ChiTietPhieuNhap TO rl_NhanVienKho;
GRANT SELECT ON dbo.vw_ChiTietPhieuNhap TO rl_KeToan;

GRANT SELECT ON dbo.vw_TinhHinhTonKho TO rl_QuanLy;
GRANT SELECT ON dbo.vw_TinhHinhTonKho TO rl_NhanVienKho;
GRANT SELECT ON dbo.vw_TinhHinhTonKho TO rl_KeToan;

GRANT SELECT ON dbo.vw_ChiTietDoiTra TO rl_QuanLy;
GRANT SELECT ON dbo.vw_ChiTietDoiTra TO rl_KeToan;

GRANT EXECUTE ON dbo.sp_TaoHoaDon TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_TaoHoaDon TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DangKyCa TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DangKyCa TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DangKyCa TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DangKyCa TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ChotCa TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_TaoCa TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_XoaCa TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_HuyHoaDon TO rl_QuanLy;

GRANT EXECUTE ON dbo.sp_KiemTraLichSuKhoSauPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_KiemTraLichSuKhoSauPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_KiemTraLichSuKhoSauPhieuNhap TO rl_KeToan;

GRANT EXECUTE ON dbo.sp_TaoPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_TaoPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_HuyPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_SuaThongTinPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_SuaThongTinPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_SuaChiTietPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_SuaChiTietPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongKeDoanhThu TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongKeDoanhThu TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoBanTheoKenh TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoBanTheoKenh TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoDonDaGiao TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoDonDaGiao TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoHangBanChay TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoHangBanChay TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoDonHuyOnline TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoDonHuyOnline TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_BaoCaoTraHangOnline TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_BaoCaoTraHangOnline TO rl_KeToan;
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

GRANT EXECUTE ON dbo.sp_DanhSachNhanVien TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhanVien TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachNhanVien TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachNhanVien TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_KeToan;

GRANT EXECUTE ON dbo.sp_LuuSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LuuSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_XoaMemSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LuuNhaCungCap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DoiTrangThaiNhaCungCap TO rl_QuanLy;

GRANT SELECT ON dbo.vw_DanhSachKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_KiemTraQuyenQuanLy TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCap TO rl_KeToan;

GRANT EXECUTE ON dbo.sp_TaoKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DoiTenKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_XoaMemKhuyenMai TO rl_QuanLy;

GRANT EXECUTE ON dbo.sp_QuyenXoaMemDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_QuyenXoaMemDanhMuc TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_QuyenXoaMemDanhMuc TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_QuyenXoaMemDanhMuc TO rl_KeToan;

GRANT EXECUTE ON dbo.sp_ThemDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThemDanhMuc TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_SuaDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_SuaDanhMuc TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_XoaMemDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_TaoPhieuDoiTra TO rl_QuanLy;
GO

CREATE OR ALTER PROCEDURE dbo.sp_HuyDonHangOnline_KhachHang
    @MADH VARCHAR(24),
    @MAKH VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @CurrentStatus VARCHAR(30);
    DECLARE @CurrentPaymentStatus VARCHAR(30);
    DECLARE @LockResult INT;

    BEGIN TRY
        BEGIN TRANSACTION;

        EXEC @LockResult = sys.sp_getapplock
            @Resource = N'BookHubOnline:StockReservation',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 10000;

        IF @LockResult < 0
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT CAST('BUSY' AS VARCHAR(24)) AS RESULT,
                   CAST(NULL AS VARCHAR(30)) AS PREVIOUS_STATUS;
            RETURN;
        END;

        SELECT
            @CurrentStatus = D.TRANGTHAI,
            @CurrentPaymentStatus = D.TRANGTHAI_THANH_TOAN
        FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
        WHERE D.MADH = @MADH
          AND D.MAKH = @MAKH;

        IF @CurrentStatus IS NULL
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT CAST('NOT_FOUND' AS VARCHAR(24)) AS RESULT,
                   CAST(NULL AS VARCHAR(30)) AS PREVIOUS_STATUS;
            RETURN;
        END;

        IF @CurrentStatus NOT IN ('CHO_XAC_NHAN', 'DA_XAC_NHAN')
           OR @CurrentPaymentStatus <> 'COD_CHO_THU'
           OR NOT EXISTS (
                SELECT 1
                FROM dbo.GIAO_DICH_THANH_TOAN GD WITH (UPDLOCK, HOLDLOCK)
                WHERE GD.MADH = @MADH
                  AND GD.PHUONG_THUC = 'COD'
                  AND GD.TRANGTHAI = 'CHO_THANH_TOAN'
           )
           OR EXISTS (
                SELECT 1
                FROM dbo.VAN_DON VD WITH (UPDLOCK, HOLDLOCK)
                WHERE VD.MADH = @MADH
           )
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT CAST('NOT_CANCELLABLE' AS VARCHAR(24)) AS RESULT,
                   @CurrentStatus AS PREVIOUS_STATUS;
            RETURN;
        END;

        UPDATE dbo.DON_HANG_ONLINE
        SET TRANGTHAI = 'DA_HUY',
            TRANGTHAI_THANH_TOAN = 'THAT_BAI',
            NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MADH = @MADH
          AND MAKH = @MAKH
          AND TRANGTHAI IN ('CHO_XAC_NHAN', 'DA_XAC_NHAN')
          AND TRANGTHAI_THANH_TOAN = 'COD_CHO_THU';

        IF @@ROWCOUNT <> 1
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT CAST('NOT_CANCELLABLE' AS VARCHAR(24)) AS RESULT,
                   @CurrentStatus AS PREVIOUS_STATUS;
            RETURN;
        END;

        UPDATE dbo.GIAO_DICH_THANH_TOAN
        SET TRANGTHAI = 'THAT_BAI',
            NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MADH = @MADH
          AND PHUONG_THUC = 'COD'
          AND TRANGTHAI = 'CHO_THANH_TOAN';

        UPDATE dbo.GIU_HANG_DON_HANG
        SET TRANGTHAI = 'DA_GIAI_PHONG',
            NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MADH = @MADH
          AND TRANGTHAI = 'DANG_GIU';

        INSERT INTO dbo.LICH_SU_DON_HANG
            (MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT,
             NGUOI_CAP_NHAT, GHICHU)
        VALUES
            (@MADH, @CurrentStatus, 'DA_HUY', 'KHACH_HANG',
             @MAKH, N'Khách hàng tự hủy đơn COD trước khi kho bắt đầu chuẩn bị.');

        COMMIT TRANSACTION;

        SELECT CAST('CANCELLED' AS VARCHAR(24)) AS RESULT,
               @CurrentStatus AS PREVIOUS_STATUS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

GRANT EXECUTE ON OBJECT::dbo.sp_HuyDonHangOnline_KhachHang
    TO rl_OnlineStoreApi;
GO

/* Admin is db_owner; these procedures intentionally have no application-role grant. */
GO

/* =========================================================
   5. LEAST PRIVILEGE - WRITE THROUGH STORED PROCEDURES ONLY
   Keep the SELECT permissions required by parameterized repository
   reads and views. Revoke direct DML so business writes go through
   the authorized Stored Procedures above.
   ========================================================= */

-- Manager
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.CA_LAM_VIEC FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.CHI_TIET_DOI_TRA FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.CHI_TIET_HOA_DON FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.CHI_TIET_PHIEU_NHAP FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.CHUONG_TRINH_KM FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.HOA_DON FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.NHA_CUNG_CAP FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.NHA_XUAT_BAN FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.PHIEU_DOI_TRA FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.PHIEU_NHAP FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.SACH FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.SAN_PHAM FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (MO_TA_NGAN, MO_TA_CHI_TIET, HIEN_THI_ONLINE, NGAY_CAP_NHAT_WEB) FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.SAN_PHAM_KHAC FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.TAC_GIA FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THE_LOAI FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUOC_TG FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUOC_TL FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUOC_DMS FROM rl_QuanLy;
REVOKE INSERT, UPDATE ON OBJECT::dbo.DANH_MUC_SACH FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUONG_HIEU FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.CHUONG_TRINH_KM (IS_DELETED, TENKM) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.HOA_DON (TRANGTHAI) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.NHA_CUNG_CAP (DIACHI, IS_DELETED, MST, SDT, TENNCC) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.NHA_XUAT_BAN (DIACHI, IS_DELETED, TENNXB) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.PHIEU_NHAP (MANCC, SHDNCC, TRANGTHAI) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.SACH (ISBN, MANXB, NAMXB) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (BARCODE, DVT, GIABAN, GIANHAP, IS_DELETED, SLTON, TENSP, VAT) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM_KHAC (MATH, NGAYSX) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.TAC_GIA (IS_DELETED, TENTG) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.THE_LOAI (IS_DELETED, TENTL) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.THUONG_HIEU (IS_DELETED, TENTH, XUATXU) FROM rl_QuanLy;

-- Cashier
REVOKE INSERT ON OBJECT::dbo.CHI_TIET_HOA_DON FROM rl_ThuNgan;
REVOKE INSERT ON OBJECT::dbo.HOA_DON FROM rl_ThuNgan;
REVOKE INSERT ON OBJECT::dbo.LAMCA FROM rl_ThuNgan;
REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (SLTON) FROM rl_ThuNgan;

-- Warehouse
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.CHI_TIET_PHIEU_NHAP FROM rl_NhanVienKho;
REVOKE INSERT ON OBJECT::dbo.LAMCA FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.NHA_XUAT_BAN FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.PHIEU_NHAP FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.SACH FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.SAN_PHAM FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (MO_TA_NGAN, MO_TA_CHI_TIET, HIEN_THI_ONLINE, NGAY_CAP_NHAT_WEB) FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.SAN_PHAM_KHAC FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.TAC_GIA FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THE_LOAI FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUOC_TG FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUOC_TL FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUOC_DMS FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE ON OBJECT::dbo.DANH_MUC_SACH FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUONG_HIEU FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.NHA_XUAT_BAN (DIACHI, TENNXB) FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.PHIEU_NHAP (MANCC, SHDNCC) FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.SACH (ISBN, MANXB, NAMXB) FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (BARCODE, DVT, TENSP, VAT) FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (GIANHAP) FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (SLTON) FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM_KHAC (MATH, NGAYSX) FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.TAC_GIA (TENTG) FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.THE_LOAI (TENTL) FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.THUONG_HIEU (TENTH, XUATXU) FROM rl_NhanVienKho;

-- Accountant
REVOKE INSERT ON OBJECT::dbo.LAMCA FROM rl_KeToan;
REVOKE UPDATE ON OBJECT::dbo.CA_LAM_VIEC (TMCUOICA) FROM rl_KeToan;
GO

/* Online dispatch deducts physical stock inside the order transaction. */
GRANT UPDATE (SLTON) ON dbo.SAN_PHAM TO rl_QuanLy;
GRANT UPDATE (SLTON) ON dbo.SAN_PHAM TO rl_NhanVienKho;
GO


/* Customer-owned profile updates go through a narrowly scoped procedure. */
CREATE OR ALTER PROCEDURE dbo.sp_CapNhatHoSoKhachHang
    @MAKH VARCHAR(20),
    @HOTEN NVARCHAR(150),
    @SDT VARCHAR(15)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    SET @HOTEN = LTRIM(RTRIM(@HOTEN));
    SET @SDT = LTRIM(RTRIM(@SDT));

    IF @MAKH IS NULL OR LEN(LTRIM(RTRIM(@MAKH))) = 0
        THROW 53650, N'Mã khách hàng không hợp lệ.', 1;

    IF @HOTEN IS NULL OR LEN(@HOTEN) < 2
        THROW 53651, N'Họ và tên phải có ít nhất 2 ký tự.', 1;

    IF @SDT IS NULL
       OR LEN(@SDT) NOT BETWEEN 9 AND 15
       OR @SDT LIKE '%[^0-9+]%'
       OR @SDT LIKE '%+%+%'
       OR (@SDT LIKE '%+%' AND LEFT(@SDT, 1) <> '+')
       OR LEN(REPLACE(@SDT, '+', '')) NOT BETWEEN 9 AND 15
        THROW 53652, N'Số điện thoại không hợp lệ.', 1;

    DECLARE @Updated TABLE (
        MAKH VARCHAR(20) NOT NULL,
        HOTEN NVARCHAR(150) NOT NULL,
        EMAIL VARCHAR(254) NULL,
        SDT VARCHAR(15) NULL
    );

    UPDATE dbo.KHACH_HANG
    SET HOTEN = @HOTEN,
        SDT = @SDT,
        NGAYCAPNHAT = SYSUTCDATETIME()
    OUTPUT INSERTED.MAKH, INSERTED.HOTEN, INSERTED.EMAIL, INSERTED.SDT
        INTO @Updated (MAKH, HOTEN, EMAIL, SDT)
    WHERE MAKH = @MAKH
      AND TRANGTHAI = 'HOAT_DONG'
      AND MATKHAU_HASH IS NOT NULL;

    SELECT MAKH, HOTEN, EMAIL, SDT
    FROM @Updated;
END;
GO

GRANT EXECUTE ON OBJECT::dbo.sp_CapNhatHoSoKhachHang
    TO rl_OnlineStoreApi;
GO


/* Customer sign-in timestamp is updated through a separate narrow procedure. */
CREATE OR ALTER PROCEDURE dbo.sp_GhiNhanDangNhapKhachHang
    @MAKH VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    UPDATE dbo.KHACH_HANG
    SET LAN_DANG_NHAP_CUOI = SYSUTCDATETIME(),
        NGAYCAPNHAT = SYSUTCDATETIME()
    WHERE MAKH = @MAKH
      AND TRANGTHAI = 'HOAT_DONG'
      AND MATKHAU_HASH IS NOT NULL;

    IF @@ROWCOUNT <> 1
        THROW 53653, N'Tài khoản khách hàng không còn hoạt động.', 1;
END;
GO

GRANT EXECUTE ON OBJECT::dbo.sp_GhiNhanDangNhapKhachHang
    TO rl_OnlineStoreApi;
GO

-- Chỉ cho phép cập nhật tài khoản khách hàng qua thủ tục.
REVOKE UPDATE ON OBJECT::dbo.KHACH_HANG (
    HOTEN, EMAIL, SDT, TRANGTHAI, MATKHAU_HASH,
    EMAIL_DA_XAC_THUC, LAN_DANG_NHAP_CUOI, NGAYCAPNHAT
) FROM rl_OnlineStoreApi;
REVOKE UPDATE ON OBJECT::dbo.KHACH_HANG FROM rl_OnlineStoreApi;
GO


/* Customer password changes verify the old hash and revoke other active sessions. */
CREATE OR ALTER PROCEDURE dbo.sp_DoiMatKhauKhachHang
    @MAKH VARCHAR(20),
    @MATKHAU_HASH_HIEN_TAI VARCHAR(255),
    @MATKHAU_HASH_MOI VARCHAR(255),
    @SESSION_HASH_HIEN_TAI CHAR(64)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF @MAKH IS NULL OR LEN(LTRIM(RTRIM(@MAKH))) = 0
       OR @MATKHAU_HASH_HIEN_TAI IS NULL OR LEN(@MATKHAU_HASH_HIEN_TAI) = 0
       OR @MATKHAU_HASH_MOI IS NULL OR LEN(@MATKHAU_HASH_MOI) = 0
       OR @SESSION_HASH_HIEN_TAI IS NULL OR LEN(@SESSION_HASH_HIEN_TAI) <> 64
        THROW 53654, N'Thông tin đổi mật khẩu không hợp lệ.', 1;

    BEGIN TRY
        BEGIN TRANSACTION;

        UPDATE dbo.KHACH_HANG
        SET MATKHAU_HASH = @MATKHAU_HASH_MOI,
            NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MAKH = @MAKH
          AND MATKHAU_HASH = @MATKHAU_HASH_HIEN_TAI
          AND TRANGTHAI = 'HOAT_DONG';

        IF @@ROWCOUNT <> 1
            THROW 53655, N'Mật khẩu hiện tại đã thay đổi hoặc tài khoản không còn hoạt động.', 1;

        DELETE FROM dbo.BOOKHUB_STOREFRONT_SESSION
        WHERE MAKH = @MAKH
          AND SESSION_HASH <> @SESSION_HASH_HIEN_TAI;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

GRANT EXECUTE ON OBJECT::dbo.sp_DoiMatKhauKhachHang
    TO rl_OnlineStoreApi;
GO


/* Single-use, hashed customer tokens for email verification and password recovery. */
CREATE OR ALTER PROCEDURE dbo.sp_TaoTokenKhachHang
    @MAKH VARCHAR(20),
    @TOKEN_HASH CHAR(64),
    @MUC_DICH VARCHAR(24),
    @THOI_HAN_GIAY INT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF @MUC_DICH NOT IN ('EMAIL_VERIFY', 'PASSWORD_RESET')
       OR @TOKEN_HASH IS NULL OR LEN(@TOKEN_HASH) <> 64
       OR @THOI_HAN_GIAY NOT BETWEEN 60 AND 86400
        THROW 53656, N'Thông tin token khách hàng không hợp lệ.', 1;

    BEGIN TRY
        BEGIN TRANSACTION;
        IF NOT EXISTS (
            SELECT 1 FROM dbo.KHACH_HANG WITH (UPDLOCK, HOLDLOCK)
            WHERE MAKH = @MAKH AND EMAIL IS NOT NULL
              AND MATKHAU_HASH IS NOT NULL AND TRANGTHAI = 'HOAT_DONG'
              AND (
                    (@MUC_DICH = 'EMAIL_VERIFY' AND YEU_CAU_XAC_THUC_EMAIL = 1 AND EMAIL_DA_XAC_THUC = 0)
                 OR (@MUC_DICH = 'PASSWORD_RESET' AND (YEU_CAU_XAC_THUC_EMAIL = 0 OR EMAIL_DA_XAC_THUC = 1))
              )
        )
            THROW 53657, N'Tài khoản không đủ điều kiện nhận token.', 1;

        DELETE FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
        WHERE MAKH = @MAKH AND MUC_DICH = @MUC_DICH AND NGAY_SU_DUNG IS NULL;
        DELETE TOP (500) FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
        WHERE NGAY_HET_HAN < DATEADD(day, -7, SYSUTCDATETIME());

        INSERT INTO dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
            (MAKH, TOKEN_HASH, MUC_DICH, NGAY_TAO, NGAY_HET_HAN)
        VALUES
            (@MAKH, @TOKEN_HASH, @MUC_DICH, SYSUTCDATETIME(),
             DATEADD(second, @THOI_HAN_GIAY, SYSUTCDATETIME()));
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_XacThucEmailKhachHang
    @TOKEN_HASH CHAR(64)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @MAKH VARCHAR(20);

    BEGIN TRY
        BEGIN TRANSACTION;
        SELECT @MAKH = MAKH
        FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN WITH (UPDLOCK, HOLDLOCK)
        WHERE TOKEN_HASH = @TOKEN_HASH AND MUC_DICH = 'EMAIL_VERIFY'
          AND NGAY_SU_DUNG IS NULL AND NGAY_HET_HAN > SYSUTCDATETIME();

        IF @MAKH IS NULL
            THROW 53658, N'Token xác minh không hợp lệ hoặc đã hết hạn.', 1;

        UPDATE dbo.KHACH_HANG
        SET EMAIL_DA_XAC_THUC = 1,
            YEU_CAU_XAC_THUC_EMAIL = 0,
            NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MAKH = @MAKH AND TRANGTHAI = 'HOAT_DONG' AND MATKHAU_HASH IS NOT NULL;
        IF @@ROWCOUNT <> 1
            THROW 53659, N'Tài khoản khách hàng không còn hoạt động.', 1;

        UPDATE dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
        SET NGAY_SU_DUNG = SYSUTCDATETIME()
        WHERE TOKEN_HASH = @TOKEN_HASH AND NGAY_SU_DUNG IS NULL;
        IF @@ROWCOUNT <> 1
            THROW 53663, N'Token xác minh đã được sử dụng.', 1;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DatLaiMatKhauKhachHang
    @TOKEN_HASH CHAR(64),
    @MATKHAU_HASH_MOI VARCHAR(255)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @MAKH VARCHAR(20);

    IF @TOKEN_HASH IS NULL OR LEN(@TOKEN_HASH) <> 64
       OR @MATKHAU_HASH_MOI IS NULL OR LEN(@MATKHAU_HASH_MOI) = 0
        THROW 53660, N'Thông tin đặt lại mật khẩu không hợp lệ.', 1;

    BEGIN TRY
        BEGIN TRANSACTION;
        SELECT @MAKH = MAKH
        FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN WITH (UPDLOCK, HOLDLOCK)
        WHERE TOKEN_HASH = @TOKEN_HASH AND MUC_DICH = 'PASSWORD_RESET'
          AND NGAY_SU_DUNG IS NULL AND NGAY_HET_HAN > SYSUTCDATETIME();

        IF @MAKH IS NULL
            THROW 53661, N'Token đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.', 1;

        UPDATE dbo.KHACH_HANG
        SET MATKHAU_HASH = @MATKHAU_HASH_MOI, NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MAKH = @MAKH AND TRANGTHAI = 'HOAT_DONG'
          AND (YEU_CAU_XAC_THUC_EMAIL = 0 OR EMAIL_DA_XAC_THUC = 1);
        IF @@ROWCOUNT <> 1
            THROW 53662, N'Tài khoản không đủ điều kiện đặt lại mật khẩu.', 1;

        UPDATE dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
        SET NGAY_SU_DUNG = SYSUTCDATETIME()
        WHERE TOKEN_HASH = @TOKEN_HASH AND NGAY_SU_DUNG IS NULL;
        IF @@ROWCOUNT <> 1
            THROW 53664, N'Token đặt lại mật khẩu đã được sử dụng.', 1;

        DELETE FROM dbo.BOOKHUB_STOREFRONT_SESSION WHERE MAKH = @MAKH;
        DELETE FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
        WHERE MAKH = @MAKH AND MUC_DICH = 'PASSWORD_RESET'
          AND TOKEN_HASH <> @TOKEN_HASH AND NGAY_SU_DUNG IS NULL;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

GRANT EXECUTE ON OBJECT::dbo.sp_TaoTokenKhachHang TO rl_OnlineStoreApi;
GRANT EXECUTE ON OBJECT::dbo.sp_XacThucEmailKhachHang TO rl_OnlineStoreApi;
GRANT EXECUTE ON OBJECT::dbo.sp_DatLaiMatKhauKhachHang TO rl_OnlineStoreApi;
GO

-- Chỉ bỏ yêu cầu chưa chốt. Không cho xóa lý do đã công bố cho khách.
CREATE OR ALTER PROCEDURE dbo.sp_BoYeuCauHuyDon @MaDH VARCHAR(24), @MaVDTuChoi BIGINT = NULL
AS
BEGIN
    SET NOCOUNT ON;
    DELETE Y FROM dbo.YEU_CAU_HUY_DON Y
    JOIN dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK) ON D.MADH = Y.MADH
    WHERE D.MADH = @MaDH AND D.TRANGTHAI IN ('DANG_CHUAN_BI', 'DANG_GIAO', 'YEU_CAU_HOAN_TRA');
    IF @@ROWCOUNT = 1 AND @MaVDTuChoi IS NOT NULL
        UPDATE G SET TU_CHOI_HUY_LAN_CUOI = SYSUTCDATETIME()
        FROM dbo.GHN_VAN_DON G JOIN dbo.VAN_DON V ON V.MAVD = G.MAVD
        WHERE V.MADH = @MaDH AND V.MAVD = @MaVDTuChoi;
END;
GO
GRANT EXECUTE ON dbo.sp_BoYeuCauHuyDon TO rl_QuanLy;
GO

-- Dùng chung cho hủy tại cửa hàng và hủy đã được GHN xác nhận.
-- Gọi trong giao dịch đang khóa đơn. Hàng đã xuất phải kiểm đếm riêng.
CREATE OR ALTER PROCEDURE dbo.sp_ChotHuyDonOnline @MaDH VARCHAR(24)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT = 0 THROW 53510, N'Phải xử lý hủy trong giao dịch đơn hàng.', 1;
    DECLARE @Cu VARCHAR(30), @TT VARCHAR(30), @NhanVien VARCHAR(20), @VanDon VARCHAR(30);
    SELECT @Cu = D.TRANGTHAI, @TT = D.TRANGTHAI_THANH_TOAN, @NhanVien = Y.MANV
    FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
    JOIN dbo.YEU_CAU_HUY_DON Y ON Y.MADH = D.MADH WHERE D.MADH = @MaDH;
    SELECT TOP (1) @VanDon = TRANGTHAI FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
    WHERE MADH = @MaDH ORDER BY MAVD DESC;
    IF @Cu IS NULL OR @Cu NOT IN ('CHO_XAC_NHAN','DA_XAC_NHAN','DANG_CHUAN_BI','DANG_GIAO','YEU_CAU_HOAN_TRA')
       OR @TT IN ('CHO_HOAN_TIEN','DA_HOAN_TIEN','COD_DA_THU')
       OR (@VanDon IS NOT NULL AND @VanDon <> 'DA_HOAN_VE')
       OR (@VanDon IS NULL AND (@Cu IN ('DANG_GIAO','YEU_CAU_HOAN_TRA') OR EXISTS (
           SELECT 1 FROM dbo.GIU_HANG_DON_HANG WHERE MADH = @MaDH AND TRANGTHAI = 'DA_XUAT')))
        THROW 53511, N'Đơn chưa đủ điều kiện hủy.', 1;

    DECLARE @Moi VARCHAR(30) = CASE WHEN @TT = 'THANH_CONG' THEN 'CHO_HOAN_TIEN' ELSE 'THAT_BAI' END;
    UPDATE dbo.GIAO_DICH_THANH_TOAN SET TRANGTHAI = @Moi, NGAYCAPNHAT = SYSUTCDATETIME()
    WHERE MADH = @MaDH AND TRANGTHAI = CASE WHEN @TT = 'THANH_CONG' THEN 'THANH_CONG' ELSE 'CHO_THANH_TOAN' END;
    IF @@ROWCOUNT <> 1 AND @TT = 'THANH_CONG' THROW 53512, N'Cần đối soát giao dịch đã thu.', 1;
    UPDATE dbo.GIU_HANG_DON_HANG SET TRANGTHAI = 'DA_GIAI_PHONG', NGAYCAPNHAT = SYSUTCDATETIME()
    WHERE MADH = @MaDH AND TRANGTHAI = 'DANG_GIU';
    UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI = 'DA_HUY', TRANGTHAI_THANH_TOAN = @Moi,
        MANV_XULY = @NhanVien, HAN_GIU = NULL, NGAYCAPNHAT = SYSUTCDATETIME()
    WHERE MADH = @MaDH;
    INSERT dbo.LICH_SU_DON_HANG (MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT, NGUOI_CAP_NHAT)
    VALUES (@MaDH, @Cu, 'DA_HUY', 'NHAN_VIEN', @NhanVien);
END;
GO
GRANT EXECUTE ON dbo.sp_ChotHuyDonOnline TO rl_QuanLy;
GO

-- Chỉ áp dụng trạng thái của vận đơn GHN mới nhất. Không cấp quyền sửa vận đơn
-- trực tiếp cho tài khoản Shop. Không thu COD, hoàn tiền hay cộng tồn tại đây.
CREATE OR ALTER PROCEDURE dbo.sp_DongBoGHN
    @MaDH VARCHAR(24), @MaVD BIGINT, @MaGHN VARCHAR(100),
    @TrangThai VARCHAR(40), @CapNhat DATETIMEOFFSET(7), @MoTa NVARCHAR(500)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @Moi VARCHAR(30) = CASE
        WHEN @TrangThai IN ('ready_to_pick','picking','money_collect_picking') THEN 'CHO_LAY_HANG'
        WHEN @TrangThai = 'picked' THEN 'DA_LAY_HANG'
        WHEN @TrangThai IN ('storing','sorting','transporting') THEN 'DANG_LUU_KHO'
        WHEN @TrangThai IN ('delivering','money_collect_delivering') THEN 'DANG_GIAO'
        WHEN @TrangThai = 'delivered' THEN 'GIAO_THANH_CONG'
        WHEN @TrangThai IN ('returned','cancel') THEN 'DA_HOAN_VE'
        WHEN @TrangThai IN ('delivery_fail','waiting_to_return','return','return_transporting',
            'return_sorting','returning','return_fail','exception','lost','damage','scrap') THEN 'GIAO_THAT_BAI'
    END;
    IF @Moi IS NULL OR @CapNhat IS NULL THROW 53501, N'Trạng thái GHN không hợp lệ.', 1;

    BEGIN TRANSACTION;
    DECLARE @Don VARCHAR(30), @Cu VARCHAR(30), @CuGHN VARCHAR(40), @LucCu DATETIMEOFFSET(7);
    SELECT @Don = D.TRANGTHAI FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN dbo.GHN_DON_HANG H ON H.MADH = D.MADH WHERE D.MADH = @MaDH;
    SELECT @Cu = V.TRANGTHAI, @CuGHN = G.TRANGTHAI_GHN, @LucCu = G.CAP_NHAT_GHN
        FROM dbo.VAN_DON V WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN dbo.GHN_VAN_DON G WITH (UPDLOCK, HOLDLOCK) ON G.MAVD = V.MAVD
        WHERE V.MADH = @MaDH AND V.MAVD = @MaVD AND V.MA_VAN_DON = @MaGHN
          AND NOT EXISTS (SELECT 1 FROM dbo.VAN_DON N WHERE N.MADH = @MaDH AND N.MAVD > @MaVD);
    IF @Don IS NULL OR @Don NOT IN ('DANG_CHUAN_BI','DANG_GIAO') OR @Cu IS NULL
       OR @Cu IN ('GIAO_THANH_CONG','DA_HOAN_VE') OR @LucCu > @CapNhat
    BEGIN
        COMMIT;
        SELECT CAST(0 AS BIT) AS Updated;
        RETURN;
    END;
    UPDATE dbo.GHN_VAN_DON SET TRANGTHAI_GHN = @TrangThai, CAP_NHAT_GHN = @CapNhat,
        DONG_BO_LAN_CUOI = SYSUTCDATETIME()
        WHERE MAVD = @MaVD;
    -- Ghi lịch sử khi trạng thái GHN hoặc trạng thái nội bộ thay đổi.
    IF @CuGHN <> @TrangThai OR @Cu <> @Moi
    BEGIN
        UPDATE dbo.VAN_DON SET TRANGTHAI = @Moi,
            NGAY_GIAO_THANH_CONG = CASE WHEN @Moi = 'GIAO_THANH_CONG' THEN SYSUTCDATETIME() END
            WHERE MAVD = @MaVD;
        INSERT INTO dbo.LICH_SU_VAN_DON (MAVD, TRANGTHAI, MO_TA) VALUES (@MaVD, @Moi, @MoTa);
        -- Chỉ chuyển đơn sang đang giao sau khi GHN đã lấy hàng.
        DECLARE @Dich VARCHAR(30) = CASE
            WHEN @Moi = 'GIAO_THANH_CONG' THEN 'DA_GIAO'
            WHEN @Moi = 'DA_HOAN_VE' THEN 'YEU_CAU_HOAN_TRA'
            WHEN @Don = 'DANG_CHUAN_BI' AND @Moi <> 'CHO_LAY_HANG' THEN 'DANG_GIAO'
            WHEN @Don = 'DANG_GIAO' AND @Moi = 'CHO_LAY_HANG' AND @Cu <> @Moi
                 AND @CuGHN IN ('ready_to_pick','picking','money_collect_picking') THEN 'DANG_CHUAN_BI'
        END;
        IF @TrangThai = 'cancel' AND EXISTS (SELECT 1 FROM dbo.YEU_CAU_HUY_DON WHERE MADH = @MaDH)
            EXEC dbo.sp_ChotHuyDonOnline @MaDH;
        ELSE IF @Dich IS NOT NULL
        BEGIN
            UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI = @Dich, NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = @MaDH;
            INSERT INTO dbo.LICH_SU_DON_HANG (MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT, GHICHU)
                VALUES (@MaDH, @Don, @Dich, 'HE_THONG', @MoTa);
        END;
    END;
    COMMIT;
    SELECT CAST(CASE WHEN @CuGHN <> @TrangThai OR @Cu <> @Moi THEN 1 ELSE 0 END AS BIT) AS Updated;
END;
GO
GRANT EXECUTE ON OBJECT::dbo.sp_DongBoGHN TO rl_OnlineStoreApi, rl_NhanVienKho, rl_QuanLy;
GO

-- BEGIN PRODUCT_SORT
-- So sánh từng cụm chữ số theo số chữ số có nghĩa rồi theo giá trị.
-- Ví dụ "Tập 2" và "Tập 02" cùng khóa, đứng trước "Tập 10".
CREATE OR ALTER FUNCTION dbo.fn_KhoaSapXepTuNhien(@Ten NVARCHAR(150))
RETURNS NVARCHAR(400)
WITH SCHEMABINDING
AS
BEGIN
    IF @Ten IS NULL RETURN NULL;
    DECLARE @Khoa NVARCHAR(400) = N'', @So NVARCHAR(150), @Dau INT, @DoDai INT;
    SET @Dau = PATINDEX(N'%[0-9]%', @Ten);
    WHILE @Dau > 0
    BEGIN
        SET @Khoa += LEFT(@Ten, @Dau - 1);
        SET @Ten = SUBSTRING(@Ten, @Dau, 150);
        SET @DoDai = PATINDEX(N'%[^0-9]%', @Ten + N'#') - 1;
        SET @So = LEFT(@Ten, @DoDai);
        SET @So = SUBSTRING(@So, PATINDEX(N'%[^0]%', @So + N'#'), 150);
        IF @So = N'' SET @So = N'0';
        SET @Khoa += RIGHT(N'000' + CONVERT(NVARCHAR(3), LEN(@So)), 3) + @So;
        SET @Ten = SUBSTRING(@Ten, @DoDai + 1, 150);
        SET @Dau = PATINDEX(N'%[0-9]%', @Ten);
    END;
    RETURN @Khoa + @Ten;
END;
GO
GRANT EXECUTE ON dbo.fn_KhoaSapXepTuNhien TO rl_OnlineStoreApi, rl_QuanLy, rl_NhanVienKho, rl_ThuNgan, rl_KeToan;
-- END PRODUCT_SORT
GO

-- BEGIN BOOK_VOTE
CREATE OR ALTER VIEW dbo.vw_SachBinhChon AS
SELECT P.MASP, P.TENSP, A.URL_ANH,
    (SELECT STRING_AGG(CONVERT(NVARCHAR(MAX),TG.TENTG), N', ') WITHIN GROUP (ORDER BY TG.TENTG)
     FROM dbo.THUOC_TG T JOIN dbo.TAC_GIA TG ON TG.MATG=T.MATG WHERE T.MASP=P.MASP) AS TAC_GIA,
    CAST(CASE WHEN S.MASP IS NOT NULL AND P.HIEN_THI_ONLINE=1 AND P.IS_DELETED=0
                   AND P.GIABAN>0 THEN 1 ELSE 0 END AS BIT) AS DANG_BAN
FROM dbo.SAN_PHAM P LEFT JOIN dbo.SACH S ON P.MASP=S.MASP
OUTER APPLY (SELECT TOP (1) URL_ANH FROM dbo.ANH_SAN_PHAM WHERE MASP=P.MASP
             ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH) A;
GO
GRANT SELECT ON dbo.vw_SachBinhChon TO rl_QuanLy;
GO

CREATE OR ALTER PROCEDURE dbo.sp_MoBinhChonSach
    @Ten NVARCHAR(120), @Sach NVARCHAR(MAX), @TuDong BIT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @DS TABLE (ViTri INT PRIMARY KEY, Ma VARCHAR(20));
    INSERT @DS SELECT CONVERT(INT,[key]), value FROM OPENJSON(@Sach);
    DECLARE @N INT=@@ROWCOUNT, @Ma INT;
    BEGIN TRANSACTION;
    IF EXISTS (SELECT 1 FROM dbo.BINH_CHON_SACH WITH (UPDLOCK,HOLDLOCK) WHERE KET_THUC IS NULL)
    BEGIN
        COMMIT;
        SELECT 'active';
        RETURN;
    END;
    -- Số sách phải là lũy thừa của 2 và các vị trí phải liên tiếp từ 0.
    IF @N<2 OR (@N & (@N-1))<>0 OR EXISTS (SELECT 1 FROM @DS WHERE ViTri<0 OR ViTri>=@N)
       OR @N<>(SELECT COUNT(DISTINCT P.MASP) FROM @DS D
        JOIN dbo.SAN_PHAM P WITH (HOLDLOCK) ON D.Ma=P.MASP JOIN dbo.SACH S WITH (HOLDLOCK) ON S.MASP=P.MASP
        WHERE P.IS_DELETED=0 AND P.HIEN_THI_ONLINE=1 AND P.GIABAN>0)
    BEGIN
        COMMIT;
        SELECT 'invalid';
        RETURN;
    END;
    DECLARE @BatDau DATETIME2(3)=SYSUTCDATETIME();
    INSERT dbo.BINH_CHON_SACH (TEN,NGAY_TAO,HAN_VONG)
        VALUES (@Ten,@BatDau,CASE WHEN @TuDong=1 THEN DATEADD(DAY,1,@BatDau) END);
    SET @Ma=SCOPE_IDENTITY();
    INSERT dbo.VONG_BINH_CHON (MA_CUOC,VONG,BAT_DAU) VALUES (@Ma,1,@BatDau);

    -- Ghép từng hai sách liền nhau theo thứ tự quản lý đã chọn.
    INSERT dbo.CAP_BINH_CHON (MA_CUOC,VONG,STT,SACH_A,SACH_B)
        SELECT @Ma,1,A.ViTri/2+1,A.Ma,B.Ma
        FROM @DS A JOIN @DS B ON B.ViTri=A.ViTri+1
        WHERE A.ViTri%2=0;
    COMMIT;
    SELECT 'ok';
END;
GO
GRANT EXECUTE ON dbo.sp_MoBinhChonSach TO rl_QuanLy;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BinhChonSach
    @Ma INT, @Vong INT, @Cap INT, @Khach VARCHAR(20), @Sach VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @HienTai INT, @Han DATETIME2(3), @A VARCHAR(20), @B VARCHAR(20), @Cu BIT, @KetQua VARCHAR(16)='ok';
    BEGIN TRANSACTION;
    -- Giữ khóa đọc trên cùng khóa chính mà thủ tục chốt vòng khóa độc quyền.
    SELECT @HienTai=VONG,@Han=HAN_VONG FROM dbo.BINH_CHON_SACH WITH (HOLDLOCK,INDEX(1))
        WHERE MA_CUOC=@Ma AND KET_THUC IS NULL;
    SELECT @A=SACH_A,@B=SACH_B FROM dbo.CAP_BINH_CHON
        WHERE MA_CUOC=@Ma AND VONG=@Vong AND STT=@Cap;
    IF @HienTai IS NULL OR @HienTai<>@Vong OR @Han<=SYSUTCDATETIME() SET @KetQua='stale';
    ELSE IF @B IS NULL OR @Sach NOT IN (@A,@B) OR @Sach IS NULL SET @KetQua='invalid';
    ELSE IF NOT EXISTS (SELECT 1 FROM dbo.KHACH_HANG WHERE MAKH=@Khach AND TRANGTHAI='HOAT_DONG')
        SET @KetQua='account';
    ELSE
    BEGIN
        DECLARE @ChonA BIT=CASE WHEN @Sach=@A THEN 1 ELSE 0 END;
        SELECT @Cu=CHON_A FROM dbo.PHIEU_BINH_CHON WITH (UPDLOCK,HOLDLOCK)
            WHERE MA_CUOC=@Ma AND VONG=@Vong AND STT=@Cap AND MAKH=@Khach;
        IF @Cu IS NULL
            INSERT dbo.PHIEU_BINH_CHON (MA_CUOC,VONG,STT,MAKH,CHON_A) VALUES (@Ma,@Vong,@Cap,@Khach,@ChonA);
        ELSE IF @Cu<>@ChonA SET @KetQua='voted';
    END;
    COMMIT;
    SELECT @KetQua;
END;
GO
GRANT EXECUTE ON dbo.sp_BinhChonSach TO rl_OnlineStoreApi;
GO

-- Không truyền tham số khi chạy định kỳ. Chốt sớm bắt buộc có quyền và đúng mã, vòng đang xem.
CREATE OR ALTER PROCEDURE dbo.sp_ChuyenVongBinhChon @Ma INT=NULL, @Vong INT=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @TuDong BIT=CASE WHEN @Ma IS NULL AND @Vong IS NULL THEN 1 ELSE 0 END;
    IF @TuDong=1
        SELECT @Ma=MA_CUOC,@Vong=VONG FROM dbo.BINH_CHON_SACH
            WHERE KET_THUC IS NULL AND HAN_VONG<=SYSUTCDATETIME();
    ELSE IF COALESCE(IS_ROLEMEMBER('rl_QuanLy'),0)<>1 AND COALESCE(IS_ROLEMEMBER('db_owner'),0)<>1
        THROW 54501,N'Chỉ quản lý được chuyển vòng sớm.',1;
    IF @Ma IS NULL OR @Vong IS NULL
    BEGIN
        SELECT 'idle';
        RETURN;
    END;
    BEGIN TRANSACTION;
    DECLARE @HienTai INT, @Han DATETIME2(3);
    SELECT @HienTai=VONG,@Han=HAN_VONG FROM dbo.BINH_CHON_SACH WITH (XLOCK,HOLDLOCK,INDEX(1))
        WHERE MA_CUOC=@Ma AND KET_THUC IS NULL;
    IF @HienTai IS NULL OR @HienTai<>@Vong OR (@TuDong=1 AND (@Han IS NULL OR @Han>SYSUTCDATETIME()))
    BEGIN
        COMMIT;
        SELECT 'stale';
        RETURN;
    END;
    -- Bốc thăm một lần cho từng cặp hòa, kể cả 0–0. Kết quả được lưu vĩnh viễn.
    UPDATE C SET THANG=CASE WHEN T.A>T.B THEN SACH_A WHEN T.B>T.A THEN SACH_B
                             WHEN CHECKSUM(NEWID())%2=0 THEN SACH_A ELSE SACH_B END
    FROM dbo.CAP_BINH_CHON C
    CROSS APPLY (SELECT COUNT(CASE WHEN P.CHON_A=1 THEN 1 END) A, COUNT(CASE WHEN P.CHON_A=0 THEN 1 END) B
        FROM dbo.PHIEU_BINH_CHON P WHERE P.MA_CUOC=C.MA_CUOC AND P.VONG=C.VONG AND P.STT=C.STT) T
    WHERE C.MA_CUOC=@Ma AND C.VONG=@Vong AND C.SACH_B IS NOT NULL;

    DECLARE @Chot DATETIME2(3)=SYSUTCDATETIME();
    INSERT dbo.CAP_BINH_CHON (MA_CUOC,VONG,STT,SACH_A,SACH_B)
        SELECT @Ma,@Vong+1,(A.STT+1)/2,A.THANG,B.THANG FROM dbo.CAP_BINH_CHON A
        JOIN dbo.CAP_BINH_CHON B ON A.MA_CUOC=B.MA_CUOC AND A.VONG=B.VONG AND B.STT=A.STT+1
        WHERE A.MA_CUOC=@Ma AND A.VONG=@Vong AND A.STT%2=1;
    IF @@ROWCOUNT=0
        UPDATE dbo.BINH_CHON_SACH SET KET_THUC=@Chot,HAN_VONG=NULL WHERE MA_CUOC=@Ma;
    ELSE
    BEGIN
        INSERT dbo.VONG_BINH_CHON (MA_CUOC,VONG,BAT_DAU) VALUES (@Ma,@Vong+1,@Chot);
        UPDATE dbo.BINH_CHON_SACH SET VONG=VONG+1,
            HAN_VONG=CASE WHEN @Han IS NOT NULL THEN DATEADD(DAY,1,@Chot) END WHERE MA_CUOC=@Ma;
    END;
    COMMIT;
    SELECT 'ok';
END;
GO
GRANT EXECUTE ON dbo.sp_ChuyenVongBinhChon TO rl_OnlineStoreApi,rl_QuanLy;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DongBinhChonSach @Ma INT, @Vong INT, @Huy BIT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    -- Khóa cùng bản ghi với thủ tục chuyển vòng. Đóng kết quả giữ nguyên giờ chốt chung kết.
    UPDATE dbo.BINH_CHON_SACH WITH (XLOCK)
    SET CACH_DONG=CASE WHEN @Huy=1 THEN 'HUY' ELSE 'DONG' END,
        HAN_VONG=NULL, KET_THUC=COALESCE(KET_THUC,SYSUTCDATETIME())
    WHERE MA_CUOC=@Ma AND VONG=@Vong AND CACH_DONG IS NULL
      AND ((@Huy=1 AND KET_THUC IS NULL AND (HAN_VONG IS NULL OR HAN_VONG>SYSUTCDATETIME()))
        OR (@Huy=0 AND KET_THUC IS NOT NULL));
    SELECT CASE WHEN @@ROWCOUNT=1 THEN 'ok' ELSE 'stale' END;
END;
GO
GRANT EXECUTE ON dbo.sp_DongBinhChonSach TO rl_QuanLy;
GO

CREATE OR ALTER PROCEDURE dbo.sp_LichSuBinhChonSach @Truoc INT=NULL, @QuanLy BIT=0
AS
BEGIN
    SET NOCOUNT ON;
    SELECT TOP (11) MA_CUOC,TEN,NGAY_TAO,KET_THUC,VONG,CACH_DONG
    FROM dbo.BINH_CHON_SACH
    WHERE KET_THUC IS NOT NULL AND (@Truoc IS NULL OR MA_CUOC<@Truoc)
      AND (CACH_DONG IS NULL OR (@QuanLy=1 AND (IS_ROLEMEMBER('rl_QuanLy')=1 OR IS_ROLEMEMBER('db_owner')=1)))
    ORDER BY MA_CUOC DESC;
END;
GO
GRANT EXECUTE ON dbo.sp_LichSuBinhChonSach TO rl_OnlineStoreApi,rl_QuanLy;
GO

CREATE OR ALTER PROCEDURE dbo.sp_XemBinhChonSach @Khach VARCHAR(20)=NULL, @Ma INT=NULL, @QuanLy BIT=0
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @LichSu BIT=CASE WHEN @Ma IS NULL THEN 0 ELSE 1 END;
    -- Chọn mã mới nhất trước khi kiểm tra trạng thái để tránh hiện lại cuộc cũ.
    IF @Ma IS NULL SELECT TOP (1) @Ma=MA_CUOC FROM dbo.BINH_CHON_SACH ORDER BY MA_CUOC DESC;
    SELECT MA_CUOC,TEN,VONG,HAN_VONG,KET_THUC,SYSUTCDATETIME() AS BAY_GIO,CACH_DONG
        FROM dbo.BINH_CHON_SACH WITH (HOLDLOCK,INDEX(1))
        WHERE MA_CUOC=@Ma AND (@LichSu=0 OR KET_THUC IS NOT NULL)
          AND (CACH_DONG IS NULL OR (@LichSu=1 AND @QuanLy=1
               AND (IS_ROLEMEMBER('rl_QuanLy')=1 OR IS_ROLEMEMBER('db_owner')=1)));
    IF @@ROWCOUNT=0 RETURN;
    SELECT C.VONG,C.STT,C.THANG,S.MASP,S.TENSP,S.TAC_GIA,S.URL_ANH,S.DANG_BAN,
           T.SO_PHIEU,T.DA_CHON,R.BAT_DAU
    FROM dbo.CAP_BINH_CHON C
    LEFT JOIN dbo.VONG_BINH_CHON R ON R.MA_CUOC=C.MA_CUOC AND R.VONG=C.VONG
    CROSS APPLY (VALUES(C.SACH_A,1),(C.SACH_B,0)) V(MASP,CHON_A)
    JOIN dbo.vw_SachBinhChon S ON S.MASP=V.MASP
    CROSS APPLY (SELECT COUNT(*) AS SO_PHIEU,MAX(CASE WHEN P.MAKH=@Khach THEN 1 ELSE 0 END) AS DA_CHON
        FROM dbo.PHIEU_BINH_CHON P WHERE P.MA_CUOC=C.MA_CUOC AND P.VONG=C.VONG
        AND P.STT=C.STT AND P.CHON_A=V.CHON_A) T
    WHERE C.MA_CUOC=@Ma
    ORDER BY C.VONG,C.STT,V.CHON_A DESC;
END;
GO
GRANT EXECUTE ON dbo.sp_XemBinhChonSach TO rl_OnlineStoreApi,rl_QuanLy;
GO
-- END BOOK_VOTE

SET NOEXEC OFF;
GO
