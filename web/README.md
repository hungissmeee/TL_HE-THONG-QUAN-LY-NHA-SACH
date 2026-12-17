# Web – Nhà sách Lạc Việt

Frontend sử dụng React, TypeScript, Vite và lucide-react. Giao diện gọi FastAPI; trình duyệt không kết nối trực tiếp SQL Server.

## Hai ứng dụng frontend độc lập

- **Quản trị nhân viên:** source `src/main.tsx`, build output `web/dist-admin`; production được phục vụ qua static server loopback tại `127.0.0.1:12345`, Caddy proxy qua HTTPS path `/admin/`. Vite dev server chỉ dùng cho phát triển nội bộ.
- **Cửa hàng khách hàng:** bản build tĩnh tại `web/dist-shop`, entry `storefront.html`, source `src/shop-main.tsx`; Caddy phục vụ công khai qua HTTPS.
- Cả hai frontend gọi cùng FastAPI tại `BOOKSTORE_API_TARGET` (mặc định `http://127.0.0.1:8000`). Chúng không còn dùng chung một route hoặc một bundle frontend.
- Chạy riêng bằng `npm run dev:admin` và `npm run dev:shop`; build riêng bằng `npm run build:admin` và `npm run build:shop`.

## Chạy thử nghiệm

1. Cài Python 3.11+, Node.js 20+, SQL Server và Microsoft ODBC Driver 18.
2. Sao chép `.env.example` ở thư mục gốc thành `.env`; cập nhật các biến `BOOKSTORE_SQL_*` và SQL Login dịch vụ Shop.
3. Cài Caddy trên Windows và bảo đảm lệnh `caddy version` chạy được trong PowerShell.
4. Trước lần chạy đầu trên máy Windows mới, mở PowerShell và chạy `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force` một lần để lưu chính sách cho tài khoản Windows hiện tại. Thiết lập tồn tại qua các phiên PowerShell và không cần quyền Administrator. Sau đó chạy `.\start.ps1` tại thư mục gốc.
5. Script build cả Admin và Shop, sau đó khởi chạy Backend, Admin static server và Caddy.
5. Truy cập Shop tại `https://hungissmeee.ddns.net/`, Admin tại `https://hungissmeee.ddns.net/admin/`. Admin upstream giữ port 12345 nhưng chỉ bind `127.0.0.1`; không mở cổng này ra LAN/Internet.

Chạy thủ công khi phát triển: backend dùng `python -m backend`; Admin dùng `npm run dev:admin` tại `http://localhost:12345`; Shop dev server tùy chọn dùng `npm run dev:shop` trên loopback port 5173. URL HTTP localhost này chỉ dùng cho phát triển, không phải địa chỉ production. Cả hai Vite server proxy `/api` về FastAPI tại `127.0.0.1:8000`.

Không commit file `.env`. Caddy cần DNS đúng và TCP 80/443 được chuyển tiếp tới máy chủ để tự cấp/gia hạn TLS. Admin port 12345, API 8000 và SQL Server không được forward ra Internet.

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

- Session Admin, session khách Shop và rate-limit được lưu trong SQL Server; token session chỉ lưu dưới dạng SHA-256 và mật khẩu SQL nhân viên được mã hóa bằng khóa Fernet nằm ngoài database.
- CI chạy unit/API tests với SQL giả lập và session store trong RAM; đây không thay thế kiểm thử tích hợp trên SQL Server thật.
- Đã có bộ kiểm thử trình duyệt Playwright chạy trong GitHub Actions; vẫn cần kiểm tra thực tế trên các thiết bị và trình duyệt mục tiêu.
- Trước production cần thử `database/script.sql` và `database/sql_objects.sql` trên database thử nghiệm, xác nhận quyền của các role và đối chiếu kết quả báo cáo với ứng dụng desktop.


## Triển khai HTTPS

- Caddy nhận port 80/443 và cấp TLS cho cả Shop và Admin trên cùng hostname.
- Shop phục vụ tại `/`; Admin tại `/admin/`; API tại `/api/*`.
- Admin production static server bind `127.0.0.1:12345`; không đưa Vite HMR/dev server ra Internet.
- Chạy các tiến trình bằng `start.ps1`; script build Admin/Shop và mở Backend, Admin static server, Caddy.
- Router chỉ forward TCP 80 và 443. Không forward 12345, 5173, 8000 hoặc SQL Server.
- Xem [hướng dẫn Caddy/HTTPS](../docs/WEB_PUBLIC_DEPLOYMENT.md).


## Địa chỉ giao hàng Shop

- Shop dùng hai cấp **Tỉnh/Thành phố → Phường/Xã/Đặc khu**. Thanh toán và sổ địa chỉ dùng [danh mục GHN v3](../docs/GHN_SETUP.md) qua `GET /api/v1/storefront/shipping/ghn/provinces` và `GET /api/v1/storefront/shipping/ghn/wards?province_id=…`.
- Gửi `ghn_province_id` và `ghn_ward_id` dạng số nguyên. Backend kiểm tra mã phường thuộc tỉnh đã chọn và giữ nguyên tên GHN khi tạo vận đơn. Đổi tỉnh, phường, địa chỉ chi tiết hoặc phương thức thanh toán sẽ cần lấy phí lại.
- `DIA_CHI_KHACH_HANG` liên kết tới mã xã trong danh mục hành chính SQL. Backend đối chiếu tên tỉnh và phường của GHN để lấy mã này cùng mã bưu chính. Đơn hàng giữ bản sao địa chỉ khi đặt. API `/address-catalog` vẫn phục vụ các ứng dụng cũ dùng mã hành chính quốc gia.
- Khách chọn lại tỉnh và phường khi địa chỉ cũ chưa có mã hành chính mới hoặc không khớp duy nhất với danh mục GHN.
- Danh mục hành chính quốc gia được nạp trong `database/script.sql`, lấy từ [HuyChuong/vietnam-administrative-units](https://github.com/HuyChuong/vietnam-administrative-units), snapshot 02/11/2026, dữ liệu pháp lý đến 20/09/2026, giấy phép CC BY 4.0. Đối chiếu khung mã theo Quyết định 19/2025/QĐ-TTg.
