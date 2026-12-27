"""Xuất tệp nâng cấp một mã khách và một số điện thoại từ BookHub #20–23."""
from scripts.export_counter_upgrade import _compile, customer_email_index, customer_schema
from scripts.export_return_pickup_upgrade import DATABASE, object_batches, section


# Các batch phụ thuộc cột cũ phải được biên dịch riêng để chạy lại được sau khi bỏ cột.
MERGE = """
-- Chỉ ghép một hồ sơ tại quầy với một tài khoản Shop. Không suy đoán từ tên hoặc SĐT.
INSERT #Gop (MaQuay,MaShop,DaXacMinh)
SELECT P.MAKH,S.MAKH,S.EMAIL_DA_XAC_THUC
FROM dbo.KHACH_HANG P JOIN dbo.KHACH_HANG S
  ON LOWER(LTRIM(RTRIM(P.EMAIL))) COLLATE Latin1_General_100_BIN2=LOWER(LTRIM(RTRIM(S.EMAIL)))
WHERE P.TAO_TAI_QUAY=1 AND P.MATKHAU_HASH IS NULL AND NULLIF(LTRIM(RTRIM(P.EMAIL)),'') IS NOT NULL
  AND S.TAO_TAI_QUAY=0 AND S.MATKHAU_HASH IS NOT NULL
  AND P.TRANGTHAI='HOAT_DONG' AND S.TRANGTHAI='HOAT_DONG'
  AND (P.MAKH_SHOP IS NULL OR P.MAKH_SHOP=S.MAKH)
  AND (S.EMAIL_DA_XAC_THUC=1 OR (P.MAKH_SHOP IS NULL AND S.YEU_CAU_XAC_THUC_EMAIL=1));

IF EXISTS (SELECT 1 FROM #Gop GROUP BY MaShop HAVING COUNT(*)>1)
   OR EXISTS (SELECT 1 FROM #Gop GROUP BY MaQuay HAVING COUNT(*)>1)
   OR EXISTS (SELECT 1 FROM dbo.KHACH_HANG P WHERE P.MAKH_SHOP IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM #Gop G WHERE G.MaQuay=P.MAKH AND G.MaShop=P.MAKH_SHOP))
   OR EXISTS (SELECT 1 FROM dbo.KHACH_HANG K WHERE K.EMAIL IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM #Gop G WHERE G.MaShop=K.MAKH)
              GROUP BY LOWER(LTRIM(RTRIM(K.EMAIL))) HAVING COUNT(*)>1)
BEGIN
    SELECT MAKH, MAKH_SHOP, TRANGTHAI FROM dbo.KHACH_HANG K
    WHERE MAKH_SHOP IS NOT NULL OR EXISTS (SELECT 1 FROM dbo.KHACH_HANG D
        WHERE D.MAKH<>K.MAKH AND LOWER(LTRIM(RTRIM(D.EMAIL)))=LOWER(LTRIM(RTRIM(K.EMAIL))));
    THROW 51826,N'Có hồ sơ trùng, bị khóa hoặc liên kết không khớp. Hãy đối chiếu các mã trước khi gộp.',1;
END;

-- Tài khoản chưa xác minh chỉ được chuyển yêu cầu đăng ký đang chờ, không chuyển quyền truy cập.
IF EXISTS (SELECT 1 FROM #Gop G WHERE G.DaXacMinh=0 AND (
    EXISTS (SELECT 1 FROM dbo.DON_HANG_ONLINE WHERE MAKH=G.MaShop)
    OR EXISTS (SELECT 1 FROM dbo.BOOKHUB_STOREFRONT_SESSION WHERE MAKH=G.MaShop)
    OR EXISTS (SELECT 1 FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN WHERE MAKH=G.MaShop AND MUC_DICH='PASSWORD_RESET')
    OR EXISTS (SELECT 1 FROM dbo.DIA_CHI_KHACH_HANG WHERE MAKH=G.MaShop)
    OR EXISTS (SELECT 1 FROM dbo.GIO_HANG WHERE MAKH=G.MaShop)
    OR EXISTS (SELECT 1 FROM dbo.PHIEU_BINH_CHON WHERE MAKH=G.MaShop)
    OR EXISTS (SELECT 1 FROM dbo.TIN_NHAN_HO_TRO WHERE MAKH=G.MaShop)))
    THROW 51827,N'Tài khoản chưa xác minh có hoạt động trực tuyến. Cần đối chiếu thủ công.',1;

-- Trước đây vw_HoiVien cộng cả hai kênh cho mã Shop đã liên kết.
INSERT #Truoc
SELECT G.MaQuay,SUM(V.SO_DON),SUM(V.CHI_TIEU),
       CASE WHEN COUNT(*)=1 THEN MAX(V.DIEM) ELSE FLOOR(SUM(V.CHI_TIEU)/10000) END,
       MAX(V.HANG),COUNT(*),
       (SELECT COUNT_BIG(*) FROM dbo.HOA_DON WHERE MAKH IN (G.MaQuay,G.MaShop)),
       (SELECT COUNT_BIG(*) FROM dbo.DON_HANG_ONLINE WHERE MAKH IN (G.MaQuay,G.MaShop))
FROM #Gop G JOIN dbo.vw_HoiVien V ON V.MAKH IN (G.MaQuay,G.MaShop)
GROUP BY G.MaQuay,G.MaShop;
IF (SELECT COUNT(*) FROM #Truoc)<>(SELECT COUNT(*) FROM #Gop)
    THROW 51828,N'Không đọc được đủ số liệu hội viên trước khi gộp.',1;

UPDATE T SET HOTEN_CHO=S.HOTEN,SDT_CHO=S.SDT,MATKHAU_CHO=S.MATKHAU_HASH
FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN T JOIN #Gop G ON G.MaShop=T.MAKH
JOIN dbo.KHACH_HANG S ON S.MAKH=G.MaShop
WHERE G.DaXacMinh=0 AND T.MUC_DICH='EMAIL_VERIFY' AND T.NGAY_SU_DUNG IS NULL;

-- Đổi chủ sở hữu, không ghi lại chứng từ, số tiền, trạng thái, dữ liệu giao nhận hay nhật ký gốc.
UPDATE D SET MAKH=G.MaQuay FROM dbo.HOA_DON D JOIN #Gop G ON D.MAKH=G.MaShop;
UPDATE D SET MAKH_QUAY=G.MaQuay FROM dbo.GIAO_DICH_THANH_TOAN D JOIN #Gop G ON D.MAKH_QUAY=G.MaShop;
UPDATE D SET MAKH=G.MaQuay FROM dbo.DON_HANG_ONLINE D JOIN #Gop G ON D.MAKH=G.MaShop;
UPDATE D SET MAKH=G.MaQuay FROM dbo.DIA_CHI_KHACH_HANG D JOIN #Gop G ON D.MAKH=G.MaShop;
UPDATE D SET MAKH=G.MaQuay FROM dbo.GIO_HANG D JOIN #Gop G ON D.MAKH=G.MaShop;
UPDATE D SET MAKH=G.MaQuay FROM dbo.TIN_NHAN_HO_TRO D JOIN #Gop G ON D.MAKH=G.MaShop;
UPDATE D SET MAKH=G.MaQuay FROM dbo.PHIEU_BINH_CHON D JOIN #Gop G ON D.MAKH=G.MaShop;
UPDATE D SET MAKH=G.MaQuay FROM dbo.BOOKHUB_STOREFRONT_SESSION D JOIN #Gop G ON D.MAKH=G.MaShop;
UPDATE D SET MAKH=G.MaQuay FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN D JOIN #Gop G ON D.MAKH=G.MaShop;

INSERT dbo.LICH_SU_GOP_KHACH (MA_CU,MAKH) SELECT MaShop,MaQuay FROM #Gop;
-- Giải phóng email duy nhất trước khi chuyển mật khẩu. Dữ liệu tạm chỉ tồn tại trong batch.
DECLARE @TaiKhoan TABLE (Ma VARCHAR(20) PRIMARY KEY, HoTen NVARCHAR(150), SDT VARCHAR(15),
                          MatKhau VARCHAR(255), LanCuoi DATETIME2(3));
INSERT @TaiKhoan
SELECT G.MaQuay,S.HOTEN,S.SDT,S.MATKHAU_HASH,S.LAN_DANG_NHAP_CUOI
FROM #Gop G JOIN dbo.KHACH_HANG S ON S.MAKH=G.MaShop WHERE G.DaXacMinh=1;
UPDATE P SET MAKH_SHOP=NULL,EMAIL=LOWER(LTRIM(RTRIM(P.EMAIL))) FROM dbo.KHACH_HANG P JOIN #Gop G ON P.MAKH=G.MaQuay;
DELETE S FROM dbo.KHACH_HANG S JOIN #Gop G ON S.MAKH=G.MaShop;
IF @@ROWCOUNT<>(SELECT COUNT(*) FROM #Gop) THROW 51829,N'Chưa gộp đủ hồ sơ.',1;
ALTER TABLE dbo.KHACH_HANG DROP CONSTRAINT FK_KH_SHOP,CK_KH_QUAY;
UPDATE P SET HOTEN=T.HoTen, MATKHAU_HASH=T.MatKhau, EMAIL_DA_XAC_THUC=1, YEU_CAU_XAC_THUC_EMAIL=0,
       SDT=T.SDT,
       LAN_DANG_NHAP_CUOI=T.LanCuoi, NGAYCAPNHAT=SYSUTCDATETIME()
FROM dbo.KHACH_HANG P JOIN @TaiKhoan T ON T.Ma=P.MAKH;
ALTER TABLE dbo.KHACH_HANG DROP COLUMN MAKH_SHOP;
ALTER TABLE dbo.KHACH_HANG WITH CHECK ADD CONSTRAINT CK_KH_QUAY CHECK
    (TAO_TAI_QUAY=0 OR EMAIL IS NOT NULL OR SDT IS NOT NULL);
"""


