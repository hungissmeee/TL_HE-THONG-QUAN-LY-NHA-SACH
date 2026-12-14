/*
    Migration 030 - Grant employee roles access to online order fulfilment.

    Admin (db_owner) already has full access.
    rl_QuanLy can manage/confirm/cancel orders and COD collection.
    rl_NhanVienKho can inspect orders, prepare and dispatch them.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF OBJECT_ID(N'dbo.DON_HANG_ONLINE', N'U') IS NULL
    THROW 53000, N'Can chay migration 027 truoc migration 030.', 1;
GO

IF DATABASE_PRINCIPAL_ID(N'rl_QuanLy') IS NULL
    CREATE ROLE rl_QuanLy AUTHORIZATION dbo;
GO
IF DATABASE_PRINCIPAL_ID(N'rl_NhanVienKho') IS NULL
    CREATE ROLE rl_NhanVienKho AUTHORIZATION dbo;
GO

/* Both roles need read access to order, items, payment status and audit history. */
GRANT SELECT ON dbo.DON_HANG_ONLINE TO rl_QuanLy;
GRANT SELECT ON dbo.CHI_TIET_DON_HANG_ONLINE TO rl_QuanLy;
GRANT SELECT ON dbo.GIU_HANG_DON_HANG TO rl_QuanLy;
GRANT SELECT ON dbo.GIAO_DICH_THANH_TOAN TO rl_QuanLy;
GRANT SELECT ON dbo.LICH_SU_DON_HANG TO rl_QuanLy;
GRANT SELECT ON dbo.VAN_DON TO rl_QuanLy;
GRANT SELECT ON dbo.LICH_SU_VAN_DON TO rl_QuanLy;

GRANT SELECT ON dbo.DON_HANG_ONLINE TO rl_NhanVienKho;
GRANT SELECT ON dbo.CHI_TIET_DON_HANG_ONLINE TO rl_NhanVienKho;
GRANT SELECT ON dbo.GIU_HANG_DON_HANG TO rl_NhanVienKho;
GRANT SELECT ON dbo.GIAO_DICH_THANH_TOAN TO rl_NhanVienKho;
GRANT SELECT ON dbo.LICH_SU_DON_HANG TO rl_NhanVienKho;
GRANT SELECT ON dbo.VAN_DON TO rl_NhanVienKho;
GRANT SELECT ON dbo.LICH_SU_VAN_DON TO rl_NhanVienKho;
GO

/* Managers own order status, employee assignment and COD collection. */
GRANT UPDATE (TRANGTHAI, TRANGTHAI_THANH_TOAN, MANV_XULY, NGAYCAPNHAT)
    ON dbo.DON_HANG_ONLINE TO rl_QuanLy;
GRANT UPDATE (TRANGTHAI, NGAYCAPNHAT)
    ON dbo.GIU_HANG_DON_HANG TO rl_QuanLy;
GRANT UPDATE (TRANGTHAI, NGAYCAPNHAT)
    ON dbo.GIAO_DICH_THANH_TOAN TO rl_QuanLy;
GRANT INSERT ON dbo.LICH_SU_DON_HANG TO rl_QuanLy;
/* Manager can also dispatch an order; stock deduction is transaction-locked. */
GRANT UPDATE (SLTON) ON dbo.SAN_PHAM TO rl_QuanLy;

/* Warehouse may prepare/dispatch orders and deduct stock atomically. */
GRANT UPDATE (TRANGTHAI, MANV_XULY, NGAYCAPNHAT)
    ON dbo.DON_HANG_ONLINE TO rl_NhanVienKho;
GRANT UPDATE (TRANGTHAI, NGAYCAPNHAT)
    ON dbo.GIU_HANG_DON_HANG TO rl_NhanVienKho;
GRANT UPDATE (SLTON) ON dbo.SAN_PHAM TO rl_NhanVienKho;
GRANT INSERT ON dbo.LICH_SU_DON_HANG TO rl_NhanVienKho;
GO

PRINT N'Migration 030 da cap quyen quan ly va nhan vien kho xu ly don online.';
GO
