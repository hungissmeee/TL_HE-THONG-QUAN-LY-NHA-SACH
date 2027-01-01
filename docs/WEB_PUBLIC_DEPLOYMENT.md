# BookHub Online – triển khai Shop và Admin qua HTTPS bằng Caddy trên Windows

## 1. Kiến trúc và địa chỉ

Cả Shop và Admin dùng chung hostname công khai. Caddy là điểm vào duy nhất từ Internet, tự cấp/gia hạn TLS và phân tuyến theo đường dẫn:

| Phân hệ | Địa chỉ công khai | Dịch vụ nội bộ |
|---|---|---|
| Shop | `https://hungissmeee.ddns.net/` | Caddy phục vụ `web/dist-shop` |
| Admin | `https://hungissmeee.ddns.net/admin/` | Caddy đọc trực tiếp dist-admin |
| FastAPI | `https://hungissmeee.ddns.net/api/` | Caddy proxy tới `127.0.0.1:8000` |

Cổng 127.0.0.1:12345 chỉ phục vụ chế độ cục bộ. Khi dùng HTTPS, Caddy đọc cả hai bản build và chỉ chuyển API cho backend.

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

Dùng Ctrl+C để dừng Backend và Admin cũ. Có thể giữ Caddy chạy nếu `Caddyfile` không thay đổi. Sau khi pull mã mới, mở PowerShell tại thư mục gốc.

