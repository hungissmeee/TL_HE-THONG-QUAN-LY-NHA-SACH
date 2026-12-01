# API – Hệ thống quản lý nhà sách

Backend được xây dựng bằng FastAPI. Hiện đã có nền tảng xác thực SQL Login, quản lý phiên Redis, API sản phẩm, bốn danh mục (tác giả, thể loại, nhà xuất bản, thương hiệu), nhà cung cấp, phiếu nhập và hóa đơn. Các phân hệ đổi trả, khuyến mãi, nhân sự, ca làm việc và báo cáo vẫn đang được chuyển đổi theo từng giai đoạn.

## Kiến trúc xác thực

- Mỗi lần đăng nhập, backend mở kết nối SQL Server bằng chính SQL Login do nhân viên cung cấp.
- Backend kiểm tra `ORIGINAL_LOGIN()`, membership của database role và hồ sơ `NHAN_VIEN`; vai trò trong hồ sơ nhân viên phải khớp vai trò SQL. Admin phải là SQL Login `admin` thuộc `db_owner` và hồ sơ mang vai trò Quản trị hệ thống.
- Session ID ngẫu nhiên được gửi trong cookie `HttpOnly`; dữ liệu phiên lưu ở Redis.
- Mật khẩu SQL được mã hóa bằng Fernet trước khi lưu trong Redis. Khóa mã hóa chỉ nằm ở biến môi trường phía máy chủ.
- Mỗi request đã xác thực sẽ giải mã thông tin phía server, mở kết nối SQL bằng đúng danh tính đó và kiểm tra lại SQL role. Không dùng một SQL service account chung.
- Request thay đổi dữ liệu phải gửi CSRF token qua header `X-CSRF-Token` và cookie double-submit. Tên cookie được backend trả về cho frontend.
- Kết nối SQL được đóng sau request. Không chia sẻ connection giữa các phiên người dùng.

## Đổi namespace kỹ thuật sang BOOKSTORE

Từ phiên bản này, toàn bộ cấu hình môi trường sử dụng tiền tố `BOOKSTORE_*` (ví dụ `BOOKSTORE_SQL_SERVER`, `BOOKSTORE_REDIS_URL`, `BOOKSTORE_SESSION_ENCRYPTION_KEY`). Các biến cũ `BOOKHUB_*` không còn được đọc. Khi nâng cấp môi trường hiện tại, cần đổi tên các biến trong môi trường chạy và giữ nguyên giá trị cấu hình tương ứng, đặc biệt là giá trị khóa Fernet. Tên cookie và tiền tố khóa Redis mặc định cũng đã đổi sang `bookstore`; các session cũ không được nhận diện và người dùng cần đăng nhập lại. Không cần xóa thủ công các key Redis cũ; chúng tự hết hạn theo TTL trước đó.

## API hiện có

