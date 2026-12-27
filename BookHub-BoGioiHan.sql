-- Bỏ giới hạn 20 tin nhắn mỗi phút cho CSDL đang dùng. Chọn CSDLQLNHASACH trong SSMS.
-- Chỉ cập nhật thủ tục gửi tin, giữ nguyên lịch sử, quyền và các bảng hiện có.
IF DB_NAME() <> N'CSDLQLNHASACH' OR OBJECT_ID(N'dbo.sp_GuiTinNhanHoTro', N'P') IS NULL
    THROW 51823, N'Chọn CSDLQLNHASACH đã có chức năng chat hỗ trợ.', 1;
SET ANSI_NULLS, QUOTED_IDENTIFIER ON;
EXEC(N'ALTER PROCEDURE dbo.sp_GuiTinNhanHoTro
    @MaKH VARCHAR(20), @Khoa CHAR(32), @NoiDung NVARCHAR(1000)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @Khach VARCHAR(20), @MaNV VARCHAR(20), @MaTin INT, @KetQua VARCHAR(20) = ''sent'';
    IF IS_ROLEMEMBER(''rl_OnlineStoreApi'') <> 1 SET @MaNV = USER_NAME();

    BEGIN TRANSACTION;
    -- Tuần tự hóa cả tin đầu tiên và các lần thử lại trong cùng một hội thoại.
    SELECT @Khach = MAKH FROM dbo.KHACH_HANG WITH (UPDLOCK, HOLDLOCK)
    WHERE MAKH = @MaKH AND TRANGTHAI = ''HOAT_DONG'' AND MATKHAU_HASH IS NOT NULL;
    IF NULLIF(@Khoa, '''') IS NULL SET @KetQua = ''conflict'';
    ELSE IF @Khach IS NULL OR (@MaNV IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM dbo.TIN_NHAN_HO_TRO WHERE MAKH = @Khach AND MANV IS NULL
    )) SET @KetQua = ''missing'';
    ELSE IF EXISTS (SELECT 1 FROM dbo.TIN_NHAN_HO_TRO
                    WHERE MAKH = @Khach AND KHOA_GUI = @Khoa)
    BEGIN
        SELECT @MaTin = MATIN FROM dbo.TIN_NHAN_HO_TRO
        WHERE MAKH = @Khach AND KHOA_GUI = @Khoa
          AND NOI_DUNG COLLATE Latin1_General_100_BIN2 = @NoiDung
          AND (MANV = @MaNV OR (MANV IS NULL AND @MaNV IS NULL));
        SET @KetQua = CASE WHEN @MaTin IS NULL THEN ''conflict'' ELSE ''replay'' END;
    END
    ELSE
    BEGIN
        INSERT dbo.TIN_NHAN_HO_TRO (MAKH, MANV, KHOA_GUI, NOI_DUNG) VALUES (@Khach, @MaNV, @Khoa, @NoiDung);
        SET @MaTin = SCOPE_IDENTITY();
    END;
    COMMIT TRANSACTION;
    SELECT @KetQua AS RESULT, @MaTin AS MATIN, @Khach AS MAKH;
END;');