def upgrade_sql():
    batches = list(object_batches(["vw_HoiVien", "sp_TaoHoaDon"]))
    batches.extend(section("sql_objects.sql", key) for key in (
        "POS_MEMBER", "CUSTOMER_REGISTRATION", "CUSTOMER_MANAGEMENT", "SHOP_ORDER_HISTORY"))
    return f"""-- BookHub #20–23. Dừng API, sao lưu và chọn CSDLQLNHASACH trong cửa sổ SSMS mới.
-- Nếu đã gộp ở #23, chạy lại tệp này để bỏ số quầy phụ và yêu cầu email khi tạo mới.
-- Đặt @ChiKiemTra=1 để chạy thử rồi hoàn tác. Mặc định 0 áp dụng thay đổi.
IF @@TRANCOUNT<>0 THROW 51818,N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.',1;
IF DB_NAME()<>N'CSDLQLNHASACH' OR COL_LENGTH('dbo.KHACH_HANG','TAO_TAI_QUAY') IS NULL
   OR COL_LENGTH('dbo.HOA_DON','MAKH') IS NULL OR COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','MAKH_QUAY') IS NULL
   OR OBJECT_ID('dbo.sp_HoiVienTaiQuay','P') IS NULL OR OBJECT_ID('dbo.vw_HoiVien','V') IS NULL
    THROW 51825,N'Cần nâng cấp xuất kho và hội viên tại quầy trước.',1;
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT, NOCOUNT ON;
DECLARE @ChiKiemTra BIT=0, @Tong BIGINT;
BEGIN TRY
    BEGIN TRANSACTION;
    SELECT @Tong=COUNT_BIG(*) FROM dbo.KHACH_HANG WITH (TABLOCKX,HOLDLOCK);
    CREATE TABLE #Gop (MaQuay VARCHAR(20) COLLATE DATABASE_DEFAULT, MaShop VARCHAR(20) COLLATE DATABASE_DEFAULT, DaXacMinh BIT);
    CREATE TABLE #Truoc (Ma VARCHAR(20) COLLATE DATABASE_DEFAULT PRIMARY KEY, SoDon BIGINT,
        Tien DECIMAL(38,2), Diem BIGINT, Hang INT, SoHoSo INT, HoaDon BIGINT, DonShop BIGINT);
{customer_schema()}
    IF COL_LENGTH('dbo.KHACH_HANG','MAKH_SHOP') IS NOT NULL
    BEGIN
{_compile([MERGE])}
    END;
    {customer_email_index()}
{_compile(batches)}
    -- Bản #23 đã chuyển giao dịch về cùng MAKH và lưu số Shop trong SDT.
    -- Chỉ bỏ số phụ sau khi thay các thủ tục đọc, ghi cột cũ.
    IF COL_LENGTH('dbo.KHACH_HANG','SDT_QUAY') IS NOT NULL
    BEGIN
        EXEC(N'ALTER TABLE dbo.KHACH_HANG DROP COLUMN SDT_QUAY;');
        PRINT N'Đã bỏ cột số điện thoại phụ. Số điện thoại chính và lịch sử mua hàng được giữ nguyên.';
    END;
    IF (SELECT COUNT_BIG(*) FROM dbo.KHACH_HANG)+(SELECT COUNT_BIG(*) FROM #Gop)<>@Tong
        THROW 51830,N'Số hồ sơ sau gộp không khớp.',1;
    IF EXISTS (SELECT 1 FROM #Truoc T LEFT JOIN dbo.vw_HoiVien V ON V.MAKH=T.Ma
        WHERE V.MAKH IS NULL OR V.SO_DON<>T.SoDon OR V.CHI_TIEU<>T.Tien OR V.DIEM<>T.Diem
          OR V.HANG<T.Hang OR (T.SoHoSo=1 AND V.HANG<>T.Hang)
          OR T.HoaDon<>(SELECT COUNT_BIG(*) FROM dbo.HOA_DON WHERE MAKH=T.Ma)
          OR T.DonShop<>(SELECT COUNT_BIG(*) FROM dbo.DON_HANG_ONLINE WHERE MAKH=T.Ma))
        THROW 51831,N'Lịch sử mua, chi tiêu, điểm hoặc hạng không khớp. Đã dừng gộp.',1;
    SELECT G.MaShop AS MA_CU,G.MaQuay AS MAKH,G.DaXacMinh AS DA_XAC_MINH,
           T.HoaDon AS HOA_DON,T.DonShop AS DON_ONLINE,V.CHI_TIEU,V.DIEM,V.HANG
    FROM #Gop G JOIN #Truoc T ON T.Ma=G.MaQuay JOIN dbo.vw_HoiVien V ON V.MAKH=T.Ma;
    DROP TABLE #Gop,#Truoc;
    IF @ChiKiemTra=1
    BEGIN
        ROLLBACK TRANSACTION;
        PRINT N'Đã chạy thử và hoàn tác toàn bộ thay đổi.';
    END
    ELSE
    BEGIN
        COMMIT TRANSACTION;
        PRINT N'Đã áp dụng nâng cấp hồ sơ khách hàng.';
    END;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
"""


if __name__ == "__main__":
    (DATABASE.parent / "BookHub-GopKhachHang.sql").write_text(upgrade_sql(), encoding="utf-8-sig")