| Method | Endpoint | Mục đích |
|---|---|---|
| GET | `/api/v1/health/live` | Liveness check |
| GET | `/api/v1/health/ready` | Kiểm tra Redis |
| POST | `/api/v1/auth/login` | Xác thực SQL Login và tạo session |
| GET | `/api/v1/auth/me` | Lấy người dùng/role/quyền hiện tại |
| POST | `/api/v1/auth/change-password` | Đổi mật khẩu SQL Login hiện tại |
| POST | `/api/v1/auth/logout` | Thu hồi session |
| GET | `/api/v1/products` | Danh sách/tìm kiếm sản phẩm |
| GET | `/api/v1/products/permissions` | Quyền thao tác sản phẩm |
| GET | `/api/v1/products/next-code` | Mã sản phẩm dự kiến |
| GET | `/api/v1/products/lookups` | Dữ liệu tra cứu biểu mẫu |
| GET | `/api/v1/products/{product_code}` | Chi tiết sản phẩm |
| GET | `/api/v1/products/{product_code}/edit` | Dữ liệu phục vụ chỉnh sửa |
| POST/PUT/DELETE | `/api/v1/products` và `/api/v1/products/{product_code}` | Thêm, sửa, xóa mềm sản phẩm |
| GET | `/api/v1/catalogs/{catalog_type}` | Danh sách/tìm kiếm danh mục |
| GET | `/api/v1/catalogs/{catalog_type}/next-code` | Mã danh mục dự kiến |
| POST/PUT/DELETE | `/api/v1/catalogs/{catalog_type}` và `.../{record_code}` | Thêm, sửa, xóa mềm danh mục |
| GET | `/api/v1/suppliers` | Tìm kiếm nhà cung cấp, lọc cả trạng thái ngừng hoạt động |
| GET | `/api/v1/suppliers/permissions` | Quyền quản lý nhà cung cấp |
| GET | `/api/v1/suppliers/next-code` | Mã nhà cung cấp dự kiến (Quản lý/Admin) |
| GET | `/api/v1/suppliers/{supplier_code}` | Chi tiết nhà cung cấp |
| POST/PUT | `/api/v1/suppliers` và `/api/v1/suppliers/{supplier_code}` | Thêm/cập nhật nhà cung cấp (Quản lý/Admin) |
| PATCH | `/api/v1/suppliers/{supplier_code}/status` | Ngừng hoạt động/kích hoạt lại (Quản lý/Admin) |
| GET | `/api/v1/imports` | Tìm kiếm phiếu nhập theo ngày và từ khóa |
| GET | `/api/v1/invoices` | Tìm kiếm hóa đơn theo ngày và từ khóa |
| GET | `/api/v1/invoices/lookups` | Nhân viên, ca hiện tại, sản phẩm còn hàng và khuyến mãi |
| GET | `/api/v1/invoices/{invoice_code}` | Chi tiết hóa đơn |
| POST | `/api/v1/invoices` | Lập hóa đơn, kiểm tra lại giá/VAT/khuyến mãi và tồn kho trong SQL |
| POST | `/api/v1/invoices/{invoice_code}/cancel` | Hủy hóa đơn và hoàn tồn kho nếu không có phiếu đổi trả |
| GET | `/api/v1/imports/lookups` | Dữ liệu nhà cung cấp, sản phẩm và nhân viên để lập phiếu |
| GET | `/api/v1/imports/{import_code}` | Chi tiết phiếu, lịch sử kho và quyền sửa/hủy |
| POST | `/api/v1/imports` | Lập phiếu nhập và cập nhật tồn kho qua Stored Procedure |
| PUT | `/api/v1/imports/{import_code}/header` | Sửa nhà cung cấp/số hóa đơn NCC |
| PUT | `/api/v1/imports/{import_code}/details` | Sửa chi tiết, tồn kho và giá nhập bình quân |
| POST | `/api/v1/imports/{import_code}/cancel` | Hủy phiếu và hoàn tác tồn kho theo điều kiện SQL |

Tài liệu OpenAPI: `/api/docs`.

## Chạy local

1. Cài SQL Server ODBC Driver 18 và Redis.
2. Cài dependencies: `pip install -r backend/requirements.txt`.
3. Cấu hình các biến trong `backend/.env.example` ở môi trường chạy. Không commit file .env thật.
4. Sinh khóa Fernet: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
5. Chạy Redis và đặt `BOOKSTORE_SESSION_ENCRYPTION_KEY` cùng cấu hình SQL Server.
6. Từ thư mục gốc chạy: `uvicorn backend.app:app --host 127.0.0.1 --port 8000 --reload`.

Mặc định cookie Secure tắt để phát triển localhost. Khi triển khai thật bắt buộc dùng HTTPS và đặt `BOOKSTORE_COOKIE_SECURE=true`. Chỉ cho phép các origin frontend cụ thể; không cấu hình wildcard khi dùng credentials.

## Giới hạn và kiểm thử

- Redis là thành phần bắt buộc; không có fallback session in-memory.
- Thời gian không hoạt động mặc định 30 phút; thời hạn tuyệt đối 8 giờ.
- Giới hạn 5 lần đăng nhập sai / username / IP trong 60 giây.
- CI chạy unit/API tests với SQL và Redis giả lập; đây không thay thế kiểm thử tích hợp trên SQL Server thật.
- Trước production cần chạy script/migration trên database thử nghiệm, kiểm tra quyền từng SQL role, stored procedure và luồng đăng nhập/CRUD bằng tài khoản SQL thực.
