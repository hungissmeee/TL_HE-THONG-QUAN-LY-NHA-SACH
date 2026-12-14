USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
GO

/*
    BookHub Online - quyền cập nhật thông tin xuất bản trên storefront
    và quản lý ảnh trong các màn hình sản phẩm, nhập hàng, bán hàng.
*/
IF DATABASE_PRINCIPAL_ID(N'rl_QuanLy') IS NULL
    THROW 53901, N'Khong tim thay role rl_QuanLy.', 1;
IF DATABASE_PRINCIPAL_ID(N'rl_NhanVienKho') IS NULL
    THROW 53902, N'Khong tim thay role rl_NhanVienKho.', 1;
IF DATABASE_PRINCIPAL_ID(N'rl_ThuNgan') IS NULL
    THROW 53903, N'Khong tim thay role rl_ThuNgan.', 1;
GO

GRANT UPDATE (MO_TA_NGAN, MO_TA_CHI_TIET, SLUG, HIEN_THI_ONLINE, NGAY_CAP_NHAT_WEB)
    ON dbo.SAN_PHAM TO rl_QuanLy;
GRANT UPDATE (MO_TA_NGAN, MO_TA_CHI_TIET, SLUG, HIEN_THI_ONLINE, NGAY_CAP_NHAT_WEB)
    ON dbo.SAN_PHAM TO rl_NhanVienKho;

GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.ANH_SAN_PHAM TO rl_NhanVienKho;
GRANT SELECT ON dbo.ANH_SAN_PHAM TO rl_ThuNgan;
GO
