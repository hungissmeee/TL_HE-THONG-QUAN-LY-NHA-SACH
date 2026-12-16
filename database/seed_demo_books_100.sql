/*
    BOOKHUB - DU LIEU MAU DANH MUC SACH (101 SAN PHAM)
    Chay SAU database/script.sql va database/sql_objects.sql.
    Database: CSDLQLNHASACH (SQL Server).

    Du lieu sach: danh muc dau sach Kim Dong da doi chieu ten/tac gia/series.
    GIABAN la GIA BIA / GIA NIEM YET, KHONG phai gia khuyen mai sau giam:
      - Komi - Nu than so giao tiep: 30.000 VND/cuon.
      - Nha co 5 nang dau: 30.000 VND/cuon.
      - Frieren - Phap su tien tang: 45.000 VND/cuon.
      - Chang Yugami khong co ban be: 35.000 VND/cuon.
      - Meo sieu dinh hom nay lai buon thinh: 30.000 VND/cuon.
      - Da ngoai thảnh thơi (Yuru Camp): 30.000 VND/cuon.

    Nguon gia niem yet (trang NXB Kim Dong):
      https://nxbkimdong.com.vn/tap-le-komi-nu-than-so-giao-tiep
      https://nxbkimdong.com.vn/tap-le-nha-co-5-nang-dau
      https://nxbkimdong.com.vn/tap-le-frieren-phap-su-tien-tang
      https://nxbkimdong.com.vn/lich-phat-hanh-sach-dinh-ki-thang-12-2026
      https://nxbkimdong.com.vn/lich-phat-hanh-sach-dinh-ki-thang-09-2026

    Luu y:
      - ISBN va BARCODE de NULL theo yeu cau.
      - NAMXB de NULL khi khong co du lieu nam in cua dung an ban.
      - GIANHAP de 0 vi chua co hoa don mua vao / bang gia si duoc xac minh.
      - SLTON=20 la ton kho demo de test giao dien; can doi theo kiem ke that.
      - Khong tao khach hang, tai khoan dang nhap, thanh toan hay don hang gia.
      - Seed co the chay lai; khong xoa cac lien ket ngoai danh muc duoc seed.
*/

USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF DB_NAME() <> N'CSDLQLNHASACH'
    THROW 54100, N'Hay chay script trong database CSDLQLNHASACH.', 1;

IF OBJECT_ID(N'dbo.SAN_PHAM', N'U') IS NULL
   OR OBJECT_ID(N'dbo.SACH', N'U') IS NULL
   OR OBJECT_ID(N'dbo.TAC_GIA', N'U') IS NULL
   OR OBJECT_ID(N'dbo.THE_LOAI', N'U') IS NULL
   OR OBJECT_ID(N'dbo.DANH_MUC_SACH', N'U') IS NULL
   OR COL_LENGTH(N'dbo.SAN_PHAM', N'HIEN_THI_ONLINE') IS NULL
   OR COL_LENGTH(N'dbo.SAN_PHAM', N'SLUG') IS NULL
    THROW 54101, N'Schema chua day du. Hay chay database/script.sql va database/sql_objects.sql truoc.', 1;
GO

