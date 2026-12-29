# API – Hệ thống quản lý nhà sách

Backend được xây dựng bằng FastAPI. API phục vụ ứng dụng Admin và Shop; các phân hệ gồm sản phẩm, năm nhóm danh mục (tác giả, thể loại, nhà xuất bản, thương hiệu, danh mục sách), nhà cung cấp, phiếu nhập, hóa đơn, khuyến mãi, đổi trả, nhân viên, ca làm việc, báo cáo, tài khoản khách, giỏ hàng, đơn online, thanh toán và vận đơn.

## Kiến trúc xác thực và session

- Nhân viên đăng nhập bằng SQL Login riêng. Backend xác minh `ORIGINAL_LOGIN()`, membership SQL role và hồ sơ `NHAN_VIEN`; role trong hồ sơ phải khớp role SQL Server. Admin phải là SQL Login `admin`, thuộc `db_owner` và có hồ sơ Quản trị hệ thống.
- Mỗi yêu cầu nghiệp vụ của nhân viên mở kết nối bằng đúng SQL Login của người đó rồi kiểm tra lại danh tính và quyền SQL. Backend không dùng một SQL service account chung cho thao tác nhân viên.
- Đồng hồ trên thanh quản lý lấy giờ bằng truy vấn kiểm tra phiên còn hiệu lực trong `BOOKHUB_WEB_SESSION`. Truy vấn chỉ đọc `SYSUTCDATETIME()`, không tải mật khẩu và không cập nhật `LAST_SEEN_AT`.
- Session Admin được lưu trong SQL Server (`BOOKHUB_WEB_SESSION`). Token trong cookie `HttpOnly` chỉ được lưu dưới dạng SHA-256; mật khẩu SQL Login được lưu dạng Fernet ciphertext, khóa giải mã nằm trong biến môi trường `BOOKSTORE_SESSION_ENCRYPTION_KEY`, không lưu cùng database.
- Session khách Shop (bao gồm khách vãng lai) được lưu trong `BOOKHUB_STOREFRONT_SESSION`; token cũng chỉ lưu dưới dạng SHA-256. CSRF token được xác thực bằng cookie double-submit và header `X-CSRF-Token`.
- Admin và Shop cho phép đăng nhập lại ngay sau khi nhập sai mật khẩu. Chính sách tài khoản SQL Server của nhân viên vẫn áp dụng.
- Session Admin/nhân viên và Shop/khách hàng mặc định hết hạn sau 7 ngày không hoạt động hoặc 7 ngày tuyệt đối (điều kiện nào đến trước). SQL Server giữ dữ liệu phiên khi backend khởi động lại. Phải giữ nguyên khóa Fernet; đổi/mất khóa sẽ khiến phiên nhân viên cũ không giải mã được.
- Readiness endpoint kiểm tra kết nối SQL và các bảng session. Kết nối SQL được đóng sau mỗi request; không chia sẻ connection giữa người dùng.

## Cấu hình môi trường

Backend đọc biến `BOOKSTORE_*` từ file `.env` tại thư mục gốc. Không sử dụng các biến cũ `BOOKHUB_*`. Đặt `BOOKSTORE_SESSION_IDLE_SECONDS=604800` và `BOOKSTORE_SESSION_ABSOLUTE_SECONDS=604800` để duy trì phiên Admin trong một tuần; hai giá trị này cũng được ghi trong `.env.example`. Khi đã có `.env` cũ, phải sửa hai dòng này thủ công vì launcher giữ nguyên cấu hình đang tồn tại. `start.ps1` tự tạo khóa `BOOKSTORE_SESSION_ENCRYPTION_KEY` nếu chưa có; cần backup file `.env` an toàn và không commit file này.

Tài khoản Shop mới phải xác minh email trước khi đăng nhập. Token xác minh và đặt lại mật khẩu chỉ lưu SHA-256 trong `BOOKHUB_CUSTOMER_AUTH_TOKEN`, hết hạn sau 30 phút và chỉ sử dụng một lần. SMTP sử dụng `BOOKSTORE_SMTP_HOST`, `BOOKSTORE_SMTP_PORT`, `BOOKSTORE_SMTP_USER`, `BOOKSTORE_SMTP_PASSWORD`, `BOOKSTORE_SMTP_FROM` và một trong `BOOKSTORE_SMTP_STARTTLS` hoặc `BOOKSTORE_SMTP_SSL`.

Cả hóa đơn trực tiếp và bản nháp dùng chung đều cho phép tra hội viên qua số điện thoại hoặc email. Khi tạo hồ sơ, truyền `full_name` và email ở `contact`. Có thể gửi số điện thoại qua `additional_contact` hoặc bỏ qua. Yêu cầu tạo thiếu email trả về HTTP 422.

