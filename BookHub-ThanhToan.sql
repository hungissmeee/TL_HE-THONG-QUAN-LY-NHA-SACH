-- Sao lưu CSDL, dừng API, chọn CSDLQLNHASACH và chạy cả tệp trong cửa sổ SSMS mới.
-- Tệp XÓA nhật ký chỉnh sửa khuyến mãi. Chương trình, voucher và chứng từ được giữ lại.
-- Hóa đơn lập trước khi có cột PHUONG_THUC được ghi nhận là tiền mặt.
IF @@TRANCOUNT <> 0 THROW 54031, N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.', 1;
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR OBJECT_ID('dbo.sp_TaoHoaDon','P') IS NULL
   OR OBJECT_ID('dbo.vw_ThongTinCaLamViec','V') IS NULL
   OR OBJECT_ID('dbo.vw_SoLuongGiuOnline','V') IS NULL
   OR COL_LENGTH('dbo.CHUONG_TRINH_KM','DON_TOI_THIEU') IS NULL
   OR COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','MATT') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
    THROW 54031, N'Cần chọn đúng CSDL BookHub đã có ca, voucher và thanh toán Shop.', 1;

SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
    IF COL_LENGTH('dbo.HOA_DON','PHUONG_THUC') IS NULL
        ALTER TABLE dbo.HOA_DON ADD PHUONG_THUC VARCHAR(20) NOT NULL
            CONSTRAINT DF_HD_PHUONG_THUC DEFAULT 'TIEN_MAT' WITH VALUES
            CONSTRAINT CK_HD_PHUONG_THUC CHECK (PHUONG_THUC IN ('TIEN_MAT','CHUYEN_KHOAN'));

    IF COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','THAM_CHIEU') IS NULL
    BEGIN
        IF (SELECT COUNT(*) FROM sys.tables WHERE schema_id=SCHEMA_ID('dbo')
            AND name IN ('VNPAY_TAI_QUAY','CHI_TIET_VNPAY_QUAY')) NOT IN (0,2)
            THROW 54031, N'Thiếu bảng thanh toán hoặc chi tiết quầy cũ.', 1;
        -- Giữ nguyên khóa MATT của Shop và mọi liên kết hoàn tiền.
        ALTER TABLE dbo.GIAO_DICH_THANH_TOAN DROP CONSTRAINT CK_GDTT_TRANGTHAI, FK_GDTT_DON_HANG;
        DROP INDEX IX_GDTT_MADH_NGAYTAO ON dbo.GIAO_DICH_THANH_TOAN;
        ALTER TABLE dbo.GIAO_DICH_THANH_TOAN ALTER COLUMN MADH VARCHAR(24) NULL;
        ALTER TABLE dbo.GIAO_DICH_THANH_TOAN ADD MAHD VARCHAR(20) NULL,
    THAM_CHIEU VARCHAR(23) NULL,
    TAI_KHOAN SYSNAME NULL,
    MANV VARCHAR(20) NULL,
    MACA INT NULL,
    MAKM VARCHAR(32) NULL,
    TYLEGIAM DECIMAL(5,2) NULL,
    HAN_GIU DATETIME2(3) NULL;
        ALTER TABLE dbo.GIAO_DICH_THANH_TOAN WITH CHECK ADD CONSTRAINT FK_GDTT_DON_HANG
            FOREIGN KEY (MADH) REFERENCES dbo.DON_HANG_ONLINE(MADH);
        CREATE INDEX IX_GDTT_MADH_NGAYTAO ON dbo.GIAO_DICH_THANH_TOAN(MADH, NGAYTAO DESC);
        EXEC sys.sp_executesql N'ALTER TABLE dbo.GIAO_DICH_THANH_TOAN WITH CHECK ADD CONSTRAINT FK_GDTT_HOA_DON FOREIGN KEY (MAHD) REFERENCES dbo.HOA_DON(MAHD),
    CONSTRAINT CK_GDTT_TRANGTHAI CHECK (
        (MADH IS NOT NULL AND MAHD IS NULL AND THAM_CHIEU IS NULL
            AND TAI_KHOAN IS NULL AND MANV IS NULL AND MACA IS NULL AND MAKM IS NULL
            AND TYLEGIAM IS NULL AND HAN_GIU IS NULL
            AND TRANGTHAI IN (''CHO_THANH_TOAN'',''THANH_CONG'',''THAT_BAI'',
                              ''HET_HAN'',''CHO_HOAN_TIEN'',''DA_HOAN_TIEN''))
        OR
        (MADH IS NULL AND PHUONG_THUC=''VNPAY'' AND SOTIEN>0
            AND THAM_CHIEU IS NOT NULL AND LEN(THAM_CHIEU)=23 AND LEFT(THAM_CHIEU,3)=''POS''
            AND TAI_KHOAN IS NOT NULL AND HAN_GIU IS NOT NULL AND TYLEGIAM IS NOT NULL
            AND (
                (TRANGTHAI=''THANH_CONG'' AND MAHD IS NOT NULL AND MA_GIAO_DICH_NCC IS NOT NULL)
                OR (TRANGTHAI=''CAN_DOI_SOAT'' AND MAHD IS NULL AND MA_GIAO_DICH_NCC IS NOT NULL)
                OR (TRANGTHAI IN (''CHO_THANH_TOAN'',''THAT_BAI'',''DA_HUY'')
                    AND MAHD IS NULL AND MA_GIAO_DICH_NCC IS NULL)
            ))
    );';
        EXEC sys.sp_executesql N'CREATE UNIQUE INDEX UX_GDTT_POS_HD ON dbo.GIAO_DICH_THANH_TOAN(MAHD) WHERE MAHD IS NOT NULL;
