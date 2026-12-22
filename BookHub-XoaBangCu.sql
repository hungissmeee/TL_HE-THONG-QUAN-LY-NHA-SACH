-- BOOKHUB | Gộp giao dịch VNPAY và xóa bảng cũ | SQL Server 2017+
-- Dành cho CSDL đã chạy bản có VNPAY_TAI_QUAY hoặc bản đã gộp thanh toán.
-- Dừng API, sao lưu CSDL, chọn CSDLQLNHASACH trong SSMS, chạy TOÀN BỘ tệp ở cửa sổ mới.
-- XÓA lịch sử sửa khuyến mãi. Giữ chương trình, voucher, hóa đơn, giao dịch và chi tiết giỏ.
-- Sau khi chạy, dùng mã nguồn BookHub có vw_GiaoDichShop và vw_VnpayQuay (7616f7c).
-- Không chạy lại tệp cũ tạo VNPAY_TAI_QUAY.

IF @@TRANCOUNT <> 0 OR (2 & @@OPTIONS) = 2
BEGIN
    RAISERROR(N'Hãy mở cửa sổ mới và tắt IMPLICIT_TRANSACTIONS.', 16, 1);
    RETURN;
END;
IF DB_NAME() <> N'CSDLQLNHASACH'
    THROW 54031, N'Chọn đúng CSDLQLNHASACH trong SSMS.', 1;
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
SET NOCOUNT ON;
BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @Khoa INT;
    EXEC @Khoa=sys.sp_getapplock @Resource=N'BookHubOnline:StockReservation',
        @LockMode='Exclusive', @LockOwner='Transaction', @LockTimeout=15000;
    IF @Khoa<0 THROW 54030, N'Kho đang bận. Dừng API và chạy lại.', 1;

    DECLARE @Cu INT=OBJECT_ID('dbo.VNPAY_TAI_QUAY','U'),
            @CT INT=OBJECT_ID('dbo.CHI_TIET_VNPAY_QUAY','U'),
            @GD INT=OBJECT_ID('dbo.GIAO_DICH_THANH_TOAN','U'),
            @NhatKy INT=OBJECT_ID('dbo.NHAT_KY_KHUYEN_MAI','U'),
            @DaGop BIT=0;
    IF @CT IS NULL OR @GD IS NULL OR COL_LENGTH('dbo.HOA_DON','PHUONG_THUC') IS NULL
       OR COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','MATT') IS NULL
       OR OBJECT_ID('dbo.sp_CapMaHoaDon','P') IS NULL OR OBJECT_ID('dbo.sp_IpnVnpayQuay','P') IS NULL
       OR OBJECT_ID('dbo.sp_BaoCaoVnpayQuay','P') IS NULL OR OBJECT_ID('dbo.vw_ChungTuBanTaiQuay','V') IS NULL
        THROW 54031, N'CSDL chưa có bản thanh toán tại quầy đầy đủ. Dùng BookHub-ThanhToan.sql trong mã nguồn mới.', 1;

    -- 1. Chỉ chuyển dữ liệu nếu còn dùng hai bảng giao dịch riêng.
    IF COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','THAM_CHIEU') IS NULL
    BEGIN
        IF @Cu IS NULL OR COL_LENGTH('dbo.CHI_TIET_VNPAY_QUAY','THAM_CHIEU') IS NULL
            OR COL_LENGTH('dbo.CHI_TIET_VNPAY_QUAY','MATT') IS NOT NULL
            THROW 54031, N'Cấu trúc thanh toán chưa đồng nhất. Chưa xóa bảng nào.', 1;
        DECLARE @SoGD BIGINT=(SELECT COUNT_BIG(*) FROM dbo.VNPAY_TAI_QUAY WITH (TABLOCKX,HOLDLOCK));
        IF EXISTS (SELECT 1 FROM dbo.VNPAY_TAI_QUAY V JOIN dbo.GIAO_DICH_THANH_TOAN G WITH (UPDLOCK,HOLDLOCK)
                   ON G.PHUONG_THUC='VNPAY' AND G.MA_GIAO_DICH_NCC=V.MA_GIAO_DICH)
            THROW 54032, N'Trùng số giao dịch VNPAY giữa Shop và quầy. Cần đối soát trước khi nâng cấp.', 1;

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
        EXEC sys.sp_executesql N'INSERT dbo.GIAO_DICH_THANH_TOAN
            (MADH, PHUONG_THUC, MA_GIAO_DICH_NCC, SOTIEN, TRANGTHAI, NGAYTAO, NGAYCAPNHAT,
             MAHD, THAM_CHIEU, TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, HAN_GIU)
        SELECT NULL, ''VNPAY'', MA_GIAO_DICH, SOTIEN, TRANGTHAI, NGAY_TAO, NGAY_IPN,
               MAHD, THAM_CHIEU, TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, HAN_GIU
        FROM dbo.VNPAY_TAI_QUAY;
        IF ROWCOUNT_BIG() <> @SoGD THROW 54033, N''Chưa chuyển đủ giao dịch quầy.'', 1;', N'@SoGD BIGINT', @SoGD;

        -- Đổi khóa của bảng chi tiết ngay tại chỗ, giữ nguyên dòng hàng và đơn giá.
        DECLARE @PK SYSNAME=(SELECT name FROM sys.key_constraints WHERE parent_object_id=@CT AND type='PK'),
                @FK SYSNAME=(SELECT name FROM sys.foreign_keys WHERE parent_object_id=@CT AND referenced_object_id=@Cu);
        IF @PK IS NULL OR @FK IS NULL THROW 54034, N'Không tìm thấy khóa bảng chi tiết cũ.', 1;
        ALTER TABLE dbo.CHI_TIET_VNPAY_QUAY ADD MATT BIGINT NULL;
        EXEC sys.sp_executesql N'
            UPDATE C SET MATT=G.MATT
            FROM dbo.CHI_TIET_VNPAY_QUAY C JOIN dbo.GIAO_DICH_THANH_TOAN G ON G.THAM_CHIEU=C.THAM_CHIEU
            WHERE G.MADH IS NULL AND G.PHUONG_THUC=''VNPAY'';
            IF EXISTS (SELECT 1 FROM dbo.CHI_TIET_VNPAY_QUAY WHERE MATT IS NULL)
                THROW 54034,N''Có chi tiết giỏ hàng chưa liên kết được với giao dịch.'',1;';
        DECLARE @DoiKhoa NVARCHAR(MAX)=N'ALTER TABLE dbo.CHI_TIET_VNPAY_QUAY DROP CONSTRAINT '
                                      +QUOTENAME(@FK)+N', '+QUOTENAME(@PK)+N';';
        EXEC sys.sp_executesql @DoiKhoa;
        EXEC sys.sp_executesql N'ALTER TABLE dbo.CHI_TIET_VNPAY_QUAY ALTER COLUMN MATT BIGINT NOT NULL;';
        EXEC sys.sp_executesql N'ALTER TABLE dbo.CHI_TIET_VNPAY_QUAY WITH CHECK ADD
            PRIMARY KEY (MATT,MASP), FOREIGN KEY (MATT) REFERENCES dbo.GIAO_DICH_THANH_TOAN(MATT);';
        EXEC sys.sp_executesql N'ALTER TABLE dbo.CHI_TIET_VNPAY_QUAY DROP COLUMN THAM_CHIEU;';

        -- Hai view mới và bảy đối tượng dùng trực tiếp bảng cũ. Giữ các báo cáo khác.
