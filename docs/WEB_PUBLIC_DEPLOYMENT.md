# BookHub Online – triển khai HTTPS bằng Caddy trên Windows

## 1. Kiến trúc

- Shop công khai: Caddy lắng nghe TCP 80/443, tự chuyển HTTP sang HTTPS và phục vụ bản build tại `web/dist-shop`.
- API: Caddy proxy `/api/*` đến FastAPI ở `127.0.0.1:8000`.
- Admin: Vite lắng nghe `0.0.0.0:12345`, chỉ cho phép truy cập từ LAN qua Windows Firewall.
- SQL Server: chỉ truy cập nội bộ; tuyệt đối không forward port 1433 ra Internet.

| Phân hệ | Địa chỉ | Phạm vi |
|---|---|---|
| Shop | `https://hungissmeee.ddns.net` | Công khai |
| HTTP Shop | `http://hungissmeee.ddns.net` | Caddy chuyển sang HTTPS |
| Admin | `http://IP-LAN-MAY-CHU:12345` (trên máy chủ: `http://127.0.0.1:12345`) | Chỉ mạng LAN |
| API | `127.0.0.1:8000` | Chỉ máy chủ |

Admin hiện vẫn dùng HTTP trong LAN; không đăng nhập Admin trên Wi-Fi công cộng hoặc mạng không tin cậy. Shop công khai bắt buộc HTTPS.

## 2. Điều kiện trước khi chạy

1. Windows có Python, Node.js, Microsoft ODBC Driver 18 và `sqlcmd`. Caddy nhận HTTP challenge trên port 80 và phục vụ HTTPS trên port 443.
2. Cài Caddy và đảm bảo `caddy version` chạy được trong PowerShell; có thể đặt `caddy.exe` ở thư mục gốc repository.
3. Tên miền `hungissmeee.ddns.net` trỏ tới IP WAN hiện tại.
4. Router forward TCP 80 và 443 về máy chủ. Nếu ISP dùng CGNAT hoặc chặn inbound, cần xử lý với ISP hoặc dùng tunnel HTTPS.

Caddy tự xin/gia hạn chứng chỉ khi DNS đúng và cổng 80/443 có thể truy cập từ Internet.

## 3. Cấu hình .env và khóa session

Lần chạy đầu, `start.ps1` tạo `.env` từ `.env.example` và dừng để người quản trị điền thông tin SQL. Kiểm tra `BOOKSTORE_ONLINE_SQL_USER` và `BOOKSTORE_ONLINE_SQL_PASSWORD` trước khi chạy lại.

Các giá trị web chính:

