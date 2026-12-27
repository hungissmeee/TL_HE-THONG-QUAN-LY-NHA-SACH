/*
    Kiểm kê chỉ đọc cho BookHub. Chọn CSDLQLNHASACH, dùng tài khoản
    được xem toàn bộ lược đồ. Kết quả thống kê không chứa nội dung chat, mã
    phiên hay thông tin khách. Chạy ngoài giờ cao điểm với CSDL lớn.
*/
IF DB_NAME() <> N'CSDLQLNHASACH'
    THROW 53541, N'Chọn CSDLQLNHASACH trước khi kiểm tra.', 1;
SET NOCOUNT ON;

-- 1. Bảng thiếu, bảng ngoài bản cài, khóa chính và chỉ mục duy nhất có/không có bộ lọc.
WITH DuKien AS (
    SELECT TEN FROM (VALUES
        ('CA_LAM_VIEC'), ('CHUONG_TRINH_KM'), ('CHI_TIET_VOUCHER'), ('NHA_CUNG_CAP'), ('NHA_XUAT_BAN'), ('NHAN_VIEN'),
        ('SAN_PHAM'), ('NHAN_SAN_PHAM_SHOP'), ('NHOM_SAN_PHAM'), ('THANH_VIEN_NHOM'), ('TAC_GIA'), ('THE_LOAI'), ('THUONG_HIEU'), ('DANH_MUC_SACH'), ('SACH'),
        ('SAN_PHAM_KHAC'), ('THUOC_TG'), ('THUOC_TL'), ('THUOC_DMS'), ('LAMCA'), ('HOA_DON'),
        ('CHI_TIET_VNPAY_QUAY'),
        ('CHI_TIET_HOA_DON'), ('PHIEU_NHAP'), ('CHI_TIET_PHIEU_NHAP'), ('PHIEU_XUAT'), ('CHI_TIET_PHIEU_XUAT'), ('PHIEU_DOI_TRA'),
        ('CHI_TIET_DOI_TRA'), ('ANH_SAN_PHAM'), ('KHACH_HANG'), ('TINH_THANH'), ('PHUONG_XA'),
        ('DIA_CHI_KHACH_HANG'), ('GIO_HANG'), ('CHI_TIET_GIO_HANG'),
        ('DON_HANG_ONLINE'), ('CHI_TIET_DON_HANG_ONLINE'),
        ('LICH_SU_DON_HANG'), ('YEU_CAU_HUY_DON'), ('YEU_CAU_TRA_HANG_ONLINE'),
        ('CHI_TIET_TRA_HANG_ONLINE'), ('TIN_NHAN_HO_TRO'), ('GIU_HANG_DON_HANG'),
        ('BIEN_BAN_TRA_ONLINE'), ('CHI_TIET_KIEM_TRA_ONLINE'), ('HOAN_TIEN_ONLINE'),
        ('GIAO_DICH_THANH_TOAN'), ('VAN_DON'), ('LICH_SU_VAN_DON'), ('GHN_DON_HANG'),
        ('GHN_VAN_DON'), ('GHN_TRA_HANG'), ('GUI_TRA_HANG_ONLINE'), ('BOOKHUB_WEB_SESSION'), ('BOOKHUB_CUSTOMER_AUTH_TOKEN'),
        ('BOOKHUB_STOREFRONT_SESSION'), ('BOOKHUB_RATE_LIMIT'),
        ('BINH_CHON_SACH'), ('VONG_BINH_CHON'), ('CAP_BINH_CHON'), ('PHIEU_BINH_CHON')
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

-- 3. Mỗi đơn có đúng một chủ. Kiểm tra cả ràng buộc khi bảng còn trống.
SELECT (SELECT COUNT(*) FROM sys.check_constraints
        WHERE parent_object_id=OBJECT_ID(N'dbo.DON_HANG_ONLINE')
          AND name=N'CK_DH_ONLINE_CHU_SO_HUU' AND is_disabled=0 AND is_not_trusted=0) AS RANG_BUOC_CHU_DON,
       COUNT_BIG(CASE WHEN MAKH IS NOT NULL AND SESSION_KEY IS NULL THEN 1 END) AS DON_TAI_KHOAN,
       COUNT_BIG(CASE WHEN MAKH IS NULL AND LEN(SESSION_KEY)=64 THEN 1 END) AS DON_VANG_LAI,
       COUNT_BIG(CASE WHEN (MAKH IS NOT NULL AND SESSION_KEY IS NOT NULL)
                        OR (MAKH IS NULL AND (SESSION_KEY IS NULL OR LEN(SESSION_KEY)<>64))
                      THEN 1 END) AS DON_SAI_CHU
FROM dbo.DON_HANG_ONLINE;

-- 4. Kiểm tra ba trigger bảo vệ liên kết giữa phiếu trả và đơn hàng.
SELECT COUNT(*) AS SO_TRIGGER_TRA_HANG_CAN_DU_3
FROM sys.triggers WHERE is_disabled=0 AND name IN
    ('trg_ChiTietTraOnline_KiemTraDong','trg_TraOnline_GiuDonGoc','trg_ChiTietDonOnline_GiuDongDaTra')
    AND OBJECT_SCHEMA_NAME(object_id)='dbo';
GO
