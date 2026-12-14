# Cấu hình database cho BookHub Online

Thông báo “Phân hệ bán hàng online chưa được cấu hình kết nối cơ sở dữ liệu” xuất hiện khi backend thiếu một hoặc cả hai biến BOOKSTORE_ONLINE_SQL_USER, BOOKSTORE_ONLINE_SQL_PASSWORD, hoặc SQL Login dịch vụ không kết nối được.

BookHub Online dùng SQL Login dịch vụ riêng, không dùng tài khoản nhân viên hoặc khách hàng.

## 1. Kiểm tra database và migrations

- SQL Server đang chạy và máy FastAPI truy cập được.
- Database CSDLQLNHASACH tồn tại.
- Đã áp dụng migrations theo đúng thứ tự: 027, 028, 029, 030, 031 và 033. Xem các file trong database/migrations; không bỏ qua migration 033 vì migration này cấp quyền CRUD sổ địa chỉ và đọc thông tin vận đơn/lịch sử tracking.
- SQL Server bật SQL Server Authentication (Mixed Mode).

Khi dựng database mới, dùng database/script.sql theo hướng dẫn cài đặt tổng thể. Khi cập nhật database hiện hữu, backup trước và chỉ chạy những migration chưa được áp dụng.

## 2. Tạo SQL Login dịch vụ

Mở database/setup_online_login.sql bằng SSMS. Thay mật khẩu mẫu bằng một mật khẩu ngẫu nhiên mạnh, sau đó chạy toàn bộ script bằng tài khoản DBA.

Script tạo login bookhub_online_api, database user cùng tên và chỉ thêm vào role rl_OnlineStoreApi. Không cấp db_owner.

## 3. Cấu hình file .env

Mở file .env ở thư mục gốc và đặt:

```dotenv
BOOKSTORE_SQL_SERVER=localhost
BOOKSTORE_SQL_DATABASE=CSDLQLNHASACH
BOOKSTORE_ONLINE_SQL_USER=bookhub_online_api
BOOKSTORE_ONLINE_SQL_PASSWORD="MAT_KHAU_BAN_VUA_TAO"
```

Nếu SQL Server ở máy khác, sửa BOOKSTORE_SQL_SERVER thành tên máy/instance mà backend truy cập được. Không commit hoặc gửi file .env.

## 4. Khởi động lại và kiểm tra

Dừng cửa sổ backend bằng Ctrl+C, chạy lại:

```powershell
.\start.ps1
```

Kiểm tra API công khai:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/storefront/products
Invoke-RestMethod http://127.0.0.1:8000/api/v1/storefront/genres
```

Kết quả kết nối thành công là JSON có thuộc tính items. Sau khi đăng nhập khách hàng, kiểm tra thêm API /api/v1/storefront/addresses và /api/v1/storefront/orders. Khi chưa đăng nhập, hai API yêu cầu tài khoản có thể trả về 401; đó là hành vi đúng.

## 5. Nếu vẫn lỗi

- Lỗi 18456: kiểm tra password, Mixed Mode và trạng thái SQL Login.
- Không tìm thấy rl_OnlineStoreApi: kiểm tra đã chạy migration 028 chưa.
- SELECT/INSERT/UPDATE permission denied ở DIA_CHI_KHACH_HANG: chạy migration 033 bằng tài khoản DBA.
- Cannot open database: kiểm tra tên database, quyền user và SQL Server instance.
- Không tìm thấy ODBC Driver 18: cài Microsoft ODBC Driver 18 trên máy backend.

Không mở cổng SQL Server ra Internet. Website công khai cần HTTPS; không dùng tài khoản/mật khẩu thật trên môi trường HTTP hoặc máy chủ thử nghiệm không tin cậy.