BEGIN TRY
    BEGIN TRANSACTION;

    DECLARE @PublisherCode VARCHAR(20);
    SELECT TOP (1) @PublisherCode = MANXB
    FROM dbo.NHA_XUAT_BAN WITH (UPDLOCK, HOLDLOCK)
    WHERE LTRIM(RTRIM(TENNXB)) = N'Kim Đồng'
    ORDER BY CASE WHEN ISNULL(IS_DELETED, 0) = 0 THEN 0 ELSE 1 END, MANXB;

    IF @PublisherCode IS NOT NULL AND @PublisherCode NOT LIKE 'NXB[0-9][0-9][0-9]'
        THROW 54110, N'Kim Dong dang co ma khong theo mau NXB001. Hay chuyen doi du lieu cu truoc khi chay seed moi.', 1;

    IF @PublisherCode IS NULL
    BEGIN
        IF EXISTS (SELECT 1 FROM dbo.NHA_XUAT_BAN WHERE MANXB = 'NXB001')
            THROW 54102, N'Ma NXB001 da duoc su dung cho nha xuat ban khac.', 1;
        INSERT INTO dbo.NHA_XUAT_BAN (MANXB, TENNXB, DIACHI, IS_DELETED)
        VALUES ('NXB001', N'Kim Đồng',
                N'55 Quang Trung, Phường Hai Bà Trưng, Thành phố Hà Nội', 0);
        SET @PublisherCode = 'NXB001';
    END
    ELSE
        UPDATE dbo.NHA_XUAT_BAN SET IS_DELETED = 0 WHERE MANXB = @PublisherCode;

    DECLARE @SupplierCode VARCHAR(20);
    SELECT TOP (1) @SupplierCode = MANCC
    FROM dbo.NHA_CUNG_CAP WITH (UPDLOCK, HOLDLOCK)
    WHERE TENNCC = N'Nhà xuất bản Kim Đồng'
    ORDER BY MANCC;

    IF @SupplierCode IS NOT NULL AND @SupplierCode NOT LIKE 'NCC[0-9][0-9][0-9]'
        THROW 54111, N'Nha cung cap Kim Dong dang co ma khong theo mau NCC001. Hay chuyen doi du lieu cu truoc khi chay seed moi.', 1;

    IF @SupplierCode IS NULL
    BEGIN
        IF EXISTS (SELECT 1 FROM dbo.NHA_CUNG_CAP WHERE MANCC = 'NCC001')
            THROW 54103, N'Ma NCC001 da duoc su dung cho nha cung cap khac.', 1;
        INSERT INTO dbo.NHA_CUNG_CAP (MANCC, SDT, TENNCC, DIACHI, MST, IS_DELETED)
        VALUES ('NCC001', '02439428633', N'Nhà xuất bản Kim Đồng',
                N'55 Quang Trung, Phường Hai Bà Trưng, Thành phố Hà Nội', NULL, 0);
    END;

    DECLARE @AuthorCatalog TABLE (MATG VARCHAR(20) PRIMARY KEY, TENTG NVARCHAR(100) NOT NULL);
    INSERT INTO @AuthorCatalog (MATG, TENTG) VALUES
        ('TG001', N'Tomohito Oda'),
        ('TG002', N'Negi Haruba'),
        ('TG003', N'Kanehito Yamada'),
        ('TG004', N'Tsukasa Abe'),
        ('TG005', N'Jun Sakura'),
        ('TG006', N'Hitsuzi Yamada'),
        ('TG007', N'Afro');

    IF EXISTS (
        SELECT 1 FROM @AuthorCatalog A
        JOIN dbo.TAC_GIA T ON T.TENTG = A.TENTG
        WHERE T.MATG <> A.MATG
    )
        THROW 54112, N'Tac gia demo da ton tai voi ma khac. Hay chuyen doi du lieu cu truoc khi chay seed moi.', 1;

    IF EXISTS (
        SELECT 1 FROM @AuthorCatalog A
        JOIN dbo.TAC_GIA T ON T.MATG = A.MATG
        WHERE T.TENTG <> A.TENTG
    )
        THROW 54104, N'Ma tac gia mau da ton tai voi ten khac.', 1;

    INSERT INTO dbo.TAC_GIA (MATG, TENTG, IS_DELETED)
    SELECT A.MATG, A.TENTG, 0
    FROM @AuthorCatalog A
    WHERE NOT EXISTS (SELECT 1 FROM dbo.TAC_GIA T WHERE T.MATG = A.MATG);

    UPDATE T SET IS_DELETED = 0
    FROM dbo.TAC_GIA T JOIN @AuthorCatalog A ON A.MATG = T.MATG;

    DECLARE @GenreCatalog TABLE (MATL VARCHAR(20) PRIMARY KEY, TENTL NVARCHAR(100) NOT NULL);
    INSERT INTO @GenreCatalog (MATL, TENTL) VALUES
        ('TL001', N'Hài hước'),
        ('TL002', N'Đời thường'),
        ('TL003', N'Học đường'),
        ('TL004', N'Tình cảm'),
        ('TL005', N'Phiêu lưu'),
        ('TL006', N'Giả tưởng'),
        ('TL007', N'Dã ngoại'),
        ('TL008', N'Du lịch'),
        ('TL009', N'Hành động');

    IF EXISTS (
        SELECT 1 FROM @GenreCatalog G
        JOIN dbo.THE_LOAI T ON T.TENTL = G.TENTL
        WHERE T.MATL <> G.MATL
    )
        THROW 54113, N'The loai demo da ton tai voi ma khac. Hay chuyen doi du lieu cu truoc khi chay seed moi.', 1;

    IF EXISTS (
        SELECT 1 FROM @GenreCatalog G
        JOIN dbo.THE_LOAI T ON T.MATL = G.MATL
        WHERE T.TENTL <> G.TENTL
    )
        THROW 54105, N'Ma the loai mau da ton tai voi ten khac.', 1;

    INSERT INTO dbo.THE_LOAI (MATL, TENTL, IS_DELETED)
    SELECT G.MATL, G.TENTL, 0
    FROM @GenreCatalog G
    WHERE NOT EXISTS (SELECT 1 FROM dbo.THE_LOAI T WHERE T.MATL = G.MATL);

    UPDATE T SET IS_DELETED = 0
    FROM dbo.THE_LOAI T JOIN @GenreCatalog G ON G.MATL = T.MATL;

    DECLARE @CategoryCatalog TABLE (MADMS VARCHAR(20) PRIMARY KEY, TENDMS NVARCHAR(100) NOT NULL);
    INSERT INTO @CategoryCatalog (MADMS, TENDMS) VALUES
        ('DMS001', N'Truyện tranh'),
        ('DMS002', N'Đời sống'),
        ('DMS003', N'Học đường'),
        ('DMS004', N'Phiêu lưu'),
        ('DMS005', N'Giả tưởng'),
        ('DMS006', N'Dã ngoại');

    IF EXISTS (
        SELECT 1 FROM @CategoryCatalog C
        JOIN dbo.DANH_MUC_SACH D ON D.TENDMS = C.TENDMS
        WHERE D.MADMS <> C.MADMS
    )
        THROW 54114, N'Danh muc demo da ton tai voi ma khac. Hay chuyen doi du lieu cu truoc khi chay seed moi.', 1;

    IF EXISTS (
        SELECT 1 FROM @CategoryCatalog C
        JOIN dbo.DANH_MUC_SACH D ON D.MADMS = C.MADMS
        WHERE D.TENDMS <> C.TENDMS
    )
        THROW 54106, N'Ma danh muc mau da ton tai voi ten khac.', 1;

    INSERT INTO dbo.DANH_MUC_SACH (MADMS, TENDMS, IS_DELETED)
    SELECT C.MADMS, C.TENDMS, 0
    FROM @CategoryCatalog C
    WHERE NOT EXISTS (SELECT 1 FROM dbo.DANH_MUC_SACH D WHERE D.MADMS = C.MADMS);

    UPDATE D SET IS_DELETED = 0
    FROM dbo.DANH_MUC_SACH D JOIN @CategoryCatalog C ON C.MADMS = D.MADMS;

    DECLARE @BookSeed TABLE (
        STT INT IDENTITY(1,1) PRIMARY KEY,
        TENSP NVARCHAR(150) NOT NULL,
        DVT NVARCHAR(30) NOT NULL,
        GIABAN DECIMAL(15,2) NOT NULL,
        TAC_GIA NVARCHAR(250) NOT NULL,
        THE_LOAI NVARCHAR(250) NOT NULL,
        DANH_MUC NVARCHAR(250) NOT NULL
    );

    INSERT INTO @BookSeed (TENSP, DVT, GIABAN, TAC_GIA, THE_LOAI, DANH_MUC)
    VALUES
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 1', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 2', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 3', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 4', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 5', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 6', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 7', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 8', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 9', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 10', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 11', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 12', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 13', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 14', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 15', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 16', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 17', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 18', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 19', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 20', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 21', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 22', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 23', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 24', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 25', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 26', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 27', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 28', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 29', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 30', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 31', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 32', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 33', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 34', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 35', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 36', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 37', N'quyển', 30000.00, N'Tomohito Oda', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Nhà có 5 nàng dâu - Tập 1', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 2', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 3', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 4', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 5', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 6', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 7', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 8', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 9', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 10', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 11', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 12', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 13', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Nhà có 5 nàng dâu - Tập 14', N'quyển', 30000.00, N'Negi Haruba', N'Hài hước|Tình cảm|Học đường', N'Truyện tranh|Học đường'),
    (N'Frieren Pháp sư tiễn táng - Tập 1', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 2', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 3', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 4', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 5', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 6', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 7', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 8', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 9', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 10', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 11', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 12', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Frieren Pháp sư tiễn táng - Tập 13', N'quyển', 45000.00, N'Kanehito Yamada|Tsukasa Abe', N'Phiêu lưu|Giả tưởng|Hành động', N'Truyện tranh|Phiêu lưu|Giả tưởng'),
    (N'Chàng Yugami không có bạn bè - Tập 1', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 2', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 3', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 4', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 5', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 6', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 7', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 8', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 9', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 10', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 11', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 12', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Chàng Yugami không có bạn bè - Tập 13', N'quyển', 35000.00, N'Jun Sakura', N'Hài hước|Đời thường|Học đường', N'Truyện tranh|Học đường|Đời sống'),
    (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 1', N'quyển', 30000.00, N'Hitsuzi Yamada', N'Hài hước|Đời thường', N'Truyện tranh|Đời sống'),
    (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 2', N'quyển', 30000.00, N'Hitsuzi Yamada', N'Hài hước|Đời thường', N'Truyện tranh|Đời sống'),
    (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 3', N'quyển', 30000.00, N'Hitsuzi Yamada', N'Hài hước|Đời thường', N'Truyện tranh|Đời sống'),
    (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 4', N'quyển', 30000.00, N'Hitsuzi Yamada', N'Hài hước|Đời thường', N'Truyện tranh|Đời sống'),
    (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 5', N'quyển', 30000.00, N'Hitsuzi Yamada', N'Hài hước|Đời thường', N'Truyện tranh|Đời sống'),
    (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 6', N'quyển', 30000.00, N'Hitsuzi Yamada', N'Hài hước|Đời thường', N'Truyện tranh|Đời sống'),
    (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 7', N'quyển', 30000.00, N'Hitsuzi Yamada', N'Hài hước|Đời thường', N'Truyện tranh|Đời sống'),
    (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 8', N'quyển', 30000.00, N'Hitsuzi Yamada', N'Hài hước|Đời thường', N'Truyện tranh|Đời sống'),
    (N'Dã ngoại thảnh thơi - Tập 1', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 2', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 3', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 4', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 5', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 6', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 7', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 8', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 9', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 10', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 11', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 12', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 13', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 14', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 15', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại'),
    (N'Dã ngoại thảnh thơi - Tập 16', N'quyển', 30000.00, N'Afro', N'Dã ngoại|Đời thường|Du lịch', N'Truyện tranh|Đời sống|Dã ngoại');

    IF (SELECT COUNT(*) FROM @BookSeed) <> 101
        THROW 54107, N'Danh muc mau phai co dung 101 san pham.', 1;

    DECLARE @FirstProductNumber INT =
    (
        SELECT ISNULL(MAX(TRY_CONVERT(INT, SUBSTRING(MASP, 3, 18))), 0) + 1
        FROM dbo.SAN_PHAM
        WHERE MASP LIKE 'SP[0-9]%'
          AND TRY_CONVERT(INT, SUBSTRING(MASP, 3, 18)) IS NOT NULL
    );

    DECLARE @ProductMap TABLE (STT INT PRIMARY KEY, MASP VARCHAR(20) NOT NULL UNIQUE);

    ;WITH ProductMatches AS
    (
        SELECT B.STT, P_EXIST.MASP
        FROM @BookSeed B
        OUTER APPLY
        (
            SELECT TOP (1) P.MASP
            FROM dbo.SAN_PHAM P WITH (UPDLOCK, HOLDLOCK)
            WHERE P.TENSP = B.TENSP AND P.IS_DELETED = 0
            ORDER BY P.MASP
        ) P_EXIST
    ),
    MissingProducts AS
    (
        SELECT
            STT,
            MASP,
            SUM(CASE WHEN MASP IS NULL THEN 1 ELSE 0 END)
                OVER (ORDER BY STT ROWS UNBOUNDED PRECEDING) AS MISSING_ORDINAL
        FROM ProductMatches
    )
    INSERT INTO @ProductMap (STT, MASP)
    SELECT
        STT,
        COALESCE
        (
            MASP,
            'SP' + CASE
                WHEN @FirstProductNumber + MISSING_ORDINAL - 1 < 1000
                    THEN RIGHT('000' + CONVERT(VARCHAR(10), @FirstProductNumber + MISSING_ORDINAL - 1), 3)
                ELSE CONVERT(VARCHAR(10), @FirstProductNumber + MISSING_ORDINAL - 1)
            END
        )
    FROM MissingProducts;

    IF EXISTS (
        SELECT 1
        FROM @ProductMap M
        JOIN @BookSeed B ON B.STT = M.STT
        JOIN dbo.SAN_PHAM P ON P.MASP = M.MASP
        WHERE P.TENSP <> B.TENSP
    )
        THROW 54108, N'Ma san pham tu dong da duoc su dung cho san pham khac; khong ghi de du lieu.', 1;

    IF EXISTS (
        SELECT 1
        FROM @ProductMap M
        JOIN dbo.SAN_PHAM P ON P.MASP = M.MASP
        WHERE P.MASP NOT LIKE 'SP[0-9][0-9][0-9]%'
    )
        THROW 54115, N'Sach demo da ton tai voi ma khong theo mau SP001. Hay chuyen doi du lieu cu truoc khi chay seed moi.', 1;

    INSERT INTO dbo.SAN_PHAM
        (MASP, TENSP, DVT, GIANHAP, GIABAN, SLTON, VAT, IS_DELETED, BARCODE,
         MO_TA_NGAN, MO_TA_CHI_TIET, SLUG, HIEN_THI_ONLINE, NGAY_CAP_NHAT_WEB)
    SELECT
        M.MASP, B.TENSP, B.DVT, 0, B.GIABAN, 20, 5, 0, NULL,
        N'Ấn bản tiếng Việt do Nhà xuất bản Kim Đồng phát hành.',
        N'Tác giả: ' + B.TAC_GIA + N'. Giá lưu trong hệ thống là giá bìa/giá niêm yết của ấn bản.',
        'bookhub-demo-' + LOWER(M.MASP), 1, SYSUTCDATETIME()
    FROM @BookSeed B
    JOIN @ProductMap M ON M.STT = B.STT
    WHERE NOT EXISTS (SELECT 1 FROM dbo.SAN_PHAM P WHERE P.MASP = M.MASP);

    UPDATE P
       SET P.TENSP = B.TENSP,
           P.DVT = B.DVT,
           P.GIABAN = B.GIABAN,
           P.VAT = 5,
           P.IS_DELETED = 0,
           P.MO_TA_NGAN = N'Ấn bản tiếng Việt do Nhà xuất bản Kim Đồng phát hành.',
           P.MO_TA_CHI_TIET = N'Tác giả: ' + B.TAC_GIA + N'. Giá lưu trong hệ thống là giá bìa/giá niêm yết của ấn bản.',
           P.SLUG = 'bookhub-demo-' + LOWER(M.MASP),
           P.HIEN_THI_ONLINE = 1,
           P.NGAY_CAP_NHAT_WEB = SYSUTCDATETIME()
    FROM dbo.SAN_PHAM P
    JOIN @ProductMap M ON M.MASP = P.MASP
    JOIN @BookSeed B ON B.STT = M.STT;

    INSERT INTO dbo.SACH (MASP, ISBN, NAMXB, MANXB)
    SELECT M.MASP, NULL, NULL, @PublisherCode
    FROM @ProductMap M
    WHERE NOT EXISTS (SELECT 1 FROM dbo.SACH S WHERE S.MASP = M.MASP);

    UPDATE S
       SET S.MANXB = @PublisherCode
    FROM dbo.SACH S
    JOIN @ProductMap M ON M.MASP = S.MASP;

    INSERT INTO dbo.THUOC_TG (MATG, MASP)
    SELECT DISTINCT A.MATG, M.MASP
    FROM @BookSeed B
    JOIN @ProductMap M ON M.STT = B.STT
    CROSS APPLY STRING_SPLIT(B.TAC_GIA, N'|') X
    JOIN @AuthorCatalog A ON A.TENTG = LTRIM(RTRIM(X.value))
    WHERE NOT EXISTS (
        SELECT 1 FROM dbo.THUOC_TG T WHERE T.MATG = A.MATG AND T.MASP = M.MASP
    );

    INSERT INTO dbo.THUOC_TL (MATL, MASP)
    SELECT DISTINCT G.MATL, M.MASP
    FROM @BookSeed B
    JOIN @ProductMap M ON M.STT = B.STT
    CROSS APPLY STRING_SPLIT(B.THE_LOAI, N'|') X
    JOIN @GenreCatalog G ON G.TENTL = LTRIM(RTRIM(X.value))
    WHERE NOT EXISTS (
        SELECT 1 FROM dbo.THUOC_TL T WHERE T.MATL = G.MATL AND T.MASP = M.MASP
    );

    INSERT INTO dbo.THUOC_DMS (MASP, MADMS)
    SELECT DISTINCT M.MASP, C.MADMS
    FROM @BookSeed B
    JOIN @ProductMap M ON M.STT = B.STT
    CROSS APPLY STRING_SPLIT(B.DANH_MUC, N'|') X
    JOIN @CategoryCatalog C ON C.TENDMS = LTRIM(RTRIM(X.value))
    WHERE NOT EXISTS (
        SELECT 1 FROM dbo.THUOC_DMS T WHERE T.MASP = M.MASP AND T.MADMS = C.MADMS
    );

    IF EXISTS (
        SELECT 1
        FROM @ProductMap M
        LEFT JOIN dbo.SACH S ON S.MASP = M.MASP
        LEFT JOIN dbo.SAN_PHAM P ON P.MASP = M.MASP
        WHERE S.MASP IS NULL OR P.MASP IS NULL OR P.GIABAN <= 0
    )
        THROW 54109, N'Kiem tra danh muc mau that bai: thieu sach hoac gia niem yet.', 1;

    COMMIT TRANSACTION;

    SELECT N'SAN_PHAM' AS BANG, COUNT(*) AS SO_DONG
    FROM dbo.SAN_PHAM P JOIN @ProductMap M ON M.MASP = P.MASP
    UNION ALL
    SELECT N'SACH', COUNT(*)
    FROM dbo.SACH S JOIN @ProductMap M ON M.MASP = S.MASP
    UNION ALL
    SELECT N'THUOC_TG', COUNT(*)
    FROM dbo.THUOC_TG T JOIN @ProductMap M ON M.MASP = T.MASP
    UNION ALL
    SELECT N'THUOC_TL', COUNT(*)
    FROM dbo.THUOC_TL T JOIN @ProductMap M ON M.MASP = T.MASP
    UNION ALL
    SELECT N'THUOC_DMS', COUNT(*)
    FROM dbo.THUOC_DMS T JOIN @ProductMap M ON M.MASP = T.MASP;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
