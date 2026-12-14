# Cấu hình VNPay Sandbox cho BookHub Online

BookHub sử dụng Caddy để phục vụ Shop qua HTTPS. Cả Return URL và IPN URL đều sử dụng cùng hostname TLS; Return URL là luồng trình duyệt, còn IPN là callback server-to-server quyết định việc cập nhật trạng thái giao dịch.

## 1. Sơ đồ địa chỉ

- Shop: `https://hungissmeee.ddns.net`, Caddy nhận TCP 80/443.
- Admin: `http://IP-LAN:12345`, chỉ truy cập trong mạng LAN.
- FastAPI: `http://127.0.0.1:8000`, không mở trực tiếp ra Internet.
- VNPay Payment URL: HTTPS của VNPay.
- Return URL: `https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/return`.
- IPN URL: `https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn`.

Caddy tự xin và gia hạn chứng chỉ cho hostname khi DNS trỏ đúng IP WAN và TCP 80/443 có thể truy cập công khai. Không cần tự quản lý chứng chỉ. Xem [Caddy Automatic HTTPS](https://caddyserver.com/docs/automatic-https).

## 2. Cấu hình file .env

Giữ file `.env` tại thư mục gốc. Không commit file này và không gửi TMN Code/Hash Secret cho người khác.

```dotenv
BOOKSTORE_STOREFRONT_URL=https://hungissmeee.ddns.net

BOOKSTORE_VNPAY_TMN_CODE=YOUR_TMN_CODE
BOOKSTORE_VNPAY_HASH_SECRET=YOUR_HASH_SECRET
BOOKSTORE_VNPAY_PAYMENT_URL=https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html
BOOKSTORE_VNPAY_RETURN_URL=https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

Caddy chuyển tiếp đường dẫn `/api/*` trực tiếp đến FastAPI tại `127.0.0.1:8000`. Không mở port 8000 hoặc SQL Server ra Internet.

## 3. Phân biệt Return URL và IPN URL

- **Return URL:** chuyển hướng trình duyệt khách hàng về Shop; backend kiểm tra checksum và giao diện hiển thị trạng thái. Return URL không phải nguồn xác nhận trạng thái cuối.
- **IPN URL:** VNPay gọi server-to-server; backend kiểm tra checksum, Terminal, mã giao dịch, nội dung đơn, số tiền và trạng thái trước khi cập nhật SQL. Đăng ký chính xác IPN URL HTTPS trong Merchant Sandbox.

Không chuyển trạng thái đơn hàng sang đã thanh toán chỉ dựa trên tham số trình duyệt hoặc việc khách hàng quay lại trang kết quả. Backend cần nhận và xác thực IPN hợp lệ.

## 4. Thuật toán ký và dữ liệu

BookHub triển khai VNPay API Version 2.1.0 với HMAC-SHA512. Tham số được sắp xếp tăng dần theo tên; checksum tạo trên chuỗi tham số đã URL-encode theo quy định version 2.1.0. Số tiền VND nhân 100 trước khi gửi. Không gửi `vnp_SecureHashType` trong URL thanh toán Version 2.1.0.

Tài liệu chính thức: [Hướng dẫn tích hợp PAY](https://sandbox.vnpaytest.vn/apis/docs/thanh-toan-pay/pay.html) và [chuyển đổi thuật toán HMAC-SHA512](https://sandbox.vnpaytest.vn/apis/docs/chuyen-doi-thuat-toan/changeTypeHash.html).

## 5. Cấu hình Merchant Sandbox

Đăng ký IPN URL trong trang quản trị merchant đúng bằng địa chỉ:

```text
https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

Return URL được gửi trong tham số `vnp_ReturnUrl` của yêu cầu thanh toán:

```text
https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/return
```

Đảm bảo cả hai URL được truy cập từ Internet và chứng chỉ TLS hợp lệ trước khi thực hiện giao dịch.

## 6. Chạy và kiểm thử

Từ thư mục gốc:

```powershell
.\start.ps1
```

Sau khi Caddy hoạt động, kiểm tra:

1. Shop truy cập được tại `https://hungissmeee.ddns.net`.
2. HTTP `http://hungissmeee.ddns.net` tự chuyển sang HTTPS.
3. Health endpoint `https://hungissmeee.ddns.net/api/v1/health/live` trả về trạng thái `ok`.
4. Return URL và IPN URL đều dùng HTTPS; gọi Return URL không có tham số phải trả về trang kết quả không hợp lệ hoặc redirect có kiểm soát, không phải lỗi định tuyến 400.
5. Tạo đơn Sandbox, thanh toán thử và xác nhận trình duyệt quay về `/payment-result?payment=processing&transaction=<MATT>`. `transaction` là mã giao dịch nội bộ trong `GIAO_DICH_THANH_TOAN.MATT`.
6. Trang kết quả Shop sẽ gọi `GET /api/v1/storefront/payments/{MATT}` nhiều lần trong tối đa 30 giây. Chỉ khi API đọc được trạng thái `THANH_CONG` do IPN ghi vào SQL thì giao diện mới hiển thị “Thanh toán thành công”. Nếu IPN đến chậm, người mua vẫn ở trang kết quả và có thể bấm “Kiểm tra trạng thái lại”.
7. Kiểm tra IPN cập nhật `GIAO_DICH_THANH_TOAN` và `DON_HANG_ONLINE`. Return URL chỉ đưa khách quay lại và không tự đổi trạng thái thanh toán. Nếu IPN không tới được, giao dịch vẫn ở trạng thái chờ và giao diện không hiển thị đã thanh toán.
8. Thử IPN gọi lại; giao dịch đã xác nhận phải phản hồi mã đã xử lý trước đó thay vì cập nhật lặp.

### Mã phản hồi IPN

| Mã | Ý nghĩa |
|---|---|
| 00 | Đã ghi nhận callback thành công |
| 01 | Không tìm thấy giao dịch/đơn |
| 02 | Giao dịch đã được xác nhận trước đó |
| 04 | Số tiền không khớp |
| 97 | Chữ ký hoặc Terminal không hợp lệ |
| 99 | Thiếu cấu hình hoặc lỗi xử lý |

## 7. Giới hạn

- GitHub Actions kiểm thử logic VNPay bằng dữ liệu/secret giả; CI không thực hiện giao dịch thật với tài khoản merchant.
- Chưa có giao dịch sandbox đầu-cuối từ tài khoản của bạn trong phiên này.
- Không chia sẻ URL callback có chứa query/hash nhạy cảm hoặc VNPay Hash Secret.
