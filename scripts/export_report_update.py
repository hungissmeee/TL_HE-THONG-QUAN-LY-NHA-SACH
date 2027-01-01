"""Xuất bản cập nhật báo cáo và quầy từ định nghĩa chuẩn, không kết nối SQL Server."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OBJECTS = (
    "vw_NhanShop", "fn_ChungTuShop", "fn_TongHopBanHang",
    "fn_DongBaoCaoBanHangNgay", "sp_BaoCaoBanHangNgay", "sp_BaoCaoDoanhSoNhanVien", "sp_BaoCaoDoanhSoSanPham",
    "sp_BaoCaoKhuyenMai", "sp_BaoCaoChiTietDoiTra",
    "fn_BanRongSanPham", "sp_BanRongTheoGio", "fn_KeHoachNhapHang", "sp_DeXuatNhapHang", "sp_CanhBaoTonKho",
    "fn_DongBaoCaoTonKho", "sp_BaoCaoTonKho",
    "fn_DongBaoCaoBienDongKho", "sp_BaoCaoBienDongKho",
    "sp_ThongKeDoanhThu", "sp_BaoCaoDoanhSoTheoKy", "sp_BaoCaoDongTien",
    "sp_BaoCaoLoiNhuanThucTe", "sp_BaoCaoBanTheoKenh", "sp_BaoCaoHangBanChay",
    "sp_GoiYSoDienThoaiTaiQuay", "sp_ChotCa",
)


def build_update():
    source = (ROOT / "database" / "script.sql").read_text(encoding="utf-8-sig")
    batches = ["""-- Chọn đúng CSDL nhà sách đang dùng trong SSMS trước khi chạy.
SET XACT_ABORT ON;
IF @@TRANCOUNT <> 0 THROW 54032, N'Hãy mở cửa sổ truy vấn mới.', 1;
IF NOT EXISTS (SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'BookHub.TimeZone'
               AND CONVERT(nvarchar(32), value)=N'+07:00')
    THROW 54035, N'Hãy chuyển CSDL sang GMT+7 bằng ChuyenGioVietNam.sql trước.', 1;
IF OBJECT_ID(N'dbo.vw_NhanShop', N'V') IS NULL
    OR OBJECT_ID(N'dbo.sp_HoiVienTaiQuay', N'P') IS NULL
    OR OBJECT_ID(N'dbo.vw_TuoiTonKho', N'V') IS NULL
    OR OBJECT_ID(N'dbo.sp_DeXuatNhapHang', N'P') IS NULL
    THROW 54033, N'CSDL chưa có đủ cấu trúc báo cáo và hội viên.', 1;

IF OBJECT_ID(N'dbo.sp_ChotCa', N'P') IS NULL
    OR OBJECT_ID(N'dbo.vw_ThongTinCaLamViec', N'V') IS NULL
    OR DATABASE_PRINCIPAL_ID(N'rl_QuanLy') IS NULL
    OR DATABASE_PRINCIPAL_ID(N'rl_KeToan') IS NULL
    THROW 54034, N'CSDL chưa có đủ cấu trúc ca làm việc.', 1;

BEGIN TRY
    BEGIN TRANSACTION;"""]
    for name in OBJECTS:
        pattern = rf"^CREATE OR ALTER (?:FUNCTION|PROCEDURE|VIEW) dbo\.{name}\b.*?(?=^GO[ \t]*$)"
        definitions = re.findall(pattern, source, re.MULTILINE | re.DOTALL)
        if len(definitions) != 1:
            raise ValueError(f"Không xác định được định nghĩa duy nhất của {name}.")
        # Each CREATE OR ALTER needs its own batch, inside the same transaction.
        definition = definitions[0].strip().replace("'", "''")
        batches.append(f"    EXEC sys.sp_executesql N'{definition}';")
    for name in ("sp_BanRongTheoGio", "sp_CanhBaoTonKho", "sp_GoiYSoDienThoaiTaiQuay", "sp_ChotCa"):
        grant, = re.findall(rf"^GRANT EXECUTE ON dbo\.{name} TO [^;]+;", source, re.MULTILINE)
        batches.append("    " + grant)
    batches.append("""    COMMIT TRANSACTION;
    PRINT N'Đã cập nhật báo cáo, cảnh báo tồn kho, gợi ý hội viên và quyền chốt ca.';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
""")
    return "\n".join(batches)


if __name__ == "__main__":
    output = ROOT / "CapNhatBaoCaoVaQuay.sql"
    output.write_text(build_update(), encoding="utf-8-sig")
    print(output)
