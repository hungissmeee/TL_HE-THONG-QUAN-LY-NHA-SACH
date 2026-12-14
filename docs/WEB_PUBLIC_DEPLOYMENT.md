# BookHub Online – HTTPS bằng Caddy trên Windows

## 1. Kiến trúc

- **Shop công khai:** Caddy lắng nghe TCP 80/443, tự chuyển HTTP sang HTTPS, phục vụ bản build tĩnh tại `web/dist-shop`.
- **API công khai:** Caddy chuyển tiếp `/api/*` trực tiếp tới FastAPI tại `127.0.0.1:8000`.
- **Admin nhân viên:** Vite lắng nghe `0.0.0.0:12345`; chỉ cho phép truy cập từ mạng LAN qua Windows Firewall.
- **FastAPI:** chỉ lắng nghe loopback `127.0.0.1:8000`.
- **SQL Server:** kết nối nội bộ; tuyệt đối không mở cổng SQL Server ra Internet.

| Phân hệ | Địa chỉ | Phạm vi |
|---|---|---|
| Shop | `https://qhung.ddns.net` | Công khai |
| Shop HTTP | `http://qhung.ddns.net` | Caddy tự chuyển sang HTTPS |
| Admin | `http://IP-LAN-MAY-CHU:12345` | Chỉ mạng LAN |
| API | `127.0.0.1:8000` | Chỉ máy chủ |

Shop dùng HTTPS nên trình duyệt hỗ trợ `crypto.randomUUID()`. Backend đặt thuộc tính cookie `Secure` theo scheme gốc của từng request: HTTPS của Shop có cookie Secure; Admin LAN HTTP vẫn nhận cookie phù hợp.

## 2. Điều kiện trước khi chạy

