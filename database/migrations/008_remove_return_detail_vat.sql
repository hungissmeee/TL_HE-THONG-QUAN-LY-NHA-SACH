/*
    008_remove_return_detail_vat.sql

    CHI_TIET_DOI_TRA khong can luu VAT rieng.
    VAT tai thoi diem ban da duoc luu trong CHI_TIET_HOA_DON.VAT.
    Migration co the chay lap lai an toan.
*/
USE CSDLQLNHASACH;
GO

SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'dbo.CHI_TIET_DOI_TRA', N'U') IS NOT NULL
       AND COL_LENGTH(N'dbo.CHI_TIET_DOI_TRA', N'VAT') IS NOT NULL
    BEGIN
        DECLARE @constraint_name sysname;
        DECLARE @drop_sql nvarchar(max);

        -- Xoa check constraint phu thuoc cot VAT truoc khi xoa cot.
        WHILE 1 = 1
        BEGIN
            SET @constraint_name = NULL;

            SELECT TOP (1)
                @constraint_name = name
            FROM sys.check_constraints
            WHERE parent_object_id = OBJECT_ID(N'dbo.CHI_TIET_DOI_TRA')
              AND definition LIKE N'%VAT%';

            IF @constraint_name IS NULL
                BREAK;

            SET @drop_sql =
                N'ALTER TABLE dbo.CHI_TIET_DOI_TRA DROP CONSTRAINT '
                + QUOTENAME(@constraint_name) + N';';

            EXEC sys.sp_executesql @drop_sql;
        END;

        ALTER TABLE dbo.CHI_TIET_DOI_TRA DROP COLUMN VAT;
    END;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
