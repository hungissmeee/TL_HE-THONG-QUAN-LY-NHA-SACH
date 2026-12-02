/*
    Khôi phục lịch làm việc cố định gồm đúng 3 ca:
      - Ca 1: 07:00 - 12:00.
      - Ca 2: 12:00 - 17:00.
      - Ca 3: 17:00 - 22:00.
    Chạy sau migration 011_allow_flexible_shift_times.sql.

    Migration không tự sửa dữ liệu ca không đúng lịch. Nếu còn bản ghi
    có số ca/khung giờ khác quy định, migration dừng và rollback để tránh
    thay đổi lịch sử một cách âm thầm. Cần xử lý dữ liệu trước khi chạy lại.
*/
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    IF EXISTS (
        SELECT 1
        FROM dbo.CA_LAM_VIEC
        WHERE TGMO >= TGDONG
    )
        THROW 51201, N'Không thể khôi phục lịch ca cố định vì vẫn còn ca có giờ mở lớn hơn hoặc bằng giờ đóng. Hãy xử lý các ca này trước khi chạy lại migration.', 1;

    IF EXISTS (
        SELECT 1
        FROM dbo.CA_LAM_VIEC
        WHERE NOT (
            (SOCA = 1 AND TGMO = CAST('07:00:00' AS TIME(7)) AND TGDONG = CAST('12:00:00' AS TIME(7)))
            OR (SOCA = 2 AND TGMO = CAST('12:00:00' AS TIME(7)) AND TGDONG = CAST('17:00:00' AS TIME(7)))
            OR (SOCA = 3 AND TGMO = CAST('17:00:00' AS TIME(7)) AND TGDONG = CAST('22:00:00' AS TIME(7)))
        )
    )
        THROW 51202, N'Không thể khôi phục lịch ca cố định vì dữ liệu hiện có chứa ca không thuộc các khung giờ 1 (07:00-12:00), 2 (12:00-17:00), 3 (17:00-22:00). Hãy xử lý dữ liệu trước khi chạy lại migration.', 1;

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

    IF EXISTS (
        SELECT 1
        FROM sys.check_constraints
        WHERE name = N'CK_CA_LAM_VIEC_CA_CO_DINH'
          AND parent_object_id = OBJECT_ID(N'dbo.CA_LAM_VIEC')
    )
        ALTER TABLE dbo.CA_LAM_VIEC
            DROP CONSTRAINT CK_CA_LAM_VIEC_CA_CO_DINH;

    ALTER TABLE dbo.CA_LAM_VIEC
        ADD CONSTRAINT CK_CA_LAM_VIEC_CA_CO_DINH
        CHECK (
            (SOCA = 1 AND TGMO = CAST('07:00:00' AS TIME(7)) AND TGDONG = CAST('12:00:00' AS TIME(7)))
            OR (SOCA = 2 AND TGMO = CAST('12:00:00' AS TIME(7)) AND TGDONG = CAST('17:00:00' AS TIME(7)))
            OR (SOCA = 3 AND TGMO = CAST('17:00:00' AS TIME(7)) AND TGDONG = CAST('22:00:00' AS TIME(7)))
        );

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