1. Windows có Python, Node.js và Microsoft ODBC Driver 18.
2. Cài Caddy bản Windows từ [trang cài đặt chính thức](https://caddyserver.com/docs/install) hoặc tải binary Windows từ [Caddy releases](https://github.com/caddyserver/caddy/releases).
3. Chạy `caddy version` trong PowerShell để xác nhận Caddy nằm trong PATH. Có thể đặt `caddy.exe` ngay thư mục gốc repository.
4. Tên miền `qhung.ddns.net` phải trỏ tới IP WAN hiện tại của router.
5. Router phải nhận được kết nối từ Internet qua TCP 80 và port 443; nếu ISP dùng CGNAT hoặc chặn inbound thì cần xử lý với ISP hoặc dùng tunnel có HTTPS.

Caddy tự xin và gia hạn chứng chỉ cho tên miền công khai khi DNS đúng và cổng 80/443 có thể truy cập từ Internet. Không cần tự tạo/chép chứng chỉ TLS. Xem [Automatic HTTPS của Caddy](https://caddyserver.com/docs/automatic-https).

## 3. Cấu hình .env

Ở lần chạy đầu, `start.ps1` tự tạo `.env` từ `.env.example` rồi dừng. Kiểm tra SQL Server và SQL Login dịch vụ Shop trước khi chạy lại.

Các giá trị web quan trọng:

```dotenv
BOOKSTORE_VITE_HOST=0.0.0.0
BOOKSTORE_VITE_PORT=12345
BOOKSTORE_VITE_ALLOWED_HOSTS=qhung.ddns.net,localhost,127.0.0.1

BOOKSTORE_API_HOST=127.0.0.1
BOOKSTORE_API_PORT=8000
BOOKSTORE_API_WORKERS=1
BOOKSTORE_API_PROXY_HEADERS=true
BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1

BOOKSTORE_SHOP_VITE_HOST=127.0.0.1
BOOKSTORE_SHOP_VITE_PORT=5173

BOOKSTORE_WEB_ALLOWED_ORIGINS=https://qhung.ddns.net,http://localhost:12345,http://127.0.0.1:12345
BOOKSTORE_STOREFRONT_URL=https://qhung.ddns.net
BOOKSTORE_VNPAY_RETURN_URL=https://qhung.ddns.net/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

Giữ nguyên các biến `BOOKSTORE_SQL_*`, `BOOKSTORE_ONLINE_SQL_USER` và `BOOKSTORE_ONLINE_SQL_PASSWORD` đã cấu hình. Không commit file `.env`, không ghi mật khẩu SQL hoặc VNPay Hash Secret vào mã nguồn.

`BOOKSTORE_API_PROXY_HEADERS=true` chỉ tin proxy loopback `127.0.0.1`. Caddy gọi API trực tiếp và truyền scheme HTTPS ban đầu; Vite Admin ghi đè `X-Forwarded-Proto=http` cho request nội bộ.

## 4. Chạy BookHub

Đóng các cửa sổ Shop/Admin/Backend cũ trước khi chuyển sang Caddy để giải phóng port 80.

Tại thư mục gốc repository, chạy PowerShell:

```powershell
.\start.ps1
```

Script sẽ:
1. Kiểm tra dependencies backend/frontend.
2. Build Shop vào `web/dist-shop`.
3. Kiểm tra cú pháp `Caddyfile`.
4. Mở Backend, Admin và Caddy trong ba cửa sổ PowerShell riêng.

Giữ ba cửa sổ này hoạt động. Khi cập nhật giao diện Shop, chạy lại `start.ps1` để build lại file tĩnh. Dừng từng tiến trình bằng `Ctrl+C`.

Caddyfile tại thư mục gốc thực hiện:
- Phục vụ các tệp có sẵn trong `web/dist-shop`.
- Chuyển các route frontend chưa phải tệp tĩnh về `storefront.html`.
- Chuyển `/api/*` đến FastAPI nội bộ.
- Tự động xử lý HTTPS và chuyển HTTP sang HTTPS.

## 5. Windows Firewall

Mở PowerShell bằng quyền Administrator và tạo quy tắc:

```powershell
New-NetFirewallRule -DisplayName "BookHub Caddy HTTP HTTPS" -Direction Inbound -Protocol TCP -LocalPort 80,443 -RemoteAddress Any -Action Allow
New-NetFirewallRule -DisplayName "BookHub Admin LAN 12345" -Direction Inbound -Protocol TCP -LocalPort 12345 -RemoteAddress LocalSubnet -Action Allow
```

Nếu trước đây có quy tắc Admin port 12345 cho phép mọi địa chỉ IP, hãy xóa quy tắc rộng đó. Không tạo firewall rule công khai cho 12345, 8000 hoặc SQL Server.

Kiểm tra port:

```powershell
Get-NetTCPConnection -LocalPort 80,443,12345,8000 -State Listen -ErrorAction SilentlyContinue
```

Caddy phải chiếm port 80 và 443; Admin chiếm 12345; FastAPI chiếm 8000 trên loopback.

## 6. Router và DDNS

Đặt máy Windows có IP LAN cố định bằng DHCP reservation. Cấu hình port forwarding:

| Protocol | External port | Internal IP | Internal port |
|---|---:|---|---:|
| TCP | 80 | IP LAN máy Windows | 80 |
| TCP | 443 | IP LAN máy Windows | 443 |

Không forward 12345, 8000, 5173 hoặc cổng SQL Server (thường là 1433). DDNS chỉ cập nhật tên miền về IP WAN, không tự mở cổng và không vượt qua CGNAT.

## 7. Truy cập và kiểm tra

1. Mở `https://qhung.ddns.net` từ máy chủ hoặc điện thoại dùng mạng di động.
2. Mở `http://qhung.ddns.net`; trình duyệt phải được chuyển sang HTTPS.
3. Admin từ máy trong LAN: `http://IP-LAN-MAY-CHU:12345`.
4. Health check công khai: `https://qhung.ddns.net/api/v1/health/live` phải trả JSON trạng thái `ok`.
5. Nếu Caddy không xin được chứng chỉ, kiểm tra DNS/DDNS, CGNAT, Windows Firewall, router forwarding và dịch vụ khác đang chiếm port 80/443.

## 8. VNPay Sandbox

Cả Return URL và IPN URL đều dùng HTTPS:

```text
https://qhung.ddns.net/api/v1/storefront/payments/vnpay/return
https://qhung.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

Đăng ký IPN URL chính xác trong Merchant Sandbox. Return URL chỉ dùng để chuyển hướng và hiển thị kết quả; IPN mới là callback server-to-server để backend xác nhận và cập nhật giao dịch. Không coi việc trình duyệt quay lại trang kết quả là bằng chứng thanh toán thành công. Xem [VNPAY_SANDBOX_SETUP.md](VNPAY_SANDBOX_SETUP.md).

## 9. Giới hạn vận hành

- Session Admin và Shop lưu trong RAM của một tiến trình FastAPI. Giữ `BOOKSTORE_API_WORKERS=1`; restart backend làm người dùng phải đăng nhập lại.
- Admin vẫn dùng HTTP trong LAN; không truy cập Admin qua Wi-Fi công cộng hoặc mạng không tin cậy. Shop công khai phải dùng HTTPS.
- Caddy chỉ công khai Shop và API cần thiết; Admin, FastAPI và SQL Server không được forward trực tiếp ra Internet.
- Vite Admin là development server. Nếu cần triển khai Admin công khai hoặc production nhiều máy chủ, cần tách thêm lớp xác thực mạng/VPN, hardening và kho session dùng chung.
