"""Generate a single transactional SSMS upgrade for BookHub's mixed UTC/POS schema."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Freeze the legacy inventory. Future DATETIME2 columns must never be shifted implicitly.
UTC_COLUMNS = {
    "SAN_PHAM": ("NGAY_CAP_NHAT_WEB",),
    "KHACH_HANG": ("LAN_DANG_NHAP_CUOI", "NGAYTAO", "NGAYCAPNHAT"),
    "LICH_SU_GOP_KHACH": ("NGAY_GOP",),
    "ANH_SAN_PHAM": ("NGAYTAO",),
    "DIA_CHI_KHACH_HANG": ("NGAYTAO",),
    "GIO_HANG": ("NGAYTAO", "NGAYCAPNHAT"),
    "CHI_TIET_GIO_HANG": ("NGAYCAPNHAT",),
    "DON_HANG_ONLINE": ("NGAYDAT", "HAN_GIU", "NGAY_NHAP_LAI", "NGAYCAPNHAT"),
    "LICH_SU_DON_HANG": ("NGAYCAPNHAT",),
    "YEU_CAU_HUY_DON": ("NGAY_YEU_CAU",),
    "YEU_CAU_TRA_HANG_ONLINE": ("NGAY_YEU_CAU", "NGAY_DUYET"),
    "TIN_NHAN_HO_TRO": ("NGAY_GUI",),
    "GIU_HANG_DON_HANG": ("NGAYTAO", "NGAYCAPNHAT"),
    "GIAO_DICH_THANH_TOAN": ("HAN_GIU", "NGAYTAO", "NGAYCAPNHAT"),
    "VAN_DON": ("NGAYTAO", "NGAY_GIAO_THANH_CONG"),
    "LICH_SU_VAN_DON": ("NGAYCAPNHAT",),
    "GHN_VAN_DON": ("DONG_BO_LAN_CUOI", "TU_CHOI_HUY_LAN_CUOI"),
    "GHN_TRA_HANG": ("NGAY_GUI", "DONG_BO_LAN_CUOI"),
    "GUI_TRA_HANG_ONLINE": ("NGAY_BAO", "NGAY_NHAN"),
    "BIEN_BAN_TRA_ONLINE": ("NGAY_KIEM",),
    "HOAN_TIEN_ONLINE": ("NGAY_HOAN",),
    "BOOKHUB_WEB_SESSION": ("CREATED_AT", "LAST_SEEN_AT", "EXPIRES_AT"),
    "BOOKHUB_CUSTOMER_AUTH_TOKEN": ("NGAY_TAO", "NGAY_HET_HAN", "NGAY_SU_DUNG"),
    "BOOKHUB_STOREFRONT_SESSION": ("CREATED_AT", "LAST_SEEN_AT", "EXPIRES_AT"),
    "BINH_CHON_SACH": ("NGAY_TAO", "HAN_VONG", "KET_THUC"),
    "PHIEU_BINH_CHON": ("NGAY_CHON",),
    "VONG_BINH_CHON": ("BAT_DAU",),
}
GHN_TABLES = ("GHN_VAN_DON", "GHN_TRA_HANG")

# Keep changes to existing installations scoped to the affected modules.
MODULES = (
    "sp_LapYeuCauTraHangOnline",
    "sp_DuyetTraHangOnline",
    "sp_GhiNhanGuiTra",
    "sp_DatLayHangTra",
    "sp_LuuVanDonTra",
    "sp_DongBoVanDonTra",
    "sp_MoPhongVanDonTra",
    "vw_ViecCanXuLyDonOnline",
    "vw_SoLuongGiuOnline",
    "vw_GiaKhuyenMaiShop",
    "vw_HoiVien",
    "vw_TuoiTonKho",
    "vw_DanhSachKhuyenMai",
    "sp_TraVoucherShop",
    "sp_TaoHoaDon",
    "sp_GiaoDichVnpayQuay",
    "sp_IpnVnpayQuay",
    "sp_BaoCaoVnpayQuay",
    "sp_TaoPhieuNhap",
    "sp_HuyPhieuXuat",
    "fn_BienDongSauNhap",
    "sp_TaoPhieuDoiTra",
    "sp_DangKyCa",
    "sp_ChotCa",
    "sp_XoaCa",
    "sp_TaoKhuyenMai",
    "sp_LuuSanPham",
    "vw_DonGiaoBaoCao",
    "fn_DonGiaoTrongKy",
    "fn_ChungTuShop",
    "sp_BaoCaoDoanhSoSanPham",
    "sp_BaoCaoKhuyenMai",
    "sp_BaoCaoChiTietDoiTra",
    "sp_NhapLaiDonOnline",
    "vw_BienDongKho",
    "fn_BanRongSanPham",
    "fn_TongHopBanHang",
    "sp_BaoCaoFlashSale",
    "sp_BaoCaoHieuQuaVoucher",
    "sp_BaoCaoBanTheoKenh",
    "sp_BaoCaoHangBanChay",
    "sp_BaoCaoDonHuyOnline",
    "sp_BaoCaoTraHangOnline",
    "sp_HuyDonHangOnline_KhachHang",
    "sp_CapNhatHoSoKhachHang",
    "sp_GhiNhanDangNhapKhachHang",
    "sp_DoiMatKhauKhachHang",
    "sp_TaoTokenKhachHang",
    "sp_DangKyKhachHang",
    "sp_XacThucEmailKhachHang",
    "sp_DatLaiMatKhauKhachHang",
    "sp_BoYeuCauHuyDon",
    "sp_ChotHuyDonOnline",
    "sp_DongBoGHN",
    "sp_MoBinhChonSach",
    "sp_BinhChonSach",
    "sp_ChuyenVongBinhChon",
    "sp_DongBinhChonSach",
    "sp_XemBinhChonSach",
    "vw_NhanShop",
    "vw_KhachHangQuanLy",
    "sp_LichSuMuaHangKhach",
    "sp_LichSuDonShop",
)

_START = """-- BookHub GMT+7. Dừng API và các worker, sao lưu rồi chọn đúng CSDL trong SSMS.
-- Chạy toàn bộ tệp. Dữ liệu DATETIME tại quầy phải đang dùng giờ Việt Nam.
IF @@TRANCOUNT <> 0 OR DB_ID() <= 4 OR OBJECT_ID(N'dbo.DON_HANG_ONLINE', N'U') IS NULL
    THROW 54040, N'Chọn đúng CSDL BookHub và mở cửa sổ truy vấn mới.', 1;
