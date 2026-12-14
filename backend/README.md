# API – Hệ thống quản lý nhà sách

Backend được xây dựng bằng FastAPI. Hiện đã có nền tảng xác thực SQL Login, quản lý phiên trong bộ nhớ backend, API sản phẩm, bốn danh mục (tác giả, thể loại, nhà xuất bản, thương hiệu), nhà cung cấp, phiếu nhập, hóa đơn, khuyến mãi, đổi trả, quản lý nhân viên, ca làm việc và trung tâm báo cáo.

## Kiến trúc xác thực

- Mỗi lần đăng nhập, backend mở kết nối SQL Server bằng chính SQL Login do nhân viên cung cấp.
- Backend kiểm tra `ORIGINAL_LOGIN()`, membership của database role và hồ sơ `NHAN_VIEN`; vai trò trong hồ sơ nhân viên phải khớp vai trò SQL. Admin phải là SQL Login `admin` thuộc `db_owner` và hồ sơ mang vai trò Quản trị hệ thống.
- Session ID ngẫu nhiên được gửi trong cookie `HttpOnly`; dữ liệu phiên được lưu trong RAM của tiến trình backend.
- Mật khẩu SQL được giữ trong RAM phía máy chủ để backend mở lại kết nối bằng đúng SQL Login ở từng request; không gửi về trình duyệt và không ghi xuống cơ sở dữ liệu.
- Phiên hết hạn sau 30 phút không hoạt động hoặc tối đa 8 giờ; phiên sẽ mất khi backend khởi động lại.
- Chạy một tiến trình backend duy nhất (một worker). Không chạy nhiều worker/replica vì các tiến trình không chia sẻ bộ nhớ phiên.
- Mỗi request đã xác thực sẽ đọc thông tin đăng nhập từ session phía server, mở kết nối SQL bằng đúng danh tính đó và kiểm tra lại SQL role. Không dùng một SQL service account chung.
- Request thay đổi dữ liệu phải gửi CSRF token qua header `X-CSRF-Token` và cookie double-submit. Tên cookie được backend trả về cho frontend.
- Kết nối SQL được đóng sau request. Không chia sẻ connection giữa các phiên người dùng.

## Đổi namespace kỹ thuật sang BOOKSTORE

Backend sử dụng các biến môi trường có tiền tố `BOOKSTORE_*` (ví dụ `BOOKSTORE_SQL_SERVER`, `BOOKSTORE_SESSION_IDLE_SECONDS`). Các biến cũ `BOOKHUB_*` không còn được đọc. Sau khi chuyển từ Redis sang bộ nhớ tiến trình, không còn cần cấu hình URL Redis hoặc khóa Fernet. Các phiên đã tạo bằng phiên bản cũ không được sử dụng lại; người dùng cần đăng nhập lại sau khi triển khai phiên bản này. Các phiên mới cũng sẽ mất khi backend khởi động lại.

## API hiện có

