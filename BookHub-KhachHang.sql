-- Cài lại trang Khách hàng sau khi đã gộp hồ sơ tại quầy và Shop.
-- Sao lưu và chọn CSDLQLNHASACH trong SSMS. Chỉ cài đối tượng tra cứu và quyền thực thi.
IF @@TRANCOUNT<>0 THROW 51818,N'Hãy dùng cửa sổ mới, không có giao dịch đang mở.',1;
IF DB_NAME()<>N'CSDLQLNHASACH' OR OBJECT_ID('dbo.LICH_SU_GOP_KHACH','U') IS NULL
   OR COL_LENGTH('dbo.HOA_DON','MAKH') IS NULL OR OBJECT_ID('dbo.sp_HoiVienTaiQuay','P') IS NULL
   OR OBJECT_ID('dbo.vw_HoiVien','V') IS NULL OR DATABASE_PRINCIPAL_ID('rl_QuanLy') IS NULL
    THROW 51822,N'Cần chạy BookHub-GopKhachHang.sql trước.',1;
SET ANSI_NULLS, QUOTED_IDENTIFIER, XACT_ABORT ON;
BEGIN TRY
    BEGIN TRANSACTION;
EXEC(N'-- Trạng thái và số tiền hóa đơn dùng chung cho lịch sử trên Shop và trang Khách hàng.
CREATE OR ALTER VIEW dbo.vw_HoaDonHoiVien AS
SELECT D.MAKH,D.MAHD,D.NGAYLAP,
       CASE WHEN D.TRANGTHAI=0 THEN ''DA_HUY'' WHEN T.HOAN>0 AND T.CON_LAI<=0 THEN ''DA_HOAN_TIEN''
            WHEN T.HOAN>0 THEN ''HOAN_MOT_PHAN'' WHEN R.SO_PHIEU>0 THEN ''DA_DOI'' ELSE ''DA_THANH_TOAN'' END AS TRANGTHAI,
       CASE WHEN D.THAM_CHIEU IS NOT NULL THEN ''VNPAY'' ELSE D.PHUONG_THUC END AS PHUONG_THUC,
       D.TIEN_HANG,D.TONG_THANH_TOAN,D.TIEN_GIAM,T.HOAN,T.CON_LAI
FROM dbo.vw_DanhSachHoaDon D
OUTER APPLY (SELECT SUM(P.TONG_TIEN_HOAN) AS HOAN,COUNT(*) AS SO_PHIEU
             FROM dbo.PHIEU_DOI_TRA P WHERE P.MAHD=D.MAHD) R
CROSS APPLY (VALUES (COALESCE(R.HOAN,0),
    CONVERT(decimal(28,2),D.TONG_THANH_TOAN)-CONVERT(decimal(28,2),COALESCE(R.HOAN,0)))) T(HOAN,CON_LAI)
WHERE D.MAKH IS NOT NULL;');
EXEC(N'-- Chỉ hai thủ tục đọc được cấp quyền. Mỗi khách có một hồ sơ.
CREATE OR ALTER VIEW dbo.vw_KhachHangQuanLy AS
SELECT K.MAKH,K.HOTEN,K.SDT,K.EMAIL,K.TRANGTHAI,K.TAO_TAI_QUAY,
       V.HANG,V.SO_DON,V.CHI_TIEU,V.LAN_CUOI,V.MOC_DON,V.MOC_TIEN,
       COALESCE(V.NAM,YEAR(DATEADD(HOUR,7,SYSUTCDATETIME()))) AS NAM
FROM dbo.KHACH_HANG K LEFT JOIN dbo.vw_HoiVien V ON V.MAKH=K.MAKH;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_DanhSachKhachHang
    @TuKhoa NVARCHAR(254)=N'''', @Hang INT=0, @SapXep VARCHAR(10)=''recent'',
    @BoQua INT=0, @Lay INT=20
AS
BEGIN
    SET NOCOUNT ON;
    IF @Hang NOT BETWEEN 0 AND 4 OR @BoQua<0 OR @Lay NOT BETWEEN 1 AND 50
        OR @SapXep NOT IN (''recent'',''spend'',''orders'',''name'')
        THROW 51820,N''Bộ lọc khách hàng không hợp lệ.'',1;
    SET @TuKhoa=LTRIM(RTRIM(@TuKhoa));
    DECLARE @SDT NVARCHAR(254)=REPLACE(REPLACE(REPLACE(@TuKhoa,'' '',''''),''-'',''''),''.'','''');
    IF LEFT(@SDT,3)=''+84'' SET @SDT=STUFF(@SDT,1,3,''0'');
    IF @SDT=N'''' OR @SDT LIKE ''%[^0-9]%'' SET @SDT=NULL;

    SELECT K.*, COUNT_BIG(*) OVER() AS TONG
    FROM dbo.vw_KhachHangQuanLy K
    WHERE (@Hang=0 OR K.HANG=@Hang) AND (@TuKhoa=N''''
        OR CHARINDEX(@TuKhoa,K.HOTEN COLLATE Vietnamese_CI_AI)>0
        OR CHARINDEX(@TuKhoa,K.MAKH)>0 OR CHARINDEX(@TuKhoa,K.EMAIL)>0
        OR CHARINDEX(@TuKhoa,K.SDT)>0 OR CHARINDEX(@SDT,REPLACE(K.SDT,''+84'',''0''))>0
        OR EXISTS (SELECT 1 FROM dbo.LICH_SU_GOP_KHACH L WHERE L.MAKH=K.MAKH AND CHARINDEX(@TuKhoa,L.MA_CU)>0))
    ORDER BY CASE WHEN @SapXep=''recent'' THEN K.LAN_CUOI END DESC,
             CASE WHEN @SapXep=''spend'' THEN K.CHI_TIEU END DESC,
             CASE WHEN @SapXep=''orders'' THEN K.SO_DON END DESC,
             K.HOTEN COLLATE Vietnamese_CI_AS, K.MAKH
    OFFSET @BoQua ROWS FETCH NEXT @Lay ROWS ONLY;
END;');
EXEC(N'CREATE OR ALTER PROCEDURE dbo.sp_LichSuMuaHangKhach
    @MaKH VARCHAR(20), @Kenh VARCHAR(10)=''all'', @TinhHang BIT=0, @BoQua INT=0, @Lay INT=10
AS
BEGIN
    SET NOCOUNT ON;
    IF @Kenh NOT IN (''all'',''online'',''pos'') OR @BoQua<0 OR @Lay NOT BETWEEN 1 AND 50
        THROW 51821,N''Bộ lọc lịch sử mua hàng không hợp lệ.'',1;

    DECLARE @Khach VARCHAR(20), @UTC datetime2(3)=SYSUTCDATETIME();
    SELECT @Khach=MAKH FROM dbo.LICH_SU_GOP_KHACH WHERE MA_CU=@MaKH;
    SET @Khach=COALESCE(@Khach,@MaKH);
    DECLARE @DauNam DATE=DATEFROMPARTS(YEAR(DATEADD(HOUR,7,@UTC)),1,1);
    SELECT * FROM dbo.vw_KhachHangQuanLy WHERE MAKH=@Khach;
    IF @@ROWCOUNT=0 RETURN;

    -- Xếp theo thời điểm mua. Riêng điều kiện xét hạng Shop dùng ngày giao như vw_HoiVien.
    ;WITH Mua AS (
        SELECT ''online'' AS KENH,D.MADH AS MA,DATEADD(HOUR,7,D.NGAYDAT) AS NGAY,
               COALESCE(R.TRANGTHAI,D.TRANGTHAI) AS TRANGTHAI,
               COALESCE(R.THANH_TOAN,D.TRANGTHAI_THANH_TOAN) AS THANH_TOAN,
               T.TONG_THANH_TOAN AS TONG_TIEN,T.TIEN_GIAM AS GIAM,D.PHI_VAN_CHUYEN AS PHI,
               COALESCE(H.SO_TIEN,0) AS HOAN,DATEADD(HOUR,7,G.GIAO_UTC) AS NGAY_GIAO,
               CASE WHEN G.GIAO_UTC>=DATEADD(HOUR,-7,CONVERT(datetime2,@DauNam)) AND G.GIAO_UTC<=@UTC
                       AND D.TRANGTHAI_THANH_TOAN IN (''THANH_CONG'',''COD_DA_THU'')
                       AND B.MADH IS NULL AND H.MADH IS NULL
                    THEN T.TIEN_HANG-T.TIEN_GIAM END AS XET_HANG
        FROM dbo.DON_HANG_ONLINE D
        JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH=D.MADH
        LEFT JOIN dbo.vw_DonGiaoBaoCao G ON G.MADH=D.MADH
        LEFT JOIN dbo.vw_TrangThaiTraOnline R ON R.MADH=D.MADH
        LEFT JOIN dbo.BIEN_BAN_TRA_ONLINE B ON B.MADH=D.MADH
        LEFT JOIN dbo.HOAN_TIEN_ONLINE H ON H.MADH=D.MADH
        WHERE D.MAKH=@Khach AND @Kenh IN (''all'',''online'')
        UNION ALL
        SELECT ''pos'',D.MAHD,D.NGAYLAP,D.TRANGTHAI,D.PHUONG_THUC,
               D.TONG_THANH_TOAN,D.TIEN_GIAM,0,D.HOAN,NULL,
               CASE WHEN D.TRANGTHAI<>''DA_HUY'' AND D.CON_LAI>0 AND D.NGAYLAP>=@DauNam
                        AND D.NGAYLAP<=CONVERT(datetime,DATEADD(HOUR,7,@UTC)) THEN D.CON_LAI END
        FROM dbo.vw_HoaDonHoiVien D
        WHERE D.MAKH=@Khach AND @Kenh IN (''all'',''pos'')
    ), Trang AS (
        SELECT *,COUNT_BIG(*) OVER() AS TONG
        FROM Mua WHERE @TinhHang=0 OR XET_HANG IS NOT NULL
        ORDER BY NGAY DESC,KENH,MA DESC OFFSET @BoQua ROWS FETCH NEXT @Lay ROWS ONLY
    )
    SELECT P.*,CASE WHEN P.KENH=''online'' THEN (
        SELECT C.MASP AS code,C.TENSP_TAI_THOI_DIEM_DAT AS name,C.SOLUONG AS quantity,
               C.DONGIA AS price,C.TIEN_GIAM AS discount
        FROM dbo.CHI_TIET_DON_HANG_ONLINE C WHERE C.MADH=P.MA ORDER BY C.MASP FOR JSON PATH
    ) ELSE (
        SELECT C.MASP AS code,S.TENSP AS name,C.SOLUONG AS quantity,C.DONGIA AS price
        FROM dbo.CHI_TIET_HOA_DON C JOIN dbo.SAN_PHAM S ON S.MASP=C.MASP
        WHERE C.MAHD=P.MA ORDER BY C.MASP FOR JSON PATH
    ) END AS MAT_HANG
    FROM Trang P ORDER BY P.NGAY DESC,P.KENH,P.MA DESC;
END;');
EXEC(N'GRANT EXECUTE ON dbo.sp_DanhSachKhachHang TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_LichSuMuaHangKhach TO rl_QuanLy;');
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE()<>0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
