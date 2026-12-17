-- Cần cho đơn online. Chạy sau sql_objects.sql trên đúng database BookHub. Có thể chạy lại.
-- Dữ liệu GHN được tách khỏi vận đơn nhập tay, kể cả bản ghi cũ có tên "GHN".
SET XACT_ABORT ON;
GO
IF OBJECT_ID(N'dbo.GHN_DON_HANG', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.GHN_DON_HANG (
        MADH VARCHAR(24) NOT NULL PRIMARY KEY REFERENCES dbo.DON_HANG_ONLINE(MADH),
        MOI_TRUONG VARCHAR(10) NOT NULL CHECK (MOI_TRUONG IN ('staging','production')),
        SHOP_ID BIGINT NOT NULL CHECK (SHOP_ID > 0),
        TEN_TINH NVARCHAR(150) NOT NULL,
        TEN_HUYEN NVARCHAR(150) NULL,
        TEN_XA NVARCHAR(150) NOT NULL,
        KHOI_LUONG INT NOT NULL CHECK (KHOI_LUONG BETWEEN 1 AND 19999),
        DAI INT NOT NULL CHECK (DAI BETWEEN 1 AND 200),
        RONG INT NOT NULL CHECK (RONG BETWEEN 1 AND 200),
        CAO INT NOT NULL CHECK (CAO BETWEEN 1 AND 200),
        GIA_KHAI INT NOT NULL CHECK (GIA_KHAI BETWEEN 1 AND 5000000)
    );
END;
-- Chỉ các đơn dùng địa chỉ GHN ba cấp mới có tên quận/huyện. Giữ nguyên đơn hai cấp.
IF COL_LENGTH(N'dbo.GHN_DON_HANG', N'TEN_HUYEN') IS NULL
    ALTER TABLE dbo.GHN_DON_HANG ADD TEN_HUYEN NVARCHAR(150) NULL;
GO
IF OBJECT_ID(N'dbo.GHN_VAN_DON', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.GHN_VAN_DON (
        MAVD BIGINT NOT NULL PRIMARY KEY REFERENCES dbo.VAN_DON(MAVD),
        MA_YEU_CAU VARCHAR(50) NOT NULL UNIQUE,
        TRANGTHAI_GHN VARCHAR(40) NOT NULL,
        CAP_NHAT_GHN DATETIMEOFFSET(7) NULL
    );
END;
GO
GRANT SELECT, INSERT ON dbo.GHN_DON_HANG TO rl_OnlineStoreApi;
GRANT SELECT ON dbo.GHN_DON_HANG TO rl_NhanVienKho, rl_QuanLy;
GRANT SELECT, INSERT ON dbo.GHN_VAN_DON TO rl_NhanVienKho, rl_QuanLy;
GRANT SELECT ON dbo.GHN_VAN_DON TO rl_OnlineStoreApi;
GO

-- Chỉ áp dụng trạng thái của vận đơn GHN mới nhất. Không cấp quyền sửa vận đơn
-- trực tiếp cho tài khoản Shop. Không thu COD, hoàn tiền hay cộng tồn tại đây.
CREATE OR ALTER PROCEDURE dbo.sp_DongBoGHN
    @MaDH VARCHAR(24), @MaVD BIGINT, @MaGHN VARCHAR(100),
    @TrangThai VARCHAR(40), @CapNhat DATETIMEOFFSET(7), @MoTa NVARCHAR(500)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @Moi VARCHAR(30) = CASE
        WHEN @TrangThai IN ('ready_to_pick','picking','money_collect_picking') THEN 'CHO_LAY_HANG'
        WHEN @TrangThai = 'picked' THEN 'DA_LAY_HANG'
        WHEN @TrangThai IN ('storing','sorting','transporting') THEN 'DANG_LUU_KHO'
        WHEN @TrangThai IN ('delivering','money_collect_delivering') THEN 'DANG_GIAO'
        WHEN @TrangThai = 'delivered' THEN 'GIAO_THANH_CONG'
        WHEN @TrangThai IN ('returned','cancel') THEN 'DA_HOAN_VE'
        WHEN @TrangThai IN ('delivery_fail','waiting_to_return','return','return_transporting',
            'return_sorting','returning','return_fail','exception','lost','damage','scrap') THEN 'GIAO_THAT_BAI'
    END;
    IF @Moi IS NULL OR @CapNhat IS NULL THROW 53501, N'Trạng thái GHN không hợp lệ.', 1;

    BEGIN TRANSACTION;
    DECLARE @Don VARCHAR(30), @Cu VARCHAR(30), @CuGHN VARCHAR(40), @LucCu DATETIMEOFFSET(7);
    SELECT @Don = D.TRANGTHAI FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN dbo.GHN_DON_HANG H ON H.MADH = D.MADH WHERE D.MADH = @MaDH;
    SELECT @Cu = V.TRANGTHAI, @CuGHN = G.TRANGTHAI_GHN, @LucCu = G.CAP_NHAT_GHN
        FROM dbo.VAN_DON V WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN dbo.GHN_VAN_DON G WITH (UPDLOCK, HOLDLOCK) ON G.MAVD = V.MAVD
        WHERE V.MADH = @MaDH AND V.MAVD = @MaVD AND V.MA_VAN_DON = @MaGHN
          AND NOT EXISTS (SELECT 1 FROM dbo.VAN_DON N WHERE N.MADH = @MaDH AND N.MAVD > @MaVD);
    IF @Don IS NULL OR @Don <> 'DANG_GIAO' OR @Cu IS NULL
       OR @Cu IN ('GIAO_THANH_CONG','DA_HOAN_VE') OR @LucCu > @CapNhat
    BEGIN
        COMMIT;
        SELECT CAST(0 AS BIT) AS Updated;
        RETURN;
    END;
    UPDATE dbo.GHN_VAN_DON SET TRANGTHAI_GHN = @TrangThai, CAP_NHAT_GHN = @CapNhat
        WHERE MAVD = @MaVD;
    IF @CuGHN <> @TrangThai
    BEGIN
        UPDATE dbo.VAN_DON SET TRANGTHAI = @Moi,
            NGAY_GIAO_THANH_CONG = CASE WHEN @Moi = 'GIAO_THANH_CONG' THEN SYSUTCDATETIME() END
            WHERE MAVD = @MaVD;
        INSERT INTO dbo.LICH_SU_VAN_DON (MAVD, TRANGTHAI, MO_TA) VALUES (@MaVD, @Moi, @MoTa);
        IF @Moi IN ('GIAO_THANH_CONG', 'DA_HOAN_VE')
        BEGIN
            DECLARE @Dich VARCHAR(30) = CASE WHEN @Moi = 'GIAO_THANH_CONG' THEN 'DA_GIAO' ELSE 'YEU_CAU_HOAN_TRA' END;
            UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI = @Dich, NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = @MaDH;
            INSERT INTO dbo.LICH_SU_DON_HANG (MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT, GHICHU)
                VALUES (@MaDH, @Don, @Dich, 'HE_THONG', @MoTa);
        END;
    END;
    COMMIT;
    SELECT CAST(CASE WHEN @CuGHN <> @TrangThai THEN 1 ELSE 0 END AS BIT) AS Updated;
END;
GO
GRANT EXECUTE ON dbo.sp_DongBoGHN TO rl_OnlineStoreApi, rl_NhanVienKho, rl_QuanLy;
GO
