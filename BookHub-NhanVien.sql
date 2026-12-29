-- Sao lưu, chọn CSDLQLNHASACH trong cửa sổ SSMS mới và chạy toàn bộ tệp.
-- Chỉ bổ sung thủ tục sửa họ tên, số điện thoại và quyền thực thi. Có thể chạy lại.
IF @@TRANCOUNT<>0 THROW 51818,N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.',1;
IF DB_NAME()<>N'CSDLQLNHASACH' OR OBJECT_ID('dbo.NHAN_VIEN','U') IS NULL
   OR DATABASE_PRINCIPAL_ID('rl_QuanLy') IS NULL
    THROW 53407,N'Cần chọn cơ sở dữ liệu BookHub có chức năng nhân viên.',1;
SET ANSI_NULLS, QUOTED_IDENTIFIER, XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
EXEC(N'-- Chỉ sửa hồ sơ đã tồn tại, không thay đổi quyền hoặc tạo tài khoản.
CREATE OR ALTER PROCEDURE dbo.sp_SuaThongTinNhanVien
    @MANV VARCHAR(20),
    @TENNV NVARCHAR(100) = NULL,
    @SDT VARCHAR(15) = NULL,
    @DoiSDT BIT = 0
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF LOWER(ORIGINAL_LOGIN()) <> N''admin'' AND (
        ISNULL(IS_ROLEMEMBER(N''rl_QuanLy''), 0) <> 1 OR NOT EXISTS (
            SELECT 1 FROM dbo.NHAN_VIEN
            WHERE MANV = ORIGINAL_LOGIN() AND VAITRO = N''Quản lý''
        )
    )
        THROW 53403, N''Chỉ Quản lý và Admin được sửa thông tin nhân viên.'', 1;
    IF LOWER(LTRIM(RTRIM(@MANV))) = ''admin''
        THROW 53404, N''Không được sửa hồ sơ tài khoản Admin.'', 1;

    SET @TENNV = TRIM(N'' ''+NCHAR(9)+NCHAR(10)+NCHAR(13) FROM @TENNV);
    SET @SDT = NULLIF(LTRIM(RTRIM(@SDT)), '''');
    IF @TENNV = N'''' OR (@TENNV IS NULL AND ISNULL(@DoiSDT, 0) = 0)
        THROW 53405, N''Hãy nhập thông tin nhân viên cần cập nhật.'', 1;
    IF @DoiSDT = 1 AND @SDT IS NOT NULL
       AND (@SDT LIKE ''%[^0-9+(). -]%'' OR @SDT NOT LIKE ''%[0-9]%'')
        THROW 53406, N''Số điện thoại không hợp lệ.'', 1;

    UPDATE dbo.NHAN_VIEN
       SET TENNV = COALESCE(@TENNV, TENNV),
           SDT = CASE WHEN @DoiSDT = 1 THEN @SDT ELSE SDT END
    OUTPUT inserted.MANV, inserted.TENNV, inserted.VAITRO, inserted.SDT
    WHERE MANV = @MANV AND LOWER(MANV) <> ''admin'';
END;');
EXEC(N'GRANT EXECUTE ON dbo.sp_SuaThongTinNhanVien TO rl_QuanLy;');
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
