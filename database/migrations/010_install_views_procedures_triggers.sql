/*
    SQL objects cho CSDLQLNHASACH
    Chay sau database/script.sql (database moi) hoac migration 009 (database cu).
    Yeu cau SQL Server 2016 SP1 tro len (CREATE OR ALTER, OPENJSON).
    File co the chay lai: VIEW, PROCEDURE va TRIGGER duoc CREATE OR ALTER.
*/
USE CSDLQLNHASACH;
GO

-- OPENJSON yêu cầu compatibility level 130; CREATE OR ALTER yêu cầu SQL Server 2016 SP1+.
DECLARE @DatabaseCompatibilityLevel INT =
    (SELECT compatibility_level FROM sys.databases WHERE name = DB_NAME());

IF @DatabaseCompatibilityLevel < 130
    THROW 53000, N'CSDLQLNHASACH cần compatibility level tối thiểu 130 để dùng OPENJSON.', 1;
GO

/* =========================================================
   1. READ MODELS - VIEWS
   ========================================================= */

CREATE OR ALTER VIEW dbo.vw_ThongTinSanPham
AS
SELECT
    SP.MASP, SP.TENSP, SP.DVT, SP.GIANHAP, SP.GIABAN,
    SP.SLTON, SP.VAT, SP.IS_DELETED, SP.BARCODE,
    CASE WHEN S.MASP IS NOT NULL THEN N'Sách'
         WHEN SPK.MASP IS NOT NULL THEN N'Sản phẩm khác'
         ELSE N'Chưa phân loại' END AS LOAI_SAN_PHAM,
    S.ISBN, S.NAMXB, S.MANXB, NXB.TENNXB,
    SPK.NGAYSX, SPK.MATH, TH.TENTH, TH.XUATXU
FROM dbo.SAN_PHAM SP
LEFT JOIN dbo.SACH S ON S.MASP = SP.MASP
LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = SP.MASP
LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH;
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
    PN.TONGTRIGIA, PN.TRANGTHAI, PN.MANV, NV.TENNV,
    PN.MANCC, NCC.TENNCC
FROM dbo.PHIEU_NHAP PN
LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PN.MANV
LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC;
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

CREATE OR ALTER VIEW dbo.vw_DanhSachKhuyenMai
AS
SELECT
    KM.MAKM, KM.TENKM, KM.TYLEGIAM, KM.NGAYBD, KM.NGAYKT,
    ISNULL(KM.IS_DELETED, 0) AS IS_DELETED,
    CASE
        WHEN ISNULL(KM.IS_DELETED, 0) = 1 THEN N'Đã xóa'
        WHEN KM.NGAYBD > SYSDATETIME() THEN N'Sắp diễn ra'
        WHEN KM.NGAYKT < SYSDATETIME() THEN N'Đã kết thúc'
        ELSE N'Đang áp dụng'
    END AS TRANGTHAI
FROM dbo.CHUONG_TRINH_KM KM;
GO

/* =========================================================
   2. TRIGGERS - DATA INTEGRITY
   ========================================================= */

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
    WHERE SP.IS_DELETED = 0
      AND SP.SLTON >= CT.SOLUONG;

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
        INNER JOIN dbo.CHI_TIET_HOA_DON HD WITH (UPDLOCK, HOLDLOCK)
            ON HD.MAHD = A.MAHD AND HD.MASP = A.MASP
        CROSS APPLY (
            SELECT SUM(CT.SOLUONG) AS SOLUONG_DA_XU_LY
            FROM dbo.PHIEU_DOI_TRA P
            INNER JOIN dbo.CHI_TIET_DOI_TRA CT ON CT.MAPDT = P.MAPDT
            WHERE P.MAHD = A.MAHD AND CT.MASP = A.MASP
        ) R
        WHERE R.SOLUONG_DA_XU_LY > HD.SOLUONG
    )
        THROW 51022, N'Tổng số lượng đổi trả vượt quá số lượng đã bán trên hóa đơn.', 1;
END;
GO

/* =========================================================
   3. STORED PROCEDURES - CORE SALES
   ========================================================= */

