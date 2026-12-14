# BookHub Online – Chạy thử nghiệm và triển khai HTTPS

## Kiến trúc

Dùng hai Vite dev server độc lập cho Shop và Admin. Không dùng Caddy, reverse proxy riêng, SSL hoặc HTTPS cho cấu hình thử nghiệm này.

- Shop Vite: lắng nghe `0.0.0.0:80`, phục vụ `storefront.html` tại `/` và proxy `/api/*` đến FastAPI.
- Admin Vite: lắng nghe `0.0.0.0:12345`, phục vụ `index.html` và proxy `/api/*` đến FastAPI.
- FastAPI: chỉ lắng nghe `127.0.0.1:8000`.
- SQL Server: backend kết nối nội bộ; tuyệt đối không mở cổng SQL Server ra Internet.

Hostname thử nghiệm: `http://qhung.ddns.net`.

**Cảnh báo:** HTTP truyền mật khẩu SQL Login và cookie session không mã hóa. Vite dev server không được thiết kế để làm máy chủ Internet production. Chỉ dùng dữ liệu giả lập và tài khoản thử nghiệm, không dùng tài khoản Admin thật hoặc Wi-Fi công cộng.

## 1. Cài dependencies

Tại thư mục gốc repository:

```powershell
python -m pip install -r backend/requirements.txt
```

Tại thư mục `web`:

```powershell
npm install
```

## 2. Tạo file cấu hình

Sao chép `.env.example` ở thư mục gốc thành `.env`:

```powershell
Copy-Item .env.example .env
```

Mở `.env` và cập nhật tối thiểu:

```dotenv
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
BOOKSTORE_WEB_ALLOWED_ORIGINS=

BOOKSTORE_SQL_SERVER=localhost
BOOKSTORE_SQL_DATABASE=CSDLQLNHASACH
BOOKSTORE_SQL_DRIVER=ODBC Driver 18 for SQL Server
BOOKSTORE_SQL_ENCRYPT=yes
BOOKSTORE_TRUST_SERVER_CERTIFICATE=yes
```

Nếu SQL Server ở máy khác, thay `BOOKSTORE_SQL_SERVER` bằng đúng máy/instance mà backend có thể truy cập. Không ghi mật khẩu SQL nhân viên vào file cấu hình; người dùng đăng nhập qua biểu mẫu.

File `.env` đã được Git ignore. Chỉ commit `.env.example`, không commit `.env`.

## 3. Chạy backend và frontend trên Windows

Mở PowerShell tại thư mục gốc. Script tự kiểm tra dependencies backend và tự chạy `npm install` nếu thư mục `web/node_modules` chưa tồn tại:

```powershell
.\start.ps1
```

Lần chạy đầu tiên, nếu chưa có `.env`, script tự sao chép `.env.example` thành `.env` rồi dừng để bạn kiểm tra/cập nhật cấu hình. Chạy lại `.\start.ps1` để mở ba cửa sổ PowerShell:

- Backend chạy `python -m backend`, phục vụ tại `127.0.0.1:8000`.
- Admin chạy `npm run dev:admin` trong thư mục `web`, phục vụ tại `0.0.0.0:12345`.
- Shop chạy `npm run dev:shop` trong thư mục `web`, phục vụ tại `0.0.0.0:80`; đường dẫn `/` được chuyển nội bộ sang `storefront.html`.

Giữ cả ba cửa sổ mở. Dừng từng tiến trình bằng `Ctrl+C`.

Nếu PowerShell chặn script, chạy `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` một lần hoặc chỉ cho phiên hiện tại dùng `powershell -ExecutionPolicy Bypass -File .\start.ps1`.

## 4. Kiểm tra cổng 80 và 12345 trên Windows

Cổng 80 có thể đang được IIS, World Wide Web Publishing Service hoặc chương trình khác sử dụng; cổng 12345 cũng cần trống cho Admin. Kiểm tra cả hai trước khi chạy:

