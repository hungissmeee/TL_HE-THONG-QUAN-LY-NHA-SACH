/*
    Read-only verification for BookHub Online database setup.
    Run in SSMS as a DBA after migrations 027-034 and setup_online_login.sql.
    This script does not create, alter, update or delete database objects/data.
*/
USE [CSDLQLNHASACH];
GO
SET NOCOUNT ON;

DECLARE @Checks TABLE (
    CheckName NVARCHAR(160) NOT NULL PRIMARY KEY,
    Passed BIT NOT NULL,
    Details NVARCHAR(400) NULL
);

INSERT INTO @Checks (CheckName, Passed, Details)
VALUES
(
    N'Database hien tai la CSDLQLNHASACH',
    CASE WHEN DB_NAME() = N'CSDLQLNHASACH' THEN 1 ELSE 0 END,
    CONCAT(N'DB_NAME() = ', DB_NAME())
),
(
    N'Ton tai database role rl_OnlineStoreApi',
    CASE WHEN DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NOT NULL THEN 1 ELSE 0 END,
    N'Role duoc tao boi migration 028.'
),
(
    N'Ton tai database user bookhub_online_api',
    CASE WHEN DATABASE_PRINCIPAL_ID(N'bookhub_online_api') IS NOT NULL THEN 1 ELSE 0 END,
    N'Database user phai duoc map voi SQL Login dich vu.'
),
(
    N'Ton tai SQL Login bookhub_online_api',
    CASE WHEN SUSER_ID(N'bookhub_online_api') IS NOT NULL THEN 1 ELSE 0 END,
    N'SQL Login can duoc tao boi DBA truoc khi khoi dong Shop.'
),
(
    N'User thuoc role rl_OnlineStoreApi',
    CASE WHEN EXISTS (
        SELECT 1
        FROM sys.database_role_members DRM
        WHERE DRM.role_principal_id = DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi')
          AND DRM.member_principal_id = DATABASE_PRINCIPAL_ID(N'bookhub_online_api')
    ) THEN 1 ELSE 0 END,
    N'Quyen storefront duoc cap thong qua role toi thieu.'
),
(
    N'User khong thuoc db_owner',
    CASE WHEN ISNULL(IS_ROLEMEMBER(N'db_owner', N'bookhub_online_api'), 0) = 0
         THEN 1 ELSE 0 END,
    N'Shop khong duoc dung quyen quan tri database.'
),
(
    N'User khong thuoc db_datareader',
    CASE WHEN ISNULL(IS_ROLEMEMBER(N'db_datareader', N'bookhub_online_api'), 0) = 0
         THEN 1 ELSE 0 END,
    N'Tranh quyen doc toan bo database.'
),
(
    N'User khong thuoc db_datawriter',
    CASE WHEN ISNULL(IS_ROLEMEMBER(N'db_datawriter', N'bookhub_online_api'), 0) = 0
         THEN 1 ELSE 0 END,
    N'Tranh quyen ghi toan bo database.'
),
(
    N'User khong thuoc db_ddladmin',
    CASE WHEN ISNULL(IS_ROLEMEMBER(N'db_ddladmin', N'bookhub_online_api'), 0) = 0
         THEN 1 ELSE 0 END,
    N'Shop khong duoc phep thay doi cau truc database.'
),
(
    N'Ton tai BOOKHUB_WEB_SESSION',
    CASE WHEN OBJECT_ID(N'dbo.BOOKHUB_WEB_SESSION', N'U') IS NOT NULL THEN 1 ELSE 0 END,
    N'Migration 034.'
),
(
    N'Ton tai BOOKHUB_STOREFRONT_SESSION',
    CASE WHEN OBJECT_ID(N'dbo.BOOKHUB_STOREFRONT_SESSION', N'U') IS NOT NULL THEN 1 ELSE 0 END,
    N'Migration 034.'
),
(
    N'Ton tai BOOKHUB_RATE_LIMIT',
    CASE WHEN OBJECT_ID(N'dbo.BOOKHUB_RATE_LIMIT', N'U') IS NOT NULL THEN 1 ELSE 0 END,
    N'Migration 034.'
),
(
    N'Co index het han session nhan vien',
    CASE WHEN EXISTS (
        SELECT 1 FROM sys.indexes
        WHERE object_id = OBJECT_ID(N'dbo.BOOKHUB_WEB_SESSION')
          AND name = N'IX_BOOKHUB_WEB_SESSION_EXPIRY'
    ) THEN 1 ELSE 0 END,
    N'Migration 034.'
),
(
    N'Co index het han session storefront',
    CASE WHEN EXISTS (
        SELECT 1 FROM sys.indexes
        WHERE object_id = OBJECT_ID(N'dbo.BOOKHUB_STOREFRONT_SESSION')
          AND name = N'IX_BOOKHUB_STOREFRONT_SESSION_EXPIRY'
    ) THEN 1 ELSE 0 END,
    N'Migration 034.'
),
(
    N'Co index cleanup rate limit',
    CASE WHEN EXISTS (
        SELECT 1 FROM sys.indexes
        WHERE object_id = OBJECT_ID(N'dbo.BOOKHUB_RATE_LIMIT')
          AND name = N'IX_BOOKHUB_RATE_LIMIT_UPDATED'
    ) THEN 1 ELSE 0 END,
    N'Migration 034.'
);

