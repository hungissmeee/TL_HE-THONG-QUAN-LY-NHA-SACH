# Cấu hình database cho BookHub Online

BookHub Online dùng một SQL Login dịch vụ riêng cho Shop. Tài khoản này thuộc role `rl_OnlineStoreApi`, không dùng SQL Login nhân viên và không được cấp `db_owner`.

## 1. Kiểm tra SQL Server và migrations

- SQL Server đang chạy, máy FastAPI truy cập được và database `CSDLQLNHASACH` tồn tại.
- SQL Server bật SQL Server Authentication (Mixed Mode).
- Đã áp dụng migrations theo thứ tự: `027`, `028`, `029`, `030`, `031`, `033`, `034`.
- Migration 033 cấp quyền sổ địa chỉ/đọc tracking.
- Migration 034 tạo kho session nhân viên, session khách Shop và bảng giới hạn tần suất dùng chung. Health endpoint `/api/v1/health/ready` sẽ trả 503 nếu chưa kết nối được các bảng này.

Khi dựng database mới, có thể chạy `database/script.sql` bằng tài khoản DBA. Khi cập nhật database đang dùng, hãy backup trước và chạy từng migration chưa được áp dụng; không chạy lại script khởi tạo database trên database hiện hữu.

## 2. Tạo SQL Login dịch vụ

Mở `database/setup_online_login.sql` trong SSMS. Thay mật khẩu mẫu bằng mật khẩu ngẫu nhiên mạnh rồi chạy bằng tài khoản DBA.

Script tạo login `bookhub_online_api`, database user cùng tên và chỉ thêm vào role `rl_OnlineStoreApi`. Không cấp `db_owner`. Không mở cổng SQL Server ra Internet.

## 3. Cấu hình file .env

Mở file `.env` ở thư mục gốc và đặt thông tin kết nối:

```dotenv
BOOKSTORE_SQL_SERVER=localhost
BOOKSTORE_SQL_DATABASE=CSDLQLNHASACH
BOOKSTORE_ONLINE_SQL_USER=bookhub_online_api
BOOKSTORE_ONLINE_SQL_PASSWORD="MAT_KHAU_BAN_VUA_TAO"
```

Biến `BOOKSTORE_SESSION_ENCRYPTION_KEY` được `start.ps1` tự tạo một lần nếu chưa có. Đây là khóa Fernet dùng mã hóa mật khẩu SQL nhân viên trong bảng session. **Không xóa, thay đổi, commit hoặc gửi khóa này.** Hãy backup `.env` vào nơi bảo mật cùng backup database. Mất khóa khiến các session nhân viên cũ không giải mã được; nhân viên sẽ phải đăng nhập lại sau khi thay khóa.

`.env` chứa mật khẩu SQL, khóa mã hóa session và bí mật VNPay. Không commit file này lên GitHub.

## 4. Áp dụng migration và khởi động

Trên database hiện hữu, chạy lần lượt những migration còn thiếu; đặc biệt là:

```text
database/migrations/033_storefront_customer_addresses_and_order_reads.sql
database/migrations/034_persistent_sessions_and_rate_limits.sql
```

Chạy SSMS bằng tài khoản DBA, chọn database `CSDLQLNHASACH`, rồi thực thi file. Sau đó dừng Backend cũ bằng Ctrl+C và chạy lại:

```powershell
.\start.ps1
```

Script kiểm tra/cài dependencies, tự tạo khóa session nếu cần và khởi động Backend, Admin, Caddy.

## 5. Xác minh migration và quyền SQL Login

Sau khi áp dụng migrations 027–034 và tạo login dịch vụ, mở `scripts/verify_online_database.sql` trong SSMS và chạy bằng tài khoản DBA. Đây là script chỉ đọc: không thay đổi schema hoặc dữ liệu. Script kiểm tra các bảng/index của migration 034, membership của `bookhub_online_api`, quyền CRUD trên ba bảng session/rate-limit và xác nhận tài khoản không có các quyền rộng như `db_owner`, `db_datareader`, `db_datawriter` hoặc đọc `HOA_DON`/`SAN_PHAM.GIANHAP`.

Kết quả cuối có `PassedChecks` và `FailedChecks`. Chỉ tiếp tục nghiệm thu khi mọi dòng đều là `PASS`. Nếu có `FAIL`, kiểm tra lại thứ tự migration và `database/setup_online_login.sql`; không cấp thêm `db_owner` để làm cho ứng dụng chạy được.

## 6. Kiểm tra dịch vụ

```powershell
Invoke-RestMethod https://qhung.ddns.net/api/v1/health/live
Invoke-RestMethod https://qhung.ddns.net/api/v1/health/ready
Invoke-RestMethod https://qhung.ddns.net/api/v1/storefront/products
Invoke-RestMethod https://qhung.ddns.net/api/v1/storefront/genres
```

- `live` xác nhận tiến trình FastAPI còn chạy.
- `ready` xác nhận kết nối SQL và ba bảng session/rate-limit hoạt động.
- `products` và `genres` xác nhận quyền đọc dữ liệu Shop.

Sau khi đăng nhập khách hàng, có thể kiểm tra `/api/v1/storefront/addresses` và `/api/v1/storefront/orders`. Khi chưa đăng nhập, các endpoint này trả 401 là đúng.

## 7. Lỗi thường gặp

- Lỗi 18456: kiểm tra mật khẩu SQL, Mixed Mode và trạng thái login.
- Không tìm thấy `rl_OnlineStoreApi`: chạy migration 028.
- SELECT/INSERT/UPDATE permission denied tại `DIA_CHI_KHACH_HANG`: chạy migration 033.
- Không tìm thấy `BOOKHUB_WEB_SESSION`, `BOOKHUB_STOREFRONT_SESSION` hoặc `BOOKHUB_RATE_LIMIT`: chạy migration 034.
- Health readiness trả 503: kiểm tra quyền của `bookhub_online_api`, biến kết nối và migration 034.
- Cảnh báo không giải mã được session: kiểm tra `BOOKSTORE_SESSION_ENCRYPTION_KEY` có giống khóa đã dùng khi tạo session hay không. Nếu khóa đã mất, đổi khóa mới và yêu cầu nhân viên đăng nhập lại.
- Không tìm thấy ODBC Driver 18: cài Microsoft ODBC Driver 18 trên máy backend.

Không dùng HTTP công khai cho Shop, không mở port 1433 ra Internet và không đưa thông tin đăng nhập thật vào log.
