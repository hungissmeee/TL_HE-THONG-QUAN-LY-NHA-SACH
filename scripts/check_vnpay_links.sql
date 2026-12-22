-- Chỉ đọc. Chọn CSDL BookHub đã nâng cấp thanh toán trong SSMS.
-- Có thể điền một mã đơn, hóa đơn, tham chiếu hoặc mã giao dịch để tra cứu.
DECLARE @Ma VARCHAR(150) = NULL;

-- Hai dòng có KICH_HOAT = 1, DA_KIEM_TRA = 1 khi cả hai khóa ngoại hoạt động.
SELECT OBJECT_NAME(F.parent_object_id) AS BANG_THANH_TOAN,
       COL_NAME(C.parent_object_id, C.parent_column_id) AS COT_THAM_CHIEU,
       OBJECT_NAME(F.referenced_object_id) AS BANG_CHUNG_TU,
       COL_NAME(C.referenced_object_id, C.referenced_column_id) AS COT_CHUNG_TU,
       1 - F.is_disabled AS KICH_HOAT, 1 - F.is_not_trusted AS DA_KIEM_TRA
FROM sys.foreign_keys F
JOIN sys.foreign_key_columns C ON C.constraint_object_id = F.object_id
WHERE F.parent_object_id = OBJECT_ID('dbo.GIAO_DICH_THANH_TOAN')
  AND F.referenced_object_id IN (OBJECT_ID('dbo.DON_HANG_ONLINE'), OBJECT_ID('dbo.HOA_DON'));

-- Quầy chỉ gắn MAHD khi lập hóa đơn thành công. Vẫn liệt kê yêu cầu
-- đang chờ hoặc cần đối soát. Tham chiếu gửi VNPAY của Shop là MATT.
;WITH GiaoDich AS (
    SELECT CASE WHEN G.MADH IS NULL THEN N'Tại quầy' ELSE N'Shop' END AS KENH,
           COALESCE(G.MADH, G.MAHD) AS MA_CHUNG_TU,
           COALESCE(G.THAM_CHIEU, CONVERT(VARCHAR(23), G.MATT)) AS THAM_CHIEU,
           G.MA_GIAO_DICH_NCC AS MA_VNPAY, G.SOTIEN,
           CASE WHEN G.MADH IS NULL AND G.TRANGTHAI='CHO_THANH_TOAN'
                     AND G.HAN_GIU <= SYSUTCDATETIME() THEN 'HET_HAN'
                ELSE G.TRANGTHAI END AS TRANG_THAI_GD,
           COALESCE(D.TRANGTHAI_THANH_TOAN,
               CASE H.TRANGTHAI WHEN 1 THEN 'THANH_CONG' WHEN 0 THEN 'DA_HUY' END) AS TRANG_THAI_CHUNG_TU,
           G.NGAYTAO AS TAO_UTC, G.MATT
    FROM dbo.GIAO_DICH_THANH_TOAN G
    LEFT JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
    LEFT JOIN dbo.HOA_DON H ON H.MAHD = G.MAHD
    WHERE G.PHUONG_THUC='VNPAY'
)
SELECT TOP (100) KENH, MA_CHUNG_TU, THAM_CHIEU, MA_VNPAY, SOTIEN,
       TRANG_THAI_GD, TRANG_THAI_CHUNG_TU, DATEADD(HOUR, 7, TAO_UTC) AS TAO_GIO_VN, MATT
FROM GiaoDich
WHERE @Ma IS NULL OR @Ma IN (MA_CHUNG_TU, THAM_CHIEU, MA_VNPAY)
ORDER BY TAO_UTC DESC, MATT DESC;
