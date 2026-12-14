# Cấu hình VNPay Sandbox cho BookHub Online

Tài liệu này giữ Shop/Admin chạy HTTP theo cấu hình hiện tại, nhưng yêu cầu hai endpoint callback của VNPay chạy qua HTTPS. GitHub Actions chỉ kiểm thử logic ký/xác minh bằng secret giả; CI không thực hiện giao dịch thật với merchant sandbox.

## 1. Điều kiện bắt buộc

- Shop: `http://qhung.ddns.net`, cổng TCP 80.
- Admin: `http://IP-LAN:12345`, chỉ truy cập trong mạng LAN.
- FastAPI: `http://127.0.0.1:8000`, không mở trực tiếp ra Internet.
- VNPay Payment URL: HTTPS của VNPay.
- Return URL và IPN URL: HTTPS công khai, có chứng chỉ TLS hợp lệ và VNPay truy cập được từ Internet.

**Quan trọng:** Tài liệu chính thức VNPay nêu rõ IPN URL cần SSL. Vì thế, triển khai chỉ có HTTP không thể hoàn tất luồng VNPay đúng chuẩn và không thể hoạt động đầy đủ. Shop vẫn có thể giữ HTTP; riêng các đường dẫn callback cần một điểm kết thúc TLS (reverse proxy, Cloudflare Tunnel/Proxy hoặc giải pháp HTTPS tương đương) chuyển tiếp đến FastAPI nội bộ. Không cần cài lại Caddy, nhưng không thể bỏ HTTPS ở callback.

## 2. Cấu hình file .env

Giữ file `.env` tại thư mục gốc repository. Không commit file này và không gửi TMN Code/Hash Secret cho người khác.

