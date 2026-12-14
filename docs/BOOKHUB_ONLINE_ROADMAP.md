# BookHub Online – Kế hoạch mở rộng thương mại điện tử

## Mục tiêu

Phát triển thêm kênh bán hàng trực tuyến trên nền tảng quản lý nhà sách hiện có. Hai kênh online và offline dùng chung dữ liệu sản phẩm và tồn kho, nhưng tách biệt nghiệp vụ ghi nhận đơn hàng.

## Nguyên tắc kiến trúc

- Giữ nguyên luồng bán hàng tại quầy: `HOA_DON` và `CHI_TIET_HOA_DON`.
- Đơn khách tự đặt được lưu trong `DON_HANG_ONLINE`, không yêu cầu nhân viên hoặc ca làm việc tại thời điểm tạo đơn.
- Cho phép guest checkout: `MAKH` trong đơn hàng có thể NULL; thông tin người nhận và địa chỉ vẫn phải được lưu trực tiếp trên đơn hàng.
- Nhân viên đăng nhập bằng SQL Login riêng của hệ thống quản trị; khách hàng đăng ký/đăng nhập bằng email và mật khẩu băm lưu trực tiếp trong `KHACH_HANG`. Tài khoản SQL dịch vụ storefront chỉ là danh tính kỹ thuật giới hạn quyền `rl_OnlineStoreApi`, không phải tài khoản khách hàng.
- Backend phải tự tính lại giá, khuyến mãi, phí vận chuyển và số tiền thanh toán; không tin số tiền từ frontend.
- Tạo đơn, kiểm tra tồn khả dụng và giữ hàng phải được thực hiện nguyên tử trong transaction SQL.
- Dữ liệu thẻ/ CVV không được lưu trong cơ sở dữ liệu nhà sách.
- Mốc thời gian mới lưu UTC; UI chuyển sang múi giờ hiển thị phù hợp.

## Phạm vi theo từng bước

### Bước 1 – Nền tảng dữ liệu (migration 027)

Đã tạo schema bổ sung cho:
- Thông tin hiển thị online và ảnh sản phẩm.
- Hồ sơ khách hàng, thông tin đăng nhập trong `KHACH_HANG` và địa chỉ giao hàng.
- Giỏ hàng có tài khoản hoặc khách vãng lai.
- Đơn hàng, chi tiết chụp giá/tên/VAT và lịch sử trạng thái.
- Giữ hàng theo từng dòng đơn hàng.
- Giao dịch thanh toán và vận đơn có lịch sử tracking.

Migration không chỉnh sửa bảng hóa đơn tại quầy. Bước này tạo cấu trúc dữ liệu; chưa triển khai API hoặc tự động trừ tồn.

### Bước 2 – Backend nền tảng

- Tạo xác thực khách hàng độc lập với xác thực SQL Login nhân viên.
- API công khai đọc danh mục và chi tiết sản phẩm đang bật hiển thị online.
- API tài khoản, địa chỉ và giỏ hàng.
- API tạo đơn guest/customer bằng transaction và khóa phù hợp để tránh oversell.
- Stored Procedure quản lý giữ hàng, xác nhận đơn, hủy đơn và giải phóng hàng hết hạn.
- Không cho client truyền giá cuối cùng làm căn cứ ghi đơn.

### Bước 3 – Website cửa hàng

- Trang chủ, danh mục, tìm kiếm, lọc, sắp xếp.
- Trang chi tiết sản phẩm và ảnh.
- Giỏ hàng, checkout, guest checkout.
- Theo dõi đơn hàng bằng tài khoản hoặc mã đơn + thông tin xác minh.

### Bước 4 – Quản trị đơn online

- Danh sách và chi tiết đơn hàng.
- Xác nhận, chuẩn bị, giao hàng, hủy đơn.
- Quản lý vận đơn và tracking.
- Quyền riêng cho nhân viên xử lý đơn online.

### Bước 5 – Thanh toán và hậu mãi

- COD trước, sau đó tích hợp cổng thanh toán qua redirect/webhook có xác minh chữ ký.
- Hủy, hoàn tiền, yêu cầu đổi trả online.
- Đánh giá, yêu thích, voucher và báo cáo đa kênh.

## Quy tắc tồn kho cần giữ

`SL khả dụng = SAN_PHAM.SLTON - tổng số lượng giữ còn hiệu lực`

- Giữ hàng không làm giảm `SAN_PHAM.SLTON`.
- Chỉ một quy trình SQL nguyên tử được phép tạo giữ hàng sau khi xác minh tồn khả dụng.
- Khi đơn bị hủy/hết hạn, giữ hàng được giải phóng đúng một lần.
- Khi xuất hàng, cập nhật tồn kho và trạng thái giữ hàng trong cùng transaction.
- Không dùng đồng thời trigger trừ tồn của hóa đơn offline để trừ tồn của đơn online.

## Kiểm thử và triển khai

Migration 027 có kiểm thử tĩnh trong `tests/test_bookhub_online_schema.py`. Kiểm thử này xác nhận hợp đồng DDL, không thay thế việc chạy migration trên SQL Server thật. Trước khi triển khai dữ liệu thật cần backup, chạy trên database staging, kiểm tra các FK/index và kiểm thử cạnh tranh giữ hàng.
