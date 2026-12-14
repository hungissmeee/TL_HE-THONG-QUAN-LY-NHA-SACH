/*
    Migration 033 - Storefront customer address and order-read permissions.

    The Shop UI already uses customer address CRUD, order history and guest
    order lookup. Keep all data access scoped by MAKH or order code + receiver
    phone in the API; the service SQL Login receives only the required DML.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
    THROW 53300, N'Can chay migrations 027 va 028 truoc migration 033.', 1;
GO
IF OBJECT_ID(N'dbo.DIA_CHI_KHACH_HANG', N'U') IS NULL
   OR OBJECT_ID(N'dbo.VAN_DON', N'U') IS NULL
   OR OBJECT_ID(N'dbo.LICH_SU_VAN_DON', N'U') IS NULL
    THROW 53301, N'Can chay migration 027 truoc migration 033.', 1;
GO

GRANT SELECT, INSERT, UPDATE, DELETE
    ON dbo.DIA_CHI_KHACH_HANG TO rl_OnlineStoreApi;
GRANT SELECT ON dbo.VAN_DON TO rl_OnlineStoreApi;
GRANT SELECT ON dbo.LICH_SU_VAN_DON TO rl_OnlineStoreApi;
GO

PRINT N'Migration 033 da cap quyen dia chi khach hang va doc lich su van don cho storefront.';
GO
