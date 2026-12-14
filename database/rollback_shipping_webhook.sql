/*
    Rollback helper - remove the optional third-party shipping webhook.
    Run only if the old migration 038_signed_shipping_webhooks.sql was applied.
    Internal shipment data and staff-managed delivery endpoints are preserved.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO
IF OBJECT_ID(N'dbo.sp_BookHub_ApDungWebhookVanDon', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_BookHub_ApDungWebhookVanDon;
GO
IF OBJECT_ID(N'dbo.BOOKHUB_SHIPPING_WEBHOOK_EVENT', N'U') IS NOT NULL
    DROP TABLE dbo.BOOKHUB_SHIPPING_WEBHOOK_EVENT;
GO
PRINT N'Third-party shipping webhook removed; internal delivery remains available.';
GO
