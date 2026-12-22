-- Sao lưu, chọn CSDLQLNHASACH trong SSMS và chạy toàn bộ tệp ở cửa sổ mới.
-- Giữ nguyên ca và lượt đăng ký cũ. Kết quả cuối liệt kê các cặp ca trùng giờ.
IF DB_NAME() <> N'CSDLQLNHASACH'
   OR OBJECT_ID('dbo.CA_LAM_VIEC','U') IS NULL
   OR OBJECT_ID('dbo.LAMCA','U') IS NULL
   OR OBJECT_ID('dbo.vw_ThongTinCaLamViec','V') IS NULL
   OR DATABASE_PRINCIPAL_ID(N'rl_QuanLy') IS NULL
BEGIN
    RAISERROR(N'Cần chọn đúng cơ sở dữ liệu BookHub đã có chức năng ca làm việc.',16,1);
    SET NOEXEC ON;
END;
GO
SET ANSI_NULLS, QUOTED_IDENTIFIER ON;
GO
CREATE OR ALTER PROCEDURE dbo.sp_TaoCa
    @SOCA INT = NULL, -- Giữ tương thích với máy cũ. SQL Server luôn cấp lại số ca.
    @TGMO TIME(7),
    @TGDONG TIME(7),
    @NGAYLAM DATE,
    @TMDAUCA DECIMAL(15,2),
    @MANV VARCHAR(20) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF @MANV IS NULL OR LTRIM(RTRIM(@MANV)) = ''
            SET @MANV = CONVERT(VARCHAR(20), ORIGINAL_LOGIN());

        IF LOWER(ORIGINAL_LOGIN()) <> N'admin'
        BEGIN
            IF LOWER(ORIGINAL_LOGIN()) <> LOWER(@MANV)
               OR IS_ROLEMEMBER(N'rl_QuanLy') <> 1
               OR NOT EXISTS (
                    SELECT 1 FROM dbo.NHAN_VIEN
                    WHERE MANV = @MANV AND VAITRO = N'Quản lý'
               )
                THROW 52201, N'Chỉ Quản lý hoặc Admin được tạo ca làm việc.', 1;
        END;

        IF @TGMO IS NULL OR @TGDONG IS NULL
           OR @NGAYLAM IS NULL OR @TMDAUCA IS NULL OR @TMDAUCA < 0
           OR @TGMO = @TGDONG
            THROW 52202, N'Thông tin ca làm việc không hợp lệ; giờ bắt đầu và kết thúc không được trùng nhau.', 1;

        IF @NGAYLAM = '99991231' AND @TGDONG < @TGMO
            THROW 52203, N'Ngày kết thúc ca vượt quá giới hạn cho phép.', 1;

        -- Dùng cùng cách ghép ngày và giờ với vw_ThongTinCaLamViec, giữ cả phần lẻ giây.
        DECLARE @Days INT = DATEDIFF(DAY, '19000101', @NGAYLAM);
        DECLARE @StartAt DATETIME2 = DATEADD(DAY, @Days, CAST(@TGMO AS DATETIME2));
        DECLARE @EndAt DATETIME2 = DATEADD(DAY, @Days + CASE WHEN @TGDONG < @TGMO THEN 1 ELSE 0 END,
                                          CAST(@TGDONG AS DATETIME2));

        -- Ca qua đêm giao với lịch ngày kế tiếp. Các lần tạo ca phải kiểm tra
        -- và cấp số trong cùng một giao dịch, kể cả khi hai ngày đều chưa có ca.
        DECLARE @LockResult INT;
        EXEC @LockResult = sys.sp_getapplock
            @Resource = N'BookHub:CaLamViec:TaoCa',
            @LockMode = 'Exclusive', @LockOwner = 'Transaction', @LockTimeout = 10000;
        IF @LockResult < 0
            THROW 52204, N'Lịch ca đang được cập nhật. Vui lòng thử lại.', 1;

        DECLARE @FirstDate DATE = DATEADD(DAY, CASE WHEN @NGAYLAM = '00010101' THEN 0 ELSE -1 END, @NGAYLAM);
        IF EXISTS (
            SELECT 1
            FROM dbo.vw_ThongTinCaLamViec C
            WHERE C.NGAYLAM BETWEEN @FirstDate AND CONVERT(DATE, @EndAt)
              AND C.StartAt < @EndAt AND @StartAt < C.EndAt
        )
            THROW 52205, N'Khung giờ này trùng với một ca đã có. Vui lòng chọn giờ khác.', 1;

        SELECT @SOCA = ISNULL(MAX(SOCA), 0) + 1
        FROM dbo.CA_LAM_VIEC WITH (UPDLOCK, HOLDLOCK)
        WHERE NGAYLAM = @NGAYLAM;

        INSERT INTO dbo.CA_LAM_VIEC
            (SOCA, TGMO, TGDONG, NGAYLAM, TMDAUCA, TMCUOICA)
        OUTPUT INSERTED.MACA, INSERTED.SOCA
        VALUES (@SOCA, @TGMO, @TGDONG, @NGAYLAM, @TMDAUCA, NULL);

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO
CREATE OR ALTER PROCEDURE dbo.sp_DangKyCa
    @MACA INT,
    @MANV VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        IF LOWER(ORIGINAL_LOGIN()) <> LOWER(COALESCE(@MANV, ''))
            THROW 52001, N'Tài khoản SQL Server không khớp với mã nhân viên.', 1;

        -- Hai máy có thể cùng đăng ký một nhân viên vào hai ca cũ bị trùng giờ.
        -- Khóa theo nhân viên trước khi đọc ca và kiểm tra các lượt đăng ký.
        IF NOT EXISTS (
            SELECT 1 FROM dbo.NHAN_VIEN WITH (UPDLOCK, HOLDLOCK)
            WHERE MANV = @MANV
        )
            THROW 52002, N'Không tìm thấy hồ sơ nhân viên.', 1;

        DECLARE @StartAt DATETIME2;
        DECLARE @EndAt DATETIME2;
        DECLARE @ClosingCash DECIMAL(15,2);

        SELECT @StartAt = StartAt, @EndAt = EndAt, @ClosingCash = TMCUOICA
        FROM dbo.vw_ThongTinCaLamViec WITH (UPDLOCK, HOLDLOCK)
        WHERE MACA = @MACA;

        IF @StartAt IS NULL OR @EndAt IS NULL
            THROW 52003, N'Không tìm thấy ca hoặc ca chưa được cấu hình giờ làm.', 1;

        DECLARE @Now DATETIME2 = SYSDATETIME();
        IF NOT (@Now >= @StartAt AND @Now < @EndAt)
            THROW 52004, N'Chỉ được đăng ký ca đang diễn ra tại thời điểm hiện tại.', 1;
        IF @ClosingCash IS NOT NULL
            THROW 52005, N'Ca này đã được chốt, không thể đăng ký thêm.', 1;
        IF EXISTS (
            SELECT 1 FROM dbo.LAMCA WITH (UPDLOCK, HOLDLOCK)
            WHERE MANV = @MANV AND MACA = @MACA
        )
            THROW 52006, N'Bạn đã đăng ký ca này rồi.', 1;

        IF EXISTS (
            SELECT 1
            FROM dbo.LAMCA L
            INNER JOIN dbo.vw_ThongTinCaLamViec C ON C.MACA = L.MACA
            WHERE L.MANV = @MANV
              AND C.MACA <> @MACA
              AND @StartAt < C.EndAt
              AND @EndAt > C.StartAt
        )
            THROW 52007, N'Ca này bị trùng thời gian với ca bạn đã đăng ký.', 1;

        INSERT INTO dbo.LAMCA (MANV, MACA) VALUES (@MANV, @MACA);

        COMMIT TRANSACTION;
        SELECT CAST(1 AS BIT) AS SUCCESS;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;
GO
GRANT EXECUTE ON dbo.sp_TaoCa TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DangKyCa TO rl_QuanLy;
GO
SELECT A.MACA AS MA_CA_1, A.SOCA AS SO_CA_1, A.StartAt AS BAT_DAU_1, A.EndAt AS KET_THUC_1,
       B.MACA AS MA_CA_2, B.SOCA AS SO_CA_2, B.StartAt AS BAT_DAU_2, B.EndAt AS KET_THUC_2
FROM dbo.vw_ThongTinCaLamViec A
JOIN dbo.vw_ThongTinCaLamViec B
  ON A.MACA < B.MACA AND A.StartAt < B.EndAt AND B.StartAt < A.EndAt
ORDER BY A.StartAt, B.StartAt;
GO
SET NOEXEC OFF;
GO
