/*
    Migration 032 - Publish active products in the BookHub storefront.

    Migration 027 introduced HIEN_THI_ONLINE with DEFAULT (0), but the Admin
    product form has no publish toggle. This left existing and newly created
    products hidden from the Shop. This migration publishes all non-deleted
    products and makes new products visible by default.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF OBJECT_ID(N'dbo.SAN_PHAM', N'U') IS NULL
    THROW 53200, N'Khong tim thay dbo.SAN_PHAM.', 1;
GO
IF COL_LENGTH(N'dbo.SAN_PHAM', N'HIEN_THI_ONLINE') IS NULL
    THROW 53201, N'Can chay migration 027 truoc migration 032.', 1;
GO

DECLARE @DefaultConstraint SYSNAME;
SELECT @DefaultConstraint = DC.name
FROM sys.default_constraints DC
INNER JOIN sys.columns C
    ON C.object_id = DC.parent_object_id
   AND C.column_id = DC.parent_column_id
WHERE DC.parent_object_id = OBJECT_ID(N'dbo.SAN_PHAM')
  AND C.name = N'HIEN_THI_ONLINE';

IF @DefaultConstraint IS NOT NULL
BEGIN
    DECLARE @DropDefault NVARCHAR(4000) =
        N'ALTER TABLE dbo.SAN_PHAM DROP CONSTRAINT ' + QUOTENAME(@DefaultConstraint) + N';';
    EXEC sys.sp_executesql @DropDefault;
END;
GO

ALTER TABLE dbo.SAN_PHAM
    ADD CONSTRAINT DF_SAN_PHAM_HIEN_THI_ONLINE
    DEFAULT (1) FOR HIEN_THI_ONLINE;
GO

UPDATE dbo.SAN_PHAM
SET HIEN_THI_ONLINE = 1
WHERE ISNULL(IS_DELETED, 0) = 0
  AND ISNULL(HIEN_THI_ONLINE, 0) = 0;
GO

PRINT N'Migration 032 da cong bo san pham chua xoa len BookHub Online.';
GO