CREATE OR ALTER PROCEDURE dbo.sp_TaoHoaDon
    @MANV VARCHAR(20) = NULL,
    @MACA INT = NULL,
    @TIENKHACHDUA DECIMAL(15,2),
    @MAKM VARCHAR(20) = NULL,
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
        DECLARE @TienHang DECIMAL(15,2);
        DECLARE @TienGiam DECIMAL(15,2);
        DECLARE @TongThanhToan DECIMAL(15,2);
        DECLARE @MAHD VARCHAR(20);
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
                INNER JOIN dbo.CA_LAM_VIEC C ON C.MACA = L.MACA
                WHERE L.MANV = @MANV
                  AND C.MACA = @MACA
                  AND CAST(C.NGAYLAM AS DATE) = CAST(SYSDATETIME() AS DATE)
                  AND CAST(SYSDATETIME() AS TIME) >= C.TGMO
                  AND CAST(SYSDATETIME() AS TIME) < C.TGDONG
                  AND C.TMCUOICA IS NULL
            )
                THROW 51110, N'Nhân viên chưa đăng ký ca đang diễn ra hoặc ca đã được chốt.', 1;
        END;

        -- Cấp mã trước khi khóa sản phẩm/khuyến mãi để tránh đảo thứ tự khóa
        -- với sp_HuyHoaDon và các giao dịch cập nhật sản phẩm.
        EXEC @CodeLockResult = sys.sp_getapplock
            @Resource = N'CSDLQLNHASACH:HoaDon',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 15000;
        IF @CodeLockResult < 0
            THROW 51115, N'Không thể cấp mã hóa đơn do đang có giao dịch khác. Vui lòng thử lại.', 1;

        SELECT @MAHD = 'HD' + RIGHT(
            '000000' + CONVERT(VARCHAR(18), COALESCE(
                MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAHD, 3, 18))), 0
            ) + 1), 6
        )
        FROM dbo.HOA_DON
        WHERE UPPER(LEFT(MAHD, 2)) = 'HD'
          AND TRY_CONVERT(BIGINT, SUBSTRING(MAHD, 3, 18)) IS NOT NULL;

        IF LEN(@MAHD) > 20
            THROW 51114, N'Đã vượt giới hạn độ dài mã hóa đơn.', 1;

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
            SELECT @TyLeGiam = TYLEGIAM
            FROM dbo.CHUONG_TRINH_KM WITH (UPDLOCK, HOLDLOCK)
            WHERE MAKM = @MAKM
              AND IS_DELETED = 0
              AND NGAYBD <= SYSDATETIME()
              AND NGAYKT >= SYSDATETIME();

            IF @TyLeGiam IS NULL
                THROW 51112, N'Khuyến mãi không tồn tại, đã ngừng hoặc hết hạn.', 1;
        END
        ELSE
            SET @TyLeGiam = 0;

        SELECT @TienHang = SUM(CAST(DONGIA * SOLUONG AS DECIMAL(28,2)))
        FROM @Items;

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
        DECLARE @TongTriGia DECIMAL(15,2);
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

        SELECT @MAPN = 'PN' + RIGHT(
            '000000' + CONVERT(VARCHAR(18), COALESCE(
                MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAPN, 3, 18))), 0
            ) + 1), 6
        )
        FROM dbo.PHIEU_NHAP
        WHERE UPPER(LEFT(MAPN, 2)) = 'PN'
          AND TRY_CONVERT(BIGINT, SUBSTRING(MAPN, 3, 18)) IS NOT NULL;

        IF LEN(@MAPN) > 20
            THROW 51414, N'Đã vượt giới hạn độ dài mã phiếu nhập.', 1;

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

        SELECT @TongTriGia = SUM(CAST(SOLUONG * DONGIA AS DECIMAL(28,2)))
        FROM @Items;

        INSERT INTO dbo.PHIEU_NHAP
            (MAPN, NGAYNHAP, LOAIPHIEUNHAP, SHDNCC,
             TONGTRIGIA, MANV, MANCC, TRANGTHAI)
        VALUES
            (@MAPN, SYSDATETIME(), @LOAIPHIEUNHAP, @SHDNCC,
             @TongTriGia, @MANV, @MANCC, 1);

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
            WHERE SP.MASP IS NULL OR SP.SLTON < D.SOLUONG
        )
            THROW 51505, N'Tồn kho hiện tại không đủ để hoàn tác phiếu nhập.', 1;

        IF EXISTS (
            SELECT 1
            FROM @Details D
            WHERE EXISTS (
                SELECT 1
                FROM dbo.PHIEU_NHAP PN
                INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
                WHERE PN.MAPN <> @MAPN AND PN.TRANGTHAI = 1
                  AND CT.MASP = D.MASP AND PN.NGAYNHAP > @NgayNhap
                UNION ALL
                SELECT 1
                FROM dbo.HOA_DON HD
                INNER JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
                WHERE HD.TRANGTHAI = 1 AND CT.MASP = D.MASP
                  AND HD.NGAYLAP > @NgayNhap
                UNION ALL
                SELECT 1
                FROM dbo.PHIEU_DOI_TRA PDT
                INNER JOIN dbo.CHI_TIET_DOI_TRA CT ON CT.MAPDT = PDT.MAPDT
                WHERE CT.MASP = D.MASP AND PDT.NGAY_DOI_TRA > @NgayNhap
                  AND (CT.TINHTRANGHANG = 1 OR CT.HINH_THUC_XU_LY = 1)
            )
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
        DECLARE @TongTriGia DECIMAL(15,2);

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
            WHERE EXISTS (
                SELECT 1
                FROM dbo.PHIEU_NHAP PN
                INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
                WHERE PN.MAPN <> @MAPN AND PN.TRANGTHAI = 1
                  AND CT.MASP = A.MASP AND PN.NGAYNHAP > @NgayNhap
                UNION ALL
                SELECT 1
                FROM dbo.HOA_DON HD
                INNER JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
                WHERE HD.TRANGTHAI = 1 AND CT.MASP = A.MASP
                  AND HD.NGAYLAP > @NgayNhap
                UNION ALL
                SELECT 1
                FROM dbo.PHIEU_DOI_TRA PDT
                INNER JOIN dbo.CHI_TIET_DOI_TRA CT ON CT.MAPDT = PDT.MAPDT
                WHERE CT.MASP = A.MASP AND PDT.NGAY_DOI_TRA > @NgayNhap
                  AND (CT.TINHTRANGHANG = 1 OR CT.HINH_THUC_XU_LY = 1)
            )
        )
            THROW 51711, N'Không thể sửa chi tiết vì sản phẩm đã có giao dịch kho phát sinh sau phiếu nhập.', 1;

        IF EXISTS (
            SELECT 1 FROM @Affected
            WHERE TON_HIEN_TAI - SL_CU + SL_MOI < 0
        )
            THROW 51712, N'Tồn kho sau điều chỉnh sẽ âm.', 1;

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

        SELECT @TongTriGia = SUM(CAST(SOLUONG * DONGIA AS DECIMAL(28,2)))
        FROM @NewItems;

        UPDATE dbo.PHIEU_NHAP
           SET TONGTRIGIA = @TongTriGia
        WHERE MAPN = @MAPN AND TRANGTHAI = 1;

        IF @@ROWCOUNT <> 1
            THROW 51714, N'Không thể cập nhật tổng trị giá phiếu nhập.', 1;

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

        SELECT @MAPDT = 'PDT' + RIGHT(
            '000000' + CONVERT(VARCHAR(18), COALESCE(
                MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAPDT, 4, 18))), 0
            ) + 1), 6
        )
        FROM dbo.PHIEU_DOI_TRA
        WHERE UPPER(LEFT(MAPDT, 3)) = 'PDT'
          AND TRY_CONVERT(BIGINT, SUBSTRING(MAPDT, 4, 18)) IS NOT NULL;

        IF LEN(@MAPDT) > 20
            THROW 51817, N'Đã vượt giới hạn độ dài mã phiếu đổi trả.', 1;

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
        WHERE SP.IS_DELETED = 0 AND SP.SLTON >= O.SOLUONG;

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
        WHERE SP.SLTON >= R.SOLUONG;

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

        DECLARE @WorkDate DATE;
        DECLARE @StartTime TIME(7);
        DECLARE @EndTime TIME(7);
        DECLARE @StartAt DATETIME2;
        DECLARE @EndAt DATETIME2;
        DECLARE @Now DATETIME2 = SYSDATETIME();
        DECLARE @ClosingCash DECIMAL(15,2);

        SELECT
            @WorkDate = CAST(NGAYLAM AS DATE),
            @StartTime = TGMO,
            @EndTime = TGDONG,
            @ClosingCash = TMCUOICA
        FROM dbo.CA_LAM_VIEC WITH (UPDLOCK, HOLDLOCK)
        WHERE MACA = @MACA;

        IF @WorkDate IS NULL OR @StartTime IS NULL OR @EndTime IS NULL
            THROW 52003, N'Không tìm thấy ca hoặc ca chưa được cấu hình giờ làm.', 1;

        SET @StartAt = DATEADD(
            SECOND, DATEDIFF(SECOND, CAST('00:00:00' AS TIME), @StartTime),
            CAST(@WorkDate AS DATETIME2)
        );
        SET @EndAt = DATEADD(
            SECOND, DATEDIFF(SECOND, CAST('00:00:00' AS TIME), @EndTime),
            DATEADD(DAY, CASE WHEN @EndTime <= @StartTime THEN 1 ELSE 0 END,
                CAST(@WorkDate AS DATETIME2))
        );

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
            INNER JOIN dbo.CA_LAM_VIEC C ON C.MACA = L.MACA
            CROSS APPLY (
                SELECT
                    DATEADD(
                        SECOND,
                        DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGMO),
                        CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                    ) AS ExistingStartAt,
                    DATEADD(
                        SECOND,
                        DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGDONG),
                        DATEADD(DAY, CASE WHEN C.TGDONG <= C.TGMO THEN 1 ELSE 0 END,
                            CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2))
                    ) AS ExistingEndAt
            ) ExistingShift
            WHERE L.MANV = @MANV
              AND C.MACA <> @MACA
              AND @StartAt < ExistingShift.ExistingEndAt
              AND @EndAt > ExistingShift.ExistingStartAt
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
        DECLARE @WorkDate DATE;
        DECLARE @StartTime TIME(7);
        DECLARE @EndTime TIME(7);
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

        SELECT
            @WorkDate = CAST(NGAYLAM AS DATE),
            @StartTime = TGMO,
            @EndTime = TGDONG,
            @ExistingCash = TMCUOICA
        FROM dbo.CA_LAM_VIEC WITH (UPDLOCK, HOLDLOCK)
        WHERE MACA = @MACA;

        IF @WorkDate IS NULL OR @StartTime IS NULL OR @EndTime IS NULL
            THROW 52103, N'Ca làm việc không còn tồn tại hoặc thiếu thời gian hợp lệ.', 1;

        SET @EndAt = DATEADD(
            SECOND,
            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), @EndTime),
            DATEADD(DAY, CASE WHEN @EndTime <= @StartTime THEN 1 ELSE 0 END,
                CAST(@WorkDate AS DATETIME2))
        );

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
           OR @TGMO >= @TGDONG
            THROW 52202, N'Thông tin ca làm việc không hợp lệ.', 1;

        IF @SOCA NOT IN (1, 2, 3)
            THROW 52204, N'Chỉ được tạo ca 1, ca 2 hoặc ca 3.', 1;

        IF NOT (
            (@SOCA = 1 AND @TGMO = CAST('07:00:00' AS TIME(7)) AND @TGDONG = CAST('12:00:00' AS TIME(7)))
            OR (@SOCA = 2 AND @TGMO = CAST('12:00:00' AS TIME(7)) AND @TGDONG = CAST('17:00:00' AS TIME(7)))
            OR (@SOCA = 3 AND @TGMO = CAST('17:00:00' AS TIME(7)) AND @TGDONG = CAST('22:00:00' AS TIME(7)))
        )
            THROW 52205, N'Khung giờ không khớp với ca cố định đã chọn.', 1;

        IF EXISTS (
            SELECT 1 FROM dbo.CA_LAM_VIEC WITH (UPDLOCK, HOLDLOCK)
            WHERE CAST(NGAYLAM AS DATE) = @NGAYLAM AND SOCA = @SOCA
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

        SELECT
            @StartAt = DATEADD(
                SECOND,
                DATEDIFF(SECOND, CAST('00:00:00' AS TIME), TGMO),
                CAST(CAST(NGAYLAM AS DATE) AS DATETIME2)
            ),
            @ClosingCash = TMCUOICA
        FROM dbo.CA_LAM_VIEC WITH (UPDLOCK, HOLDLOCK)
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

CREATE OR ALTER PROCEDURE dbo.sp_TaoKhuyenMai
    @TENKM NVARCHAR(100),
    @TYLEGIAM DECIMAL(5,2),
    @NGAYBD DATETIME,
    @NGAYKT DATETIME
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

        DECLARE @NextKm BIGINT;
        DECLARE @MAKM VARCHAR(20);
        SELECT @NextKm = COALESCE(
            MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAKM, 3, 18))), 0
        ) + 1
        FROM dbo.CHUONG_TRINH_KM WITH (TABLOCKX, HOLDLOCK)
        WHERE UPPER(LEFT(MAKM, 2)) = 'KM'
          AND TRY_CONVERT(BIGINT, SUBSTRING(MAKM, 3, 18)) IS NOT NULL;

        SET @MAKM = 'KM' + CASE
            WHEN @NextKm < 1000000 THEN RIGHT('000000' + CONVERT(VARCHAR(18), @NextKm), 6)
            ELSE CONVERT(VARCHAR(18), @NextKm)
        END;

        INSERT INTO dbo.CHUONG_TRINH_KM
            (MAKM, TENKM, TYLEGIAM, NGAYBD, NGAYKT, IS_DELETED)
        VALUES (@MAKM, @TENKM, @TYLEGIAM, @NGAYBD, @NGAYKT, 0);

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
    @MAKM VARCHAR(20),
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
    @MAKM VARCHAR(20)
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
    @NGAYSX DATETIME = NULL,
    @MATH VARCHAR(20) = NULL,
    @AuthorsJson NVARCHAR(MAX) = N'[]',
    @GenresJson NVARCHAR(MAX) = N'[]'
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

        IF ISJSON(@AuthorsJson) <> 1 OR ISJSON(@GenresJson) <> 1
            THROW 53204, N'Danh sách tác giả hoặc thể loại không phải JSON hợp lệ.', 1;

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

        INSERT INTO @Authors (MATG)
        SELECT DISTINCT TRY_CONVERT(VARCHAR(20), [value])
        FROM OPENJSON(@AuthorsJson)
        WHERE NULLIF(LTRIM(RTRIM([value])), '') IS NOT NULL;

        INSERT INTO @Genres (MATL)
        SELECT DISTINCT TRY_CONVERT(VARCHAR(20), [value])
        FROM OPENJSON(@GenresJson)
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

        IF @IsCreate = 1
        BEGIN
            INSERT INTO dbo.SAN_PHAM
                (MASP, TENSP, DVT, GIANHAP, GIABAN, SLTON, VAT, IS_DELETED, BARCODE)
            VALUES
                (@Code, @TENSP, @DVT, 0, @GIABAN, 0, @VAT, 0, @BARCODE);

            IF @LOAI = 'book'
            BEGIN
                INSERT INTO dbo.SACH (MASP, ISBN, NAMXB, MANXB)
                VALUES (@Code, @ISBN, @NAMXB, @MANXB);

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
            SET @Code = @MASP;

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
                   GIABAN = CASE WHEN @IsManager = 1 THEN @GIABAN ELSE GIABAN END
            WHERE MASP = @Code AND IS_DELETED = 0;

            IF @LOAI = 'book'
            BEGIN
                UPDATE dbo.SACH
                   SET ISBN = @ISBN,
                       NAMXB = @NAMXB,
                       MANXB = @MANXB
                WHERE MASP = @Code;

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