SET NOCOUNT ON;
SET IMPLICIT_TRANSACTIONS OFF;
SET XACT_ABORT ON;
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;

BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @lock INT;
    EXEC @lock = sys.sp_getapplock @Resource=N'BookHub.TimeZone',
         @LockMode='Exclusive', @LockOwner='Transaction', @LockTimeout=10000;
    IF @lock < 0 THROW 54041, N'Không lấy được khóa chuyển múi giờ.', 1;
    IF EXISTS (SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'BookHub.TimeZone')
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'BookHub.TimeZone'
                      AND CONVERT(nvarchar(32), value)=N'+07:00')
            THROW 54042, N'CSDL có cấu hình múi giờ khác. Hãy kiểm tra lại.', 1;
        COMMIT TRANSACTION;
        PRINT N'CSDL đã dùng GMT+7. Không chuyển lại.';
        RETURN;
    END;

    DECLARE @clocks TABLE (tbl sysname, col sysname, old_clock sysname);
    INSERT @clocks VALUES
"""

_DEFAULTS = """
    -- Xác minh các DEFAULT cũ trước khi dịch giờ. Giữ cả tên do SQL Server tự đặt.
    DECLARE @ddl nvarchar(max), @matched int;
    SELECT @matched=COUNT(*), @ddl = STRING_AGG(CONVERT(nvarchar(max), N'ALTER TABLE dbo.') + QUOTENAME(c.tbl)
        + N' DROP CONSTRAINT ' + QUOTENAME(d.name) + N'; ALTER TABLE dbo.' + QUOTENAME(c.tbl)
        + N' ADD CONSTRAINT ' + QUOTENAME(d.name)
        + N' DEFAULT (DATEADD(HOUR, 7, SYSUTCDATETIME())) FOR ' + QUOTENAME(c.col) + N';', NCHAR(10))
    FROM @clocks c
    JOIN sys.default_constraints d ON d.parent_object_id=OBJECT_ID(N'dbo.' + c.tbl, N'U')
        AND COL_NAME(d.parent_object_id,d.parent_column_id)=c.col
        AND LOWER(d.definition)=c.old_clock;
    IF @matched <> (SELECT COUNT(*) FROM @clocks)
        THROW 54043, N'Các DEFAULT thời gian không khớp bản BookHub cũ. Đã dừng.', 1;
    EXEC sys.sp_executesql @ddl;
"""

_END = """
    EXEC sys.sp_addextendedproperty @name=N'BookHub.TimeZone', @value=N'+07:00';
    COMMIT TRANSACTION;
    PRINT N'Đã chuyển BookHub sang GMT+7.';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
"""


def build_update() -> str:
    source = (ROOT / "database" / "script.sql").read_text(encoding="utf-8-sig")
    defaults = []
    for table, body in re.findall(r"CREATE TABLE dbo\.(\w+)\s*\((.*?)\n\);", source, re.S):
        for column in re.findall(
            r"^    (\w+) DATETIME(?:2\(3\))? NOT NULL\s+(?:CONSTRAINT \w+ )?"
            r"DEFAULT \(DATEADD\(HOUR, 7, SYSUTCDATETIME\(\)\)\)", body, re.M
        ):
            if column in UTC_COLUMNS.get(table, ()):
                clock = "(sysutcdatetime())"
            elif (table, column) == ("PHIEU_XUAT", "NGAYXUAT"):
                clock = "(getdate())"
            else:
                continue
            defaults.append(f"        ('{table}', '{column}', '{clock}')")
    if len(defaults) != 28:
        raise ValueError("Cần kiểm tra lại 28 DEFAULT thời gian của bản cũ.")
    parts = [_START + ",\n".join(defaults) + ";", _DEFAULTS]

    # ALTER fails if a module is missing and preserves its existing permissions.
    for name in MODULES:
        pattern = rf"^CREATE OR (ALTER (?:VIEW|FUNCTION|PROCEDURE) dbo\.{name}\b.*?)(?=^GO[ \t]*$)"
        definition, = re.findall(pattern, source, re.M | re.S)
        parts.append("    EXEC sys.sp_executesql N'" + definition.strip().replace("'", "''") + "';")

    for table, columns in UTC_COLUMNS.items():
        assignments = [f"{col}=DATEADD(HOUR, 7, {col})" for col in columns]
        if table in GHN_TABLES:
            assignments.append("CAP_NHAT_GHN=SWITCHOFFSET(CAP_NHAT_GHN, '+07:00')")
        parts.append(f"    UPDATE dbo.{table} SET\n        " + ",\n        ".join(assignments) + ";")
    return "\n".join([*parts, _END])


if __name__ == "__main__":
    output = ROOT / "ChuyenGioVietNam.sql"
    output.write_text(build_update(), encoding="utf-8-sig")
    print(output)
