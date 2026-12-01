# BookHub Web API – Giai đoạn 1

Backend được xây dựng bằng FastAPI. Giai đoạn này triển khai nền tảng xác thực SQL Login, quản lý phiên và các endpoint kiểm tra trạng thái; chưa chuyển các phân hệ nghiệp vụ.

## Kiến trúc xác thực

- Mỗi lần đăng nhập, backend mở kết nối SQL Server bằng chính SQL Login do nhân viên cung cấp.
- Backend kiểm tra `ORIGINAL_LOGIN()`, membership của các database role và hồ sơ `NHAN_VIEN`. Admin phải là SQL Login `admin` thuộc `db_owner`; nhân viên phải thuộc đúng một trong bốn role ứng dụng.
- Session ID ngẫu nhiên được gửi trong cookie `HttpOnly`; dữ liệu phiên lưu ở Redis.
- Mật khẩu SQL được mã hóa bằng Fernet trước khi lưu trong Redis. Khóa mã hóa chỉ nằm ở biến môi trường phía máy chủ.
- Mỗi request đã xác thực sẽ giải mã thông tin phía server, mở kết nối SQL bằng đúng danh tính đó và kiểm tra lại SQL role. Không dùng một SQL service account chung.
- Request thay đổi dữ liệu phải gửi CSRF token qua header `X-CSRF-Token` và cookie double-submit.
- Kết nối SQL được đóng sau request. Không chia sẻ connection giữa các phiên người dùng.

## API hiện có

| Method | Endpoint | Mục đích |
|---|---|---|
| GET | `/api/v1/health/live` | Liveness check |
| GET | `/api/v1/health/ready` | Kiểm tra Redis |
| POST | `/api/v1/auth/login` | Xác thực SQL Login và tạo session |
| GET | `/api/v1/auth/me` | Lấy người dùng/role/quyền hiện tại |
| POST | `/api/v1/auth/change-password` | Đổi mật khẩu SQL Login hiện tại |
| POST | `/api/v1/auth/logout` | Thu hồi session |

Tài liệu OpenAPI: `/api/docs`.

## Chạy local

1. Cài SQL Server ODBC Driver 18 và Redis.
2. Cài dependencies: `pip install -r backend/requirements.txt`.
3. Cấu hình các biến trong `backend/.env.example` ở môi trường chạy. Không commit file .env thật.
4. Sinh khóa Fernet: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
5. Chạy Redis và đặt `BOOKHUB_SESSION_ENCRYPTION_KEY` cùng cấu hình SQL Server.
6. Từ thư mục gốc chạy: `uvicorn backend.app:app --host 127.0.0.1 --port 8000 --reload`.

Mặc định cookie Secure tắt để phát triển localhost. Khi triển khai thật bắt buộc dùng HTTPS và đặt `BOOKHUB_COOKIE_SECURE=true`. Chỉ cho phép các origin frontend cụ thể; không cấu hình wildcard khi dùng credentials.

## Giới hạn hiện tại

- Redis là thành phần bắt buộc; không có fallback session in-memory.
- Thời gian không hoạt động mặc định 30 phút; thời hạn tuyệt đối 8 giờ.
- Giới hạn 5 lần đăng nhập sai / username / IP trong 60 giây.
- API nghiệp vụ, giao diện React và kiểm thử tích hợp với SQL Server sẽ được triển khai ở các giai đoạn tiếp theo.
- CI chạy unit/API tests với SQL và Redis giả lập; cần kiểm thử trên SQL Server thật trước khi triển khai production.
