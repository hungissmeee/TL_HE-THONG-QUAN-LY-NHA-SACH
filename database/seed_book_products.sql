/*
    BO DU LIEU SACH MO RONG - CHOT NGAY 16/12/2026

    Nguon du lieu chi tiet: data/book_products.tsv
    - Tach tung tap theo so tap da phat hanh/duoc nha phat hanh xac nhan tai Viet Nam.
    - ISBN va barcode khong duoc tu suy dien.
    - BARCODE bang ISBN la ma EAN-13 Bookland cua ISBN, khong phai ma SKU noi bo.
    - Barcode 893... chi dien khi co nguon ghi nhan rieng.
    - Truong chua xac minh duoc de NULL.
    - Gia nhap/gia ban/ton kho khoi tao 0 neu chua co du lieu dau vao; bat hien thi online.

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
        (N'Cecilia & Lawrence - Tập 1', N'Kim Đồng', N'quyển', '9786042386821', '9786042386821', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 2', N'Kim Đồng', N'quyển', '9786042386838', '9786042386838', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 3', N'Kim Đồng', N'quyển', '9786042386845', '9786042386845', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 4', N'Kim Đồng', N'quyển', '9786042386852', '9786042386852', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 5', N'Kim Đồng', N'quyển', '9786042340366', '9786042340366', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 6', N'Kim Đồng', N'quyển', '9786042340373', '9786042340373', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 7', N'Kim Đồng', N'quyển', '9786042340694', '9786042340694', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 8', N'Kim Đồng', N'quyển', '9786042340700', '9786042340700', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 9', N'Kim Đồng', N'quyển', '9786042284639', '9786042284639', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 10', N'Kim Đồng', N'quyển', '9786042284646', '9786042284646', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 11', N'Kim Đồng', N'quyển', '9786042391511', '9786042391511', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 12', N'Kim Đồng', N'quyển', '9786042391528', '9786042391528', N'Hazano Kazutake'),
        (N'Cecilia & Lawrence - Tập 13', N'Kim Đồng', N'quyển', '9786042244152', '9786042244152', N'Hazano Kazutake'),
        (N'Dã ngoại thảnh thơi - Tập 1', N'Kim Đồng', N'quyển', '9786042232845', '9786042232845', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 2', N'Kim Đồng', N'quyển', '9786042232852', '9786042232852', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 3', N'Kim Đồng', N'quyển', '9786042232869', '9786042232869', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 4', N'Kim Đồng', N'quyển', '9786042232876', '9786042232876', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 5', N'Kim Đồng', N'quyển', '9786042237390', '9786042237390', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 6', N'Kim Đồng', N'quyển', '9786042235785', '9786042235785', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 7', N'Kim Đồng', N'quyển', '9786042235792', '9786042235792', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 8', N'Kim Đồng', N'quyển', '9786042235808', '9786042235808', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 9', N'Kim Đồng', N'quyển', '9786042283670', '9786042283670', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 10', N'Kim Đồng', N'quyển', '9786042283687', '9786042283687', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 11', N'Kim Đồng', N'quyển', '9786042283694', '9786042283694', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 12', N'Kim Đồng', N'quyển', '9786042283700', '9786042283700', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 13', N'Kim Đồng', N'quyển', '9786042417792', '9786042417792', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 14', N'Kim Đồng', N'quyển', '9786042417808', '9786042417808', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 15', N'Kim Đồng', N'quyển', '9786042417815', '9786042417815', N'Afro'),
        (N'Dã ngoại thảnh thơi - Tập 16', N'Kim Đồng', N'quyển', '9786042417822', '9786042417822', N'Afro'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 1', N'Kim Đồng', N'quyển', '9786042333184', '9786042333184', N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 2', N'Kim Đồng', N'quyển', '9786042333191', '9786042333191', N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 3', N'Kim Đồng', N'quyển', '9786042333207', '8935244897975', N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 4', N'Kim Đồng', N'quyển', NULL, '8935244897982', N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 5', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 6', N'Kim Đồng', N'quyển', '9786042339919', '9786042339919', N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 7', N'Kim Đồng', N'quyển', NULL, NULL, N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 8', N'Kim Đồng', N'quyển', '9786042339933', '9786042339933', N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 9', N'Kim Đồng', N'quyển', '9786042382762', '9786042382762', N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 10', N'Kim Đồng', N'quyển', '9786042382779', '9786042382779', N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 11', N'Kim Đồng', N'quyển', '9786042412599', '9786042412599', N'Ren Eguchi|Akagishi K|Masa'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 1', N'Kim Đồng', N'quyển', '9786042284080', '9786042284080', N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 2', N'Kim Đồng', N'quyển', '9786042284097', '9786042284097', N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 3', N'Kim Đồng', N'quyển', '9786042284288', '9786042284288', N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 4', N'Kim Đồng', N'quyển', '9786042284295', '9786042284295', N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 5', N'Kim Đồng', N'quyển', '9786042284325', '9786042284325', N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 6', N'Kim Đồng', N'quyển', '9786042284394', '9786042284394', N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 7', N'Kim Đồng', N'quyển', '9786042284400', '9786042284400', N'Ren Eguchi|Momo Futaba'),
        (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 8', N'Kim Đồng', N'quyển', '9786042284585', '9786042284585', N'Ren Eguchi|Momo Futaba'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 1', N'Kim Đồng', N'quyển', NULL, '8935244875942', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 2', N'Kim Đồng', N'quyển', '9786042275514', '9786042275514', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 3', N'Kim Đồng', N'quyển', '9786042275521', '9786042275521', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 4', N'Kim Đồng', N'quyển', NULL, '8935244875973', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 5', N'Kim Đồng', N'quyển', '9786042276221', '9786042276221', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 6', N'Kim Đồng', N'quyển', NULL, '8935244877892', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 7', N'Kim Đồng', N'quyển', NULL, '8935244877908', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 8', N'Kim Đồng', N'quyển', '9786042276252', '9786042276252', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 9', N'Kim Đồng', N'quyển', '9786042331432', '9786042331432', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 10', N'Kim Đồng', N'quyển', '9786042331456', '9786042331456', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 11', N'Kim Đồng', N'quyển', '9786042376877', '9786042376877', N'Koume Fujichika'),
        (N'Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 12', N'Kim Đồng', N'quyển', '9786042235136', '9786042235136', N'Koume Fujichika'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 1', N'Kim Đồng', N'quyển', '9786042249690', '9786042249690', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 2', N'Kim Đồng', N'quyển', '9786042249706', '9786042249706', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 3', N'Kim Đồng', N'quyển', '9786042249713', '9786042249713', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 4', N'Kim Đồng', N'quyển', '9786042249720', '9786042249720', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 5', N'Kim Đồng', N'quyển', '9786042249737', '9786042249737', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 6', N'Kim Đồng', N'quyển', '9786042249744', '9786042249744', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 7', N'Kim Đồng', N'quyển', '9786042249751', '9786042249751', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 8', N'Kim Đồng', N'quyển', '9786042249768', '9786042249768', N'Soichiro Yamamoto'),
        (N'Nhất quỷ nhì ma, thứ ba Takagi - Tập 9', N'Kim Đồng', N'quyển', '9786042249775', '9786042249775', N'Soichiro Yamamoto'),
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
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 1', N'Kim Đồng', N'quyển', '9786042193672', '9786042193672', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 2', N'Kim Đồng', N'quyển', '9786042193689', '9786042193689', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 3', N'Kim Đồng', N'quyển', '9786042193696', '9786042193696', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 4', N'Kim Đồng', N'quyển', '9786042193702', '9786042193702', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 5', N'Kim Đồng', N'quyển', '9786042222396', '9786042222396', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 6', N'Kim Đồng', N'quyển', '9786042222402', '9786042222402', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 7', N'Kim Đồng', N'quyển', '9786042222419', '9786042222419', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 8', N'Kim Đồng', N'quyển', '9786042277402', '9786042277402', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 9', N'Kim Đồng', N'quyển', '9786042275477', '9786042275477', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 10', N'Kim Đồng', N'quyển', '9786042275484', '9786042275484', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 11', N'Kim Đồng', N'quyển', '9786042275491', '9786042275491', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 12', N'Kim Đồng', N'quyển', '9786042286022', '9786042286022', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 13', N'Kim Đồng', N'quyển', NULL, '8935244887303', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 14', N'Kim Đồng', N'quyển', '9786042286046', '9786042286046', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 15', N'Kim Đồng', N'quyển', '9786042286053', '9786042286053', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 16', N'Kim Đồng', N'quyển', '9786042384605', '9786042384605', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 17', N'Kim Đồng', N'quyển', '9786042384612', '9786042384612', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 18', N'Kim Đồng', N'quyển', '9786042384629', '9786042384629', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 19', N'Kim Đồng', N'quyển', '9786042267175', '9786042267175', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 20', N'Kim Đồng', N'quyển', '9786042267182', '9786042267182', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 21', N'Kim Đồng', N'quyển', '9786042267267', '9786042267267', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 22', N'Kim Đồng', N'quyển', '9786042284592', '9786042284592', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 23', N'Kim Đồng', N'quyển', '9786042397063', '9786042397063', N'Soichiro Yamamoto|Mifumi Inaba'),
        (N'Yukari - Cô nàng mộng mơ - Tập 1', N'Kim Đồng', N'quyển', '9786042255943', '9786042255943', N'Soichiro Yamamoto|Yuma Suzu'),
        (N'Yukari - Cô nàng mộng mơ - Tập 2', N'Kim Đồng', N'quyển', '9786042255950', '9786042255950', N'Soichiro Yamamoto|Yuma Suzu'),
        (N'Yukari - Cô nàng mộng mơ - Tập 3', N'Kim Đồng', N'quyển', '9786042255967', '9786042255967', N'Soichiro Yamamoto|Yuma Suzu'),
        (N'Yukari - Cô nàng mộng mơ - Tập 4', N'Kim Đồng', N'quyển', '9786042255974', '9786042255974', N'Soichiro Yamamoto|Yuma Suzu'),
        (N'Yukari - Cô nàng mộng mơ - Tập 5', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto|Yuma Suzu'),
        (N'Tuyển tập truyện ngắn Soichiro Yamamoto - Thư Tình & Lãng Mạn (2 Tập)', N'Kim Đồng', N'bộ', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Mai là thứ bảy - Tập 1', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Mai là thứ bảy - Tập 2', N'Kim Đồng', N'quyển', NULL, NULL, N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 1', N'Kim Đồng', N'quyển', '9786042268202', '9786042268202', N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 2', N'Kim Đồng', N'quyển', '9786042268219', '9786042268219', N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 3', N'Kim Đồng', N'quyển', NULL, '8935244871562', N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 4', N'Kim Đồng', N'quyển', NULL, '8935244871579', N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 5', N'Kim Đồng', N'quyển', '9786042268240', '9786042268240', N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 6', N'Kim Đồng', N'quyển', '9786042268257', '9786042268257', N'Soichiro Yamamoto'),
        (N'Em gái cương thi - Kyoko - Tập 7', N'Kim Đồng', N'quyển', NULL, '8935244871609', N'Soichiro Yamamoto'),
        (N'Bảng xếp hạng Quân Vương - Tập 1', N'Kim Đồng', N'quyển', '9786042274326', '9786042274326', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 2', N'Kim Đồng', N'quyển', '9786042274821', '9786042274821', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 3', N'Kim Đồng', N'quyển', '9786042274890', '9786042274890', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 4', N'Kim Đồng', N'quyển', '9786042275385', '9786042275385', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 5', N'Kim Đồng', N'quyển', '9786042275453', '9786042275453', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 6', N'Kim Đồng', N'quyển', '9786042275576', '9786042275576', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 7', N'Kim Đồng', N'quyển', '9786042274098', '9786042274098', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 8', N'Kim Đồng', N'quyển', '9786042274135', '9786042274135', N'Sousuke Toka'),
        (N'Bảng xếp hạng Quân Vương - Tập 9', N'Kim Đồng', N'quyển', '9786042274142', '9786042274142', N'Sousuke Toka'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 1', N'Kim Đồng', N'quyển', '9786042232982', '9786042232982', N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 2', N'Kim Đồng', N'quyển', '9786042238618', '9786042238618', N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 3', N'Kim Đồng', N'quyển', '9786042268943', '9786042268943', N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 4', N'Kim Đồng', N'quyển', '9786042273411', '9786042273411', N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 5', N'Kim Đồng', N'quyển', '9786042277051', '9786042277051', N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 6', N'Kim Đồng', N'quyển', '9786042320221', '9786042320221', N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 7', N'Kim Đồng', N'quyển', '9786042329002', '9786042329002', N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 8', N'Kim Đồng', N'quyển', '9786042335638', '9786042335638', N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 9', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Light Novel) - Tập 10', N'Kim Đồng', N'quyển', '9786042251761', '9786042251761', N'Saekisan|Hanekoto'),
        (N'Thiên sứ nhà bên (Manga) - Tập 1', N'Kim Đồng', N'quyển', '9786042340519', '9786042340519', N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên (Manga) - Tập 2', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên (Manga) - Tập 3', N'Kim Đồng', N'quyển', '9786042381031', '9786042381031', N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên (Manga) - Tập 4', N'Kim Đồng', N'quyển', '9786042243612', '9786042243612', N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên (Manga) - Tập 5', N'Kim Đồng', N'quyển', '9786042399678', '9786042399678', N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên (Manga) - Tập 6', N'Kim Đồng', N'quyển', '9786042399661', '9786042399661', N'Saekisan|Hanekoto|Wan Shibata|Suzu Yuki'),
        (N'Thiên sứ nhà bên - After the rain - Tập 1', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Wan Shibata'),
        (N'Thiên sứ nhà bên - After the rain - Tập 2', N'Kim Đồng', N'quyển', NULL, NULL, N'Saekisan|Wan Shibata'),
        (N'Đàn chị hay xấu hổ - Tập 1', N'Kim Đồng', N'quyển', '9786042242493', '9786042242493', N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 2', N'Kim Đồng', N'quyển', '9786042242530', '9786042242530', N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 3', N'Kim Đồng', N'quyển', '9786042242547', '9786042242547', N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 4', N'Kim Đồng', N'quyển', '9786042242646', '9786042242646', N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 5', N'Kim Đồng', N'quyển', '9786042243650', '9786042243650', N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 6', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 7', N'Kim Đồng', N'quyển', '9786042243674', '9786042243674', N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 8', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Đàn chị hay xấu hổ - Tập 9', N'Kim Đồng', N'quyển', NULL, NULL, N'Makoto Kudo'),
        (N'Blue Box - Tập 1', N'Kim Đồng', N'quyển', '9786042245517', '9786042245517', N'Kouji Miura'),
        (N'Blue Box - Tập 2', N'Kim Đồng', N'quyển', '9786042245524', '9786042245524', N'Kouji Miura'),
        (N'Blue Box - Tập 3', N'Kim Đồng', N'quyển', '9786042245531', '9786042245531', N'Kouji Miura'),
        (N'Blue Box - Tập 4', N'Kim Đồng', N'quyển', '9786042245890', '9786042245890', N'Kouji Miura'),
        (N'Blue Box - Tập 5', N'Kim Đồng', N'quyển', '9786042245906', '9786042245906', N'Kouji Miura'),
        (N'Blue Box - Tập 6', N'Kim Đồng', N'quyển', '9786042246996', '9786042246996', N'Kouji Miura'),
        (N'Blue Box - Tập 7', N'Kim Đồng', N'quyển', '9786042250672', '9786042250672', N'Kouji Miura'),
        (N'Blue Box - Tập 8', N'Kim Đồng', N'quyển', '9786042250689', '9786042250689', N'Kouji Miura'),
        (N'Blue Box - Tập 9', N'Kim Đồng', N'quyển', '9786042250696', '9786042250696', N'Kouji Miura'),
        (N'Blue Box - Tập 10', N'Kim Đồng', N'quyển', '9786042250702', '9786042250702', N'Kouji Miura'),
        (N'Blue Box - Tập 11', N'Kim Đồng', N'quyển', '9786042250719', '9786042250719', N'Kouji Miura'),
        (N'Blue Box - Tập 12', N'Kim Đồng', N'quyển', '9786042250726', '9786042250726', N'Kouji Miura'),
        (N'Blue Box - Tập 13', N'Kim Đồng', N'quyển', '9786042412582', '9786042412582', N'Kouji Miura'),
        (N'Blue Box - Tập 14', N'Kim Đồng', N'quyển', '9786042398114', '9786042398114', N'Kouji Miura'),
        (N'Blue Box - Tập 15', N'Kim Đồng', N'quyển', '9786042398121', '9786042398121', N'Kouji Miura'),
        (N'Blue Box - Tập 16', N'Kim Đồng', N'quyển', '9786042398138', '9786042398138', N'Kouji Miura'),
        (N'Blue Box - Tập 17', N'Kim Đồng', N'quyển', '9786042420341', '9786042420341', N'Kouji Miura'),
        (N'Blue Box - Tập 18', N'Kim Đồng', N'quyển', '9786042420358', '9786042420358', N'Kouji Miura'),
        (N'Blue Box - Tập 19', N'Kim Đồng', N'quyển', '9786042420365', '9786042420365', N'Kouji Miura'),
        (N'Hội những người thích ở nhà', N'Kim Đồng', N'quyển', '9786042242462', '9786042242462', N'Chiaki Ida'),
        (N'Look Back', N'Trẻ', N'quyển', '9786041261556', '9786041261556', N'Tatsuki Fujimoto'),
        (N'Làm việc từ xa, yêu nhà hàng xóm', N'Kim Đồng', N'quyển', '9786042254861', '9786042254861', N'Kintetsu Yamada'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 1', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 2', N'IPM', N'quyển', '9786044069104', '9786044069104', N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 3', N'IPM', N'quyển', '9786044078083', '9786044078083', N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 4', N'IPM', N'quyển', '9786044078090', '9786044078090', N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 5', N'IPM', N'quyển', NULL, '8935250715836', N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 6', N'IPM', N'quyển', NULL, '8935250715843', N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 7', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 8', N'IPM', N'quyển', NULL, '8935250715874', N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 9', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 10', N'IPM', N'quyển', NULL, '8935250718066', N'Banjo Azusa'),
        (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 11', N'IPM', N'quyển', NULL, NULL, N'Banjo Azusa'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 1', N'Kim Đồng', N'quyển', NULL, '8935352627488', N'Oshioshio'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 2', N'Kim Đồng', N'quyển', '9786042235181', '8935352627495', N'Oshioshio'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 3', N'Kim Đồng', N'quyển', '9786042235198', '9786042235198', N'Oshioshio'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 4', N'Kim Đồng', N'quyển', '9786042235204', '9786042235204', N'Oshioshio'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 5', N'Kim Đồng', N'quyển', '9786042235341', '9786042235341', N'Oshioshio'),
        (N'Nai tơ ngơ ngác Nokotan - Tập 6', N'Kim Đồng', N'quyển', '9786042235358', '9786042235358', N'Oshioshio'),
        (N'Nhật kí ẩm thực của nàng hầu sành ăn - Tập 1', N'Kim Đồng', N'quyển', NULL, NULL, N'Susumu Maeya'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 1', N'Skybooks', N'quyển', '9786047731398', '9786047731398', N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 2', N'Skybooks', N'quyển', '9786047731459', '9786047731459', N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 3', N'Skybooks', N'quyển', '9786047731466', '9786047731466', N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 4', N'Skybooks', N'quyển', '9786047731480', '9786047731480', N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 5', N'Skybooks', N'quyển', '9786326042320', '8935325027994', N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 6', N'Skybooks', N'quyển', '9786326042337', '8935325029448', N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 7', N'Skybooks', N'quyển', '9786326042344', '8935325031717', N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 8', N'Skybooks', N'quyển', '9786320211074', '9786320211074', N'Keigo Shinzo'),
        (N'Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 9', N'Skybooks', N'quyển', '9786320211081', '8935325039515', N'Keigo Shinzo'),
        (N'Nguyên tội của Takopi - Tập 1', N'Kim Đồng', N'quyển', '9786042269209', '9786042269209', N'Taizan5'),
        (N'Nguyên tội của Takopi - Tập 2', N'Kim Đồng', N'quyển', '9786042269988', '9786042269988', N'Taizan5'),
        (N'Em đến cùng mưa - Tập 1', N'Kim Đồng', N'quyển', '9786042260411', '9786042260411', N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 2', N'Kim Đồng', N'quyển', '9786042260428', '9786042260428', N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 3', N'Kim Đồng', N'quyển', '9786042260435', '9786042260435', N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 4', N'Kim Đồng', N'quyển', '9786042260442', '9786042260442', N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 5', N'Kim Đồng', N'quyển', '9786042260459', '9786042260459', N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 6', N'Kim Đồng', N'quyển', '9786042260466', '9786042260466', N'Ko Nikaido'),
        (N'Em đến cùng mưa - Tập 7', N'Kim Đồng', N'quyển', '9786042419734', '9786042419734', N'Ko Nikaido'),
        (N'Hoa thơm kiêu hãnh - Tập 1', N'Trẻ', N'quyển', '9786041272866', '8934974210238', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 2', N'Trẻ', N'quyển', '9786041272873', '8934974210245', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 3', N'Trẻ', N'quyển', '9786041272880', '8934974210719', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 4', N'Trẻ', N'quyển', NULL, '8934974210849', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 5', N'Trẻ', N'quyển', '9786041272903', '8934974210955', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 6', N'Trẻ', N'quyển', '9786041272910', '8934974211488', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 7', N'Trẻ', N'quyển', NULL, '8934974211600', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 8', N'Trẻ', N'quyển', NULL, '8934974211884', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 9', N'Trẻ', N'quyển', NULL, '8934974212133', N'Saka Mikami'),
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
        (N'Hoa thơm kiêu hãnh - Tập 20', N'Trẻ', N'quyển', '9786041276826', '9786041276826', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 21', N'Trẻ', N'quyển', '9786041276833', '8934974215783', N'Saka Mikami'),
        (N'Hoa thơm kiêu hãnh - Tập 22', N'Trẻ', N'quyển', '9786041280755', '8934974216094', N'Saka Mikami'),
        (N'Nhà có 5 nàng dâu - Tập 1', N'Kim Đồng', N'quyển', '9786042229227', '9786042229227', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 2', N'Kim Đồng', N'quyển', '9786042229234', '9786042229234', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 3', N'Kim Đồng', N'quyển', '9786042229241', '9786042229241', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 4', N'Kim Đồng', N'quyển', '9786042229258', '9786042229258', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 5', N'Kim Đồng', N'quyển', '9786042229265', '9786042229265', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 6', N'Kim Đồng', N'quyển', '9786042229272', '9786042229272', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 7', N'Kim Đồng', N'quyển', '9786042229289', '9786042229289', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 8', N'Kim Đồng', N'quyển', '9786042237048', '9786042237048', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 9', N'Kim Đồng', N'quyển', NULL, '8935244868913', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 10', N'Kim Đồng', N'quyển', NULL, '8935244868920', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 11', N'Kim Đồng', N'quyển', '9786042237079', '9786042237079', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 12', N'Kim Đồng', N'quyển', '9786042237086', '9786042237086', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 13', N'Kim Đồng', N'quyển', '9786042237093', '9786042237093', N'Negi Haruba'),
        (N'Nhà có 5 nàng dâu - Tập 14', N'Kim Đồng', N'quyển', '9786042237109', '9786042237109', N'Negi Haruba'),
        (N'Bocchi The Rock! - Tập 1', N'Kim Đồng', N'quyển', NULL, '8935352604601', N'Aki Hamaji'),
        (N'Bocchi The Rock! - Tập 2', N'Kim Đồng', N'quyển', NULL, '8935352604618', N'Aki Hamaji'),
        (N'Bocchi The Rock! - Tập 3', N'Kim Đồng', N'quyển', '9786042375788', '9786042375788', N'Aki Hamaji'),
        (N'Bocchi The Rock! - Tập 4', N'Kim Đồng', N'quyển', NULL, '8935352604632', N'Aki Hamaji'),
        (N'Bocchi The Rock! - Tập 5', N'Kim Đồng', N'quyển', NULL, '8935352604649', N'Aki Hamaji'),
        (N'Bocchi The Rock! - Tập 6', N'Kim Đồng', N'quyển', NULL, '8935352604656', N'Aki Hamaji'),
        (N'Frieren Pháp sư tiễn táng - Tập 1', N'Kim Đồng', N'quyển', '9786042337441', '9786042337441', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 2', N'Kim Đồng', N'quyển', '9786042338219', '9786042338219', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 3', N'Kim Đồng', N'quyển', '9786042338226', '9786042338226', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 4', N'Kim Đồng', N'quyển', '9786042338233', '9786042338233', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 5', N'Kim Đồng', N'quyển', '9786042338240', '9786042338240', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 6', N'Kim Đồng', N'quyển', '9786042338257', '9786042338257', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 7', N'Kim Đồng', N'quyển', '9786042338264', '9786042338264', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 8', N'Kim Đồng', N'quyển', '9786042338271', '9786042338271', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 9', N'Kim Đồng', N'quyển', '9786042338288', '9786042338288', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 10', N'Kim Đồng', N'quyển', '9786042338295', '9786042338295', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 11', N'Kim Đồng', N'quyển', '9786042378413', '9786042378413', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 12', N'Kim Đồng', N'quyển', '9786042378420', '9786042378420', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Frieren Pháp sư tiễn táng - Tập 13', N'Kim Đồng', N'quyển', '9786042412568', '9786042412568', N'Kanehito Yamada|Tsukasa Abe'),
        (N'Tanukoi - Mùa xuân của Tanuki - Tập 1', N'Skybooks', N'quyển', '9786044472997', '9786044472997', N'Uraroji'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 1', N'Kim Đồng', N'quyển', '9786042393621', '9786042393621', N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 2', N'Kim Đồng', N'quyển', '9786042393638', '9786042393638', N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 3', N'Kim Đồng', N'quyển', '9786042393645', '9786042393645', N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 4', N'Kim Đồng', N'quyển', '9786042393652', '9786042393652', N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 5', N'Kim Đồng', N'quyển', '9786042393669', '9786042393669', N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 6', N'Kim Đồng', N'quyển', '9786042396387', '9786042396387', N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 7', N'Kim Đồng', N'quyển', '9786042396394', '9786042396394', N'Uoyama'),
        (N'Chàng đầu gấu và cô nàng khiếm thị - Tập 8', N'Kim Đồng', N'quyển', '9786042396400', '9786042396400', N'Uoyama'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 1', N'Kim Đồng', N'quyển', '9786042251938', '9786042251938', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 2', N'Kim Đồng', N'quyển', '9786042251945', '9786042251945', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 3', N'Kim Đồng', N'quyển', '9786042264181', '9786042264181', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 4', N'Kim Đồng', N'quyển', '9786042264198', '9786042264198', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 5', N'Kim Đồng', N'quyển', '9786042264204', '9786042264204', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 6', N'Kim Đồng', N'quyển', '9786042399395', '9786042399395', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 7', N'Kim Đồng', N'quyển', NULL, NULL, N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 8', N'Kim Đồng', N'quyển', '9786042399418', '9786042399418', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 9', N'Kim Đồng', N'quyển', '9786042399616', '9786042399616', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 10', N'Kim Đồng', N'quyển', '9786042399623', '9786042399623', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 11', N'Kim Đồng', N'quyển', '9786042422178', '9786042422178', N'Yui Tamura'),
        (N'Những Ngày Thường Bất Ổn Của Yano - Tập 12', N'Kim Đồng', N'quyển', '9786042422185', '9786042422185', N'Yui Tamura'),
        (N'Báo Cáo Hằng Ngày Về Đàn Chị Phù Thủy - Tập 1', N'Skybooks', N'quyển', '9786320008520', '8935325032103', N'Maka Mochida'),
        (N'Báo Cáo Hằng Ngày Về Đàn Chị Phù Thủy - Tập 2', N'Skybooks', N'quyển', '9786320008537', '9786320008537', N'Maka Mochida'),
        (N'5 Giây Đếm Ngược, Phù Thủy Được Yêu', N'IPM', N'quyển', NULL, '8935250717304', N'Sumiya Zeniko'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 1', N'Kim Đồng', N'quyển', '9786042231466', '9786042231466', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 2', N'Kim Đồng', N'quyển', '9786042231473', '9786042231473', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 3', N'Kim Đồng', N'quyển', '9786042231480', '9786042231480', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 4', N'Kim Đồng', N'quyển', '9786042236683', '9786042236683', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 5', N'Kim Đồng', N'quyển', '9786042236690', '9786042236690', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 6', N'Kim Đồng', N'quyển', '9786042236706', '9786042236706', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 7', N'Kim Đồng', N'quyển', '9786042376341', '9786042376341', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 8', N'Kim Đồng', N'quyển', '9786042302173', '9786042302173', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 9', N'Kim Đồng', N'quyển', NULL, '8935244872422', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 10', N'Kim Đồng', N'quyển', '9786042236744', '9786042236744', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 11', N'Kim Đồng', N'quyển', '9786042236751', '9786042236751', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 12', N'Kim Đồng', N'quyển', '9786042236768', '9786042236768', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 13', N'Kim Đồng', N'quyển', '9786042236775', '9786042236775', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 14', N'Kim Đồng', N'quyển', '9786042236782', '9786042236782', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 15', N'Kim Đồng', N'quyển', NULL, '8935244876277', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 16', N'Kim Đồng', N'quyển', '9786042236805', '9786042236805', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 17', N'Kim Đồng', N'quyển', '9786042236812', '9786042236812', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 18', N'Kim Đồng', N'quyển', '9786042283991', '9786042283991', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 19', N'Kim Đồng', N'quyển', '9786042284004', '9786042284004', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 20', N'Kim Đồng', N'quyển', '9786042279499', '8935244883992', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 21', N'Kim Đồng', N'quyển', '9786042284028', '9786042284028', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 22', N'Kim Đồng', N'quyển', NULL, '8935244890013', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 23', N'Kim Đồng', N'quyển', '9786042284042', '9786042284042', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 24', N'Kim Đồng', N'quyển', '9786042284059', '9786042284059', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 25', N'Kim Đồng', N'quyển', '9786042284066', '9786042284066', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 26', N'Kim Đồng', N'quyển', '9786042396875', '9786042396875', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 27', N'Kim Đồng', N'quyển', '9786042396882', '9786042396882', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 28', N'Kim Đồng', N'quyển', '9786042396899', '9786042396899', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 29', N'Kim Đồng', N'quyển', '9786042396905', '9786042396905', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 30', N'Kim Đồng', N'quyển', '9786042396912', '9786042396912', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 31', N'Kim Đồng', N'quyển', '9786042396929', '9786042396929', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 32', N'Kim Đồng', N'quyển', '9786042396936', '9786042396936', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 33', N'Kim Đồng', N'quyển', '9786042396943', '9786042396943', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 34', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 35', N'Kim Đồng', N'quyển', '9786042396967', '9786042396967', N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 36', N'Kim Đồng', N'quyển', NULL, NULL, N'Tomohito Oda'),
        (N'Komi - Nữ Thần Sợ Giao Tiếp - Tập 37', N'Kim Đồng', N'quyển', '9786042396981', '9786042396981', N'Tomohito Oda'),
        (N'Don''t Like This', N'AMAK', N'quyển', '9786044071664', '9786044071664', N'Kaori Tsurutani'),
        (N'Trái dấu hút nhau - Tập 1', N'Trẻ', N'quyển', '9786041280106', '8934974213543', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 2', N'Trẻ', N'quyển', '9786041280113', '8934974213666', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 3', N'Trẻ', N'quyển', '9786041276963', '8934974216346', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 4', N'Trẻ', N'quyển', '9786041276970', '8934974216513', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 5', N'Trẻ', N'quyển', '9786041276987', '8934974216865', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 6', N'Trẻ', N'quyển', '9786041276994', '8934974217220', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 7', N'Trẻ', N'quyển', '9786041277007', '8934974217411', N'Kocha Agasawa'),
        (N'Trái dấu hút nhau - Tập 8', N'Trẻ', N'quyển', '9786041277014', '8934974217688', N'Kocha Agasawa'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 1', N'Kim Đồng', N'quyển', '9786042417945', '9786042417945', N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 2', N'Kim Đồng', N'quyển', NULL, NULL, N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 3', N'Kim Đồng', N'quyển', NULL, NULL, N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 4', N'Kim Đồng', N'quyển', '9786042417976', '9786042417976', N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 5', N'Kim Đồng', N'quyển', NULL, NULL, N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 6', N'Kim Đồng', N'quyển', '9786042417990', '9786042417990', N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 7', N'Kim Đồng', N'quyển', '9786042418003', '9786042418003', N'Hitsuzi Yamada'),
        (N'Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 8', N'Kim Đồng', N'quyển', '9786042418010', '9786042418010', N'Hitsuzi Yamada'),
        (N'Khi trai đẹp hẹn hò - Tập 1', N'Kim Đồng', N'quyển', '9786042340595', '9786042340595', N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 2', N'Kim Đồng', N'quyển', '9786042380812', '9786042380812', N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 3', N'Kim Đồng', N'quyển', '9786042380829', '9786042380829', N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 4', N'Kim Đồng', N'quyển', '9786042380836', '9786042380836', N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 5', N'Kim Đồng', N'quyển', '9786042383813', '9786042383813', N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 6', N'Kim Đồng', N'quyển', '9786042383851', '9786042383851', N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 7', N'Kim Đồng', N'quyển', '9786042383899', '9786042383899', N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 8', N'Kim Đồng', N'quyển', '9786042252034', '9786042252034', N'Nana Aokawa'),
        (N'Khi trai đẹp hẹn hò - Tập 9', N'Kim Đồng', N'quyển', '9786042394185', '9786042394185', N'Nana Aokawa'),
        (N'Chàng Yugami không có bạn bè - Tập 1', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 2', N'Kim Đồng', N'quyển', '9786042420198', '9786042420198', N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 3', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 4', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 5', N'Kim Đồng', N'quyển', NULL, NULL, N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 6', N'Kim Đồng', N'quyển', '9786042420235', '9786042420235', N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 7', N'Kim Đồng', N'quyển', '9786042420242', '9786042420242', N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 8', N'Kim Đồng', N'quyển', '9786042420259', '9786042420259', N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 9', N'Kim Đồng', N'quyển', '9786042420266', '9786042420266', N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 10', N'Kim Đồng', N'quyển', '9786042420273', '9786042420273', N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 11', N'Kim Đồng', N'quyển', '9786042420280', '9786042420280', N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 12', N'Kim Đồng', N'quyển', '9786042420297', '9786042420297', N'Jun Sakura'),
        (N'Chàng Yugami không có bạn bè - Tập 13', N'Kim Đồng', N'quyển', '9786042420303', '9786042420303', N'Jun Sakura'),
        (N'Hakumei và Mikochi - Tập 1', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 2', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 3', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 4', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 5', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 6', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 7', N'IPM', N'quyển', NULL, NULL, N'Takuto Kashiki'),
        (N'Hakumei và Mikochi - Tập 8', N'IPM', N'quyển', '9786320713028', '9786320713028', N'Takuto Kashiki'),
        (N'Cô mèo bàn bên và Cậu bạn nai tơ - Tập 1', N'IPM', N'quyển', NULL, NULL, N'Akinoko'),
        (N'Cô mèo bàn bên và Cậu bạn nai tơ - Tập 2', N'IPM', N'quyển', NULL, NULL, N'Akinoko'),
        (N'Cô mèo bàn bên và Cậu bạn nai tơ - Tập 3', N'IPM', N'quyển', '9786320713684', '9786320713684', N'Akinoko'),
        (N'Cô mèo bàn bên và Cậu bạn nai tơ - Tập 4', N'IPM', N'quyển', '9786320713691', '9786320713691', N'Akinoko'),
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

    DECLARE @NewProductCount INT = 0;
    DECLARE @ExistingProductCount INT = 0;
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

        SELECT @AuthorCodesJson =
            N'[' + COALESCE(
                STRING_AGG(CONVERT(NVARCHAR(MAX), N'"' + AM.MATG + N'"'), N','),
                N''
            ) + N']'
        FROM @AuthorMap AM
        INNER JOIN (
            SELECT DISTINCT LTRIM(RTRIM(value)) AS TENTG
            FROM STRING_SPLIT(COALESCE(@BookAuthors, N''), N'|')
            WHERE NULLIF(LTRIM(RTRIM(value)), N'') IS NOT NULL
        ) A ON A.TENTG = AM.TENTG;

        IF @ExistingCode IS NOT NULL
        BEGIN
            IF ISNULL(@ExistingDeleted, 0) = 1
                THROW 54004, N'Da ton tai sach cung ten va nha xuat ban nhung dang bi xoa mem. Hay kiem tra thu cong truoc khi nhap lai.', 1;

            IF @ISBN IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.SACH WHERE ISBN = @ISBN AND MASP <> @ExistingCode)
                THROW 54006, N'ISBN trong du lieu seed da duoc gan cho mot san pham khac.', 1;
            IF @ISBN IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.SACH WHERE MASP = @ExistingCode AND ISBN IS NOT NULL AND ISBN <> @ISBN)
                THROW 54007, N'ISBN seed khac ISBN dang co cua san pham. Hay doi chieu truoc khi cap nhat.', 1;
            IF @Barcode IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.SAN_PHAM WHERE BARCODE = @Barcode AND MASP <> @ExistingCode)
                THROW 54008, N'Barcode trong du lieu seed da duoc gan cho mot san pham khac.', 1;
            IF @Barcode IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.SAN_PHAM WHERE MASP = @ExistingCode AND BARCODE IS NOT NULL AND BARCODE <> @Barcode)
                THROW 54009, N'Barcode seed khac barcode dang co cua san pham. Hay doi chieu truoc khi cap nhat.', 1;

            UPDATE dbo.SACH
            SET ISBN = COALESCE(NULLIF(ISBN, ''), @ISBN)
            WHERE MASP = @ExistingCode AND @ISBN IS NOT NULL;

            UPDATE dbo.SAN_PHAM
            SET BARCODE = COALESCE(NULLIF(BARCODE, ''), @Barcode)
            WHERE MASP = @ExistingCode AND @Barcode IS NOT NULL;

            INSERT INTO dbo.THUOC_TG (MATG, MASP)
            SELECT AM.MATG, @ExistingCode
            FROM @AuthorMap AM
            INNER JOIN (
                SELECT DISTINCT LTRIM(RTRIM(value)) AS TENTG
                FROM STRING_SPLIT(COALESCE(@BookAuthors, N''), N'|')
                WHERE NULLIF(LTRIM(RTRIM(value)), N'') IS NOT NULL
            ) A ON A.TENTG = AM.TENTG
            WHERE NOT EXISTS (
                SELECT 1 FROM dbo.THUOC_TG TT
                WHERE TT.MATG = AM.MATG AND TT.MASP = @ExistingCode
            );

            SET @ExistingProductCount += 1;
        END
        ELSE
        BEGIN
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

            SET @NewProductCount += 1;
        END;

        FETCH NEXT FROM book_cursor
            INTO @BookName, @BookPublisher, @Unit, @ISBN, @Barcode, @BookAuthors;
    END;

    CLOSE book_cursor;
    DEALLOCATE book_cursor;

    UPDATE SP
    SET HIEN_THI_ONLINE = 1,
        NGAY_CAP_NHAT_WEB = SYSUTCDATETIME()
    FROM dbo.SAN_PHAM SP
    INNER JOIN dbo.SACH S ON S.MASP = SP.MASP
    INNER JOIN @PublisherMap PM ON PM.MANXB = S.MANXB
    INNER JOIN @BookSeed B ON B.TENSP = SP.TENSP AND B.TENNXB = PM.TENNXB
    WHERE ISNULL(SP.IS_DELETED, 0) = 0;

    COMMIT TRANSACTION;

    SELECT
        COUNT(*) AS TONG_SO_DONG_DU_LIEU,
        @NewProductCount AS SO_SAN_PHAM_VUA_TAO,
        @ExistingProductCount AS SO_SAN_PHAM_DA_CO,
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
    INNER JOIN dbo.SAN_PHAM SP ON SP.TENSP = B.TENSP
    INNER JOIN dbo.SACH S ON S.MASP = SP.MASP AND S.MANXB = PM.MANXB
    ORDER BY B.STT;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
