/*
    Migration 037 - Customer cancellation for eligible COD orders.

    A customer can cancel only their own COD order before warehouse preparation.
    VNPay orders, paid orders, prepared orders and orders with a shipment cannot
    be cancelled through this endpoint. The procedure owns the transaction and
    uses the shared stock-reservation application lock.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
    THROW 53700, N'Can chay migration 028 truoc migration 037.', 1;
GO
IF OBJECT_ID(N'dbo.DON_HANG_ONLINE', N'U') IS NULL
   OR OBJECT_ID(N'dbo.GIAO_DICH_THANH_TOAN', N'U') IS NULL
   OR OBJECT_ID(N'dbo.GIU_HANG_DON_HANG', N'U') IS NULL
   OR OBJECT_ID(N'dbo.LICH_SU_DON_HANG', N'U') IS NULL
   OR OBJECT_ID(N'dbo.VAN_DON', N'U') IS NULL
    THROW 53701, N'Can chay migration 027 truoc migration 037.', 1;
GO

CREATE OR ALTER PROCEDURE dbo.sp_HuyDonHangOnline_KhachHang
    @MADH VARCHAR(24),
    @MAKH VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @CurrentStatus VARCHAR(30);
    DECLARE @CurrentPaymentStatus VARCHAR(30);
    DECLARE @LockResult INT;

    BEGIN TRY
        BEGIN TRANSACTION;

        EXEC @LockResult = sys.sp_getapplock
            @Resource = N'BookHubOnline:StockReservation',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 10000;

        IF @LockResult < 0
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT CAST('BUSY' AS VARCHAR(24)) AS RESULT,
                   CAST(NULL AS VARCHAR(30)) AS PREVIOUS_STATUS;
            RETURN;
        END;

        SELECT
            @CurrentStatus = D.TRANGTHAI,
            @CurrentPaymentStatus = D.TRANGTHAI_THANH_TOAN
        FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
        WHERE D.MADH = @MADH
          AND D.MAKH = @MAKH;

        IF @CurrentStatus IS NULL
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT CAST('NOT_FOUND' AS VARCHAR(24)) AS RESULT,
                   CAST(NULL AS VARCHAR(30)) AS PREVIOUS_STATUS;
            RETURN;
        END;

        IF @CurrentStatus NOT IN ('CHO_XAC_NHAN', 'DA_XAC_NHAN')
           OR @CurrentPaymentStatus <> 'COD_CHO_THU'
           OR NOT EXISTS (
                SELECT 1
                FROM dbo.GIAO_DICH_THANH_TOAN GD WITH (UPDLOCK, HOLDLOCK)
                WHERE GD.MADH = @MADH
                  AND GD.PHUONG_THUC = 'COD'
                  AND GD.TRANGTHAI = 'CHO_THANH_TOAN'
           )
           OR EXISTS (
                SELECT 1
                FROM dbo.VAN_DON VD WITH (UPDLOCK, HOLDLOCK)
                WHERE VD.MADH = @MADH
           )
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT CAST('NOT_CANCELLABLE' AS VARCHAR(24)) AS RESULT,
                   @CurrentStatus AS PREVIOUS_STATUS;
            RETURN;
        END;

        UPDATE dbo.DON_HANG_ONLINE
        SET TRANGTHAI = 'DA_HUY',
            TRANGTHAI_THANH_TOAN = 'THAT_BAI',
            NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MADH = @MADH
          AND MAKH = @MAKH
          AND TRANGTHAI IN ('CHO_XAC_NHAN', 'DA_XAC_NHAN')
          AND TRANGTHAI_THANH_TOAN = 'COD_CHO_THU';

        IF @@ROWCOUNT <> 1
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT CAST('NOT_CANCELLABLE' AS VARCHAR(24)) AS RESULT,
                   @CurrentStatus AS PREVIOUS_STATUS;
            RETURN;
        END;

        UPDATE dbo.GIAO_DICH_THANH_TOAN
        SET TRANGTHAI = 'THAT_BAI',
            NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MADH = @MADH
          AND PHUONG_THUC = 'COD'
          AND TRANGTHAI = 'CHO_THANH_TOAN';

        UPDATE dbo.GIU_HANG_DON_HANG
        SET TRANGTHAI = 'DA_GIAI_PHONG',
            NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MADH = @MADH
          AND TRANGTHAI = 'DANG_GIU';

        INSERT INTO dbo.LICH_SU_DON_HANG
            (MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT,
             NGUOI_CAP_NHAT, GHICHU)
        VALUES
            (@MADH, @CurrentStatus, 'DA_HUY', 'KHACH_HANG',
             @MAKH, N'Khách hàng tự hủy đơn COD trước khi kho bắt đầu chuẩn bị.');

        COMMIT TRANSACTION;

        SELECT CAST('CANCELLED' AS VARCHAR(24)) AS RESULT,
               @CurrentStatus AS PREVIOUS_STATUS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

GRANT EXECUTE ON OBJECT::dbo.sp_HuyDonHangOnline_KhachHang
    TO rl_OnlineStoreApi;
GO

PRINT N'Migration 037 da them thu tuc khach hang tu huy don COD du dieu kien.';
GO
