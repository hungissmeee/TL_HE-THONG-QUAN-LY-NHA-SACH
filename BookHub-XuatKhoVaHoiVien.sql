-- Từ BookHub #18, #19 hoặc bản đã xếp nhãn. Sao lưu, dừng API, chọn CSDLQLNHASACH và chạy toàn bộ tệp.
-- Giữ nguyên hóa đơn cũ, hồ sơ và nhãn. Không tự gán khách cho chứng từ cũ.
IF @@TRANCOUNT<>0 THROW 51818,N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.',1;
IF DB_NAME()<>N'CSDLQLNHASACH' OR OBJECT_ID(N'dbo.vw_NhanShop',N'V') IS NULL
    OR COL_LENGTH('dbo.CHUONG_TRINH_KM','HANG_AP_DUNG') IS NULL
    OR COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','THAM_CHIEU') IS NULL
    OR OBJECT_ID(N'dbo.vw_SoLuongGiuOnline',N'V') IS NULL
    THROW 51819,N'Cần CSDL BookHub có thanh toán quầy, nhãn Shop và hội viên.',1;

SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
IF OBJECT_ID(N'dbo.PHIEU_XUAT',N'U') IS NULL AND OBJECT_ID(N'dbo.CHI_TIET_PHIEU_XUAT',N'U') IS NULL
BEGIN
CREATE TABLE dbo.PHIEU_XUAT (
    MAPXK VARCHAR(20) NOT NULL PRIMARY KEY,
    KHOA_GUI UNIQUEIDENTIFIER NOT NULL UNIQUE,
    NGAYXUAT DATETIME NOT NULL DEFAULT GETDATE(),
    MANV VARCHAR(20) NOT NULL REFERENCES dbo.NHAN_VIEN(MANV),
    LOAI VARCHAR(16) NOT NULL CHECK (LOAI IN ('HUY','TRA_NCC','NOI_BO','TANG','KHAC')),
    MANCC VARCHAR(20) NULL REFERENCES dbo.NHA_CUNG_CAP(MANCC),
    LY_DO NVARCHAR(255) NULL,
    PHIEN_BAN INT NOT NULL CONSTRAINT DF_PXK_PHIEN_BAN DEFAULT 1,
    CONSTRAINT CK_PXK_LY_DO CHECK (LOAI<>'KHAC' OR NULLIF(LTRIM(RTRIM(LY_DO)),N'') IS NOT NULL),
    NGAYHUY DATETIME NULL,
    NGUOI_HUY VARCHAR(20) NULL REFERENCES dbo.NHAN_VIEN(MANV),
    LY_DO_HUY NVARCHAR(255) NULL,
    CONSTRAINT CK_PXK_NCC CHECK ((LOAI='TRA_NCC' AND MANCC IS NOT NULL)
                               OR (LOAI<>'TRA_NCC' AND MANCC IS NULL)),
    CONSTRAINT CK_PXK_HUY CHECK ((NGAYHUY IS NULL AND NGUOI_HUY IS NULL AND LY_DO_HUY IS NULL)
        OR (NGAYHUY IS NOT NULL AND NGUOI_HUY IS NOT NULL AND LY_DO_HUY IS NOT NULL AND LEN(LTRIM(LY_DO_HUY))>0))
);
CREATE INDEX IX_PXK_NGAY ON dbo.PHIEU_XUAT(NGAYXUAT DESC,MAPXK);

CREATE TABLE dbo.CHI_TIET_PHIEU_XUAT (
    MAPXK VARCHAR(20) NOT NULL REFERENCES dbo.PHIEU_XUAT(MAPXK),
    MASP VARCHAR(20) NOT NULL REFERENCES dbo.SAN_PHAM(MASP) ON UPDATE CASCADE,
    SOLUONG INT NOT NULL CHECK (SOLUONG BETWEEN 1 AND 999999),
    GIAVON DECIMAL(15,2) NOT NULL CHECK (GIAVON>=0),
    PRIMARY KEY (MAPXK,MASP)
);
CREATE INDEX IX_CTPXK_SANPHAM ON dbo.CHI_TIET_PHIEU_XUAT(MASP,MAPXK);
END;
IF OBJECT_ID(N'dbo.PHIEU_XUAT',N'U') IS NULL OR OBJECT_ID(N'dbo.CHI_TIET_PHIEU_XUAT',N'U') IS NULL
    THROW 51817,N'Kiểm tra cấu trúc hai bảng phiếu xuất.',1;
IF COL_LENGTH('dbo.PHIEU_XUAT','PHIEN_BAN') IS NULL
    ALTER TABLE dbo.PHIEU_XUAT ADD PHIEN_BAN INT NOT NULL CONSTRAINT DF_PXK_PHIEN_BAN DEFAULT 1 WITH VALUES;