EXEC sys.sp_executesql N'CREATE OR ALTER VIEW dbo.vw_GiaoDichShop
AS
SELECT MATT, MADH, PHUONG_THUC, MA_GIAO_DICH_NCC, SOTIEN, TRANGTHAI, NGAYTAO, NGAYCAPNHAT
FROM dbo.GIAO_DICH_THANH_TOAN WHERE MADH IS NOT NULL
WITH CHECK OPTION;';

EXEC sys.sp_executesql N'CREATE OR ALTER VIEW dbo.vw_VnpayQuay
AS
SELECT MATT, THAM_CHIEU, PHUONG_THUC, TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, SOTIEN,
       NGAYTAO AS NGAY_TAO, HAN_GIU, TRANGTHAI, MA_GIAO_DICH_NCC AS MA_GIAO_DICH,
       NGAYCAPNHAT AS NGAY_IPN, MAHD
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
    HD.PHUONG_THUC, V.THAM_CHIEU, V.MA_GIAO_DICH
FROM dbo.HOA_DON HD
LEFT JOIN dbo.vw_VnpayQuay V ON V.MAHD=HD.MAHD
LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = HD.MANV
LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
OUTER APPLY (
    SELECT SUM(CT.DONGIA * CT.SOLUONG) AS TIEN_HANG
    FROM dbo.CHI_TIET_HOA_DON CT
    WHERE CT.MAHD = HD.MAHD
) T;';