CREATE UNIQUE INDEX UX_GDTT_POS_REF ON dbo.GIAO_DICH_THANH_TOAN(THAM_CHIEU) WHERE THAM_CHIEU IS NOT NULL;
CREATE INDEX IX_GDTT_POS_GIU ON dbo.GIAO_DICH_THANH_TOAN(TRANGTHAI,HAN_GIU) WHERE MADH IS NULL;';
        CREATE TABLE #DongQuay(MATT BIGINT, MASP VARCHAR(20), SOLUONG INT, DONGIA DECIMAL(15,2), VAT DECIMAL(5,2));
        IF OBJECT_ID('dbo.VNPAY_TAI_QUAY','U') IS NOT NULL
        BEGIN
            EXEC sys.sp_executesql N'IF EXISTS (SELECT 1 FROM dbo.VNPAY_TAI_QUAY V JOIN dbo.GIAO_DICH_THANH_TOAN G
                   ON G.PHUONG_THUC=''VNPAY'' AND G.MA_GIAO_DICH_NCC=V.MA_GIAO_DICH)
            THROW 54032, N''Trùng số giao dịch VNPAY giữa Shop và quầy. Đối soát trước khi nâng cấp.'', 1;
        DECLARE @SoGD BIGINT=(SELECT COUNT_BIG(*) FROM dbo.VNPAY_TAI_QUAY);
        INSERT dbo.GIAO_DICH_THANH_TOAN
            (MADH, PHUONG_THUC, MA_GIAO_DICH_NCC, SOTIEN, TRANGTHAI, NGAYTAO, NGAYCAPNHAT,
             MAHD, THAM_CHIEU, TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, HAN_GIU)
        SELECT NULL, ''VNPAY'', MA_GIAO_DICH, SOTIEN, TRANGTHAI, NGAY_TAO, NGAY_IPN,
               MAHD, THAM_CHIEU, TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, HAN_GIU
        FROM dbo.VNPAY_TAI_QUAY;
        IF ROWCOUNT_BIG() <> @SoGD THROW 54033, N''Chưa chuyển đủ giao dịch quầy.'', 1;

        INSERT #DongQuay (MATT, MASP, SOLUONG, DONGIA, VAT)
        SELECT G.MATT, C.MASP, C.SOLUONG, C.DONGIA, C.VAT
        FROM dbo.CHI_TIET_VNPAY_QUAY C JOIN dbo.GIAO_DICH_THANH_TOAN G ON G.THAM_CHIEU=C.THAM_CHIEU;
        IF (SELECT COUNT_BIG(*) FROM #DongQuay) <> (SELECT COUNT_BIG(*) FROM dbo.CHI_TIET_VNPAY_QUAY)
            THROW 54034, N''Chưa chuyển đủ chi tiết giỏ hàng tại quầy.'', 1;
        DROP TABLE dbo.CHI_TIET_VNPAY_QUAY;
        DROP TABLE dbo.VNPAY_TAI_QUAY;';
        END;
        EXEC sys.sp_executesql N'-- Ảnh chụp giỏ hàng dùng khi nhận IPN, không lưu thêm giao dịch thanh toán.
CREATE TABLE dbo.CHI_TIET_VNPAY_QUAY (
    MATT BIGINT NOT NULL REFERENCES dbo.GIAO_DICH_THANH_TOAN(MATT),
    MASP VARCHAR(20) NOT NULL,
    SOLUONG INT NOT NULL CHECK (SOLUONG > 0),
    DONGIA DECIMAL(15,2) NOT NULL,
    VAT DECIMAL(5,2) NOT NULL,
    PRIMARY KEY (MATT,MASP)
);';
        EXEC sys.sp_executesql N'INSERT dbo.CHI_TIET_VNPAY_QUAY (MATT,MASP,SOLUONG,DONGIA,VAT) SELECT MATT,MASP,SOLUONG,DONGIA,VAT FROM #DongQuay;';
        DROP TABLE #DongQuay;
    END;
    IF COL_LENGTH('dbo.CHI_TIET_VNPAY_QUAY','MATT') IS NULL OR OBJECT_ID('dbo.VNPAY_TAI_QUAY','U') IS NOT NULL
        THROW 54031, N'Cấu trúc thanh toán chưa đồng nhất.', 1;

    REVOKE SELECT, INSERT, UPDATE ON dbo.GIAO_DICH_THANH_TOAN FROM rl_OnlineStoreApi;
    REVOKE SELECT ON dbo.GIAO_DICH_THANH_TOAN FROM rl_QuanLy, rl_NhanVienKho;
    REVOKE UPDATE (TRANGTHAI, NGAYCAPNHAT) ON dbo.GIAO_DICH_THANH_TOAN FROM rl_QuanLy;

IF COL_LENGTH('dbo.KHACH_HANG','TAO_TAI_QUAY') IS NULL
BEGIN
    ALTER TABLE dbo.KHACH_HANG ADD
        TAO_TAI_QUAY BIT NOT NULL CONSTRAINT DF_KH_QUAY DEFAULT 0 WITH VALUES,
        MAKH_SHOP VARCHAR(20) NULL CONSTRAINT FK_KH_SHOP REFERENCES dbo.KHACH_HANG(MAKH);
    EXEC(N'ALTER TABLE dbo.KHACH_HANG ADD CONSTRAINT CK_KH_QUAY CHECK
        ((TAO_TAI_QUAY=0 AND MAKH_SHOP IS NULL) OR
        (TAO_TAI_QUAY=1 AND MATKHAU_HASH IS NULL AND (EMAIL IS NOT NULL OR SDT IS NOT NULL)
            AND (MAKH_SHOP IS NULL OR MAKH_SHOP<>MAKH)));');
END;
IF COL_LENGTH('dbo.HOA_DON','MAKH') IS NULL
    ALTER TABLE dbo.HOA_DON ADD MAKH VARCHAR(20) NULL CONSTRAINT FK_HD_KH REFERENCES dbo.KHACH_HANG(MAKH);
IF COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','MAKH_QUAY') IS NULL
BEGIN
    ALTER TABLE dbo.GIAO_DICH_THANH_TOAN ADD MAKH_QUAY VARCHAR(20) NULL
        CONSTRAINT FK_GDTT_KH_QUAY REFERENCES dbo.KHACH_HANG(MAKH);
    EXEC(N'ALTER TABLE dbo.GIAO_DICH_THANH_TOAN ADD CONSTRAINT CK_GDTT_KH_QUAY CHECK (MAKH_QUAY IS NULL OR MADH IS NULL);');
END;
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID('dbo.HOA_DON') AND name='IX_HD_HOIVIEN')
    EXEC(N'CREATE INDEX IX_HD_HOIVIEN ON dbo.HOA_DON(MAKH,NGAYLAP) WHERE MAKH IS NOT NULL AND TRANGTHAI=1;');
EXEC sys.sp_executesql N'CREATE OR ALTER VIEW dbo.vw_GiaoDichShop
AS
SELECT MATT, MADH, PHUONG_THUC, MA_GIAO_DICH_NCC, SOTIEN, TRANGTHAI, NGAYTAO, NGAYCAPNHAT
FROM dbo.GIAO_DICH_THANH_TOAN WHERE MADH IS NOT NULL
WITH CHECK OPTION;';
EXEC sys.sp_executesql N'CREATE OR ALTER VIEW dbo.vw_VnpayQuay
AS
SELECT MATT, THAM_CHIEU, PHUONG_THUC, TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, SOTIEN,
       NGAYTAO AS NGAY_TAO, HAN_GIU, TRANGTHAI, MA_GIAO_DICH_NCC AS MA_GIAO_DICH,
       NGAYCAPNHAT AS NGAY_IPN, MAHD, MAKH_QUAY
FROM dbo.GIAO_DICH_THANH_TOAN WHERE MADH IS NULL
WITH CHECK OPTION;';
EXEC sys.sp_executesql N'CREATE OR ALTER VIEW dbo.vw_SoLuongGiuOnline
AS
SELECT C.MASP, SUM(CONVERT(BIGINT, C.SOLUONG)) AS GIU
FROM (
    SELECT G.MASP, C.SOLUONG
    FROM dbo.GIU_HANG_DON_HANG G
    JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = G.MADH AND C.MASP = G.MASP
    JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
    WHERE G.TRANGTHAI = ''DANG_GIU'' AND (D.HAN_GIU IS NULL OR D.HAN_GIU > SYSUTCDATETIME())
    UNION ALL
    SELECT C.MASP, C.SOLUONG
    FROM dbo.vw_VnpayQuay V
    JOIN dbo.CHI_TIET_VNPAY_QUAY C ON C.MATT=V.MATT
    WHERE V.TRANGTHAI=''CHO_THANH_TOAN'' AND V.HAN_GIU > SYSUTCDATETIME()
) C
GROUP BY C.MASP;';
EXEC sys.sp_executesql N'CREATE OR ALTER VIEW dbo.vw_DanhSachHoaDon
AS
SELECT
    HD.MAHD, HD.NGAYLAP, HD.TIENKHACHDUA, HD.TRANGTHAI,
    HD.MANV, NV.TENNV, HD.MACA, C.SOCA,
    HD.MAKM, KM.TENKM, KM.TYLEGIAM,
    COALESCE(T.TIEN_HANG, 0) AS TIEN_HANG,
    ROUND(COALESCE(T.TIEN_HANG, 0) * COALESCE(KM.TYLEGIAM, 0) / 100.0, 2) AS TIEN_GIAM,
    COALESCE(T.TIEN_HANG, 0)
      - ROUND(COALESCE(T.TIEN_HANG, 0) * COALESCE(KM.TYLEGIAM, 0) / 100.0, 2) AS TONG_THANH_TOAN,
    HD.PHUONG_THUC, V.THAM_CHIEU, V.MA_GIAO_DICH, HD.MAKH, KH.HOTEN AS TENKH
FROM dbo.HOA_DON HD
LEFT JOIN dbo.KHACH_HANG KH ON KH.MAKH=HD.MAKH
LEFT JOIN dbo.vw_VnpayQuay V ON V.MAHD=HD.MAHD
LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = HD.MANV
LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
OUTER APPLY (
    SELECT SUM(CT.DONGIA * CT.SOLUONG) AS TIEN_HANG
    FROM dbo.CHI_TIET_HOA_DON CT
    WHERE CT.MAHD = HD.MAHD
) T;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_CapMaHoaDon @MAHD VARCHAR(20) OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @CodeLockResult INT;
    EXEC @CodeLockResult = sys.sp_getapplock
        @Resource = N''CSDLQLNHASACH:HoaDon'',
        @LockMode = ''Exclusive'',
        @LockOwner = ''Transaction'',
        @LockTimeout = 15000;
    IF @CodeLockResult < 0
        THROW 51115, N''Không thể cấp mã hóa đơn do đang có giao dịch khác. Vui lòng thử lại.'', 1;

    DECLARE @NextNumber BIGINT;
    SELECT @NextNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAHD, 3, 18))), 0) + 1
    FROM dbo.HOA_DON
    WHERE UPPER(LEFT(MAHD, 2)) = ''HD''
      AND SUBSTRING(MAHD, 3, 18) NOT LIKE ''%[^0-9]%'';

    IF @NextNumber > 999999999999999999
        THROW 51114, N''Đã vượt giới hạn độ dài mã hóa đơn.'', 1;
    SET @MAHD = ''HD'' + CASE WHEN @NextNumber < 1000000
        THEN RIGHT(''000000'' + CONVERT(VARCHAR(18), @NextNumber), 6)
        ELSE CONVERT(VARCHAR(18), @NextNumber) END;
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_TaoHoaDon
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
            WHERE MAKH=@MAKH AND TRANGTHAI=''HOAT_DONG'' AND MAKH_SHOP IS NULL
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
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_GiaoDichVnpayQuay
    @Ref VARCHAR(23)=NULL, @Huy BIT=0
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @QuanLy BIT=CASE WHEN LOWER(ORIGINAL_LOGIN())=''admin''
        OR IS_ROLEMEMBER(''rl_QuanLy'')=1 THEN 1 ELSE 0 END;
    IF @Huy=1
        UPDATE dbo.vw_VnpayQuay SET TRANGTHAI=''DA_HUY''
        WHERE THAM_CHIEU=@Ref AND TRANGTHAI=''CHO_THANH_TOAN''
          AND HAN_GIU>SYSUTCDATETIME() AND (TAI_KHOAN=ORIGINAL_LOGIN() OR @QuanLy=1);

    SELECT THAM_CHIEU,SOTIEN,NGAY_TAO,HAN_GIU,
           CASE WHEN TRANGTHAI=''CHO_THANH_TOAN'' AND HAN_GIU<=SYSUTCDATETIME()
                THEN ''HET_HAN'' ELSE TRANGTHAI END AS TRANGTHAI,
           MAHD,MA_GIAO_DICH,TAI_KHOAN
    FROM dbo.vw_VnpayQuay
    WHERE (TAI_KHOAN=ORIGINAL_LOGIN() OR @QuanLy=1)
      AND (THAM_CHIEU=@Ref OR (@Ref IS NULL AND
          (TRANGTHAI=''CAN_DOI_SOAT'' OR (TRANGTHAI=''CHO_THANH_TOAN'' AND HAN_GIU>SYSUTCDATETIME()))))
    ORDER BY NGAY_TAO DESC;
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_IpnVnpayQuay
    @Ref VARCHAR(23), @SoTien DECIMAL(15,2), @ThanhCong BIT, @MaGD VARCHAR(32)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @MaTT BIGINT, @Khoa INT, @KetQua CHAR(2)=''00'', @TrangThai VARCHAR(20),
                @Tien DECIMAL(15,2), @Han DATETIME2(3), @MANV VARCHAR(20), @MACA INT,
                @MAKM VARCHAR(32), @TyLe DECIMAL(5,2), @MAHD VARCHAR(20), @MAKH VARCHAR(20);
        EXEC @Khoa=sys.sp_getapplock @Resource=N''BookHubOnline:StockReservation'',
            @LockMode=''Exclusive'', @LockOwner=''Transaction'', @LockTimeout=10000;
        IF @Khoa<0 THROW 51130, N''Kho đang có giao dịch khác.'', 1;

        SELECT @MaTT=MATT,@TrangThai=TRANGTHAI,@Tien=SOTIEN,@Han=HAN_GIU,@MANV=MANV,
               @MACA=MACA,@MAKM=MAKM,@TyLe=TYLEGIAM,@MAKH=MAKH_QUAY
        FROM dbo.vw_VnpayQuay WITH (UPDLOCK,HOLDLOCK) WHERE THAM_CHIEU=@Ref;
        IF @TrangThai IS NULL SET @KetQua=''01'';
        ELSE IF @SoTien IS NULL OR @SoTien<>@Tien SET @KetQua=''04'';
        ELSE IF @TrangThai IN (''THANH_CONG'',''CAN_DOI_SOAT'')
             OR (@ThanhCong=0 AND @TrangThai<>''CHO_THANH_TOAN'') SET @KetQua=''02'';
        ELSE IF @ThanhCong=0
            UPDATE dbo.vw_VnpayQuay SET TRANGTHAI=''THAT_BAI'',NGAY_IPN=SYSUTCDATETIME()
            WHERE THAM_CHIEU=@Ref;
        ELSE IF @ThanhCong IS NULL OR NULLIF(@MaGD,'''') IS NULL SET @KetQua=''99'';
        ELSE
        BEGIN
            -- Bỏ giữ của chính giao dịch này trước khi trigger kiểm tra kho.
            -- Khoản đã thu muộn hoặc không thể xuất hàng phải được đối soát.
            UPDATE dbo.vw_VnpayQuay SET TRANGTHAI=''CAN_DOI_SOAT'',
                MA_GIAO_DICH=@MaGD,NGAY_IPN=SYSUTCDATETIME() WHERE THAM_CHIEU=@Ref;

            -- Giỏ cũ có thể thiếu dòng sau khi nhập dữ liệu. Đối chiếu theo
            -- đơn giá và tỷ lệ đã lưu lúc tạo mã, cùng cách làm tròn với sp_TaoHoaDon.
            DECLARE @TienHang DECIMAL(15,2);
            SELECT @TienHang=TRY_CONVERT(DECIMAL(15,2), SUM(DONGIA * SOLUONG))
            FROM dbo.CHI_TIET_VNPAY_QUAY WITH (HOLDLOCK) WHERE MATT=@MaTT;
            IF @TrangThai=''CHO_THANH_TOAN'' AND @Han>SYSUTCDATETIME()
               AND @TienHang IS NOT NULL AND @TyLe BETWEEN 0 AND 100
               AND (@MAKM IS NOT NULL OR @TyLe=0)
               AND @TienHang - ROUND(@TienHang * @TyLe / 100.0, 2) = @Tien
               AND (@MACA IS NULL OR EXISTS (
                    SELECT 1 FROM dbo.LAMCA L WITH (HOLDLOCK)
                    JOIN dbo.vw_ThongTinCaLamViec C WITH (HOLDLOCK) ON C.MACA=L.MACA
                    WHERE L.MANV=@MANV AND L.MACA=@MACA AND C.TMCUOICA IS NULL
                      AND SYSDATETIME()>=C.StartAt AND SYSDATETIME()<C.EndAt))
               AND (@MAKM IS NULL OR EXISTS (
                    SELECT 1 FROM dbo.CHUONG_TRINH_KM WITH (HOLDLOCK)
                    WHERE MAKM=@MAKM AND TYLEGIAM=@TyLe))
               AND NOT EXISTS (
                    SELECT 1 FROM dbo.CHI_TIET_VNPAY_QUAY I
                    LEFT JOIN dbo.SAN_PHAM S WITH (UPDLOCK,HOLDLOCK) ON S.MASP=I.MASP
                    LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP=I.MASP
                    WHERE I.MATT=@MaTT AND (S.MASP IS NULL OR S.IS_DELETED=1
                        OR S.SLTON-COALESCE(H.GIU,0)<I.SOLUONG))
            BEGIN
                EXEC dbo.sp_CapMaHoaDon @MAHD OUTPUT;
                INSERT dbo.HOA_DON (MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MANV,MAKM,MACA,PHUONG_THUC,MAKH)
                VALUES (@MAHD,SYSDATETIME(),@Tien,1,@MANV,@MAKM,@MACA,''CHUYEN_KHOAN'',@MAKH);
                INSERT dbo.CHI_TIET_HOA_DON (MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
                SELECT @MAHD,I.MASP,I.DONGIA,I.SOLUONG,I.VAT,S.GIANHAP
                FROM dbo.CHI_TIET_VNPAY_QUAY I JOIN dbo.SAN_PHAM S ON S.MASP=I.MASP
                WHERE I.MATT=@MaTT;
                UPDATE dbo.vw_VnpayQuay SET TRANGTHAI=''THANH_CONG'',MAHD=@MAHD
                WHERE THAM_CHIEU=@Ref;
            END;
        END;
        COMMIT TRANSACTION;
        SELECT @KetQua;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER VIEW dbo.vw_ThuHoaDonTaiQuay
AS
SELECT HD.MAHD, HD.NGAYLAP, HD.MANV, HD.MACA, HD.TRANGTHAI,
       COALESCE(T.SL, 0) AS SL, A.TIEN_HANG, A.GIAM, T.GIA_VON,
       CASE WHEN V.MA_GIAO_DICH IS NOT NULL THEN N''Chuyển khoản · VNPAY''
            WHEN HD.PHUONG_THUC = ''CHUYEN_KHOAN'' THEN N''Chuyển khoản''
            ELSE N''Tiền mặt'' END AS HINH_THUC,
       V.MA_GIAO_DICH, V.THAM_CHIEU,
       CASE WHEN HD.TRANGTHAI = 1 AND HD.PHUONG_THUC = ''TIEN_MAT''
            THEN A.TIEN_HANG - A.GIAM ELSE 0 END AS THU_TIEN_MAT,
       CASE WHEN HD.TRANGTHAI = 1 AND HD.PHUONG_THUC = ''CHUYEN_KHOAN''
            THEN A.TIEN_HANG - A.GIAM ELSE 0 END AS THU_CHUYEN_KHOAN
FROM dbo.HOA_DON HD
LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
LEFT JOIN dbo.vw_VnpayQuay V ON V.MAHD = HD.MAHD
OUTER APPLY (
    SELECT SUM(CONVERT(BIGINT, CT.SOLUONG)) AS SL,
           CAST(SUM(CT.SOLUONG * CT.DONGIA) AS DECIMAL(28,2)) AS TIEN,
           CAST(SUM(CT.SOLUONG * CT.GIAVON) AS DECIMAL(28,2)) AS GIA_VON
    FROM dbo.CHI_TIET_HOA_DON CT WHERE CT.MAHD = HD.MAHD
) T
CROSS APPLY (VALUES (COALESCE(T.TIEN, 0),
    CAST(ROUND(COALESCE(T.TIEN, 0) * COALESCE(KM.TYLEGIAM, 0) / 100.0, 2) AS DECIMAL(28,2))
)) A(TIEN_HANG, GIAM);';
EXEC sys.sp_executesql N'CREATE OR ALTER VIEW dbo.vw_PhieuTraTheoCa
AS
SELECT P.MAPDT, P.MAHD, P.MANV, P.NGAY_DOI_TRA, P.TONG_TIEN_HOAN, X.MACA
FROM dbo.PHIEU_DOI_TRA P
OUTER APPLY (
    SELECT TOP (1) C.MACA
    FROM dbo.LAMCA L
    JOIN dbo.vw_ThongTinCaLamViec C ON C.MACA = L.MACA
    WHERE L.MANV = P.MANV AND P.NGAY_DOI_TRA >= C.StartAt AND P.NGAY_DOI_TRA < C.EndAt
    ORDER BY C.StartAt DESC, C.MACA
) X;';
EXEC sys.sp_executesql N'CREATE OR ALTER VIEW dbo.vw_ChungTuBanTaiQuay
AS
SELECT H.MAHD AS MA_CT, H.MAHD, H.NGAYLAP AS NGAY, H.MANV, H.MACA, H.TRANGTHAI,
       H.SL, H.TIEN_HANG, H.GIAM, CAST(0 AS DECIMAL(28,2)) AS HOAN, 1 AS BAN,
       H.HINH_THUC, H.MA_GIAO_DICH, H.THAM_CHIEU, H.THU_TIEN_MAT, H.THU_CHUYEN_KHOAN
FROM dbo.vw_ThuHoaDonTaiQuay H
UNION ALL
SELECT P.MAPDT, P.MAHD, P.NGAY_DOI_TRA, P.MANV, P.MACA, 1,
       0, 0, 0, P.TONG_TIEN_HOAN, 0, NULL, NULL, NULL, 0, 0
FROM dbo.vw_PhieuTraTheoCa P;';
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
        COALESCE(NV.TENNV, T.MANV, N''''),
        CASE WHEN C.SOCA IS NULL THEN N''—'' ELSE CONCAT(N''Ca '', C.SOCA) END,
        CASE WHEN T.TRANGTHAI = 1 THEN N''Hợp lệ'' ELSE N''Đã hủy'' END,
        CASE WHEN T.BAN = 1 THEN N''Bán hàng'' ELSE CONCAT(N''Đổi trả · '', T.MAHD) END,
        T.HINH_THUC, T.MA_GIAO_DICH, T.THU_TIEN_MAT, T.THU_CHUYEN_KHOAN
    FROM dbo.vw_ChungTuBanTaiQuay T
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = T.MANV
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
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDoanhSoTheoKy
    @TuNgay DATE,
    @DenNgay DATE,
    @NhomTheo VARCHAR(10) = ''day''
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54002, N''Khoảng ngày báo cáo doanh số không hợp lệ.'', 1;
    IF @NhomTheo NOT IN (''day'', ''month'', ''year'')
        THROW 54003, N''Kiểu nhóm thời gian phải là day, month hoặc year.'', 1;

    SELECT K.KY, SUM(T.BAN), SUM(T.TIEN_HANG), SUM(T.GIAM),
        SUM(T.TIEN_HANG - T.GIAM), SUM(T.HOAN), SUM(T.TIEN_HANG - T.GIAM - T.HOAN),
        SUM(T.THU_TIEN_MAT), SUM(T.THU_CHUYEN_KHOAN)
    FROM dbo.vw_ChungTuBanTaiQuay T
    CROSS APPLY (VALUES (CASE @NhomTheo
        WHEN ''month'' THEN DATEFROMPARTS(YEAR(T.NGAY), MONTH(T.NGAY), 1)
        WHEN ''year'' THEN DATEFROMPARTS(YEAR(T.NGAY), 1, 1)
        ELSE CAST(T.NGAY AS DATE) END)) K(KY)
    WHERE T.TRANGTHAI = 1 AND T.NGAY >= @TuNgay AND T.NGAY < DATEADD(DAY, 1, @DenNgay)
    GROUP BY K.KY ORDER BY K.KY;
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDongTien
    @TuNgay DATE,
    @DenNgay DATE,
    @NhomTheo VARCHAR(10) = ''day''
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54004, N''Khoảng ngày báo cáo dòng tiền không hợp lệ.'', 1;
    IF @NhomTheo NOT IN (''day'', ''month'', ''year'')
        THROW 54005, N''Kiểu nhóm thời gian phải là day, month hoặc year.'', 1;

    ;WITH Receipts AS (
        SELECT K.KY, SUM(TIEN_HANG - GIAM) AS TIEN_THU,
            SUM(THU_TIEN_MAT) AS THU_TIEN_MAT, SUM(THU_CHUYEN_KHOAN) AS THU_CHUYEN_KHOAN
        FROM dbo.vw_ThuHoaDonTaiQuay
        CROSS APPLY (VALUES (CASE @NhomTheo
            WHEN ''month'' THEN DATEFROMPARTS(YEAR(NGAYLAP), MONTH(NGAYLAP), 1)
            WHEN ''year'' THEN DATEFROMPARTS(YEAR(NGAYLAP), 1, 1)
            ELSE CAST(NGAYLAP AS DATE) END)) K(KY)
        WHERE TRANGTHAI = 1 AND NGAYLAP >= @TuNgay AND NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY K.KY
    ),
    Purchases AS (
        SELECT
            CASE @NhomTheo
                WHEN ''month'' THEN DATEFROMPARTS(YEAR(PN.NGAYNHAP), MONTH(PN.NGAYNHAP), 1)
                WHEN ''year'' THEN DATEFROMPARTS(YEAR(PN.NGAYNHAP), 1, 1)
                ELSE CAST(PN.NGAYNHAP AS DATE)
            END AS KY,
            SUM(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0)) AS TIEN_CHI_NHAP
        FROM dbo.PHIEU_NHAP PN
        LEFT JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
        WHERE ISNULL(PN.TRANGTHAI, 1) = 1
          AND PN.NGAYNHAP >= @TuNgay
          AND PN.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CASE @NhomTheo
            WHEN ''month'' THEN DATEFROMPARTS(YEAR(PN.NGAYNHAP), MONTH(PN.NGAYNHAP), 1)
            WHEN ''year'' THEN DATEFROMPARTS(YEAR(PN.NGAYNHAP), 1, 1)
            ELSE CAST(PN.NGAYNHAP AS DATE)
        END
    ),
    Refunds AS (
        SELECT
            CASE @NhomTheo
                WHEN ''month'' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), MONTH(PDT.NGAY_DOI_TRA), 1)
                WHEN ''year'' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), 1, 1)
                ELSE CAST(PDT.NGAY_DOI_TRA AS DATE)
            END AS KY,
            SUM(COALESCE(PDT.TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA PDT
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CASE @NhomTheo
            WHEN ''month'' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), MONTH(PDT.NGAY_DOI_TRA), 1)
            WHEN ''year'' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), 1, 1)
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
            - COALESCE(F.TIEN_HOAN, 0),
        COALESCE(R.THU_TIEN_MAT, 0), COALESCE(R.THU_CHUYEN_KHOAN, 0)
    FROM Periods P
    LEFT JOIN Receipts R ON R.KY = P.KY
    LEFT JOIN Purchases PU ON PU.KY = P.KY
    LEFT JOIN Refunds F ON F.KY = P.KY
    ORDER BY P.KY;
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_ThongKeDoanhThu
    @TuNgay DATE,
    @DenNgay DATE,
    @NhomTheo VARCHAR(10) = ''day''
