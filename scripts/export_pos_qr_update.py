"""Xuất bản nâng cấp QR tại quầy từ bộ cài chuẩn, không kết nối SQL Server."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build_update():
    source = (ROOT / "database" / "script.sql").read_text(encoding="utf-8-sig")
    parts = ["""-- Chọn đúng CSDL nhà sách GMT+7. Dừng tạo giao dịch tại quầy trước khi chạy.
SET XACT_ABORT ON;
IF @@TRANCOUNT <> 0 THROW 54040, N'Hãy mở cửa sổ truy vấn mới.', 1;
IF NOT EXISTS (SELECT 1 FROM sys.extended_properties WHERE class=0 AND name=N'BookHub.TimeZone'
               AND CONVERT(nvarchar(32),value)=N'+07:00')
    OR COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','MAKH_QUAY') IS NULL
    OR OBJECT_ID(N'dbo.fn_MoiTruongGHN') IS NULL
    OR OBJECT_ID(N'dbo.sp_TaoHoaDon',N'P') IS NULL
    OR OBJECT_ID(N'dbo.sp_IpnVnpayQuay',N'P') IS NULL
    THROW 54041, N'CSDL không đúng phiên bản BookHub.', 1;
BEGIN TRY
    BEGIN TRANSACTION;
    IF EXISTS (SELECT 1 FROM dbo.vw_VnpayQuay WITH (UPDLOCK,HOLDLOCK)
               WHERE TRANGTHAI='CHO_THANH_TOAN' AND HAN_GIU>DATEADD(HOUR,7,SYSUTCDATETIME()))
        THROW 54042, N'Còn giao dịch tại quầy đang chờ. Hãy chờ hoàn tất hoặc hết hạn.', 1;
    IF COL_LENGTH('dbo.GIAO_DICH_THANH_TOAN','QR_BAT_DAU') IS NULL
        ALTER TABLE dbo.GIAO_DICH_THANH_TOAN ADD QR_BAT_DAU DATETIME2(3) NULL, QR_NOI_DUNG VARCHAR(200) NULL;"""]
    for name in ("sp_TaoHoaDon", "sp_QrVnpayQuay", "sp_IpnVnpayQuay"):
        definition, = re.findall(rf"^CREATE OR ALTER PROCEDURE dbo\.{name}\b.*?(?=^GO[ \t]*$)",
                                 source, re.MULTILINE | re.DOTALL)
        parts.append("    EXEC sys.sp_executesql N'" + definition.strip().replace("'", "''") + "';")
    parts.append("""    GRANT EXECUTE ON dbo.sp_QrVnpayQuay TO rl_OnlineStoreApi;
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
""")
    return "\n".join(parts)


if __name__ == "__main__":
    print(build_update())