IF DATABASE_PRINCIPAL_ID(N'bookhub_online_api') IS NOT NULL
   AND OBJECT_ID(N'dbo.BOOKHUB_WEB_SESSION', N'U') IS NOT NULL
   AND OBJECT_ID(N'dbo.BOOKHUB_STOREFRONT_SESSION', N'U') IS NOT NULL
   AND OBJECT_ID(N'dbo.BOOKHUB_RATE_LIMIT', N'U') IS NOT NULL
BEGIN
    EXECUTE AS USER = N'bookhub_online_api';

    INSERT INTO @Checks (CheckName, Passed, Details)
    VALUES
    (
        N'API co SELECT tren BOOKHUB_WEB_SESSION',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_WEB_SESSION', N'OBJECT', N'SELECT'), 0)),
        N'Quyen doc session nhan vien.'
    ),
    (
        N'API co INSERT tren BOOKHUB_WEB_SESSION',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_WEB_SESSION', N'OBJECT', N'INSERT'), 0)),
        N'Quyen tao session nhan vien.'
    ),
    (
        N'API co UPDATE tren BOOKHUB_WEB_SESSION',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_WEB_SESSION', N'OBJECT', N'UPDATE'), 0)),
        N'Quyen cap nhat session nhan vien.'
    ),
    (
        N'API co DELETE tren BOOKHUB_WEB_SESSION',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_WEB_SESSION', N'OBJECT', N'DELETE'), 0)),
        N'Quyen thu hoi session nhan vien.'
    ),
    (
        N'API co SELECT tren BOOKHUB_STOREFRONT_SESSION',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_STOREFRONT_SESSION', N'OBJECT', N'SELECT'), 0)),
        N'Quyen doc session khach Shop.'
    ),
    (
        N'API co INSERT tren BOOKHUB_STOREFRONT_SESSION',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_STOREFRONT_SESSION', N'OBJECT', N'INSERT'), 0)),
        N'Quyen tao session khach Shop.'
    ),
    (
        N'API co UPDATE tren BOOKHUB_STOREFRONT_SESSION',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_STOREFRONT_SESSION', N'OBJECT', N'UPDATE'), 0)),
        N'Quyen cap nhat session khach Shop.'
    ),
    (
        N'API co DELETE tren BOOKHUB_STOREFRONT_SESSION',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_STOREFRONT_SESSION', N'OBJECT', N'DELETE'), 0)),
        N'Quyen thu hoi session khach Shop.'
    ),
    (
        N'API co SELECT tren BOOKHUB_RATE_LIMIT',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_RATE_LIMIT', N'OBJECT', N'SELECT'), 0)),
        N'Quyen doc bucket gioi han tan suat.'
    ),
    (
        N'API co INSERT tren BOOKHUB_RATE_LIMIT',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_RATE_LIMIT', N'OBJECT', N'INSERT'), 0)),
        N'Quyen tao bucket gioi han tan suat.'
    ),
    (
        N'API co UPDATE tren BOOKHUB_RATE_LIMIT',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_RATE_LIMIT', N'OBJECT', N'UPDATE'), 0)),
        N'Quyen cap nhat bucket gioi han tan suat.'
    ),
    (
        N'API co DELETE tren BOOKHUB_RATE_LIMIT',
        CONVERT(BIT, ISNULL(HAS_PERMS_BY_NAME(N'dbo.BOOKHUB_RATE_LIMIT', N'OBJECT', N'DELETE'), 0)),
        N'Quyen cleanup bucket gioi han tan suat.'
    ),
    (
        N'API khong co SELECT tren HOA_DON',
        CASE WHEN ISNULL(HAS_PERMS_BY_NAME(N'dbo.HOA_DON', N'OBJECT', N'SELECT'), 0) = 0
             THEN 1 ELSE 0 END,
        N'Tai khoan Shop khong doc duoc hoa don ban tai quay.'
    ),
    (
        N'API khong co SELECT tren cot GIANHAP',
        CASE WHEN ISNULL(HAS_PERMS_BY_NAME(N'dbo.SAN_PHAM', N'OBJECT', N'SELECT', N'GIANHAP', N'COLUMN'), 0) = 0
             THEN 1 ELSE 0 END,
        N'Tai khoan Shop khong doc duoc gia nhap noi bo.'
    );

    REVERT;
END
ELSE
BEGIN
    INSERT INTO @Checks (CheckName, Passed, Details)
    VALUES (
        N'Bo qua kiem tra quyen hieu luc',
        0,
        N'Thieu database user hoac mot trong cac bang migration 034.'
    );
END;

SELECT
    CheckName,
    CASE WHEN Passed = 1 THEN N'PASS' ELSE N'FAIL' END AS Result,
    Details
FROM @Checks
ORDER BY Passed ASC, CheckName;

SELECT
    SUM(CASE WHEN Passed = 1 THEN 1 ELSE 0 END) AS PassedChecks,
    SUM(CASE WHEN Passed = 0 THEN 1 ELSE 0 END) AS FailedChecks,
    COUNT(*) AS TotalChecks
FROM @Checks;
GO