```powershell
Get-NetTCPConnection -LocalPort 80 -State Listen -ErrorAction SilentlyContinue
Get-NetTCPConnection -LocalPort 12345 -State Listen -ErrorAction SilentlyContinue
```

Nếu có tiến trình đang chiếm cổng, xác định PID bằng:

```powershell
netstat -ano | findstr LISTENING | findstr ":80"
netstat -ano | findstr LISTENING | findstr ":12345"
```

Dừng/đổi cổng ứng dụng đang chiếm cổng tương ứng, hoặc cập nhật giá trị `BOOKSTORE_SHOP_VITE_PORT` / `BOOKSTORE_VITE_PORT` trong `.env`. Có thể cần chạy PowerShell bằng quyền Administrator để chiếm cổng 80.

## 5. Mở firewall và router

Chạy PowerShell bằng quyền Administrator để thêm firewall rule:

```powershell
New-NetFirewallRule -DisplayName "Bookstore Vite HTTP 80" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow
```

Đặt máy tính có IP LAN cố định (DHCP reservation), rồi cấu hình router port forwarding:

| Protocol | External port | Internal IP | Internal port |
|---|---:|---|---:|
| TCP | 80 | IP LAN máy Windows | 80 |

Không mở các cổng `5173`, `8000` hoặc SQL Server (thường là `1433`) ra Internet. Không tạo port forwarding cho các cổng này.

## 6. Truy cập và kiểm tra

1. Tại máy chủ, mở `http://127.0.0.1:80` để kiểm tra Shop và `http://127.0.0.1:12345` để kiểm tra Admin.
2. Trên mạng ngoài (ví dụ điện thoại tắt Wi-Fi, dùng 4G/5G), chỉ mở Shop tại `http://qhung.ddns.net`.
3. Kiểm tra API proxy qua Shop: `http://qhung.ddns.net/api/v1/health/live`.
4. Chỉ truy cập Admin 12345 từ máy chủ hoặc mạng LAN tin cậy; không cấu hình port forwarding 12345 ra Internet.
5. Đăng nhập bằng tài khoản SQL thử nghiệm; không đưa mật khẩu thật qua mạng HTTP công cộng.

DDNS chỉ cập nhật bản ghi DNS về IP WAN; nó không tự mở port và không vượt qua CGNAT. Nếu router ở sau CGNAT hoặc ISP chặn kết nối vào, port forwarding sẽ không thể hoạt động.

## 7. Giới hạn

- Vite dev server phục vụ module phát triển, không phải deployment production; có thể để lộ nội dung mã nguồn frontend và không có hardening như web server production.
- HTTP không có mã hóa đường truyền. Mật khẩu SQL Login, cookie session và dữ liệu nghiệp vụ có thể bị nghe lén/chỉnh sửa trên đường truyền.
- Session và giới hạn đăng nhập sai nằm trong RAM backend. Giữ `BOOKSTORE_API_WORKERS=1`; khởi động lại backend làm người dùng phải đăng nhập lại.
- Không chạy server trên máy đang chứa dữ liệu nhạy cảm hoặc công khai với người lạ.


## 8. Triển khai HTTPS bằng Caddy (khuyến nghị cho VNPay Sandbox)

Cấu hình Vite ở các mục trên chỉ dành cho development/test. Khi cần nhận callback VNPay từ Internet, không đưa Vite dev server ra Internet. Dùng Caddy để phục vụ hai bản build tĩnh và reverse-proxy API:

- Public Shop: HTTPS trên hostname `BOOKSTORE_DOMAIN`, phục vụ `web/dist-shop`.
- API: `/api/*` được proxy đến `127.0.0.1:8000`.
- Admin: HTTP nội bộ ở port `12345`, phục vụ `web/dist-admin`; Caddy chỉ cho địa chỉ private ranges truy cập. Không port-forward port này.
- FastAPI vẫn bind `127.0.0.1:8000`; không mở backend/SQL Server trực tiếp.

