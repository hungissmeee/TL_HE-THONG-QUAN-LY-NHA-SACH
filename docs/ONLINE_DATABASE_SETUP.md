# Cấu hình database cho BookHub Online

Thông báo “Phân hệ bán hàng online chưa được cấu hình kết nối cơ sở dữ liệu” xuất hiện khi backend không có một hoặc cả hai biến `BOOKSTORE_ONLINE_SQL_USER`, `BOOKSTORE_ONLINE_SQL_PASSWORD`.

BookHub Online dùng SQL Login dịch vụ riêng, không dùng tài khoản nhân viên hoặc khách hàng.

## 1. Kiểm tra database

- SQL Server đang chạy và máy FastAPI truy cập được.
- Database `CSDLQLNHASACH` tồn tại.
- Đã chạy migrations `027` đến `032` theo thứ tự.
- SQL Server bật SQL Server Authentication (Mixed Mode).

## 2. Tạo SQL Login dịch vụ

Mở `database/setup_online_login.sql` bằng SSMS. Thay mật khẩu mẫu bằng một mật khẩu ngẫu nhiên mạnh, sau đó chạy toàn bộ script bằng tài khoản DBA.

Script tạo login `bookhub_online_api`, database user cùng tên và chỉ thêm vào role `rl_OnlineStoreApi`. Không cấp `db_owner`.

## 3. Cấu hình file .env

Mở file `.env` ở thư mục gốc và đặt:

```dotenv
BOOKSTORE_SQL_SERVER=localhost
BOOKSTORE_SQL_DATABASE=CSDLQLNHASACH
BOOKSTORE_ONLINE_SQL_USER=bookhub_online_api
BOOKSTORE_ONLINE_SQL_PASSWORD="MAT_KHAU_BAN_VUA_TAO"
```

Nếu SQL Server ở máy khác, sửa `BOOKSTORE_SQL_SERVER` thành tên máy/instance mà backend truy cập được. Không commit hoặc gửi file `.env`.

## 4. Khởi động lại và kiểm tra

Dừng cửa sổ backend bằng Ctrl+C, chạy lại:

```powershell
.\start.ps1
```

Kiểm tra:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/storefront/products
```

Kết quả kết nối thành công là JSON có thuộc tính `items` (mảng rỗng vẫn là kết nối thành công).

## 5. Nếu vẫn lỗi

- Lỗi 18456: kiểm tra password, Mixed Mode và trạng thái SQL Login.
- Không tìm thấy `rl_OnlineStoreApi`: chạy lại migrations 027–031.
- Shop không hiển thị sản phẩm: chạy migration 032. Migration này công bố các sản phẩm chưa xóa đang có và đặt mặc định hiển thị cho sản phẩm tạo mới.
- Kiểm tra cờ hiển thị: `SELECT MASP, TENSP, HIEN_THI_ONLINE FROM dbo.SAN_PHAM WHERE ISNULL(IS_DELETED, 0) = 0;`
- Cannot open database: kiểm tra tên database, quyền user và SQL Server instance.
- Không tìm thấy ODBC Driver 18: cài Microsoft ODBC Driver 18 trên máy backend.

Không mở cổng SQL Server ra Internet. HTTP không mã hóa dữ liệu; chỉ dùng dữ liệu/tài khoản thử nghiệm.