IF COLUMNPROPERTY(OBJECT_ID('dbo.PHIEU_XUAT'),'LY_DO','AllowsNull')=0
BEGIN
    -- Bản cũ để SQL Server tự đặt tên ràng buộc trên cột LY_DO.
    DECLARE @CheckLyDo SYSNAME;
    SELECT @CheckLyDo=name FROM sys.check_constraints
    WHERE parent_object_id=OBJECT_ID('dbo.PHIEU_XUAT') AND is_system_named=1
      AND parent_column_id=COLUMNPROPERTY(parent_object_id,'LY_DO','ColumnId');
    IF @CheckLyDo IS NOT NULL
    BEGIN
        DECLARE @DropCheck NVARCHAR(400)=N'ALTER TABLE dbo.PHIEU_XUAT DROP CONSTRAINT '+QUOTENAME(@CheckLyDo);
        EXEC sys.sp_executesql @DropCheck;
    END;
    ALTER TABLE dbo.PHIEU_XUAT ALTER COLUMN LY_DO NVARCHAR(255) NULL;
END;
IF OBJECT_ID('dbo.CK_PXK_LY_DO','C') IS NULL
    ALTER TABLE dbo.PHIEU_XUAT WITH CHECK ADD CONSTRAINT CK_PXK_LY_DO
        CHECK (LOAI<>'KHAC' OR NULLIF(LTRIM(RTRIM(LY_DO)),N'') IS NOT NULL);
IF COL_LENGTH('dbo.KHACH_HANG','MAKH_SHOP') IS NOT NULL OR COL_LENGTH('dbo.KHACH_HANG','SDT_QUAY') IS NOT NULL
    THROW 51824,N'Bản đã có hội viên tại quầy cần chạy BookHub-GopKhachHang.sql.',1;
