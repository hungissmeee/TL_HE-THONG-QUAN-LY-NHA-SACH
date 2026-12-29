-- Sao lưu, dừng API, chọn CSDLQLNHASACH và chạy toàn bộ trong cửa sổ SSMS mới.
-- Giữ phiếu cũ và tồn kho. Có thể chạy lại.
IF @@TRANCOUNT<>0 THROW 51818,N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.',1;
IF DB_NAME()<>N'CSDLQLNHASACH' OR OBJECT_ID('dbo.PHIEU_XUAT','U') IS NULL
   OR OBJECT_ID('dbo.sp_TaoPhieuXuat','P') IS NULL OR OBJECT_ID('dbo.vw_BienDongKho','V') IS NULL
    THROW 51842,N'Cần nâng cấp chức năng xuất kho trước.',1;
SET ANSI_NULLS, QUOTED_IDENTIFIER, XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
IF COL_LENGTH('dbo.PHIEU_XUAT','PHIEN_BAN') IS NULL
    ALTER TABLE dbo.PHIEU_XUAT ADD PHIEN_BAN INT NOT NULL CONSTRAINT DF_PXK_PHIEN_BAN DEFAULT 1 WITH VALUES;
IF COLUMNPROPERTY(OBJECT_ID('dbo.PHIEU_XUAT'),'LY_DO','AllowsNull')=0
BEGIN
    -- Bản cũ để SQL Server tự đặt tên ràng buộc trên cột LY_DO.
    DECLARE @CheckLyDo SYSNAME;
    SELECT @CheckLyDo=name FROM sys.check_constraints
    WHERE parent_object_id=OBJECT_ID('dbo.PHIEU_XUAT') AND is_system_named=1
      AND parent_column_id=COLUMNPROPERTY(parent_object_id,'LY_DO','ColumnId');
    IF @CheckLyDo IS NOT NULL
    BEGIN
        DECLARE @DropCheck NVARCHAR(400)=N'ALTER TABLE dbo.PHIEU_XUAT DROP CONSTRAINT '+QUOTENAME(@CheckLyDo);
        EXEC sys.sp_executesql @DropCheck;
    END;
    ALTER TABLE dbo.PHIEU_XUAT ALTER COLUMN LY_DO NVARCHAR(255) NULL;
END;
IF OBJECT_ID('dbo.CK_PXK_LY_DO','C') IS NULL
    ALTER TABLE dbo.PHIEU_XUAT WITH CHECK ADD CONSTRAINT CK_PXK_LY_DO
        CHECK (LOAI<>'KHAC' OR NULLIF(LTRIM(RTRIM(LY_DO)),N'') IS NOT NULL);