/* =========================================================
   3. INVOICE READ / VALIDATION PROCEDURES
   ========================================================= */

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinNhanVienVaCaHienTai
    @MANV VARCHAR(20),
    @LaAdmin BIT = 0
AS
BEGIN
    SET NOCOUNT ON;

    IF @LaAdmin = 1
    BEGIN
        SELECT
            NV.MANV,
            CASE
                WHEN NV.MANV IS NULL THEN N'Admin'
                ELSE COALESCE(NV.TENNV, NV.MANV)
            END AS TENNV,
            COALESCE(NV.VAITRO, N'Quản trị hệ thống') AS VAITRO,
            CAST(NULL AS INT) AS MACA,
            CAST(NULL AS INT) AS SOCA,
            CAST(NULL AS DATETIME) AS NGAYLAM,
            CAST(NULL AS TIME) AS TGMO,
            CAST(NULL AS TIME) AS TGDONG
        FROM (VALUES (1)) AS V(N)
        LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = @MANV;
        RETURN;
    END;

    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    SELECT TOP (1)
        NV.MANV, NV.TENNV, NV.VAITRO,
        C.MACA, C.SOCA, C.NGAYLAM, C.TGMO, C.TGDONG
    FROM dbo.NHAN_VIEN NV
    INNER JOIN dbo.LAMCA L ON L.MANV = NV.MANV
    INNER JOIN dbo.vw_ThongTinCaLamViec C ON C.MACA = L.MACA
    WHERE NV.MANV = @MANV
      AND C.NGAYLAM_NGAY = CONVERT(DATE, @Now)
      AND @Now >= C.StartAt
      AND @Now < C.EndAt
      AND C.TMCUOICA IS NULL
    ORDER BY C.SOCA;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachKhuyenMaiDangApDung
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    SELECT MAKM, TENKM, TYLEGIAM
    FROM dbo.vw_DanhSachKhuyenMai
    WHERE NGAYBD <= @Now
      AND NGAYKT >= @Now
      AND IS_DELETED = 0
    ORDER BY TENKM;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachHoaDon
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 51128, N'Khoảng ngày lọc hóa đơn không hợp lệ.', 1;

    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    SELECT
        V.MAHD, V.NGAYLAP, V.MANV, V.TENNV,
        V.MACA, V.SOCA, V.TIENKHACHDUA,
        V.TONG_THANH_TOAN, V.TRANGTHAI
    FROM dbo.vw_DanhSachHoaDon V
    WHERE V.NGAYLAP >= @TuNgay
      AND V.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
      AND (
          @TuKhoa IS NULL
          OR V.MAHD LIKE N'%' + @TuKhoa + N'%'
          OR V.MANV LIKE N'%' + @TuKhoa + N'%'
          OR V.TENNV LIKE N'%' + @TuKhoa + N'%'
          OR CONVERT(NVARCHAR(20), V.MACA) LIKE N'%' + @TuKhoa + N'%'
          OR CONVERT(NVARCHAR(20), V.SOCA) LIKE N'%' + @TuKhoa + N'%'
          OR V.MAKM LIKE N'%' + @TuKhoa + N'%'
          OR V.TENKM LIKE N'%' + @TuKhoa + N'%'
          OR EXISTS (
              SELECT 1
              FROM dbo.CHI_TIET_HOA_DON CT
              INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
              WHERE CT.MAHD = V.MAHD
                AND (CT.MASP LIKE N'%' + @TuKhoa + N'%'
                     OR SP.TENSP LIKE N'%' + @TuKhoa + N'%')
          )
      )
    ORDER BY V.NGAYLAP DESC, V.MAHD DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinHoaDon
    @MAHD VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        HD.MAHD, HD.NGAYLAP, HD.TIENKHACHDUA,
        HD.TRANGTHAI, HD.MANV, NV.TENNV, NV.VAITRO,
        HD.MACA, C.SOCA, C.NGAYLAM, C.TGMO, C.TGDONG,
        HD.MAKM, KM.TENKM, KM.TYLEGIAM
    FROM dbo.HOA_DON HD
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = HD.MANV
    LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
    LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
    WHERE HD.MAHD = @MAHD;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietDongHoaDon
    @MAHD VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        CT.MASP, SP.TENSP, SP.DVT,
        CT.DONGIA, CT.SOLUONG, CT.VAT
    FROM dbo.CHI_TIET_HOA_DON CT
    LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
    WHERE CT.MAHD = @MAHD
    ORDER BY CT.MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_KiemTraGiaVaVATHoaDon
    @ChiTietJson NVARCHAR(MAX),
    @MAKM VARCHAR(20) = NULL,
    @TyLeGiamDuKien DECIMAL(5,2) = 0
