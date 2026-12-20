# Web – Nhà sách Lạc Việt

Admin và Shop dùng React, TypeScript, Vite và lucide-react. Cả hai giao diện gọi FastAPI. Backend quản lý truy cập SQL Server.

## Chạy thử nghiệm

1. Cài Python 3.11+, Node.js 20+, SQL Server và Microsoft ODBC Driver 18.
2. Thực hiện [cài mới database](../docs/ONLINE_DATABASE_SETUP.md) và [cấu hình ứng dụng](../README.md). Sử dụng cùng phiên bản cho SQL, backend và web. Giữ cấu hình riêng ngoài Git.
3. Trên Windows, chạy `./start.ps1` tại thư mục gốc để build hai giao diện và mở Backend cùng Admin. Nếu Caddy chưa chạy, chạy `caddy run` trong cùng thư mục. Xem [hướng dẫn triển khai](../docs/WEB_PUBLIC_DEPLOYMENT.md) khi cần cấu hình HTTPS.
4. Để phát triển giao diện riêng, chạy `npm install` trong thư mục `web`. Chạy `npm run dev:admin` cho Admin tại `127.0.0.1:12345` hoặc `npm run dev:shop` cho Shop. Dùng `npm run build:admin` và `npm run build:shop` để build riêng từng ứng dụng.

## Địa chỉ giao hàng Shop

Trang thanh toán và sổ địa chỉ lấy [danh mục ba cấp](../docs/GHN_SETUP.md) từ backend.

1. Tải tỉnh/thành qua `GET /api/v1/storefront/shipping/ghn/provinces`.
2. Tải quận/huyện qua `GET /api/v1/storefront/shipping/ghn/districts?province_id=…`.
3. Tải phường/xã qua `GET /api/v1/storefront/shipping/ghn/wards?province_id=…&district_id=…`.
4. Dùng `_id` của từng mục để gửi `province_id` và `district_id` dạng số nguyên, `ward_code` dạng chuỗi khi lưu địa chỉ, lấy phí và đặt hàng. Giữ số 0 ở đầu mã phường. Backend đối chiếu tên và mã theo từng cấp.

Khi đổi tỉnh hoặc quận, xóa lựa chọn cấp dưới và báo giá. Nếu mã địa giới đã lưu hết hiệu lực, yêu cầu khách chọn lại. Đơn đã đặt giữ nguyên địa chỉ khi khách sửa sổ địa chỉ.

## Giao diện Admin

Admin và Shop dùng chung logo LV, phông chữ và bảng màu trong [BookstoreBrand.tsx](src/BookstoreBrand.tsx) và [brand.css](src/brand.css). Bấm logo để về **Tổng quan**. Gõ tên chức năng có dấu hoặc không dấu để lọc các mục được cấp quyền, rồi chọn một mục hoặc nhấn Enter để mở kết quả đầu tiên.

Trên màn hình rộng hơn 850 px, menu nằm bên trái và ô tìm chức năng nằm trên thanh đầu trang. Trên điện thoại và máy tính bảng, bấm **Mở menu** để tìm chức năng. Bảng nhiều cột có thể cuộn ngang.

Khi thêm hoặc chỉnh sửa sản phẩm, nhập **Khối lượng và kích thước** ngay dưới phần giá và VAT. Hai cột cuối trong danh sách hiển thị các số đo dùng để [ước tính cước GHN](../docs/GHN_SETUP.md#thông-số-và-giới-hạn).

## Phân hệ đã nối API

- **Sản phẩm:** tìm kiếm, sắp xếp, xem chi tiết, thêm, chỉnh sửa và xóa mềm.
- **Danh mục:** tác giả, thể loại, nhà xuất bản và thương hiệu; tìm kiếm, xem, thêm, sửa và xóa mềm.
- **Nhà cung cấp:** tìm kiếm, lọc trạng thái, xem, thêm, chỉnh sửa, ngừng hoạt động và kích hoạt lại.
- **Phiếu nhập:** lọc, xem chi tiết, lập phiếu nhiều sản phẩm, sửa thông tin/chi tiết và hủy theo điều kiện nghiệp vụ.
- **Hóa đơn:** lọc, xem và in chi tiết, lập hóa đơn, hủy theo quyền/điều kiện đổi trả.
- **Đổi trả:** tra cứu, xem, lập phiếu, xem trước tiền hoàn và xử lý tồn kho.
- **Nhân viên:** Admin tìm kiếm, xem, tạo hồ sơ cùng SQL Login, cập nhật vai trò và khóa/mở tài khoản.
- **Ca làm việc:** xem/đăng ký ca, quản lý lịch, lịch sử, danh sách nhân viên và chốt tiền cuối ca theo quyền.
- [**Khuyến mãi**](../docs/VOUCHERS.md) hỗ trợ giảm toàn đơn tại quầy và trên Shop. Chỉ Shop có thêm voucher theo mặt hàng. Mỗi đơn dùng tối đa một mã.
- [**Trung tâm báo cáo**](../docs/REPORTS.md) có 26 mẫu, gồm đề xuất nhập hàng, lợi nhuận thực tế theo kênh và hiệu quả voucher Shop. Hỗ trợ lọc, sắp xếp, phân trang và xuất Excel.
- **Tài khoản:** đổi mật khẩu SQL Login từ giao diện, giữ phiên hiện tại sau khi SQL Server xác nhận thành công.
- **Xác thực:** SQL Login riêng từng nhân viên, cookie session HttpOnly, CSRF token, kiểm tra lại SQL identity/role ở mỗi request và thu hồi session khi đăng xuất hoặc identity bị vô hiệu hóa.

## Kiểm thử

Trong thư mục `web`, chạy `npm run build`, sau đó chạy `npm run test:e2e` và `npm run test:shop:e2e` với Chromium đã cài cho Playwright. Kiểm thử trình duyệt sử dụng phản hồi API mô phỏng. CI chạy thêm kiểm thử tích hợp trên SQL Server, bao gồm kiểm tra quyền và đối chiếu đơn cũ sau khi cập nhật tên địa giới.