Khi đăng ký bằng email đã lưu tại quầy, `sp_DangKyKhachHang` lưu tên, điện thoại và mật khẩu đã băm cùng yêu cầu xác minh. `sp_XacThucEmailKhachHang` chỉ cập nhật hồ sơ tại quầy sau khi xác minh thành công và xóa các giá trị chờ. Số Shop thay thế số trên hồ sơ. Thông tin người nhận trên từng đơn được giữ nguyên. Gửi lại sẽ thay liên kết cũ. Mã khách trên hóa đơn, đơn online, phiên đăng nhập và thẻ hội viên là cùng một `MAKH`. Xem [hướng dẫn gộp dữ liệu cũ](../docs/COUNTER.md#nâng-cấp) trước khi triển khai API mới.

## API hiện có

| Method | Endpoint | Mục đích |
|---|---|---|
| GET | `/api/v1/health/live` | Liveness check |
| GET | `/api/v1/health/ready` | Kiểm tra backend và các bảng phiên trong SQL Server |
| POST | `/api/v1/auth/login` | Xác thực SQL Login và tạo session |
| GET | `/api/v1/auth/me` | Lấy người dùng/role/quyền hiện tại |
| GET | `/api/v1/system/time` | Trả về `server_time` theo UTC từ SQL Server cho phiên nhân viên còn hiệu lực. Không lưu bộ nhớ đệm. |
| POST | `/api/v1/auth/change-password` | Đổi mật khẩu SQL Login hiện tại |
| POST | `/api/v1/auth/logout` | Thu hồi session |
| GET | `/api/v1/products` | Danh sách/tìm kiếm sản phẩm |
| GET | `/api/v1/products/permissions` | Quyền thao tác sản phẩm |
| GET | `/api/v1/products/next-code` | Mã sản phẩm dự kiến |
| GET | `/api/v1/products/lookups` | Dữ liệu tra cứu biểu mẫu |
| GET | `/api/v1/products/groups/catalog` | Nhóm và sản phẩm theo thứ tự để tìm kiếm và xem chi tiết |
| POST | `/api/v1/products/groups` | Tạo nhóm mới. `products` giữ thứ tự và `representative_code` chọn riêng một mã trong nhóm |
| PUT/DELETE | `/api/v1/products/groups/{group_id}` | Chỉnh sửa hoặc giải tán nhóm theo phiên bản `revision` |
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
| GET | `/api/v1/invoices/payments/vnpay/{reference}` | Trạng thái giao dịch tại quầy và liên kết khi còn hạn |
| POST | `/api/v1/invoices/payments/vnpay/{reference}/cancel` | Dừng chờ giao dịch tại quầy và giải phóng giữ hàng |
| POST | `/api/v1/invoices/{invoice_code}/cancel` | Hủy hóa đơn và hoàn tồn kho nếu không có phiếu đổi trả |
| GET | `/api/v1/promotions` | Tìm kiếm khuyến mãi, lọc cả chương trình đã ngừng áp dụng |
| GET | `/api/v1/promotions/permissions` | Quyền quản lý khuyến mãi |
| GET | `/api/v1/storefront/vouchers` | Trả `revision` và danh sách mã công khai kèm mức giảm hoặc lý do chưa đủ điều kiện. `account_uses_left` là số lượt còn lại của tài khoản, bằng `null` nếu chưa đăng nhập hoặc không giới hạn theo tài khoản |
| GET | `/api/v1/promotions/{promotion_code}` | Chi tiết khuyến mãi |
| POST | `/api/v1/promotions` | Tạo khuyến mãi |
| PUT | `/api/v1/promotions/{promotion_code}` | Sửa toàn bộ khi chưa có chứng từ |
| GET | `/api/v1/promotions/voucher/products` | Danh sách hàng đang bán online và nhóm để chọn |
| PATCH | `/api/v1/promotions/{promotion_code}/items` | Gửi danh sách đầy đủ, giữ nguyên dòng đã dùng |
| PATCH | `/api/v1/promotions/{promotion_code}/name` | Đổi tên, không thay đổi tỷ lệ giảm/thời hạn |
| PATCH | `/api/v1/promotions/{promotion_code}/status` | Ngừng áp dụng khi chưa có chứng từ |
| GET | `/api/v1/returns` | Tìm phiếu đổi trả theo ngày và từ khóa (Quản lý/Admin/Kế toán) |
| GET | `/api/v1/returns/eligible-invoices` | Hóa đơn còn hiệu lực phát sinh trong ngày (Quản lý/Admin) |
| GET | `/api/v1/returns/invoice/{invoice_code}/items` | Dòng hàng, số lượng đã xử lý và số lượng còn lại |
| POST | `/api/v1/returns/preview` | Tính trước tiền hoàn và sản phẩm cần xác nhận khôi phục |
| POST | `/api/v1/returns` | Lập phiếu đổi trả qua Stored Procedure, cập nhật tồn kho trong transaction |
| GET | `/api/v1/returns/{return_code}` | Chi tiết phiếu đổi trả |
| DELETE | `/api/v1/returns/{return_code}` | Xóa phiếu và đảo tồn kho (chỉ Admin) |
| GET | `/api/v1/employees` | Tìm kiếm hồ sơ nhân viên (Quản lý và Admin) |
| GET | `/api/v1/employees/next-code` | Mã nhân viên dự kiến (chỉ Admin) |
| POST | `/api/v1/employees` | Tạo hồ sơ, SQL Login, Database User và vai trò trong transaction (chỉ Admin) |
| GET | `/api/v1/employees/{employee_code}` | Chi tiết hồ sơ (Quản lý và Admin). Chỉ Admin thấy trạng thái SQL Login |
| PATCH | `/api/v1/employees/{employee_code}/profile` | Quản lý và Admin sửa `name` hoặc `phone` của nhân viên, trừ hồ sơ Admin. Trường bỏ qua giữ nguyên giá trị. Tên phải có nội dung. Số điện thoại rỗng hoặc `null` sẽ xóa số cũ |
| PATCH | `/api/v1/employees/{employee_code}/role` | Cập nhật vai trò SQL Server và hồ sơ (chỉ Admin) |
| PATCH | `/api/v1/employees/{employee_code}/status` | Kích hoạt/ngưng SQL Login (chỉ Admin) |
| GET | `/api/v1/shifts/my` | Ca đang diễn ra của nhân viên; Kế toán thấy thêm ca đã kết thúc chưa chốt |
| POST | `/api/v1/shifts/{shift_id}/register` | Đăng ký ca đang diễn ra; SQL kiểm tra trùng ca và trạng thái |
| POST | `/api/v1/shifts/{shift_id}/closing-cash` | Ghi tiền cuối ca một lần (Kế toán/Admin) |
| GET | `/api/v1/shifts/manager/summary` | Tổng quan ca đang diễn ra và số nhân viên (Quản lý/Admin) |
| GET | `/api/v1/shifts/manager/current` | Danh sách ca đang diễn ra |
| GET | `/api/v1/shifts/manager/history` | Lọc lịch sử ca theo thời gian/từ khóa |
| GET | `/api/v1/shifts/manager/next?work_date=YYYY-MM-DD` | Xem trước số ca tiếp theo của ngày |
| POST | `/api/v1/shifts/manager` | Quản lý nhập ngày, giờ bắt đầu, giờ kết thúc và tiền đầu ca. SQL Server cấp số lớn nhất trong ngày cộng 1, kể cả ca qua đêm. |
| GET | `/api/v1/shifts/manager/{shift_id}` | Chi tiết ca |
| GET | `/api/v1/shifts/manager/{shift_id}/roster` | Danh sách nhân viên đăng ký trong ca |
| DELETE | `/api/v1/shifts/manager/{shift_id}` | Xóa ca chưa bắt đầu và chưa có hóa đơn (Quản lý/Admin) |
| GET | `/api/v1/imports/lookups` | Dữ liệu nhà cung cấp, sản phẩm và nhân viên để lập phiếu |
| GET | `/api/v1/imports/{import_code}` | Chi tiết phiếu, lịch sử kho và quyền sửa/hủy |
| POST | `/api/v1/imports` | Lập phiếu nhập và cập nhật tồn kho qua Stored Procedure |
| PUT | `/api/v1/imports/{import_code}/header` | Sửa nhà cung cấp/số hóa đơn NCC |
| PUT | `/api/v1/imports/{import_code}/details` | Sửa chi tiết, tồn kho và giá nhập bình quân |
| POST | `/api/v1/imports/{import_code}/cancel` | Hủy phiếu và hoàn tác tồn kho theo điều kiện SQL |

## Báo cáo

| Method | Endpoint | Mục đích |
|---|---|---|
| GET | `/api/v1/reports` | Danh sách nhóm và mẫu báo cáo (Quản lý/Kế toán/Admin) |
| GET | `/api/v1/reports/{report_key}` | Lấy dữ liệu báo cáo; hỗ trợ ngày, kỳ, từ khóa và bộ lọc tồn kho |
| GET | `/api/v1/reports/{report_key}/export.xlsx` | Xuất cùng bộ dữ liệu báo cáo thành tệp Excel |

Xem [27 mẫu báo cáo và quy tắc tính](../docs/REPORTS.md). Mẫu `actual_profit` nhận `period=day|month|year`. Mẫu `voucher` lọc theo ngày đặt và `keyword`. Mẫu `restock` nhận `history` và `coverage` từ 1 đến 365 ngày, `reserve` từ 0 đến 100.000 đơn vị. Mặc định lần lượt là 30, 14 và 2. API xem và xuất Excel nhận cùng bộ lọc.

### Khuyến mãi

Khi tạo và sửa, nhập `voucher_code` cho mọi phạm vi. Đây là giá trị khóa chính duy nhất `MAKM`, trả về dưới tên `makm` ở API quản trị. Mã gồm 3–32 chữ cái Latin không dấu, chữ số, gạch ngang hoặc gạch dưới, tự chuyển sang chữ hoa. `scope` nhận `pos`, `both`, `shop`, `items` hoặc `shipping`. Ngưỡng `minimum_subtotal` tính trên tiền hàng trước giảm, chưa tính phí giao. Thời gian hiệu lực dùng giờ Việt Nam.

```json
{
  "name": "Tháng đọc sách",
  "scope": "items",
  "voucher_code": "SACH10",
  "minimum_subtotal": 300000,
  "max_discount": 60000,
  "usage_limit": 100,
  "budget": 3000000,
  "per_account_limit": 1,
  "minimum_quantity": 2,
  "require_bundle": true,
  "is_public": true,
  "discount_rate": 0,
  "start_at": "2027-01-01T00:00:00",
  "end_at": "2027-01-31T23:59:59",
  "items": [
    {"product_code": "SP001", "kind": "percent", "value": 10},
    {"product_code": "SP002", "kind": "amount", "value": 5000}
  ]
}
```

Với `shop`, `items` và `shipping`, các số nguyên không âm `max_discount`, `usage_limit`, `budget`, `per_account_limit` và `minimum_quantity` mặc định 0 (không giới hạn). Với `pos` và `both`, cả năm phải bằng 0. Mã giới hạn theo tài khoản yêu cầu đăng nhập. Chỉ `items` được đặt `require_bundle=true` và phải chọn ít nhất hai mã sản phẩm. Chỉ các mã có kênh Shop được bật `is_public`.

API quản lý trả `usage_count`, `discount_committed`, `remaining_budget` và `overspend` dựa trên đơn chưa hủy. Báo giá chưa giữ lượt. Giao dịch đặt hàng kiểm tra sau khi nhận diện yêu cầu gửi lại. Ngân sách còn dương cho phép giảm đủ theo trần. Hết lượt hoặc đã hết ngân sách trả HTTP 409. Xem [ví dụ](../docs/VOUCHERS.md).

Với `shipping`, tỷ lệ từ 0,01% đến 100%. Mức giảm dự kiến trong kho là `null` trước báo giá GHN. `shipping_discount` là tiền giảm phí giao, `shipping_fee` là phần còn phải trả, `discount` chỉ giảm tiền hàng. Tổng khách trả bằng `subtotal - discount + shipping_fee`.

Khi `used=true`, chỉ đổi tên và điều chỉnh danh sách các món chưa dùng. Dòng có `locked=true` phải giữ nguyên trong `items`. Server kiểm tra lại lúc ghi. Shop gửi cùng một `voucher_code` tùy chọn khi gọi `POST /api/v1/storefront/shipping/ghn/quote` và `POST /api/v1/storefront/orders`. Đổi mã phải lấy báo giá mới. Số tiền do máy chủ tính từ giỏ và đối chiếu với `expected_total`.

Tài liệu OpenAPI: `/api/docs`.

## Chạy local / triển khai Shop và Admin qua Caddy

Cấu hình web dùng chung file `.env` ở thư mục gốc:

1. Cài Python 3.11+, SQL Server ODBC Driver 18 và dependencies: `python -m pip install -r backend/requirements.txt`.
2. Sao chép `.env.example` thành `.env`; cấu hình SQL Server, SQL Login dịch vụ Shop và thông tin VNPay Sandbox khi cần. Không commit `.env`.
3. Cài Node.js 20+ và dependencies trong `web` bằng `npm install`.
4. Cài Caddy trên Windows và bảo đảm `caddy version` chạy được từ PowerShell.
5. Trên máy Windows mới, mở PowerShell và chạy `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force` một lần để lưu chính sách cho tài khoản Windows hiện tại.
6. Chạy `.\start.ps1` tại thư mục gốc. Chính sách đã lưu vẫn có hiệu lực ở các cửa sổ PowerShell mới và sau khi khởi động lại máy. Script build Admin/Shop, khởi chạy FastAPI và Admin static server.
7. Nếu Caddy chưa chạy, chạy `caddy run` tại thư mục gốc và giữ cửa sổ này mở.

Production: Caddy phục vụ Shop tại `https://hungissmeee.ddns.net/`, Admin tại `https://hungissmeee.ddns.net/admin/`, API tại `/api/*`. Admin static server chỉ bind `127.0.0.1:12345`, FastAPI bind `127.0.0.1:8000`; chỉ forward TCP 80/443 đến máy Caddy. Không mở 12345, 5173, 8000 hoặc SQL Server ra Internet.

Hai frontend là hai bundle riêng: Admin build vào `web/dist-admin`, Shop build vào `web/dist-shop`. Vite chỉ dùng cho phát triển nội bộ; production dùng static Admin server và Caddy.

Tài liệu chi tiết: [WEB_PUBLIC_DEPLOYMENT.md](../docs/WEB_PUBLIC_DEPLOYMENT.md).

## Giới hạn và kiểm thử

- SQL Server lưu phiên Admin và Shop. Khóa Fernet nằm ngoài database trong `.env` và phải được backup cùng quy trình triển khai.
- Thời gian session mặc định là 7 ngày không hoạt động và 7 ngày tuyệt đối. Cấu hình API mặc định dùng một worker; trước khi tăng số worker cần kiểm thử worker hoàn tất đơn, giám sát và tải trên môi trường staging.
- BookHub không giới hạn tần suất đăng nhập, đăng ký, gửi email xác minh hoặc khôi phục mật khẩu, tra cứu đơn, lấy báo giá vận chuyển hay gửi tin nhắn hỗ trợ. Tra cứu đơn vẫn phải khớp mã đơn và số điện thoại người nhận.
- GitHub Actions hiện chạy unit/API tests, TypeScript + hai bản build, Playwright Admin/Shop và kiểm thử SQL Server 2022 trên database mới với quyền tối thiểu.
- Trước production cần diễn tập backup/restore, migration trên bản sao database hiện tại, xác nhận SQL role bằng từng tài khoản, thử Caddy/HTTPS/IP thực và đối soát kết quả báo cáo với dữ liệu nghiệp vụ.

## BookHub Online (branch `feature/bookhub-online`)

The storefront API is added separately from the employee SQL-login API. The storefront uses a dedicated SQL Login that must be a member only of `rl_OnlineStoreApi`.

### Database setup (fresh database)

Run the consolidated SQL files in this order, using a SQL Server DBA account:

1. Open `database/script.sql`.
2. In the SSMS editor, replace `NULL` in `@AdminPassword` and `@ServicePassword` with distinct strong passwords as Unicode SQL literals. Leave existing logins unset. Keep the edited script out of Git.
3. Execute the complete script on a SQL Server instance where `CSDLQLNHASACH` does not already exist. It creates the employee roles and Admin login, plus the `bookhub_online_api` SQL Login and database user. The service account is added only to `rl_OnlineStoreApi`.
4. Execute `database/sql_objects.sql` on `CSDLQLNHASACH`. This installs the Views, Stored Procedures, Triggers, and final object permissions.
5. Set the matching service-account credentials in the root `.env`:

```dotenv
BOOKSTORE_SQL_SERVER=localhost
BOOKSTORE_SQL_DATABASE=CSDLQLNHASACH
BOOKSTORE_ONLINE_SQL_USER=bookhub_online_api
BOOKSTORE_ONLINE_SQL_PASSWORD="THE_PASSWORD_SET_IN_SCRIPT_SQL"
```

Do not grant `db_owner` to `bookhub_online_api`. Do not commit the real passwords or `.env`. The server session encryption key remains outside SQL Server in `BOOKSTORE_SESSION_ENCRYPTION_KEY`.

The installer stops if `CSDLQLNHASACH` exists. For optional sample data, follow the [fresh installation guide](../docs/ONLINE_DATABASE_SETUP.md).

Register the IPN URL
`https://<your-domain>/api/v1/storefront/payments/vnpay/ipn`
in the VNPay merchant configuration after both SQL files have completed. The browser Return URL is not the payment authority; the signed IPN callback updates payment/order state.

### Storefront endpoints

- `GET /api/v1/storefront/session`: create/refresh guest session and CSRF token.
- `GET /api/v1/storefront/products`, `GET /api/v1/storefront/products/{product-url-key-or-code}`: public catalog; URL chi tiết có dạng `/products/{ten-da-bo-dau}-{ma-san-pham}`.
- `POST /api/v1/storefront/auth/register`, `POST /api/v1/storefront/auth/login`, `GET /api/v1/storefront/auth/me`, `POST /api/v1/storefront/auth/logout`.
- `GET /api/v1/storefront/cart`, `POST /api/v1/storefront/cart/items`, `PATCH /api/v1/storefront/cart/items/{product_code}`, `DELETE /api/v1/storefront/cart/items/{product_code}`.
- `POST /api/v1/storefront/orders`: create an order with `payment_method=COD` or `VNPAY`. Send `Idempotency-Key` and `X-CSRF-Token`. Reuse the same key and purchase details for retries. Keys are scoped to the customer account or the guest session.
- `GET /api/v1/storefront/orders` requires a signed-in customer. Filter by `channel=all|online|pos`, `keyword` (part of an order or receipt code) and `status`. Pagination uses `limit` (1–50, default 20) and `offset`. The response uses UTC dates and identifies each purchase by the pair `(channel, order_code)`. Receipts include `subtotal`, `discount`, `total` before refunds and `refund`. Canceled receipts have zero net spend. All receipt lines are in the list. Order detail, tracking and reorder endpoints apply to online orders only.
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

### Giới hạn vận hành hiện tại

Các tiến trình backend dùng chung phiên khách hàng qua SQL Server. Shop cần chạy qua HTTPS, cấu hình merchant/IPN VNPay thật khi mở thanh toán thật và duy trì expiry worker. Mọi đơn online mới phải có báo giá [GHN](../docs/GHN_SETUP.md). Gọi `POST /api/v1/storefront/shipping/ghn/quote` với địa chỉ, phương thức thanh toán và `cart_revision`. Khi đặt đơn, gửi lại `cart_revision`, `ghn_quote` và `expected_total`. Đổi địa chỉ, giỏ hàng hoặc phương thức thanh toán cần lấy phí mới. Admin chỉ tạo vận đơn qua GHN.

## Nhập một hóa đơn trên hai thiết bị

1. Đăng nhập Admin trên cả hai máy bằng cùng tài khoản có quyền lập hóa đơn. Dùng HTTPS để điện thoại mở được camera.
2. Trên máy tính, chọn **Hóa đơn → Tạo hóa đơn** và giữ màn hình này mở. Có thể thêm hàng trước khi ghép.
3. Trên điện thoại, chọn **Hóa đơn → Ghép thiết bị**. Nếu chỉ có một phiên chờ, điện thoại mở ngay giỏ hàng đó. Nếu có nhiều phiên, đối chiếu số phiên trên máy tính, giờ mở và sản phẩm rồi chọn đúng hóa đơn. Chọn **Camera** để quét.
4. Cả hai máy có thể thêm, sửa, xóa sản phẩm, nhập khuyến mãi, nhận tiền và lưu. Nếu cả hai quét một sản phẩm, mỗi lần quét hợp lệ cộng một đơn vị. Khi hai người cùng sửa một số lượng hoặc ô nhập, kiểm tra lại giá trị nếu thấy báo xung đột.
5. Bấm **Lưu hóa đơn** trên một trong hai máy. Cả hai cùng mở chi tiết hóa đơn đã lưu. Hóa đơn tiếp theo cần ghép riêng.

Khi một máy chọn **Quay lại** hoặc **Đóng**, máy còn lại giữ nguyên giỏ hàng, vẫn có thể thanh toán và tự trở về trạng thái chờ ghép. Trên máy vừa thoát, chỉ cần chọn **Ghép thiết bị** để vào lại.

**Tắt ghép** dừng nhận kết nối. **Ngắt ghép** loại máy kia khỏi phiên và tạm dừng nhận kết nối. Sau hai thao tác này, hãy chọn **Cho phép ghép** khi muốn ghép lại. Nếu mất mạng khi lưu, kiểm tra danh sách hóa đơn trước khi lập lại.

Phiên tạm nằm trong bộ nhớ của một tiến trình API (`BOOKSTORE_API_WORKERS=1`, mặc định). Sau 30 phút không chỉnh sửa, máy chủ đóng phiên và giữ giỏ có hàng dưới dạng bản nháp. Không cần thay đổi lược đồ SQL. Khi lưu hóa đơn, máy chủ kiểm tra lại ca làm việc, giá, VAT, khuyến mãi và tồn kho rồi ghi hóa đơn như luồng một máy.

Các API dưới `/api/v1/invoice-drafts` kiểm tra quyền lập hóa đơn và ràng buộc từng thiết bị với phiên đăng nhập. `POST /join` với `{}` tìm hóa đơn đang nhận kết nối của cùng tài khoản ở một phiên đăng nhập khác còn hiệu lực. Chỉ các màn hình có luồng SSE đang mở mới xuất hiện. Hai tab dùng chung cookie không thể ghép với nhau. Mỗi hóa đơn nhận tối đa hai thiết bị. Khi có nhiều hóa đơn, gửi lại `selection` của phiên đã chọn. Máy chủ kiểm tra lại lựa chọn trước khi ghép.

SSE tại `/{handle}/events` chỉ chuyển số phiên bản. Máy nhận đọc lại dữ liệu qua API đã xác thực. Khi lưu, máy chủ khóa phiên bản hiện tại và trả lại cùng mã hóa đơn cho yêu cầu lặp sau khi lưu thành công. Nếu tài khoản đã có năm phiên chưa lưu hoặc dịch vụ ghép tạm thời không khả dụng khi mở hóa đơn, có thể tiếp tục bán trên một máy rồi thử bật ghép lại.

### Thanh toán tại quầy

Cả `POST /api/v1/invoices` và trường `invoice` trong yêu cầu lưu bản nháp nhận `payment_method` bằng `TIEN_MAT` (mặc định, cần `cash`) hoặc `CHUYEN_KHOAN` (bỏ `cash`). Khi `vnpay_mode` của lookups là `manual`, chỉ gửi `transfer_confirmed: true` sau khi đã kiểm tra tiền vào tài khoản. Khi VNPAY bật, máy chủ từ chối xác nhận thủ công. Kết quả `created: false` kèm `payment_ref` cho biết mới tạo yêu cầu. Dùng mã này để đọc trạng thái tại `GET /api/v1/invoices/payments/vnpay/{payment_ref}`. Mở `payment_url` trên máy thu ngân để chọn phương thức trên trang VNPAY. Cả quầy và Shop đều bỏ qua `vnp_BankCode` khi tạo liên kết. Nếu VNPAY gửi mã ngân hàng trong IPN, phải giữ trường này khi kiểm tra chữ ký. Chỉ `THANH_CONG` kèm `mahd` mới cho phép in hóa đơn.

Khi ghép máy, gửi thay đổi `payment_method` kèm giá trị cũ và mới. Cả hai máy cùng chờ một giao dịch. Các yêu cầu VNPAY đang chờ hoặc cần đối soát nằm trong `open_payments` của danh sách hóa đơn, độc lập với bản nháp trong bộ nhớ. Thu ngân xem yêu cầu của mình. Quản lý và Admin xem được mọi quầy. Xem [cấu hình VNPAY tại quầy](../docs/VNPAY_SANDBOX_SETUP.md#5-thanh-toán-tại-quầy).

### Khôi phục hóa đơn đang nhập

Khi máy cuối cùng thoát, giỏ có sản phẩm chưa thanh toán sẽ xuất hiện tại **Hóa đơn → Bản nháp**. Dùng cùng tài khoản nhân viên, chọn **Mở lại** để tiếp tục. Khi một máy vẫn đang nhập, máy kia có thể dùng **Ghép thiết bị**. Giỏ trống và hóa đơn đã lưu không xuất hiện trong danh sách.

Máy chủ giữ tối đa 20 bản nháp mỗi tài khoản trong 24 giờ kể từ khi đóng phiên. Khởi động lại API sẽ xóa các phiên và bản nháp trong bộ nhớ. Nếu dịch vụ ghép không khả dụng khi tạo hóa đơn, chế độ bán một máy lưu nháp trong `localStorage` của trình duyệt khi đóng màn hình hoặc rời trang. Nháp này có nhãn **Trên máy này**, chỉ mở được bằng trình duyệt đó và bị xóa khi đăng xuất hoặc hết phiên đăng nhập.

- `GET /api/v1/invoice-drafts` trả về các bản nháp của tài khoản đang đăng nhập. Nếu tab đóng đột ngột trước khi gửi `POST /{handle}/leave`, có thể khôi phục khi tất cả kết nối SSE của giỏ đã mất.
- `POST /api/v1/invoice-drafts/{id}/resume` kiểm tra quyền, tải lại danh mục và giá, kiểm tra tồn kho rồi chuyển bản nháp thành một phiên mới. Nếu không đủ hàng, máy chủ giữ lại bản nháp. Mỗi bản nháp chỉ mở được một lần, kể cả khi hai thiết bị cùng yêu cầu.
- `POST /api/v1/invoice-drafts/{id}/discard` xóa bản nháp đã chọn. Thao tác này không ghi hóa đơn hoặc thay đổi tồn kho.

## Quét mã từ điện thoại và khôi phục phiếu nhập

Xem [thao tác quét mã](../web/README.md#quét-mã-khi-nhập-kho). Các phiên quét và bản nháp phiếu nhập nằm trong bộ nhớ của một tiến trình API, cùng giới hạn triển khai như hóa đơn. Dùng HTTPS khi mở camera trên điện thoại. Ảnh camera được giải mã tại thiết bị.

- `/api/v1/scan-links/{scope}` tách phiên quét `imports`, `stock_issues` và `products`. Máy nhận mở phiên cho phiếu nhập, phiếu xuất hoặc một ô Mã vạch hay ISBN. Máy quét phải đăng nhập cùng tài khoản ở phiên khác, có quyền tương ứng và chọn đúng phiên nếu có nhiều máy đang chờ. Các thao tác ghi dùng CSRF. Kết nối SSE chuyển mã đến biểu mẫu đang mở. Máy nhận xác nhận từng lượt quét. Nếu không nhận được xác nhận, kiểm tra biểu mẫu trước khi quét lại.
- `POST /api/v1/import-drafts` tạo phiên lập phiếu mới. Máy thứ hai đăng nhập riêng bằng cùng tài khoản có quyền lập phiếu rồi gọi `POST /api/v1/import-drafts/join`. Mỗi máy nhận một mã truy cập riêng. Kết nối SSE tại `/{handle}/events` báo phiên bản mới để cả hai máy tải lại phiếu. Chạy một tiến trình API với `BOOKSTORE_API_WORKERS=1`.
- `/{handle}/change` cộng dồn lượt quét và kiểm tra giá trị cũ của trường đang sửa. Nếu có xung đột, máy chủ trả về HTTP 409. Khi một máy thoát, máy còn lại có thể tiếp tục nhập. Giỏ có hàng được chuyển thành nháp khi máy cuối cùng rời phiên hoặc sau 30 phút không chỉnh sửa. Khi mất kết nối, chỉ dữ liệu đã đồng bộ có thể khôi phục.
- **Mở lại** nạp lại danh mục và nhà cung cấp, giữ đơn giá nhập và VAT đã điền. Chỉ một máy nhận được quyền mở lại. Nháp hết hạn sau 24 giờ, tối đa 20 nháp mỗi tài khoản. Nếu không tạo được phiên nháp lúc mở phiếu, trình duyệt có thể lưu nháp cục bộ khi đóng phiếu. Nháp cục bộ mất khi đăng xuất hoặc hết phiên đăng nhập.
- `POST /api/v1/import-drafts/{handle}/save` gọi lại nghiệp vụ lập phiếu hiện có. Gửi lại sau khi lưu thành công trong cùng phiên sẽ trả về mã phiếu đã tạo. Nếu mất kết nối khi lập phiếu, kiểm tra danh sách phiếu trước khi tạo lại. Sửa chứng từ đã ghi kho vẫn dùng các API sửa phiếu hiện có.

## Phiếu xuất kho

Với CSDL đã có phiếu xuất, chạy [BookHub-PhieuXuat.sql](../BookHub-PhieuXuat.sql) trước khi cập nhật API và Admin.

- `POST /api/v1/stock-issues` và `PUT /api/v1/stock-issues/{code}` chỉ yêu cầu `reason` khi `kind=KHAC`. Chỉ loại `TRA_NCC` cần và được gửi mã nhà cung cấp. Khi hủy phiếu, lý do hủy luôn bắt buộc.
- Mở chi tiết để lấy `permissions` và `version`. Gửi phiên bản đang xem khi sửa hoặc hủy để tránh ghi đè thay đổi. Khi sửa, bỏ `items` nếu chỉ cập nhật thông tin chung. Nếu gửi danh sách mặt hàng, gửi toàn bộ chi tiết mới. SQL Server kiểm tra lịch sử của cả mã cũ và mới, tồn khả dụng và cập nhật chênh lệch trong một giao dịch.
- `/api/v1/issue-drafts` hỗ trợ ghép, đồng bộ, mở lại và bỏ nháp như phiếu nhập. Dùng một tiến trình API. Gửi phiên bản đã kiểm tra đến `/{handle}/save` để ghi kho. Khi sửa chứng từ đã lưu, dùng `/api/v1/scan-links/stock_issues` với `target=issue` để quét từ điện thoại.

## Khôi phục biểu mẫu sản phẩm

`/api/v1/product-drafts` dùng chung cách quản lý phiên với phiếu nhập. Dùng một tiến trình API. Mỗi tài khoản có tối đa 5 biểu mẫu sản phẩm đang mở và 20 nháp được giữ trong 24 giờ sau khi đóng. Sau 30 phút không nhận cập nhật, máy chủ chuyển biểu mẫu có nội dung thành nháp. Khởi động lại API sẽ mất các nháp máy chủ.

- Tạo phiên bằng `POST` với `product_code` cho bản sửa hoặc `null` cho bản mới. Máy chủ kiểm tra quyền theo thao tác. Mỗi lần mở lại cấp một mã phiên mới và tải lại sản phẩm gốc nếu đang sửa.
- `/change` và `/leave` nhận số phiên bản cùng nội dung có thể chưa hoàn chỉnh. `/files/{key}` giữ ảnh tạm riêng theo phiên, tối đa 20 tệp JPEG, PNG hoặc WebP, 5 MB mỗi tệp. Khi bỏ ảnh, xóa nháp, nháp hết hạn hoặc lưu sản phẩm, máy chủ đóng tệp tạm.
- Chỉ `/{handle}/save` ghi sản phẩm qua nghiệp vụ hiện có. Trường `description` tương ứng với `SAN_PHAM.MO_TA`. [Nâng cấp cơ sở dữ liệu cũ](../docs/ONLINE_DATABASE_SETUP.md#gộp-mô-tả-trên-cơ-sở-dữ-liệu-đang-dùng) trước khi bật phiên bản API này. Gửi lại yêu cầu lưu thành công trong cùng phiên trả về mã đã lưu. Ảnh được ghi riêng sau khi có mã.

## Chat hỗ trợ toàn hệ thống

Mỗi tài khoản khách có một hội thoại riêng. Nhân viên kho, Quản lý và Admin có quyền `chat` để vào **Bán hàng → Tin nhắn khách hàng**. Mọi thao tác ghi dùng CSRF của ứng dụng tương ứng.

| Chức năng | Shop | Admin |
| --- | --- | --- |
| Báo có thay đổi bằng SSE | `GET /api/v1/storefront/chat/events` | `GET /api/v1/chat/events` |
| Đọc và gửi tin | `GET`, `POST /api/v1/storefront/chat/messages` | `GET`, `POST /api/v1/chat/conversations/{customer}/messages` |
| Hộp thư | Khách chỉ thấy hội thoại của mình | `GET /api/v1/chat/conversations` với `keyword`, `pending`, `offset` và `limit` |

- Hộp thư tìm theo tên hoặc mã khách. Dùng `pending=true` để chỉ lấy hội thoại có tin cuối do khách gửi. Kết quả `total` đếm hội thoại khớp bộ lọc, còn `pending` luôn đếm tất cả khách đang chờ trả lời.
- Trong Admin, mỗi tin nhân viên gửi có `employee_code` và `employee_name`. Hộp thư cũng trả hai trường này khi tin cuối do nhân viên gửi. Mã được ghi theo tài khoản SQL lúc gửi, tên lấy từ hồ sơ hiện tại. API Shop không trả hai trường này. Khi cập nhật cơ sở dữ liệu BookHub hiện có, làm theo [thứ tự nâng cấp](../docs/ONLINE_DATABASE_SETUP.md#nâng-cấp-bookhub-online-đang-chạy).
- Shop lấy mã khách từ phiên đăng nhập. Khi gửi, giao diện kèm `X-Chat-Customer` để phát hiện tài khoản thay đổi ở tab khác. Nhân viên chỉ trả lời sau khi khách đã nhắn.
- Gửi `text` tối đa 1.000 ký tự UTF-16 và `client_id` gồm 32 ký tự hex thường. Giữ cùng mã nếu thử lại. Đọc tối đa 40 tin mỗi lần, dùng `before` cho tin cũ hoặc `after` cho tin mới.
- Dùng **một tiến trình API** như cấu hình mặc định `BOOKSTORE_API_WORKERS=1`. Danh sách kết nối SSE nằm trong tiến trình. Cần bổ sung kênh phát sự kiện dùng chung trước khi chạy nhiều worker hoặc nhiều máy chủ API.
- Kết nối nhận `data: sync` khi mở, khi kết nối lại và sau khi lưu thành công tin của hội thoại. Tín hiệu không mang nội dung hay mã khách. Trình duyệt đọc phần còn thiếu bằng API có xác thực. Dòng giữ kết nối mỗi 20 giây không truy vấn lịch sử.

## Trả hàng sau giao

- Chỉ phía nhân viên có `POST /api/v1/online-orders/{order_code}/returns`. Gửi `Idempotency-Key`, `channel` (`CHAT`, `DIEN_THOAI` hoặc `TRUC_TIEP`), `reason` và `items` gồm `product_code`, `quantity`. Sử dụng `returns.remaining` trong chi tiết đơn để xem số lượng còn lại của từng sản phẩm.
- Quản lý và Admin dùng `POST /api/v1/online-orders/{order_code}/returns/{request_id}/review`. Gửi `status` bằng `CHO_NHAN_HANG` hoặc `TU_CHOI` và `response` công khai cho khách. Phải có phản hồi khi từ chối. Nếu nhận HTTP 409, tải lại chi tiết đơn để xem quyết định mới nhất.
- `GET /api/v1/online-orders?queue=returns` dành cho Quản lý và Admin, mỗi đơn hiện một lần theo phiếu chờ lâu nhất. Tách biệt với quy trình GHN trả kiện.