AS
BEGIN
    SET NOCOUNT ON;

    IF ISJSON(@ChiTietJson) <> 1
        THROW 51120, N'Danh sách kiểm tra giỏ hàng không phải JSON hợp lệ.', 1;
    IF @TyLeGiamDuKien IS NULL OR @TyLeGiamDuKien < 0 OR @TyLeGiamDuKien > 100
        THROW 51121, N'Tỷ lệ giảm dự kiến không hợp lệ.', 1;

    DECLARE @Items TABLE (
        MASP VARCHAR(20) NOT NULL PRIMARY KEY,
        DONGIA DECIMAL(15,2) NOT NULL,
        VAT DECIMAL(5,2) NOT NULL
    );
    DECLARE @CurrentProducts TABLE (
        MASP VARCHAR(20) NOT NULL PRIMARY KEY,
        GIANHAP DECIMAL(15,2) NOT NULL
    );

    INSERT INTO @Items (MASP, DONGIA, VAT)
    SELECT MASP, DONGIA, VAT
    FROM OPENJSON(@ChiTietJson)
    WITH (
        MASP VARCHAR(20) '$.product_code',
        DONGIA DECIMAL(15,2) '$.price',
        VAT DECIMAL(5,2) '$.vat'
    );

    IF (SELECT COUNT(*) FROM @Items) <> (SELECT COUNT(*) FROM OPENJSON(@ChiTietJson))
        THROW 51122, N'Giỏ hàng có mã sản phẩm trùng hoặc thiếu dữ liệu.', 1;
    IF EXISTS (SELECT 1 FROM @Items WHERE DONGIA <= 0 OR VAT < 0 OR VAT > 100)
        THROW 51123, N'Giá bán hoặc VAT trong giỏ hàng không hợp lệ.', 1;

    INSERT INTO @CurrentProducts (MASP, GIANHAP)
    SELECT SP.MASP, SP.GIANHAP
    FROM @Items I
    INNER JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)
        ON SP.MASP = I.MASP
    WHERE ISNULL(SP.IS_DELETED, 0) = 0
      AND SP.GIABAN = I.DONGIA
      AND SP.VAT = I.VAT;

    IF (SELECT COUNT(*) FROM @CurrentProducts) <> (SELECT COUNT(*) FROM @Items)
        THROW 51124, N'Sản phẩm không còn hoạt động hoặc giá bán/VAT đã thay đổi. Hãy tải lại giỏ hàng.', 1;

    IF @MAKM IS NULL
    BEGIN
        IF @TyLeGiamDuKien <> 0
            THROW 51125, N'Không có mã khuyến mãi nhưng tỷ lệ giảm dự kiến khác 0.', 1;
    END
    ELSE
    BEGIN
        DECLARE @CurrentDiscount DECIMAL(5,2);
        DECLARE @Now DATETIME2(7) = SYSDATETIME();

        SELECT @CurrentDiscount = TYLEGIAM
        FROM dbo.CHUONG_TRINH_KM WITH (UPDLOCK, HOLDLOCK)
        WHERE MAKM = @MAKM
          AND NGAYBD <= @Now
          AND NGAYKT >= @Now
          AND ISNULL(IS_DELETED, 0) = 0;

        IF @CurrentDiscount IS NULL OR @CurrentDiscount <> @TyLeGiamDuKien
            THROW 51126, N'Chương trình khuyến mãi đã hết hạn hoặc thay đổi tỷ lệ giảm. Hãy tải lại biểu mẫu trước khi thanh toán.', 1;
    END;

    SELECT MASP, GIANHAP
    FROM @CurrentProducts
    ORDER BY MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_XacNhanCaHienTai
    @MANV VARCHAR(20),
    @MACA INT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Now DATETIME2(7) = SYSDATETIME();

    IF NOT EXISTS (
        SELECT 1
        FROM dbo.NHAN_VIEN NV WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN dbo.LAMCA L WITH (UPDLOCK, HOLDLOCK)
            ON L.MANV = NV.MANV
        INNER JOIN dbo.CA_LAM_VIEC C WITH (UPDLOCK, HOLDLOCK)
            ON C.MACA = L.MACA
        CROSS APPLY (
            SELECT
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
                ) AS EndAt
        ) AS ShiftTime
        WHERE NV.MANV = @MANV
          AND C.MACA = @MACA
          AND C.NGAYLAM >= CONVERT(DATE, @Now)
          AND C.NGAYLAM < DATEADD(DAY, 1, CONVERT(DATE, @Now))
          AND @Now >= ShiftTime.StartAt
          AND @Now < ShiftTime.EndAt
          AND C.TMCUOICA IS NULL
    )
        THROW 51127, N'Ca làm việc đã kết thúc, đã được chốt hoặc nhân viên không còn đăng ký hiệu lực.', 1;

    SELECT CAST(1 AS BIT) AS SUCCESS;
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

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachHoaDonDuDieuKienDoiTra
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Today DATE = CONVERT(DATE, SYSDATETIME());

    SELECT MAHD, NGAYLAP
    FROM dbo.HOA_DON
    WHERE ISNULL(TRANGTHAI, 0) = 1
      AND NGAYLAP >= @Today
      AND NGAYLAP < DATEADD(DAY, 1, @Today)
    ORDER BY NGAYLAP DESC, MAHD DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinHoaDonDoiTra
    @MAHD VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Today DATE = CONVERT(DATE, SYSDATETIME());

    SELECT HD.NGAYLAP, COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM
    FROM dbo.HOA_DON HD
    LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
    WHERE HD.MAHD = @MAHD
      AND ISNULL(HD.TRANGTHAI, 0) = 1
      AND HD.NGAYLAP >= @Today
      AND HD.NGAYLAP < DATEADD(DAY, 1, @Today);
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DongHangHoaDonDoiTra
    @MAHD VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        CT.MASP,
        COALESCE(SP.TENSP, N'(Sản phẩm không còn trong danh mục)'),
        COALESCE(SP.DVT, N''),
        COALESCE(CT.SOLUONG, 0),
        COALESCE(R.DA_XU_LY, 0),
        COALESCE(R.DA_HOAN_TIEN, 0),
        COALESCE(CT.DONGIA, 0)
    FROM dbo.CHI_TIET_HOA_DON CT
    LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
    OUTER APPLY (
        SELECT
            SUM(COALESCE(CTDT.SOLUONG, 0)) AS DA_XU_LY,
            SUM(
                CASE WHEN ISNULL(CTDT.HINH_THUC_XU_LY, 0) = 0
                     THEN COALESCE(CTDT.SOLUONG, 0)
                     ELSE 0 END
            ) AS DA_HOAN_TIEN
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        WHERE PDT.MAHD = CT.MAHD
          AND CTDT.MASP = CT.MASP
    ) R
    WHERE CT.MAHD = @MAHD
    ORDER BY CT.MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachPhieuDoiTra
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 51830, N'Khoảng ngày lọc phiếu đổi trả không hợp lệ.', 1;

    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    SELECT
        PDT.MAPDT, PDT.NGAY_DOI_TRA, COALESCE(PDT.MAHD, ''),
        COALESCE(NV.TENNV, PDT.MANV, ''), COALESCE(PDT.LY_DO, ''),
        COALESCE(CT.TONG_SOLUONG, 0), COALESCE(PDT.TONG_TIEN_HOAN, 0)
    FROM dbo.PHIEU_DOI_TRA PDT
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PDT.MANV
    OUTER APPLY (
        SELECT SUM(COALESCE(CTDT.SOLUONG, 0)) AS TONG_SOLUONG
        FROM dbo.CHI_TIET_DOI_TRA CTDT
        WHERE CTDT.MAPDT = PDT.MAPDT
    ) CT
    WHERE PDT.NGAY_DOI_TRA >= @TuNgay
      AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
      AND (
          @TuKhoa IS NULL
          OR PDT.MAPDT LIKE N'%' + @TuKhoa + N'%'
          OR PDT.MAHD LIKE N'%' + @TuKhoa + N'%'
          OR PDT.MANV LIKE N'%' + @TuKhoa + N'%'
          OR NV.TENNV LIKE N'%' + @TuKhoa + N'%'
          OR PDT.LY_DO LIKE N'%' + @TuKhoa + N'%'
      )
    ORDER BY PDT.NGAY_DOI_TRA DESC, PDT.MAPDT DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinPhieuDoiTra
    @MAPDT VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        PDT.MAPDT, PDT.NGAY_DOI_TRA, PDT.LY_DO,
        PDT.TONG_TIEN_HOAN, PDT.MAHD, PDT.MANV,
        COALESCE(NV.TENNV, N''), HD.NGAYLAP
    FROM dbo.PHIEU_DOI_TRA PDT
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PDT.MANV
    LEFT JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
    WHERE PDT.MAPDT = @MAPDT;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietDongDoiTra
    @MAPDT VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        CT.MASP,
        COALESCE(SP.TENSP, N'(Sản phẩm không còn trong danh mục)'),
        CT.SOLUONG, CT.TINHTRANGHANG, CT.HINH_THUC_XU_LY
    FROM dbo.CHI_TIET_DOI_TRA CT
    LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
    WHERE CT.MAPDT = @MAPDT
    ORDER BY CT.MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachSanPhamXoaMemChoHoan
    @MaSanPhamJson NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;

    IF ISJSON(@MaSanPhamJson) <> 1
        THROW 51831, N'Danh sách mã sản phẩm không phải JSON hợp lệ.', 1;

    DECLARE @Codes TABLE (MASP VARCHAR(20) NOT NULL PRIMARY KEY);

    INSERT INTO @Codes (MASP)
    SELECT DISTINCT CONVERT(VARCHAR(20), [value])
    FROM OPENJSON(@MaSanPhamJson)
    WHERE NULLIF(LTRIM(RTRIM([value])), N'') IS NOT NULL;

    SELECT SP.MASP, SP.TENSP
    FROM dbo.SAN_PHAM SP
    INNER JOIN @Codes C ON C.MASP = SP.MASP
    WHERE ISNULL(SP.IS_DELETED, 0) = 1
    ORDER BY SP.TENSP, SP.MASP;
END;
GO


/* =========================================================
   3. IMPORT READ / STOCK HISTORY PROCEDURES
   ========================================================= */

CREATE OR ALTER PROCEDURE dbo.sp_NhanVienLapPhieuNhap
    @MANV VARCHAR(20),
    @LaAdmin BIT = 0
AS
BEGIN
    SET NOCOUNT ON;

    IF @LaAdmin = 1
    BEGIN
        SELECT
            NV.MANV,
            CASE
                WHEN NV.MANV IS NULL THEN N'Admin'
                ELSE COALESCE(NV.TENNV, NV.MANV)
            END AS TENNV,
            CASE
                WHEN NV.MANV IS NULL THEN N'Quản lý'
                ELSE COALESCE(NV.VAITRO, N'')
            END AS VAITRO
        FROM (VALUES (1)) AS V(N)
        LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = @MANV;
        RETURN;
    END;

    SELECT MANV, TENNV, VAITRO
    FROM dbo.NHAN_VIEN
    WHERE MANV = @MANV;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhaCungCapChoPhieuNhap
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MANCC, TENNCC
    FROM dbo.NHA_CUNG_CAP
    WHERE ISNULL(IS_DELETED, 0) = 0
    ORDER BY TENNCC, MANCC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachPhieuNhap
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 51430, N'Khoảng ngày lọc phiếu nhập không hợp lệ.', 1;

    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    SELECT
        V.MAPN, V.NGAYNHAP, V.MANV, V.TENNV,
        V.MANCC, V.TENNCC, V.LOAIPHIEUNHAP,
        V.SHDNCC, V.TONGTRIGIA, ISNULL(V.TRANGTHAI, 1)
    FROM dbo.vw_DanhSachPhieuNhap V
    WHERE V.NGAYNHAP >= @TuNgay
      AND V.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
      AND (
          @TuKhoa IS NULL
          OR V.MAPN LIKE N'%' + @TuKhoa + N'%'
          OR V.SHDNCC LIKE N'%' + @TuKhoa + N'%'
          OR V.MANV LIKE N'%' + @TuKhoa + N'%'
          OR V.TENNV LIKE N'%' + @TuKhoa + N'%'
          OR V.MANCC LIKE N'%' + @TuKhoa + N'%'
          OR V.TENNCC LIKE N'%' + @TuKhoa + N'%'
      )
    ORDER BY V.NGAYNHAP DESC, V.MAPN DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinPhieuNhap
    @MAPN VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        PN.MAPN, PN.NGAYNHAP, PN.LOAIPHIEUNHAP, PN.SHDNCC,
        PN.TONGTRIGIA, PN.MANV, NV.TENNV, PN.MANCC,
        NCC.TENNCC, NCC.SDT, NCC.DIACHI, NCC.MST, PN.TRANGTHAI
    FROM dbo.PHIEU_NHAP PN
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PN.MANV
    LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC
    WHERE PN.MAPN = @MAPN;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietPhieuNhap
    @MAPN VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MASP, TENSP, DVT, SOLUONG, DONGIA, VAT
    FROM dbo.vw_ChiTietPhieuNhap
    WHERE MAPN = @MAPN
    ORDER BY TENSP, MASP;
