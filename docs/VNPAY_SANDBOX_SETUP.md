# Thiết lập và nghiệm thu VNPay Sandbox

Tài liệu này áp dụng cho môi trường TEST do đăng ký tại `https://pay.vnpaytest.vn/dev-registration`. Không dùng các khóa TEST cho giao dịch thật.

## 1. Cấu hình ứng dụng

Giữ các URL dưới đây thống nhất ở file `.env` của máy chủ:

```dotenv
BOOKSTORE_VNPAY_PAYMENT_URL=https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html
BOOKSTORE_VNPAY_RETURN_URL=https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

`BOOKSTORE_VNPAY_TMN_CODE` và `BOOKSTORE_VNPAY_HASH_SECRET` phải là cặp khóa TEST được cấp trong email đăng ký. Không ghi hai giá trị này vào Git, log, ảnh chụp hoặc ticket.

Ứng dụng tạo và xác minh chữ ký giao dịch bằng **HMAC-SHA512**; mọi callback chỉ được xử lý sau khi kiểm tra chữ ký, TmnCode, mã giao dịch, nội dung đơn và số tiền.

Return URL và IPN URL có vai trò khác nhau:

- Return URL là trình duyệt khách hàng quay về sau khi thanh toán; chỉ dùng hiển thị kết quả.
- IPN URL là request GET từ máy chủ VNPay đến máy chủ cửa hàng; đây mới là luồng cập nhật trạng thái thanh toán trong SQL Server.

Ứng dụng không thêm `vnp_IpnUrl` vào query thanh toán. IPN URL phải được khai báo riêng trong hệ thống quản lý merchant/SIT TEST của VNPay theo thông tin truy cập được cấp cho tài khoản.

## 2. Khai báo IPN ở VNPay TEST

1. Mở email cấp môi trường TEST và tìm phần **Thông tin truy cập hệ thống quản lý giao dịch** / hướng dẫn cấu hình TEST.
2. Đăng nhập vào đúng hệ thống TEST được nêu trong email. Không dùng tài khoản merchant LIVE.
3. Mở mục cấu hình website/Terminal hoặc mục cấu hình IPN.
4. Đặt IPN URL chính xác thành:

   `https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn`

5. Lưu cấu hình. Theo tài liệu tích hợp PAY của VNPay, IPN dùng GET, yêu cầu SSL; sau khi thiết lập cần gửi lại URL IPN cho VNPay để xác nhận cấu hình.
6. Nếu email đăng ký chỉ có TMN Code, Hash Secret, Payment URL và thẻ test mà không có thông tin đăng nhập hệ thống quản lý giao dịch, liên hệ VNPay qua kênh hỗ trợ ghi trong email để được cấp/hướng dẫn cấu hình IPN cho đúng TMN Code TEST. Không tự đăng ký thêm một merchant khác để thử sửa.

## 3. Kiểm tra tuyến IPN công khai

Sau khi backend và Caddy chạy, dùng PowerShell trên máy ngoài máy chủ:

```powershell
$ipn = "https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn"
$probe = "$ipn?vnp_TxnRef=1&vnp_ResponseCode=00&vnp_TransactionStatus=00&vnp_SecureHash=invalid"
Invoke-RestMethod -Uri $probe -Method Get
```

Kết quả mong đợi là JSON có `RspCode = "97"` và `Message = "Invalid signature"`. Đây là callback giả có chữ ký sai; endpoint chỉ từ chối trước khi truy vấn/cập nhật giao dịch, không thay đổi đơn hàng. Nếu nhận 404/502/503 hoặc lỗi TLS, kiểm tra Caddy, backend và kết nối SQL; không chuyển sang thanh toán thật khi probe chưa trả 97.

## 4. Nghiệm thu một giao dịch TEST

1. Đồng bộ code mới và khởi động lại backend.
2. Tạo một đơn test có tổng tiền hợp lệ với hạn mức Sandbox; chọn VNPay.
3. Thanh toán tại đúng Payment URL TEST bằng thẻ TEST trong email.
4. Sau khi VNPay chuyển trình duyệt về Return URL, kiểm tra log có dòng `VNPay browser Return received`. Dòng này tự nó **không** chứng minh đơn đã thanh toán.
5. Kiểm tra log tiếp theo có `VNPay IPN callback` với `result_code=00`.
6. Mở chi tiết đơn và xác nhận `payment_status = THANH_CONG`; trạng thái đơn vẫn tuân theo quy trình xác nhận/xử lý đơn nội bộ.
7. Kiểm tra callback lặp không ghi nhận thanh toán lần hai; kiểm thử các trường hợp sai chữ ký, sai số tiền và giao dịch bị hủy bằng các bài test tự động trước khi kết luận nghiệm thu.

Không chia sẻ toàn bộ query callback hoặc Hash Secret trong ảnh/log công khai. Nếu Return thành công nhưng không có dòng IPN, giao dịch vẫn có thể nằm ở trạng thái chờ thanh toán; cần hoàn thành cấu hình IPN với VNPay trước, không sửa Return để tự xác nhận tiền.
