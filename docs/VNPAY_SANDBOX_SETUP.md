# Cấu hình VNPay Sandbox cho BookHub Online

Tài liệu này mô tả cấu hình merchant sandbox thật. GitHub Actions chỉ kiểm thử callback HMAC bằng secret giả lập; CI không thực hiện giao dịch tại hệ thống VNPay.

## 1. Điều kiện trước khi cấu hình

- Shop được build vào `web/dist-shop`.
- Caddy phục vụ Shop bằng HTTPS trên hostname công khai.
- Backend FastAPI chạy tại `127.0.0.1:8000`.
- Endpoint IPN có thể được VNPay gọi từ Internet:
  `https://<TEN-MIEN-CUA-BAN>/api/v1/storefront/payments/vnpay/ipn`.
- Không dùng `localhost`, IP LAN, URL HTTP hoặc hostname chưa được cấp chứng chỉ công khai làm callback.

Caddy tự động cấp/gia hạn chứng chỉ cho hostname công khai khi DNS A/AAAA trỏ về máy chủ và TCP 80/443 có thể truy cập từ Internet. Nếu ISP dùng CGNAT hoặc chặn inbound, cần một endpoint HTTPS công khai khác; port forwarding thông thường không khắc phục được CGNAT. Xem [Caddy Automatic HTTPS](https://caddyserver.com/docs/automatic-https).

## 2. Điền `.env`

Giữ file `.env` ở thư mục gốc và tự thay hostname bằng domain thực tế:

```dotenv
BOOKSTORE_DOMAIN=your-domain.example
BOOKSTORE_VNPAY_TMN_CODE=YOUR_TMN_CODE
BOOKSTORE_VNPAY_HASH_SECRET=YOUR_HASH_SECRET
BOOKSTORE_VNPAY_PAYMENT_URL=https://sandbox.vnpayment.vn/paymentv2/vpcpay.html
BOOKSTORE_VNPAY_RETURN_URL=https://your-domain.example/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=https://your-domain.example/api/v1/storefront/payments/vnpay/ipn
BOOKSTORE_STOREFRONT_URL=https://your-domain.example
BOOKSTORE_WEB_ALLOWED_ORIGINS=https://your-domain.example
BOOKSTORE_API_HOST=127.0.0.1
BOOKSTORE_API_PORT=8000
BOOKSTORE_API_PROXY_HEADERS=true
BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1
BOOKSTORE_COOKIE_SECURE=true
```

`BOOKSTORE_VNPAY_IPN_URL` là biến ghi chú/cấu hình vận hành để đối chiếu với merchant terminal; backend hiện nhận IPN tại route cố định `/api/v1/storefront/payments/vnpay/ipn`. Không gửi `TMN_CODE` hoặc `HASH_SECRET` vào chat, issue hoặc commit. Không commit file `.env`.

Khi đặt FastAPI sau Caddy, bật `BOOKSTORE_API_PROXY_HEADERS=true`, đặt `BOOKSTORE_COOKIE_SECURE=true` và chỉ tin proxy loopback `127.0.0.1`. Backend vẫn bind localhost; không mở port 8000 ra Internet. Caddy sẽ proxy API đến backend qua loopback. Không dùng `start.ps1` để chạy production vì script dev sẽ đặt cookie Secure về false.

## 3. Thuật toán ký và tạo URL thanh toán

BookHub đang triển khai VNPay API **Version 2.1.0** với **HMAC-SHA512**. Các tham số được sắp xếp tăng dần theo tên trước khi ký; số tiền VND được nhân 100 trước khi gửi. Theo tài liệu VNPay cho version 2.1.0, không gửi tham số `vnp_SecureHashType` trong URL thanh toán. Xem [tài liệu chuyển đổi sang Version 2.1.0/HMACSHA512 của VNPay](https://sandbox.vnpayment.vn/apis/docs/chuyen-doi-thuat-toan/changeTypeHash.html).

## 4. Cấu hình callback trên VNPay Sandbox

Trong cấu hình terminal/website merchant sandbox, đặt **IPN URL** đúng bằng:

```text
https://your-domain.example/api/v1/storefront/payments/vnpay/ipn
```

URL người dùng quay lại sau khi hoàn tất thanh toán là một endpoint khác, được truyền trong `vnp_ReturnUrl`:

```text
https://your-domain.example/api/v1/storefront/payments/vnpay/return
```

Hai URL không thay thế cho nhau:

- **Return URL** là luồng trình duyệt quay lại Shop; BookHub chỉ xác minh chữ ký và hiển thị trạng thái để khách tra cứu.
- **IPN URL** là thông báo server-to-server; backend xác minh chữ ký, mã terminal, mã giao dịch, nội dung đơn, số tiền và trạng thái trước khi ghi nhận vào SQL Server.

VNPay mô tả IPN là GET và yêu cầu kiểm checksum, tìm giao dịch, đối chiếu số tiền, kiểm trạng thái trước khi cập nhật database và phản hồi lại VNPay. Xem [tài liệu IPN/Return và thuật toán VNPay 2.1.0](https://sandbox.vnpayment.vn/apis/docs/chuyen-doi-thuat-toan/changeTypeHash.html).

## 5. Chạy bản build HTTPS

Từ thư mục `web`:

```powershell
npm install
npm run build:admin
npm run build:shop
```

Mở PowerShell riêng tại thư mục gốc để chạy backend:

```powershell
python -m backend
```

Trong PowerShell **Run as Administrator**, chạy Caddy thủ công:

```powershell
.\deploy\start-caddy.ps1 -ValidateOnly
.\deploy\start-caddy.ps1
```

Hoặc cài Caddy tự khởi chạy khi Windows bật máy bằng Task Scheduler:

```powershell
.\deploy\manage-caddy-task.ps1 -Action Install
.\deploy\manage-caddy-task.ps1 -Action Status
```

Lệnh quản lý task: `-Action Start`, `-Action Stop` hoặc `-Action Uninstall`. Đây là scheduled task chạy dưới tài khoản `SYSTEM`, không phải Windows Service; backend vẫn phải được khởi chạy riêng. Xem thêm [hướng dẫn triển khai](WEB_PUBLIC_DEPLOYMENT.md).

Ở chế độ HTTPS production không chạy `start.ps1`, vì script đó mở Vite dev server chiếm port 80 và 12345. Caddy phục vụ static build Shop trên domain công khai, và static build Admin trên port 12345. Admin listener chỉ chấp nhận địa chỉ IP private; không tạo port forwarding cho 12345.

Mở firewall/router:
- Public: TCP 80 và 443 đến máy chạy Caddy.
- Admin: TCP 12345 chỉ từ LocalSubnet/LAN tin cậy.
- Không mở TCP 8000, SQL Server hoặc port 12345 ra Internet.

Ví dụ Windows Firewall (chạy PowerShell Administrator; kiểm tra/xóa các rule cũ đang mở rộng hơn trước khi dùng):

```powershell
New-NetFirewallRule -DisplayName "BookHub Caddy HTTP HTTPS" -Direction Inbound -Protocol TCP -LocalPort 80,443 -RemoteAddress Any -Action Allow
New-NetFirewallRule -DisplayName "BookHub Admin LAN 12345" -Direction Inbound -Protocol TCP -LocalPort 12345 -RemoteAddress LocalSubnet -Action Allow
```

## 6. Kiểm thử sandbox đầu-cuối

1. Khởi động backend và Caddy; kiểm tra `https://your-domain.example/api/v1/health/live`.
2. Trên Shop, tạo đơn chọn VNPay. Xác nhận trình duyệt được chuyển đến hostname sandbox `sandbox.vnpayment.vn`.
3. Dùng bộ thông tin giao dịch/thẻ thử nghiệm do tài khoản merchant sandbox của VNPay cung cấp; không dùng thông tin thẻ thật.
4. Thử ít nhất một giao dịch thành công và một giao dịch bị từ chối/hủy.
5. Kiểm tra log backend và SQL:
   - Giao dịch thành công: `GIAO_DICH_THANH_TOAN.TRANGTHAI = 'THANH_CONG'`, đơn được đánh dấu thanh toán thành công và hold được kéo dài theo nghiệp vụ.
   - Giao dịch thất bại: đơn bị hủy, trạng thái thanh toán thất bại và hold được giải phóng.
   - Gọi lại IPN đã ghi nhận: không tạo giao dịch mới hoặc cập nhật lặp; endpoint trả mã giao dịch đã xác nhận.
6. Xác nhận URL Return chỉ phục vụ hiển thị; trạng thái cuối phải lấy từ backend/SQL sau khi IPN cập nhật.

### Mã phản hồi IPN đang được xử lý

| Mã | Ý nghĩa trong endpoint |
|---|---|
| `00` | Đã ghi nhận callback thành công |
| `01` | Không tìm thấy giao dịch/đơn |
| `02` | Giao dịch đã được xác nhận trước đó |
| `04` | Số tiền không khớp |
| `97` | Chữ ký hoặc terminal không hợp lệ |
| `99` | Thiếu cấu hình hoặc lỗi xử lý |

Nếu nhận `97`, kiểm tra lại cặp TMN code/secret của đúng môi trường sandbox và không tự thay đổi cách canonicalize chữ ký. Nếu nhận `04`, đối chiếu amount VND với giá trị gửi VNPay nhân 100. Không sửa trạng thái đơn trực tiếp trong SQL để làm cho một giao dịch thử nghiệm trông như thành công.

## 7. Giới hạn còn lại

- Các test HMAC trong CI dùng secret giả; chúng không chứng minh tài khoản merchant thật đã đăng ký đúng IPN URL.
- Chưa có giao dịch sandbox đầu-cuối được thực hiện từ merchant account của bạn trong phiên này.
- Caddy có thể được tự khởi chạy bằng scheduled task, nhưng đây không phải Windows Service. Task Scheduler chạy dưới tài khoản `SYSTEM`; backend FastAPI vẫn cần một tiến trình riêng và không được tự khởi động bởi task Caddy.
