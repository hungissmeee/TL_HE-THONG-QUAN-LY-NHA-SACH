/*
    Migration 029 - Consolidate customer identity into dbo.KHACH_HANG.

    Sau migration nay:
      - Tai khoan nhan vien van la SQL Login, xu ly boi he thong admin hien tai.
      - Tai khoan khach hang nam cung ho so KHACH_HANG.
      - TAI_KHOAN_KHACH_HANG duoc migrate du lieu va drop.
      - Khach vang lai co the co EMAIL nhung MATKHAU_HASH NULL.
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF OBJECT_ID(N'dbo.KHACH_HANG', N'U') IS NULL
    THROW 52900, N'Khong tim thay dbo.KHACH_HANG. Can chay migration 027 truoc.', 1;
GO

IF COL_LENGTH(N'dbo.KHACH_HANG', N'MATKHAU_HASH') IS NULL
    ALTER TABLE dbo.KHACH_HANG ADD MATKHAU_HASH VARCHAR(255) NULL;
GO
IF COL_LENGTH(N'dbo.KHACH_HANG', N'EMAIL_DA_XAC_THUC') IS NULL
BEGIN
    ALTER TABLE dbo.KHACH_HANG
        ADD EMAIL_DA_XAC_THUC BIT NOT NULL
            CONSTRAINT DF_KHACH_HANG_EMAIL_XAC_THUC DEFAULT (0) WITH VALUES;
END;
GO
IF COL_LENGTH(N'dbo.KHACH_HANG', N'LAN_DANG_NHAP_CUOI') IS NULL
    ALTER TABLE dbo.KHACH_HANG ADD LAN_DANG_NHAP_CUOI DATETIME2(3) NULL;
GO

IF OBJECT_ID(N'dbo.TAI_KHOAN_KHACH_HANG', N'U') IS NOT NULL
BEGIN
    /*
       Fail closed before changing or dropping legacy credentials:
       - every account must have a matching customer profile;
       - login email and password hash must be present;
       - normalized login email must be unique and not collide with another account;
       - existing profile email/hash conflicts require manual reconciliation;
       - unknown legacy statuses must never be mapped back to active.
    */
    IF EXISTS (
        SELECT 1
        FROM dbo.TAI_KHOAN_KHACH_HANG TK
        LEFT JOIN dbo.KHACH_HANG KH ON KH.MAKH = TK.MAKH
        WHERE KH.MAKH IS NULL
    )
        THROW 52901, N'Migration 029 dung lai: co tai khoan khong con ho so KHACH_HANG tuong ung.', 1;

    IF EXISTS (
        SELECT 1
        FROM dbo.TAI_KHOAN_KHACH_HANG
        WHERE EMAIL_DANG_NHAP IS NULL
           OR NULLIF(LTRIM(RTRIM(EMAIL_DANG_NHAP)), '') IS NULL
           OR MATKHAU_HASH IS NULL
           OR NULLIF(LTRIM(RTRIM(MATKHAU_HASH)), '') IS NULL
    )
        THROW 52902, N'Migration 029 dung lai: tai khoan cu co email hoac password hash rong.', 1;

    IF EXISTS (
        SELECT LOWER(LTRIM(RTRIM(EMAIL_DANG_NHAP)))
        FROM dbo.TAI_KHOAN_KHACH_HANG
        GROUP BY LOWER(LTRIM(RTRIM(EMAIL_DANG_NHAP)))
        HAVING COUNT_BIG(*) > 1
    )
        THROW 52903, N'Migration 029 dung lai: email dang nhap bi trung sau khi chuan hoa.', 1;

    IF EXISTS (
        SELECT 1
        FROM dbo.TAI_KHOAN_KHACH_HANG TK
        INNER JOIN dbo.KHACH_HANG KH
            ON LOWER(LTRIM(RTRIM(KH.EMAIL))) = LOWER(LTRIM(RTRIM(TK.EMAIL_DANG_NHAP)))
           AND KH.MAKH <> TK.MAKH
        WHERE KH.MATKHAU_HASH IS NOT NULL
    )
        THROW 52904, N'Migration 029 dung lai: email cu xung dot voi tai khoan da dang ky khac.', 1;

    IF EXISTS (
        SELECT 1
        FROM dbo.TAI_KHOAN_KHACH_HANG TK
        INNER JOIN dbo.KHACH_HANG KH ON KH.MAKH = TK.MAKH
        WHERE KH.EMAIL IS NOT NULL
          AND LOWER(LTRIM(RTRIM(KH.EMAIL))) <> LOWER(LTRIM(RTRIM(TK.EMAIL_DANG_NHAP)))
    )
        THROW 52905, N'Migration 029 dung lai: email ho so khach hang khac email dang nhap cu; can doi soat truoc khi chuyen.', 1;

    IF EXISTS (
        SELECT 1
        FROM dbo.TAI_KHOAN_KHACH_HANG TK
        INNER JOIN dbo.KHACH_HANG KH ON KH.MAKH = TK.MAKH
        WHERE KH.MATKHAU_HASH IS NOT NULL
          AND KH.MATKHAU_HASH <> TK.MATKHAU_HASH
    )
        THROW 52906, N'Migration 029 dung lai: ho so KHACH_HANG da co password hash khac voi bang tai khoan cu.', 1;

    IF EXISTS (
        SELECT 1
        FROM dbo.TAI_KHOAN_KHACH_HANG
        WHERE TRANGTHAI IS NULL
           OR UPPER(LTRIM(RTRIM(TRANGTHAI))) NOT IN
                ('HOAT_DONG', 'TAM_KHOA', 'DA_KHOA', 'NGUNG_HOAT_DONG')
    )
        THROW 52907, N'Migration 029 dung lai: co trang thai tai khoan cu chua duoc anh xa an toan.', 1;

    BEGIN TRY
        BEGIN TRANSACTION;

        UPDATE KH
        SET
            KH.EMAIL = LTRIM(RTRIM(TK.EMAIL_DANG_NHAP)),
            KH.MATKHAU_HASH = TK.MATKHAU_HASH,
            KH.EMAIL_DA_XAC_THUC = TK.EMAIL_DA_XAC_THUC,
            KH.LAN_DANG_NHAP_CUOI = TK.LAN_DANG_NHAP_CUOI,
            KH.TRANGTHAI = CASE
                WHEN KH.TRANGTHAI <> 'HOAT_DONG' THEN KH.TRANGTHAI
                WHEN UPPER(LTRIM(RTRIM(TK.TRANGTHAI))) IN ('TAM_KHOA', 'DA_KHOA') THEN 'TAM_KHOA'
                WHEN UPPER(LTRIM(RTRIM(TK.TRANGTHAI))) = 'NGUNG_HOAT_DONG' THEN 'NGUNG_HOAT_DONG'
                ELSE 'HOAT_DONG'
            END
        FROM dbo.KHACH_HANG KH
        INNER JOIN dbo.TAI_KHOAN_KHACH_HANG TK ON TK.MAKH = KH.MAKH;

        DROP TABLE dbo.TAI_KHOAN_KHACH_HANG;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH;
