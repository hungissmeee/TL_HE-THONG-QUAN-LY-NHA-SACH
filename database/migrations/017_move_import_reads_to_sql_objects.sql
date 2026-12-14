/*
    Migration 017 - Chuyển truy vấn đọc phiếu nhập và kiểm tra lịch sử kho.
    Chạy sau migration 016_move_return_reads_to_sql_objects.sql.
    Các thủ tục dùng CREATE OR ALTER nên có thể chạy lại an toàn.
*/
USE CSDLQLNHASACH;
GO

CREATE OR ALTER PROCEDURE dbo.sp_NhanVienLapPhieuNhap
    @MANV VARCHAR(20),
    @LaAdmin BIT = 0
AS
BEGIN
    SET NOCOUNT ON;

    IF @LaAdmin = 1
    BEGIN
        SELECT
            NV.MANV,
            CASE
                WHEN NV.MANV IS NULL THEN N'Admin'
                ELSE COALESCE(NV.TENNV, NV.MANV)
            END AS TENNV,
            CASE
                WHEN NV.MANV IS NULL THEN N'Quản lý'
                ELSE COALESCE(NV.VAITRO, N'')
            END AS VAITRO
        FROM (VALUES (1)) AS V(N)
        LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = @MANV;
        RETURN;
    END;

    SELECT MANV, TENNV, VAITRO
    FROM dbo.NHAN_VIEN
    WHERE MANV = @MANV;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachNhaCungCapChoPhieuNhap
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MANCC, TENNCC
    FROM dbo.NHA_CUNG_CAP
    WHERE ISNULL(IS_DELETED, 0) = 0
    ORDER BY TENNCC, MANCC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_DanhSachPhieuNhap
    @TuNgay DATE,
    @DenNgay DATE,
    @TuKhoa NVARCHAR(100) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
        THROW 51430, N'Khoảng ngày lọc phiếu nhập không hợp lệ.', 1;

    SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');

    SELECT
        V.MAPN, V.NGAYNHAP, V.MANV, V.TENNV,
        V.MANCC, V.TENNCC, V.LOAIPHIEUNHAP,
        V.SHDNCC, V.TONGTRIGIA, ISNULL(V.TRANGTHAI, 1)
    FROM dbo.vw_DanhSachPhieuNhap V
    WHERE V.NGAYNHAP >= @TuNgay
      AND V.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
      AND (
          @TuKhoa IS NULL
          OR V.MAPN LIKE N'%' + @TuKhoa + N'%'
          OR V.SHDNCC LIKE N'%' + @TuKhoa + N'%'
          OR V.MANV LIKE N'%' + @TuKhoa + N'%'
          OR V.TENNV LIKE N'%' + @TuKhoa + N'%'
          OR V.MANCC LIKE N'%' + @TuKhoa + N'%'
          OR V.TENNCC LIKE N'%' + @TuKhoa + N'%'
      )
    ORDER BY V.NGAYNHAP DESC, V.MAPN DESC;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ThongTinPhieuNhap
    @MAPN VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        PN.MAPN, PN.NGAYNHAP, PN.LOAIPHIEUNHAP, PN.SHDNCC,
        PN.TONGTRIGIA, PN.MANV, NV.TENNV, PN.MANCC,
        NCC.TENNCC, NCC.SDT, NCC.DIACHI, NCC.MST, PN.TRANGTHAI
    FROM dbo.PHIEU_NHAP PN
    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PN.MANV
    LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC
    WHERE PN.MAPN = @MAPN;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_ChiTietPhieuNhap
    @MAPN VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT MASP, TENSP, DVT, SOLUONG, DONGIA, VAT
    FROM dbo.vw_ChiTietPhieuNhap
    WHERE MAPN = @MAPN
    ORDER BY TENSP, MASP;
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_KiemTraLichSuKhoSauPhieuNhap
    @MAPN VARCHAR(20),
    @KiemTraDoiTra BIT = 1
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @NgayNhap DATETIME;
    SELECT @NgayNhap = NGAYNHAP
    FROM dbo.PHIEU_NHAP
    WHERE MAPN = @MAPN;

    IF @NgayNhap IS NULL
        THROW 51431, N'Không tìm thấy phiếu nhập để kiểm tra lịch sử kho.', 1;

    SELECT
        CT.MASP,
        CAST(
            CASE
                WHEN EXISTS (
                    SELECT 1
                    FROM dbo.PHIEU_NHAP PN
                    INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT_PN
                        ON CT_PN.MAPN = PN.MAPN
                    WHERE PN.MAPN <> @MAPN
                      AND ISNULL(PN.TRANGTHAI, 1) = 1
                      AND CT_PN.MASP = CT.MASP
                      AND PN.NGAYNHAP > @NgayNhap
                )
                OR EXISTS (
                    SELECT 1
                    FROM dbo.HOA_DON HD
                    INNER JOIN dbo.CHI_TIET_HOA_DON CT_HD
                        ON CT_HD.MAHD = HD.MAHD
                    WHERE ISNULL(HD.TRANGTHAI, 0) = 1
                      AND CT_HD.MASP = CT.MASP
                      AND HD.NGAYLAP > @NgayNhap
                )
                OR (
                    @KiemTraDoiTra = 1
                    AND EXISTS (
                        SELECT 1
                        FROM dbo.PHIEU_DOI_TRA PDT
                        INNER JOIN dbo.CHI_TIET_DOI_TRA CT_DT
                            ON CT_DT.MAPDT = PDT.MAPDT
                        WHERE CT_DT.MASP = CT.MASP
                          AND PDT.NGAY_DOI_TRA > @NgayNhap
                          AND (
                              ISNULL(CT_DT.TINHTRANGHANG, 0) = 1
                              OR ISNULL(CT_DT.HINH_THUC_XU_LY, 0) = 1
                          )
                    )
                )
                THEN 1 ELSE 0
            END AS BIT
        ) AS HAS_LATER_MOVEMENT
    FROM dbo.CHI_TIET_PHIEU_NHAP CT
    WHERE CT.MAPN = @MAPN
    ORDER BY CT.MASP;
END;
GO

-- Quyền đọc phiếu nhập và lịch sử biến động kho.
GRANT EXECUTE ON dbo.sp_NhanVienLapPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_NhanVienLapPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_NhanVienLapPhieuNhap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCapChoPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachNhaCungCapChoPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_DanhSachPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_DanhSachPhieuNhap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ThongTinPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ThongTinPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ThongTinPhieuNhap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_ChiTietPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_ChiTietPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_ChiTietPhieuNhap TO rl_KeToan;
GRANT EXECUTE ON dbo.sp_KiemTraLichSuKhoSauPhieuNhap TO rl_QuanLy;
GRANT EXECUTE ON dbo.sp_KiemTraLichSuKhoSauPhieuNhap TO rl_NhanVienKho;
GRANT EXECUTE ON dbo.sp_KiemTraLichSuKhoSauPhieuNhap TO rl_KeToan;
GO
