/*
    BO DU LIEU SACH MO RONG - CHOT NGAY 16/12/2026

    Nguon du lieu chi tiet: data/book_products.tsv
    - Tach tung tap theo so tap da phat hanh/duoc nha phat hanh xac nhan tai Viet Nam.
    - ISBN va barcode khong duoc tu suy dien.
    - BARCODE bang ISBN la ma EAN-13 Bookland cua ISBN, khong phai ma SKU noi bo.
    - Barcode 893... chi dien khi co nguon ghi nhan rieng.
    - Truong chua xac minh duoc de NULL.
    - Gia nhap/gia ban/t on kho duoc khoi tao 0; khong bat ban online.

    Chay sau database/script.sql va database/sql_objects.sql.
    Chay bang SQL Login admin hoac tai khoan Quan ly co quyen tao san pham.
*/
USE CSDLQLNHASACH;
GO

SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF DB_NAME() <> N'CSDLQLNHASACH'
    THROW 54001, N'Hay chay script trong database CSDLQLNHASACH.', 1;

IF OBJECT_ID(N'dbo.SAN_PHAM', N'U') IS NULL
   OR OBJECT_ID(N'dbo.SACH', N'U') IS NULL
   OR OBJECT_ID(N'dbo.NHA_XUAT_BAN', N'U') IS NULL
   OR OBJECT_ID(N'dbo.TAC_GIA', N'U') IS NULL
   OR OBJECT_ID(N'dbo.sp_LuuSanPham', N'P') IS NULL
   OR COL_LENGTH(N'dbo.SAN_PHAM', N'HIEN_THI_ONLINE') IS NULL
    THROW 54002, N'Schema san pham online chua day du. Hay chay database/sql_objects.sql truoc.', 1;
GO