| Method | Endpoint | Mục đích |
|---|---|---|
| GET | `/api/v1/health/live` | Liveness check |
| GET | `/api/v1/health/ready` | Kiểm tra backend và session store trong RAM |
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
| GET | `/api/v1/promotions` | Tìm kiếm khuyến mãi, lọc cả chương trình đã ngừng áp dụng |
| GET | `/api/v1/promotions/permissions` | Quyền quản lý khuyến mãi |
| GET | `/api/v1/promotions/next-code` | Mã khuyến mãi dự kiến (Quản lý/Admin) |
| GET | `/api/v1/promotions/{promotion_code}` | Chi tiết khuyến mãi |
| POST | `/api/v1/promotions` | Tạo khuyến mãi; tỷ lệ giảm và thời hạn cố định sau khi tạo |
| PATCH | `/api/v1/promotions/{promotion_code}/name` | Đổi tên, không thay đổi tỷ lệ giảm/thời hạn |
| PATCH | `/api/v1/promotions/{promotion_code}/status` | Ngừng áp dụng khuyến mãi; không sửa lịch sử hóa đơn |
| GET | `/api/v1/returns` | Tìm phiếu đổi trả theo ngày và từ khóa (Quản lý/Admin/Kế toán) |
| GET | `/api/v1/returns/eligible-invoices` | Hóa đơn còn hiệu lực phát sinh trong ngày (Quản lý/Admin) |
| GET | `/api/v1/returns/invoice/{invoice_code}/items` | Dòng hàng, số lượng đã xử lý và số lượng còn lại |
| POST | `/api/v1/returns/preview` | Tính trước tiền hoàn và sản phẩm cần xác nhận khôi phục |
| POST | `/api/v1/returns` | Lập phiếu đổi trả qua Stored Procedure, cập nhật tồn kho trong transaction |
| GET | `/api/v1/returns/{return_code}` | Chi tiết phiếu đổi trả |
| DELETE | `/api/v1/returns/{return_code}` | Xóa phiếu và đảo tồn kho (chỉ Admin) |
| GET | `/api/v1/employees` | Tìm kiếm hồ sơ nhân viên (chỉ Admin) |
| GET | `/api/v1/employees/next-code` | Mã nhân viên dự kiến (chỉ Admin) |
| POST | `/api/v1/employees` | Tạo hồ sơ, SQL Login, Database User và vai trò trong transaction (chỉ Admin) |
| GET | `/api/v1/employees/{employee_code}` | Chi tiết hồ sơ và trạng thái SQL Login (chỉ Admin) |
| PATCH | `/api/v1/employees/{employee_code}/role` | Cập nhật vai trò SQL Server và hồ sơ (chỉ Admin) |
| PATCH | `/api/v1/employees/{employee_code}/status` | Kích hoạt/ngưng SQL Login (chỉ Admin) |
| GET | `/api/v1/shifts/my` | Ca đang diễn ra của nhân viên; Kế toán thấy thêm ca đã kết thúc chưa chốt |
| POST | `/api/v1/shifts/{shift_id}/register` | Đăng ký ca đang diễn ra; SQL kiểm tra trùng ca và trạng thái |
| POST | `/api/v1/shifts/{shift_id}/closing-cash` | Ghi tiền cuối ca một lần (Kế toán/Admin) |
| GET | `/api/v1/shifts/manager/summary` | Tổng quan ca đang diễn ra và số nhân viên (Quản lý/Admin) |
| GET | `/api/v1/shifts/manager/current` | Danh sách ca đang diễn ra |
| GET | `/api/v1/shifts/manager/history` | Lọc lịch sử ca theo thời gian/từ khóa |
| POST | `/api/v1/shifts/manager` | Tạo ca 1/2/3 theo giờ cố định 07–12, 12–17, 17–22 |
| GET | `/api/v1/shifts/manager/{shift_id}` | Chi tiết ca |
| GET | `/api/v1/shifts/manager/{shift_id}/roster` | Danh sách nhân viên đăng ký trong ca |
| DELETE | `/api/v1/shifts/manager/{shift_id}` | Xóa ca chưa bắt đầu và chưa có hóa đơn (Quản lý/Admin) |
| GET | `/api/v1/imports/lookups` | Dữ liệu nhà cung cấp, sản phẩm và nhân viên để lập phiếu |
| GET | `/api/v1/imports/{import_code}` | Chi tiết phiếu, lịch sử kho và quyền sửa/hủy |
| POST | `/api/v1/imports` | Lập phiếu nhập và cập nhật tồn kho qua Stored Procedure |
| PUT | `/api/v1/imports/{import_code}/header` | Sửa nhà cung cấp/số hóa đơn NCC |
| PUT | `/api/v1/imports/{import_code}/details` | Sửa chi tiết, tồn kho và giá nhập bình quân |
| POST | `/api/v1/imports/{import_code}/cancel` | Hủy phiếu và hoàn tác tồn kho theo điều kiện SQL |

