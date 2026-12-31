# Chuyển BookHub sang giờ Việt Nam (GMT+7)

Bản cài mới bằng [database/script.sql](../database/script.sql) đã dùng GMT+7. Với CSDL đang dùng, hãy nâng cấp **trước khi chạy API và các tác vụ nền mới**. Không chạy lại bộ cài trên CSDL cũ.

## Kiểm tra trước khi nâng cấp

Tệp nâng cấp áp dụng cho cấu trúc BookHub ở phiên bản `edf1ad7` với 62 bảng. Bản này lưu đơn Shop, giao dịch VNPAY của cả hai kênh, phiên đăng nhập, mã xác thực, vận chuyển, chat và bình chọn theo UTC. Hóa đơn, phiếu nhập, xuất, đổi trả tại quầy dùng giờ máy chủ SQL. Lịch ca và khuyến mãi đã dùng giờ Việt Nam.

**Đối chiếu một vài hóa đơn và phiếu kho cũ với giờ thực tế.** Nếu máy chủ quầy trước đây chạy theo múi giờ khác Việt Nam hoặc đã có đợt chuyển đổi thủ công, cần xác định riêng các dòng bị lệch trước khi chạy. Các cột không có thông tin múi giờ nên không thể tự phân biệt hai trường hợp này.

## Nâng cấp bằng SSMS

1. Dừng API, worker và các tiến trình khác có thể ghi CSDL. Sao lưu đầy đủ, thử khôi phục trên máy riêng và kiểm tra dung lượng nhật ký giao dịch.
2. Dùng tệp `ChuyenGioVietNam.sql` đi kèm, hoặc tạo từ thư mục dự án bằng `python -m scripts.export_timezone_update`. Lệnh Python chỉ tạo tệp.
3. Mở cửa sổ mới trong SSMS bằng tài khoản quản trị. **Chọn đúng CSDL** rồi chạy toàn bộ tệp. Thử trên bản sao trước khi áp dụng cho CSDL đang dùng. Tệp không tự chuyển sang CSDL khác.
4. Kiểm tra kết quả bằng truy vấn dưới đây. Đối chiếu giờ với một hóa đơn và một đơn Shop đã biết. Hạn giữ hàng phải giữ nguyên khoảng cách với lúc tạo.
5. Cập nhật API, Admin và Shop cùng phiên bản. Chạy lại theo [hướng dẫn khởi động](../README.md#71-chạy-trên-máy-cá-nhân), kiểm tra `/api/v1/health/ready` và xem báo cáo hai kênh ở ngày vừa đối chiếu.

```sql
SELECT DB_NAME() AS CSDL, CONVERT(nvarchar(32), value) AS MUI_GIO,
       DATEADD(HOUR, 7, SYSUTCDATETIME()) AS GIO_VIET_NAM
FROM sys.extended_properties WHERE class=0 AND name=N'BookHub.TimeZone';

SELECT TOP (5) MADH, NGAYDAT, HAN_GIU FROM dbo.DON_HANG_ONLINE ORDER BY NGAYDAT DESC;
SELECT TOP (5) MAHD, NGAYLAP FROM dbo.HOA_DON ORDER BY NGAYLAP DESC;
```

Kết quả đầu tiên phải có một dòng với `MUI_GIO` bằng `+07:00`. API kiểm tra dấu này trước khi khởi động worker để tránh hủy sớm các đơn đang giữ hàng.

## Phạm vi và khôi phục

- Tệp nâng cấp kiểm tra 28 giá trị mặc định cũ và thay 63 định nghĩa SQL từ bộ cài. Nếu có thủ tục, hàm hoặc view tùy biến, đối chiếu danh sách `MODULES` trong [mã tạo tệp](../scripts/export_timezone_update.py) trước khi chạy.
- Tệp cộng 7 giờ cho 49 cột `DATETIME2` trước đây dùng UTC. Các giá trị `NULL` giữ nguyên. Hai cột `DATETIMEOFFSET` của GHN chuyển về `+07:00` bằng `SWITCHOFFSET` để giữ đúng thời điểm. Giờ quầy và ngày sản xuất không bị dịch.
- Dữ liệu, định nghĩa SQL và dấu `BookHub.TimeZone` cùng nằm trong một giao dịch. Nếu gặp lỗi, kiểm tra thông báo trong SSMS và chỉ chạy lại sau khi xử lý nguyên nhân. Tệp bỏ qua CSDL đã chuyển thành công. Không xóa dấu để chạy lại.
- Nếu cần quay lại sau khi nâng cấp thành công, dừng ghi dữ liệu và khôi phục bản sao lưu cùng phiên bản mã nguồn cũ. Đối soát các giao dịch phát sinh sau bản sao lưu trước khi thay thế CSDL.

## Quy ước khi phát triển

SQL Server ghi giờ Việt Nam vào `DATETIME` và `DATETIME2`. Chỉ cộng 7 giờ khi lấy giờ từ đồng hồ UTC của SQL Server. Lọc theo ngày bằng khoảng từ 00:00 ngày đầu đến trước 00:00 ngày sau ngày cuối. Ví dụ, đơn lúc 17:15 UTC ngày 31/12/2026 thuộc ngày 01/01/2027 lúc 00:15 tại Việt Nam.

API trả mốc sự kiện theo ISO 8601 với `+07:00`. Biểu mẫu ca làm và khuyến mãi nhập giờ Việt Nam. Ngày thuần túy như ngày sản xuất giữ dạng ngày. VNPAY dùng chuỗi giờ Việt Nam theo định dạng của cổng thanh toán. Thời lượng, thời điểm Unix và bộ đếm thời gian trôi qua giữ nguyên để bảo toàn hạn sử dụng.