END;
GO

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

    SELECT
        CT.MASP,
        CAST(
            CASE
                WHEN EXISTS (
                    SELECT 1
                    FROM dbo.PHIEU_NHAP PN
                    INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT_PN
                        ON CT_PN.MAPN = PN.MAPN
                    WHERE PN.MAPN <> @MAPN
                      AND ISNULL(PN.TRANGTHAI, 1) = 1
                      AND CT_PN.MASP = CT.MASP
                      AND PN.NGAYNHAP > @NgayNhap
                )
                OR EXISTS (
                    SELECT 1
                    FROM dbo.HOA_DON HD
                    INNER JOIN dbo.CHI_TIET_HOA_DON CT_HD
                        ON CT_HD.MAHD = HD.MAHD
                    WHERE ISNULL(HD.TRANGTHAI, 0) = 1
                      AND CT_HD.MASP = CT.MASP
                      AND HD.NGAYLAP > @NgayNhap
                )
                OR (
                    @KiemTraDoiTra = 1
                    AND EXISTS (
                        SELECT 1
                        FROM dbo.PHIEU_DOI_TRA PDT
                        INNER JOIN dbo.CHI_TIET_DOI_TRA CT_DT
                            ON CT_DT.MAPDT = PDT.MAPDT
                        WHERE CT_DT.MASP = CT.MASP
                          AND PDT.NGAY_DOI_TRA > @NgayNhap
                          AND (
                              ISNULL(CT_DT.TINHTRANGHANG, 0) = 1
                              OR ISNULL(CT_DT.HINH_THUC_XU_LY, 0) = 1
                          )
                    )
                )
                THEN 1 ELSE 0
            END AS BIT
        ) AS HAS_LATER_MOVEMENT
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

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachKhuyenMai
    @TuKhoa NVARCHAR(200) = NULL,
    @HienThiDaXoa BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    SELECT
        MAKM, TENKM, TYLEGIAM, NGAYBD, NGAYKT,
        IS_DELETED, TRANGTHAI
    FROM dbo.vw_DanhSachKhuyenMai
    WHERE (@HienThiDaXoa = 1 OR IS_DELETED = 0)
      AND (
          @TuKhoa IS NULL
          OR MAKM LIKE N'%' + @TuKhoa + N'%'
          OR TENKM LIKE N'%' + @TuKhoa + N'%'
      )
    ORDER BY
        CASE WHEN IS_DELETED = 0 THEN 0 ELSE 1 END,
        NGAYBD DESC, MAKM DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinKhuyenMai
    @MAKM VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        MAKM, TENKM, TYLEGIAM, NGAYBD, NGAYKT,
        IS_DELETED, TRANGTHAI
    FROM dbo.vw_DanhSachKhuyenMai
    WHERE MAKM = @MAKM;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DuKienMaKhuyenMai
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @LastNumber BIGINT;
    SELECT @LastNumber = COALESCE(
        MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAKM, 3, 18))), 0
    )
    FROM dbo.CHUONG_TRINH_KM WITH (TABLOCKX, HOLDLOCK)
    WHERE UPPER(LEFT(MAKM, 2)) = 'KM'
      AND TRY_CONVERT(BIGINT, SUBSTRING(MAKM, 3, 18)) IS NOT NULL;

    DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
    DECLARE @Code VARCHAR(20) = 'KM' + CASE
        WHEN LEN(@Number) < 6
            THEN REPLICATE('0', 6 - LEN(@Number)) + @Number
        ELSE @Number
    END;

    IF LEN(@Code) > 20
        THROW 52501, N'Mã khuyến mãi vượt quá 20 ký tự.', 1;

    SELECT @Code AS MAKM;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhaCungCap
    @TuKhoa NVARCHAR(200) = NULL,
    @HienThiNgung BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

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

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinNhaCungCap
    @MANCC VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MANCC, TENNCC, SDT, DIACHI, MST, ISNULL(IS_DELETED, 0)
    FROM dbo.NHA_CUNG_CAP
    WHERE MANCC = @MANCC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DuKienMaNhaCungCap
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @LastNumber BIGINT;
    SELECT @LastNumber = COALESCE(
        MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANCC, 4, 17))), 0
    )
    FROM dbo.NHA_CUNG_CAP
    WHERE UPPER(LEFT(MANCC, 3)) = 'NCC'
      AND TRY_CONVERT(BIGINT, SUBSTRING(MANCC, 4, 17)) IS NOT NULL;

    DECLARE @Number VARCHAR(17) = CONVERT(VARCHAR(17), @LastNumber + 1);
    DECLARE @Code VARCHAR(20) = 'NCC' + CASE
        WHEN LEN(@Number) < 3
            THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
        ELSE @Number
    END;

    IF LEN(@Code) > 20
        THROW 52502, N'Mã nhà cung cấp đã vượt quá 20 ký tự.', 1;

    SELECT @Code AS MANCC;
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

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinNhanVien
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MANV, TENNV, VAITRO, SDT
    FROM dbo.NHAN_VIEN
    WHERE MANV = @MANV;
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

CREATE OR ALTER PROCEDURE dbo.sp_LayTenCSDLHienTai
AS
BEGIN
    SET NOCOUNT ON;
    SELECT DB_NAME() AS DATABASE_NAME;
END;
GO


/* =========================================================
   3. PRODUCT READ / LOOKUP PROCEDURES
   ========================================================= */

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachSanPham
    @TuKhoa NVARCHAR(200) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    SELECT
        V.MASP, V.TENSP, V.LOAI_SAN_PHAM,
        V.DVT, V.GIANHAP, V.GIABAN, V.SLTON, V.VAT, V.BARCODE
    FROM dbo.vw_ThongTinSanPham V
    WHERE V.IS_DELETED = 0
      AND (
          @TuKhoa IS NULL
          OR V.MASP LIKE N'%' + @TuKhoa + N'%'
          OR V.TENSP LIKE N'%' + @TuKhoa + N'%'
          OR V.BARCODE LIKE N'%' + @TuKhoa + N'%'
          OR V.DVT LIKE N'%' + @TuKhoa + N'%'
          OR V.LOAI_SAN_PHAM LIKE N'%' + @TuKhoa + N'%'
          OR V.ISBN LIKE N'%' + @TuKhoa + N'%'
          OR V.MANXB LIKE N'%' + @TuKhoa + N'%'
          OR V.TENNXB LIKE N'%' + @TuKhoa + N'%'
          OR EXISTS (
              SELECT 1
              FROM dbo.THUOC_TG TTG
              INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
              WHERE TTG.MASP = V.MASP
                AND (TG.MATG LIKE N'%' + @TuKhoa + N'%'
                     OR TG.TENTG LIKE N'%' + @TuKhoa + N'%')
          )
          OR EXISTS (
              SELECT 1
              FROM dbo.THUOC_TL TTL
              INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
              WHERE TTL.MASP = V.MASP
                AND (TL.MATL LIKE N'%' + @TuKhoa + N'%'
                     OR TL.TENTL LIKE N'%' + @TuKhoa + N'%')
          )
          OR V.MATH LIKE N'%' + @TuKhoa + N'%'
          OR V.TENTH LIKE N'%' + @TuKhoa + N'%'
          OR V.XUATXU LIKE N'%' + @TuKhoa + N'%'
      )
    ORDER BY V.MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        MASP, TENSP, LOAI_SAN_PHAM, DVT,
        GIANHAP, GIABAN, SLTON, VAT, BARCODE
    FROM dbo.vw_ThongTinSanPham
    WHERE MASP = @MASP AND IS_DELETED = 0;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinSanPhamChoSua
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        MASP, TENSP, DVT, GIANHAP, GIABAN, SLTON, VAT,
        LOAI_SAN_PHAM, ISBN, NAMXB, MANXB,
        NGAYSX, MATH, BARCODE
    FROM dbo.vw_ThongTinSanPham
    WHERE MASP = @MASP AND IS_DELETED = 0;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTacGiaCuaSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT MATG
    FROM dbo.THUOC_TG
    WHERE MASP = @MASP
    ORDER BY MATG;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTheLoaiCuaSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT MATL
    FROM dbo.THUOC_TL
    WHERE MASP = @MASP
    ORDER BY MATL;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhaXuatBanChoSanPham
    @MANXB_DangChon VARCHAR(20) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MANXB, TENNXB, ISNULL(IS_DELETED, 0)
    FROM dbo.NHA_XUAT_BAN
    WHERE ISNULL(IS_DELETED, 0) = 0
       OR (@MANXB_DangChon IS NOT NULL AND MANXB = @MANXB_DangChon)
    ORDER BY TENNXB;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTacGiaChoSanPham
    @SelectedAuthorsJson NVARCHAR(MAX) = N'[]'
AS
BEGIN
    SET NOCOUNT ON;
    IF ISJSON(@SelectedAuthorsJson) <> 1
        THROW 53230, N'Danh sách tác giả đã chọn không phải JSON hợp lệ.', 1;

    SELECT TG.MATG, TG.TENTG, ISNULL(TG.IS_DELETED, 0)
    FROM dbo.TAC_GIA TG
    WHERE ISNULL(TG.IS_DELETED, 0) = 0
       OR EXISTS (
            SELECT 1
            FROM OPENJSON(@SelectedAuthorsJson) J
            WHERE TRY_CONVERT(VARCHAR(20), J.[value]) = TG.MATG
       )
    ORDER BY TG.TENTG;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTheLoaiChoSanPham
    @SelectedGenresJson NVARCHAR(MAX) = N'[]'
