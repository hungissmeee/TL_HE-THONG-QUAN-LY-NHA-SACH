# Web – Hệ thống quản lý nhà sách

Frontend sử dụng React, TypeScript, Vite và lucide-react. Giao diện gọi FastAPI; trình duyệt không kết nối trực tiếp SQL Server.

## Hai ứng dụng frontend độc lập

- **Quản trị nhân viên:** Vite chạy tại `BOOKSTORE_VITE_PORT` (mặc định `12345`), entry `index.html`, source `src/main.tsx`, build output `web/dist-admin`.
- **Cửa hàng khách hàng:** Vite chạy tại `BOOKSTORE_SHOP_VITE_PORT` (mặc định `80`), entry `storefront.html`, source `src/shop-main.tsx`, build output `web/dist-shop`.
- Cả hai frontend gọi cùng FastAPI tại `BOOKSTORE_API_TARGET` (mặc định `http://127.0.0.1:8000`). Chúng không còn dùng chung một route hoặc một bundle frontend.
- Chạy riêng bằng `npm run dev:admin` và `npm run dev:shop`; build riêng bằng `npm run build:admin` và `npm run build:shop`.

## Chạy thử nghiệm

1. Cài Python 3.11+, Node.js 20+, SQL Server và Microsoft ODBC Driver 18.
2. Sao chép `.env.example` ở thư mục gốc thành `.env`; cập nhật các biến `BOOKSTORE_SQL_*` cho SQL Server thực tế. File `.env` bị Git bỏ qua.
3. Trên Windows, từ thư mục gốc chạy ``.\start.ps1``; script tự kiểm tra/cài dependencies backend, cài `web/node_modules` nếu thiếu rồi mở FastAPI và Vite.
4. Có thể chạy thủ công bằng `python -m backend` tại thư mục gốc và `npm run dev` tại thư mục `web`.

Vite nạp cấu hình từ file `.env` ở thư mục gốc. Mẫu mặc định cho thử nghiệm dùng Shop tại `http://localhost:80` và Admin tại `http://localhost:12345`. Cả hai proxy `/api` về FastAPI. Request `/api` được proxy về FastAPI tại `127.0.0.1:8000`; trình duyệt chỉ gọi cùng origin, không kết nối SQL Server trực tiếp.

Nếu chạy local và muốn giữ cổng 5173, sửa `BOOKSTORE_VITE_HOST=127.0.0.1` và `BOOKSTORE_VITE_PORT=5173` trong `.env`.

Lưu ý: Vite dev server chỉ dành cho thử nghiệm, không phải máy chủ production. HTTP thuần gửi mật khẩu SQL Login và cookie không mã hóa; không dùng tài khoản/dữ liệu thật hoặc mạng công cộng. Tài liệu API tại `/api/docs` (đi qua Vite proxy).

## Responsive

- Desktop trên 1100px: sidebar cố định 235px.
- Tablet và màn hình nhỏ hơn: sidebar chuyển thành drawer có lớp nền che.
- Mobile tối đa 640px: giảm padding, điều chỉnh topbar và nội dung; bảng dữ liệu giữ khả năng cuộn ngang để không làm mất cột.
- Dialog giới hạn chiều cao viewport và cuộn nội dung khi cần.

## Phân hệ đã nối API

- **Sản phẩm:** tìm kiếm, sắp xếp, xem chi tiết, thêm, chỉnh sửa và xóa mềm.
- **Danh mục:** tác giả, thể loại, nhà xuất bản và thương hiệu; tìm kiếm, xem, thêm, sửa và xóa mềm.
- **Nhà cung cấp:** tìm kiếm, lọc trạng thái, xem, thêm, chỉnh sửa, ngừng hoạt động và kích hoạt lại.
- **Phiếu nhập:** lọc, xem chi tiết, lập phiếu nhiều sản phẩm, sửa thông tin/chi tiết và hủy theo điều kiện nghiệp vụ.
- **Hóa đơn:** lọc, xem và in chi tiết, lập hóa đơn, hủy theo quyền/điều kiện đổi trả.
- **Khuyến mãi:** tìm kiếm, xem, tạo, đổi tên và ngừng áp dụng. Tỷ lệ giảm và thời hạn cố định sau khi tạo.
- **Đổi trả:** tra cứu, xem, lập phiếu, xem trước tiền hoàn và xử lý tồn kho.
- **Nhân viên:** Admin tìm kiếm, xem, tạo hồ sơ cùng SQL Login, cập nhật vai trò và khóa/mở tài khoản.
- **Ca làm việc:** xem/đăng ký ca, quản lý lịch, lịch sử, danh sách nhân viên và chốt tiền cuối ca theo quyền.
- **Trung tâm báo cáo:** 15 mẫu báo cáo bán hàng, doanh thu, kho, nhập hàng, đổi trả và ca làm việc; lọc ngày/từ khóa/kỳ, sắp xếp bảng, tổng cộng và xuất Excel.
- **Tài khoản:** đổi mật khẩu SQL Login từ giao diện, giữ phiên hiện tại sau khi SQL Server xác nhận thành công.
- **Xác thực:** SQL Login riêng từng nhân viên, cookie session HttpOnly, CSRF token, kiểm tra lại SQL identity/role ở mỗi request và thu hồi session khi đăng xuất hoặc identity bị vô hiệu hóa.

## Giới hạn và kiểm thử

- Session hiện được lưu trong RAM của một tiến trình backend. Không chạy nhiều worker/replica; restart backend làm mất phiên. Trước khi triển khai nhiều worker hoặc production nhiều instance, cần chuyển session store sang kho dùng chung và hoàn thiện bảo vệ thông tin xác thực SQL.
- CI chạy unit/API tests với SQL giả lập và session store trong RAM; đây không thay thế kiểm thử tích hợp trên SQL Server thật.
- Đã có bộ kiểm thử trình duyệt Playwright chạy trong GitHub Actions; vẫn cần kiểm tra thực tế trên các thiết bị và trình duyệt mục tiêu.
- Trước production cần thử migration/object SQL trên database thử nghiệm, xác nhận quyền của cả năm nhóm tài khoản và đối chiếu kết quả báo cáo với ứng dụng desktop.


## Triển khai HTTP

- Chỉ sử dụng hai Vite dev server: Shop tại port 80 và Admin tại port 12345.
- Chạy cả ba tiến trình bằng script `start.ps1`; FastAPI chỉ lắng nghe loopback port 8000.
- Mở công khai duy nhất TCP port 80 để khách truy cập Shop. Admin port 12345 chỉ cho mạng LAN, không port-forward.
- Cấu hình DDNS và router/firewall theo [hướng dẫn HTTP](../docs/WEB_PUBLIC_DEPLOYMENT.md).
- Đây là cấu hình thử nghiệm qua HTTP, không phù hợp để truyền thông tin đăng nhập hoặc dữ liệu thật trên Internet.
