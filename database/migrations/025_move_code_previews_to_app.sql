/*
    Migration 025 - Move preview-code queries to application repositories.

    These procedures only displayed a tentative code. Actual code allocation
    remains inside the write procedures and their transaction/locking logic.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

BEGIN TRY
    BEGIN TRANSACTION;

    DROP PROCEDURE IF EXISTS dbo.sp_DuKienMaKhuyenMai;
    DROP PROCEDURE IF EXISTS dbo.sp_DuKienMaNhaCungCap;
    DROP PROCEDURE IF EXISTS dbo.sp_DuKienMaSanPham;
    DROP PROCEDURE IF EXISTS dbo.sp_DuKienMaDanhMuc;

    COMMIT TRANSACTION;
    PRINT N'Migration 025 completed: preview-code procedures removed.';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
