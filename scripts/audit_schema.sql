/*
    Kiểm kê chỉ đọc cho BookHub P1.3A. Chọn CSDLQLNHASACH, dùng tài khoản
    được xem toàn bộ lược đồ. Kết quả thống kê không chứa nội dung chat, mã
    phiên hay thông tin khách. Chạy ngoài giờ cao điểm với CSDL lớn.
*/
IF DB_NAME() <> N'CSDLQLNHASACH'
    THROW 53541, N'Chọn CSDLQLNHASACH trước khi kiểm tra.', 1;
SET NOCOUNT ON;

-- 1. Bảng thiếu, bảng ngoài bản cài, khóa chính và chỉ mục duy nhất có/không có bộ lọc.
WITH DuKien AS (
    SELECT TEN FROM (VALUES
        ('CA_LAM_VIEC'), ('CHUONG_TRINH_KM'), ('NHA_CUNG_CAP'), ('NHA_XUAT_BAN'), ('NHAN_VIEN'),
        ('SAN_PHAM'), ('TAC_GIA'), ('THE_LOAI'), ('THUONG_HIEU'), ('DANH_MUC_SACH'), ('SACH'),
        ('SAN_PHAM_KHAC'), ('THUOC_TG'), ('THUOC_TL'), ('THUOC_DMS'), ('LAMCA'), ('HOA_DON'),
        ('CHI_TIET_HOA_DON'), ('PHIEU_NHAP'), ('CHI_TIET_PHIEU_NHAP'), ('PHIEU_DOI_TRA'),
        ('CHI_TIET_DOI_TRA'), ('ANH_SAN_PHAM'), ('KHACH_HANG'), ('TINH_THANH'), ('PHUONG_XA'),
        ('DIA_CHI_KHACH_HANG'), ('GIO_HANG'), ('CHI_TIET_GIO_HANG'), ('PHIEN_BAN_TINH'),
        ('PHIEN_BAN_PHUONG'), ('DON_HANG_ONLINE'), ('CHI_TIET_DON_HANG_ONLINE'),
        ('LICH_SU_DON_HANG'), ('YEU_CAU_HUY_DON'), ('YEU_CAU_TRA_HANG_ONLINE'),
        ('CHI_TIET_TRA_HANG_ONLINE'), ('TIN_NHAN_HO_TRO'), ('GIU_HANG_DON_HANG'),
        ('GIAO_DICH_THANH_TOAN'), ('VAN_DON'), ('LICH_SU_VAN_DON'), ('GHN_DON_HANG'),
        ('GHN_VAN_DON'), ('BOOKHUB_WEB_SESSION'), ('BOOKHUB_CUSTOMER_AUTH_TOKEN'),
        ('BOOKHUB_STOREFRONT_SESSION'), ('BOOKHUB_RATE_LIMIT')
    ) V(TEN)
), ThucTe AS (
    SELECT name, object_id FROM sys.tables WHERE schema_id = SCHEMA_ID('dbo') AND is_ms_shipped = 0
)
SELECT COALESCE(D.TEN,T.name) AS BANG,
       CASE WHEN T.object_id IS NULL THEN N'Thiếu'
            WHEN D.TEN IS NULL THEN N'Ngoài bản cài, cần kiểm tra'
            WHEN K.PK IS NULL THEN N'Thiếu khóa chính' ELSE N'Có' END AS TINH_TRANG,
       K.PK AS KHOA_CHINH, U.SO_UQ, U.SO_UQ_CO_LOC
FROM DuKien D FULL JOIN ThucTe T ON D.TEN=T.name
OUTER APPLY (
    SELECT STRING_AGG(C.name, ', ') WITHIN GROUP (ORDER BY IC.key_ordinal) AS PK
    FROM sys.indexes I
    JOIN sys.index_columns IC ON IC.object_id=I.object_id AND IC.index_id=I.index_id
    JOIN sys.columns C ON C.object_id=IC.object_id AND C.column_id=IC.column_id
    WHERE I.object_id=T.object_id AND I.is_primary_key=1 AND IC.key_ordinal>0
) K
OUTER APPLY (
    SELECT COUNT(CASE WHEN has_filter=0 THEN 1 END) AS SO_UQ,
           COUNT(CASE WHEN has_filter=1 THEN 1 END) AS SO_UQ_CO_LOC
    FROM sys.indexes WHERE object_id=T.object_id AND is_unique=1 AND is_primary_key=0 AND is_disabled=0
) U
ORDER BY BANG;

-- 2. Khóa ngoại, CHECK bị tắt hoặc chưa được kiểm tra trên toàn bộ dữ liệu.
SELECT OBJECT_NAME(parent_object_id) AS BANG, name AS RANG_BUOC, is_disabled, is_not_trusted
FROM sys.foreign_keys WHERE is_disabled=1 OR is_not_trusted=1
UNION ALL
SELECT OBJECT_NAME(parent_object_id), name, is_disabled, is_not_trusted
FROM sys.check_constraints WHERE is_disabled=1 OR is_not_trusted=1;

