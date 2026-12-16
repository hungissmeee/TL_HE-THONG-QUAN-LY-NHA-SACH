/*
    BO DU LIEU SACH DO NGUOI DUNG CUNG CAP
    Ho tro CSDL moi/trang: neu SAN_PHAM rong, ma dau tien se la SP001.
    Ma SP duoc tao theo dung thu tu trong data/book_products.tsv.
    Nguon danh sach: data/book_products.tsv

    Chi co ten sach va nha xuat ban duoc cung cap.
    ISBN, nam xuat ban, tac gia, the loai, danh muc, barcode, anh va mo ta
    duoc de trong de tranh tu suy dien thong tin thu muc.
    Gia ban, VAT va ton kho khoi tao bang 0; san pham chua duoc hien thi online.

    Chay sau database/script.sql va database/sql_objects.sql.
    Nen chay bang SQL Login admin hoac tai khoan Quan ly/Nhan vien kho hop le.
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
            IF EXISTS (
                SELECT 1 FROM dbo.NHA_XUAT_BAN
                WHERE MANXB = @FallbackCode
            )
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
        PRIMARY KEY (TENSP, TENNXB)
    );

    INSERT INTO @BookSeed (TENSP, TENNXB, DVT)
    VALUES
    (N'Cecilia & Lawrence', N'Kim Đồng', N'quyển'),
    (N'Dã ngoại thảnh thơi', N'Kim Đồng', N'quyển'),
    (N'Chu du ẩm thực tại Dị giới với kĩ năng không tưởng', N'Kim Đồng', N'quyển'),
    (N'Sui phiêu lưu ký', N'Kim Đồng', N'quyển'),
    (N'Cô bạn tôi thầm thích lại quên mang kính rồi', N'Kim Đồng', N'quyển'),
    (N'Nhất quỷ nhì ma, thứ ba Takagi', N'Kim Đồng', N'quyển'),
    (N'Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi', N'Kim Đồng', N'quyển'),
    (N'Yukari - Cô nàng mộng mơ', N'Kim Đồng', N'quyển'),
    (N'Combo Thư tình & Lãng mạn', N'Kim Đồng', N'bộ'),
    (N'Mai là thứ bảy', N'Kim Đồng', N'quyển'),
    (N'Em gái cương thi - Kyoko', N'Kim Đồng', N'quyển'),
    (N'Bảng xếp hạng Quân Vương', N'Kim Đồng', N'quyển'),
    (N'Thiên sứ nhà bên', N'Kim Đồng', N'quyển'),
    (N'Thiên sứ nhà bên - After the rain', N'Kim Đồng', N'quyển'),
    (N'Đàn chị hay xấu hổ', N'Kim Đồng', N'quyển'),
    (N'Blue Box', N'Kim Đồng', N'quyển'),
    (N'Hội những người thích ở nhà', N'Kim Đồng', N'quyển'),
    (N'Look Back', N'Trẻ', N'quyển'),
    (N'Làm việc từ xa, yêu nhà hàng xóm', N'Kim Đồng', N'quyển'),
    (N'Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu', N'IPM', N'quyển'),
    (N'Nai tơ ngơ ngác Nokotan', N'Kim Đồng', N'quyển'),
    (N'Nhật kí ẩm thực của nàng hầu sành ăn', N'Kim Đồng', N'quyển'),
    (N'Hirayasumi - Những Tháng Ngày Chơi Vơi', N'Skybooks', N'quyển'),
    (N'Nguyên tội của Takopi', N'Kim Đồng', N'quyển'),
    (N'Em đến cùng mưa', N'Kim Đồng', N'quyển'),
    (N'Hoa thơm kiêu hãnh', N'Trẻ', N'quyển'),
    (N'Nhà có 5 nàng dâu', N'Kim Đồng', N'quyển'),
    (N'Bocchi The Rock!', N'Kim Đồng', N'quyển'),
    (N'Frieren Pháp sư tiễn táng', N'Kim Đồng', N'quyển'),
    (N'Tanukoi - Mùa xuân của Tanuki', N'Skybooks', N'quyển'),
    (N'Chàng đầu gấu và cô nàng khiếm thị', N'Kim Đồng', N'quyển'),
    (N'Những Ngày Thường Bất Ổn Của Yano', N'Kim Đồng', N'quyển'),
    (N'Báo Cáo Hằng Ngày Về Đàn Chị Phù Thủy', N'Skybooks', N'quyển'),
    (N'5 Giây Đếm Ngược, Phù Thủy Được Yêu', N'IPM', N'quyển'),
    (N'Komi - Nữ Thần Sợ Giao Tiếp', N'Kim Đồng', N'quyển'),
    (N'Don''t Like This', N'AMAK', N'quyển'),
    (N'Trái dấu hút nhau', N'Trẻ', N'quyển'),
    (N'Mèo siêu đỉnh hôm nay lại buồn thinh', N'Kim Đồng', N'quyển'),
    (N'Khi trai đẹp hẹn hò', N'Kim Đồng', N'quyển'),
    (N'Chàng Yugami không có bạn bè', N'Kim Đồng', N'quyển'),
    (N'Hakumei và Mikochi', N'IPM', N'quyển'),
    (N'Cô mèo bàn bên và Cậu bạn nai tơ', N'IPM', N'quyển');

    DECLARE @CreatedProducts TABLE (MASP VARCHAR(20) NOT NULL PRIMARY KEY);
    DECLARE @BookName NVARCHAR(150);
    DECLARE @BookPublisher NVARCHAR(100);
    DECLARE @Unit NVARCHAR(30);
    DECLARE @ExistingCode VARCHAR(20);
    DECLARE @ExistingDeleted BIT;

    DECLARE book_cursor CURSOR LOCAL FAST_FORWARD FOR
        SELECT TENSP, TENNXB, DVT
        FROM @BookSeed
        ORDER BY STT;

    OPEN book_cursor;
    FETCH NEXT FROM book_cursor INTO @BookName, @BookPublisher, @Unit;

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
            INSERT INTO @CreatedProducts (MASP)
            EXEC dbo.sp_LuuSanPham
                @MASP = NULL,
                @LOAI = 'book',
                @TENSP = @BookName,
                @DVT = @Unit,
                @BARCODE = NULL,
                @GIABAN = 0,
                @VAT = 0,
                @ISBN = NULL,
                @NAMXB = NULL,
                @MANXB = @PublisherCode,
                @BookCategoriesJson = N'[]',
                @AuthorsJson = N'[]',
                @GenresJson = N'[]';
        END;

        FETCH NEXT FROM book_cursor INTO @BookName, @BookPublisher, @Unit;
    END;

    CLOSE book_cursor;
    DEALLOCATE book_cursor;

    UPDATE SP
    SET HIEN_THI_ONLINE = 0
    FROM dbo.SAN_PHAM SP
    INNER JOIN @CreatedProducts C ON C.MASP = SP.MASP;

    COMMIT TRANSACTION;

    SELECT
        COUNT(*) AS TONG_SO_DAU_SACH,
        (SELECT COUNT(*) FROM @CreatedProducts) AS SO_SAN_PHAM_VUA_TAO,
        COUNT(*) - (SELECT COUNT(*) FROM @CreatedProducts) AS SO_SAN_PHAM_DA_CO
    FROM @BookSeed;

    SELECT
        SP.MASP,
        SP.TENSP,
        NXB.TENNXB,
        SP.DVT,
        SP.GIABAN,
        SP.SLTON,
        SP.HIEN_THI_ONLINE
    FROM @BookSeed B
    INNER JOIN @PublisherMap PM ON PM.TENNXB = B.TENNXB
    INNER JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = PM.MANXB
    INNER JOIN dbo.SACH S ON S.MANXB = PM.MANXB
    INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = S.MASP AND SP.TENSP = B.TENSP
    ORDER BY SP.MASP;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
