/*
    BookHub Online - cho phép quản lý catalog cập nhật ISBN và quản lý ảnh mẫu.
    Chạy sau migration 037.
*/
IF DATABASE_PRINCIPAL_ID(N'rl_QuanLy') IS NULL
    THROW 53801, N'Khong tim thay role rl_QuanLy.', 1;
GO

GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.ANH_SAN_PHAM TO rl_QuanLy;
GRANT UPDATE ON dbo.SACH (ISBN) TO rl_QuanLy;
GO