EXEC(N'CREATE OR ALTER VIEW dbo.vw_PhieuXuat AS
SELECT P.MAPXK,P.NGAYXUAT,P.LOAI,P.MANV,N.TENNV,P.MANCC,S.TENNCC,P.LY_DO,
       P.NGAYHUY,P.NGUOI_HUY,P.LY_DO_HUY,T.SL,T.GIA_TRI,P.PHIEN_BAN
FROM dbo.PHIEU_XUAT P JOIN dbo.NHAN_VIEN N ON N.MANV=P.MANV
LEFT JOIN dbo.NHA_CUNG_CAP S ON S.MANCC=P.MANCC
CROSS APPLY (SELECT SUM(C.SOLUONG) AS SL,SUM(C.SOLUONG*C.GIAVON) AS GIA_TRI
             FROM dbo.CHI_TIET_PHIEU_XUAT C WHERE C.MAPXK=P.MAPXK) T;');
EXEC(N'CREATE OR ALTER VIEW dbo.vw_ChiTietPhieuXuat AS
SELECT C.MAPXK,C.MASP,S.TENSP,S.DVT,C.SOLUONG,C.GIAVON
FROM dbo.CHI_TIET_PHIEU_XUAT C JOIN dbo.SAN_PHAM S ON S.MASP=C.MASP;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_TaoPhieuXuat
    @KhoaGui UNIQUEIDENTIFIER, @Loai VARCHAR(16), @LyDo NVARCHAR(255)=NULL,
    @MaNCC VARCHAR(20), @ChiTiet NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @NV VARCHAR(20)=ORIGINAL_LOGIN(), @Ma VARCHAR(20), @Khoa INT;
    IF NOT EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV=ORIGINAL_LOGIN() AND (
        MANV=''admin'' OR (VAITRO=N''Quản lý'' AND IS_ROLEMEMBER(''rl_QuanLy'')=1)
        OR (VAITRO=N''Nhân viên kho'' AND IS_ROLEMEMBER(''rl_NhanVienKho'')=1)))
        THROW 51801,N''Không có quyền lập phiếu xuất kho.'',1;
    SET @LyDo=NULLIF(TRIM(N'' ''+NCHAR(9)+NCHAR(10)+NCHAR(13) FROM @LyDo),N'''');
    IF @KhoaGui IS NULL OR @Loai IS NULL OR @Loai NOT IN (''HUY'',''TRA_NCC'',''NOI_BO'',''TANG'',''KHAC'')
        OR (@Loai=''KHAC'' AND @LyDo IS NULL) OR ISNULL(ISJSON(@ChiTiet),0)<>1
        THROW 51802,N''Kiểm tra loại xuất, lý do và chi tiết phiếu.'',1;
    DECLARE @Dong TABLE(MASP VARCHAR(20) NOT NULL PRIMARY KEY, SL INT NOT NULL);
    INSERT @Dong SELECT MASP,SL FROM OPENJSON(@ChiTiet)
        WITH (MASP VARCHAR(20) ''$.product_code'',SL INT ''$.quantity'');
    DECLARE @SoDong INT=@@ROWCOUNT;
    IF @SoDong NOT BETWEEN 1 AND 500 OR EXISTS (SELECT 1 FROM @Dong WHERE SL NOT BETWEEN 1 AND 999999)
        THROW 51803,N''Số mặt hàng hoặc số lượng xuất không hợp lệ.'',1;
    BEGIN TRY
        BEGIN TRANSACTION;
        EXEC @Khoa=sys.sp_getapplock @Resource=N''BookHubOnline:StockReservation'',
            @LockMode=''Exclusive'',@LockOwner=''Transaction'',@LockTimeout=10000;
        IF @Khoa<0 THROW 51804,N''Kho đang có giao dịch khác. Vui lòng thử lại.'',1;

        SELECT @Ma=MAPXK FROM dbo.PHIEU_XUAT WHERE KHOA_GUI=@KhoaGui;
        IF @Ma IS NOT NULL
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM dbo.PHIEU_XUAT WHERE MAPXK=@Ma AND MANV=@NV AND LOAI=@Loai
                          AND ISNULL(LY_DO,N'''')=ISNULL(@LyDo,N'''') AND ISNULL(MANCC,'''')=ISNULL(@MaNCC,''''))
                OR (SELECT COUNT(*) FROM dbo.CHI_TIET_PHIEU_XUAT WHERE MAPXK=@Ma)<>@SoDong
                OR EXISTS (SELECT MASP,SL FROM @Dong EXCEPT
                           SELECT MASP,SOLUONG FROM dbo.CHI_TIET_PHIEU_XUAT WHERE MAPXK=@Ma)
                THROW 51805,N''Phiếu đã được lưu với nội dung khác. Hãy tải lại danh sách.'',1;
            COMMIT TRANSACTION;
            SELECT @Ma;
            RETURN;
        END;
        IF (@Loai=''TRA_NCC'' AND NOT EXISTS (SELECT 1 FROM dbo.NHA_CUNG_CAP WITH (HOLDLOCK)
                                            WHERE MANCC=@MaNCC AND IS_DELETED=0))
             OR (@Loai<>''TRA_NCC'' AND @MaNCC IS NOT NULL)
            THROW 51806,N''Kiểm tra nhà cung cấp nhận hàng trả.'',1;

        SET @Ma=''PX''+LEFT(REPLACE(CONVERT(VARCHAR(36),NEWID()),''-'',''''),12);
        INSERT dbo.PHIEU_XUAT (MAPXK,KHOA_GUI,MANV,LOAI,MANCC,LY_DO)
        VALUES (@Ma,@KhoaGui,@NV,@Loai,@MaNCC,@LyDo);
        UPDATE S SET SLTON=S.SLTON-D.SL
        FROM dbo.SAN_PHAM S WITH (UPDLOCK,HOLDLOCK) JOIN @Dong D ON D.MASP=S.MASP
        LEFT JOIN dbo.vw_SoLuongGiuOnline G ON G.MASP=S.MASP
        WHERE S.IS_DELETED=0 AND S.SLTON-COALESCE(G.GIU,0)>=D.SL;
        IF @@ROWCOUNT<>@SoDong
            THROW 51807,N''Không đủ tồn khả dụng hoặc sản phẩm đã ngừng kinh doanh. Chưa xuất mặt hàng nào.'',1;
        INSERT dbo.CHI_TIET_PHIEU_XUAT (MAPXK,MASP,SOLUONG,GIAVON)
        SELECT @Ma,S.MASP,D.SL,S.GIANHAP FROM @Dong D JOIN dbo.SAN_PHAM S ON S.MASP=D.MASP;
        COMMIT TRANSACTION;
        SELECT @Ma;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_HuyPhieuXuat @Ma VARCHAR(20), @LyDo NVARCHAR(255), @PhienBan INT=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF NOT EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV=ORIGINAL_LOGIN()
        AND (MANV=''admin'' OR (VAITRO=N''Quản lý'' AND IS_ROLEMEMBER(''rl_QuanLy'')=1)))
        THROW 51808,N''Không có quyền hủy phiếu xuất.'',1;
    IF NULLIF(LTRIM(RTRIM(@LyDo)),N'''') IS NULL THROW 51809,N''Cần nhập lý do hủy phiếu.'',1;
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @Khoa INT;
        EXEC @Khoa=sys.sp_getapplock @Resource=N''BookHubOnline:StockReservation'',
            @LockMode=''Exclusive'',@LockOwner=''Transaction'',@LockTimeout=10000;
        IF @Khoa<0 THROW 51804,N''Kho đang có giao dịch khác. Vui lòng thử lại.'',1;
        IF @PhienBan IS NOT NULL AND EXISTS (SELECT 1 FROM dbo.PHIEU_XUAT WITH (UPDLOCK,HOLDLOCK)
                                             WHERE MAPXK=@Ma AND PHIEN_BAN<>@PhienBan)
            THROW 51840,N''Phiếu đã thay đổi. Hãy mở lại phiếu.'',1;
        UPDATE dbo.PHIEU_XUAT SET NGAYHUY=GETDATE(),NGUOI_HUY=ORIGINAL_LOGIN(),LY_DO_HUY=@LyDo
        WHERE MAPXK=@Ma AND NGAYHUY IS NULL;
        IF @@ROWCOUNT<>1 THROW 51810,N''Không tìm thấy phiếu xuất hoặc phiếu đã bị hủy.'',1;

        -- Giá vốn có thể đã đổi do nhập bổ sung sau khi xuất.
        UPDATE S SET SLTON=S.SLTON+C.SOLUONG,
            GIANHAP=CONVERT(decimal(15,2),(S.SLTON*S.GIANHAP+C.SOLUONG*C.GIAVON)/(S.SLTON+C.SOLUONG))
        FROM dbo.SAN_PHAM S WITH (UPDLOCK,HOLDLOCK) JOIN dbo.CHI_TIET_PHIEU_XUAT C ON C.MASP=S.MASP
        WHERE C.MAPXK=@Ma;
        COMMIT TRANSACTION;
        SELECT @Ma;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;');
EXEC(N'GRANT SELECT ON dbo.vw_PhieuXuat TO rl_QuanLy,rl_NhanVienKho,rl_KeToan;
GRANT SELECT ON dbo.vw_ChiTietPhieuXuat TO rl_QuanLy,rl_NhanVienKho,rl_KeToan;
GRANT EXECUTE ON dbo.sp_TaoPhieuXuat TO rl_QuanLy,rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_HuyPhieuXuat TO rl_QuanLy;');
EXEC(N'-- Một giao dịch khác cùng mốc DATETIME cũng khóa sửa để tránh đảo thứ tự kho.
CREATE OR ALTER FUNCTION dbo.fn_BienDongSauXuat(@Ma VARCHAR(20), @Ngay DATETIME)
RETURNS TABLE
AS RETURN (
    SELECT MASP FROM dbo.vw_BienDongKho
    -- So sánh cùng độ chính xác với NGAY trong vw_BienDongKho, kể cả mốc .003 giây.
    WHERE NGAY>=CONVERT(DATETIME2(3),@Ngay) AND (SL_NHAP>0 OR SL_XUAT>0)
      AND NOT (LOAI_CHUNG_TU=N''Phiếu xuất'' AND CHUNG_TU=@Ma)
);');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_ChiTietPhieuXuat @Ma VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Ngay DATETIME=(SELECT NGAYXUAT FROM dbo.PHIEU_XUAT WHERE MAPXK=@Ma);
    SELECT C.MASP,C.TENSP,C.DVT,C.SOLUONG,C.GIAVON,
           V.BARCODE,V.ISBN,V.NAMXB,V.TENNXB,V.NGAYSX,V.TENTH,V.XUATXU,
           (SELECT STRING_AGG(T.TENTG,N'', '') FROM dbo.THUOC_TG X JOIN dbo.TAC_GIA T ON T.MATG=X.MATG
            WHERE X.MASP=C.MASP) AS AUTHORS,
           (SELECT STRING_AGG(T.TENTL,N'', '') FROM dbo.THUOC_TL X JOIN dbo.THE_LOAI T ON T.MATL=X.MATL
            WHERE X.MASP=C.MASP) AS GENRES,
           (SELECT TOP (1) URL_ANH FROM dbo.ANH_SAN_PHAM WHERE MASP=C.MASP
            ORDER BY LA_ANH_DAI_DIEN DESC,THUTU,MAANH) AS URL_ANH,
           CASE WHEN EXISTS (SELECT 1 FROM dbo.fn_BienDongSauXuat(@Ma,@Ngay) B WHERE B.MASP=C.MASP)
                THEN 1 ELSE 0 END AS CO_BIEN_DONG
    FROM dbo.vw_ChiTietPhieuXuat C JOIN dbo.vw_ThongTinSanPham V ON V.MASP=C.MASP
    WHERE C.MAPXK=@Ma ORDER BY C.MASP;
END;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_SuaPhieuXuat
    @Ma VARCHAR(20), @PhienBan INT, @Loai VARCHAR(16), @LyDo NVARCHAR(255)=NULL,
    @MaNCC VARCHAR(20), @ChiTiet NVARCHAR(MAX)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF NOT EXISTS (SELECT 1 FROM dbo.NHAN_VIEN WHERE MANV=ORIGINAL_LOGIN() AND (
        MANV=''admin'' OR (VAITRO=N''Quản lý'' AND IS_ROLEMEMBER(''rl_QuanLy'')=1)
        OR (VAITRO=N''Nhân viên kho'' AND IS_ROLEMEMBER(''rl_NhanVienKho'')=1)))
        THROW 51801,N''Không có quyền sửa phiếu xuất kho.'',1;
    SET @LyDo=NULLIF(TRIM(N'' ''+NCHAR(9)+NCHAR(10)+NCHAR(13) FROM @LyDo),N'''');
    IF @Loai IS NULL OR @Loai NOT IN (''HUY'',''TRA_NCC'',''NOI_BO'',''TANG'',''KHAC'')
        OR (@Loai=''KHAC'' AND @LyDo IS NULL) OR ISJSON(@ChiTiet)=0
        THROW 51802,N''Kiểm tra loại xuất, lý do và chi tiết phiếu.'',1;

    DECLARE @Dong TABLE(MASP VARCHAR(20) NOT NULL PRIMARY KEY, SL INT NOT NULL);
    IF @ChiTiet IS NOT NULL
    BEGIN
        INSERT @Dong SELECT MASP,SL FROM OPENJSON(@ChiTiet)
            WITH (MASP VARCHAR(20) ''$.product_code'',SL INT ''$.quantity'');
        IF @@ROWCOUNT NOT BETWEEN 1 AND 500 OR EXISTS (SELECT 1 FROM @Dong WHERE SL NOT BETWEEN 1 AND 999999)
            THROW 51803,N''Số mặt hàng hoặc số lượng xuất không hợp lệ.'',1;
    END;

    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @Khoa INT, @Ngay DATETIME, @HienTai INT;
        EXEC @Khoa=sys.sp_getapplock @Resource=N''BookHubOnline:StockReservation'',
            @LockMode=''Exclusive'',@LockOwner=''Transaction'',@LockTimeout=10000;
        IF @Khoa<0 THROW 51804,N''Kho đang có giao dịch khác. Vui lòng thử lại.'',1;
        SELECT @Ngay=NGAYXUAT,@HienTai=PHIEN_BAN FROM dbo.PHIEU_XUAT WITH (UPDLOCK,HOLDLOCK)
        WHERE MAPXK=@Ma AND NGAYHUY IS NULL;
        IF @Ngay IS NULL THROW 51810,N''Không tìm thấy phiếu xuất hoặc phiếu đã bị hủy.'',1;
        IF @PhienBan IS NULL OR @HienTai<>@PhienBan
            THROW 51840,N''Phiếu đã thay đổi. Hãy mở lại phiếu.'',1;
        IF (@Loai=''TRA_NCC'' AND NOT EXISTS (SELECT 1 FROM dbo.NHA_CUNG_CAP WITH (HOLDLOCK)
                                            WHERE MANCC=@MaNCC AND IS_DELETED=0))
             OR (@Loai<>''TRA_NCC'' AND @MaNCC IS NOT NULL)
            THROW 51806,N''Kiểm tra nhà cung cấp nhận hàng trả.'',1;

        -- NULL chỉ cập nhật thông tin chung. Khóa và kiểm tra cả mã bị bỏ và mã thêm mới.
        IF @ChiTiet IS NOT NULL
        BEGIN
            DECLARE @Hang TABLE(MASP VARCHAR(20) PRIMARY KEY, Cu INT, Moi INT, GiaVon DECIMAL(15,2));
            INSERT @Hang
            SELECT COALESCE(C.MASP,D.MASP),ISNULL(C.SOLUONG,0),ISNULL(D.SL,0),C.GIAVON
            FROM (SELECT MASP,SOLUONG,GIAVON FROM dbo.CHI_TIET_PHIEU_XUAT WHERE MAPXK=@Ma) C
            FULL JOIN @Dong D ON C.MASP=D.MASP;
            DECLARE @SoHang INT=@@ROWCOUNT;
            UPDATE H SET GiaVon=COALESCE(H.GiaVon,S.GIANHAP)
            FROM @Hang H JOIN dbo.SAN_PHAM S WITH (UPDLOCK,HOLDLOCK) ON S.MASP=H.MASP
            LEFT JOIN dbo.vw_SoLuongGiuOnline G ON G.MASP=H.MASP
            WHERE H.Moi=0 OR (S.IS_DELETED=0 AND S.SLTON-COALESCE(G.GIU,0)>=H.Moi-H.Cu);
            IF @@ROWCOUNT<>@SoHang
                THROW 51807,N''Không đủ tồn khả dụng hoặc sản phẩm đã ngừng kinh doanh.'',1;
            IF EXISTS (SELECT 1 FROM @Hang H JOIN dbo.fn_BienDongSauXuat(@Ma,@Ngay) B ON B.MASP=H.MASP)
                THROW 51841,N''Đã có giao dịch kho tiếp theo. Chỉ được sửa thông tin chung.'',1;

            UPDATE S SET SLTON=S.SLTON+(H.Cu-H.Moi)
            FROM dbo.SAN_PHAM S JOIN @Hang H ON H.MASP=S.MASP WHERE H.Cu<>H.Moi;
            DELETE FROM dbo.CHI_TIET_PHIEU_XUAT WHERE MAPXK=@Ma;
            INSERT dbo.CHI_TIET_PHIEU_XUAT (MAPXK,MASP,SOLUONG,GIAVON)
            SELECT @Ma,MASP,Moi,GiaVon FROM @Hang WHERE Moi>0;
        END;
        UPDATE dbo.PHIEU_XUAT SET LOAI=@Loai,LY_DO=@LyDo,MANCC=@MaNCC,PHIEN_BAN=PHIEN_BAN+1
        WHERE MAPXK=@Ma;
        COMMIT TRANSACTION;
        SELECT @Ma;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END;');
EXEC(N'GRANT EXECUTE ON dbo.sp_ChiTietPhieuXuat TO rl_QuanLy,rl_NhanVienKho,rl_KeToan;
GRANT EXECUTE ON dbo.sp_SuaPhieuXuat TO rl_QuanLy,rl_NhanVienKho;');
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