IF COL_LENGTH('dbo.KHACH_HANG','TAO_TAI_QUAY') IS NULL
BEGIN
    ALTER TABLE dbo.KHACH_HANG ADD
        TAO_TAI_QUAY BIT NOT NULL CONSTRAINT DF_KH_QUAY DEFAULT 0 WITH VALUES;
    EXEC(N'ALTER TABLE dbo.KHACH_HANG ADD CONSTRAINT CK_KH_QUAY CHECK
        (TAO_TAI_QUAY=0 OR EMAIL IS NOT NULL OR SDT IS NOT NULL);');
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
EXEC(N'CREATE UNIQUE INDEX UX_KHACH_HANG_ACCOUNT_EMAIL ON dbo.KHACH_HANG(EMAIL)
           WHERE EMAIL IS NOT NULL WITH (DROP_EXISTING=ON);');
EXEC(N'CREATE OR ALTER VIEW dbo.vw_VnpayQuay
AS
SELECT MATT, THAM_CHIEU, PHUONG_THUC, TAI_KHOAN, MANV, MACA, MAKM, TYLEGIAM, SOTIEN,
       NGAYTAO AS NGAY_TAO, HAN_GIU, TRANGTHAI, MA_GIAO_DICH_NCC AS MA_GIAO_DICH,
       NGAYCAPNHAT AS NGAY_IPN, MAHD, MAKH_QUAY
FROM dbo.GIAO_DICH_THANH_TOAN WHERE MADH IS NULL
WITH CHECK OPTION;');
EXEC(N'CREATE OR ALTER VIEW dbo.vw_DanhSachHoaDon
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
) T;');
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
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_IpnVnpayQuay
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
END;');
EXEC(N'CREATE OR ALTER FUNCTION dbo.fn_BienDongSauNhap (@NgayNhap DATETIME, @KiemTraDoiTra BIT)
RETURNS TABLE
AS RETURN (
    SELECT CT.MASP
    FROM dbo.PHIEU_NHAP PN JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
    WHERE PN.TRANGTHAI = 1 AND PN.NGAYNHAP > @NgayNhap
    UNION ALL
    SELECT C.MASP FROM dbo.PHIEU_XUAT X JOIN dbo.CHI_TIET_PHIEU_XUAT C ON C.MAPXK=X.MAPXK
    WHERE X.NGAYXUAT>=@NgayNhap OR X.NGAYHUY>=@NgayNhap
    UNION ALL
    SELECT CT.MASP
    FROM dbo.HOA_DON HD JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
    WHERE HD.TRANGTHAI = 1 AND HD.NGAYLAP > @NgayNhap
    UNION ALL
    SELECT G.MASP
    FROM dbo.GIU_HANG_DON_HANG G JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
    WHERE G.TRANGTHAI = ''DA_XUAT''
      AND DATEADD(hour, 7, COALESCE(D.NGAY_NHAP_LAI, G.NGAYCAPNHAT)) > @NgayNhap
    UNION ALL
    SELECT I.MASP FROM dbo.CHI_TIET_KIEM_TRA_ONLINE I JOIN dbo.BIEN_BAN_TRA_ONLINE B ON B.MADH=I.MADH
    JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=I.MADH AND C.MASP=I.MASP
    WHERE C.SOLUONG>I.SL_LOI AND DATEADD(hour,7,B.NGAY_KIEM)>@NgayNhap
    UNION ALL
    SELECT CT.MASP
    FROM dbo.PHIEU_DOI_TRA P JOIN dbo.CHI_TIET_DOI_TRA CT ON CT.MAPDT = P.MAPDT
    WHERE @KiemTraDoiTra = 1 AND P.NGAY_DOI_TRA > @NgayNhap
      AND (CT.TINHTRANGHANG = 1 OR CT.HINH_THUC_XU_LY = 1)
);');
EXEC(N'CREATE OR ALTER VIEW dbo.vw_BienDongKho
AS
SELECT CT.MASP, PN.NGAYNHAP AS NGAY, PN.MAPN AS CHUNG_TU,
    N''Phiếu nhập'' AS LOAI_CHUNG_TU, N''Nhập hàng'' AS LOAI,
    SUM(COALESCE(CT.SOLUONG, 0)) AS SL_NHAP,
    SUM(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.DONGIA, 0)) AS GT_NHAP,
    CAST(0 AS BIGINT) AS SL_XUAT,
    CAST(0 AS DECIMAL(18, 2)) AS GT_XUAT
FROM dbo.PHIEU_NHAP PN
INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
WHERE ISNULL(PN.TRANGTHAI, 1) = 1
GROUP BY CT.MASP, PN.NGAYNHAP, PN.MAPN

UNION ALL
SELECT C.MASP,X.NGAYXUAT,X.MAPXK,N''Phiếu xuất'',
    CASE X.LOAI WHEN ''HUY'' THEN N''Xuất hủy'' WHEN ''TRA_NCC'' THEN N''Trả nhà cung cấp''
        WHEN ''TANG'' THEN N''Xuất tặng'' WHEN ''NOI_BO'' THEN N''Dùng nội bộ'' ELSE N''Xuất khác'' END,
    0,0,C.SOLUONG,C.SOLUONG*C.GIAVON
FROM dbo.PHIEU_XUAT X JOIN dbo.CHI_TIET_PHIEU_XUAT C ON C.MAPXK=X.MAPXK
UNION ALL
SELECT C.MASP,X.NGAYHUY,X.MAPXK,N''Hủy phiếu xuất'',N''Hoàn kho'',C.SOLUONG,C.SOLUONG*C.GIAVON,0,0
FROM dbo.PHIEU_XUAT X JOIN dbo.CHI_TIET_PHIEU_XUAT C ON C.MAPXK=X.MAPXK
WHERE X.NGAYHUY IS NOT NULL

UNION ALL

SELECT CT.MASP, HD.NGAYLAP, HD.MAHD,
    N''Hóa đơn'', N''Bán hàng'',
    CAST(0 AS BIGINT), CAST(0 AS DECIMAL(18, 2)),
    SUM(COALESCE(CT.SOLUONG, 0)),
    SUM(COALESCE(CT.SOLUONG, 0) * COALESCE(CT.GIAVON, 0))
FROM dbo.HOA_DON HD
INNER JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
WHERE HD.TRANGTHAI = 1
GROUP BY CT.MASP, HD.NGAYLAP, HD.MAHD

UNION ALL

SELECT CTDT.MASP, PDT.NGAY_DOI_TRA, PDT.MAPDT,
    N''Phiếu đổi trả'',
    CASE WHEN CTDT.HINH_THUC_XU_LY = 1 THEN N''Xuất hàng đổi''
         WHEN CTDT.TINHTRANGHANG = 1 THEN N''Nhập lại hàng trả'' ELSE N''Hàng hỏng không nhập lại'' END,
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
    N''Đơn online'', N''Xuất giao hàng'', 0, 0,
    C.SOLUONG, C.SOLUONG * G.GIAVON_XUAT
FROM dbo.GIU_HANG_DON_HANG G
JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = G.MADH AND C.MASP = G.MASP
WHERE G.TRANGTHAI = ''DA_XUAT''

UNION ALL
SELECT G.MASP, DATEADD(hour, 7, D.NGAY_NHAP_LAI), G.MADH,
    N''Hoàn online'', N''Nhập lại hàng hoàn'', C.SOLUONG,
    C.SOLUONG * G.GIAVON_XUAT, 0, 0
FROM dbo.GIU_HANG_DON_HANG G
JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = G.MADH AND C.MASP = G.MASP
JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
WHERE G.TRANGTHAI = ''DA_XUAT'' AND D.NGAY_NHAP_LAI IS NOT NULL
UNION ALL
SELECT C.MASP, DATEADD(hour,7,B.NGAY_KIEM), B.MADH, N''Trả online'',
    N''Nhập lại hàng tốt'', C.SOLUONG-I.SL_LOI, (C.SOLUONG-I.SL_LOI)*G.GIAVON_XUAT, 0, 0
FROM dbo.BIEN_BAN_TRA_ONLINE B JOIN dbo.CHI_TIET_KIEM_TRA_ONLINE I ON B.MADH=I.MADH
JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=I.MADH AND C.MASP=I.MASP
JOIN dbo.GIU_HANG_DON_HANG G ON G.MADH=C.MADH AND G.MASP=C.MASP
WHERE C.SOLUONG>I.SL_LOI;');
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
EXEC(N'CREATE OR ALTER VIEW dbo.vw_PhieuXuat AS
SELECT P.MAPXK,P.NGAYXUAT,P.LOAI,P.MANV,N.TENNV,P.MANCC,S.TENNCC,P.LY_DO,
       P.NGAYHUY,P.NGUOI_HUY,P.LY_DO_HUY,T.SL,T.GIA_TRI,P.PHIEN_BAN
FROM dbo.PHIEU_XUAT P JOIN dbo.NHAN_VIEN N ON N.MANV=P.MANV
LEFT JOIN dbo.NHA_CUNG_CAP S ON S.MANCC=P.MANCC
CROSS APPLY (SELECT SUM(C.SOLUONG) AS SL,SUM(C.SOLUONG*C.GIAVON) AS GIA_TRI
             FROM dbo.CHI_TIET_PHIEU_XUAT C WHERE C.MAPXK=P.MAPXK) T;');
EXEC(N'CREATE OR ALTER VIEW dbo.vw_ChiTietPhieuXuat AS
SELECT C.MAPXK,C.MASP,S.TENSP,S.DVT,C.SOLUONG,C.GIAVON
FROM dbo.CHI_TIET_PHIEU_XUAT C JOIN dbo.SAN_PHAM S ON S.MASP=C.MASP;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_TaoPhieuXuat
    @KhoaGui UNIQUEIDENTIFIER, @Loai VARCHAR(16), @LyDo NVARCHAR(255)=NULL,
    @MaNCC VARCHAR(20), @ChiTiet NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @NV VARCHAR(20)=ORIGINAL_LOGIN(), @Ma VARCHAR(20), @Khoa INT;
    IF NOT EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV=ORIGINAL_LOGIN() AND (
        MANV=''admin'' OR (VAITRO=N''Quản lý'' AND IS_ROLEMEMBER(''rl_QuanLy'')=1)
        OR (VAITRO=N''Nhân viên kho'' AND IS_ROLEMEMBER(''rl_NhanVienKho'')=1)))
        THROW 51801,N''Không có quyền lập phiếu xuất kho.'',1;
    SET @LyDo=NULLIF(TRIM(N'' ''+NCHAR(9)+NCHAR(10)+NCHAR(13) FROM @LyDo),N'''');
    IF @KhoaGui IS NULL OR @Loai IS NULL OR @Loai NOT IN (''HUY'',''TRA_NCC'',''NOI_BO'',''TANG'',''KHAC'')
        OR (@Loai=''KHAC'' AND @LyDo IS NULL) OR ISNULL(ISJSON(@ChiTiet),0)<>1
        THROW 51802,N''Kiểm tra loại xuất, lý do và chi tiết phiếu.'',1;
    DECLARE @Dong TABLE(MASP VARCHAR(20) NOT NULL PRIMARY KEY, SL INT NOT NULL);
    INSERT @Dong SELECT MASP,SL FROM OPENJSON(@ChiTiet)
        WITH (MASP VARCHAR(20) ''$.product_code'',SL INT ''$.quantity'');
    DECLARE @SoDong INT=@@ROWCOUNT;
    IF @SoDong NOT BETWEEN 1 AND 500 OR EXISTS (SELECT 1 FROM @Dong WHERE SL NOT BETWEEN 1 AND 999999)
        THROW 51803,N''Số mặt hàng hoặc số lượng xuất không hợp lệ.'',1;
    BEGIN TRY
        BEGIN TRANSACTION;
        EXEC @Khoa=sys.sp_getapplock @Resource=N''BookHubOnline:StockReservation'',
            @LockMode=''Exclusive'',@LockOwner=''Transaction'',@LockTimeout=10000;
        IF @Khoa<0 THROW 51804,N''Kho đang có giao dịch khác. Vui lòng thử lại.'',1;

        SELECT @Ma=MAPXK FROM dbo.PHIEU_XUAT WHERE KHOA_GUI=@KhoaGui;
        IF @Ma IS NOT NULL
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM dbo.PHIEU_XUAT WHERE MAPXK=@Ma AND MANV=@NV AND LOAI=@Loai
                          AND ISNULL(LY_DO,N'''')=ISNULL(@LyDo,N'''') AND ISNULL(MANCC,'''')=ISNULL(@MaNCC,''''))
                OR (SELECT COUNT(*) FROM dbo.CHI_TIET_PHIEU_XUAT WHERE MAPXK=@Ma)<>@SoDong
                OR EXISTS (SELECT MASP,SL FROM @Dong EXCEPT
                           SELECT MASP,SOLUONG FROM dbo.CHI_TIET_PHIEU_XUAT WHERE MAPXK=@Ma)
                THROW 51805,N''Phiếu đã được lưu với nội dung khác. Hãy tải lại danh sách.'',1;
            COMMIT TRANSACTION;
            SELECT @Ma;
            RETURN;
        END;
        IF (@Loai=''TRA_NCC'' AND NOT EXISTS (SELECT 1 FROM dbo.NHA_CUNG_CAP WITH (HOLDLOCK)
                                            WHERE MANCC=@MaNCC AND IS_DELETED=0))
             OR (@Loai<>''TRA_NCC'' AND @MaNCC IS NOT NULL)
            THROW 51806,N''Kiểm tra nhà cung cấp nhận hàng trả.'',1;

        SET @Ma=''PX''+LEFT(REPLACE(CONVERT(VARCHAR(36),NEWID()),''-'',''''),12);
        INSERT dbo.PHIEU_XUAT (MAPXK,KHOA_GUI,MANV,LOAI,MANCC,LY_DO)
        VALUES (@Ma,@KhoaGui,@NV,@Loai,@MaNCC,@LyDo);
        UPDATE S SET SLTON=S.SLTON-D.SL
        FROM dbo.SAN_PHAM S WITH (UPDLOCK,HOLDLOCK) JOIN @Dong D ON D.MASP=S.MASP
        LEFT JOIN dbo.vw_SoLuongGiuOnline G ON G.MASP=S.MASP
        WHERE S.IS_DELETED=0 AND S.SLTON-COALESCE(G.GIU,0)>=D.SL;
        IF @@ROWCOUNT<>@SoDong
            THROW 51807,N''Không đủ tồn khả dụng hoặc sản phẩm đã ngừng kinh doanh. Chưa xuất mặt hàng nào.'',1;
        INSERT dbo.CHI_TIET_PHIEU_XUAT (MAPXK,MASP,SOLUONG,GIAVON)
        SELECT @Ma,S.MASP,D.SL,S.GIANHAP FROM @Dong D JOIN dbo.SAN_PHAM S ON S.MASP=D.MASP;
        COMMIT TRANSACTION;
        SELECT @Ma;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_HuyPhieuXuat @Ma VARCHAR(20), @LyDo NVARCHAR(255), @PhienBan INT=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF NOT EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV=ORIGINAL_LOGIN()
        AND (MANV=''admin'' OR (VAITRO=N''Quản lý'' AND IS_ROLEMEMBER(''rl_QuanLy'')=1)))
        THROW 51808,N''Không có quyền hủy phiếu xuất.'',1;
    IF NULLIF(LTRIM(RTRIM(@LyDo)),N'''') IS NULL THROW 51809,N''Cần nhập lý do hủy phiếu.'',1;
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @Khoa INT;
        EXEC @Khoa=sys.sp_getapplock @Resource=N''BookHubOnline:StockReservation'',
            @LockMode=''Exclusive'',@LockOwner=''Transaction'',@LockTimeout=10000;
        IF @Khoa<0 THROW 51804,N''Kho đang có giao dịch khác. Vui lòng thử lại.'',1;
        IF @PhienBan IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.PHIEU_XUAT WITH (UPDLOCK,HOLDLOCK)
                                             WHERE MAPXK=@Ma AND PHIEN_BAN<>@PhienBan)
            THROW 51840,N''Phiếu đã thay đổi. Hãy mở lại phiếu.'',1;
        UPDATE dbo.PHIEU_XUAT SET NGAYHUY=GETDATE(),NGUOI_HUY=ORIGINAL_LOGIN(),LY_DO_HUY=@LyDo
        WHERE MAPXK=@Ma AND NGAYHUY IS NULL;
        IF @@ROWCOUNT<>1 THROW 51810,N''Không tìm thấy phiếu xuất hoặc phiếu đã bị hủy.'',1;

        -- Giá vốn có thể đã đổi do nhập bổ sung sau khi xuất.
        UPDATE S SET SLTON=S.SLTON+C.SOLUONG,
            GIANHAP=CONVERT(decimal(15,2),(S.SLTON*S.GIANHAP+C.SOLUONG*C.GIAVON)/(S.SLTON+C.SOLUONG))
        FROM dbo.SAN_PHAM S WITH (UPDLOCK,HOLDLOCK) JOIN dbo.CHI_TIET_PHIEU_XUAT C ON C.MASP=S.MASP
        WHERE C.MAPXK=@Ma;
        COMMIT TRANSACTION;
        SELECT @Ma;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;');
EXEC(N'GRANT SELECT ON dbo.vw_PhieuXuat TO rl_QuanLy,rl_NhanVienKho,rl_KeToan;
GRANT SELECT ON dbo.vw_ChiTietPhieuXuat TO rl_QuanLy,rl_NhanVienKho,rl_KeToan;
GRANT EXECUTE ON dbo.sp_TaoPhieuXuat TO rl_QuanLy,rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_HuyPhieuXuat TO rl_QuanLy;');
EXEC(N'-- Một giao dịch khác cùng mốc DATETIME cũng khóa sửa để tránh đảo thứ tự kho.
CREATE OR ALTER FUNCTION dbo.fn_BienDongSauXuat(@Ma VARCHAR(20), @Ngay DATETIME)
RETURNS TABLE
AS RETURN (
    SELECT MASP FROM dbo.vw_BienDongKho
    -- So sánh cùng độ chính xác với NGAY trong vw_BienDongKho, kể cả mốc .003 giây.
    WHERE NGAY>=CONVERT(DATETIME2(3),@Ngay) AND (SL_NHAP>0 OR SL_XUAT>0)
      AND NOT (LOAI_CHUNG_TU=N''Phiếu xuất'' AND CHUNG_TU=@Ma)
);');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_ChiTietPhieuXuat @Ma VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Ngay DATETIME=(SELECT NGAYXUAT FROM dbo.PHIEU_XUAT WHERE MAPXK=@Ma);
    SELECT C.MASP,C.TENSP,C.DVT,C.SOLUONG,C.GIAVON,
           V.BARCODE,V.ISBN,V.NAMXB,V.TENNXB,V.NGAYSX,V.TENTH,V.XUATXU,
           (SELECT STRING_AGG(T.TENTG,N'', '') FROM dbo.THUOC_TG X JOIN dbo.TAC_GIA T ON T.MATG=X.MATG
            WHERE X.MASP=C.MASP) AS AUTHORS,
           (SELECT STRING_AGG(T.TENTL,N'', '') FROM dbo.THUOC_TL X JOIN dbo.THE_LOAI T ON T.MATL=X.MATL
            WHERE X.MASP=C.MASP) AS GENRES,
           (SELECT TOP (1) URL_ANH FROM dbo.ANH_SAN_PHAM WHERE MASP=C.MASP
            ORDER BY LA_ANH_DAI_DIEN DESC,THUTU,MAANH) AS URL_ANH,
           CASE WHEN EXISTS (SELECT 1 FROM dbo.fn_BienDongSauXuat(@Ma,@Ngay) B WHERE B.MASP=C.MASP)
                THEN 1 ELSE 0 END AS CO_BIEN_DONG
    FROM dbo.vw_ChiTietPhieuXuat C JOIN dbo.vw_ThongTinSanPham V ON V.MASP=C.MASP
    WHERE C.MAPXK=@Ma ORDER BY C.MASP;
END;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_SuaPhieuXuat
    @Ma VARCHAR(20), @PhienBan INT, @Loai VARCHAR(16), @LyDo NVARCHAR(255)=NULL,
    @MaNCC VARCHAR(20), @ChiTiet NVARCHAR(MAX)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF NOT EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV=ORIGINAL_LOGIN() AND (
        MANV=''admin'' OR (VAITRO=N''Quản lý'' AND IS_ROLEMEMBER(''rl_QuanLy'')=1)
        OR (VAITRO=N''Nhân viên kho'' AND IS_ROLEMEMBER(''rl_NhanVienKho'')=1)))
        THROW 51801,N''Không có quyền sửa phiếu xuất kho.'',1;
    SET @LyDo=NULLIF(TRIM(N'' ''+NCHAR(9)+NCHAR(10)+NCHAR(13) FROM @LyDo),N'''');
    IF @Loai IS NULL OR @Loai NOT IN (''HUY'',''TRA_NCC'',''NOI_BO'',''TANG'',''KHAC'')
        OR (@Loai=''KHAC'' AND @LyDo IS NULL) OR ISJSON(@ChiTiet)=0
        THROW 51802,N''Kiểm tra loại xuất, lý do và chi tiết phiếu.'',1;

    DECLARE @Dong TABLE(MASP VARCHAR(20) NOT NULL PRIMARY KEY, SL INT NOT NULL);
    IF @ChiTiet IS NOT NULL
    BEGIN
        INSERT @Dong SELECT MASP,SL FROM OPENJSON(@ChiTiet)
            WITH (MASP VARCHAR(20) ''$.product_code'',SL INT ''$.quantity'');
        IF @@ROWCOUNT NOT BETWEEN 1 AND 500 OR EXISTS (SELECT 1 FROM @Dong WHERE SL NOT BETWEEN 1 AND 999999)
            THROW 51803,N''Số mặt hàng hoặc số lượng xuất không hợp lệ.'',1;
    END;

    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @Khoa INT, @Ngay DATETIME, @HienTai INT;
        EXEC @Khoa=sys.sp_getapplock @Resource=N''BookHubOnline:StockReservation'',
            @LockMode=''Exclusive'',@LockOwner=''Transaction'',@LockTimeout=10000;
        IF @Khoa<0 THROW 51804,N''Kho đang có giao dịch khác. Vui lòng thử lại.'',1;
        SELECT @Ngay=NGAYXUAT,@HienTai=PHIEN_BAN FROM dbo.PHIEU_XUAT WITH (UPDLOCK,HOLDLOCK)
        WHERE MAPXK=@Ma AND NGAYHUY IS NULL;
        IF @Ngay IS NULL THROW 51810,N''Không tìm thấy phiếu xuất hoặc phiếu đã bị hủy.'',1;
        IF @PhienBan IS NULL OR @HienTai<>@PhienBan
            THROW 51840,N''Phiếu đã thay đổi. Hãy mở lại phiếu.'',1;
        IF (@Loai=''TRA_NCC'' AND NOT EXISTS (SELECT 1 FROM dbo.NHA_CUNG_CAP WITH (HOLDLOCK)
                                            WHERE MANCC=@MaNCC AND IS_DELETED=0))
             OR (@Loai<>''TRA_NCC'' AND @MaNCC IS NOT NULL)
            THROW 51806,N''Kiểm tra nhà cung cấp nhận hàng trả.'',1;

        -- NULL chỉ cập nhật thông tin chung. Khóa và kiểm tra cả mã bị bỏ và mã thêm mới.
        IF @ChiTiet IS NOT NULL
        BEGIN
            DECLARE @Hang TABLE(MASP VARCHAR(20) PRIMARY KEY, Cu INT, Moi INT, GiaVon DECIMAL(15,2));
            INSERT @Hang
            SELECT COALESCE(C.MASP,D.MASP),ISNULL(C.SOLUONG,0),ISNULL(D.SL,0),C.GIAVON
            FROM (SELECT MASP,SOLUONG,GIAVON FROM dbo.CHI_TIET_PHIEU_XUAT WHERE MAPXK=@Ma) C
            FULL JOIN @Dong D ON C.MASP=D.MASP;
            DECLARE @SoHang INT=@@ROWCOUNT;
            UPDATE H SET GiaVon=COALESCE(H.GiaVon,S.GIANHAP)
            FROM @Hang H JOIN dbo.SAN_PHAM S WITH (UPDLOCK,HOLDLOCK) ON S.MASP=H.MASP
            LEFT JOIN dbo.vw_SoLuongGiuOnline G ON G.MASP=H.MASP
            WHERE H.Moi=0 OR (S.IS_DELETED=0 AND S.SLTON-COALESCE(G.GIU,0)>=H.Moi-H.Cu);
            IF @@ROWCOUNT<>@SoHang
                THROW 51807,N''Không đủ tồn khả dụng hoặc sản phẩm đã ngừng kinh doanh.'',1;
            IF EXISTS (SELECT 1 FROM @Hang H JOIN dbo.fn_BienDongSauXuat(@Ma,@Ngay) B ON B.MASP=H.MASP)
                THROW 51841,N''Đã có giao dịch kho tiếp theo. Chỉ được sửa thông tin chung.'',1;

            UPDATE S SET SLTON=S.SLTON+(H.Cu-H.Moi)
            FROM dbo.SAN_PHAM S JOIN @Hang H ON H.MASP=S.MASP WHERE H.Cu<>H.Moi;
            DELETE FROM dbo.CHI_TIET_PHIEU_XUAT WHERE MAPXK=@Ma;
            INSERT dbo.CHI_TIET_PHIEU_XUAT (MAPXK,MASP,SOLUONG,GIAVON)
            SELECT @Ma,MASP,Moi,GiaVon FROM @Hang WHERE Moi>0;
        END;
        UPDATE dbo.PHIEU_XUAT SET LOAI=@Loai,LY_DO=@LyDo,MANCC=@MaNCC,PHIEN_BAN=PHIEN_BAN+1
        WHERE MAPXK=@Ma;
        COMMIT TRANSACTION;
        SELECT @Ma;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;');
EXEC(N'GRANT EXECUTE ON dbo.sp_ChiTietPhieuXuat TO rl_QuanLy,rl_NhanVienKho,rl_KeToan;
GRANT EXECUTE ON dbo.sp_SuaPhieuXuat TO rl_QuanLy,rl_NhanVienKho;');
EXEC(N'CREATE OR ALTER VIEW dbo.vw_NhanShop
AS
-- Một nhóm tham gia xếp hạng đúng một lần. Chỉ tính thành viên đang bán trên Shop.
WITH Members AS (
    SELECT P.MASP, M.MANHOM,
           CASE WHEN M.MANHOM IS NULL THEN P.MASP ELSE FIRST_VALUE(P.MASP) OVER (
               PARTITION BY M.MANHOM ORDER BY M.LA_DAI_DIEN DESC, M.THUTU
           ) END AS DAI_DIEN
    FROM dbo.SAN_PHAM P LEFT JOIN dbo.THANH_VIEN_NHOM M ON M.MASP=P.MASP
    WHERE P.IS_DELETED=0 AND P.HIEN_THI_ONLINE=1 AND P.GIABAN>0
), Receipts AS (
    -- NGAYNHAP lấy theo đồng hồ SQL Server trong sp_TaoPhieuNhap, kể cả nhập bổ sung.
    SELECT C.MASP, MAX(P.NGAYNHAP) AS NHAP_CUOI
    FROM dbo.PHIEU_NHAP P JOIN dbo.CHI_TIET_PHIEU_NHAP C ON C.MAPN=P.MAPN
    WHERE P.TRANGTHAI=1 AND P.NGAYNHAP<=GETDATE() AND C.SOLUONG>0
    GROUP BY C.MASP
), Sales AS (
    -- Hóa đơn tại quầy lưu giờ Việt Nam. Chỉ trừ hàng hoàn tiền, đổi ngang vẫn là một lần bán.
    SELECT C.MASP, CONVERT(bigint,C.SOLUONG)-COALESCE(R.SL,0) AS SL
    FROM dbo.HOA_DON H
    JOIN dbo.CHI_TIET_HOA_DON C ON C.MAHD=H.MAHD
    OUTER APPLY (
        SELECT SUM(CONVERT(bigint,T.SOLUONG)) AS SL
        FROM dbo.PHIEU_DOI_TRA P JOIN dbo.CHI_TIET_DOI_TRA T ON T.MAPDT=P.MAPDT
        WHERE P.MAHD=H.MAHD AND T.MASP=C.MASP AND T.HINH_THUC_XU_LY=0
    ) R
    WHERE H.TRANGTHAI=1
      AND H.NGAYLAP>DATEADD(DAY,-30,CONVERT(datetime,DATEADD(HOUR,7,SYSUTCDATETIME())))
      AND H.NGAYLAP<=CONVERT(datetime,DATEADD(HOUR,7,SYSUTCDATETIME()))
    UNION ALL
    SELECT C.MASP, CONVERT(bigint,C.SOLUONG)
    FROM dbo.vw_DonGiaoBaoCao D
    JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=D.MADH
    WHERE D.GIAO_UTC>DATEADD(DAY,-30,CONVERT(datetime2(3),SYSUTCDATETIME()))
      AND D.GIAO_UTC<=CONVERT(datetime2(3),SYSUTCDATETIME())
      AND D.TRANGTHAI_THANH_TOAN IN (''THANH_CONG'',''COD_DA_THU'')
      AND NOT EXISTS (SELECT 1 FROM dbo.BIEN_BAN_TRA_ONLINE B WHERE B.MADH=D.MADH)
      AND NOT EXISTS (SELECT 1 FROM dbo.HOAN_TIEN_ONLINE H WHERE H.MADH=D.MADH)
), Totals AS (
    SELECT M.DAI_DIEN, M.MANHOM, MAX(P.NHAP_CUOI) AS NHAP_CUOI, SUM(COALESCE(S.SL,0)) AS DA_BAN
    FROM Members M LEFT JOIN Sales S ON S.MASP=M.MASP
    LEFT JOIN Receipts P ON P.MASP=M.MASP
    GROUP BY M.DAI_DIEN, M.MANHOM
), Ranked AS (
    SELECT *, ROW_NUMBER() OVER (ORDER BY DA_BAN DESC, DAI_DIEN) AS HANG
    FROM Totals
), AutoLabels AS (
    SELECT *, CONVERT(bit,CASE WHEN NHAP_CUOI>DATEADD(DAY,-30,GETDATE()) THEN 1 ELSE 0 END) AS MOI,
              CONVERT(bit,CASE WHEN DA_BAN>=5 AND HANG<=10 THEN 1 ELSE 0 END) AS BAN_NHIEU
    FROM Ranked
), Labels AS (
    SELECT R.*,
           COALESCE(G.XU_HUONG,P.XU_HUONG,R.MOI) AS XU_HUONG,
           COALESCE(G.PHO_BIEN,P.PHO_BIEN,R.BAN_NHIEU) AS PHO_BIEN
    FROM AutoLabels R
    LEFT JOIN dbo.NHAN_SAN_PHAM_SHOP G ON G.MANHOM=R.MANHOM
    LEFT JOIN dbo.NHAN_SAN_PHAM_SHOP P ON R.MANHOM IS NULL AND P.MASP=R.DAI_DIEN
), Positions AS (
    -- Xếp từng thẻ sau khi xét ngoại lệ. Shop chỉ đọc thứ tự, số liệu gốc dành cho quản lý.
    SELECT L.*,
           CASE WHEN XU_HUONG=1 THEN DENSE_RANK() OVER (
               PARTITION BY XU_HUONG ORDER BY NHAP_CUOI DESC
           ) END AS THU_TU_NHAP,
           CASE WHEN PHO_BIEN=1 THEN DENSE_RANK() OVER (
               PARTITION BY PHO_BIEN ORDER BY DA_BAN DESC
           ) END AS THU_TU_BAN
    FROM Labels L
)
SELECT M.MASP, R.MANHOM, R.DAI_DIEN, R.NHAP_CUOI, R.DA_BAN, R.HANG, R.MOI, R.BAN_NHIEU,
       R.XU_HUONG, R.PHO_BIEN, R.THU_TU_NHAP, R.THU_TU_BAN
FROM Members M JOIN Positions R ON R.DAI_DIEN=M.DAI_DIEN;');
EXEC(N'GRANT SELECT ON dbo.vw_NhanShop TO rl_QuanLy;
GRANT SELECT (MASP, XU_HUONG, PHO_BIEN, THU_TU_NHAP, THU_TU_BAN) ON dbo.vw_NhanShop TO rl_OnlineStoreApi;');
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
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
