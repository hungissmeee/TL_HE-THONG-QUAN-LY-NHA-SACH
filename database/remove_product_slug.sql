/*
    Remove the manually maintained SAN_PHAM.SLUG column.

    Run with a DBA account after backing up the database and before deploying
    the application version that generates URLs from TENSP + MASP.
    This migration is idempotent and leaves all product records unchanged.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF OBJECT_ID(N'dbo.SAN_PHAM', N'U') IS NULL
    THROW 54400, N'Không tìm thấy dbo.SAN_PHAM.', 1;
GO

BEGIN TRY
    BEGIN TRANSACTION;

    IF EXISTS (
        SELECT 1 FROM sys.indexes
        WHERE object_id = OBJECT_ID(N'dbo.SAN_PHAM')
          AND name = N'UX_SAN_PHAM_SLUG'
    )
        DROP INDEX UX_SAN_PHAM_SLUG ON dbo.SAN_PHAM;

    IF COL_LENGTH(N'dbo.SAN_PHAM', N'SLUG') IS NOT NULL
    BEGIN
        REVOKE SELECT (SLUG) ON dbo.SAN_PHAM FROM rl_OnlineStoreApi;
        REVOKE UPDATE (SLUG) ON dbo.SAN_PHAM FROM rl_QuanLy;
        REVOKE UPDATE (SLUG) ON dbo.SAN_PHAM FROM rl_NhanVienKho;
        ALTER TABLE dbo.SAN_PHAM DROP COLUMN SLUG;
    END;

    COMMIT TRANSACTION;
    PRINT N'Đã loại bỏ SLUG khỏi SAN_PHAM. URL hiện được sinh từ TENSP và MASP.';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
