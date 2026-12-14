# BookHub Online – Chạy thử nghiệm và triển khai HTTP

## Kiến trúc

BookHub Online sử dụng hai Vite dev server riêng biệt, chỉ chạy HTTP:

- Shop: lắng nghe 0.0.0.0:80, phục vụ storefront.html tại / và proxy /api/* đến FastAPI.
- Admin: lắng nghe 0.0.0.0:12345, phục vụ index.html và proxy /api/* đến FastAPI.
- FastAPI: chỉ lắng nghe 127.0.0.1:8000.
- SQL Server: backend kết nối nội bộ; không mở cổng SQL Server ra Internet.

Hostname Shop mẫu: http://qhung.ddns.net.

**Cảnh báo bảo mật:** HTTP không mã hóa mật khẩu SQL Login, cookie session, CSRF token hoặc dữ liệu nghiệp vụ. Vite dev server là máy chủ phát triển, không có hardening của máy chủ production. Chỉ dùng dữ liệu giả lập và tài khoản thử nghiệm; không dùng tài khoản Admin thật, không đăng nhập qua Wi-Fi công cộng và không truyền dữ liệu nhạy cảm.

## 1. Cài dependencies

Tại thư mục gốc repository:

~~~powershell
python -m pip install -r backend/requirements.txt
~~~

Tại thư mục web:

~~~powershell
npm install
~~~

## 2. Tạo file cấu hình

Sao chép .env.example ở thư mục gốc thành .env:

~~~powershell
Copy-Item .env.example .env
~~~

Kiểm tra các giá trị quan trọng trong .env:

~~~dotenv
BOOKSTORE_VITE_HOST=0.0.0.0
BOOKSTORE_VITE_PORT=12345
BOOKSTORE_VITE_STRICT_PORT=true
BOOKSTORE_VITE_ALLOWED_HOSTS=qhung.ddns.net,localhost,127.0.0.1
BOOKSTORE_API_TARGET=http://127.0.0.1:8000

BOOKSTORE_SHOP_VITE_HOST=0.0.0.0
BOOKSTORE_SHOP_VITE_PORT=80
BOOKSTORE_SHOP_VITE_STRICT_PORT=true

BOOKSTORE_API_HOST=127.0.0.1
BOOKSTORE_API_PORT=8000
BOOKSTORE_API_WORKERS=1
BOOKSTORE_API_PROXY_HEADERS=false

BOOKSTORE_COOKIE_SECURE=false
BOOKSTORE_WEB_ALLOWED_ORIGINS=http://qhung.ddns.net

BOOKSTORE_SQL_SERVER=localhost
BOOKSTORE_SQL_DATABASE=CSDLQLNHASACH
BOOKSTORE_SQL_DRIVER=ODBC Driver 18 for SQL Server
BOOKSTORE_SQL_ENCRYPT=yes
BOOKSTORE_TRUST_SERVER_CERTIFICATE=yes

BOOKSTORE_STOREFRONT_URL=http://qhung.ddns.net
BOOKSTORE_VNPAY_RETURN_URL=http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=http://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn
~~~

Nếu SQL Server ở máy khác, thay BOOKSTORE_SQL_SERVER bằng đúng máy/instance backend có thể truy cập. Không ghi mật khẩu SQL nhân viên vào file cấu hình; người dùng đăng nhập qua biểu mẫu. Không commit .env.

Script start.ps1 tự bổ sung những biến còn thiếu từ .env.example, giữ lại các thiết lập SQL sẵn có và chuyển các callback/URL website cũ từ HTTPS sang HTTP. Script cũng đặt COOKIE_SECURE=false và API_PROXY_HEADERS=false để phù hợp với cấu hình HTTP trực tiếp.

## 3. Chạy backend và frontend trên Windows

Mở PowerShell tại thư mục gốc:

~~~powershell
.\start.ps1
~~~

Lần chạy đầu tiên, nếu chưa có .env, script tạo file từ .env.example rồi dừng để bạn kiểm tra SQL Server. Chạy lại .\start.ps1 để mở ba cửa sổ PowerShell:

- Backend chạy python -m backend tại 127.0.0.1:8000.
- Admin chạy npm run dev:admin tại 0.0.0.0:12345.
- Shop chạy npm run dev:shop tại 0.0.0.0:80; đường dẫn / phục vụ storefront.html.

Giữ cả ba cửa sổ mở. Dừng từng tiến trình bằng Ctrl+C. Có thể cần mở PowerShell bằng quyền Administrator để sử dụng port 80.

## 4. Mở Windows Firewall

Chạy PowerShell bằng quyền Administrator. Chỉ mở Shop ra Internet; Admin chỉ cho mạng LAN:

~~~powershell
New-NetFirewallRule -DisplayName "BookHub Shop HTTP 80" -Direction Inbound -Protocol TCP -LocalPort 80 -RemoteAddress Any -Action Allow
New-NetFirewallRule -DisplayName "BookHub Admin LAN 12345" -Direction Inbound -Protocol TCP -LocalPort 12345 -RemoteAddress LocalSubnet -Action Allow
~~~

Nếu trước đây đã tạo rule cho Admin 12345 từ Any hoặc mọi địa chỉ IP, hãy xóa rule rộng đó. Quy tắc allow rộng có thể làm mất tác dụng giới hạn LAN của rule mới.

Kiểm tra tiến trình nào đang chiếm cổng:

~~~powershell
Get-NetTCPConnection -LocalPort 80,12345 -State Listen -ErrorAction SilentlyContinue
~~~

## 5. Cấu hình DDNS và router

Đặt máy Windows có IP LAN cố định (DHCP reservation), rồi cấu hình router port forwarding đúng một cổng:

| Protocol | External port | Internal IP | Internal port |
|---|---:|---|---:|
| TCP | 80 | IP LAN máy Windows | 80 |

Không forward port 12345, 8000, 5173 hoặc SQL Server (thường là 1433). Admin chỉ truy cập bằng địa chỉ IP LAN, ví dụ http://192.168.1.10:12345.

DDNS chỉ cập nhật tên miền về IP WAN; không tự mở port và không vượt qua CGNAT. Nếu router ở sau CGNAT hoặc ISP chặn inbound, kết nối từ Internet sẽ không hoạt động.

## 6. Truy cập và kiểm tra

1. Trên máy chủ, mở http://127.0.0.1:80 để kiểm tra Shop.
2. Trên máy chủ, mở http://127.0.0.1:12345 để kiểm tra Admin.
3. Từ điện thoại cùng Wi-Fi, thử Admin bằng http://IP-LAN-MAY-CHU:12345.
4. Tắt Wi-Fi trên điện thoại và mở http://qhung.ddns.net để kiểm tra Shop qua mạng di động.
5. Kiểm tra API thông qua Shop: http://qhung.ddns.net/api/v1/health/live.

## 7. VNPay Sandbox

URL thanh toán của VNPay vẫn phải trỏ đến endpoint sandbox của VNPay qua HTTPS; chỉ các URL callback quay về máy BookHub được đặt HTTP trong cấu hình này. Return URL và IPN URL cần trỏ đến hostname DDNS công khai, port 80 phải được forward và backend phải chạy.

Khả năng merchant sandbox chấp nhận callback HTTP phụ thuộc cấu hình/tài khoản merchant. Nếu cổng merchant từ chối URL HTTP hoặc không gọi được IPN, cấu hình HTTP-only này không thể hoàn tất luồng VNPay; không thay đổi trạng thái đơn thủ công để giả lập giao dịch thành công. Chi tiết xem [VNPAY_SANDBOX_SETUP.md](VNPAY_SANDBOX_SETUP.md).

## 8. Gỡ Scheduled Task cũ (nếu đã cài trước đây)

Nếu bạn đã cài task khởi động tự động ở phiên bản trước, mở PowerShell Administrator và chạy:

~~~powershell
Stop-ScheduledTask -TaskName "BookHub Caddy" -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName "BookHub Caddy" -Confirm:$false -ErrorAction SilentlyContinue
Get-NetFirewallRule -DisplayName "BookHub Caddy HTTP HTTPS" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
~~~

Lệnh này chỉ gỡ task khởi động, không tự xóa file thực thi hoặc dữ liệu chứng chỉ đã được cài riêng trên máy.

## 9. Giới hạn

- Vite dev server dành cho phát triển/kiểm thử, không phải máy chủ production. Việc public port 80 có thể để lộ mã nguồn và thông tin debug của máy chủ phát triển.
- HTTP không có mã hóa đường truyền; người cùng mạng hoặc bên trung gian có thể đọc hoặc thay đổi dữ liệu.
- Session và giới hạn đăng nhập sai nằm trong RAM backend. Giữ BOOKSTORE_API_WORKERS=1; khởi động lại backend làm mất các phiên đăng nhập.
- Không mở Admin, API hoặc SQL Server ra Internet. Không sử dụng tài khoản thật hoặc dữ liệu cá nhân khi chạy HTTP công khai.
