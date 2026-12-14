# BookHub Online – Shop HTTP trên Windows

## 1. Kiến trúc

- Shop công khai: Node.js phục vụ bản build tĩnh trong web/dist-shop, fallback các route frontend về storefront.html và proxy /api/* đến FastAPI.
- Admin nhân viên: Vite lắng nghe 0.0.0.0:12345; Windows Firewall chỉ cho phép mạng LAN.
- FastAPI: chỉ lắng nghe 127.0.0.1:8000.
- SQL Server: kết nối nội bộ; tuyệt đối không mở cổng SQL Server ra Internet.
- Không sử dụng Caddy cho Shop HTTP.

| Phân hệ | Địa chỉ | Phạm vi |
|---|---|---|
| Shop | http://qhung.ddns.net | Công khai, TCP 80 |
| Admin | http://IP-LAN-MAY-CHU:12345 | Chỉ mạng LAN |
| FastAPI | 127.0.0.1:8000 | Chỉ máy chủ |
| Shop dev | 127.0.0.1:5173 | Chỉ phát triển nội bộ |

Shop HTTP server xử lý đường dẫn frontend như /account, /cart, /products/slug và /orders/id bằng cách trả về storefront.html. Request /api/* được chuyển tiếp đến FastAPI. Cookie phiên được giữ nguyên khi proxy, còn FastAPI nhận scheme HTTP ban đầu.

## 2. Điều kiện trước khi chạy

1. Windows có Python, Node.js 20+ và Microsoft ODBC Driver 18.
2. Tên miền qhung.ddns.net trỏ tới IP WAN hiện tại của router.
3. Router chuyển tiếp TCP 80 đến IP LAN máy Windows, cổng 80.
4. Máy chủ có thể kết nối SQL Server và đã cấu hình SQL Login bookhub_online_api theo docs/ONLINE_DATABASE_SETUP.md.
5. Đóng mọi tiến trình Caddy hoặc Shop cũ đang chiếm cổng 80 trước khi chạy.

Nếu trình duyệt từng truy cập phiên bản Caddy HTTPS cũ, HSTS có thể khiến Chrome/Edge tự nâng HTTP lên HTTPS trong thời hạn đã lưu. Xóa HSTS riêng cho hostname qhung.ddns.net:

1. Mở chrome://net-internals/#hsts trong Chrome hoặc Edge.
2. Tại Delete domain security policies, nhập qhung.ddns.net rồi xóa.
3. Đóng các tab cũ, mở lại trình duyệt và nhập rõ http://qhung.ddns.net.

## 3. Cấu hình .env

Ở lần chạy đầu, start.ps1 tự tạo .env từ .env.example rồi dừng. Kiểm tra SQL Server và SQL Login dịch vụ Shop trước khi chạy lại.

Các giá trị web quan trọng:

    BOOKSTORE_VITE_HOST=0.0.0.0
    BOOKSTORE_VITE_PORT=12345
    BOOKSTORE_VITE_ALLOWED_HOSTS=qhung.ddns.net,localhost,127.0.0.1

    BOOKSTORE_SHOP_SERVER_HOST=0.0.0.0
    BOOKSTORE_SHOP_SERVER_PORT=80

    BOOKSTORE_API_HOST=127.0.0.1
    BOOKSTORE_API_PORT=8000
    BOOKSTORE_API_PROXY_HEADERS=true
    BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1

    BOOKSTORE_WEB_ALLOWED_ORIGINS=http://qhung.ddns.net,http://localhost:12345,http://127.0.0.1:12345
    BOOKSTORE_STOREFRONT_URL=http://qhung.ddns.net
    BOOKSTORE_VNPAY_RETURN_URL=http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return

Giữ nguyên các biến BOOKSTORE_SQL_*, BOOKSTORE_ONLINE_SQL_USER và BOOKSTORE_ONLINE_SQL_PASSWORD đã cấu hình. Không commit file .env, không ghi mật khẩu SQL hoặc VNPay Hash Secret vào mã nguồn.

## 4. Chạy BookHub

Tại thư mục gốc repository, mở PowerShell bằng quyền Administrator nếu Windows yêu cầu quyền bind cổng 80, sau đó chạy:

    .\start.ps1

Script sẽ:
1. Bổ sung các biến mặc định còn thiếu vào .env nhưng giữ giá trị bí mật hiện có.
2. Kiểm tra dependencies.
3. Build Shop vào web/dist-shop.
4. Kiểm tra cú pháp Shop HTTP server.
5. Mở Backend, Admin và Shop HTTP trong ba cửa sổ PowerShell riêng.

Giữ ba cửa sổ này hoạt động. Khi cập nhật giao diện Shop, chạy lại start.ps1 để build lại file tĩnh. Dừng từng tiến trình bằng Ctrl+C.

## 5. Windows Firewall

Mở PowerShell bằng quyền Administrator và tạo quy tắc:

    New-NetFirewallRule -DisplayName "BookHub Shop HTTP 80" -Direction Inbound -Protocol TCP -LocalPort 80 -RemoteAddress Any -Action Allow
    New-NetFirewallRule -DisplayName "BookHub Admin LAN 12345" -Direction Inbound -Protocol TCP -LocalPort 12345 -RemoteAddress LocalSubnet -Action Allow

Nếu trước đây có quy tắc Admin port 12345 cho phép mọi địa chỉ IP, hãy xóa quy tắc rộng đó. Không tạo firewall rule công khai cho 12345, 8000 hoặc SQL Server.

Kiểm tra port:

    Get-NetTCPConnection -LocalPort 80,12345,8000 -State Listen -ErrorAction SilentlyContinue

Shop phải chiếm cổng 80; Admin chiếm 12345; FastAPI chiếm 8000 trên loopback.

## 6. Router và DDNS

Đặt máy Windows có IP LAN cố định bằng DHCP reservation. Cấu hình port forwarding:

| Protocol | External port | Internal IP | Internal port |
|---|---:|---|---:|
| TCP | 80 | IP LAN máy Windows | 80 |

Không forward 12345, 443, 8000, 5173 hoặc cổng SQL Server (thường là 1433). DDNS chỉ cập nhật tên miền về IP WAN, không tự mở cổng và không vượt qua CGNAT.

## 7. Truy cập và kiểm tra

1. Mở http://qhung.ddns.net.
2. Admin từ máy trong LAN: http://IP-LAN-MAY-CHU:12345.
3. Health check: http://qhung.ddns.net/api/v1/health/live phải trả JSON trạng thái ok.
4. Mở trực tiếp /account, /account/addresses, /products/{slug}, /orders/{id}; các đường dẫn này phải trả về Shop khi tải lại.
5. Nếu trình duyệt tự chuyển sang HTTPS, xóa HSTS theo mục 2.

## 8. Bảo mật và giới hạn

- HTTP không mã hóa dữ liệu truyền tải. Không dùng trên Wi-Fi công cộng hoặc mạng không tin cậy; không gửi dữ liệu nhạy cảm qua kết nối này.
- Admin chỉ nên truy cập trong LAN; FastAPI và SQL Server không được forward trực tiếp ra Internet.
- VNPay Return URL là redirect trình duyệt và có thể dùng HTTP theo cấu hình merchant. VNPay IPN là callback server-to-server và vẫn yêu cầu HTTPS hợp lệ; máy chủ Shop HTTP này không phục vụ TLS cho IPN. Muốn bật thanh toán VNPay cần cấu hình endpoint HTTPS độc lập.
- Session Admin và Shop lưu trong RAM của một tiến trình FastAPI. Giữ BOOKSTORE_API_WORKERS=1; restart backend làm người dùng phải đăng nhập lại.