Trên máy Windows mới, mở PowerShell tại thư mục dự án và chạy lệnh sau **một lần cho tài khoản Windows hiện tại**:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force
```

Thiết lập được lưu cho tài khoản Windows hiện tại và vẫn có hiệu lực sau khi đóng PowerShell hoặc khởi động lại máy; không cần chạy lại mỗi lần. `RemoteSigned` cho phép chạy script cục bộ; script mang dấu tải từ Internet cần chữ ký hợp lệ. Chỉ khi Windows chặn một file đã kiểm tra nguồn gốc, bỏ chặn riêng file đó, ví dụ `Unblock-File .\start.ps1`. Không cần quyền Administrator. Nếu Group Policy của tổ chức ghi đè chính sách, hãy liên hệ quản trị viên.

Sau khi kiểm tra biến môi trường, dừng các tiến trình cũ và chạy từ thư mục dự án.

~~~powershell
.\start-with-caddy.ps1
~~~

Chương trình kiểm tra cổng 80, 443 và 8000 trước khi cập nhật cấu hình. Mỗi lần build tạo một thư mục riêng dưới web/.releases. Chỉ sau khi hai tệp HTML và tài nguyên tham chiếu hợp lệ, thư mục tạm mới được đổi tên và đường dẫn BOOKHUB_RELEASE mới được chuyển cho tiến trình con. Caddy khởi chạy sau khi API sẵn sàng. Kiểm tra cả hai trang và ghi lại mã thư mục đã hoạt động tốt.

Để quay lui, dừng Caddy và API, khôi phục phiên bản API tương thích nếu cần, rồi chạy lệnh sau với mã thư mục đã kiểm tra.

~~~powershell
.\start-with-caddy.ps1 -ReleaseId "YYYYMMDD-HHMMSS-xxxxxxxxxxxx" -SkipInstall
~~~

Hai bản build gần nhất được giữ lại các chunk có hash để tab đang mở có thể tiếp tục tải. Không xóa bản đang dùng hoặc bản dự phòng. Chỉ quản trị viên được thay đổi cây bản phát hành. Thư mục ảnh chỉ cho phép dịch vụ ghi tệp ảnh thường, cấm symlink và junction. Luồng khởi động từ chối liên kết trong cây public hoặc bản build. Dùng start.ps1 cho máy cục bộ. Nếu chạy Caddy thủ công, đặt BOOKHUB_RELEASE trước khi chạy, hoặc dùng hai thư mục web/dist-admin và web/dist-shop được tạo bằng npm run build.

### Cập nhật ảnh sản phẩm khi web đang chạy

Sau đó, tải ảnh trong **Admin → Sản phẩm** hoặc chép vào `web/public/assets/products/` trên máy chủ. Giữ thư mục này khi thay bản triển khai và sao lưu cùng dữ liệu cửa hàng. Xem [quy tắc tên tệp và cách chọn ảnh đại diện](../web/public/assets/products/README.md).

## 5. Caddy routing và SSL

- `/api/*` được proxy tới FastAPI `127.0.0.1:8000`.
- `/admin` redirect sang `/admin/`.
- `/admin/*` được Caddy strip prefix `/admin` rồi đọc trực tiếp dist-admin.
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
- Khi chạy cục bộ, port 12345 chỉ nghe trên `127.0.0.1`; không truy cập trực tiếp được từ thiết bị khác.
- HTTP port 80 chuyển sang HTTPS và trình duyệt nhận certificate hợp lệ.

Kiểm tra listener nội bộ:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 12345,8000,80,443 |
    Select-Object LocalAddress,LocalPort,OwningProcess
```

Chỉ API 8000 và máy chủ cục bộ tùy chọn 12345 được bind `127.0.0.1`; Caddy lắng nghe public trên 80/443.

## 8. Logs, health và backup

- `start.ps1` mở hai cửa sổ riêng. Xem yêu cầu API trong **BookHub - Backend API**. Xem log Admin trong **BookHub - Admin** và log HTTPS trong cửa sổ chạy `caddy run`.
- Để kiểm tra, chạy `Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/live` trong PowerShell khác. Cửa sổ backend sẽ in một dòng có `request_id`, `method=GET`, `path=/api/v1/health/live`, `status=200` và `duration_ms`. Với đường dẫn động, log hiển thị mẫu như `/api/v1/online-orders/{order_code}`.
- Backend log xoay vòng tại `logs/bookhub-api-<pid>.log`, không ghi body, cookie, token hay query string.
- `/api/v1/health/live` kiểm tra tiến trình; `/api/v1/health/ready` kiểm tra SQL và kho phiên.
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

Bất kỳ ai cũng có thể mở màn hình đăng nhập Admin qua HTTPS. API vẫn xác thực SQL Login nhân viên, kiểm tra quyền SQL trên mỗi yêu cầu và kiểm tra CSRF khi ghi dữ liệu.

BookHub cho phép thử mật khẩu, yêu cầu gửi email, tra cứu đơn, lấy báo giá và gửi tin nhắn liên tục. Khi mở dịch vụ ra Internet, điều này làm tăng nguy cơ dò mật khẩu, dò thông tin đơn hàng, gửi thư rác và tăng tải máy chủ. SQL Server, máy chủ thư và GHN vẫn có thể áp dụng chính sách riêng. Không dùng tài khoản SQL có quyền quản trị database cho người dùng thường. Nếu muốn giới hạn thêm nguồn truy cập, có thể bổ sung VPN hoặc IP allowlist ở Caddy/Firewall.

## 11. Nghiệm thu vận hành trước khi mở bán

### Diễn tập tách biệt

Trong CI, bài `test_verified_backup_restores_data_and_service_role_in_isolation` chạy phần SQL của hai script PowerShell trên SQL Server 2022 tạm. Bài kiểm tra dùng bản sao riêng, so sánh số đơn và trạng thái thanh toán, chạy `DBCC CHECKDB`, xác nhận quyền của login `bookhub_online_api` và kiểm tra từ chối ghi đè. File backup tạm nằm trong container CI. Tài khoản dịch vụ cùng quyền truy cập thư mục thật trên Windows cần được kiểm tra riêng theo mục 8.

Sau khi build cả hai giao diện, có thể chạy bài HTTPS với Caddy trong PATH từ thư mục gốc.

```powershell
python -m unittest tests.caddy_https -v
```

Bài này dùng bản sao Caddyfile, cổng loopback tạm, chứng chỉ chỉ tin cậy trong tiến trình thử và IP nguồn 127.0.0.2. Bài kiểm tra bao gồm tải tài nguyên Shop và Admin, cookie Secure, tra cứu đơn liên tiếp, webhook GHN, chữ ký IPN và log khi upstream ngừng hoạt động. Dữ liệu SQL được mô phỏng. Không cần DNS, tài khoản vận chuyển hay giao dịch thanh toán thật.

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

Trang đọc dữ liệu SQL Server khi mở, khi bấm **Làm mới** và khi sang ngày mới theo giờ Việt Nam. Mỗi biểu đồ có bộ lọc thời gian riêng. Bản cập nhật này dùng các thủ tục báo cáo đang có trên BookHub.

Quản trị viên, Quản lý và Kế toán có quyền xem doanh thu và hàng bán chạy.

- **Doanh thu** tính từ đầu ngày, tháng và quý dương lịch đến thời điểm cập nhật. Để đối chiếu, xem cột **Sau hoàn** trong báo cáo [Doanh số theo kênh](REPORTS.md). Quầy ghi nhận hóa đơn hợp lệ, Shop ghi nhận đơn đã giao. Doanh thu trừ giảm giá và tiền hàng đã hoàn, không cộng phí giao hàng hay cộng lại khoản thu hộ. Ngày có nhiều tiền hoàn có thể âm.
- **Biểu đồ doanh thu** hiển thị từng ngày trong 7 ngày qua hoặc tháng này, từng tháng trong quý này. Chạm vào một mốc để xem số tiền. Ngày không phát sinh doanh thu được tính bằng 0.
- **Bán chạy** xếp sáu vị trí đầu theo số lượng bán trước đổi trả, tách màu cho quầy và Shop. Người có quyền **Nhóm sản phẩm** xem được cả xếp hạng nhóm và từng mã. Hệ thống cộng toàn bộ mã thuộc [nhóm hiện tại](PRODUCT_GROUPS.md) trước khi xếp hạng. Hàng lẻ vẫn có trong bảng sản phẩm. Khi chưa có nhóm phát sinh bán hàng, trang hiện bảng sản phẩm.

Quản trị viên, Quản lý và Nhân viên kho thấy cảnh báo tồn kho và tiến độ đơn online. Bấm số lượng **sắp hết** hoặc **hết hàng** ở đầu trang để đến đúng danh sách. **Ngưỡng** mặc định là 5 và được nhớ trên trình duyệt. Hàng sắp hết còn từ 1 đến ngưỡng đã chọn. Hàng hết có số lượng khả dụng bằng 0 hoặc âm. Số lượng khả dụng đã trừ lượng giữ còn hiệu lực cho đơn Shop và giao dịch VNPAY tại quầy. Danh sách bỏ qua sản phẩm đã xóa mềm. Chọn sản phẩm để tra theo mã.

Trên thanh cảnh báo cạnh tiêu đề **Tổng quan**, chọn số đơn hàng **chờ xác nhận**, **cần chuẩn bị** hoặc **đang giao** để xem danh sách tương ứng. Số đơn hàng chờ xác nhận bao gồm đơn đang chờ VNPAY. Rê chuột lên mục này để xem riêng số đơn còn chờ thanh toán. Người có quyền báo cáo còn thấy số sản phẩm **có nguy cơ hết hàng** và **tồn lâu** theo [bộ lọc cảnh báo](REPORTS.md#cảnh-báo-trên-tổng-quan).

Quản lý và Admin có hai nhóm trong **Đơn cần xử lý**. Chọn mã đơn để mở chi tiết. Mỗi trang hiển thị tối đa 5 đơn, mới nhất trước.

- **Chờ xác nhận** gồm đơn mới đặt theo hình thức COD hoặc đã thanh toán qua VNPay. Đơn đã hết hạn giữ hàng hoặc chờ thanh toán không vào nhóm này.
- **Chưa hoàn tất** gồm đơn đã xác nhận cần chuẩn bị, đang chuẩn bị, đang giao hoặc đã giao nhưng khách chưa xác nhận nhận hàng. Đơn rời nhóm khi khách xác nhận hoặc hệ thống tự hoàn tất sau 24 giờ kể từ lúc giao thành công.

Không giới hạn ngày đặt hay hãng vận chuyển. Đơn mới và đơn vừa xác nhận chưa cần mã vận đơn. Từ bước đang chuẩn bị, Tổng quan chỉ lấy đơn có mã trên vận đơn mới nhất. Đơn thiếu mã, đã hủy, hoàn trả hoặc đã hoàn tất vẫn tra cứu được tại **Đơn hàng online**. Các [bộ lọc nghiệp vụ](GHN_SETUP.md#lọc-đơn-cần-xử-lý) trên trang đó vẫn hoạt động độc lập.

Trong log backend, mức ERROR báo lỗi tra cứu lặp theo mã nội bộ MAVD hoặc lỗi đọc danh sách đồng bộ. Cảnh báo xuất hiện ở lần thứ 3 liên tiếp, sau đó ở mỗi bội số của 30. Bộ đếm nằm trong tiến trình và đặt lại sau lần thành công hoặc khi khởi động lại. Mốc cảnh báo không tự thay đổi trạng thái đơn.

Chạy backend qua `python -m backend` để dùng cấu hình log an toàn và khởi động tác vụ nền. Khi tra log, dùng X-Request-ID do máy chủ trả về. Tránh sao chép URL callback, cookie, khóa GHN hoặc thông tin khách vào phiếu hỗ trợ.