### Build và chạy

1. Trong `.env`, thay `BOOKSTORE_DOMAIN` bằng hostname công khai của bạn. Cập nhật các URL HTTPS `BOOKSTORE_STOREFRONT_URL`, `BOOKSTORE_VNPAY_RETURN_URL` và `BOOKSTORE_VNPAY_IPN_URL` theo cùng hostname.
2. Với FastAPI chạy sau Caddy, đặt `BOOKSTORE_API_PROXY_HEADERS=true`, `BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1` và `BOOKSTORE_COOKIE_SECURE=true`. Không tin forwarded headers từ mạng ngoài.
3. Trong thư mục `web`, chạy `npm install`, `npm run build:admin` và `npm run build:shop`.
4. Khởi động backend bằng `python -m backend` trong cửa sổ riêng.
5. Cài Caddy theo [hướng dẫn chính thức](https://caddyserver.com/docs/install), sau đó mở PowerShell Administrator và chạy `.\deploy\start-caddy.ps1 -ValidateOnly`, rồi `.\deploy\start-caddy.ps1`.
6. Không chạy `start.ps1` đồng thời với Caddy ở chế độ này: Vite dev server sẽ chiếm port 80/12345.

Caddy tự động cấp và gia hạn chứng chỉ cho hostname công khai khi DNS A/AAAA trỏ về máy chủ, TCP 80/443 có thể truy cập từ Internet và tiến trình Caddy lưu được dữ liệu chứng chỉ. Xem [Caddy Automatic HTTPS](https://caddyserver.com/docs/automatic-https). Router chỉ forward TCP 80/443; port 12345 chỉ mở cho LocalSubnet qua Windows Firewall và được Caddy kiểm tra thêm bằng private IP matcher.

### Tự khởi chạy Caddy khi Windows bật máy

Caddy có thể được quản lý bằng Windows Task Scheduler (đây là scheduled task, **không phải Windows Service**). Cách này giúp Caddy chạy trước khi người dùng đăng nhập và tự thử khởi động lại tối đa 5 lần nếu tiến trình lỗi.

Trước khi cài, phải hoàn thành `.env`, build Shop/Admin và cài Caddy; lệnh cài sẽ kiểm tra Caddyfile cùng hai thư mục build trước khi đăng ký task. Mở PowerShell bằng **Run as Administrator** tại thư mục gốc repository:

```powershell
.\deploy\manage-caddy-task.ps1 -Action Install
.\deploy\manage-caddy-task.ps1 -Action Status
```

Các lệnh quản lý:

```powershell
.\deploy\manage-caddy-task.ps1 -Action Start
.\deploy\manage-caddy-task.ps1 -Action Stop
.\deploy\manage-caddy-task.ps1 -Action Uninstall
```

Task chạy dưới tài khoản hệ thống Windows `SYSTEM`, sử dụng đường dẫn tuyệt đối đến `caddy.exe`, không lưu TMN Code hoặc Hash Secret. Vì vậy hãy đặt repository và bản build trên ổ đĩa cục bộ mà `SYSTEM` có quyền đọc; dữ liệu chứng chỉ Caddy được lưu trong hồ sơ hệ thống, không phải hồ sơ người dùng đang đăng nhập. Log stdout/stderr được ghi vào `deploy/logs/caddy-task.log` (đã được Git ignore).

**Lưu ý:** Task này chỉ tự chạy Caddy. Backend FastAPI vẫn phải được khởi chạy riêng bằng `python -m backend`; Caddy có thể chạy nhưng API sẽ trả lỗi proxy cho đến khi backend hoạt động. Script cài task cũng không tự thay đổi firewall/router.

Chi tiết VNPay merchant sandbox, IPN URL và các bước xác nhận callback nằm trong [VNPAY_SANDBOX_SETUP.md](VNPAY_SANDBOX_SETUP.md).
