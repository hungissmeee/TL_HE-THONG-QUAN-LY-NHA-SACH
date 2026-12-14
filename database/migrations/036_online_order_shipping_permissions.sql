/*
    Migration 036 - Allow warehouse and managers to manage online shipments.

    Shipment tables were introduced by migration 027. This migration grants only
    the write operations required by the online fulfilment API.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF OBJECT_ID(N'dbo.VAN_DON', N'U') IS NULL
   OR OBJECT_ID(N'dbo.LICH_SU_VAN_DON', N'U') IS NULL
    THROW 53600, N'Can chay migration 027 truoc migration 036.', 1;
GO

IF DATABASE_PRINCIPAL_ID(N'rl_QuanLy') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_NhanVienKho') IS NULL
    THROW 53601, N'Can chay migration 030 truoc migration 036.', 1;
GO

GRANT INSERT ON dbo.VAN_DON TO rl_QuanLy;
GRANT UPDATE (
    DON_VI_VAN_CHUYEN, MA_VAN_DON, URL_TRA_CUU,
    PHI_VAN_CHUYEN, TRANGTHAI, NGAY_GIAO_THANH_CONG
) ON dbo.VAN_DON TO rl_QuanLy;
GRANT INSERT ON dbo.LICH_SU_VAN_DON TO rl_QuanLy;

GRANT INSERT ON dbo.VAN_DON TO rl_NhanVienKho;
GRANT UPDATE (
    DON_VI_VAN_CHUYEN, MA_VAN_DON, URL_TRA_CUU,
    PHI_VAN_CHUYEN, TRANGTHAI, NGAY_GIAO_THANH_CONG
) ON dbo.VAN_DON TO rl_NhanVienKho;
GRANT INSERT ON dbo.LICH_SU_VAN_DON TO rl_NhanVienKho;
GO

PRINT N'Migration 036 da cap quyen tao va cap nhat van don cho Quan ly va Nhan vien kho.';
GO
