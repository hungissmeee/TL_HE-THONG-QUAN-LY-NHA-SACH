# BookHub Online – triển khai Shop và Admin qua HTTPS bằng Caddy trên Windows

## 1. Kiến trúc và địa chỉ

Cả Shop và Admin dùng chung hostname công khai. Caddy là điểm vào duy nhất từ Internet, tự cấp/gia hạn TLS và phân tuyến theo đường dẫn:

| Phân hệ | Địa chỉ công khai | Dịch vụ nội bộ |
|---|---|---|
| Shop | `https://hungissmeee.ddns.net/` | Caddy phục vụ `web/dist-shop` |
| Admin | `https://hungissmeee.ddns.net/admin/` | Caddy proxy tới `127.0.0.1:12345` |
| FastAPI | `https://hungissmeee.ddns.net/api/` | Caddy proxy tới `127.0.0.1:8000` |

Port `12345` vẫn được giữ nguyên cho Admin, nhưng production không chạy Vite dev server. `start.ps1` build Admin thành tệp tĩnh tại `web/dist-admin`; một static server nhỏ bằng Python chỉ bind `127.0.0.1:12345`. Caddy bỏ prefix `/admin` trước khi proxy. Vite HMR và source dev server không được đưa ra Internet.

Caddy API quản trị nội bộ bị tắt bằng `admin off`. Không mở port 2019, 12345, 5173, 8000 hoặc SQL Server trên router.

## 2. Điều kiện trước khi chạy

1. Windows có Python, Node.js, Microsoft ODBC Driver 18 và SQL Server.
2. Cài Caddy, bảo đảm `caddy version` chạy được trong PowerShell.
3. DNS `hungissmeee.ddns.net` trỏ tới IP WAN hiện tại.
4. Router forward TCP 80 và 443 về máy Windows chạy Caddy.
5. Nếu ISP dùng CGNAT hoặc chặn inbound, cần xử lý với ISP hoặc dùng tunnel HTTPS có hỗ trợ hostname này.

Caddy tự xin và gia hạn chứng chỉ khi DNS đúng, port 80/443 truy cập được từ Internet và không có dịch vụ khác chiếm các cổng đó. Caddy lắng nghe port 80 để chuyển hướng và port 443 để phục vụ HTTPS.

## 3. Cấu hình .env và khóa session

Giữ file `.env` ở thư mục gốc. `start.ps1` sẽ bổ sung biến còn thiếu từ `.env.example`, giữ lại bí mật hiện có và ép Vite dev host về loopback.

Các cấu hình web chính:

```dotenv
BOOKSTORE_VITE_HOST=127.0.0.1
BOOKSTORE_VITE_PORT=12345
BOOKSTORE_API_HOST=127.0.0.1
BOOKSTORE_API_PORT=8000
BOOKSTORE_API_WORKERS=1
BOOKSTORE_API_PROXY_HEADERS=true
BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1
BOOKSTORE_SESSION_IDLE_SECONDS=604800
BOOKSTORE_SESSION_ABSOLUTE_SECONDS=604800
BOOKSTORE_STOREFRONT_URL=https://hungissmeee.ddns.net
BOOKSTORE_SMTP_HOST=smtp.example.com
BOOKSTORE_SMTP_PORT=587
BOOKSTORE_SMTP_USER=your-smtp-user
BOOKSTORE_SMTP_PASSWORD=your-smtp-password
BOOKSTORE_SMTP_FROM=no-reply@example.com
BOOKSTORE_SMTP_STARTTLS=true
BOOKSTORE_SMTP_SSL=false
BOOKSTORE_SMTP_TIMEOUT_SECONDS=10
BOOKSTORE_WEB_ALLOWED_ORIGINS=https://hungissmeee.ddns.net
```

Cấu hình SMTP bằng thông tin của nhà cung cấp email trước khi bật đăng ký Shop. Giữ mật khẩu SMTP trong `.env` riêng tư, không commit. Xem [cách cài CSDL BookHub](ONLINE_DATABASE_SETUP.md).

Giữ kín `BOOKSTORE_SESSION_ENCRYPTION_KEY`. Sao lưu `.env` ở nơi an toàn cùng bản sao lưu CSDL.

