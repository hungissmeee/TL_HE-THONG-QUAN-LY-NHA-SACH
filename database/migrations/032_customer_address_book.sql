/*
    Migration 032 - Customer address book permissions and single default address.
    Run after migrations 027-031 on CSDLQLNHASACH.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF OBJECT_ID(N'dbo.DIA_CHI_KHACH_HANG', N'U') IS NULL
    THROW 53200, N'Can chay migration 027 truoc migration 032.', 1;
GO
IF DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
    THROW 53201, N'Can chay migration 028 truoc migration 032.', 1;
GO

/* Repair legacy duplicates deterministically before enforcing one default per customer. */
;WITH RankedDefaults AS (
    SELECT MADC,
           ROW_NUMBER() OVER (
               PARTITION BY MAKH
               ORDER BY CASE WHEN MACDINH = 1 THEN 0 ELSE 1 END, NGAYTAO DESC, MADC DESC
           ) AS RN
    FROM dbo.DIA_CHI_KHACH_HANG
)
UPDATE A
SET MACDINH = 0
FROM dbo.DIA_CHI_KHACH_HANG A
INNER JOIN RankedDefaults R ON R.MADC = A.MADC
WHERE R.RN > 1 AND A.MACDINH = 1;
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'dbo.DIA_CHI_KHACH_HANG')
      AND name = N'UX_DIA_CHI_KHACH_HANG_MA_KH_DEFAULT'
)
    CREATE UNIQUE INDEX UX_DIA_CHI_KHACH_HANG_MA_KH_DEFAULT
        ON dbo.DIA_CHI_KHACH_HANG(MAKH)
        WHERE MACDINH = 1;
GO

GRANT SELECT, INSERT, UPDATE, DELETE
    ON OBJECT::dbo.DIA_CHI_KHACH_HANG TO rl_OnlineStoreApi;
GRANT SELECT ON OBJECT::dbo.VAN_DON TO rl_OnlineStoreApi;
GRANT SELECT ON OBJECT::dbo.LICH_SU_VAN_DON TO rl_OnlineStoreApi;
GO

PRINT N'Migration 032 da cap quyen so dia chi va tra cuu van don cho storefront.';
GO