```dotenv
BOOKSTORE_STOREFRONT_URL=http://qhung.ddns.net

BOOKSTORE_VNPAY_TMN_CODE=YOUR_TMN_CODE
BOOKSTORE_VNPAY_HASH_SECRET=YOUR_HASH_SECRET
BOOKSTORE_VNPAY_PAYMENT_URL=https://sandbox.vnpayment.vn/paymentv2/vpcpay.html
BOOKSTORE_VNPAY_RETURN_URL=https://qhung.ddns.net/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

Chỉ dùng hostname `qhung.ddns.net` cho callback khi hostname này đã được cấu hình HTTPS với chứng chỉ hợp lệ. Nếu dùng hostname HTTPS khác, thay cả hai URL callback bằng hostname đó và cấu hình điểm kết thúc TLS chuyển tiếp đường dẫn `/api/v1/storefront/payments/*` đến backend FastAPI.

Các biến có ý nghĩa riêng:

- `BOOKSTORE_VNPAY_TMN_CODE`: mã Terminal VNPay cấp cho merchant sandbox.
- `BOOKSTORE_VNPAY_HASH_SECRET`: Hash Secret tương ứng đúng Terminal và môi trường sandbox.
- `BOOKSTORE_VNPAY_PAYMENT_URL`: endpoint thanh toán sandbox chính thức.
- `BOOKSTORE_VNPAY_RETURN_URL`: trình duyệt khách hàng được chuyển về endpoint này sau thanh toán.
- `BOOKSTORE_VNPAY_IPN_URL`: endpoint server-to-server; phải đăng ký cùng URL này trong trang quản trị merchant VNPay.

`start.ps1` chỉ chuyển URL Shop/Admin về HTTP; không được sửa hai biến VNPay callback. Nếu script phiên bản cũ đã đổi chúng thành HTTP, hãy sửa lại hai dòng trong `.env` thành HTTPS rồi khởi động lại backend.

## 3. Ánh xạ HTTPS callback về FastAPI

FastAPI tiếp tục lắng nghe tại `127.0.0.1:8000`. Điểm kết thúc TLS công khai phải chuyển tiếp các request:

- `/api/v1/storefront/payments/vnpay/return`
- `/api/v1/storefront/payments/vnpay/ipn`

đến `http://127.0.0.1:8000` trên chính máy chủ. Có thể dùng reverse proxy khác hoặc Cloudflare Tunnel/Proxy nếu domain/DNS của bạn đáp ứng điều kiện. Không mở cổng 8000 ra Internet và không cần đưa Admin ra công khai.

Nếu chưa cấu hình được HTTPS cho callback, hãy dùng COD trong lúc thử nghiệm. Không đổi callback về HTTP để vượt qua kiểm tra: VNPay có thể không gọi IPN, khiến đơn không được xác nhận thanh toán chính xác.

## 4. Thuật toán ký và xác minh

BookHub triển khai VNPay API Version 2.1.0 với HMAC-SHA512. Các tham số được sắp xếp tăng dần theo tên trước khi ký; số tiền VND được nhân 100 trước khi gửi. Không gửi tham số `vnp_SecureHashType` trong URL thanh toán Version 2.1.0.

Tài liệu chính thức: [Hướng dẫn tích hợp cổng thanh toán VNPay](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) và [chuyển đổi thuật toán HMAC-SHA512](https://sandbox.vnpayment.vn/apis/docs/chuyen-doi-thuat-toan/changeTypeHash.html).

## 5. Cấu hình trong Merchant Sandbox

Đăng nhập trang quản trị merchant sandbox, cập nhật IPN URL đúng bằng giá trị `BOOKSTORE_VNPAY_IPN_URL`, ví dụ:

```text
https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

Return URL được gửi trong tham số `vnp_ReturnUrl` khi tạo yêu cầu thanh toán:

```text
https://qhung.ddns.net/api/v1/storefront/payments/vnpay/return
```

Return URL dùng để đưa khách quay lại Shop. IPN URL dùng để backend nhận kết quả server-to-server, xác minh chữ ký, Terminal, mã giao dịch, nội dung đơn và số tiền trước khi cập nhật SQL. Trạng thái cuối cùng không được xác định chỉ dựa trên trang Return.

## 6. Chạy và kiểm thử

Từ thư mục gốc:

```powershell
.\\start.ps1
```

Nếu vừa cập nhật `.env`, khởi động lại backend để nạp biến môi trường mới. Kiểm tra:

1. Shop vẫn truy cập được qua HTTP cổng 80; Admin chỉ trong LAN ở cổng 12345.
2. Hai URL callback mở được qua HTTPS từ mạng Internet và chứng chỉ không báo lỗi.
3. API health: `https://qhung.ddns.net/api/v1/health/live` nếu HTTPS proxy có route đến API, hoặc kiểm tra nội bộ tại `http://127.0.0.1:8000/api/v1/health/live`.
4. Tạo đơn thử nghiệm và chọn VNPay; trình duyệt phải được chuyển đến `sandbox.vnpayment.vn`.
5. Dùng phương thức/thẻ thử nghiệm do merchant sandbox cấp; thử cả giao dịch thành công và bị từ chối/hủy.
6. Kiểm tra IPN cập nhật `GIAO_DICH_THANH_TOAN` và `DON_HANG_ONLINE`; gửi lại cùng IPN không được tạo trạng thái thanh toán trùng lặp.
7. Kiểm tra trang Return chỉ hiển thị thông tin; API/SQL sau IPN mới là nguồn xác nhận cuối cùng.

### Mã phản hồi IPN

| Mã | Ý nghĩa |
|---|---|
| 00 | Đã ghi nhận callback thành công |
| 01 | Không tìm thấy giao dịch/đơn |
| 02 | Giao dịch đã được xác nhận trước đó |
| 04 | Số tiền không khớp |
| 97 | Chữ ký hoặc Terminal không hợp lệ |
| 99 | Thiếu cấu hình hoặc lỗi xử lý |

## 7. Giới hạn kiểm thử

- Unit test và GitHub Actions dùng dữ liệu/secret giả, không xác nhận merchant account thật đã gọi callback thành công.
- Chưa có giao dịch sandbox đầu-cuối từ tài khoản merchant của bạn trong phiên làm việc này.
- HTTP không mã hóa thông tin đăng nhập và cookie. Chỉ dùng dữ liệu thử nghiệm cho website HTTP; HTTPS callback vẫn là yêu cầu bắt buộc của VNPay.