AS
BEGIN
    SET NOCOUNT ON;

    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 51301, N''Khoảng ngày thống kê không hợp lệ.'', 1;
    IF @NhomTheo NOT IN (''day'', ''month'', ''year'')
        THROW 51302, N''Kiểu nhóm thời gian phải là day, month hoặc year.'', 1;

    ;WITH Sales AS (
        SELECT K.KY, SUM(SL) AS SL_BAN, SUM(TIEN_HANG - GIAM) AS DOANH_THU_BAN,
            SUM(GIA_VON) AS GIA_VON,
            SUM(THU_TIEN_MAT) AS THU_TIEN_MAT, SUM(THU_CHUYEN_KHOAN) AS THU_CHUYEN_KHOAN
        FROM dbo.vw_ThuHoaDonTaiQuay
        CROSS APPLY (VALUES (CASE @NhomTheo
            WHEN ''month'' THEN DATEFROMPARTS(YEAR(NGAYLAP), MONTH(NGAYLAP), 1)
            WHEN ''year'' THEN DATEFROMPARTS(YEAR(NGAYLAP), 1, 1)
            ELSE CAST(NGAYLAP AS DATE) END)) K(KY)
        WHERE TRANGTHAI = 1 AND SL > 0 AND NGAYLAP >= @TuNgay AND NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY K.KY
    ),
    ReturnDetails AS (
        SELECT
            CASE @NhomTheo
                WHEN ''month'' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), MONTH(PDT.NGAY_DOI_TRA), 1)
                WHEN ''year'' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), 1, 1)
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
                WHEN ''month'' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), MONTH(PDT.NGAY_DOI_TRA), 1)
                WHEN ''year'' THEN DATEFROMPARTS(YEAR(PDT.NGAY_DOI_TRA), 1, 1)
                ELSE CAST(PDT.NGAY_DOI_TRA AS DATE)
            END
    ),
    Refunds AS (
        SELECT
            CASE @NhomTheo
                WHEN ''month'' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), MONTH(NGAY_DOI_TRA), 1)
                WHEN ''year'' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), 1, 1)
                ELSE CAST(NGAY_DOI_TRA AS DATE)
            END AS KY,
            SUM(TONG_TIEN_HOAN) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA
        WHERE NGAY_DOI_TRA >= @TuNgay
          AND NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CASE @NhomTheo
                WHEN ''month'' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), MONTH(NGAY_DOI_TRA), 1)
                WHEN ''year'' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), 1, 1)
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
            - COALESCE(R.TIEN_HOAN, 0) AS LOI_NHUAN_UOC_TINH,
        COALESCE(S.THU_TIEN_MAT, 0), COALESCE(S.THU_CHUYEN_KHOAN, 0)
    FROM Periods P
    LEFT JOIN Sales S ON S.KY = P.KY
    LEFT JOIN ReturnDetails D ON D.KY = P.KY
    LEFT JOIN Refunds R ON R.KY = P.KY
    ORDER BY P.KY;
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDoanhThuTheoCa
    @TuNgay DATE,
    @DenNgay DATE
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54006, N''Khoảng ngày báo cáo doanh thu theo ca không hợp lệ.'', 1;

    ;WITH Sales AS (
        SELECT CAST(H.NGAYLAP AS DATE) AS NGAY, H.MACA, C.SOCA,
            SUM(H.SL) AS SL_BAN, SUM(H.TIEN_HANG - H.GIAM) AS DOANH_THU,
            SUM(H.GIA_VON) AS GIA_VON,
            SUM(THU_TIEN_MAT) AS THU_TIEN_MAT, SUM(THU_CHUYEN_KHOAN) AS THU_CHUYEN_KHOAN
        FROM dbo.vw_ThuHoaDonTaiQuay H
        LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = H.MACA
        WHERE H.TRANGTHAI = 1 AND H.SL > 0
          AND H.NGAYLAP >= @TuNgay AND H.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CAST(H.NGAYLAP AS DATE), H.MACA, C.SOCA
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
            COALESCE(F.TIEN_HOAN, 0) AS TIEN_HOAN,
            COALESCE(S.THU_TIEN_MAT, 0) AS THU_TIEN_MAT,
            COALESCE(S.THU_CHUYEN_KHOAN, 0) AS THU_CHUYEN_KHOAN
        FROM Periods P
        LEFT JOIN Sales S ON S.NGAY = P.NGAY
            AND (S.MACA = P.MACA OR (S.MACA IS NULL AND P.MACA IS NULL))
        LEFT JOIN ReturnDetails D ON D.NGAY = P.NGAY
            AND (D.MACA = P.MACA OR (D.MACA IS NULL AND P.MACA IS NULL))
        LEFT JOIN Refunds F ON F.NGAY = P.NGAY
            AND (F.MACA = P.MACA OR (F.MACA IS NULL AND P.MACA IS NULL))
    )
    SELECT P.NGAY,
        CASE WHEN P.MACA IS NULL THEN N''Chưa xác định'' ELSE CONCAT(N''Ca '', P.SOCA) END AS CA,
        P.SL_BAN, P.DOANH_THU, P.GIA_VON, P.GT_HANG_HONG, P.TIEN_HOAN,
        P.DOANH_THU - P.GIA_VON - P.GT_HANG_HONG - P.TIEN_HOAN AS LOI_NHUAN,
        P.THU_TIEN_MAT, P.THU_CHUYEN_KHOAN
    FROM Totals P
    ORDER BY P.NGAY, P.SOCA, P.MACA;
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoDoanhSoNhanVien
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54007, N''Khoảng ngày báo cáo nhân viên không hợp lệ.'', 1;

    ;WITH Sales AS (
        SELECT MANV, COUNT(*) AS SO_HD, SUM(TIEN_HANG) AS TIEN_HANG,
            SUM(GIAM) AS TIEN_GIAM, SUM(TIEN_HANG - GIAM) AS DOANH_SO,
            SUM(THU_TIEN_MAT) AS THU_TIEN_MAT, SUM(THU_CHUYEN_KHOAN) AS THU_CHUYEN_KHOAN
        FROM dbo.vw_ThuHoaDonTaiQuay
        WHERE TRANGTHAI = 1 AND NGAYLAP >= @TuNgay AND NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY MANV
    ),
    ReturnHeaders AS (
        SELECT HD.MANV, SUM(COALESCE(PDT.TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MANV
    )
    SELECT COALESCE(NV.MANV, S.MANV, H.MANV), COALESCE(NV.TENNV, N''''),
        COALESCE(S.SO_HD, 0), COALESCE(S.TIEN_HANG, 0),
        COALESCE(S.TIEN_GIAM, 0), COALESCE(S.DOANH_SO, 0),
        COALESCE(H.TIEN_HOAN, 0), COALESCE(S.THU_TIEN_MAT, 0), COALESCE(S.THU_CHUYEN_KHOAN, 0)
    FROM Sales S
    FULL OUTER JOIN ReturnHeaders H ON H.MANV = S.MANV
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = COALESCE(S.MANV, H.MANV)
    WHERE @TuKhoa IS NULL OR @TuKhoa = N''''
       OR NV.MANV LIKE N''%'' + @TuKhoa + N''%''
       OR NV.TENNV LIKE N''%'' + @TuKhoa + N''%''
    ORDER BY COALESCE(S.DOANH_SO, 0) DESC, NV.TENNV;
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoCaLamViec
    @TuNgay DATE,
    @DenNgay DATE,
    @CuoiCa BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54018, N''Khoảng ngày báo cáo ca làm việc không hợp lệ.'', 1;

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
               SUM(1 - T.BAN) AS SO_PHIEU_TRA, SUM(T.HOAN) AS TIEN_HOAN,
               SUM(THU_TIEN_MAT) AS THU_TIEN_MAT, SUM(THU_CHUYEN_KHOAN) AS THU_CHUYEN_KHOAN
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
        CASE WHEN C.TMCUOICA IS NULL THEN N''Chưa chốt'' ELSE N''Đã chốt'' END,
        COALESCE(S.THU_TIEN_MAT, 0), COALESCE(S.THU_CHUYEN_KHOAN, 0)
    FROM Shifts C
    LEFT JOIN Totals S ON S.MACA = C.MACA
    LEFT JOIN Employees E ON E.MACA = C.MACA
    ORDER BY C.NGAYLAM DESC, C.SOCA, C.MACA;
END;';
EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_BaoCaoVnpayQuay
    @TuNgay DATE, @DenNgay DATE, @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54030, N''Khoảng ngày đối soát VNPAY không hợp lệ.'', 1;
    DECLARE @Now DATETIME2(3) = SYSUTCDATETIME();
    SELECT DATEADD(HOUR, 7, V.NGAY_TAO), V.MA_GIAO_DICH, V.MAHD, R.KET_QUA,
           V.TAI_KHOAN, V.MACA, V.THAM_CHIEU, DATEADD(HOUR, 7, V.NGAY_IPN),
           V.SOTIEN,
           CASE WHEN V.TRANGTHAI = ''CHO_THANH_TOAN'' AND V.HAN_GIU > @Now THEN V.SOTIEN ELSE 0 END,
           CASE WHEN V.MA_GIAO_DICH IS NOT NULL THEN V.SOTIEN ELSE 0 END,
           CASE WHEN H.TRANGTHAI = 1 THEN V.SOTIEN ELSE 0 END,
           CASE WHEN V.MA_GIAO_DICH IS NOT NULL AND ISNULL(H.TRANGTHAI, 0) = 0 THEN V.SOTIEN ELSE 0 END
    FROM dbo.vw_VnpayQuay V
    LEFT JOIN dbo.HOA_DON H ON H.MAHD = V.MAHD
    CROSS APPLY (VALUES (CASE
        WHEN H.TRANGTHAI = 0 THEN N''Hóa đơn đã hủy''
        WHEN V.TRANGTHAI = ''THANH_CONG'' THEN N''Đã lập hóa đơn''
        WHEN V.TRANGTHAI = ''CAN_DOI_SOAT'' THEN N''Cần đối soát''
        WHEN V.TRANGTHAI = ''THAT_BAI'' THEN N''Thất bại''
        WHEN V.TRANGTHAI = ''DA_HUY'' THEN N''Đã dừng chờ''
        WHEN V.HAN_GIU <= @Now THEN N''Hết hạn''
        ELSE N''Chờ thanh toán'' END)) R(KET_QUA)
    WHERE V.NGAY_TAO >= DATEADD(HOUR, -7, CAST(@TuNgay AS DATETIME2))
      AND V.NGAY_TAO < DATEADD(HOUR, 17, CAST(@DenNgay AS DATETIME2))
      AND (@TuKhoa IS NULL OR @TuKhoa = N''''
        OR V.THAM_CHIEU LIKE N''%'' + @TuKhoa + N''%''
        OR V.MA_GIAO_DICH LIKE N''%'' + @TuKhoa + N''%''
        OR V.MAHD LIKE N''%'' + @TuKhoa + N''%''
        OR V.TAI_KHOAN LIKE N''%'' + @TuKhoa + N''%''
        OR R.KET_QUA LIKE N''%'' + @TuKhoa + N''%'')
    ORDER BY V.NGAY_TAO DESC, V.THAM_CHIEU;
END;';
EXEC sys.sp_executesql N'GRANT SELECT ON dbo.vw_GiaoDichShop TO rl_QuanLy, rl_NhanVienKho;
GRANT UPDATE (TRANGTHAI, NGAYCAPNHAT) ON dbo.vw_GiaoDichShop TO rl_QuanLy;
GRANT SELECT, INSERT, UPDATE ON dbo.vw_GiaoDichShop TO rl_OnlineStoreApi;
GRANT EXECUTE ON dbo.sp_BaoCaoVnpayQuay TO rl_QuanLy, rl_KeToan;
GRANT EXECUTE ON dbo.sp_GiaoDichVnpayQuay TO rl_ThuNgan, rl_QuanLy;
GRANT EXECUTE ON dbo.sp_IpnVnpayQuay TO rl_OnlineStoreApi;';

    DROP TRIGGER IF EXISTS dbo.trg_NhatKyMatHangVoucher, dbo.trg_NhatKyKhuyenMai;
    DROP TABLE IF EXISTS dbo.NHAT_KY_KHUYEN_MAI;
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
