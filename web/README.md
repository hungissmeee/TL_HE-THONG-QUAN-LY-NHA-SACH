# Web – Hệ thống quản lý nhà sách

Frontend sử dụng React, TypeScript, Vite và lucide-react. Giao diện gọi FastAPI; trình duyệt không kết nối trực tiếp SQL Server.

## Chạy local

1. Cài Python 3.11+, Node.js 20+, SQL Server và Microsoft ODBC Driver 18.
2. Cài dependencies backend: `pip install -r backend/requirements.txt`.
3. Cấu hình các biến môi trường theo `backend/.env.example`. Không commit file `.env` thật.
4. Từ thư mục gốc chạy backend: `uvicorn backend.app:app --host 127.0.0.1 --port 8000 --reload`.
5. Tại thư mục `web`, chạy `npm install` rồi `npm run dev`.
6. Mở `http://127.0.0.1:5173` và đăng nhập bằng SQL Login được cấp.

Vite proxy request `/api` đến `http://127.0.0.1:8000`; có thể đổi bằng `BOOKSTORE_API_TARGET`. Tài liệu API tại `/api/docs`.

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
- **Trung tâm báo cáo:** 16 mẫu báo cáo bán hàng, doanh thu, kho, nhập hàng, đổi trả và ca làm việc; lọc ngày/từ khóa/kỳ, sắp xếp bảng, tổng cộng và xuất Excel.
- **Tài khoản:** đổi mật khẩu SQL Login từ giao diện, giữ phiên hiện tại sau khi SQL Server xác nhận thành công.
- **Xác thực:** SQL Login riêng từng nhân viên, cookie session HttpOnly, CSRF token, kiểm tra lại SQL identity/role ở mỗi request và thu hồi session khi đăng xuất hoặc identity bị vô hiệu hóa.

## Giới hạn và kiểm thử

- Session hiện được lưu trong RAM của một tiến trình backend. Không chạy nhiều worker/replica; restart backend làm mất phiên. Trước khi triển khai nhiều worker hoặc production nhiều instance, cần chuyển session store sang kho dùng chung và hoàn thiện bảo vệ thông tin xác thực SQL.
- CI chạy unit/API tests với SQL giả lập và session store trong RAM; đây không thay thế kiểm thử tích hợp trên SQL Server thật.
- Chưa có bộ kiểm thử trình duyệt Playwright. Cần kiểm tra luồng thao tác ở desktop 1600×750, tablet và mobile.
- Trước production cần thử migration/object SQL trên database thử nghiệm, xác nhận quyền của cả năm nhóm tài khoản và đối chiếu kết quả báo cáo với ứng dụng desktop.