AS
BEGIN
    SET NOCOUNT ON;
    IF ISJSON(@SelectedGenresJson) <> 1
        THROW 53231, N'Danh sách thể loại đã chọn không phải JSON hợp lệ.', 1;

    SELECT TL.MATL, TL.TENTL, ISNULL(TL.IS_DELETED, 0)
    FROM dbo.THE_LOAI TL
    WHERE ISNULL(TL.IS_DELETED, 0) = 0
       OR EXISTS (
            SELECT 1
            FROM OPENJSON(@SelectedGenresJson) J
            WHERE TRY_CONVERT(VARCHAR(20), J.[value]) = TL.MATL
       )
    ORDER BY TL.TENTL;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachThuongHieuChoSanPham
    @MATH_DangChon VARCHAR(20) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MATH, TENTH, ISNULL(IS_DELETED, 0)
    FROM dbo.THUONG_HIEU
    WHERE ISNULL(IS_DELETED, 0) = 0
       OR (@MATH_DangChon IS NOT NULL AND MATH = @MATH_DangChon)
    ORDER BY TENTH;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietSachSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT S.ISBN, S.NAMXB, NXB.TENNXB
    FROM dbo.SACH S
    LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
    WHERE S.MASP = @MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTenTacGiaCuaSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT TG.TENTG
    FROM dbo.THUOC_TG TTG
    INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
    WHERE TTG.MASP = @MASP
    ORDER BY TG.TENTG;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachTenTheLoaiCuaSanPham
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT TL.TENTL
    FROM dbo.THUOC_TL TTL
    INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
    WHERE TTL.MASP = @MASP
    ORDER BY TL.TENTL;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietSanPhamKhac
    @MASP VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT SPK.NGAYSX, TH.TENTH, TH.XUATXU
    FROM dbo.SAN_PHAM_KHAC SPK
    LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
    WHERE SPK.MASP = @MASP;
END;
GO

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

CREATE OR ALTER PROCEDURE dbo.sp_DuKienMaSanPham
    @KhoaBang BIT = 0
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @LastNumber BIGINT;
    IF @KhoaBang = 1
    BEGIN
        SELECT @LastNumber = COALESCE(
            MAX(TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18))), 0
        )
        FROM dbo.SAN_PHAM WITH (TABLOCKX, HOLDLOCK)
        WHERE UPPER(LEFT(MASP, 2)) = 'SP'
          AND TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18)) IS NOT NULL;
    END
    ELSE
    BEGIN
        SELECT @LastNumber = COALESCE(
            MAX(TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18))), 0
        )
        FROM dbo.SAN_PHAM
        WHERE UPPER(LEFT(MASP, 2)) = 'SP'
          AND TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18)) IS NOT NULL;
    END;

    DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
    DECLARE @Code VARCHAR(20) = 'SP' + CASE
        WHEN LEN(@Number) < 3
            THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
        ELSE @Number
    END;

    IF LEN(@Code) > 20
        THROW 53232, N'Mã sản phẩm vượt quá 20 ký tự.', 1;

    SELECT @Code AS MASP;
END;
GO


/* =========================================================
   3. CATALOG READ / CODE PREVIEW PROCEDURES
   ========================================================= */

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachDanhMuc
    @Loai VARCHAR(20),
    @TuKhoa NVARCHAR(200) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    IF @Loai = 'authors'
    BEGIN
        SELECT MATG, TENTG
        FROM dbo.TAC_GIA
        WHERE ISNULL(IS_DELETED, 0) = 0
          AND (@TuKhoa IS NULL OR MATG LIKE N'%' + @TuKhoa + N'%'
               OR TENTG LIKE N'%' + @TuKhoa + N'%')
        ORDER BY MATG;
        RETURN;
    END;

    IF @Loai = 'genres'
    BEGIN
        SELECT MATL, TENTL
        FROM dbo.THE_LOAI
        WHERE ISNULL(IS_DELETED, 0) = 0
          AND (@TuKhoa IS NULL OR MATL LIKE N'%' + @TuKhoa + N'%'
               OR TENTL LIKE N'%' + @TuKhoa + N'%')
        ORDER BY MATL;
        RETURN;
    END;

    IF @Loai = 'publishers'
    BEGIN
        SELECT MANXB, TENNXB, DIACHI
        FROM dbo.NHA_XUAT_BAN
        WHERE ISNULL(IS_DELETED, 0) = 0
          AND (@TuKhoa IS NULL OR MANXB LIKE N'%' + @TuKhoa + N'%'
               OR TENNXB LIKE N'%' + @TuKhoa + N'%'
               OR DIACHI LIKE N'%' + @TuKhoa + N'%')
        ORDER BY MANXB;
        RETURN;
    END;

    IF @Loai = 'brands'
    BEGIN
        SELECT MATH, TENTH, XUATXU
        FROM dbo.THUONG_HIEU
        WHERE ISNULL(IS_DELETED, 0) = 0
          AND (@TuKhoa IS NULL OR MATH LIKE N'%' + @TuKhoa + N'%'
               OR TENTH LIKE N'%' + @TuKhoa + N'%'
               OR XUATXU LIKE N'%' + @TuKhoa + N'%')
        ORDER BY MATH;
        RETURN;
    END;

    THROW 53701, N'Loại danh mục không hợp lệ.', 1;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DuKienMaDanhMuc
    @Loai VARCHAR(20),
    @KhoaBang BIT = 0
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @Prefix VARCHAR(3);
    DECLARE @LastNumber BIGINT = 0;

    IF @Loai = 'authors'
    BEGIN
        SET @Prefix = 'TG';
        IF @KhoaBang = 1
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18))), 0)
            FROM dbo.TAC_GIA WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MATG, 2)) = 'TG'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18)) IS NOT NULL;
        ELSE
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18))), 0)
            FROM dbo.TAC_GIA
            WHERE UPPER(LEFT(MATG, 2)) = 'TG'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18)) IS NOT NULL;
    END
    ELSE IF @Loai = 'genres'
    BEGIN
        SET @Prefix = 'TL';
        IF @KhoaBang = 1
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATL, 3, 18))), 0)
            FROM dbo.THE_LOAI WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MATL, 2)) = 'TL'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATL, 3, 18)) IS NOT NULL;
        ELSE
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATL, 3, 18))), 0)
            FROM dbo.THE_LOAI
            WHERE UPPER(LEFT(MATL, 2)) = 'TL'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATL, 3, 18)) IS NOT NULL;
    END
    ELSE IF @Loai = 'publishers'
    BEGIN
        SET @Prefix = 'NXB';
        IF @KhoaBang = 1
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANXB, 4, 17))), 0)
            FROM dbo.NHA_XUAT_BAN WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MANXB, 3)) = 'NXB'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MANXB, 4, 17)) IS NOT NULL;
        ELSE
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANXB, 4, 17))), 0)
            FROM dbo.NHA_XUAT_BAN
            WHERE UPPER(LEFT(MANXB, 3)) = 'NXB'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MANXB, 4, 17)) IS NOT NULL;
    END
    ELSE IF @Loai = 'brands'
    BEGIN
        SET @Prefix = 'TH';
        IF @KhoaBang = 1
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATH, 3, 18))), 0)
            FROM dbo.THUONG_HIEU WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MATH, 2)) = 'TH'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATH, 3, 18)) IS NOT NULL;
        ELSE
            SELECT @LastNumber = COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATH, 3, 18))), 0)
            FROM dbo.THUONG_HIEU
            WHERE UPPER(LEFT(MATH, 2)) = 'TH'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MATH, 3, 18)) IS NOT NULL;
    END
    ELSE
        THROW 53702, N'Loại danh mục không hợp lệ.', 1;

    DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
    DECLARE @Code VARCHAR(20) = @Prefix + CASE
        WHEN LEN(@Number) < 3
            THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
        ELSE @Number
    END;

    IF LEN(@Code) > 20
        THROW 53703, N'Mã danh mục vượt quá 20 ký tự.', 1;

    SELECT @Code AS MA;
END;
GO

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

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhanVienBaoCao
AS
BEGIN
    SET NOCOUNT ON;
    SELECT MANV, COALESCE(TENNV, N'')
    FROM dbo.NHAN_VIEN
    ORDER BY TENNV, MANV;