EXEC sys.sp_executesql N'CREATE OR ALTER PROCEDURE dbo.sp_TaoHoaDon
    @MANV VARCHAR(20) = NULL,
    @MACA INT = NULL,
    @TIENKHACHDUA DECIMAL(15,2),
    @MAKM VARCHAR(32) = NULL,
    @ChiTietJson NVARCHAR(MAX),
    @PhuongThuc VARCHAR(20) = ''TIEN_MAT''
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
                (THAM_CHIEU,PHUONG_THUC,TAI_KHOAN,MANV,MACA,MAKM,TYLEGIAM,SOTIEN,NGAY_TAO,HAN_GIU)
            VALUES (@Ref,''VNPAY'',@Login,@MANV,@MACA,@MAKM,@TyLeGiam,@TongThanhToan,@Tao,@Han);
            DECLARE @MaTT BIGINT=SCOPE_IDENTITY();
            INSERT dbo.CHI_TIET_VNPAY_QUAY (MATT,MASP,SOLUONG,DONGIA,VAT)
            SELECT @MaTT,MASP,SOLUONG,DONGIA,VAT FROM @Items;
            COMMIT TRANSACTION;
            SELECT @Ref, @TongThanhToan, @Tao, @Han;
            RETURN;
        END;

        INSERT INTO dbo.HOA_DON
            (MAHD, NGAYLAP, TIENKHACHDUA, TRANGTHAI, MANV, MAKM, MACA, PHUONG_THUC)
        VALUES
            (@MAHD, SYSDATETIME(), @TIENKHACHDUA, 1, @MANV, @MAKM, @MACA, @PhuongThuc);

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
                @MAKM VARCHAR(32), @TyLe DECIMAL(5,2), @MAHD VARCHAR(20);
        EXEC @Khoa=sys.sp_getapplock @Resource=N''BookHubOnline:StockReservation'',
            @LockMode=''Exclusive'', @LockOwner=''Transaction'', @LockTimeout=10000;
        IF @Khoa<0 THROW 51130, N''Kho đang có giao dịch khác.'', 1;

        SELECT @MaTT=MATT,@TrangThai=TRANGTHAI,@Tien=SOTIEN,@Han=HAN_GIU,@MANV=MANV,
               @MACA=MACA,@MAKM=MAKM,@TyLe=TYLEGIAM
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
                INSERT dbo.HOA_DON (MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MANV,MAKM,MACA,PHUONG_THUC)
                VALUES (@MAHD,SYSDATETIME(),@Tien,1,@MANV,@MAKM,@MACA,''CHUYEN_KHOAN'');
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

    REVOKE SELECT, INSERT, UPDATE ON dbo.GIAO_DICH_THANH_TOAN FROM rl_OnlineStoreApi;
    REVOKE SELECT ON dbo.GIAO_DICH_THANH_TOAN FROM rl_QuanLy, rl_NhanVienKho;
    REVOKE UPDATE (TRANGTHAI, NGAYCAPNHAT) ON dbo.GIAO_DICH_THANH_TOAN FROM rl_QuanLy;
    EXEC sys.sp_executesql N'GRANT SELECT ON dbo.vw_GiaoDichShop TO rl_QuanLy, rl_NhanVienKho;
