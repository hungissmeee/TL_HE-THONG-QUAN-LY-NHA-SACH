# Kế hoạch chuyển ứng dụng desktop sang web

## Nguyên tắc

1. Nhánh làm việc: `refactor-web`, tạo từ `refactor-sqlserver`.
2. Ứng dụng desktop tiếp tục được giữ nguyên làm mốc đối chiếu nghiệp vụ.
3. Tái sử dụng `core/*/service.py`, `core/*/repository.py` và SQL objects hiện tại; không viết lại nghiệp vụ ở React.
4. Backend là nơi xác thực, phân quyền, kiểm tra dữ liệu và gọi Service/Repository. Trình duyệt không kết nối trực tiếp SQL Server.
5. Mọi kết nối backend phải sử dụng đúng SQL Login của phiên người dùng vì SQL objects hiện kiểm tra `ORIGINAL_LOGIN()`, `IS_ROLEMEMBER()` và danh tính nhân viên.
6. Không dùng chung SQL connection giữa người dùng; connection thuộc vòng đời từng request và phải được đóng sau khi xử lý.
7. Giao diện desktop 1600×750 là mốc so sánh ban đầu; web dùng responsive layout thực, không scale toàn bộ trang.

## Giai đoạn

### Giai đoạn 1 – Nền tảng backend, xác thực và session

- FastAPI, cấu hình môi trường và Redis session store.
- Đăng nhập bằng SQL Server Login của từng nhân viên.
- Xác minh ORIGINAL_LOGIN, hồ sơ NHAN_VIEN và database role.
- Cookie HttpOnly, CSRF token, session idle timeout và absolute timeout.
- API health, login, me, logout.
- Kiểm thử unit và kiểm thử tích hợp trên SQL Server thật.

### Giai đoạn 2 – Frontend shell và Responsive Design

- React + TypeScript + Vite.
- Màn hình đăng nhập, layout chính, sidebar, topbar, profile và logout.
- Responsive desktop/tablet/mobile; bảng có cuộn ngang và dialog thích ứng.
- Đối chiếu màu sắc, font, khoảng cách và trạng thái với PySide6.

### Giai đoạn 3 – API và màn hình danh mục/sản phẩm

- Xây dựng API theo từng nhóm, gọi Service/Repository hiện tại.
- Chuẩn hóa DTO, validation, lỗi và phân trang/tìm kiếm.
- Kiểm thử quyền ở backend và SQL Server.

### Giai đoạn 4 – Nhập kho, nhà cung cấp, hóa đơn, đổi trả, khuyến mãi

- Di chuyển theo từng phân hệ, giữ nguyên transaction và quy tắc nghiệp vụ.
- Đối chiếu kết quả dữ liệu giữa desktop và web.

### Giai đoạn 5 – Ca làm việc, nhân sự và báo cáo

- Đảm bảo phân quyền và phạm vi dữ liệu theo vai trò.
- Đặc biệt kiểm thử thao tác quản trị SQL Login chỉ dành cho admin.

### Giai đoạn 6 – Kiểm thử hồi quy, triển khai và bàn giao

- So sánh nghiệp vụ, SQL data, lỗi, quyền và giao diện.
- Playwright, unit test, API integration test, SQL integration test.
- HTTPS, secrets, Redis, logging, backup và hướng dẫn triển khai.

## Tiêu chí hoàn thành giai đoạn 1

- SQL Login sai không tạo được session.
- Login disabled hoặc không có quyền database không thể vào hệ thống.
- Mỗi session được gắn với đúng ORIGINAL_LOGIN và role SQL Server.
- Thay đổi role/vô hiệu hóa Login được phát hiện ở request xác thực tiếp theo.
- Session hết hạn/đăng xuất không thể tái sử dụng.
- Cookie session HttpOnly; mật khẩu SQL không xuất hiện trong response, cookie hay frontend.
- Mutation request phải có CSRF token.
- Không thay đổi database schema, migration hoặc nghiệp vụ desktop ở giai đoạn này.
