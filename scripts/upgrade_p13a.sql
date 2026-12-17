/*
    Chỉ nâng cấp BookHub đã có hai bảng trả hàng P1.3A.
    Dừng dịch vụ, sao lưu và chọn CSDLQLNHASACH trong cửa sổ SSMS mới.
    Chạy toàn bộ tệp này, sau đó chạy database/sql_objects.sql nếu thành công.
    Bỏ bảng tin theo đơn sau khi kiểm tra từng tin. Không chạy trên P1.2.
*/
IF DB_NAME() <> N'CSDLQLNHASACH' OR @@TRANCOUNT <> 0
    THROW 53531, N'Chọn CSDLQLNHASACH trong cửa sổ mới, ngoài giao dịch khác.', 1;
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;

BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @Cu BIT = IIF(OBJECT_ID(N'dbo.TIN_NHAN_DON_ONLINE', N'U') IS NULL, 0, 1),
            @Chung BIT = IIF(OBJECT_ID(N'dbo.TIN_NHAN_HO_TRO', N'U') IS NULL, 0, 1),
            @CoMaDon BIT = IIF(COL_LENGTH(N'dbo.TIN_NHAN_HO_TRO', N'MADH_CU') IS NULL, 0, 1),
            @SoTin BIGINT, @SoDong BIGINT;
    IF OBJECT_ID(N'dbo.YEU_CAU_TRA_HANG_ONLINE', N'U') IS NULL
       OR OBJECT_ID(N'dbo.CHI_TIET_TRA_HANG_ONLINE', N'U') IS NULL
       OR (@Cu = 0 AND @Chung = 0)
        THROW 53532, N'Chưa có đủ bảng P1.3A. Kiểm tra phiên bản trước khi nâng cấp.', 1;

    -- Giữ khóa đến COMMIT. Không gộp các tin trùng mã hoặc tự đoán chủ đơn.
    IF @Cu = 1
    BEGIN
        IF @Chung = 1 AND @CoMaDon = 0
            THROW 53533, N'Không thể xác minh nguồn tin trong hai bảng. Giữ nguyên để đối chiếu.', 1;
        IF (SELECT COUNT(*) FROM sys.columns WHERE object_id = OBJECT_ID(N'dbo.TIN_NHAN_DON_ONLINE')) <> 6
            THROW 53534, N'Bảng tin cũ có cấu trúc khác phiên bản hỗ trợ.', 1;
        EXEC sys.sp_executesql N'
            SELECT @N = COUNT_BIG(*) FROM dbo.TIN_NHAN_DON_ONLINE WITH (TABLOCKX, HOLDLOCK);
            IF EXISTS (SELECT 1 FROM dbo.TIN_NHAN_DON_ONLINE T
                       LEFT JOIN dbo.DON_HANG_ONLINE D WITH (HOLDLOCK) ON D.MADH = T.MADH
                       WHERE D.MAKH IS NULL)
                THROW 53535, N''Có tin không xác định được chủ đơn.'', 1;
            IF EXISTS (SELECT MATIN FROM dbo.TIN_NHAN_DON_ONLINE GROUP BY MATIN HAVING COUNT(*) > 1)
                THROW 53536, N''Mã tin cũ bị trùng.'', 1;', N'@N bigint OUTPUT', @SoTin OUTPUT;
    END;

    IF @Chung = 0
    BEGIN
        CREATE TABLE dbo.TIN_NHAN_HO_TRO (
            MAKH VARCHAR(20) NOT NULL REFERENCES dbo.KHACH_HANG(MAKH),
            MATIN INT IDENTITY(1,1) NOT NULL,
            MANV VARCHAR(20) NULL REFERENCES dbo.NHAN_VIEN(MANV),
            KHOA_GUI CHAR(32) NULL,
            NOI_DUNG NVARCHAR(1000) NOT NULL CHECK (LEN(LTRIM(RTRIM(NOI_DUNG))) > 0),
            NGAY_GUI DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
            CONSTRAINT PK_TIN_NHAN_HO_TRO PRIMARY KEY (MATIN)
        );
        -- Khóa gửi cũ chỉ có nghĩa trong một đơn. Không dùng lại cho hội thoại chung.
        EXEC sys.sp_executesql N'
            SET IDENTITY_INSERT dbo.TIN_NHAN_HO_TRO ON;
            BEGIN TRY
                INSERT dbo.TIN_NHAN_HO_TRO (MAKH, MATIN, MANV, NOI_DUNG, NGAY_GUI)
                SELECT D.MAKH, T.MATIN, T.MANV, T.NOI_DUNG, T.NGAY_GUI
                FROM dbo.TIN_NHAN_DON_ONLINE T JOIN dbo.DON_HANG_ONLINE D ON D.MADH = T.MADH;
            END TRY
            BEGIN CATCH
                SET IDENTITY_INSERT dbo.TIN_NHAN_HO_TRO OFF;
                THROW;
            END CATCH;
            SET IDENTITY_INSERT dbo.TIN_NHAN_HO_TRO OFF;';
        CREATE INDEX IX_TIN_NHAN_HO_TRO_GIO ON dbo.TIN_NHAN_HO_TRO (MAKH, NGAY_GUI) WHERE MANV IS NULL;
    END;

    IF @Cu = 1 AND @CoMaDon = 1
        EXEC sys.sp_executesql N'
            IF EXISTS (
                SELECT MATIN, MADH, KHOA_GUI FROM dbo.TIN_NHAN_DON_ONLINE
                EXCEPT
                SELECT MATIN, MADH_CU, KHOA_GUI FROM dbo.TIN_NHAN_HO_TRO WITH (TABLOCKX, HOLDLOCK)
            ) THROW 53537, N''Thiếu tin đã chuyển hoặc sai mã đơn, khóa gửi. Giữ nguyên cả hai bảng.'', 1;';

    IF @CoMaDon = 1
        EXEC sys.sp_executesql N'
            DROP INDEX UX_TIN_NHAN_HO_TRO_GUI ON dbo.TIN_NHAN_HO_TRO;
            ALTER TABLE dbo.TIN_NHAN_HO_TRO ALTER COLUMN KHOA_GUI CHAR(32) NULL;
            UPDATE dbo.TIN_NHAN_HO_TRO SET KHOA_GUI = NULL WHERE MADH_CU IS NOT NULL;
            ALTER TABLE dbo.TIN_NHAN_HO_TRO DROP COLUMN MADH_CU;
            ALTER TABLE dbo.TIN_NHAN_HO_TRO DROP CONSTRAINT PK_TIN_NHAN_HO_TRO;
            ALTER TABLE dbo.TIN_NHAN_HO_TRO ADD CONSTRAINT PK_TIN_NHAN_HO_TRO PRIMARY KEY (MATIN);';

    IF @Chung = 0 OR @CoMaDon = 1
    BEGIN
        CREATE INDEX IX_TIN_NHAN_HO_TRO_KH ON dbo.TIN_NHAN_HO_TRO (MAKH, MATIN DESC) INCLUDE (MANV, NGAY_GUI);
        CREATE UNIQUE INDEX UX_TIN_NHAN_HO_TRO_GUI ON dbo.TIN_NHAN_HO_TRO (MAKH, KHOA_GUI) WHERE KHOA_GUI IS NOT NULL;
    END;

    IF @Cu = 1
    BEGIN
        -- So từng tin, kể cả NULL ở MANV và từng byte nội dung (dấu, khoảng trắng).
        EXEC sys.sp_executesql N'
            IF EXISTS (
                SELECT T.MATIN, D.MAKH, T.MANV, T.NGAY_GUI, CONVERT(VARBINARY(2000), T.NOI_DUNG)
                FROM dbo.TIN_NHAN_DON_ONLINE T JOIN dbo.DON_HANG_ONLINE D ON D.MADH = T.MADH
                EXCEPT
                SELECT MATIN, MAKH, MANV, NGAY_GUI, CONVERT(VARBINARY(2000), NOI_DUNG)
                FROM dbo.TIN_NHAN_HO_TRO WHERE KHOA_GUI IS NULL
            ) THROW 53538, N''Lịch sử chat chưa khớp. Giữ nguyên cả hai bảng.'', 1;';
        DROP PROCEDURE IF EXISTS dbo.sp_GuiTinNhanDonOnline;
        DROP VIEW IF EXISTS dbo.vw_ChoTraLoiDonOnline, dbo.vw_TinNhanDonOnline;
        DROP TABLE dbo.TIN_NHAN_DON_ONLINE;
    END;

    IF COL_LENGTH(N'dbo.CHI_TIET_TRA_HANG_ONLINE', N'MADH') IS NOT NULL
        EXEC sys.sp_executesql N'
            SELECT @N = COUNT_BIG(*) FROM dbo.CHI_TIET_TRA_HANG_ONLINE WITH (TABLOCKX, HOLDLOCK);
            IF EXISTS (SELECT MAYC FROM dbo.YEU_CAU_TRA_HANG_ONLINE WITH (TABLOCKX, HOLDLOCK)
                       GROUP BY MAYC HAVING COUNT_BIG(*) > 1)
                THROW 53539, N''Mã phiếu trả bị trùng giữa các đơn.'', 1;
            IF EXISTS (
                SELECT 1 FROM dbo.CHI_TIET_TRA_HANG_ONLINE T
                LEFT JOIN dbo.YEU_CAU_TRA_HANG_ONLINE Y ON Y.MAYC = T.MAYC AND Y.MADH = T.MADH
                LEFT JOIN dbo.CHI_TIET_DON_HANG_ONLINE C WITH (HOLDLOCK) ON C.MADH = T.MADH AND C.MASP = T.MASP
                WHERE Y.MAYC IS NULL OR C.MASP IS NULL
            ) THROW 53540, N''Có chi tiết trả hàng không khớp phiếu hoặc đơn.'', 1;
            ALTER TABLE dbo.CHI_TIET_TRA_HANG_ONLINE DROP CONSTRAINT FK_CTTH_YC, FK_CTTH_DONG, PK_CTTH_ONLINE;
            ALTER TABLE dbo.YEU_CAU_TRA_HANG_ONLINE DROP CONSTRAINT PK_YCTH_ONLINE;
            ALTER TABLE dbo.YEU_CAU_TRA_HANG_ONLINE ADD CONSTRAINT PK_YCTH_ONLINE PRIMARY KEY (MAYC);
            ALTER TABLE dbo.CHI_TIET_TRA_HANG_ONLINE DROP COLUMN MADH;
            ALTER TABLE dbo.CHI_TIET_TRA_HANG_ONLINE ADD
                CONSTRAINT PK_CTTH_ONLINE PRIMARY KEY (MAYC, MASP),
                CONSTRAINT FK_CTTH_YC FOREIGN KEY (MAYC) REFERENCES dbo.YEU_CAU_TRA_HANG_ONLINE(MAYC),
                CONSTRAINT FK_CTTH_SP FOREIGN KEY (MASP) REFERENCES dbo.SAN_PHAM(MASP);',
            N'@N bigint OUTPUT', @SoDong OUTPUT;

    COMMIT TRANSACTION;
    SELECT COALESCE(@SoTin, 0) AS SO_TIN_DA_DOI_CHIEU, COALESCE(@SoDong, 0) AS SO_DONG_TRA_DA_CHUYEN,
           N'Tiếp tục chạy database/sql_objects.sql trước khi khởi động dịch vụ.' AS BUOC_TIEP_THEO;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