GRANT UPDATE (TRANGTHAI, NGAYCAPNHAT) ON dbo.vw_GiaoDichShop TO rl_QuanLy;
GRANT SELECT, INSERT, UPDATE ON dbo.vw_GiaoDichShop TO rl_OnlineStoreApi;';
        SET @DaGop=1;
    END;

    -- 2. Chỉ dọn khi cả hai kênh và các dòng giỏ hàng đã dùng đúng liên kết mới.
    IF OBJECT_ID('dbo.vw_GiaoDichShop','V') IS NULL OR OBJECT_ID('dbo.vw_VnpayQuay','V') IS NULL
       OR COL_LENGTH('dbo.CHI_TIET_VNPAY_QUAY','THAM_CHIEU') IS NOT NULL
       OR EXISTS (
            SELECT 1 FROM (VALUES (@CT,'MATT',@GD,'MATT'),
                (@GD,'MAHD',OBJECT_ID('dbo.HOA_DON'),'MAHD'),
                (@GD,'MADH',OBJECT_ID('dbo.DON_HANG_ONLINE'),'MADH')) T(Bang,Cot,Dich,Khoa)
            WHERE NOT EXISTS (
                SELECT 1 FROM sys.foreign_keys F JOIN sys.foreign_key_columns K ON K.constraint_object_id=F.object_id
                WHERE F.parent_object_id=T.Bang AND F.referenced_object_id=T.Dich
                  AND COL_NAME(T.Bang,K.parent_column_id)=T.Cot AND COL_NAME(T.Dich,K.referenced_column_id)=T.Khoa
                  AND F.is_disabled=0 AND F.is_not_trusted=0))
        THROW 54035, N'Chưa đủ liên kết thanh toán mới. Không thể xóa bảng cũ.', 1;

    IF @Cu IS NOT NULL
    BEGIN
        -- Đối chiếu từng giao dịch và mọi trường đã chuyển, kể cả giao dịch chưa có hóa đơn.
        EXEC sys.sp_executesql N'IF EXISTS (
            SELECT THAM_CHIEU, MAHD, MA_GIAO_DICH, SOTIEN, TRANGTHAI, NGAY_TAO, NGAY_IPN,
                   TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, HAN_GIU
            FROM dbo.VNPAY_TAI_QUAY WITH (TABLOCKX, HOLDLOCK)
            EXCEPT
            SELECT THAM_CHIEU, MAHD, MA_GIAO_DICH_NCC, SOTIEN, TRANGTHAI, NGAYTAO, NGAYCAPNHAT,
                   TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, HAN_GIU
            FROM dbo.GIAO_DICH_THANH_TOAN WITH (HOLDLOCK)
            WHERE MADH IS NULL AND PHUONG_THUC=''VNPAY''
        ) THROW 54036, N''Còn giao dịch quầy chưa chuyển hoặc khác dữ liệu. Đã dừng xóa.'', 1;';
    END;
    DROP TRIGGER IF EXISTS dbo.trg_NhatKyMatHangVoucher, dbo.trg_NhatKyKhuyenMai;
    IF EXISTS (SELECT 1 FROM sys.sql_expression_dependencies D
               JOIN sys.sql_modules M ON M.object_id=D.referencing_id
               WHERE D.referenced_id IN (@Cu,@NhatKy))
        THROW 54037, N'Vẫn còn thủ tục, view hoặc trigger dùng bảng cũ. Đã hoàn tác.', 1;
    DROP TABLE IF EXISTS dbo.VNPAY_TAI_QUAY;
    DROP TABLE IF EXISTS dbo.NHAT_KY_KHUYEN_MAI;
    COMMIT TRANSACTION;

    SELECT CASE WHEN @DaGop=1 THEN N'Đã gộp giao dịch và dọn bảng cũ'
                WHEN @Cu IS NOT NULL OR @NhatKy IS NOT NULL THEN N'Đã dọn bảng cũ'
                ELSE N'Không còn bảng cũ cần xóa' END AS KET_QUA,
           COALESCE(@SoGD,0) AS SO_GIAO_DICH_DA_CHUYEN,
           (SELECT COUNT(*) FROM sys.tables WHERE schema_id=SCHEMA_ID('dbo')) AS SO_BANG_DBO;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