```dotenv
BOOKSTORE_VITE_HOST=0.0.0.0
BOOKSTORE_VITE_PORT=12345
BOOKSTORE_API_HOST=127.0.0.1
BOOKSTORE_API_PORT=8000
BOOKSTORE_API_WORKERS=1
BOOKSTORE_API_PROXY_HEADERS=true
BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1
BOOKSTORE_STOREFRONT_URL=https://hungissmeee.ddns.net
BOOKSTORE_VNPAY_RETURN_URL=https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

Khi chạy lần đầu, `start.ps1` tự sinh `BOOKSTORE_SESSION_ENCRYPTION_KEY` và lưu vào `.env`. Khóa này dùng mã hóa mật khẩu SQL nhân viên trong kho session. Không xóa hoặc thay khóa; backup `.env` riêng tư cùng database. Nếu mất khóa, tất cả session nhân viên hiện tại sẽ buộc đăng nhập lại sau khi thay khóa.

Backend lưu session Shop, session Admin và bộ đếm chống dò trong SQL Server, nên session có thể được đọc từ worker khác và không mất khi tiến trình restart. API vẫn mặc định một worker; chỉ tăng `BOOKSTORE_API_WORKERS` sau khi đã kiểm tra tải SQL Server và connection pool.

## 4. Migrations

Trên database hiện hữu, backup trước rồi chạy những migration còn thiếu từ `database/migrations`. Các migration BookHub Online mới nhất là:

- `033_storefront_customer_addresses_and_order_reads.sql`
- `034_persistent_sessions_and_rate_limits.sql`

Có thể kiểm tra health sau khi cập nhật:

```powershell
Invoke-RestMethod https://hungissmeee.ddns.net/api/v1/health/live
Invoke-RestMethod https://hungissmeee.ddns.net/api/v1/health/ready
```

`ready` phải trả `status=ready`, `session_store=sqlserver` và `storefront_session_store=sqlserver`. Nếu trả 503, kiểm tra quyền SQL Login online, migration 034 và khóa mã hóa trong `.env`.

## 5. Chạy BookHub

Đóng Backend/Admin/Caddy cũ bằng Ctrl+C, sau đó ở thư mục gốc:

```powershell
.\start.ps1
```

Script kiểm tra dependencies, build Shop, validate Caddyfile rồi mở Backend, Admin và Caddy trong ba cửa sổ PowerShell. Giữ các cửa sổ chạy trong thời gian sử dụng.

Caddy phục vụ tệp tĩnh Shop, fallback các route frontend về `storefront.html`, proxy `/api/*` và tự chuyển HTTP sang HTTPS.

## 6. Windows Firewall và router

Mở PowerShell quyền Administrator:

```powershell
New-NetFirewallRule -DisplayName "BookHub Caddy HTTP HTTPS" -Direction Inbound -Protocol TCP -LocalPort 80,443 -RemoteAddress Any -Action Allow
New-NetFirewallRule -DisplayName "BookHub Admin LAN 12345" -Direction Inbound -Protocol TCP -LocalPort 12345 -RemoteAddress LocalSubnet -Action Allow
```

Chỉ forward TCP 80 và 443 đến máy Windows. Không forward 12345, 5173, 8000 hoặc SQL Server. Nếu trước đây có firewall rule cho phép Admin từ mọi IP, hãy xóa rule rộng đó.

## 7. Logs, health và backup

- Backend ghi log luân phiên hằng ngày tại `logs/bookhub-api-<pid>.log` (mỗi worker một file), giữ 14 ngày. Log không ghi request body, cookie, token hay query string.
- `/api/v1/health/live` kiểm tra tiến trình; `/api/v1/health/ready` kiểm tra SQL và kho session/rate-limit.
- Dùng `scripts/backup_database.ps1` để backup database và chạy `RESTORE VERIFYONLY`. SQL Server service account cần quyền ghi thư mục backup; Windows user chạy script cần quyền SQL BACKUP DATABASE.
- Đặt script trong Windows Task Scheduler, ví dụ chạy hằng ngày. Giữ bản backup ngoài máy chủ và kiểm tra restore định kỳ vào database riêng; VERIFYONLY không thay thế diễn tập restore.
- Backup file `.env` riêng tư cùng lúc với database vì trong đó có khóa giải mã session và bí mật tích hợp.

Ví dụ chạy backup:

```powershell
.\scripts\backup_database.ps1 -SqlServer localhost -BackupDirectory "D:\SQLBackups\BookHub" -RetentionDays 14
```

## 8. VNPay

Cả Return URL và IPN URL đều dùng HTTPS:

```text
https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/return
https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

Đăng ký IPN URL chính xác trong Merchant Sandbox. Return URL chỉ hiển thị trạng thái; IPN có chữ ký hợp lệ mới là căn cứ backend cập nhật thanh toán. Kiểm thử sandbox/live trên host thật vẫn cần cấu hình merchant credentials hợp lệ.

## 9. Giới hạn còn lại

- Admin UI là Vite development server, nên vẫn cần giới hạn LAN/VPN/firewall; chưa phải mô hình public production.
- Backup script có VERIFYONLY nhưng cần diễn tập restore định kỳ.
- Cần giám sát uptime và thông báo cảnh báo bên ngoài; health endpoints hiện cung cấp dữ liệu để tích hợp Uptime Kuma hoặc hệ thống giám sát khác.
- Cần kiểm thử thanh toán VNPay thực tế và hoàn thiện nghiệp vụ vận chuyển/đổi trả trước khi mở bán chính thức.
