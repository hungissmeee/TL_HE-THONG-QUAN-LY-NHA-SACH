-- BookHub #20–23. Dừng API, sao lưu và chọn CSDLQLNHASACH trong cửa sổ SSMS mới.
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
IF COL_LENGTH('dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN','MATKHAU_CHO') IS NULL
    ALTER TABLE dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN ADD HOTEN_CHO NVARCHAR(150) NULL,
    SDT_CHO VARCHAR(15) NULL,
    MATKHAU_CHO VARCHAR(255) NULL;
IF OBJECT_ID('dbo.LICH_SU_GOP_KHACH','U') IS NULL
BEGIN
-- Chỉ phục vụ đối chiếu mã đã nghỉ và nhận diện lần đặt lại đơn cũ.
CREATE TABLE dbo.LICH_SU_GOP_KHACH (
    MA_CU VARCHAR(20) NOT NULL PRIMARY KEY,
    MAKH VARCHAR(20) NOT NULL UNIQUE REFERENCES dbo.KHACH_HANG(MAKH),
    NGAY_GOP DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
    CHECK (MA_CU<>MAKH)
);
END;
    IF COL_LENGTH('dbo.KHACH_HANG','MAKH_SHOP') IS NOT NULL
    BEGIN
EXEC(N'-- Chỉ ghép một hồ sơ tại quầy với một tài khoản Shop. Không suy đoán từ tên hoặc SĐT.
INSERT #Gop (MaQuay,MaShop,DaXacMinh)
SELECT P.MAKH,S.MAKH,S.EMAIL_DA_XAC_THUC
FROM dbo.KHACH_HANG P JOIN dbo.KHACH_HANG S
  ON LOWER(LTRIM(RTRIM(P.EMAIL))) COLLATE Latin1_General_100_BIN2=LOWER(LTRIM(RTRIM(S.EMAIL)))
WHERE P.TAO_TAI_QUAY=1 AND P.MATKHAU_HASH IS NULL AND NULLIF(LTRIM(RTRIM(P.EMAIL)),'''') IS NOT NULL
  AND S.TAO_TAI_QUAY=0 AND S.MATKHAU_HASH IS NOT NULL
  AND P.TRANGTHAI=''HOAT_DONG'' AND S.TRANGTHAI=''HOAT_DONG''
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
    THROW 51826,N''Có hồ sơ trùng, bị khóa hoặc liên kết không khớp. Hãy đối chiếu các mã trước khi gộp.'',1;
END;

-- Tài khoản chưa xác minh chỉ được chuyển yêu cầu đăng ký đang chờ, không chuyển quyền truy cập.
IF EXISTS (SELECT 1 FROM #Gop G WHERE G.DaXacMinh=0 AND (
    EXISTS (SELECT 1 FROM dbo.DON_HANG_ONLINE WHERE MAKH=G.MaShop)
    OR EXISTS (SELECT 1 FROM dbo.BOOKHUB_STOREFRONT_SESSION WHERE MAKH=G.MaShop)
    OR EXISTS (SELECT 1 FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN WHERE MAKH=G.MaShop AND MUC_DICH=''PASSWORD_RESET'')
    OR EXISTS (SELECT 1 FROM dbo.DIA_CHI_KHACH_HANG WHERE MAKH=G.MaShop)
    OR EXISTS (SELECT 1 FROM dbo.GIO_HANG WHERE MAKH=G.MaShop)
    OR EXISTS (SELECT 1 FROM dbo.PHIEU_BINH_CHON WHERE MAKH=G.MaShop)
    OR EXISTS (SELECT 1 FROM dbo.TIN_NHAN_HO_TRO WHERE MAKH=G.MaShop)))
    THROW 51827,N''Tài khoản chưa xác minh có hoạt động trực tuyến. Cần đối chiếu thủ công.'',1;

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
    THROW 51828,N''Không đọc được đủ số liệu hội viên trước khi gộp.'',1;

UPDATE T SET HOTEN_CHO=S.HOTEN,SDT_CHO=S.SDT,MATKHAU_CHO=S.MATKHAU_HASH
FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN T JOIN #Gop G ON G.MaShop=T.MAKH
JOIN dbo.KHACH_HANG S ON S.MAKH=G.MaShop
WHERE G.DaXacMinh=0 AND T.MUC_DICH=''EMAIL_VERIFY'' AND T.NGAY_SU_DUNG IS NULL;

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
IF @@ROWCOUNT<>(SELECT COUNT(*) FROM #Gop) THROW 51829,N''Chưa gộp đủ hồ sơ.'',1;
ALTER TABLE dbo.KHACH_HANG DROP CONSTRAINT FK_KH_SHOP,CK_KH_QUAY;
UPDATE P SET HOTEN=T.HoTen, MATKHAU_HASH=T.MatKhau, EMAIL_DA_XAC_THUC=1, YEU_CAU_XAC_THUC_EMAIL=0,
       SDT=T.SDT,
       LAN_DANG_NHAP_CUOI=T.LanCuoi, NGAYCAPNHAT=SYSUTCDATETIME()
FROM dbo.KHACH_HANG P JOIN @TaiKhoan T ON T.Ma=P.MAKH;
ALTER TABLE dbo.KHACH_HANG DROP COLUMN MAKH_SHOP;
ALTER TABLE dbo.KHACH_HANG WITH CHECK ADD CONSTRAINT CK_KH_QUAY CHECK
    (TAO_TAI_QUAY=0 OR EMAIL IS NOT NULL OR SDT IS NOT NULL);');
    END;
    EXEC(N'CREATE UNIQUE INDEX UX_KHACH_HANG_ACCOUNT_EMAIL ON dbo.KHACH_HANG(EMAIL)
           WHERE EMAIL IS NOT NULL WITH (DROP_EXISTING=ON);');
EXEC(N'CREATE OR ALTER VIEW dbo.vw_HoiVien AS
WITH Ky AS (
    -- So sánh theo cùng độ chính xác mili giây với VAN_DON, kể cả ngay sau khi giao.
    SELECT YEAR(DATEADD(HOUR,7,T.HIEN_TAI)) AS NAM, T.HIEN_TAI
    FROM (VALUES (CONVERT(datetime2(3),SYSUTCDATETIME()))) T(HIEN_TAI)
), TheoKenh AS (
    -- Mốc giao thành công tính theo năm dương lịch ở Việt Nam, đơn hàng lưu UTC.
    SELECT D.MAKH, COUNT_BIG(DISTINCT D.MADH) AS SO_DON, MAX(V.NGAY_GIAO_THANH_CONG) AS LAN_CUOI,
           SUM(C.DONGIA*C.SOLUONG-C.TIEN_GIAM) AS CHI_TIEU
    FROM dbo.DON_HANG_ONLINE D JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=D.MADH
    CROSS JOIN Ky
    CROSS APPLY (
        SELECT TOP (1) TRANGTHAI, NGAY_GIAO_THANH_CONG
        FROM dbo.VAN_DON WHERE MADH=D.MADH ORDER BY NGAYTAO DESC,MAVD DESC
    ) V
    WHERE D.MAKH IS NOT NULL AND D.TRANGTHAI IN (''DA_GIAO'',''DA_HOAN_TAT'')
      AND V.TRANGTHAI=''GIAO_THANH_CONG''
      AND V.NGAY_GIAO_THANH_CONG>=DATEADD(HOUR,-7,CONVERT(datetime2,DATEFROMPARTS(Ky.NAM,1,1)))
      AND V.NGAY_GIAO_THANH_CONG<=Ky.HIEN_TAI
      AND D.TRANGTHAI_THANH_TOAN IN (''THANH_CONG'',''COD_DA_THU'')
      AND NOT EXISTS (SELECT 1 FROM dbo.BIEN_BAN_TRA_ONLINE B WHERE B.MADH=D.MADH)
      AND NOT EXISTS (SELECT 1 FROM dbo.HOAN_TIEN_ONLINE H WHERE H.MADH=D.MADH)
    GROUP BY D.MAKH
    UNION ALL
    -- Mỗi hóa đơn hợp lệ tính một lần. Hàng đổi ngang không làm giảm chi tiêu.
    SELECT H.MAKH,COUNT_BIG(*),DATEADD(HOUR,-7,MAX(H.NGAYLAP)),
           SUM(T.TIEN)
    FROM dbo.vw_DanhSachHoaDon H
    CROSS JOIN Ky
    OUTER APPLY (SELECT SUM(D.TONG_TIEN_HOAN) AS HOAN FROM dbo.PHIEU_DOI_TRA D WHERE D.MAHD=H.MAHD) R
    CROSS APPLY (VALUES (CONVERT(decimal(28,2),H.TONG_THANH_TOAN)-CONVERT(decimal(28,2),COALESCE(R.HOAN,0)))) T(TIEN)
    WHERE H.MAKH IS NOT NULL AND H.TRANGTHAI=1 AND T.TIEN>0 AND H.NGAYLAP>=DATEFROMPARTS(Ky.NAM,1,1)
      AND H.NGAYLAP<=CONVERT(datetime,DATEADD(HOUR,7,Ky.HIEN_TAI))
    GROUP BY H.MAKH
), Mua AS (
    SELECT MAKH,SUM(SO_DON) AS SO_DON,MAX(LAN_CUOI) AS LAN_CUOI,SUM(CHI_TIEU) AS CHI_TIEU
    FROM TheoKenh GROUP BY MAKH
)
SELECT K.MAKH, COALESCE(M.SO_DON,0) AS SO_DON, COALESCE(M.CHI_TIEU,0) AS CHI_TIEU,
       DATEADD(HOUR,7,M.LAN_CUOI) AS LAN_CUOI,
       CAST(FLOOR(COALESCE(M.CHI_TIEU,0)/10000) AS BIGINT) AS DIEM, R.HANG,
       CASE R.HANG WHEN 1 THEN 100 WHEN 2 THEN 300 WHEN 3 THEN 1500 END AS MOC_TIEP,
       Ky.NAM, CASE R.HANG WHEN 1 THEN 5 WHEN 2 THEN 15 WHEN 3 THEN 75 END AS MOC_DON,
       CASE R.HANG WHEN 1 THEN 1000000 WHEN 2 THEN 3000000 WHEN 3 THEN 15000000 END AS MOC_TIEN
FROM dbo.KHACH_HANG K LEFT JOIN Mua M ON M.MAKH=K.MAKH CROSS JOIN Ky
CROSS APPLY (VALUES (CASE WHEN M.SO_DON>=75 AND M.CHI_TIEU>=15000000 THEN 4
                          WHEN M.SO_DON>=15 AND M.CHI_TIEU>=3000000 THEN 3
                          WHEN M.SO_DON>=5 AND M.CHI_TIEU>=1000000 THEN 2 ELSE 1 END)) R(HANG)
WHERE K.TRANGTHAI=''HOAT_DONG'' AND (K.MATKHAU_HASH IS NOT NULL OR K.TAO_TAI_QUAY=1);');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_TaoHoaDon
    @MANV VARCHAR(20) = NULL,
    @MACA INT = NULL,
    @TIENKHACHDUA DECIMAL(15,2),
    @MAKM VARCHAR(32) = NULL,
    @ChiTietJson NVARCHAR(MAX),
    @PhuongThuc VARCHAR(20) = ''TIEN_MAT'',
    @MAKH VARCHAR(20) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF @PhuongThuc IS NULL OR @PhuongThuc NOT IN (''TIEN_MAT'',''CHUYEN_KHOAN'',''VNPAY'')
            THROW 51132, N''Hình thức thanh toán không hợp lệ.'', 1;

        IF ISJSON(@ChiTietJson) <> 1
            THROW 51101, N''Danh sách chi tiết hóa đơn không phải JSON hợp lệ.'', 1;

        DECLARE @Login SYSNAME = ORIGINAL_LOGIN();
        DECLARE @IsAdmin BIT = CASE WHEN LOWER(@Login) = N''admin'' THEN 1 ELSE 0 END;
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
            MASP VARCHAR(20) ''$.product_code'',
            SOLUONG INT ''$.quantity'',
            DONGIA DECIMAL(15,2) ''$.price'',
            VAT DECIMAL(5,2) ''$.vat''
        );

        IF NOT EXISTS (SELECT 1 FROM @Items)
            THROW 51102, N''Hóa đơn phải có ít nhất một sản phẩm.'', 1;

        IF (SELECT COUNT(*) FROM @Items) <> (SELECT COUNT(*) FROM OPENJSON(@ChiTietJson))
            THROW 51103, N''Chi tiết hóa đơn bị trùng mã hoặc thiếu dữ liệu.'', 1;

        IF EXISTS (
            SELECT 1 FROM @Items
            WHERE SOLUONG <= 0 OR DONGIA <= 0 OR VAT < 0 OR VAT > 100
        )
            THROW 51104, N''Số lượng, đơn giá hoặc VAT trong chi tiết hóa đơn không hợp lệ.'', 1;

        IF @TIENKHACHDUA IS NULL OR @TIENKHACHDUA < 0
            THROW 51105, N''Tiền khách đưa không hợp lệ.'', 1;

        IF @IsAdmin = 1
        BEGIN
            IF @MANV IS NOT NULL AND LOWER(@MANV) <> N''admin''
                THROW 51106, N''Tài khoản Admin không được lập hóa đơn dưới mã nhân viên khác.'', 1;
            SET @MANV = CASE WHEN @MANV IS NULL THEN NULL ELSE ''admin'' END;
            SET @MACA = NULL;
        END
        ELSE
        BEGIN
            IF LOWER(@Login) <> LOWER(COALESCE(@MANV, ''''))
                THROW 51107, N''Tài khoản SQL Server không khớp với nhân viên lập hóa đơn.'', 1;

            IF NOT (
                IS_ROLEMEMBER(N''rl_ThuNgan'') = 1
                OR IS_ROLEMEMBER(N''rl_QuanLy'') = 1
            )
                THROW 51108, N''Tài khoản không có quyền lập hóa đơn.'', 1;

            IF NOT EXISTS (
                SELECT 1 FROM dbo.NHAN_VIEN
                WHERE MANV = @MANV
                  AND VAITRO IN (N''Thu ngân'', N''Quản lý'')
            )
                THROW 51109, N''Hồ sơ nhân viên không có vai trò lập hóa đơn.'', 1;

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
                THROW 51110, N''Nhân viên chưa đăng ký ca đang diễn ra hoặc ca đã được chốt.'', 1;
        END;

        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N''BookHubOnline:StockReservation'',
            @LockMode = ''Exclusive'', @LockOwner = ''Transaction'', @LockTimeout = 10000;
        IF @CodeLockResult < 0
            THROW 51130, N''Kho đang có giao dịch khác. Vui lòng thử lại.'', 1;

        IF @MAKH IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM dbo.KHACH_HANG WITH (HOLDLOCK)
            WHERE MAKH=@MAKH AND TRANGTHAI=''HOAT_DONG''
              AND (MATKHAU_HASH IS NOT NULL OR TAO_TAI_QUAY=1))
            THROW 51136,N''Hồ sơ hội viên đã thay đổi. Hãy tra lại thông tin khách hàng.'',1;

        IF @PhuongThuc <> ''VNPAY''
            EXEC dbo.sp_CapMaHoaDon @MAHD OUTPUT;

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
            THROW 51111, N''Sản phẩm không còn hoạt động hoặc giá bán/VAT đã thay đổi. Hãy tải lại giỏ hàng.'', 1;

        IF @MAKM IS NOT NULL
        BEGIN
            SELECT @TyLeGiam = TYLEGIAM, @DonToiThieu = DON_TOI_THIEU
            FROM dbo.CHUONG_TRINH_KM WITH (UPDLOCK, HOLDLOCK)
            WHERE MAKM = @MAKM AND PHAM_VI IN (''pos'',''both'')
              AND IS_DELETED = 0
              AND DATEADD(HOUR,7,SYSUTCDATETIME()) BETWEEN NGAYBD AND NGAYKT;

            IF @TyLeGiam IS NULL
                THROW 51112, N''Khuyến mãi không tồn tại, đã ngừng hoặc hết hạn.'', 1;
        END
        ELSE
            SET @TyLeGiam = 0;

        SELECT @TienHang = SUM(CAST(DONGIA * SOLUONG AS DECIMAL(28,2)))
        FROM @Items;

        IF @TienHang < @DonToiThieu
            THROW 51131, N''Tiền hàng chưa đạt giá trị tối thiểu của khuyến mãi.'', 1;

        SET @TienGiam = ROUND(@TienHang * COALESCE(@TyLeGiam, 0) / 100.0, 2);
        SET @TongThanhToan = @TienHang - @TienGiam;

        IF @TIENKHACHDUA < @TongThanhToan
            THROW 51113, N''Tiền khách đưa không đủ thanh toán hóa đơn.'', 1;

        IF @PhuongThuc <> ''TIEN_MAT'' AND (@TIENKHACHDUA <> @TongThanhToan OR @TongThanhToan <= 0)
            THROW 51133, N''Số tiền chuyển khoản phải bằng tổng thanh toán và lớn hơn 0.'', 1;

        IF @PhuongThuc = ''VNPAY''
        BEGIN
            IF EXISTS (
                SELECT 1 FROM @Items I JOIN dbo.SAN_PHAM S ON S.MASP=I.MASP
                LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP=I.MASP
                WHERE S.SLTON-COALESCE(H.GIU,0)<I.SOLUONG
            )
                THROW 51134, N''Không đủ tồn kho để giữ hàng chờ VNPAY.'', 1;
            DECLARE @Tao DATETIME2(3)=SYSUTCDATETIME(), @Han DATETIME2(3);
            SET @Han=DATEADD(MINUTE,15,@Tao);
            IF @MACA IS NOT NULL
            BEGIN
                DECLARE @Giay INT=(SELECT DATEDIFF(SECOND,SYSDATETIME(),EndAt)
                    FROM dbo.vw_ThongTinCaLamViec WHERE MACA=@MACA AND TMCUOICA IS NULL);
                IF ISNULL(@Giay,0)<60
                    THROW 51135, N''Ca sắp kết thúc. Không đủ thời gian thanh toán VNPAY.'', 1;
                IF @Giay<900 SET @Han=DATEADD(SECOND,@Giay,@Tao);
            END;
            DECLARE @Ref VARCHAR(23)=''POS''+LEFT(REPLACE(CONVERT(VARCHAR(36),NEWID()),''-'',''''),20);
            INSERT dbo.vw_VnpayQuay
                (THAM_CHIEU,PHUONG_THUC,TAI_KHOAN,MANV,MACA,MAKM,TYLEGIAM,SOTIEN,NGAY_TAO,HAN_GIU,MAKH_QUAY)
            VALUES (@Ref,''VNPAY'',@Login,@MANV,@MACA,@MAKM,@TyLeGiam,@TongThanhToan,@Tao,@Han,@MAKH);
            DECLARE @MaTT BIGINT=SCOPE_IDENTITY();
            INSERT dbo.CHI_TIET_VNPAY_QUAY (MATT,MASP,SOLUONG,DONGIA,VAT)
            SELECT @MaTT,MASP,SOLUONG,DONGIA,VAT FROM @Items;
            COMMIT TRANSACTION;
            SELECT @Ref, @TongThanhToan, @Tao, @Han;
            RETURN;
        END;

        INSERT INTO dbo.HOA_DON
            (MAHD, NGAYLAP, TIENKHACHDUA, TRANGTHAI, MANV, MAKM, MACA, PHUONG_THUC, MAKH)
        VALUES
            (@MAHD, SYSDATETIME(), @TIENKHACHDUA, 1, @MANV, @MAKM, @MACA, @PhuongThuc, @MAKH);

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
END;');
EXEC(N'-- Chỉ áp dụng khi tạo, để các hồ sơ quầy cũ thiếu email vẫn dùng được.
CREATE OR ALTER TRIGGER dbo.trg_KhachHang_EmailTaiQuay ON dbo.KHACH_HANG
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted WHERE TAO_TAI_QUAY=1 AND NULLIF(LTRIM(RTRIM(EMAIL)),'''') IS NULL)
        THROW 51832,N''Cần email để tạo hồ sơ tại quầy.'',1;
END;');
EXEC(N'-- Chỉ tra khớp toàn bộ thông tin. Không cấp cho thu ngân quyền đọc danh sách khách hàng.
CREATE OR ALTER PROCEDURE dbo.sp_HoiVienTaiQuay
    @Email VARCHAR(254)=NULL, @SDT VARCHAR(15)=NULL, @HoTen NVARCHAR(150)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),'''');
    SET @SDT=NULLIF(LTRIM(RTRIM(@SDT)),'''');
    IF @HoTen IS NOT NULL AND (@Email IS NULL OR @Email NOT LIKE ''_%@_%._%'' OR @Email LIKE ''%@%@%'' OR @Email LIKE ''% %'')
        THROW 51832,N''Cần email hợp lệ để tạo hồ sơ tại quầy.'',1;
    IF @Email IS NULL AND @SDT IS NULL THROW 51811,N''Cần số điện thoại hoặc email.'',1;
    DECLARE @Ma VARCHAR(20), @Khoa INT, @QuocTe VARCHAR(15);
    IF LEN(@SDT)=10 AND LEFT(@SDT,1)=''0'' SET @QuocTe=''+84''+RIGHT(@SDT,9);
    DECLARE @Tim TABLE(MAKH VARCHAR(20) PRIMARY KEY);
    BEGIN TRY
        BEGIN TRANSACTION;
        IF @HoTen IS NOT NULL
        BEGIN
            EXEC @Khoa=sys.sp_getapplock @Resource=N''BookHub:NewCounterMember'',
                @LockMode=''Exclusive'',@LockOwner=''Transaction'',@LockTimeout=10000;
            IF @Khoa<0 THROW 51812,N''Đang tạo hồ sơ khác. Hãy thử lại.'',1;
        END;
        INSERT @Tim
        SELECT K.MAKH
        FROM dbo.KHACH_HANG K WITH (HOLDLOCK)
        WHERE (K.TAO_TAI_QUAY=1 OR K.MATKHAU_HASH IS NOT NULL)
          AND (K.EMAIL=@Email OR K.SDT IN (@SDT,@QuocTe));
        IF (SELECT COUNT(*) FROM @Tim)>1
            THROW 51813,N''Có nhiều hồ sơ phù hợp. Hãy tra riêng bằng email của khách.'',1;
        SELECT @Ma=MAKH FROM @Tim;
        IF @Ma IS NOT NULL AND @HoTen IS NOT NULL
            THROW 51814,N''Thông tin này đã có hồ sơ. Hãy tra lại trước khi tích điểm.'',1;
        IF @Ma IS NOT NULL AND NOT EXISTS (SELECT 1 FROM dbo.KHACH_HANG WHERE MAKH=@Ma AND TRANGTHAI=''HOAT_DONG'')
            THROW 51815,N''Hồ sơ khách hàng đã bị khóa hoặc ngừng hoạt động.'',1;
        IF @Ma IS NULL AND @HoTen IS NOT NULL
        BEGIN
            IF LEN(LTRIM(@HoTen))<2 THROW 51816,N''Vui lòng nhập họ tên khách hàng.'',1;
            SET @Ma=''KH''+LEFT(REPLACE(CONVERT(VARCHAR(36),NEWID()),''-'',''''),18);
            INSERT dbo.KHACH_HANG (MAKH,HOTEN,EMAIL,SDT,TAO_TAI_QUAY) VALUES (@Ma,@HoTen,@Email,@SDT,1);
        END;
        COMMIT TRANSACTION;
        SELECT K.MAKH,K.HOTEN,V.HANG,V.SO_DON,V.CHI_TIEU
        FROM dbo.KHACH_HANG K JOIN dbo.vw_HoiVien V ON V.MAKH=K.MAKH WHERE K.MAKH=@Ma;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;');
EXEC(N'GRANT EXECUTE ON dbo.sp_HoiVienTaiQuay TO rl_ThuNgan,rl_QuanLy;');
EXEC(N'-- Đăng ký và gửi lại cùng khóa hồ sơ với tạo tại quầy. Không cấp quyền UPDATE bảng khách.
CREATE OR ALTER PROCEDURE dbo.sp_DangKyKhachHang
    @Email NVARCHAR(254), @Token CHAR(64),
    @HoTen NVARCHAR(150)=NULL, @SDT VARCHAR(15)=NULL, @MatKhau VARCHAR(255)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET @Email=LOWER(LTRIM(RTRIM(@Email)));
    IF NULLIF(@Email,'''') IS NULL OR @Token IS NULL OR LEN(@Token)<>64
        OR (@MatKhau IS NOT NULL AND (LEN(@MatKhau)=0 OR NULLIF(@HoTen,N'''') IS NULL OR NULLIF(@SDT,'''') IS NULL))
        THROW 53665,N''Thông tin đăng ký không đầy đủ.'',1;
    -- Tránh gửi liên kết xác minh cho địa chỉ khác do collation hoặc chuyển mã VARCHAR.
    DECLARE @EmailLuu VARCHAR(254)=@Email;
    IF @EmailLuu COLLATE Latin1_General_100_BIN2<>@Email
    BEGIN
        SELECT ''conflict'' AS KET_QUA;
        RETURN;
    END;
    DECLARE @Ma VARCHAR(20), @Khoa INT, @TaiQuay BIT, @TaiKhoan BIT, @Cho BIT,
            @TrangThai VARCHAR(20), @KetQua VARCHAR(10), @BayGio DATETIME2(3)=SYSUTCDATETIME();
    BEGIN TRY
        BEGIN TRANSACTION;
        EXEC @Khoa=sys.sp_getapplock @Resource=N''BookHub:NewCounterMember'',
            @LockMode=''Exclusive'',@LockOwner=''Transaction'',@LockTimeout=10000;
        IF @Khoa<0 THROW 51812,N''Đang tạo hồ sơ khác. Hãy thử lại.'',1;
        SELECT @Ma=MAKH,@TaiQuay=TAO_TAI_QUAY,@TrangThai=TRANGTHAI,
               @TaiKhoan=CASE WHEN MATKHAU_HASH IS NULL THEN 0 ELSE 1 END,@Cho=YEU_CAU_XAC_THUC_EMAIL
        FROM dbo.KHACH_HANG WITH (UPDLOCK,HOLDLOCK) WHERE EMAIL=@EmailLuu
          AND LOWER(EMAIL) COLLATE Latin1_General_100_BIN2=@Email;

        IF @Ma IS NULL AND @MatKhau IS NULL SET @KetQua=''skip'';
        ELSE IF @Ma IS NULL
        BEGIN
            SET @Ma=''KH''+LEFT(REPLACE(CONVERT(VARCHAR(36),NEWID()),''-'',''''),18);
            INSERT dbo.KHACH_HANG (MAKH,HOTEN,EMAIL,SDT,MATKHAU_HASH,YEU_CAU_XAC_THUC_EMAIL)
                VALUES (@Ma,@HoTen,@Email,@SDT,@MatKhau,1);
            EXEC dbo.sp_TaoTokenKhachHang @Ma,@Token,''EMAIL_VERIFY'',1800;
            SET @KetQua=''created'';
        END
        ELSE IF @TrangThai<>''HOAT_DONG'' SET @KetQua=''inactive'';
        ELSE IF @TaiKhoan=1 AND @Cho=1
        BEGIN
            EXEC dbo.sp_TaoTokenKhachHang @Ma,@Token,''EMAIL_VERIFY'',1800;
            SET @KetQua=''resent'';
        END
        ELSE IF @TaiKhoan=1 SET @KetQua=''exists'';
        ELSE IF @TaiQuay=0 SET @KetQua=''conflict'';
        ELSE IF @MatKhau IS NULL
        BEGIN
            -- Gửi lại chỉ thay liên kết của một lần đăng ký đang chờ.
            UPDATE dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
            SET TOKEN_HASH=@Token, NGAY_TAO=@BayGio, NGAY_HET_HAN=DATEADD(MINUTE,30,@BayGio)
            WHERE MAKH=@Ma AND MUC_DICH=''EMAIL_VERIFY'' AND NGAY_SU_DUNG IS NULL AND MATKHAU_CHO IS NOT NULL;
            SET @KetQua=CASE WHEN @@ROWCOUNT=1 THEN ''resent'' ELSE ''skip'' END;
        END
        ELSE
        BEGIN
            -- Chưa xác minh thì không thay tên, số điện thoại hoặc mật khẩu trên hồ sơ quầy.
            DELETE dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
            WHERE MAKH=@Ma AND MUC_DICH=''EMAIL_VERIFY'' AND NGAY_SU_DUNG IS NULL;
            INSERT dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
                (MAKH,TOKEN_HASH,MUC_DICH,NGAY_TAO,NGAY_HET_HAN,HOTEN_CHO,SDT_CHO,MATKHAU_CHO)
            VALUES (@Ma,@Token,''EMAIL_VERIFY'',@BayGio,DATEADD(MINUTE,30,@BayGio),@HoTen,@SDT,@MatKhau);
            SET @KetQua=''created'';
        END;
        COMMIT TRANSACTION;
        SELECT @KetQua AS KET_QUA;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;');
EXEC(N'GRANT EXECUTE ON dbo.sp_DangKyKhachHang TO rl_OnlineStoreApi;
GRANT SELECT (MAKH,MA_CU) ON dbo.LICH_SU_GOP_KHACH TO rl_OnlineStoreApi;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_XacThucEmailKhachHang
    @TOKEN_HASH CHAR(64)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @Ma VARCHAR(20), @HoTen NVARCHAR(150), @SDT VARCHAR(15), @MatKhau VARCHAR(255);

    BEGIN TRY
        BEGIN TRANSACTION;
        -- Cùng thứ tự khóa với đăng ký và gửi lại. Kiểm tra lại token sau khi khóa hồ sơ.
        SELECT @Ma=MAKH FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
        WHERE TOKEN_HASH=@TOKEN_HASH AND MUC_DICH=''EMAIL_VERIFY'';
        IF NOT EXISTS (SELECT 1 FROM dbo.KHACH_HANG WITH (UPDLOCK,HOLDLOCK) WHERE MAKH=@Ma)
            THROW 53658, N''Token xác minh không hợp lệ hoặc đã hết hạn.'', 1;

        SELECT @HoTen=HOTEN_CHO,@SDT=SDT_CHO,@MatKhau=MATKHAU_CHO
        FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN WITH (UPDLOCK,HOLDLOCK)
        WHERE MAKH=@Ma AND TOKEN_HASH=@TOKEN_HASH AND MUC_DICH=''EMAIL_VERIFY''
          AND NGAY_SU_DUNG IS NULL AND NGAY_HET_HAN>SYSUTCDATETIME();
        IF @@ROWCOUNT<>1 THROW 53658, N''Token xác minh không hợp lệ hoặc đã hết hạn.'', 1;

        UPDATE dbo.KHACH_HANG
        SET EMAIL_DA_XAC_THUC=1,YEU_CAU_XAC_THUC_EMAIL=0,NGAYCAPNHAT=SYSUTCDATETIME(),
            MATKHAU_HASH=COALESCE(@MatKhau,MATKHAU_HASH), HOTEN=COALESCE(@HoTen,HOTEN),
            SDT=CASE WHEN @MatKhau IS NOT NULL THEN @SDT ELSE SDT END
        WHERE MAKH=@Ma AND TRANGTHAI=''HOAT_DONG'' AND EMAIL_DA_XAC_THUC=0 AND
            ((@MatKhau IS NULL AND MATKHAU_HASH IS NOT NULL AND YEU_CAU_XAC_THUC_EMAIL=1)
             OR (@MatKhau IS NOT NULL AND TAO_TAI_QUAY=1 AND MATKHAU_HASH IS NULL));
        IF @@ROWCOUNT<>1 THROW 53659, N''Tài khoản khách hàng không còn hoạt động.'', 1;

        UPDATE dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN
        SET NGAY_SU_DUNG=SYSUTCDATETIME(),HOTEN_CHO=NULL,SDT_CHO=NULL,MATKHAU_CHO=NULL
        WHERE TOKEN_HASH=@TOKEN_HASH AND NGAY_SU_DUNG IS NULL;
        IF @@ROWCOUNT<>1 THROW 53663,N''Token xác minh đã được sử dụng.'',1;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;');
EXEC(N'-- Trạng thái và số tiền hóa đơn dùng chung cho lịch sử trên Shop và trang Khách hàng.
CREATE OR ALTER VIEW dbo.vw_HoaDonHoiVien AS
SELECT D.MAKH,D.MAHD,D.NGAYLAP,
       CASE WHEN D.TRANGTHAI=0 THEN ''DA_HUY'' WHEN T.HOAN>0 AND T.CON_LAI<=0 THEN ''DA_HOAN_TIEN''
            WHEN T.HOAN>0 THEN ''HOAN_MOT_PHAN'' WHEN R.SO_PHIEU>0 THEN ''DA_DOI'' ELSE ''DA_THANH_TOAN'' END AS TRANGTHAI,
       CASE WHEN D.THAM_CHIEU IS NOT NULL THEN ''VNPAY'' ELSE D.PHUONG_THUC END AS PHUONG_THUC,
       D.TIEN_HANG,D.TONG_THANH_TOAN,D.TIEN_GIAM,T.HOAN,T.CON_LAI
FROM dbo.vw_DanhSachHoaDon D
OUTER APPLY (SELECT SUM(P.TONG_TIEN_HOAN) AS HOAN,COUNT(*) AS SO_PHIEU
             FROM dbo.PHIEU_DOI_TRA P WHERE P.MAHD=D.MAHD) R
CROSS APPLY (VALUES (COALESCE(R.HOAN,0),
    CONVERT(decimal(28,2),D.TONG_THANH_TOAN)-CONVERT(decimal(28,2),COALESCE(R.HOAN,0)))) T(HOAN,CON_LAI)
WHERE D.MAKH IS NOT NULL;');
EXEC(N'-- Chỉ hai thủ tục đọc được cấp quyền. Mỗi khách có một hồ sơ.
CREATE OR ALTER VIEW dbo.vw_KhachHangQuanLy AS
SELECT K.MAKH,K.HOTEN,K.SDT,K.EMAIL,K.TRANGTHAI,K.TAO_TAI_QUAY,
       V.HANG,V.SO_DON,V.CHI_TIEU,V.LAN_CUOI,V.MOC_DON,V.MOC_TIEN,
       COALESCE(V.NAM,YEAR(DATEADD(HOUR,7,SYSUTCDATETIME()))) AS NAM
FROM dbo.KHACH_HANG K LEFT JOIN dbo.vw_HoiVien V ON V.MAKH=K.MAKH;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_DanhSachKhachHang
    @TuKhoa NVARCHAR(254)=N'''', @Hang INT=0, @SapXep VARCHAR(10)=''recent'',
    @BoQua INT=0, @Lay INT=20
AS
BEGIN
    SET NOCOUNT ON;
    IF @Hang NOT BETWEEN 0 AND 4 OR @BoQua<0 OR @Lay NOT BETWEEN 1 AND 50
        OR @SapXep NOT IN (''recent'',''spend'',''orders'',''name'')
        THROW 51820,N''Bộ lọc khách hàng không hợp lệ.'',1;
    SET @TuKhoa=LTRIM(RTRIM(@TuKhoa));
    DECLARE @SDT NVARCHAR(254)=REPLACE(REPLACE(REPLACE(@TuKhoa,'' '',''''),''-'',''''),''.'','''');
    IF LEFT(@SDT,3)=''+84'' SET @SDT=STUFF(@SDT,1,3,''0'');
    IF @SDT=N'''' OR @SDT LIKE ''%[^0-9]%'' SET @SDT=NULL;

    SELECT K.*, COUNT_BIG(*) OVER() AS TONG
    FROM dbo.vw_KhachHangQuanLy K
    WHERE (@Hang=0 OR K.HANG=@Hang) AND (@TuKhoa=N''''
        OR CHARINDEX(@TuKhoa,K.HOTEN COLLATE Vietnamese_CI_AI)>0
        OR CHARINDEX(@TuKhoa,K.MAKH)>0 OR CHARINDEX(@TuKhoa,K.EMAIL)>0
        OR CHARINDEX(@TuKhoa,K.SDT)>0 OR CHARINDEX(@SDT,REPLACE(K.SDT,''+84'',''0''))>0
        OR EXISTS (SELECT 1 FROM dbo.LICH_SU_GOP_KHACH L WHERE L.MAKH=K.MAKH AND CHARINDEX(@TuKhoa,L.MA_CU)>0))
    ORDER BY CASE WHEN @SapXep=''recent'' THEN K.LAN_CUOI END DESC,
             CASE WHEN @SapXep=''spend'' THEN K.CHI_TIEU END DESC,
             CASE WHEN @SapXep=''orders'' THEN K.SO_DON END DESC,
             K.HOTEN COLLATE Vietnamese_CI_AS, K.MAKH
    OFFSET @BoQua ROWS FETCH NEXT @Lay ROWS ONLY;
END;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_LichSuMuaHangKhach
    @MaKH VARCHAR(20), @Kenh VARCHAR(10)=''all'', @TinhHang BIT=0, @BoQua INT=0, @Lay INT=10
AS
BEGIN
    SET NOCOUNT ON;
    IF @Kenh NOT IN (''all'',''online'',''pos'') OR @BoQua<0 OR @Lay NOT BETWEEN 1 AND 50
        THROW 51821,N''Bộ lọc lịch sử mua hàng không hợp lệ.'',1;

    DECLARE @Khach VARCHAR(20), @UTC datetime2(3)=SYSUTCDATETIME();
    SELECT @Khach=MAKH FROM dbo.LICH_SU_GOP_KHACH WHERE MA_CU=@MaKH;
    SET @Khach=COALESCE(@Khach,@MaKH);
    DECLARE @DauNam DATE=DATEFROMPARTS(YEAR(DATEADD(HOUR,7,@UTC)),1,1);
    SELECT * FROM dbo.vw_KhachHangQuanLy WHERE MAKH=@Khach;
    IF @@ROWCOUNT=0 RETURN;

    -- Xếp theo thời điểm mua. Riêng điều kiện xét hạng Shop dùng ngày giao như vw_HoiVien.
    ;WITH Mua AS (
        SELECT ''online'' AS KENH,D.MADH AS MA,DATEADD(HOUR,7,D.NGAYDAT) AS NGAY,
               COALESCE(R.TRANGTHAI,D.TRANGTHAI) AS TRANGTHAI,
               COALESCE(R.THANH_TOAN,D.TRANGTHAI_THANH_TOAN) AS THANH_TOAN,
               T.TONG_THANH_TOAN AS TONG_TIEN,T.TIEN_GIAM AS GIAM,D.PHI_VAN_CHUYEN AS PHI,
               COALESCE(H.SO_TIEN,0) AS HOAN,DATEADD(HOUR,7,G.GIAO_UTC) AS NGAY_GIAO,
               CASE WHEN G.GIAO_UTC>=DATEADD(HOUR,-7,CONVERT(datetime2,@DauNam)) AND G.GIAO_UTC<=@UTC
                       AND D.TRANGTHAI_THANH_TOAN IN (''THANH_CONG'',''COD_DA_THU'')
                       AND B.MADH IS NULL AND H.MADH IS NULL
                    THEN T.TIEN_HANG-T.TIEN_GIAM END AS XET_HANG
        FROM dbo.DON_HANG_ONLINE D
        JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH=D.MADH
        LEFT JOIN dbo.vw_DonGiaoBaoCao G ON G.MADH=D.MADH
        LEFT JOIN dbo.vw_TrangThaiTraOnline R ON R.MADH=D.MADH
        LEFT JOIN dbo.BIEN_BAN_TRA_ONLINE B ON B.MADH=D.MADH
        LEFT JOIN dbo.HOAN_TIEN_ONLINE H ON H.MADH=D.MADH
        WHERE D.MAKH=@Khach AND @Kenh IN (''all'',''online'')
        UNION ALL
        SELECT ''pos'',D.MAHD,D.NGAYLAP,D.TRANGTHAI,D.PHUONG_THUC,
               D.TONG_THANH_TOAN,D.TIEN_GIAM,0,D.HOAN,NULL,
               CASE WHEN D.TRANGTHAI<>''DA_HUY'' AND D.CON_LAI>0 AND D.NGAYLAP>=@DauNam
                        AND D.NGAYLAP<=CONVERT(datetime,DATEADD(HOUR,7,@UTC)) THEN D.CON_LAI END
        FROM dbo.vw_HoaDonHoiVien D
        WHERE D.MAKH=@Khach AND @Kenh IN (''all'',''pos'')
    ), Trang AS (
        SELECT *,COUNT_BIG(*) OVER() AS TONG
        FROM Mua WHERE @TinhHang=0 OR XET_HANG IS NOT NULL
        ORDER BY NGAY DESC,KENH,MA DESC OFFSET @BoQua ROWS FETCH NEXT @Lay ROWS ONLY
    )
    SELECT P.*,CASE WHEN P.KENH=''online'' THEN (
        SELECT C.MASP AS code,C.TENSP_TAI_THOI_DIEM_DAT AS name,C.SOLUONG AS quantity,
               C.DONGIA AS price,C.TIEN_GIAM AS discount
        FROM dbo.CHI_TIET_DON_HANG_ONLINE C WHERE C.MADH=P.MA ORDER BY C.MASP FOR JSON PATH
    ) ELSE (
        SELECT C.MASP AS code,S.TENSP AS name,C.SOLUONG AS quantity,C.DONGIA AS price
        FROM dbo.CHI_TIET_HOA_DON C JOIN dbo.SAN_PHAM S ON S.MASP=C.MASP
        WHERE C.MAHD=P.MA ORDER BY C.MASP FOR JSON PATH
    ) END AS MAT_HANG
    FROM Trang P ORDER BY P.NGAY DESC,P.KENH,P.MA DESC;
END;');
EXEC(N'GRANT EXECUTE ON dbo.sp_DanhSachKhachHang TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LichSuMuaHangKhach TO rl_QuanLy;');
EXEC(N'-- Chỉ trả dữ liệu mua hàng theo mã khách trong phiên Shop. Không cấp quyền đọc bảng hóa đơn.
CREATE OR ALTER PROCEDURE dbo.sp_LichSuDonShop
    @MaKH VARCHAR(20), @Kenh VARCHAR(6)=''all'', @TrangThai VARCHAR(30)=NULL,
    @TuKhoa NVARCHAR(24)=N'''', @BoQua INT=0, @Lay INT=20
AS
BEGIN
    SET NOCOUNT ON;
    IF NULLIF(LTRIM(RTRIM(@MaKH)),'''') IS NULL OR @Kenh NOT IN (''all'',''online'',''pos'')
       OR @BoQua NOT BETWEEN 0 AND 100000 OR @Lay NOT BETWEEN 1 AND 50
        THROW 51833,N''Bộ lọc đơn hàng không hợp lệ.'',1;

    -- Một dòng cho mỗi chứng từ. Mã đơn và mã hóa đơn có thể trùng nhau.
    DECLARE @Don TABLE (
        KENH VARCHAR(6), MADH VARCHAR(24), NGAYDAT DATETIME2(3), TRANGTHAI VARCHAR(30),
        THANH_TOAN VARCHAR(30), PHUONG_THUC VARCHAR(20), TIEN_HANG DECIMAL(28,2),
        TIEN_GIAM DECIMAL(28,2), TONG_TIEN DECIMAL(28,2), TIEN_HOAN DECIMAL(28,2)
    );
    INSERT @Don
    SELECT ''online'', D.MADH, D.NGAYDAT, COALESCE(Z.TRANGTHAI,D.TRANGTHAI),
           COALESCE(Z.THANH_TOAN,D.TRANGTHAI_THANH_TOAN), NULL, NULL, NULL, NULL, NULL
    FROM dbo.DON_HANG_ONLINE D
    LEFT JOIN dbo.vw_TrangThaiTraOnline Z ON Z.MADH=D.MADH
    WHERE D.MAKH=@MaKH AND @Kenh IN (''all'',''online'')
      AND (@TrangThai IS NULL OR COALESCE(Z.TRANGTHAI,D.TRANGTHAI)=@TrangThai)
      AND (@TuKhoa=N'''' OR CHARINDEX(@TuKhoa,D.MADH)>0)
    UNION ALL
    SELECT ''pos'', H.MAHD, DATEADD(HOUR,-7,H.NGAYLAP), H.TRANGTHAI, H.TRANGTHAI,
           H.PHUONG_THUC, H.TIEN_HANG, H.TIEN_GIAM, H.TONG_THANH_TOAN, H.HOAN
    FROM dbo.vw_HoaDonHoiVien H
    WHERE H.MAKH=@MaKH AND @Kenh IN (''all'',''pos'')
      AND (@TrangThai IS NULL OR H.TRANGTHAI=@TrangThai)
      AND (@TuKhoa=N'''' OR CHARINDEX(@TuKhoa,H.MAHD)>0);

    -- Phân trang theo giờ UTC trước khi đọc chi tiết, vận đơn và ảnh.
    ;WITH Trang AS (
        SELECT * FROM @Don ORDER BY NGAYDAT DESC, KENH, MADH DESC
        OFFSET @BoQua ROWS FETCH NEXT @Lay ROWS ONLY
    )
    SELECT D.KENH, D.MADH, D.NGAYDAT, D.TRANGTHAI, D.THANH_TOAN AS TRANGTHAI_THANH_TOAN,
           COALESCE(D.TONG_TIEN,T.TONG_THANH_TOAN) AS TONG_THANH_TOAN,
           COALESCE(D.PHUONG_THUC,P.PHUONG_THUC) AS PHUONG_THUC, D.TIEN_HANG, D.TIEN_GIAM, D.TIEN_HOAN,
           V.DON_VI_VAN_CHUYEN, V.MA_VAN_DON, V.URL_TRA_CUU, V.TRANGTHAI AS TRANGTHAI_VAN_DON, V.TRANGTHAI_GHN,
           CT.MASP, CT.TENSP, CT.SOLUONG, CT.DONGIA, CT.THANH_TIEN, A.URL_ANH, NXB.TENNXB, S.NAMXB, TH.TENTH
    FROM Trang D
    LEFT JOIN dbo.vw_TongTienDonHangOnline T ON D.KENH=''online'' AND T.MADH=D.MADH
    OUTER APPLY (
        SELECT TOP (1) PHUONG_THUC FROM dbo.vw_GiaoDichShop
        WHERE D.KENH=''online'' AND MADH=D.MADH ORDER BY MATT DESC
    ) P
    OUTER APPLY (
        SELECT TOP (1) VD.DON_VI_VAN_CHUYEN, VD.MA_VAN_DON, VD.URL_TRA_CUU, VD.TRANGTHAI, G.TRANGTHAI_GHN
        FROM dbo.VAN_DON VD LEFT JOIN dbo.GHN_VAN_DON G ON G.MAVD=VD.MAVD
        WHERE D.KENH=''online'' AND VD.MADH=D.MADH ORDER BY VD.NGAYTAO DESC, VD.MAVD DESC
    ) V
    OUTER APPLY (
        SELECT C.MASP, C.TENSP_TAI_THOI_DIEM_DAT AS TENSP, C.SOLUONG, C.DONGIA,
               CAST(C.DONGIA*C.SOLUONG-C.TIEN_GIAM AS DECIMAL(28,2)) AS THANH_TIEN
        FROM dbo.CHI_TIET_DON_HANG_ONLINE C WHERE D.KENH=''online'' AND C.MADH=D.MADH
        UNION ALL
        SELECT C.MASP, SP.TENSP, C.SOLUONG, C.DONGIA, CAST(C.DONGIA*C.SOLUONG AS DECIMAL(28,2))
        FROM dbo.CHI_TIET_HOA_DON C JOIN dbo.SAN_PHAM SP ON SP.MASP=C.MASP
        WHERE D.KENH=''pos'' AND C.MAHD=D.MADH
    ) CT
    LEFT JOIN dbo.SACH S ON S.MASP=CT.MASP
    LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB=S.MANXB
    LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP=CT.MASP
    LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH=SPK.MATH
    OUTER APPLY (
        SELECT TOP (1) URL_ANH FROM dbo.ANH_SAN_PHAM WHERE MASP=CT.MASP
        ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
    ) A
    ORDER BY D.NGAYDAT DESC, D.KENH, D.MADH DESC, CT.MASP;

    SELECT COUNT_BIG(*) AS TONG FROM @Don;
END;');
EXEC(N'GRANT EXECUTE ON dbo.sp_LichSuDonShop TO rl_OnlineStoreApi;');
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
