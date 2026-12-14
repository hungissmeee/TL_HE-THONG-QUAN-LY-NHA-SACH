/*
    Migration 026 - Enforce product sale-price permissions on product creation.

    Warehouse users may create a product only with GIABAN = 0.
    Managers/Admins can set the sale price at creation or later.
    This rule is enforced inside SQL Server, not only by the web form.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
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
