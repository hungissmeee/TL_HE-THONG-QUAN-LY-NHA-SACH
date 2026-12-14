/*
    Migration 035 - Expire unpaid VNPay orders without losing late IPN reconciliation.

    HET_HAN is a timeout state, not proof that the gateway did not collect money.
    A later successful IPN may move the payment to CHO_HOAN_TIEN.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF OBJECT_ID(N'dbo.DON_HANG_ONLINE', N'U') IS NULL
   OR OBJECT_ID(N'dbo.GIAO_DICH_THANH_TOAN', N'U') IS NULL
    THROW 53500, N'Can chay migrations BookHub Online truoc migration 035.', 1;
GO

BEGIN TRANSACTION;

IF EXISTS (
    SELECT 1 FROM sys.check_constraints
    WHERE parent_object_id = OBJECT_ID(N'dbo.DON_HANG_ONLINE')
      AND name = N'CK_DH_ONLINE_TT_THANH_TOAN'
)
    ALTER TABLE dbo.DON_HANG_ONLINE
        DROP CONSTRAINT CK_DH_ONLINE_TT_THANH_TOAN;

ALTER TABLE dbo.DON_HANG_ONLINE WITH CHECK
    ADD CONSTRAINT CK_DH_ONLINE_TT_THANH_TOAN CHECK (
        TRANGTHAI_THANH_TOAN IN (
            'CHUA_THANH_TOAN', 'CHO_THANH_TOAN', 'THANH_CONG',
            'THAT_BAI', 'HET_HAN', 'CHO_HOAN_TIEN', 'DA_HOAN_TIEN',
            'COD_CHO_THU', 'COD_DA_THU'
        )
    );

IF EXISTS (
    SELECT 1 FROM sys.check_constraints
    WHERE parent_object_id = OBJECT_ID(N'dbo.GIAO_DICH_THANH_TOAN')
      AND name = N'CK_GDTT_TRANGTHAI'
)
    ALTER TABLE dbo.GIAO_DICH_THANH_TOAN
        DROP CONSTRAINT CK_GDTT_TRANGTHAI;

ALTER TABLE dbo.GIAO_DICH_THANH_TOAN WITH CHECK
    ADD CONSTRAINT CK_GDTT_TRANGTHAI CHECK (
        TRANGTHAI IN (
            'CHO_THANH_TOAN', 'THANH_CONG', 'THAT_BAI',
            'HET_HAN', 'CHO_HOAN_TIEN', 'DA_HOAN_TIEN'
        )
    );

COMMIT TRANSACTION;
GO

PRINT N'Migration 035 da them trang thai het han cho don va giao dich VNPay.';
GO