END;
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'dbo.KHACH_HANG')
      AND name = N'UX_KHACH_HANG_ACCOUNT_EMAIL'
)
    CREATE UNIQUE INDEX UX_KHACH_HANG_ACCOUNT_EMAIL
        ON dbo.KHACH_HANG(EMAIL)
        WHERE EMAIL IS NOT NULL AND MATKHAU_HASH IS NOT NULL;
GO

CREATE OR ALTER VIEW dbo.VW_ONLINE_KHACH_HANG_TAO
AS
    SELECT MAKH, HOTEN, EMAIL, SDT, TRANGTHAI, MATKHAU_HASH
    FROM dbo.KHACH_HANG;
GO

/* The public storefront service can read/write only the customer identity columns it needs. */
GRANT SELECT (
    MAKH, HOTEN, EMAIL, SDT, TRANGTHAI,
    MATKHAU_HASH, EMAIL_DA_XAC_THUC, LAN_DANG_NHAP_CUOI
) ON dbo.KHACH_HANG TO rl_OnlineStoreApi;
GRANT INSERT ON OBJECT::dbo.VW_ONLINE_KHACH_HANG_TAO TO rl_OnlineStoreApi;
GRANT UPDATE (
    HOTEN, EMAIL, SDT, TRANGTHAI,
    MATKHAU_HASH, EMAIL_DA_XAC_THUC, LAN_DANG_NHAP_CUOI, NGAYCAPNHAT
) ON dbo.KHACH_HANG TO rl_OnlineStoreApi;
GO

PRINT N'Migration 029 da gom tai khoan khach hang vao dbo.KHACH_HANG.';
GO
