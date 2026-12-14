# Cấu hình VNPay Sandbox cho BookHub Online (HTTP)

Tài liệu này mô tả cách cấu hình VNPay Sandbox trong mô hình HTTP-only của BookHub. GitHub Actions kiểm thử callback HMAC bằng secret giả lập; CI không thực hiện giao dịch tại hệ thống VNPay.

## 1. Điều kiện trước khi cấu hình

- Shop chạy tại hostname DDNS công khai qua HTTP port 80.
- Router forward TCP port 80 đến máy Windows chạy Shop Vite.
- FastAPI chạy nội bộ tại 127.0.0.1:8000; Shop proxy /api/* đến backend.
- IPN endpoint phải truy cập được từ Internet qua hostname công khai:
  http://<TEN-MIEN-CUA-BAN>/api/v1/storefront/payments/vnpay/ipn
- Không dùng localhost hoặc IP LAN làm Return URL/IPN URL khi VNPay cần gọi từ Internet.

**Lưu ý quan trọng:** Đây là cấu hình HTTP thuần. Khả năng merchant sandbox chấp nhận Return URL và IPN URL dùng HTTP phụ thuộc yêu cầu của tài khoản merchant/cấu hình phía VNPay. Tài liệu tích hợp/tài khoản merchant của bạn cần xác nhận URL HTTP được chấp nhận. Nếu merchant yêu cầu HTTPS thì không thể hoàn tất callback với yêu cầu HTTP-only hiện tại.

## 2. Điền .env

Giữ file .env ở thư mục gốc. Thay qhung.ddns.net bằng hostname DDNS thực tế của bạn nếu cần:

~~~dotenv
BOOKSTORE_VITE_HOST=0.0.0.0
BOOKSTORE_VITE_PORT=12345
BOOKSTORE_VITE_ALLOWED_HOSTS=qhung.ddns.net,localhost,127.0.0.1
BOOKSTORE_SHOP_VITE_HOST=0.0.0.0
BOOKSTORE_SHOP_VITE_PORT=80
BOOKSTORE_API_HOST=127.0.0.1
BOOKSTORE_API_PORT=8000
BOOKSTORE_API_PROXY_HEADERS=false
BOOKSTORE_COOKIE_SECURE=false
BOOKSTORE_WEB_ALLOWED_ORIGINS=http://qhung.ddns.net
BOOKSTORE_STOREFRONT_URL=http://qhung.ddns.net

BOOKSTORE_VNPAY_TMN_CODE=YOUR_TMN_CODE
BOOKSTORE_VNPAY_HASH_SECRET=YOUR_HASH_SECRET
BOOKSTORE_VNPAY_PAYMENT_URL=https://sandbox.vnpayment.vn/paymentv2/vpcpay.html
BOOKSTORE_VNPAY_RETURN_URL=http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=http://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn
~~~

BOOKSTORE_VNPAY_IPN_URL là biến cấu hình/ghi chú vận hành để đối chiếu với merchant terminal; backend nhận IPN tại route cố định /api/v1/storefront/payments/vnpay/ipn. Không gửi TMN_CODE hoặc HASH_SECRET vào chat, issue hoặc commit. Không commit file .env.

Giữ BOOKSTORE_API_PROXY_HEADERS=false và BOOKSTORE_COOKIE_SECURE=false khi chạy trực tiếp qua Vite/HTTP. Không dùng cookie Secure trên HTTP vì trình duyệt sẽ không gửi cookie đó trong các request thông thường.

## 3. Thuật toán ký và tạo URL thanh toán

BookHub triển khai VNPay API Version 2.1.0 với HMAC-SHA512. Các tham số được sắp xếp tăng dần theo tên trước khi ký; số tiền VND được nhân 100 trước khi gửi. Theo tài liệu VNPay cho version 2.1.0, không gửi tham số vnp_SecureHashType trong URL thanh toán. Tham khảo [tài liệu chuyển đổi sang Version 2.1.0/HMACSHA512 của VNPay](https://sandbox.vnpayment.vn/apis/docs/chuyen-doi-thuat-toan/changeTypeHash.html).

URL thanh toán của cổng VNPay vẫn dùng HTTPS theo endpoint sandbox chính thức. HTTP-only ở đây áp dụng cho website BookHub và các callback quay về BookHub, không áp dụng cho máy chủ thanh toán bên thứ ba.

## 4. Cấu hình callback trên VNPay Sandbox

Nếu merchant sandbox chấp nhận HTTP, cấu hình IPN URL như sau:

~~~text
http://your-domain.example/api/v1/storefront/payments/vnpay/ipn
~~~

Return URL được gửi trong tham số vnp_ReturnUrl:

~~~text
http://your-domain.example/api/v1/storefront/payments/vnpay/return
~~~

Hai URL không thay thế cho nhau:

- Return URL là luồng trình duyệt quay lại Shop; BookHub xác minh chữ ký và hiển thị trạng thái để khách tra cứu.
- IPN URL là thông báo server-to-server; backend xác minh chữ ký, mã terminal, mã giao dịch, nội dung đơn, số tiền và trạng thái trước khi ghi nhận vào SQL Server.

Nếu trang cấu hình merchant không cho lưu URL HTTP, hoặc VNPay không gọi được IPN URL, cần xác nhận yêu cầu với VNPay. Không coi Return URL là bằng chứng duy nhất để xác nhận giao dịch.

## 5. Chạy hệ thống

Từ thư mục gốc repository, cài dependencies nếu chưa có và chạy:

~~~powershell
.\start.ps1
~~~

Nếu chưa có .env, script tạo .env từ .env.example; kiểm tra SQL Server và chạy lại. Script mở ba cửa sổ PowerShell:

- FastAPI: http://127.0.0.1:8000
- Shop: http://localhost:80
- Admin: http://localhost:12345

Mở firewall/router chỉ theo hướng dẫn trong [WEB_PUBLIC_DEPLOYMENT.md](WEB_PUBLIC_DEPLOYMENT.md). Public Shop port 80; Admin port 12345 chỉ LAN; không mở port 8000 hoặc SQL Server.

## 6. Kiểm thử sandbox đầu-cuối

1. Kiểm tra http://your-domain.example/api/v1/health/live từ một mạng ngoài.
2. Mở Shop, tạo đơn và chọn VNPay.
3. Xác nhận trình duyệt chuyển đến sandbox.vnpayment.vn qua HTTPS.
4. Dùng bộ thông tin giao dịch/thẻ thử nghiệm do tài khoản merchant sandbox cung cấp; không dùng thẻ thật.
5. Thử ít nhất một giao dịch thành công và một giao dịch bị từ chối/hủy.
6. Kiểm tra log backend và dữ liệu SQL:
   - Thành công: GIAO_DICH_THANH_TOAN.TRANGTHAI = 'THANH_CONG', đơn được ghi nhận thanh toán thành công theo nghiệp vụ.
   - Thất bại: đơn bị hủy, trạng thái thanh toán thất bại và hold được giải phóng.
   - IPN gọi lại: không tạo giao dịch mới hoặc cập nhật lặp.
7. Xác nhận URL Return chỉ để hiển thị kết quả; trạng thái cuối phải lấy từ backend/SQL sau khi IPN xử lý.

### Mã phản hồi IPN đang được xử lý

| Mã | Ý nghĩa trong endpoint |
|---|---|
| 00 | Đã ghi nhận callback thành công |
| 01 | Không tìm thấy giao dịch/đơn |
| 02 | Giao dịch đã được xác nhận trước đó |
| 04 | Số tiền không khớp |
| 97 | Chữ ký hoặc terminal không hợp lệ |
| 99 | Thiếu cấu hình hoặc lỗi xử lý |

Nếu nhận 97, kiểm tra lại cặp TMN code/secret của đúng môi trường sandbox. Nếu nhận 04, đối chiếu amount VND với giá trị gửi VNPay nhân 100. Không sửa trạng thái đơn trực tiếp trong SQL để làm cho một giao dịch thử nghiệm trông như thành công.

## 7. Giới hạn

- Các test HMAC trong CI dùng secret giả; chúng không chứng minh tài khoản merchant thật đã đăng ký và gọi callback thành công.
- Chưa có giao dịch sandbox đầu-cuối được thực hiện từ merchant account của bạn trong phiên này.
- HTTP không mã hóa dữ liệu đăng nhập, cookie hoặc callback giữa các hệ thống. Chỉ sử dụng dữ liệu và tài khoản thử nghiệm.