END;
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

    ;WITH InvoiceLines AS (
        SELECT HD.MAHD, HD.NGAYLAP, HD.MANV, HD.MACA,
            HD.TRANGTHAI,
            COALESCE(NV.TENNV, HD.MANV, N'') AS TENNV,
            C.SOCA,
            COALESCE(SUM(CT.SOLUONG), 0) AS SO_LUONG,
            COALESCE(SUM(COALESCE(CT.DONGIA, 0)
                * COALESCE(CT.SOLUONG, 0)), 0) AS TIEN_HANG,
            COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM
        FROM dbo.HOA_DON HD
        LEFT JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = HD.MANV
        LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
          AND (@MANV IS NULL OR HD.MANV = @MANV)
        GROUP BY HD.MAHD, HD.NGAYLAP, HD.MANV, HD.MACA,
                 HD.TRANGTHAI, NV.TENNV, C.SOCA, KM.TYLEGIAM
    ),
    ReturnHeaders AS (
        SELECT MAHD, SUM(COALESCE(TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA
        GROUP BY MAHD
    )
    SELECT I.MAHD, I.NGAYLAP, I.SO_LUONG, I.TIEN_HANG,
        ROUND(I.TIEN_HANG * I.TYLEGIAM / 100.0, 2) AS TIEN_GIAM,
        CASE WHEN I.TRANGTHAI = 1
            THEN I.TIEN_HANG - ROUND(I.TIEN_HANG * I.TYLEGIAM / 100.0, 2)
            ELSE 0 END AS THUC_THU,
        COALESCE(RH.TIEN_HOAN, 0),
        CASE WHEN I.TRANGTHAI = 1
            THEN I.TIEN_HANG - ROUND(I.TIEN_HANG * I.TYLEGIAM / 100.0, 2)
                 - COALESCE(RH.TIEN_HOAN, 0) ELSE 0 END AS DOANH_THU_SAU_HOAN,
        I.TENNV,
        CASE WHEN I.SOCA IS NULL THEN N'—' ELSE CONCAT(N'Ca ', I.SOCA) END,
        CASE WHEN I.TRANGTHAI = 1 THEN N'Hợp lệ' ELSE N'Đã hủy' END,
        N'Bán hàng'
    FROM InvoiceLines I
    LEFT JOIN ReturnHeaders RH ON RH.MAHD = I.MAHD
    WHERE @TuKhoa IS NULL OR @TuKhoa = N''
       OR I.MAHD LIKE N'%' + @TuKhoa + N'%'
       OR I.TENNV LIKE N'%' + @TuKhoa + N'%'
       OR I.MANV LIKE N'%' + @TuKhoa + N'%'
       OR CONVERT(NVARCHAR(20), I.MACA) LIKE N'%' + @TuKhoa + N'%'
    ORDER BY I.NGAYLAP DESC, I.MAHD DESC;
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

    ;WITH InvoiceTotals AS (
        SELECT HD.MAHD, HD.NGAYLAP, HD.TRANGTHAI,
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
        WHERE HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MAHD, HD.NGAYLAP, HD.TRANGTHAI, KM.TYLEGIAM
    ),
    Sales AS (
        SELECT KY,
            COUNT(CASE WHEN TRANGTHAI = 1 THEN 1 END) AS SO_HOA_DON,
            SUM(CASE WHEN TRANGTHAI = 1 THEN TIEN_HANG ELSE 0 END) AS TIEN_HANG,
            SUM(CASE WHEN TRANGTHAI = 1
                THEN ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2) ELSE 0 END) AS TIEN_GIAM,
            SUM(CASE WHEN TRANGTHAI = 1
                THEN TIEN_HANG - ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2)
                ELSE 0 END) AS DOAN_SO
        FROM InvoiceTotals
        GROUP BY KY
    ),
    ReturnHeaders AS (
        SELECT
            CASE @NhomTheo
                WHEN 'month' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), MONTH(NGAY_DOI_TRA), 1)
                WHEN 'year' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), 1, 1)
                ELSE CAST(NGAY_DOI_TRA AS DATE)
            END AS KY,
            SUM(COALESCE(TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA
        WHERE NGAY_DOI_TRA >= @TuNgay
          AND NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CASE @NhomTheo
            WHEN 'month' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), MONTH(NGAY_DOI_TRA), 1)
            WHEN 'year' THEN DATEFROMPARTS(YEAR(NGAY_DOI_TRA), 1, 1)
            ELSE CAST(NGAY_DOI_TRA AS DATE)
        END
    )
    SELECT COALESCE(S.KY, H.KY), COALESCE(S.SO_HOA_DON, 0),
        COALESCE(S.TIEN_HANG, 0), COALESCE(S.TIEN_GIAM, 0),
        COALESCE(S.DOAN_SO, 0), COALESCE(H.TIEN_HOAN, 0),
        COALESCE(S.DOAN_SO, 0) - COALESCE(H.TIEN_HOAN, 0)
    FROM Sales S
    FULL OUTER JOIN ReturnHeaders H ON H.KY = S.KY
    ORDER BY 1;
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
            SUM(COALESCE(PN.TONGTRIGIA, 0)) AS TIEN_CHI_NHAP
        FROM dbo.PHIEU_NHAP PN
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
            HD.MACA, C.SOCA,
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
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
        LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        INNER JOIN dbo.CHI_TIET_HOA_DON CTHD
            ON CTHD.MAHD = HD.MAHD AND CTHD.MASP = CTDT.MASP
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CAST(PDT.NGAY_DOI_TRA AS DATE), HD.MACA, C.SOCA
    ),
    Refunds AS (
        SELECT CAST(PDT.NGAY_DOI_TRA AS DATE) AS NGAY,
            HD.MACA, C.SOCA,
            SUM(COALESCE(PDT.TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
        LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY CAST(PDT.NGAY_DOI_TRA AS DATE), HD.MACA, C.SOCA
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
        FROM dbo.PHIEU_DOI_TRA GROUP BY MAHD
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
        COALESCE(SUM(D.SO_LUONG), 0), COALESCE(SUM(PN.TONGTRIGIA), 0)
    FROM dbo.PHIEU_NHAP PN
    LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC
    OUTER APPLY (
        SELECT SUM(COALESCE(CT.SOLUONG, 0)) AS SO_LUONG
        FROM dbo.CHI_TIET_PHIEU_NHAP CT WHERE CT.MAPN = PN.MAPN
    ) D
    WHERE ISNULL(PN.TRANGTHAI, 1) = 1
      AND PN.NGAYNHAP >= @TuNgay
      AND PN.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR NCC.MANCC LIKE N'%' + @TuKhoa + N'%'
           OR NCC.TENNCC LIKE N'%' + @TuKhoa + N'%')
    GROUP BY PN.MANCC, NCC.TENNCC, NCC.SDT
    ORDER BY SUM(PN.TONGTRIGIA) DESC, NCC.TENNCC;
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

    SELECT ROW_NUMBER() OVER (ORDER BY COALESCE(SP.TENSP, N''), SP.MASP) AS STT,
        SP.MASP, COALESCE(SP.TENSP, N''),
        COALESCE(SP.DVT, N''), COALESCE(SP.SLTON, 0),
        COALESCE(SP.SLTON, 0) * COALESCE(SP.GIANHAP, 0),
        COALESCE(SP.GIANHAP, 0), COALESCE(SP.GIABAN, 0),
        COALESCE(SP.BARCODE, N''),
        CASE WHEN COALESCE(SP.SLTON, 0) <= 0 THEN N'Hết hàng'
             WHEN SP.SLTON <= @Nguong THEN N'Sắp hết' ELSE N'Còn hàng' END
    FROM dbo.SAN_PHAM SP
    WHERE COALESCE(SP.IS_DELETED, 0) = 0
      AND (
          @TrangThai = 'all'
          OR (@TrangThai = 'low' AND COALESCE(SP.SLTON, 0) > 0 AND SP.SLTON <= @Nguong)
          OR (@TrangThai = 'out' AND COALESCE(SP.SLTON, 0) <= 0)
      )
      AND (@TuKhoa IS NULL OR @TuKhoa = N''
           OR SP.MASP LIKE N'%' + @TuKhoa + N'%'
           OR SP.TENSP LIKE N'%' + @TuKhoa + N'%'
           OR SP.BARCODE LIKE N'%' + @TuKhoa + N'%')
    ORDER BY COALESCE(SP.TENSP, N''), SP.MASP;
END;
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
    Movements AS (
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
            N'Phiếu đổi trả', N'Đối trừ hàng trả / xuất hàng đổi',
            CAST(0 AS BIGINT), CAST(0 AS DECIMAL(18, 2)),
            SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 1
                     THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
              - SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 AND CTDT.TINHTRANGHANG = 1
                         THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END),
            (
                SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 1
                         THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
                - SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 AND CTDT.TINHTRANGHANG = 1
                           THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
            ) * COALESCE(CTHD.GIAVON, 0)
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        INNER JOIN dbo.CHI_TIET_HOA_DON CTHD
            ON CTHD.MAHD = PDT.MAHD AND CTHD.MASP = CTDT.MASP
        GROUP BY CTDT.MASP, PDT.NGAY_DOI_TRA, PDT.MAPDT, CTHD.GIAVON
    ),
    MovementSummary AS (
        SELECT M.MASP,
            SUM(CASE WHEN M.NGAY < B.START_DATE THEN M.SL_NHAP - M.SL_XUAT ELSE 0 END) AS TON_DAU,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.SL_NHAP ELSE 0 END) AS SL_NHAP,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.GT_NHAP ELSE 0 END) AS GT_NHAP,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.SL_XUAT ELSE 0 END) AS SL_XUAT,
            SUM(CASE WHEN M.NGAY >= B.START_DATE AND M.NGAY < B.END_EXCLUSIVE THEN M.GT_XUAT ELSE 0 END) AS GT_XUAT
        FROM Movements M
        CROSS JOIN Bounds B
        GROUP BY M.MASP
    )
    SELECT SP.MASP, COALESCE(SP.TENSP, N''), COALESCE(SP.DVT, N''),
        COALESCE(M.TON_DAU, 0),
        COALESCE(M.TON_DAU, 0) * COALESCE(SP.GIANHAP, 0),
        COALESCE(M.SL_NHAP, 0), COALESCE(M.GT_NHAP, 0),
        COALESCE(M.SL_XUAT, 0), COALESCE(M.GT_XUAT, 0),
        COALESCE(M.TON_DAU, 0) + COALESCE(M.SL_NHAP, 0) - COALESCE(M.SL_XUAT, 0),
        (COALESCE(M.TON_DAU, 0) + COALESCE(M.SL_NHAP, 0) - COALESCE(M.SL_XUAT, 0))
            * COALESCE(SP.GIANHAP, 0)
    FROM dbo.SAN_PHAM SP
    LEFT JOIN MovementSummary M ON M.MASP = SP.MASP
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
    Movements AS (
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
            N'Phiếu đổi trả', N'Đối trừ hàng trả / xuất hàng đổi',
            CAST(0 AS BIGINT), CAST(0 AS DECIMAL(18, 2)),
            SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 1
                     THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
              - SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 AND CTDT.TINHTRANGHANG = 1
                         THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END),
            (
                SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 1
                         THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
                - SUM(CASE WHEN CTDT.HINH_THUC_XU_LY = 0 AND CTDT.TINHTRANGHANG = 1
                           THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END)
            ) * COALESCE(CTHD.GIAVON, 0)
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
        INNER JOIN dbo.CHI_TIET_HOA_DON CTHD
            ON CTHD.MAHD = PDT.MAHD AND CTHD.MASP = CTDT.MASP
        GROUP BY CTDT.MASP, PDT.NGAY_DOI_TRA, PDT.MAPDT, CTHD.GIAVON
    ),
    Opening AS (
        SELECT SP.MASP,
            COALESCE(SUM(CASE WHEN M.NGAY < B.START_DATE
                THEN M.SL_NHAP - M.SL_XUAT ELSE 0 END), 0) AS TON_DAU
        FROM dbo.SAN_PHAM SP
        CROSS JOIN Bounds B
        LEFT JOIN Movements M ON M.MASP = SP.MASP
        GROUP BY SP.MASP
    ),
    PeriodMovements AS (
        SELECT M.*
        FROM Movements M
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
            OR EXISTS (SELECT 1 FROM Movements M WHERE M.MASP = SP.MASP)
        )
          AND EXISTS (
              SELECT 1
              FROM PeriodMovements PM
              WHERE PM.MASP = SP.MASP
                AND NULLIF(LTRIM(RTRIM(CONVERT(NVARCHAR(100), PM.CHUNG_TU))), N'') IS NOT NULL
          )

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
    @DenNgay DATE
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 54018, N'Khoảng ngày báo cáo ca làm việc không hợp lệ.', 1;

    ;WITH InvoiceTotals AS (
        SELECT HD.MAHD, HD.MACA,
            COALESCE(SUM(CT.SOLUONG), 0) AS SL_BAN,
            COALESCE(SUM(COALESCE(CT.DONGIA, 0) * COALESCE(CT.SOLUONG, 0)), 0) AS TIEN_HANG,
            COALESCE(KM.TYLEGIAM, 0) AS TYLEGIAM
        FROM dbo.HOA_DON HD
        LEFT JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
        LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
        WHERE HD.TRANGTHAI = 1
          AND HD.NGAYLAP >= @TuNgay
          AND HD.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MAHD, HD.MACA, KM.TYLEGIAM
    ),
    Sales AS (
        SELECT MACA, COUNT(*) AS SO_HD, SUM(SL_BAN) AS SL_BAN,
            SUM(TIEN_HANG - ROUND(TIEN_HANG * TYLEGIAM / 100.0, 2)) AS DOAN_SO
        FROM InvoiceTotals GROUP BY MACA
    ),
    Employees AS (
        SELECT MACA, COUNT(*) AS LUOT_NHAN_VIEN
        FROM dbo.LAMCA GROUP BY MACA
    ),
    Returns AS (
        SELECT HD.MACA, COUNT(DISTINCT PDT.MAPDT) AS SO_PHIEU_TRA,
            SUM(COALESCE(PDT.TONG_TIEN_HOAN, 0)) AS TIEN_HOAN
        FROM dbo.PHIEU_DOI_TRA PDT
        INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
        WHERE PDT.NGAY_DOI_TRA >= @TuNgay
          AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
        GROUP BY HD.MACA
    )
    SELECT C.MACA, CAST(C.NGAYLAM AS DATE), C.SOCA, C.TGMO, C.TGDONG,
        COALESCE(E.LUOT_NHAN_VIEN, 0), COALESCE(S.SO_HD, 0),
        COALESCE(S.SL_BAN, 0), COALESCE(S.DOAN_SO, 0),
        COALESCE(R.SO_PHIEU_TRA, 0), COALESCE(R.TIEN_HOAN, 0),
        COALESCE(C.TMDAUCA, 0), C.TMCUOICA,
        CASE WHEN C.TMCUOICA IS NULL THEN N'Chưa chốt' ELSE N'Đã chốt' END
    FROM dbo.CA_LAM_VIEC C
    LEFT JOIN Sales S ON S.MACA = C.MACA
    LEFT JOIN Employees E ON E.MACA = C.MACA
    LEFT JOIN Returns R ON R.MACA = C.MACA
    WHERE C.NGAYLAM >= @TuNgay
      AND C.NGAYLAM < DATEADD(DAY, 1, @DenNgay)
    ORDER BY C.NGAYLAM DESC, C.SOCA, C.MACA;
