/*
  BookHub Online - tao SQL Login dich vu cho storefront.
  Chay bang tai khoan DBA sau khi migrations 027-031 da hoan tat.
  Thay chuoi CHANGE_THIS_TO_A_LONG_RANDOM_PASSWORD truoc khi chay.
  Dung cung gia tri password trong BOOKSTORE_ONLINE_SQL_PASSWORD o file .env.
*/
USE master;
GO
IF SUSER_ID(N'bookhub_online_api') IS NULL
BEGIN
    CREATE LOGIN [bookhub_online_api]
    WITH PASSWORD = N'CHANGE_THIS_TO_A_LONG_RANDOM_PASSWORD',
         CHECK_POLICY = ON,
         CHECK_EXPIRATION = OFF,
         DEFAULT_DATABASE = [CSDLQLNHASACH];
END;
GO
USE CSDLQLNHASACH;
GO
IF DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
    THROW 53201, N'Chua co rl_OnlineStoreApi. Hay chay migrations 027-031 truoc.', 1;
GO
IF USER_ID(N'bookhub_online_api') IS NULL
    CREATE USER [bookhub_online_api] FOR LOGIN [bookhub_online_api];
GO
IF NOT EXISTS (
    SELECT 1 FROM sys.database_role_members
    WHERE role_principal_id = DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi')
      AND member_principal_id = USER_ID(N'bookhub_online_api')
)
    ALTER ROLE [rl_OnlineStoreApi] ADD MEMBER [bookhub_online_api];
GO
SELECT
    SUSER_SNAME() AS DBA_LOGIN,
    USER_NAME() AS DATABASE_USER,
    IS_ROLEMEMBER(N'rl_OnlineStoreApi') AS IS_ONLINE_ROLE_MEMBER;
GO
