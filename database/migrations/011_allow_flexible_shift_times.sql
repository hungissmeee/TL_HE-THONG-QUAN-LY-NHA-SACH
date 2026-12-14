/*
    Cho phép Quản lý chọn giờ làm tùy ý và hỗ trợ ca qua đêm.
    Chạy sau 010_install_views_procedures_triggers.sql.
*/
IF EXISTS (
    SELECT 1
    FROM sys.check_constraints
    WHERE name = N'CK_CA_LAM_VIEC_KHUNG_GIO_HOP_LE'
      AND parent_object_id = OBJECT_ID(N'dbo.CA_LAM_VIEC')
)
BEGIN
    ALTER TABLE dbo.CA_LAM_VIEC
        DROP CONSTRAINT CK_CA_LAM_VIEC_KHUNG_GIO_HOP_LE;
END;
GO

IF NOT EXISTS (
    SELECT 1
    FROM sys.check_constraints
    WHERE name = N'CK_CA_LAM_VIEC_KHUNG_GIO_HOP_LE'
      AND parent_object_id = OBJECT_ID(N'dbo.CA_LAM_VIEC')
)
BEGIN
    ALTER TABLE dbo.CA_LAM_VIEC
        ADD CONSTRAINT CK_CA_LAM_VIEC_KHUNG_GIO_HOP_LE
        CHECK (TGMO <> TGDONG);
END;
GO

IF EXISTS (
    SELECT 1
    FROM sys.check_constraints
    WHERE name = N'CK_CA_LAM_VIEC_SOCA_DUONG'
      AND parent_object_id = OBJECT_ID(N'dbo.CA_LAM_VIEC')
)
BEGIN
    ALTER TABLE dbo.CA_LAM_VIEC
        DROP CONSTRAINT CK_CA_LAM_VIEC_SOCA_DUONG;
END;
GO

IF NOT EXISTS (
    SELECT 1
    FROM sys.check_constraints
    WHERE name = N'CK_CA_LAM_VIEC_SOCA_DUONG'
      AND parent_object_id = OBJECT_ID(N'dbo.CA_LAM_VIEC')
)
BEGIN
    ALTER TABLE dbo.CA_LAM_VIEC
        ADD CONSTRAINT CK_CA_LAM_VIEC_SOCA_DUONG
        CHECK (SOCA BETWEEN 1 AND 3);
END;
GO
