# Chạy thử nghiệm Web qua DDNS bằng Vite (HTTP)

## Kiến trúc

Dùng Vite dev server trực tiếp trên TCP 80. Không dùng Caddy, reverse proxy riêng, SSL hoặc HTTPS cho cấu hình thử nghiệm này.

- Vite: lắng nghe `0.0.0.0:80`, phục vụ giao diện React.
- Vite proxy: chuyển request `/api/*` đến FastAPI.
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
BOOKSTORE_VITE_PORT=80
BOOKSTORE_VITE_STRICT_PORT=true
BOOKSTORE_VITE_ALLOWED_HOSTS=qhung.ddns.net,localhost,127.0.0.1
BOOKSTORE_API_TARGET=http://127.0.0.1:8000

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

Lần chạy đầu tiên, nếu chưa có `.env`, script tự sao chép `.env.example` thành `.env` rồi dừng để bạn kiểm tra/cập nhật cấu hình. Chạy lại `.\start.ps1` để mở hai cửa sổ PowerShell:

- Backend chạy `python -m backend`, nạp file `.env`, phục vụ tại `127.0.0.1:8000`.
- Frontend chạy `npm run dev` trong thư mục `web`, Vite nạp cùng file `.env`, phục vụ tại `0.0.0.0:80`.

Giữ cả hai cửa sổ mở. Dừng từng tiến trình bằng `Ctrl+C`.

Nếu PowerShell chặn script, chạy `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` một lần hoặc chỉ cho phiên hiện tại dùng `powershell -ExecutionPolicy Bypass -File .\start.ps1`.

## 4. Kiểm tra cổng 80 trên Windows

Cổng 80 có thể đang được IIS, World Wide Web Publishing Service hoặc chương trình khác sử dụng. Kiểm tra trước khi chạy:

```powershell
Get-NetTCPConnection -LocalPort 80 -State Listen -ErrorAction SilentlyContinue
```

Nếu có tiến trình đang chiếm cổng, xác định PID bằng:

```powershell
netstat -ano | findstr LISTENING | findstr ":80"
```

Dừng/đổi cổng ứng dụng đang chiếm cổng 80, hoặc chọn cổng khác trong `.env` và cập nhật port forwarding tương ứng. Có thể cần chạy PowerShell bằng quyền Administrator tùy cấu hình Windows.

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

1. Tại máy chủ, mở `http://127.0.0.1:80`.
2. Trên mạng ngoài (ví dụ điện thoại tắt Wi-Fi, dùng 4G/5G), mở `http://qhung.ddns.net`.
3. Kiểm tra API proxy: `http://qhung.ddns.net/api/v1/health/live`.
4. Đăng nhập bằng một tài khoản SQL thử nghiệm.
5. Không đưa mật khẩu thật qua mạng HTTP công cộng.

DDNS chỉ cập nhật bản ghi DNS về IP WAN; nó không tự mở port và không vượt qua CGNAT. Nếu router ở sau CGNAT hoặc ISP chặn kết nối vào, port forwarding sẽ không thể hoạt động.

## 7. Giới hạn

- Vite dev server phục vụ module phát triển, không phải deployment production; có thể để lộ nội dung mã nguồn frontend và không có hardening như web server production.
- HTTP không có mã hóa đường truyền. Mật khẩu SQL Login, cookie session và dữ liệu nghiệp vụ có thể bị nghe lén/chỉnh sửa trên đường truyền.
- Session và giới hạn đăng nhập sai nằm trong RAM backend. Giữ `BOOKSTORE_API_WORKERS=1`; khởi động lại backend làm người dùng phải đăng nhập lại.
- Không chạy server trên máy đang chứa dữ liệu nhạy cảm hoặc công khai với người lạ.
