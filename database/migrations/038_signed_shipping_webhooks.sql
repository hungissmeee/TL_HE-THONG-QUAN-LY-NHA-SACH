/*
    Migration 038 - Signed and idempotent shipping status webhooks.

    The service SQL Login receives EXECUTE on one owner-executed procedure only.
    It does not receive direct UPDATE permission on orders or shipments.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF DATABASE_PRINCIPAL_ID(N'rl_OnlineStoreApi') IS NULL
    THROW 53800, N'Can chay migration 028 truoc migration 038.', 1;
GO
IF OBJECT_ID(N'dbo.VAN_DON', N'U') IS NULL
   OR OBJECT_ID(N'dbo.LICH_SU_VAN_DON', N'U') IS NULL
   OR OBJECT_ID(N'dbo.DON_HANG_ONLINE', N'U') IS NULL
   OR OBJECT_ID(N'dbo.LICH_SU_DON_HANG', N'U') IS NULL
    THROW 53801, N'Can chay migration 027 truoc migration 038.', 1;
GO

IF OBJECT_ID(N'dbo.BOOKHUB_SHIPPING_WEBHOOK_EVENT', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.BOOKHUB_SHIPPING_WEBHOOK_EVENT (
        PROVIDER_CODE VARCHAR(40) NOT NULL,
        EVENT_ID VARCHAR(128) NOT NULL,
        MAVD BIGINT NOT NULL,
        TRANGTHAI VARCHAR(30) NOT NULL,
        PAYLOAD_SHA256 CHAR(64) NOT NULL,
        RECEIVED_AT DATETIME2(3) NOT NULL
            CONSTRAINT DF_BOOKHUB_SHIPPING_WEBHOOK_RECEIVED DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT PK_BOOKHUB_SHIPPING_WEBHOOK_EVENT
            PRIMARY KEY (PROVIDER_CODE, EVENT_ID),
        CONSTRAINT FK_BOOKHUB_SHIPPING_WEBHOOK_VAN_DON
            FOREIGN KEY (MAVD) REFERENCES dbo.VAN_DON(MAVD),
        CONSTRAINT CK_BOOKHUB_SHIPPING_WEBHOOK_STATUS CHECK (
            TRANGTHAI IN (
                'DA_LAY_HANG', 'DANG_LUU_KHO', 'DANG_GIAO',
                'GIAO_THANH_CONG', 'GIAO_THAT_BAI', 'DA_HOAN_VE'
            )
        )
    );
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_BookHub_ApDungWebhookVanDon
    @ProviderCode VARCHAR(40),
    @CarrierName NVARCHAR(100),
    @EventId VARCHAR(128),
    @TrackingCode VARCHAR(100),
    @Status VARCHAR(30),
    @Description NVARCHAR(500) = NULL,
    @Location NVARCHAR(255) = NULL,
    @PayloadSha256 CHAR(64) = NULL
WITH EXECUTE AS OWNER
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @ShipmentId BIGINT;
    DECLARE @OrderCode VARCHAR(24);
    DECLARE @PreviousStatus VARCHAR(30);
    DECLARE @PreviousOrderStatus VARCHAR(30);
    DECLARE @Outcome VARCHAR(30);
    DECLARE @ExistingPayloadHash CHAR(64);

    IF @ProviderCode IS NULL OR @ProviderCode = ''
       OR @CarrierName IS NULL OR @CarrierName = ''
       OR @EventId IS NULL OR @EventId = ''
       OR @TrackingCode IS NULL OR @TrackingCode = ''
       OR @PayloadSha256 IS NULL
    BEGIN
        THROW 53802, N'Thong tin webhook van don khong day du.', 1;
    END;

    IF @Status IS NULL OR @Status NOT IN (
        'DA_LAY_HANG', 'DANG_LUU_KHO', 'DANG_GIAO',
        'GIAO_THANH_CONG', 'GIAO_THAT_BAI', 'DA_HOAN_VE'
    )
    BEGIN
        THROW 53803, N'Trang thai webhook van don khong hop le.', 1;
    END;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF EXISTS (
            SELECT 1
            FROM dbo.BOOKHUB_SHIPPING_WEBHOOK_EVENT WITH (UPDLOCK, HOLDLOCK)
            WHERE PROVIDER_CODE = @ProviderCode
              AND EVENT_ID = @EventId
        )
        BEGIN
            SELECT
                @ShipmentId = E.MAVD,
                @OrderCode = V.MADH,
                @PreviousStatus = V.TRANGTHAI,
                @PreviousOrderStatus = D.TRANGTHAI,
                @ExistingPayloadHash = E.PAYLOAD_SHA256
            FROM dbo.BOOKHUB_SHIPPING_WEBHOOK_EVENT E
            INNER JOIN dbo.VAN_DON V ON V.MAVD = E.MAVD
            INNER JOIN dbo.DON_HANG_ONLINE D ON D.MADH = V.MADH
            WHERE E.PROVIDER_CODE = @ProviderCode
              AND E.EVENT_ID = @EventId;

            COMMIT TRANSACTION;
            SELECT
                CAST(CASE WHEN @ExistingPayloadHash = @PayloadSha256
                    THEN 'DUPLICATE' ELSE 'EVENT_ID_CONFLICT' END AS VARCHAR(30)) AS RESULT,
                @OrderCode AS ORDER_CODE,
                @ShipmentId AS SHIPMENT_ID,
                @PreviousStatus AS PREVIOUS_STATUS,
                @PreviousStatus AS CURRENT_STATUS,
                @PreviousOrderStatus AS ORDER_STATUS;
            RETURN;
        END;

        SELECT
            @ShipmentId = V.MAVD,
            @OrderCode = V.MADH,
            @PreviousStatus = V.TRANGTHAI,
            @PreviousOrderStatus = D.TRANGTHAI
        FROM dbo.VAN_DON V WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
            ON D.MADH = V.MADH
        WHERE V.DON_VI_VAN_CHUYEN = @CarrierName
          AND V.MA_VAN_DON = @TrackingCode;

        IF @ShipmentId IS NULL
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT
                CAST('NOT_FOUND' AS VARCHAR(30)) AS RESULT,
                CAST(NULL AS VARCHAR(24)) AS ORDER_CODE,
                CAST(NULL AS BIGINT) AS SHIPMENT_ID,
                CAST(NULL AS VARCHAR(30)) AS PREVIOUS_STATUS,
                CAST(NULL AS VARCHAR(30)) AS CURRENT_STATUS,
                CAST(NULL AS VARCHAR(30)) AS ORDER_STATUS;
            RETURN;
        END;

        IF @PreviousOrderStatus IN ('DA_HUY', 'YEU_CAU_HOAN_TRA')
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT
                CAST('ORDER_STATE_CONFLICT' AS VARCHAR(30)) AS RESULT,
                @OrderCode AS ORDER_CODE,
                @ShipmentId AS SHIPMENT_ID,
                @PreviousStatus AS PREVIOUS_STATUS,
                @PreviousStatus AS CURRENT_STATUS,
                @PreviousOrderStatus AS ORDER_STATUS;
            RETURN;
        END;

        IF @Status <> @PreviousStatus
           AND NOT (
                (@PreviousStatus = 'CHO_LAY_HANG' AND @Status IN ('DA_LAY_HANG', 'GIAO_THAT_BAI'))
             OR (@PreviousStatus = 'DA_LAY_HANG' AND @Status IN ('DANG_LUU_KHO', 'DANG_GIAO', 'GIAO_THAT_BAI'))
             OR (@PreviousStatus = 'DANG_LUU_KHO' AND @Status IN ('DANG_GIAO', 'GIAO_THAT_BAI'))
             OR (@PreviousStatus = 'DANG_GIAO' AND @Status IN ('GIAO_THANH_CONG', 'GIAO_THAT_BAI'))
             OR (@PreviousStatus = 'GIAO_THAT_BAI' AND @Status IN ('DANG_GIAO', 'DA_HOAN_VE'))
           )
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT
                CAST('INVALID_TRANSITION' AS VARCHAR(30)) AS RESULT,
                @OrderCode AS ORDER_CODE,
                @ShipmentId AS SHIPMENT_ID,
                @PreviousStatus AS PREVIOUS_STATUS,
                @PreviousStatus AS CURRENT_STATUS,
                @PreviousOrderStatus AS ORDER_STATUS;
            RETURN;
        END;

        IF @Status = 'GIAO_THANH_CONG'
           AND @PreviousOrderStatus NOT IN ('DANG_GIAO', 'DA_GIAO', 'DA_HOAN_TAT')
        BEGIN
            ROLLBACK TRANSACTION;
            SELECT
                CAST('ORDER_STATE_CONFLICT' AS VARCHAR(30)) AS RESULT,
                @OrderCode AS ORDER_CODE,
                @ShipmentId AS SHIPMENT_ID,
                @PreviousStatus AS PREVIOUS_STATUS,
                @PreviousStatus AS CURRENT_STATUS,
                @PreviousOrderStatus AS ORDER_STATUS;
            RETURN;
        END;

        INSERT INTO dbo.BOOKHUB_SHIPPING_WEBHOOK_EVENT (
            PROVIDER_CODE, EVENT_ID, MAVD, TRANGTHAI, PAYLOAD_SHA256
        )
        VALUES (
            @ProviderCode, @EventId, @ShipmentId, @Status, @PayloadSha256
        );

        UPDATE dbo.VAN_DON
        SET TRANGTHAI = @Status,
            NGAY_GIAO_THANH_CONG = CASE
                WHEN @Status = 'GIAO_THANH_CONG'
                    THEN COALESCE(NGAY_GIAO_THANH_CONG, SYSUTCDATETIME())
                ELSE NGAY_GIAO_THANH_CONG
            END
        WHERE MAVD = @ShipmentId
          AND MADH = @OrderCode;

        INSERT INTO dbo.LICH_SU_VAN_DON (
            MAVD, TRANGTHAI, MO_TA, DIEM_CAP_NHAT
        )
        VALUES (
            @ShipmentId, @Status, @Description, @Location
        );

        IF @Status = 'GIAO_THANH_CONG'
           AND @PreviousOrderStatus = 'DANG_GIAO'
        BEGIN
            UPDATE dbo.DON_HANG_ONLINE
            SET TRANGTHAI = 'DA_GIAO',
                NGAYCAPNHAT = SYSUTCDATETIME()
            WHERE MADH = @OrderCode
              AND TRANGTHAI = 'DANG_GIAO';

            IF @@ROWCOUNT <> 1
                THROW 53804, N'Trang thai don hang da thay doi trong luc xu ly webhook.', 1;

            INSERT INTO dbo.LICH_SU_DON_HANG (
                MADH, TRANGTHAI_CU, TRANGTHAI_MOI,
                NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU
            )
            VALUES (
                @OrderCode, 'DANG_GIAO', 'DA_GIAO',
                'HE_THONG', @ProviderCode,
                N'Don vi van chuyen xac nhan giao hang thanh cong.'
            );
        END;

        SET @Outcome = CASE
            WHEN @Status = @PreviousStatus THEN 'NO_CHANGE'
            ELSE 'UPDATED'
        END;

        COMMIT TRANSACTION;

        SELECT
            @Outcome AS RESULT,
            @OrderCode AS ORDER_CODE,
            @ShipmentId AS SHIPMENT_ID,
            @PreviousStatus AS PREVIOUS_STATUS,
            @Status AS CURRENT_STATUS,
            CASE
                WHEN @Status = 'GIAO_THANH_CONG' AND @PreviousOrderStatus = 'DANG_GIAO'
                    THEN 'DA_GIAO'
                ELSE @PreviousOrderStatus
            END AS ORDER_STATUS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO

GRANT EXECUTE ON OBJECT::dbo.sp_BookHub_ApDungWebhookVanDon
    TO rl_OnlineStoreApi;
GO

PRINT N'Migration 038 da them webhook van don co chu ky va chong xu ly lap.';
GO
