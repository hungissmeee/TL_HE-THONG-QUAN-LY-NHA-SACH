# Cấu hình VNPay Sandbox cho BookHub Online

Shop BookHub được phục vụ qua HTTP bởi Node.js tại cổng 80. Máy chủ Shop phục vụ file tĩnh, fallback đường dẫn SPA và proxy /api/* đến FastAPI loopback. Không cần Caddy cho luồng Shop này.

## 1. Sơ đồ địa chỉ

- Shop: http://qhung.ddns.net, TCP 80.
- Admin: http://IP-LAN:12345, chỉ truy cập trong mạng LAN.
- FastAPI: http://127.0.0.1:8000, chỉ loopback.
- VNPay Payment URL: HTTPS của VNPay.
- Return URL: http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return.
- IPN URL: HTTPS riêng, cần chứng chỉ hợp lệ.

Return URL là luồng trình duyệt; IPN là callback server-to-server quyết định cập nhật trạng thái giao dịch. Máy chủ Shop HTTP không tự cung cấp TLS cho IPN. Nếu dùng VNPay, cần cấu hình một endpoint HTTPS độc lập và chuyển tiếp đường dẫn /api/v1/storefront/payments/vnpay/ipn đến FastAPI. Không khai báo IPN HTTPS nếu hostname chưa có endpoint TLS đang hoạt động.

## 2. Cấu hình file .env

Giữ file .env tại thư mục gốc. Không commit file này và không gửi TMN Code/Hash Secret cho người khác.

    BOOKSTORE_STOREFRONT_URL=http://qhung.ddns.net
    BOOKSTORE_VNPAY_TMN_CODE=YOUR_TMN_CODE
    BOOKSTORE_VNPAY_HASH_SECRET=YOUR_HASH_SECRET
    BOOKSTORE_VNPAY_PAYMENT_URL=https://sandbox.vnpayment.vn/paymentv2/vpcpay.html
    BOOKSTORE_VNPAY_RETURN_URL=http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return

    # Đặt IPN URL chỉ khi đã cấu hình endpoint HTTPS độc lập.
    BOOKSTORE_VNPAY_IPN_URL=https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn

Shop HTTP server chuyển tiếp /api/* đến FastAPI tại 127.0.0.1:8000. Không mở port 8000 hoặc SQL Server ra Internet.

## 3. Phân biệt Return URL và IPN URL

- Return URL: chuyển hướng trình duyệt khách hàng về Shop; backend kiểm tra checksum và giao diện hiển thị trạng thái. Return URL không phải nguồn xác nhận trạng thái cuối.
- IPN URL: VNPay gọi server-to-server; backend kiểm tra checksum, Terminal, mã giao dịch, nội dung đơn, số tiền và trạng thái trước khi cập nhật SQL. IPN cần được công khai qua HTTPS hợp lệ.

Không chuyển trạng thái đơn hàng sang đã thanh toán chỉ dựa trên tham số trình duyệt hoặc việc khách hàng quay lại trang kết quả. Backend cần nhận và xác thực IPN hợp lệ.

## 4. Thuật toán ký và dữ liệu

BookHub triển khai VNPay API Version 2.1.0 với HMAC-SHA512. Tham số được sắp xếp tăng dần theo tên; checksum tạo trên chuỗi tham số đã URL-encode theo quy định version 2.1.0. Số tiền VND nhân 100 trước khi gửi. Không gửi vnp_SecureHashType trong URL thanh toán Version 2.1.0.

Tài liệu chính thức: https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html và https://sandbox.vnpayment.vn/apis/docs/chuyen-doi-thuat-toan/changeTypeHash.html.

## 5. Cấu hình Merchant Sandbox

Đăng ký IPN URL HTTPS đã cấu hình trong trang quản trị merchant. Return URL được gửi trong tham số vnp_ReturnUrl:

    http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return

Đảm bảo Return URL truy cập được từ Internet và IPN URL có chứng chỉ TLS hợp lệ trước khi thực hiện giao dịch.

## 6. Chạy và kiểm thử

Từ thư mục gốc:

    .\start.ps1

Kiểm tra:

1. Shop truy cập được tại http://qhung.ddns.net.
2. Mở trực tiếp và refresh các đường dẫn /account, /account/addresses, /products/{slug}, /orders/{id} đều trả về Shop.
3. Health endpoint http://qhung.ddns.net/api/v1/health/live trả về trạng thái ok.
4. Return URL không có tham số phải trả về kết quả không hợp lệ hoặc redirect có kiểm soát, không phải lỗi định tuyến.
5. Tạo đơn Sandbox, thanh toán thử và xác nhận trình duyệt quay về /payment-result.
6. Kiểm tra IPN cập nhật GIAO_DICH_THANH_TOAN và DON_HANG_ONLINE. Nếu IPN không tới được, trạng thái đơn sẽ không được xác nhận.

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

- Shop HTTP không mã hóa dữ liệu truyền tải; chỉ dùng khi bạn chấp nhận HTTP.
- VNPay IPN vẫn cần HTTPS độc lập với máy chủ Shop HTTP.
- GitHub Actions kiểm thử logic VNPay bằng dữ liệu/secret giả; CI không thực hiện giao dịch thật với tài khoản merchant.
- Chưa có giao dịch sandbox đầu-cuối từ tài khoản merchant trong phiên này.
- Không chia sẻ URL callback có chứa query/hash nhạy cảm hoặc VNPay Hash Secret.
