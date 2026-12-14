/*
    Migration 031 - Restrict storefront inserts through explicit updatable views.

    SQL Server supports column lists for SELECT/UPDATE/REFERENCES, but INSERT
    is an object-level permission. Use single-table updatable views to preserve
    the intended insert-column allow-list without exposing base-table INSERT.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO
IF OBJECT_ID(N'dbo.KHACH_HANG', N'U') IS NULL
   OR OBJECT_ID(N'dbo.DON_HANG_ONLINE', N'U') IS NULL
    THROW 53100, N'Can chay migrations 027 va 028 truoc migration 031.', 1;
GO
IF DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
    THROW 53101, N'Khong tim thay role rl_OnlineStoreApi. Can chay migration 028 truoc.', 1;
GO

CREATE OR ALTER VIEW dbo.VW_ONLINE_KHACH_HANG_TAO
AS
    SELECT MAKH, HOTEN, EMAIL, SDT, TRANGTHAI, MATKHAU_HASH
    FROM dbo.KHACH_HANG;
GO
CREATE OR ALTER VIEW dbo.VW_ONLINE_DON_HANG_TAO
AS
    SELECT
        MADH, MAKH, MAKM, TRANGTHAI, TRANGTHAI_THANH_TOAN,
        TEN_NGUOI_NHAN, SDT_NGUOI_NHAN, EMAIL_NGUOI_NHAN,
        TINH_THANH, QUAN_HUYEN, PHUONG_XA, DIA_CHI_GIAO_HANG,
        GHICHU, TIEN_HANG, TIEN_GIAM, PHI_VAN_CHUYEN, TONG_THANH_TOAN,
        IDEMPOTENCY_KEY, SESSION_KEY, REQUEST_FINGERPRINT, NGAYCAPNHAT
    FROM dbo.DON_HANG_ONLINE;
GO

REVOKE INSERT ON OBJECT::dbo.KHACH_HANG FROM rl_OnlineStoreApi;
REVOKE INSERT ON OBJECT::dbo.DON_HANG_ONLINE FROM rl_OnlineStoreApi;
GRANT INSERT ON OBJECT::dbo.VW_ONLINE_KHACH_HANG_TAO TO rl_OnlineStoreApi;
GRANT INSERT ON OBJECT::dbo.VW_ONLINE_DON_HANG_TAO TO rl_OnlineStoreApi;
GO

PRINT N'Migration 031 da gioi han INSERT storefront qua cac view duoc phep.';
GO