Session Admin và Shop được lưu trong SQL Server. Cả hai có thời hạn 7 ngày tuyệt đối và hết hạn sau 7 ngày không hoạt động. Nếu file `.env` hiện có hai giá trị cũ `1800` và `28800`, hãy sửa thủ công thành `604800` cho cả `BOOKSTORE_SESSION_IDLE_SECONDS` và `BOOKSTORE_SESSION_ABSOLUTE_SECONDS`; launcher không ghi đè biến đã tồn tại. Sau khi lưu, khởi động lại backend. Phiên được tạo trước khi đổi cấu hình vẫn giữ thời hạn cũ trong SQL; đăng nhập lại để nhận phiên mới 7 ngày.

Backend chỉ bind loopback port 8000 và chỉ nhận forwarded headers từ Caddy (127.0.0.1).

## 4. Cập nhật và khởi động

Dùng Ctrl+C để dừng Backend, Admin và Auto Build cũ (nếu có). Có thể giữ Caddy chạy nếu `Caddyfile` không thay đổi. Sau khi pull mã mới, mở PowerShell tại thư mục gốc.

Trên máy Windows mới, mở PowerShell tại thư mục dự án và chạy lệnh sau **một lần cho tài khoản Windows hiện tại**:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force
```

Thiết lập được lưu cho tài khoản Windows hiện tại và vẫn có hiệu lực sau khi đóng PowerShell hoặc khởi động lại máy; không cần chạy lại mỗi lần. `RemoteSigned` cho phép chạy script cục bộ; script mang dấu tải từ Internet cần chữ ký hợp lệ. Chỉ khi Windows chặn một file đã kiểm tra nguồn gốc, bỏ chặn riêng file đó, ví dụ `Unblock-File .\start.ps1`. Không cần quyền Administrator. Nếu Group Policy của tổ chức ghi đè chính sách, hãy liên hệ quản trị viên.

Tiếp tục pull mã và khởi chạy:

```powershell
git pull origin feature/bookhub-online
.\start.ps1
```

Khi khởi động, script cập nhật các biến còn thiếu trong `.env`, kiểm tra các cổng đang dùng và chạy `npm run build` trong `web`. Sau khi build thành công, script mở Backend, Admin và **BookHub - Auto Build** trong các cửa sổ PowerShell riêng. Nếu dùng `.\start-with-caddy.ps1`, script mở thêm Caddy và kiểm tra cả cổng 80 và 443.

Nếu Caddy chưa chạy, tại thư mục gốc chứa `Caddyfile`, đợi script hoàn tất rồi chạy.

```powershell
caddy run
```

Caddy tự đọc `Caddyfile` và phục vụ Shop từ `./web/dist-shop`. Giữ cửa sổ này mở. Khi thay đổi `Caddyfile`, dừng Caddy bằng Ctrl+C rồi chạy lại `caddy run`.

Cửa sổ Admin chạy `scripts/serve_admin.py` trên `127.0.0.1:12345`; không chạy `npm run dev:admin` trong cấu hình public production.

### Tự build và tải lại trên web công khai

Khi cài tính năng lần đầu, cập nhật mã trên máy chủ và khởi động lại với `Caddyfile` mới. Sau khi lưu xong công việc, tải lại một lần các tab đang mở từ bản cũ để nhận mã kiểm tra phiên bản.

- Giữ cửa sổ **BookHub - Auto Build** mở. Khi lưu hoặc kéo mã mới về **thư mục trên máy chủ**, tiến trình này phát hiện thay đổi trong `web/src`, hai tệp HTML, cấu hình Vite, TypeScript, `package.json` và tài nguyên tĩnh. Nó không tự kéo mã từ GitHub. Ảnh trong `web/public/assets/products` vẫn được phục vụ trực tiếp.
- Sau khi các lần lưu liên tiếp kết thúc, hệ thống kiểm tra TypeScript và build cả hai giao diện trong thư mục tạm. Nếu build lỗi, web giữ bản cũ và thử lại khi mã thay đổi. Nếu mã thay đổi giữa lúc build, hệ thống bỏ bản trung gian. Khi thành công, hệ thống đưa các tệp JS và CSS lên trước rồi thay từng trang HTML. Các tệp JS và CSS phiên bản cũ được giữ ít nhất 7 ngày để tab cũ còn tải được chức năng cần dùng.
- Tab đang xem kiểm tra phiên bản của từng giao diện mỗi **30 giây**, khi quay lại tab và khi có mạng trở lại. Khi có bản mới, tab tải lại URL hiện tại. Thay đổi riêng Shop không làm Admin tải lại và ngược lại.
- Tab đang nhập liệu sẽ hoãn cập nhật, kể cả khi đã rời ô hoặc lưu thất bại. Trang thanh toán, màn hình lập chứng từ và biểu mẫu đang mở được bảo vệ ngay cả khi chưa gõ. Đóng biểu mẫu hoặc chuyển trang sau khi hoàn tất để nhận bản mới. Không có thời hạn ép tải lại.
- Muốn dừng build tự động, nhấn Ctrl+C ở cửa sổ Auto Build. Muốn bật lại, chạy `npm run watch:public` trong `web`. Thêm `-NoWatch` khi khởi động để chỉ build một lần. Mã backend, cấu hình môi trường và thay đổi thư viện vẫn cần quy trình cập nhật riêng.

### Cập nhật ảnh sản phẩm khi web đang chạy

Khi nâng cấp từ bản cũ, dừng ba tiến trình Backend, Admin và Caddy, cập nhật mã nguồn rồi chạy `.\start-with-caddy.ps1` một lần ở thư mục gốc. Có thể dùng hai lệnh khởi động riêng ở trên. Tải lại các tab đang mở để nhận mã giao diện mới. Không cần chạy SQL cho bản sửa ảnh.

Sau đó, tải ảnh trong **Admin → Sản phẩm** hoặc chép vào `web/public/assets/products/` trên máy chủ. Giữ thư mục này khi thay bản triển khai và sao lưu cùng dữ liệu cửa hàng. Xem [quy tắc tên tệp và cách chọn ảnh đại diện](../web/public/assets/products/README.md).

## 5. Caddy routing và SSL

- `/api/*` được proxy tới FastAPI `127.0.0.1:8000`.
- `/admin` redirect sang `/admin/`.
- `/admin/*` được Caddy strip prefix `/admin` rồi proxy tới static server `127.0.0.1:12345`.
- Riêng `/admin/*` được phép xin quyền camera để [quét mã vạch tại quầy](../web/README.md#quét-mã-vạch-tại-quầy). Khi cập nhật từ bản cũ, khởi động lại Caddy để áp dụng `Permissions-Policy` mới. Shop vẫn chặn camera. Máy quét USB dạng bàn phím hoạt động độc lập với quyền này.
- `/assets/products/*` đọc trực tiếp từ `web/public/assets/products/`. Ảnh thiếu trả HTTP 404. Tệp cùng tên có thể thay ngay khi đang chạy.
- Các đường dẫn còn lại do Caddy phục vụ từ `web/dist-shop` và fallback về `storefront.html`.
- Admin build sử dụng Vite base path `/admin/`, vì vậy URL JS/CSS/assets tiếp tục đúng khi Caddy strip prefix.
- Caddy tự quản lý certificate HTTPS cho hostname; Shop, Admin và API đều sử dụng cùng TLS origin. Cookie Secure, HttpOnly, SameSite và CSRF tiếp tục do backend quản lý.

Không cần thêm DDNS record hoặc certificate hostname mới.

## 6. Windows Firewall và router

Mở PowerShell quyền Administrator, chỉ tạo rule inbound cho Caddy:

```powershell
New-NetFirewallRule -DisplayName "BookHub Caddy HTTP HTTPS" -Direction Inbound -Protocol TCP -LocalPort 80,443 -RemoteAddress Any -Action Allow
```

Nếu trước đây đã tạo rule cho Admin port 12345, xóa rule cũ:

```powershell
Get-NetFirewallRule -DisplayName "BookHub Admin LAN 12345" -ErrorAction SilentlyContinue |
    Remove-NetFirewallRule
```

Router chỉ forward TCP 80 và 443. Không forward 12345, 5173, 8000, 2019 hoặc SQL Server. Admin upstream chỉ bind loopback nên không thể truy cập trực tiếp từ thiết bị LAN/Internet qua IP máy chủ.

## 7. Kiểm tra sau triển khai

Chạy từ máy chủ:

```powershell
Invoke-RestMethod https://hungissmeee.ddns.net/api/v1/health/live
Invoke-RestMethod https://hungissmeee.ddns.net/api/v1/health/ready
Invoke-WebRequest https://hungissmeee.ddns.net/admin/ -UseBasicParsing
```

Kiểm tra:
- Shop mở tại `https://hungissmeee.ddns.net/`.
- Admin mở tại `https://hungissmeee.ddns.net/admin/` và hiển thị màn hình đăng nhập.
- Đăng nhập bằng SQL Login nhân viên đã được cấp quyền; thử một thao tác GET và một thao tác ghi có CSRF để xác nhận phiên cookie Secure hoạt động.
- Đăng xuất, đăng nhập lại và kiểm tra session vẫn tồn tại sau khi reload.
- `/admin` redirect `/admin/`.
- Port 12345 chỉ nghe trên `127.0.0.1`; không truy cập trực tiếp được từ thiết bị khác.
- HTTP port 80 chuyển sang HTTPS và trình duyệt nhận certificate hợp lệ.

Kiểm tra listener nội bộ:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 12345,8000,80,443 |
    Select-Object LocalAddress,LocalPort,OwningProcess
```

Port 12345 và 8000 phải bind `127.0.0.1`; Caddy lắng nghe public trên 80/443.

## 8. Logs, health và backup

- `start.ps1` mở hai cửa sổ riêng. Xem yêu cầu API trong **BookHub - Backend API**. Xem log Admin trong **BookHub - Admin** và log HTTPS trong cửa sổ chạy `caddy run`.
- Để kiểm tra, chạy `Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/live` trong PowerShell khác. Cửa sổ backend sẽ in một dòng có `request_id`, `method=GET`, `path=/api/v1/health/live`, `status=200` và `duration_ms`. Với đường dẫn động, log hiển thị mẫu như `/api/v1/online-orders/{order_code}`.
- Backend log xoay vòng tại `logs/bookhub-api-<pid>.log`, không ghi body, cookie, token hay query string.
- `/api/v1/health/live` kiểm tra tiến trình; `/api/v1/health/ready` kiểm tra SQL và kho session/rate-limit.
- Dùng `scripts/backup_database.ps1` để tạo backup COPY_ONLY có CHECKSUM và chạy `RESTORE VERIFYONLY`.
- Diễn tập restore thật bằng `scripts/restore_database_test.ps1`. Script tạo database tạm có tên riêng, chuyển toàn bộ data/log files sang thư mục thử nghiệm, chạy `DBCC CHECKDB`, rồi tự xóa database tạm khi thành công. Chỉ dùng `-KeepRestoredDatabase` khi cần giữ database để kiểm tra thủ công.
- Chạy PowerShell trên máy SQL Server; tài khoản SQL Server service phải có quyền đọc file backup và ghi vào thư mục restore. Không trỏ thư mục restore vào thư mục data đang vận hành.
- Chính sách `CurrentUser` đã cấu hình ở đầu mục 4 vẫn áp dụng trong mọi cửa sổ PowerShell mới; không cần chạy lại mỗi lần.
- Ví dụ:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force
.\scripts\backup_database.ps1 -SqlServer localhost -Database CSDLQLNHASACH -BackupDirectory "C:\SQLBackups\BookHub"

.\scripts\restore_database_test.ps1 -SqlServer localhost -BackupFile "C:\SQLBackups\BookHub\CSDLQLNHASACH-YYYYMMDD-HHMMSS.bak" -RestoreDirectory "C:\SQLRestoreTests\BookHub"
```

- Backup `.env` riêng tư cùng database, đặc biệt khóa `BOOKSTORE_SESSION_ENCRYPTION_KEY`; lưu bản sao ngoài máy chủ.

## 9. VNPay

Return URL và IPN URL không thay đổi:

```text
https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/return
https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

## 10. Bảo vệ Admin

Admin công khai qua HTTPS nên bất kỳ ai cũng có thể nhìn thấy màn hình đăng nhập; dữ liệu và thao tác vẫn cần SQL Login nhân viên hợp lệ, kiểm tra quyền SQL ở mỗi request, CSRF và giới hạn đăng nhập. Không dùng tài khoản SQL có quyền quản trị database cho người dùng thường. Nếu muốn giới hạn thêm nguồn truy cập, có thể bổ sung VPN hoặc IP allowlist ở Caddy/Firewall.

## 11. Nghiệm thu vận hành trước khi mở bán

### Diễn tập tách biệt

Trong CI, bài `test_verified_backup_restores_data_and_service_role_in_isolation` chạy phần SQL của hai script PowerShell trên SQL Server 2022 tạm. Bài kiểm tra dùng bản sao riêng, so sánh số đơn và trạng thái thanh toán, chạy `DBCC CHECKDB`, xác nhận quyền của login `bookhub_online_api` và kiểm tra từ chối ghi đè. File backup tạm nằm trong container CI. Tài khoản dịch vụ cùng quyền truy cập thư mục thật trên Windows cần được kiểm tra riêng theo mục 8.

Sau khi build cả hai giao diện, có thể chạy bài HTTPS với Caddy trong PATH từ thư mục gốc.

```powershell
python -m unittest tests.caddy_https -v
```

Bài này dùng bản sao Caddyfile, cổng loopback tạm, chứng chỉ chỉ tin cậy trong tiến trình thử và IP nguồn 127.0.0.2. Bài kiểm tra bao gồm tải tài nguyên Shop và Admin, cookie Secure, giới hạn tra cứu, webhook GHN, chữ ký IPN và log khi upstream ngừng hoạt động. Dữ liệu SQL được mô phỏng. Không cần DNS, tài khoản vận chuyển hay giao dịch thanh toán thật.

### Kiểm tra sau khi khởi động lại

CI khởi chạy `python -m backend` hai lần trên bản sao SQL bằng cùng khóa phiên và một Shop ID thử không có vận đơn. CI kiểm tra phiên khách còn hiệu lực, API sẵn sàng và mỗi tiến trình chạy xong lượt quét đầu của cả hai tác vụ.

Trên máy Windows, `start.ps1` mở các tiến trình khi được chạy. Script không đăng ký dịch vụ tự khởi động. Khi diễn tập khởi động lại máy, kiểm tra cơ chế khởi chạy đang dùng trước khi chạy launcher thủ công để tránh tạo tiến trình trùng. Kiểm tra URL công khai theo mục 7, sau đó kiểm tra log của tiến trình mới.

```powershell
$BootTime = (Get-CimInstance Win32_OperatingSystem).LastBootUpTime
Get-ChildItem .\logs\bookhub-api-*.log | Where-Object { $_.LastWriteTime -ge $BootTime } |
    Select-String -Pattern 'first scan completed|tracking disabled|expiry worker is disabled|Đồng bộ lỗi'
```

Cần có cả `Order expiry and completion first scan completed` và `GHN tracking first scan completed` sau lần khởi động. Kiểm tra cấu hình SQL và GHN nếu thiếu một trong hai dòng. Với nhiều tiến trình API, tác vụ nền chạy ở tiến trình cha. Kiểm tra thêm chứng chỉ công khai, IP khách từ mạng ngoài và quyền truy cập thư mục backup trước khi quyết định mở bán.

### Theo dõi công việc trên trang Tổng quan

Chọn một thẻ trạng thái để xem danh sách tương ứng. Thẻ **Đơn chờ xác nhận** tính cả đơn đang chờ VNPay và ghi riêng số đơn này. Mục tồn kho trừ lượng giữ còn hiệu lực, tách sản phẩm còn 1–5 đơn vị khỏi hàng đã hết và loại sản phẩm đã xóa mềm. Chọn sản phẩm để tra theo mã.

Quản lý và Admin có hai nhóm trong **Đơn cần xử lý**. Chọn mã đơn để mở chi tiết. Mỗi trang hiển thị tối đa 5 đơn, mới nhất trước.

- **Chờ xác nhận** gồm đơn mới đặt theo hình thức COD hoặc đã thanh toán qua VNPay. Đơn đã hết hạn giữ hàng hoặc chờ thanh toán không vào nhóm này.
- **Chưa hoàn tất** gồm đơn đã xác nhận cần chuẩn bị, đang chuẩn bị, đang giao hoặc đã giao nhưng khách chưa xác nhận nhận hàng. Đơn rời nhóm khi khách xác nhận hoặc hệ thống tự hoàn tất sau 24 giờ kể từ lúc giao thành công.

Không giới hạn ngày đặt hay hãng vận chuyển. Đơn mới và đơn vừa xác nhận chưa cần mã vận đơn. Từ bước đang chuẩn bị, Tổng quan chỉ lấy đơn có mã trên vận đơn mới nhất. Đơn thiếu mã, đã hủy, hoàn trả hoặc đã hoàn tất vẫn tra cứu được tại **Đơn hàng online**. Các [bộ lọc nghiệp vụ](GHN_SETUP.md#lọc-đơn-cần-xử-lý) trên trang đó vẫn hoạt động độc lập.

Trong log backend, mức ERROR báo lỗi tra cứu lặp theo mã nội bộ MAVD hoặc lỗi đọc danh sách đồng bộ. Cảnh báo xuất hiện ở lần thứ 3 liên tiếp, sau đó ở mỗi bội số của 30. Bộ đếm nằm trong tiến trình và đặt lại sau lần thành công hoặc khi khởi động lại. Mốc cảnh báo không tự thay đổi trạng thái đơn.

Chạy backend qua `python -m backend` để dùng cấu hình log an toàn và khởi động tác vụ nền. Khi tra log, dùng X-Request-ID do máy chủ trả về. Tránh sao chép URL callback, cookie, khóa GHN hoặc thông tin khách vào phiếu hỗ trợ.
