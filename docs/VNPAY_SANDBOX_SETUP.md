# Cấu hình VNPay Sandbox cho BookHub Online

Shop/Admin tiếp tục chạy HTTP như yêu cầu triển khai hiện tại. Hai callback VNPay có yêu cầu khác nhau: Return URL là trình duyệt quay lại Shop, còn IPN là kết nối server-to-server và VNPay yêu cầu SSL.

## 1. Sơ đồ địa chỉ

- Shop: `http://qhung.ddns.net`, cổng TCP 80.
- Admin: `http://IP-LAN:12345`, chỉ truy cập trong mạng LAN.
- FastAPI: `http://127.0.0.1:8000`, không mở trực tiếp ra Internet.
- VNPay Payment URL: HTTPS của VNPay.
- Return URL: dùng HTTP cổng 80 cùng Shop trong cấu hình này; nếu merchant yêu cầu HTTPS thì phải có TLS listener ở cổng 443.
- IPN URL: bắt buộc HTTPS công khai, chứng chỉ TLS hợp lệ và VNPay phải truy cập được từ Internet.

Theo tài liệu tích hợp PAY hiện hành, phần IPN ghi rõ “IPN URL cần có SSL”. Phần Return URL được mô tả là nơi xác minh checksum và hiển thị kết quả, không cập nhật trạng thái giao dịch. Vì vậy BookHub không ép Return URL dùng HTTPS khi Shop đang chỉ phục vụ HTTP. Xem [tài liệu VNPay – PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html).

## 2. Cấu hình file .env

Giữ file `.env` tại thư mục gốc. Không commit file này và không gửi TMN Code/Hash Secret cho người khác.

```dotenv
BOOKSTORE_STOREFRONT_URL=http://qhung.ddns.net

BOOKSTORE_VNPAY_TMN_CODE=YOUR_TMN_CODE
BOOKSTORE_VNPAY_HASH_SECRET=YOUR_HASH_SECRET
BOOKSTORE_VNPAY_PAYMENT_URL=https://sandbox.vnpayment.vn/paymentv2/vpcpay.html
BOOKSTORE_VNPAY_RETURN_URL=http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

Return URL HTTP đi vào cổng 80, được Shop Vite proxy đường dẫn `/api/*` tới FastAPI nội bộ. Địa chỉ này không cần mở port 443 cho trình duyệt Return.

**IPN vẫn cần HTTPS:** cổng 443 phải có dịch vụ TLS công khai chuyển tiếp đúng đường dẫn `/api/v1/storefront/payments/vnpay/ipn` về FastAPI. Có thể dùng Cloudflare Tunnel/Proxy hoặc reverse proxy TLS khác. Không mở trực tiếp port 8000 hay SQL Server ra Internet. Nếu chưa có HTTPS IPN, VNPay có thể không cập nhật trạng thái thanh toán tại server; đơn sẽ giữ trạng thái chờ và có thể hết hạn giữ hàng.

## 3. Phân biệt Return URL và IPN URL

- Return URL: chuyển hướng trình duyệt khách hàng về Shop; backend kiểm tra checksum và giao diện hiển thị trạng thái. Return URL không phải nguồn xác nhận trạng thái cuối.
- IPN URL: VNPay gọi server-to-server; backend kiểm tra checksum, Terminal, mã giao dịch, nội dung đơn, số tiền và trạng thái trước khi cập nhật SQL. URL này phải có SSL và cần đăng ký chính xác trong Merchant Sandbox.

Nếu trang quản trị merchant từ chối Return URL HTTP, bạn phải bật HTTPS công khai cho Return URL (TCP 443) hoặc xác nhận yêu cầu URL với VNPay. Không đổi IPN về HTTP.

## 4. Thuật toán ký và dữ liệu

BookHub triển khai VNPay API Version 2.1.0 với HMAC-SHA512. Tham số được sắp xếp tăng dần theo tên; checksum tạo trên chuỗi tham số đã URL-encode theo quy định version 2.1.0. Số tiền VND nhân 100 trước khi gửi. Không gửi `vnp_SecureHashType` trong URL thanh toán Version 2.1.0.

Tài liệu chính thức: [Hướng dẫn tích hợp PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) và [chuyển đổi thuật toán HMAC-SHA512](https://sandbox.vnpayment.vn/apis/docs/chuyen-doi-thuat-toan/changeTypeHash.html).

## 5. Cấu hình Merchant Sandbox

Đăng ký IPN URL trong trang quản trị merchant đúng bằng địa chỉ HTTPS đang trỏ đến FastAPI, ví dụ:

```text
https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

Return URL được gửi trong tham số `vnp_ReturnUrl` của yêu cầu thanh toán. Với cấu hình HTTP Shop:

```text
http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return
```

Nếu merchant yêu cầu Return URL HTTPS, không sử dụng ví dụ HTTP ở trên; hãy cấu hình TLS cho cổng 443 và thay URL tương ứng.

## 6. Chạy và kiểm thử

Từ thư mục gốc:

```powershell
.\\start.ps1
```

Sau khi sửa `.env`, khởi động lại backend. Kiểm tra:

1. Shop truy cập được tại `http://qhung.ddns.net`.
2. Return URL HTTP truy cập được qua TCP 80:
   `http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return`.
   Khi gọi không có tham số, endpoint vẫn phải phản hồi redirect về Shop (kết quả không hợp lệ) thay vì lỗi 400.
3. IPN URL HTTPS phải có chứng chỉ hợp lệ và được truy cập từ Internet. Không dùng URL HTTP cho IPN.
4. Tạo đơn Sandbox, thanh toán thử và xác nhận browser quay về `/payment-result`.
5. Kiểm tra IPN cập nhật `GIAO_DICH_THANH_TOAN` và `DON_HANG_ONLINE`. Nếu IPN không tới được, trạng thái đơn sẽ không được xác nhận.
6. Thử IPN gọi lại; giao dịch đã xác nhận phải phản hồi mã đã xử lý trước đó thay vì cập nhật lặp.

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
- HTTP không mã hóa dữ liệu đăng nhập/cookie. Chỉ dùng dữ liệu thử nghiệm; IPN vẫn phải dùng HTTPS theo yêu cầu VNPay.