END;
GO


/* =========================================================
   4. PERMISSIONS - VIEW / PROCEDURE
   ========================================================= */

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


GRANT EXECUTE ON dbo.sp_ThongTinNhanVienVaCaHienTai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinNhanVienVaCaHienTai TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachKhuyenMaiDangApDung TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachKhuyenMaiDangApDung TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachHoaDon TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachHoaDon TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachHoaDon TO rl_KeToan;

GRANT EXECUTE ON dbo.sp_KiemTraQuyenQuanLyDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachHoaDonDuDieuKienDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinHoaDonDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DongHangHoaDonDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachPhieuDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachPhieuDoiTra TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinPhieuDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinPhieuDoiTra TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ChiTietDongDoiTra TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietDongDoiTra TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DanhSachSanPhamXoaMemChoHoan TO rl_QuanLy;

GRANT EXECUTE ON dbo.sp_ThongTinHoaDon TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinHoaDon TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ThongTinHoaDon TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ChiTietDongHoaDon TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietDongHoaDon TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ChiTietDongHoaDon TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_KiemTraGiaVaVATHoaDon TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_KiemTraGiaVaVATHoaDon TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_XacNhanCaHienTai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_XacNhanCaHienTai TO rl_ThuNgan;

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

GRANT EXECUTE ON dbo.sp_NhanVienLapPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_NhanVienLapPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_NhanVienLapPhieuNhap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCapChoPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCapChoPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachPhieuNhap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ThongTinPhieuNhap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ChiTietPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ChiTietPhieuNhap TO rl_KeToan;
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
GRANT EXECUTE ON dbo.sp_DanhSachNhanVienBaoCao TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhanVienBaoCao TO rl_KeToan;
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
GRANT EXECUTE ON dbo.sp_ThongTinNhanVien TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinNhanVien TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ThongTinNhanVien TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ThongTinNhanVien TO rl_KeToan;


GRANT EXECUTE ON dbo.sp_DanhSachSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachSanPham TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinSanPham TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ThongTinSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ThongTinSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinSanPhamChoSua TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinSanPhamChoSua TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTacGiaCuaSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTacGiaCuaSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTheLoaiCuaSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTheLoaiCuaSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachNhaXuatBanChoSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhaXuatBanChoSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTacGiaChoSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTacGiaChoSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTheLoaiChoSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTheLoaiChoSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachThuongHieuChoSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachThuongHieuChoSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ChiTietSachSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietSachSanPham TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ChiTietSachSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ChiTietSachSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DanhSachTenTacGiaCuaSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTenTacGiaCuaSanPham TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachTenTacGiaCuaSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTenTacGiaCuaSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DanhSachTenTheLoaiCuaSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachTenTheLoaiCuaSanPham TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachTenTheLoaiCuaSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachTenTheLoaiCuaSanPham TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ChiTietSanPhamKhac TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietSanPhamKhac TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_ChiTietSanPhamKhac TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ChiTietSanPhamKhac TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_QuyenSanPhamHienTai TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DuKienMaSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DuKienMaSanPham TO rl_NhanVienKho;

GRANT EXECUTE ON dbo.sp_LuuSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LuuSanPham TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_XoaMemSanPham TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LuuNhaCungCap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DoiTrangThaiNhaCungCap TO rl_QuanLy;

GRANT SELECT ON dbo.vw_DanhSachKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_KiemTraQuyenQuanLy TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DuKienMaKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinNhaCungCap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinNhaCungCap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ThongTinNhaCungCap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DuKienMaNhaCungCap TO rl_QuanLy;

GRANT EXECUTE ON dbo.sp_TaoKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DoiTenKhuyenMai TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_XoaMemKhuyenMai TO rl_QuanLy;

GRANT EXECUTE ON dbo.sp_DanhSachDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachDanhMuc TO rl_ThuNgan;
GRANT EXECUTE ON dbo.sp_DanhSachDanhMuc TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachDanhMuc TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DuKienMaDanhMuc TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DuKienMaDanhMuc TO rl_NhanVienKho;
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
/* Admin is db_owner; these procedures intentionally have no application-role grant. */
GO

/* =========================================================
   5. LEAST PRIVILEGE - WRITE THROUGH STORED PROCEDURES ONLY
   Keep SELECT permissions on base tables for the legacy read
   queries; remove direct DML grants after app repositories have
   been migrated to the stored procedures above.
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
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.SAN_PHAM_KHAC FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.TAC_GIA FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THE_LOAI FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUOC_TG FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUOC_TL FROM rl_QuanLy;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUONG_HIEU FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.CHUONG_TRINH_KM (IS_DELETED, TENKM) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.HOA_DON (TRANGTHAI) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.NHA_CUNG_CAP (DIACHI, IS_DELETED, MST, SDT, TENNCC) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.NHA_XUAT_BAN (DIACHI, IS_DELETED, TENNXB) FROM rl_QuanLy;
REVOKE UPDATE ON OBJECT::dbo.PHIEU_NHAP (MANCC, SHDNCC, TONGTRIGIA, TRANGTHAI) FROM rl_QuanLy;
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
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.SAN_PHAM_KHAC FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.TAC_GIA FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THE_LOAI FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUOC_TG FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUOC_TL FROM rl_NhanVienKho;
REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.THUONG_HIEU FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.NHA_XUAT_BAN (DIACHI, TENNXB) FROM rl_NhanVienKho;
REVOKE UPDATE ON OBJECT::dbo.PHIEU_NHAP (MANCC, SHDNCC, TONGTRIGIA) FROM rl_NhanVienKho;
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