-- 3. Dấu vết của hai phiên bản trước và liên kết sản phẩm trả.
SELECT IIF(OBJECT_ID('dbo.TIN_NHAN_DON_ONLINE','U') IS NULL,0,1) AS CON_BANG_CHAT_DON,
       IIF(COL_LENGTH('dbo.TIN_NHAN_HO_TRO','MADH_CU') IS NULL,0,1) AS CON_MA_DON_CHAT,
       IIF(COL_LENGTH('dbo.CHI_TIET_TRA_HANG_ONLINE','MADH') IS NULL,0,1) AS CON_MA_DON_CHI_TIET_TRA,
       (SELECT COUNT(*) FROM sys.triggers WHERE is_disabled=0 AND name IN
           ('trg_ChiTietTraOnline_KiemTraDong','trg_TraOnline_GiuDonGoc','trg_ChiTietDonOnline_GiuDongDaTra')
           AND OBJECT_SCHEMA_NAME(object_id)='dbo') AS SO_TRIGGER_TRA_HANG_CAN_DU_3;

-- 4. Đối chiếu bảng số đo cũ nếu có. Cột ngoài bốn số đo và MASP cũng cần được xem xét.
IF OBJECT_ID(N'dbo.DONG_GOI_SAN_PHAM', N'U') IS NOT NULL
BEGIN
    SELECT name AS COT_KHAC FROM sys.columns WHERE object_id=OBJECT_ID(N'dbo.DONG_GOI_SAN_PHAM')
        AND name NOT IN ('MASP','KHOI_LUONG_G','DAI_MM','RONG_MM','CAO_MM');
    SELECT OBJECT_SCHEMA_NAME(referencing_id) AS LUOC_DO, OBJECT_NAME(referencing_id) AS THAM_CHIEU
    FROM sys.sql_expression_dependencies WHERE referenced_id=OBJECT_ID(N'dbo.DONG_GOI_SAN_PHAM')
    UNION
    SELECT OBJECT_SCHEMA_NAME(parent_object_id), name FROM sys.foreign_keys
        WHERE referenced_object_id=OBJECT_ID(N'dbo.DONG_GOI_SAN_PHAM');
    IF (SELECT COUNT(*) FROM sys.columns WHERE object_id IN
          (OBJECT_ID('dbo.DONG_GOI_SAN_PHAM'),OBJECT_ID('dbo.SAN_PHAM'))
          AND name IN ('MASP','KHOI_LUONG_G','DAI_MM','RONG_MM','CAO_MM')) = 10
        EXEC sys.sp_executesql N'
            SELECT COUNT_BIG(*) AS SO_DONG_CU, COUNT_BIG(*)-COUNT_BIG(DISTINCT P.MASP) AS MA_TRUNG_HOAC_TRONG,
                   COUNT_BIG(CASE WHEN S.MASP IS NULL OR
                       (P.KHOI_LUONG_G IS NOT NULL AND P.KHOI_LUONG_G <> ISNULL(S.KHOI_LUONG_G,-1)) OR
                       (P.DAI_MM IS NOT NULL AND P.DAI_MM <> ISNULL(S.DAI_MM,-1)) OR
                       (P.RONG_MM IS NOT NULL AND P.RONG_MM <> ISNULL(S.RONG_MM,-1)) OR
                       (P.CAO_MM IS NOT NULL AND P.CAO_MM <> ISNULL(S.CAO_MM,-1))
                   THEN 1 END) AS SO_DONG_CAN_DOI_CHIEU
            FROM dbo.DONG_GOI_SAN_PHAM P LEFT JOIN dbo.SAN_PHAM S ON S.MASP=P.MASP;';
    ELSE SELECT N'Thiếu cột số đo. Chưa thể kết luận bảng cũ dư.' AS CANH_BAO;
END;

-- 5. Tìm phản ví dụ cho các giả thiết nghiệp vụ. Không có phản ví dụ chưa chứng minh BCNF.
IF OBJECT_ID('dbo.GIU_HANG_DON_HANG','U') IS NOT NULL
    EXEC sys.sp_executesql N'
        SELECT COUNT_BIG(*) AS DON_NHIEU_DONG_GIU,
               COUNT_BIG(CASE WHEN SO_TT>1 THEN 1 END) AS DON_CO_NHIEU_TRANG_THAI_GIU
        FROM (SELECT MADH, COUNT(DISTINCT TRANGTHAI) AS SO_TT FROM dbo.GIU_HANG_DON_HANG
              GROUP BY MADH HAVING COUNT(*)>1) G;';
IF COL_LENGTH('dbo.DON_HANG_ONLINE','SESSION_KEY') IS NOT NULL
    EXEC sys.sp_executesql N'
        SELECT COUNT_BIG(*) AS PHIEN_NHIEU_DON_CO_CHU,
               COUNT_BIG(CASE WHEN SO_KH>1 THEN 1 END) AS PHIEN_CO_NHIEU_CHU
        FROM (SELECT SESSION_KEY, COUNT(DISTINCT MAKH) AS SO_KH FROM dbo.DON_HANG_ONLINE
              WHERE SESSION_KEY IS NOT NULL AND MAKH IS NOT NULL
              GROUP BY SESSION_KEY HAVING COUNT(*)>1) D;';
GO
