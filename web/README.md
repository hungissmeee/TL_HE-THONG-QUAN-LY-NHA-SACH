# Hệ thống quản lý nhà sách

Frontend sử dụng React, TypeScript, Vite và lucide-react. Giao diện kế thừa palette từ `ui/styles.py`, điều hướng từ `ui/main_windows.py` và gọi FastAPI; trình duyệt không kết nối trực tiếp SQL Server.

## Chạy local

1. Cài SQL Server ODBC Driver 18; cấu hình backend theo `backend/README.md`. Backend hiện lưu session trong RAM nên không cần Redis.
2. Chạy FastAPI tại `http://127.0.0.1:8000`.
3. Cài Node.js 20 trở lên.
4. Tại thư mục `web`, chạy `npm install` rồi `npm run dev`.
5. Mở `http://127.0.0.1:5173` và đăng nhập bằng SQL Login được cấp.

Vite proxy các request `/api` tới `http://127.0.0.1:8000`; có thể đổi bằng `BOOKSTORE_API_TARGET`.

## Responsive

- Desktop trên 1100px: sidebar cố định 235px.
- Tablet và màn hình nhỏ hơn: sidebar chuyển thành drawer có lớp nền che.
- Mobile tối đa 640px: giảm padding, điều chỉnh topbar và nội dung; bảng dữ liệu giữ khả năng cuộn ngang để không làm mất cột.

## Phân hệ đã nối API

- **Sản phẩm:** tìm kiếm, sắp xếp cột, xem chi tiết, thêm, chỉnh sửa và xóa mềm. Biểu mẫu phân biệt sách/sản phẩm khác; giá nhập và tồn kho chỉ đọc; quyền sửa giá bán do backend trả về.
- **Danh mục:** tác giả, thể loại, nhà xuất bản và thương hiệu; tìm kiếm, sắp xếp, xem chi tiết, thêm, sửa và xóa mềm theo quyền SQL.
- **Nhà cung cấp:** tìm kiếm, lọc nhà cung cấp ngừng hoạt động, sắp xếp, xem chi tiết, thêm, chỉnh sửa, ngừng hoạt động và kích hoạt lại. Quản lý/Admin có quyền ghi; Nhân viên kho và Kế toán chỉ xem.
- **Phiếu nhập:** lọc theo ngày và từ khóa, xem chi tiết, lập phiếu nhiều sản phẩm, sửa thông tin chung/chi tiết theo lịch sử kho, hủy phiếu theo quyền và điều kiện hoàn tác tồn kho.
- **Hóa đơn:** lọc theo ngày/từ khóa, xem và in chi tiết, lập hóa đơn với giỏ hàng, ca hiện tại, khuyến mãi, tiền khách đưa; hủy theo quyền và điều kiện đổi trả. Giá/VAT/khuyến mãi/tồn kho được xác nhận lại trong Stored Procedure.
- **Khuyến mãi:** tìm kiếm, lọc chương trình đã ngừng, sắp xếp, xem chi tiết, tạo mới, đổi tên và ngừng áp dụng. Tỷ lệ giảm và thời hạn được cố định sau khi tạo; không hỗ trợ chỉnh sửa hoặc kích hoạt lại.
- **Đổi trả:** tra cứu phiếu theo ngày/từ khóa, xem chi tiết, lập phiếu từ hóa đơn trong ngày, xem trước tiền hoàn, xác nhận khôi phục sản phẩm ngừng kinh doanh và xóa phiếu/đảo tồn kho chỉ dành cho Admin.
- **Nhân viên:** chỉ Admin được tìm kiếm, xem hồ sơ/tình trạng SQL Login, tạo nhân viên cùng SQL Login, cập nhật vai trò SQL và khóa/mở tài khoản. Không có chức năng xóa hồ sơ nhân viên.
- **Ca làm việc:** nhân viên xem/đăng ký ca đang diễn ra; Kế toán xem thêm ca đã kết thúc chưa ghi tiền và chốt một lần; Quản lý/Admin xem tổng quan, lịch sử, danh sách nhân viên từng ca và tạo ca 1/2/3 với giờ cố định. Chỉ xóa ca chưa bắt đầu và chưa có hóa đơn liên kết.
- **Xác thực:** SQL Login, khôi phục trạng thái phiên, đăng xuất, thông báo khi session hết hạn/identity bị thu hồi; CSRF cookie được đọc theo tên backend trả về.

## Phân hệ chưa chuyển

Báo cáo, nhân viên và ca làm việc hiện vẫn là placeholder. Không dùng dữ liệu mẫu để giả lập nghiệp vụ. Cần kiểm thử giao diện ở các kích thước màn hình thực tế và kiểm thử tích hợp với SQL Server trước khi triển khai production.