BEGIN TRY
    BEGIN TRANSACTION;

    DECLARE @PublisherSeed TABLE (
        TENNXB NVARCHAR(100) NOT NULL PRIMARY KEY,
        MANXB_DU_PHONG VARCHAR(20) NOT NULL
    );

    INSERT INTO @PublisherSeed (TENNXB, MANXB_DU_PHONG)
    VALUES
        (N'Kim Đồng', 'NXB_KIMDONG'),
        (N'Trẻ', 'NXB_TRE'),
        (N'Skybooks', 'NXB_SKYBOOKS'),
        (N'IPM', 'NXB_IPM'),
        (N'AMAK', 'NXB_AMAK');

    DECLARE @PublisherMap TABLE (
        TENNXB NVARCHAR(100) NOT NULL PRIMARY KEY,
        MANXB VARCHAR(20) NOT NULL
    );

    DECLARE @PublisherName NVARCHAR(100);
    DECLARE @FallbackCode VARCHAR(20);
    DECLARE @PublisherCode VARCHAR(20);

    DECLARE publisher_cursor CURSOR LOCAL FAST_FORWARD FOR
        SELECT TENNXB, MANXB_DU_PHONG
        FROM @PublisherSeed
        ORDER BY TENNXB;

    OPEN publisher_cursor;
    FETCH NEXT FROM publisher_cursor INTO @PublisherName, @FallbackCode;

    WHILE @@FETCH_STATUS = 0
    BEGIN
        SET @PublisherCode = NULL;

        SELECT TOP (1) @PublisherCode = MANXB
        FROM dbo.NHA_XUAT_BAN WITH (UPDLOCK, HOLDLOCK)
        WHERE LTRIM(RTRIM(TENNXB)) = @PublisherName
        ORDER BY CASE WHEN ISNULL(IS_DELETED, 0) = 0 THEN 0 ELSE 1 END, MANXB;

        IF @PublisherCode IS NULL
        BEGIN
            IF EXISTS (SELECT 1 FROM dbo.NHA_XUAT_BAN WHERE MANXB = @FallbackCode)
                THROW 54003, N'Ma nha xuat ban du phong da duoc su dung cho ten khac.', 1;

            INSERT INTO dbo.NHA_XUAT_BAN (MANXB, TENNXB, DIACHI, IS_DELETED)
            VALUES (@FallbackCode, @PublisherName, NULL, 0);

            SET @PublisherCode = @FallbackCode;
        END
        ELSE
        BEGIN
            UPDATE dbo.NHA_XUAT_BAN
            SET IS_DELETED = 0
            WHERE MANXB = @PublisherCode AND ISNULL(IS_DELETED, 0) <> 0;
        END;

        INSERT INTO @PublisherMap (TENNXB, MANXB)
        VALUES (@PublisherName, @PublisherCode);

        FETCH NEXT FROM publisher_cursor INTO @PublisherName, @FallbackCode;
    END;

    CLOSE publisher_cursor;
    DEALLOCATE publisher_cursor;

    DECLARE @BookSeed TABLE (
        STT INT IDENTITY(1,1) NOT NULL,
        TENSP NVARCHAR(150) NOT NULL,
        TENNXB NVARCHAR(100) NOT NULL,
        DVT NVARCHAR(30) NOT NULL,
        ISBN VARCHAR(20) NULL,
        BARCODE VARCHAR(50) NULL,
        TAC_GIA NVARCHAR(500) NULL,
        PRIMARY KEY (TENSP, TENNXB)
    );

    INSERT INTO @BookSeed (TENSP, TENNXB, DVT, ISBN, BARCODE, TAC_GIA)
    VALUES
        (N'Cecilia & Lawrence - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 10', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 11', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 12', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 13', N'Kim Đồng', N'quyển', NULL, NULL, N'Hazano Kazutake'),
        (N'Dã ngoại thảnh thơi - Tập 01', N'Kim Đồng', N'quyển', '9786042232845', '9786042232845', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 02', N'Kim Đồng', N'quyển', '9786042232852', '9786042232852', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 04', N'Kim Đồng', N'quyển', '9786042232876', '9786042232876', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 05', N'Kim Đồng', N'quyển', '9786042237390', '9786042237390', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 06', N'Kim Đồng', N'quyển', '9786042235785', '9786042235785', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 07', N'Kim Đồng', N'quyển', '9786042235792', '9786042235792', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 08', N'Kim Đồng', N'quyển', '9786042235808', '9786042235808', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 09', N'Kim Đồng', N'quyển', '9786042283670', '9786042283670', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 10', N'Kim Đồng', N'quyển', '9786042283687', '9786042283687', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 11', N'Kim Đồng', N'quyển', NULL, NULL, N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 12', N'Kim Đồng', N'quyển', NULL, NULL, N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 13', N'Kim Đồng', N'quyển', '9786042417792', '9786042417792', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 14', N'Kim Đồng', N'quyển', NULL, NULL, N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 15', N'Kim Đồng', N'quyển', NULL, NULL, N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 16', N'Kim Đồng', N'quyển', NULL, NULL, N'Afro'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 10', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 11', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Momo Futaba'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 02', N'Kim Đồng', N'quyển', '9786042275514', '9786042275514', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 03', N'Kim Đồng', N'quyển', '9786042275521', '9786042275521', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 05', N'Kim Đồng', N'quyển', '9786042276221', '9786042276221', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 08', N'Kim Đồng', N'quyển', '9786042276252', '9786042276252', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 09', N'Kim Đồng', N'quyển', '9786042331432', '9786042331432', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 10', N'Kim Đồng', N'quyển', '9786042331456', '9786042331456', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 11', N'Kim Đồng', N'quyển', '9786042376877', '9786042376877', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 12', N'Kim Đồng', N'quyển', NULL, NULL, N'Koume Fujichika'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 01', N'Kim Đồng', N'quyển', '9786042249690', '9786042249690', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 02', N'Kim Đồng', N'quyển', '9786042249706', '9786042249706', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 03', N'Kim Đồng', N'quyển', '9786042249713', '9786042249713', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 04', N'Kim Đồng', N'quyển', '9786042249720', '9786042249720', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 05', N'Kim Đồng', N'quyển', '9786042249737', '9786042249737', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 06', N'Kim Đồng', N'quyển', '9786042249744', '9786042249744', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 07', N'Kim Đồng', N'quyển', '9786042249751', '9786042249751', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 08', N'Kim Đồng', N'quyển', '9786042249768', '9786042249768', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 09', N'Kim Đồng', N'quyển', '9786042249775', '9786042249775', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 10', N'Kim Đồng', N'quyển', '9786042249782', '9786042249782', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 11', N'Kim Đồng', N'quyển', '9786042249799', '9786042249799', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 12', N'Kim Đồng', N'quyển', '9786042249805', '9786042249805', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 13', N'Kim Đồng', N'quyển', '9786042249812', '9786042249812', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 14', N'Kim Đồng', N'quyển', '9786042235112', '9786042235112', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 15', N'Kim Đồng', N'quyển', '9786042235129', '9786042235129', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 16', N'Kim Đồng', N'quyển', '9786042338851', '9786042338851', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 17', N'Kim Đồng', N'quyển', '9786042338868', '9786042338868', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 18', N'Kim Đồng', N'quyển', '9786042338875', '9786042338875', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 19', N'Kim Đồng', N'quyển', '9786042384599', '9786042384599', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 20', N'Kim Đồng', N'quyển', '9786042253666', '9786042253666', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 01', N'Kim Đồng', N'quyển', '9786042193672', '9786042193672', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 10', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 11', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 12', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 13', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 14', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 15', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 16', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 17', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 18', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 19', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 20', N'Kim Đồng', N'quyển', '9786042267182', '9786042267182', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 21', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 22', N'Kim Đồng', N'quyển', '9786042284592', '9786042284592', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 23', N'Kim Đồng', N'quyển', '9786042397063', '9786042397063', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Yukari - Cô nàng mộng mơ - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Yuma Suzu'),
        (N'Yukari - Cô nàng mộng mơ - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Yuma Suzu'),
        (N'Yukari - Cô nàng mộng mơ - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Yuma Suzu'),
        (N'Yukari - Cô nàng mộng mơ - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Yuma Suzu'),
        (N'Yukari - Cô nàng mộng mơ - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Yuma Suzu'),
        (N'Tuyển tập truyện ngắn Soichiro Yamamoto - Thư Tình & Lãng Mạn (2 Tập)', N'Kim Đồng', N'bộ', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Mai là thứ bảy - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Mai là thứ bảy - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Bảng xếp hạng Quân Vương - Tập 01', N'Kim Đồng', N'quyển', '9786042274326', '9786042274326', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 02', N'Kim Đồng', N'quyển', '9786042274821', '9786042274821', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 03', N'Kim Đồng', N'quyển', '9786042274890', '9786042274890', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 04', N'Kim Đồng', N'quyển', '9786042275385', '9786042275385', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 05', N'Kim Đồng', N'quyển', '9786042275453', '9786042275453', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 06', N'Kim Đồng', N'quyển', '9786042275576', '9786042275576', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 07', N'Kim Đồng', N'quyển', '9786042274098', '9786042274098', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 08', N'Kim Đồng', N'quyển', '9786042274135', '9786042274135', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 09', N'Kim Đồng', N'quyển', '9786042274142', '9786042274142', N'Sousuke Toka'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 10', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Manga) - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên (Manga) - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên (Manga) - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên (Manga) - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên (Manga) - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên (Manga) - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên - After the rain - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Wan Shibata'),
        (N'Thiên sứ nhà bên - After the rain - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Wan Shibata'),
        (N'Đàn chị hay xấu hổ - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Blue Box - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 10', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 11', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 12', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 13', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 14', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 15', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 16', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 17', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 18', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Blue Box - Tập 19', N'Kim Đồng', N'quyển', NULL, NULL, N'Kouji Miura'),
        (N'Hội những người thích ở nhà', N'Kim Đồng', N'quyển', NULL, NULL, N'Chiaki Ida'),
        (N'Look Back', N'Trẻ', N'quyển', '9786041261556', '9786041261556', N'Tatsuki Fujimoto'),
        (N'Làm việc từ xa, yêu nhà hàng xóm', N'Kim Đồng', N'quyển', '9786042254861', '9786042254861', N'Kintetsu Yamada'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 01', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 02', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 03', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 04', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 05', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 06', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 07', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 08', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 09', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 10', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 11', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Oshioshio'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Oshioshio'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Oshioshio'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Oshioshio'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Oshioshio'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Oshioshio'),
        (N'Nhật kí ẩm thực của nàng hầu sành ăn - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Susumu Maeya'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 01', N'Skybooks', N'quyển', NULL, NULL, N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 02', N'Skybooks', N'quyển', NULL, NULL, N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 03', N'Skybooks', N'quyển', NULL, NULL, N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 04', N'Skybooks', N'quyển', NULL, NULL, N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 05', N'Skybooks', N'quyển', NULL, NULL, N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 06', N'Skybooks', N'quyển', NULL, NULL, N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 07', N'Skybooks', N'quyển', NULL, NULL, N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 08', N'Skybooks', N'quyển', NULL, NULL, N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 09', N'Skybooks', N'quyển', '9786320211081', '8935325039515', N'Keigo Shinzo'),
        (N'Nguyên tội của Takopi - Tập 01', N'Kim Đồng', N'quyển', '9786042269209', '9786042269209', N'Taizan5'),
        (N'Nguyên tội của Takopi - Tập 02', N'Kim Đồng', N'quyển', '9786042269988', '9786042269988', N'Taizan5'),
        (N'Em đến cùng mưa - Tập 01', N'Kim Đồng', N'quyển', '9786042260411', '9786042260411', N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 07', N'Kim Đồng', N'quyển', '9786042419734', '9786042419734', N'Ko Nikaido'),
        (N'Hoa thơm kiêu hãnh - Tập 01', N'Trẻ', N'quyển', '9786041272866', '8934974210238', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 02', N'Trẻ', N'quyển', '9786041272873', '8934974210245', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 03', N'Trẻ', N'quyển', '9786041272880', '8934974210719', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 04', N'Trẻ', N'quyển', NULL, NULL, N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 05', N'Trẻ', N'quyển', '9786041272903', '8934974210955', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 06', N'Trẻ', N'quyển', '9786041272910', '8934974211488', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 07', N'Trẻ', N'quyển', NULL, NULL, N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 08', N'Trẻ', N'quyển', NULL, NULL, N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 09', N'Trẻ', N'quyển', NULL, NULL, N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 10', N'Trẻ', N'quyển', '9786041272958', '8934974212140', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 11', N'Trẻ', N'quyển', '9786041272965', '8934974212713', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 12', N'Trẻ', N'quyển', '9786041272972', '8934974212911', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 13', N'Trẻ', N'quyển', '9786041272989', '8934974213574', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 14', N'Trẻ', N'quyển', '9786041272996', '8934974213635', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 15', N'Trẻ', N'quyển', '9786041273009', '8934974213727', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 16', N'Trẻ', N'quyển', '9786041276789', '8934974214458', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 17', N'Trẻ', N'quyển', '9786041276796', '8934974214588', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 18', N'Trẻ', N'quyển', '9786041276802', '8934974214915', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 19', N'Trẻ', N'quyển', '9786041276819', '8934974215219', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 20', N'Trẻ', N'quyển', NULL, NULL, N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 21', N'Trẻ', N'quyển', '9786041276833', '8934974215783', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 22', N'Trẻ', N'quyển', '9786041280755', '8934974216094', N'Saka Mikami'),
        (N'Nhà có 5 nàng dâu - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 10', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 11', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 12', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 13', N'Kim Đồng', N'quyển', NULL, NULL, N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 14', N'Kim Đồng', N'quyển', '9786042237109', '9786042237109', N'Negi Haruba'),
        (N'Bocchi The Rock! - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Aki Hamaji'),
        (N'Bocchi The Rock! - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Aki Hamaji'),
        (N'Bocchi The Rock! - Tập 03', N'Kim Đồng', N'quyển', '9786042375788', '9786042375788', N'Aki Hamaji'),
        (N'Bocchi The Rock! - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Aki Hamaji'),
        (N'Bocchi The Rock! - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Aki Hamaji'),
        (N'Bocchi The Rock! - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Aki Hamaji'),
        (N'Frieren Pháp sư tiễn táng - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 08', N'Kim Đồng', N'quyển', '9786042338271', '9786042338271', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 10', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 11', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 12', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 13', N'Kim Đồng', N'quyển', NULL, NULL, N'Kanehito Yamada|Tsukasa Abe'),
        (N'Tanukoi - Mùa xuân của Tanuki - Tập 01', N'Skybooks', N'quyển', NULL, NULL, N'Uraroji'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Uoyama'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 01', N'Kim Đồng', N'quyển', '9786042251938', '9786042251938', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 10', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 11', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 12', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Báo Cáo Hằng Ngày Về Đàn Chị Phù Thủy - Tập 01', N'Skybooks', N'quyển', '9786320008520', '8935325032103', N'Maka Mochida'),
        (N'Báo Cáo Hằng Ngày Về Đàn Chị Phù Thủy - Tập 02', N'Skybooks', N'quyển', NULL, NULL, N'Maka Mochida'),
        (N'5 Giây Đếm Ngược, Phù Thủy Được Yêu', N'IPM', N'quyển', NULL, NULL, NULL),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 07', N'Kim Đồng', N'quyển', '9786042376341', '9786042376341', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 08', N'Kim Đồng', N'quyển', '9786042302173', '9786042302173', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 10', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 11', N'Kim Đồng', N'quyển', '9786042236751', '9786042236751', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 12', N'Kim Đồng', N'quyển', '9786042236768', '9786042236768', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 13', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 14', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 15', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 16', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 17', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 18', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 19', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 20', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 21', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 22', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 23', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 24', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 25', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 26', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 27', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 28', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 29', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 30', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 31', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 32', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 33', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 34', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 35', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 36', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 37', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Don''t Like This', N'AMAK', N'quyển', NULL, NULL, NULL),
        (N'Trái dấu hút nhau - Tập 01', N'Trẻ', N'quyển', '9786041280106', '8934974213543', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 02', N'Trẻ', N'quyển', '9786041280113', '8934974213666', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 03', N'Trẻ', N'quyển', '9786041276963', '8934974216346', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 04', N'Trẻ', N'quyển', '9786041276970', '8934974216513', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 05', N'Trẻ', N'quyển', '9786041276987', '8934974216865', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 06', N'Trẻ', N'quyển', '9786041276994', '8934974217220', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 07', N'Trẻ', N'quyển', '9786041277007', '8934974217411', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 08', N'Trẻ', N'quyển', '9786041277014', '8934974217688', N'Kocha Agasawa'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 06', N'Kim Đồng', N'quyển', '9786042417990', '9786042417990', N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 08', N'Kim Đồng', N'quyển', '9786042418010', '9786042418010', N'Hitsuzi Yamada'),
        (N'Khi trai đẹp hẹn hò - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 09', N'Kim Đồng', N'quyển', '9786042394185', '9786042394185', N'Nana Aokawa'),
        (N'Chàng Yugami không có bạn bè - Tập 01', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 02', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 03', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 04', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 05', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 06', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 07', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 08', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 09', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 10', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 11', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 12', N'Kim Đồng', N'quyển', '9786042420297', '9786042420297', N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 13', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Hakumei và Mikochi - Tập 01', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 02', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 03', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 04', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 05', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 06', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 07', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 08', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Cô mèo bàn bên và Cậu bạn nai tơ - Tập 01', N'IPM', N'quyển', NULL, NULL, N'Akinoko'),
        (N'Cô mèo bàn bên và Cậu bạn nai tơ - Tập 02', N'IPM', N'quyển', NULL, NULL, N'Akinoko'),
        (N'Cô mèo bàn bên và Cậu bạn nai tơ - Tập 03', N'IPM', N'quyển', NULL, NULL, N'Akinoko'),
        (N'Cô mèo bàn bên và Cậu bạn nai tơ - Tập 04', N'IPM', N'quyển', NULL, NULL, N'Akinoko');

    DECLARE @AuthorSeed TABLE (TENTG NVARCHAR(100) NOT NULL PRIMARY KEY);
    INSERT INTO @AuthorSeed (TENTG)
    SELECT DISTINCT LTRIM(RTRIM(P.value))
    FROM @BookSeed B
    CROSS APPLY STRING_SPLIT(COALESCE(B.TAC_GIA, N''), N'|') P
    WHERE NULLIF(LTRIM(RTRIM(P.value)), N'') IS NOT NULL;

    DECLARE @AuthorMap TABLE (
        TENTG NVARCHAR(100) NOT NULL PRIMARY KEY,
        MATG VARCHAR(20) NOT NULL
    );

    DECLARE @AuthorName NVARCHAR(100);
    DECLARE @AuthorCode VARCHAR(20);
    DECLARE @NextAuthorNumber BIGINT;

    SELECT @NextAuthorNumber = COALESCE(
        MAX(TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18))), 0
    )
    FROM dbo.TAC_GIA
    WHERE UPPER(LEFT(MATG, 2)) = 'TG'
      AND TRY_CONVERT(BIGINT, SUBSTRING(MATG, 3, 18)) IS NOT NULL;

    DECLARE author_cursor CURSOR LOCAL FAST_FORWARD FOR
        SELECT TENTG FROM @AuthorSeed ORDER BY TENTG;

    OPEN author_cursor;
    FETCH NEXT FROM author_cursor INTO @AuthorName;

    WHILE @@FETCH_STATUS = 0
    BEGIN
        SET @AuthorCode = NULL;

        SELECT TOP (1) @AuthorCode = MATG
        FROM dbo.TAC_GIA WITH (UPDLOCK, HOLDLOCK)
        WHERE LTRIM(RTRIM(TENTG)) = @AuthorName
        ORDER BY MATG;

        IF @AuthorCode IS NULL
        BEGIN
            SET @NextAuthorNumber += 1;
            SET @AuthorCode = 'TG' + CASE
                WHEN @NextAuthorNumber < 1000
                    THEN RIGHT('000' + CONVERT(VARCHAR(18), @NextAuthorNumber), 3)
                ELSE CONVERT(VARCHAR(18), @NextAuthorNumber)
            END;

            WHILE EXISTS (SELECT 1 FROM dbo.TAC_GIA WHERE MATG = @AuthorCode)
            BEGIN
                SET @NextAuthorNumber += 1;
                SET @AuthorCode = 'TG' + CASE
                    WHEN @NextAuthorNumber < 1000
                        THEN RIGHT('000' + CONVERT(VARCHAR(18), @NextAuthorNumber), 3)
                    ELSE CONVERT(VARCHAR(18), @NextAuthorNumber)
                END;
            END;

            INSERT INTO dbo.TAC_GIA (MATG, TENTG, IS_DELETED)
            VALUES (@AuthorCode, @AuthorName, 0);
        END
        ELSE
        BEGIN
            UPDATE dbo.TAC_GIA
            SET IS_DELETED = 0
            WHERE MATG = @AuthorCode AND ISNULL(IS_DELETED, 0) <> 0;
        END;

        INSERT INTO @AuthorMap (TENTG, MATG)
        VALUES (@AuthorName, @AuthorCode);

        FETCH NEXT FROM author_cursor INTO @AuthorName;
    END;

    CLOSE author_cursor;
    DEALLOCATE author_cursor;

    DECLARE @CreatedProducts TABLE (MASP VARCHAR(20) NOT NULL PRIMARY KEY);
    DECLARE @BookName NVARCHAR(150);
    DECLARE @BookPublisher NVARCHAR(100);
    DECLARE @Unit NVARCHAR(30);
    DECLARE @ISBN VARCHAR(20);
    DECLARE @Barcode VARCHAR(50);
    DECLARE @BookAuthors NVARCHAR(500);
    DECLARE @AuthorCodesJson NVARCHAR(MAX);
    DECLARE @ExistingCode VARCHAR(20);
    DECLARE @ExistingDeleted BIT;

    DECLARE book_cursor CURSOR LOCAL FAST_FORWARD FOR
        SELECT TENSP, TENNXB, DVT, ISBN, BARCODE, TAC_GIA
        FROM @BookSeed
        ORDER BY STT;

    OPEN book_cursor;
    FETCH NEXT FROM book_cursor
        INTO @BookName, @BookPublisher, @Unit, @ISBN, @Barcode, @BookAuthors;

    WHILE @@FETCH_STATUS = 0
    BEGIN
        SELECT @PublisherCode = MANXB
        FROM @PublisherMap
        WHERE TENNXB = @BookPublisher;

        SET @ExistingCode = NULL;
        SET @ExistingDeleted = NULL;

        SELECT TOP (1)
            @ExistingCode = SP.MASP,
            @ExistingDeleted = SP.IS_DELETED
        FROM dbo.SAN_PHAM SP
        INNER JOIN dbo.SACH S ON S.MASP = SP.MASP
        WHERE SP.TENSP = @BookName
          AND S.MANXB = @PublisherCode
        ORDER BY SP.IS_DELETED, SP.MASP;

        IF @ExistingCode IS NOT NULL
        BEGIN
            IF ISNULL(@ExistingDeleted, 0) = 1
                THROW 54004, N'Da ton tai sach cung ten va nha xuat ban nhung dang bi xoa mem. Hay kiem tra thu cong truoc khi nhap lai.', 1;
        END
        ELSE
        BEGIN
            SELECT @AuthorCodesJson =
                N'[' + COALESCE(
                    STRING_AGG(
                        CONVERT(NVARCHAR(MAX), N'"' + AM.MATG + N'"'),
                        N','
                    ),
                    N''
                ) + N']'
            FROM @AuthorMap AM
            INNER JOIN (
                SELECT DISTINCT LTRIM(RTRIM(value)) AS TENTG
                FROM STRING_SPLIT(COALESCE(@BookAuthors, N''), N'|')
                WHERE NULLIF(LTRIM(RTRIM(value)), N'') IS NOT NULL
            ) A ON A.TENTG = AM.TENTG;

            INSERT INTO @CreatedProducts (MASP)
            EXEC dbo.sp_LuuSanPham
                @MASP = NULL,
                @LOAI = 'book',
                @TENSP = @BookName,
                @DVT = @Unit,
                @BARCODE = @Barcode,
                @GIABAN = 0,
                @VAT = 0,
                @ISBN = @ISBN,
                @NAMXB = NULL,
                @MANXB = @PublisherCode,
                @BookCategoriesJson = N'[]',
                @AuthorsJson = @AuthorCodesJson,
                @GenresJson = N'[]';
        END;

        FETCH NEXT FROM book_cursor
            INTO @BookName, @BookPublisher, @Unit, @ISBN, @Barcode, @BookAuthors;
    END;

    CLOSE book_cursor;
    DEALLOCATE book_cursor;

    UPDATE SP
    SET HIEN_THI_ONLINE = 0,
        MO_TA_NGAN = NULL,
        MO_TA_CHI_TIET = NULL,
        SLUG = NULL
    FROM dbo.SAN_PHAM SP
    INNER JOIN @CreatedProducts C ON C.MASP = SP.MASP;

    COMMIT TRANSACTION;

    SELECT
        COUNT(*) AS TONG_SO_DONG_DU_LIEU,
        (SELECT COUNT(*) FROM @CreatedProducts) AS SO_SAN_PHAM_VUA_TAO,
        COUNT(*) - (SELECT COUNT(*) FROM @CreatedProducts) AS SO_SAN_PHAM_DA_CO,
        SUM(CASE WHEN ISBN IS NOT NULL THEN 1 ELSE 0 END) AS SO_DONG_CO_ISBN,
        SUM(CASE WHEN BARCODE IS NOT NULL THEN 1 ELSE 0 END) AS SO_DONG_CO_BARCODE,
        SUM(CASE WHEN TAC_GIA IS NOT NULL THEN 1 ELSE 0 END) AS SO_DONG_CO_TAC_GIA
    FROM @BookSeed;

    SELECT
        SP.MASP, SP.TENSP, NXB.TENNXB, SP.DVT, S.ISBN,
        SP.BARCODE, SP.GIABAN, SP.SLTON, SP.HIEN_THI_ONLINE
    FROM @BookSeed B
    INNER JOIN @PublisherMap PM ON PM.TENNXB = B.TENNXB
    INNER JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = PM.MANXB
    INNER JOIN dbo.SACH S ON S.MANXB = PM.MANXB AND S.ISBN = B.ISBN
    INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = S.MASP AND SP.TENSP = B.TENSP
    ORDER BY B.STT;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