## Báo cáo\n\n| Method | Endpoint | Mục đích |\n|---|---|---|\n| GET | `/api/v1/reports` | Danh sách nhóm và mẫu báo cáo (Quản lý/Kế toán/Admin) |\n| GET | `/api/v1/reports/{report_key}` | Lấy dữ liệu báo cáo; hỗ trợ ngày, kỳ, từ khóa và bộ lọc tồn kho |\n| GET | `/api/v1/reports/{report_key}/export.xlsx` | Xuất cùng bộ dữ liệu báo cáo thành tệp Excel |\n\nCác khóa báo cáo: `daily_sales`, `sales_time`, `sales_employee`, `sales_product`, `promotion`, `revenue`, `revenue_by_shift`, `stock_movement`, `stock_card`, `current_inventory`, `import_detail`, `import_product`, `import_supplier`, `return_detail`, `shift`.\n\nTài liệu OpenAPI: `/api/docs`.

## Chạy local / thử nghiệm qua Internet

Cấu hình web dùng chung một file môi trường ở thư mục gốc repository:

1. Cài SQL Server ODBC Driver 18.
2. Cài dependencies backend: `python -m pip install -r backend/requirements.txt`.
3. Sao chép `.env.example` ở thư mục gốc thành `.env`, sau đó chỉnh `BOOKSTORE_SQL_SERVER` và các thiết lập SQL Server phù hợp. Không commit file `.env`.
4. Từ thư mục gốc chạy `python -m backend`; backend tự nạp `.env` và lắng nghe theo `BOOKSTORE_API_HOST/PORT`.
5. Tại thư mục `web`, chạy `npm install` một lần, sau đó `npm run dev`; Vite cũng đọc file `.env` ở thư mục gốc.

Trên Windows có thể chạy `.\start.ps1` tại thư mục gốc để tự mở hai cửa sổ PowerShell cho backend và Vite. Nếu chưa có `.env`, script sao chép từ `.env.example` rồi dừng để người triển khai chỉnh cấu hình trước khi chạy lại.

Với cấu hình thử nghiệm trong `.env.example`, Vite lắng nghe `0.0.0.0:80`, phục vụ frontend và proxy `/api` về FastAPI `127.0.0.1:8000`. Chỉ chuyển tiếp TCP 80 đến máy phát triển; không mở cổng 8000, 5173 hoặc SQL Server ra Internet.

HTTP thuần không mã hóa mật khẩu SQL Login hoặc cookie trên mạng. Chỉ dùng tài khoản và dữ liệu thử nghiệm, không dùng Admin thật hay mạng công cộng. Vite dev server không phải máy chủ production.

Không bật CORS wildcard khi sử dụng credentials. Khi frontend và API được truy cập cùng hostname qua Vite proxy, không cần CORS origin riêng.

## Giới hạn và kiểm thử

- Không cần Redis hoặc dịch vụ lưu phiên bên ngoài.
- Thời gian không hoạt động mặc định 30 phút; thời hạn tuyệt đối 8 giờ.
- Giới hạn 5 lần đăng nhập sai / username / IP trong 60 giây, lưu trong RAM.
- Phù hợp với một tiến trình backend. Nếu cần nhiều worker hoặc nhiều máy chủ, cần chuyển sang kho session dùng chung.
- CI chạy unit/API tests với SQL giả lập và session store trong RAM; đây không thay thế kiểm thử tích hợp trên SQL Server thật.
- Trước production cần chạy script/migration trên database thử nghiệm, kiểm tra quyền từng SQL role, stored procedure và luồng đăng nhập/CRUD bằng tài khoản SQL thực.


## BookHub Online (branch `feature/bookhub-online`)

The storefront API is added separately from the employee SQL-login API. The storefront uses a dedicated SQL Login that must be a member only of `rl_OnlineStoreApi`.

### Database setup

1. Back up `CSDLQLNHASACH`.
2. Apply `database/migrations/027_bookhub_online_foundation.sql`.
3. Apply `database/migrations/028_online_store_api_role.sql`.
4. As a DBA, create a dedicated SQL Login and database user. Do not use `admin` or an employee SQL Login:

```sql
USE master;
GO
CREATE LOGIN [bookhub_online]
WITH PASSWORD = N'<generate-a-strong-secret-outside-source-control>',
     CHECK_POLICY = ON, CHECK_EXPIRATION = OFF,
     DEFAULT_DATABASE = [CSDLQLNHASACH];
GO
USE CSDLQLNHASACH;
GO
CREATE USER [bookhub_online] FOR LOGIN [bookhub_online];
ALTER ROLE [rl_OnlineStoreApi] ADD MEMBER [bookhub_online];
GO
```

### Backend environment

Set these variables in the root `.env` (never commit secrets):

- `BOOKSTORE_ONLINE_SQL_USER` and `BOOKSTORE_ONLINE_SQL_PASSWORD`: dedicated SQL service account above.
- `BOOKSTORE_VNPAY_TMN_CODE` and `BOOKSTORE_VNPAY_HASH_SECRET`: merchant credentials from VNPay.
- `BOOKSTORE_VNPAY_PAYMENT_URL`: use VNPay sandbox endpoint for testing.
- `BOOKSTORE_VNPAY_RETURN_URL`: public HTTPS URL ending in `/api/v1/storefront/payments/vnpay/return`.
- `BOOKSTORE_STOREFRONT_URL`: HTTPS storefront base URL, including `/shop` (for example `https://bookhub.example.com/shop`).
- `BOOKSTORE_ONLINE_SHIPPING_FEE`: shipping fee in VND.

After applying migration 028, register the IPN URL
`https://<your-domain>/api/v1/storefront/payments/vnpay/ipn`
in the VNPay merchant configuration. The browser Return URL is not the payment authority; the signed IPN callback updates payment/order state.

### Storefront endpoints

- `GET /api/v1/storefront/session`: create/refresh guest session and CSRF token.
- `GET /api/v1/storefront/products`, `GET /api/v1/storefront/products/{slug-or-code}`: public catalog.
- `POST /api/v1/storefront/auth/register`, `POST /api/v1/storefront/auth/login`, `GET /api/v1/storefront/auth/me`, `POST /api/v1/storefront/auth/logout`.
- `GET /api/v1/storefront/cart`, `POST /api/v1/storefront/cart/items`, `PATCH /api/v1/storefront/cart/items/{product_code}`, `DELETE /api/v1/storefront/cart/items/{product_code}`.
- `POST /api/v1/storefront/orders`: create an order with `payment_method=COD` or `VNPAY`. Send `Idempotency-Key` and `X-CSRF-Token`.
- `GET /api/v1/storefront/orders/{order_code}`: read an order owned by the current guest session/customer.
- `GET /api/v1/storefront/payments/vnpay/ipn`: configure as the VNPay server-to-server IPN URL.
- `GET /api/v1/storefront/payments/vnpay/return`: browser return only; it never marks an order paid.

### Payment and stock behavior

- Checkout re-reads product prices and stock from SQL Server; the browser cannot set the final price.
- Checkout uses a SQL transaction and an application lock to prevent two simultaneous orders overselling the same inventory.
- A pending VNPay payment holds stock for 15 minutes. COD holds stock for 48 hours.
- VNPay IPN validates HMAC-SHA512, terminal code, payment reference, order info and amount before changing state.
- A failed VNPay result cancels the pending order and releases its reservation. A successful IPN marks the payment successful and extends the reservation while the staff fulfilment flow is pending.
- No card number, CVV, or raw card credentials are stored.

### Current operational limits

Customer sessions and rate-limit counters are in backend memory and require a single FastAPI worker; restart invalidates storefront sessions. Before production, move sessions/rate limits to a shared store, use HTTPS, configure an actual VNPay merchant account and IPN, and implement a scheduled job to expire unpaid reservations. The current backend API does not yet include staff order fulfilment screens or warehouse dispatch automation.
