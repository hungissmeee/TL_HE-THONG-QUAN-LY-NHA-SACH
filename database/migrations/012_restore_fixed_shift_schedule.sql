/*
    Hoàn nguyên hệ thống ca về quy tắc cũ:
      - Giờ mở phải nhỏ hơn giờ đóng (không hỗ trợ ca qua đêm).
      - Số ca là số nguyên dương; không giới hạn ở 1, 2, 3 tại CHECK.
    Chạy sau 010. Migration này thay thế các ràng buộc được nới lỏng ở 011.

    Nếu còn ca qua đêm (TGMO >= TGDONG), migration dừng và rollback
    để không làm mất hoặc thay đổi dữ liệu ca hiện có.
*/
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    IF EXISTS (
        SELECT 1
        FROM dbo.CA_LAM_VIEC
        WHERE TGMO >= TGDONG
    )
        THROW 51201, N'Không thể khôi phục quy tắc ca cũ vì vẫn còn ca có giờ mở lớn hơn hoặc bằng giờ đóng. Hãy xử lý các ca này trước khi chạy lại migration.', 1;

    IF EXISTS (
        SELECT 1
        FROM sys.check_constraints
        WHERE name = N'CK_CA_LAM_VIEC_KHUNG_GIO_HOP_LE'
          AND parent_object_id = OBJECT_ID(N'dbo.CA_LAM_VIEC')
    )
        ALTER TABLE dbo.CA_LAM_VIEC
            DROP CONSTRAINT CK_CA_LAM_VIEC_KHUNG_GIO_HOP_LE;

    ALTER TABLE dbo.CA_LAM_VIEC
        ADD CONSTRAINT CK_CA_LAM_VIEC_KHUNG_GIO_HOP_LE
        CHECK (TGMO < TGDONG);

    IF EXISTS (
        SELECT 1
        FROM sys.check_constraints
        WHERE name = N'CK_CA_LAM_VIEC_SOCA_DUONG'
          AND parent_object_id = OBJECT_ID(N'dbo.CA_LAM_VIEC')
    )
        ALTER TABLE dbo.CA_LAM_VIEC
            DROP CONSTRAINT CK_CA_LAM_VIEC_SOCA_DUONG;

    ALTER TABLE dbo.CA_LAM_VIEC
        ADD CONSTRAINT CK_CA_LAM_VIEC_SOCA_DUONG
        CHECK (SOCA > 0);

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
