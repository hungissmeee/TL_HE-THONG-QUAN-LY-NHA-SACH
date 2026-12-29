# BookHub Online – Hệ thống quản lý nhà sách

BookHub Online là phiên bản web của hệ thống quản lý nhà sách Lạc Việt. Mã nguồn được phát triển trên nhánh `feature/bookhub-online`, gồm giao diện quản trị nhân viên, cửa hàng trực tuyến, API và cơ sở dữ liệu SQL Server.

**Nâng cấp phiếu xuất và hồ sơ nhân viên** — Với CSDL đã có chức năng xuất kho, dừng API, sao lưu và chọn `CSDLQLNHASACH` trong SSMS. Chạy [BookHub-PhieuXuat.sql](BookHub-PhieuXuat.sql) và [BookHub-NhanVien.sql](BookHub-NhanVien.sql), sau đó cập nhật API, Admin và cấu hình Caddy. Bản cài mới đã có cả hai thay đổi. Nếu đã chạy bản mới của `BookHub-XuatKhoVaHoiVien.sql`, chỉ cần chạy thêm tệp nhân viên.

**[Nhãn Xu hướng và Phổ biến](docs/FLASH_SALE.md#nhãn-sản-phẩm-trên-shop)** dùng số liệu 30 ngày gần nhất. Quản lý xem thống kê và chỉnh ngoại lệ tại **Sản phẩm → Nhãn Shop**.

**Từ PR #24** — Sao lưu CSDL, chọn `CSDLQLNHASACH` trong SSMS rồi chạy [BookHub-LichSuDonShop.sql](BookHub-LichSuDonShop.sql) trước khi cập nhật API và Shop. Tệp bổ sung lịch sử mua hàng hai kênh, giữ nguyên dữ liệu hiện có.

**Từ PR #20 đến #23** — Dừng API, sao lưu CSDL và chọn `CSDLQLNHASACH` trong SSMS. Chạy [BookHub-GopKhachHang.sql](BookHub-GopKhachHang.sql) theo [hướng dẫn gộp khách hàng](docs/COUNTER.md#nâng-cấp) để giữ mã tại quầy, lịch sử và điểm của cả hai kênh. Nếu đã chạy bản #23, chạy lại tệp mới để bỏ số điện thoại phụ và yêu cầu email khi tạo hồ sơ.

**Nếu chưa cập nhật PR #22** — Chạy thêm [BookHub-BoGioiHan.sql](BookHub-BoGioiHan.sql) sau khi nâng cấp CSDL để cập nhật thủ tục chat. Cập nhật API, Admin và Shop cùng phiên bản rồi đăng nhập lại.

**Nâng cấp từ PR #18 hoặc #19** — Dừng API, sao lưu CSDL rồi chạy [BookHub-XuatKhoVaHoiVien.sql](BookHub-XuatKhoVaHoiVien.sql) trước khi cập nhật API, Admin và Shop. Tệp đã gồm thứ tự nhãn, phiếu xuất, hội viên tại quầy và trang Khách hàng. Với bản cũ hơn, xem [hướng dẫn cập nhật](docs/FLASH_SALE.md#cập-nhật-hệ-thống).

## 1. Thành phần hệ thống

| Thành phần | Công nghệ | Trách nhiệm |
|---|---|---|
| Admin | React, TypeScript, Vite | Quản trị nghiệp vụ dành cho nhân viên nhà sách |
| Shop | React, TypeScript, Vite | Cửa hàng trực tuyến dành cho khách hàng |
| Backend | Python, FastAPI | API, xác thực, quy tắc nghiệp vụ và xử lý đơn |
| Database | Microsoft SQL Server | Dữ liệu nghiệp vụ, tồn kho và phiên đăng nhập |
| Web server | Caddy | Phục vụ Shop, proxy Admin/API và HTTPS |
| Kiểm thử | unittest, Playwright, GitHub Actions | Unit/API tests, kiểm thử SQL Server và trình duyệt |

Admin và Shop là hai frontend/bundle riêng, cùng gọi FastAPI. Trình duyệt không kết nối trực tiếp đến SQL Server.

## 2. Chức năng chính

### Admin – quản trị nhà sách

- Quản lý sản phẩm sách và sản phẩm khác; ảnh sản phẩm được lưu trong `web/public/assets/products/`.
- Tạo [nhóm sản phẩm](docs/PRODUCT_GROUPS.md) trong **Quản lý kho → Nhóm sản phẩm**. Chọn ảnh đại diện, thứ tự phiên bản và mô tả chung trên Shop.
- Quản lý các nhóm danh mục: danh mục sách, tác giả, thể loại, nhà xuất bản và thương hiệu.
- Quản lý nhà cung cấp, phiếu nhập, hóa đơn, khuyến mãi và đổi trả tại quầy.
- [Lập phiếu xuất kho](docs/COUNTER.md#phiếu-xuất) để xuất hủy, trả nhà cung cấp, dùng nội bộ, tặng hoặc xuất khác. Có thể ghép hai thiết bị, lưu nháp, lọc, in, sửa và hoàn kho nếu lập sai. Chỉ xuất khác bắt buộc nhập lý do.
- [Tra hội viên bằng số điện thoại hoặc email](docs/COUNTER.md#hội-viên-tại-quầy) khi bán trực tiếp. Tạo hồ sơ mới cần họ tên và email. Số điện thoại là tùy chọn.
- [Tra cứu khách hàng](docs/COUNTER.md#quản-lý-khách-hàng) trong **Bán hàng → Khách hàng** để xem hạng, số đơn, chi tiêu trong năm và lịch sử mua online lẫn tại quầy.
- Hóa đơn tại quầy nhận tiền mặt hoặc chuyển khoản. Shop và quầy lưu giao dịch VNPAY trong cùng một bảng. Xem [cách nâng cấp và sao lưu trước khi xóa nhật ký khuyến mãi](docs/ONLINE_DATABASE_SETUP.md#nâng-cấp-thanh-toán-hóa-đơn-tại-quầy) và [cách bật VNPAY](docs/VNPAY_SANDBOX_SETUP.md#5-thanh-toán-tại-quầy).
- Quản lý và Admin có thể [sửa họ tên và số điện thoại nhân viên](web/README.md#sửa-hồ-sơ-nhân-viên). Chỉ Admin được tạo tài khoản, đổi vai trò và khóa hoặc mở khóa tài khoản.
- Tạo ca làm việc với số ca tự tăng theo ngày, tùy chỉnh giờ bắt đầu và kết thúc, hỗ trợ ca qua đêm, đăng ký và chốt tiền cuối ca.
- [Lập phiếu nhập trên hai thiết bị](web/README.md#quét-mã-khi-nhập-kho) và [in phiếu tính tiền Lạc Việt khổ 80 mm](web/README.md#in-hóa-đơn-tại-quầy). Khi nâng cấp CSDL đang dùng, xem [cách chạy tệp cập nhật trả hàng và ca làm việc](docs/ONLINE_DATABASE_SETUP.md#trả-hàng).
- Theo dõi đơn hàng online, xử lý đơn, vận đơn và cập nhật hành trình giao hàng.
- [Trả hàng online](docs/GHN_SETUP.md#trả-hàng-online) khi khách không nhận, tạo vận đơn lấy hàng về, nhận kiện khách tự gửi hoặc nhận tại quầy. Sau khi giao thành công, chỉ nhận trả toàn bộ đơn, nhập lại hàng tốt và ghi nhận hoàn đủ tiền trên chính đơn hàng. Có thể [mô phỏng trả hàng nội bộ](docs/GHN_SETUP.md#mô-phỏng-trả-hàng-nội-bộ) trên staging. Với CSDL đã có duyệt phiếu, xem [hướng dẫn nâng cấp](docs/ONLINE_DATABASE_SETUP.md#trả-hàng).
- Tạo [khuyến mãi tại quầy và voucher Shop](docs/VOUCHERS.md) bằng một mã tự nhập. Mỗi đơn Shop có thể dùng một voucher riêng sau khi tự giảm theo MAKM trên từng sản phẩm. Shop có kho mã công khai, giảm theo số lượng, theo bộ hoặc phí giao. Quản lý theo dõi hạn mức và các khoản chi vượt ngân sách.
- Xem [Các mẫu báo cáo, biểu đồ và xuất Excel](docs/REPORTS.md), gồm đề xuất nhập hàng, lợi nhuận thực tế theo kênh và hiệu quả voucher Shop.
- Tạo và điều hành [bình chọn sách](docs/BOOK_VOTE.md) trong **Bán hàng → Bình chọn sách**. Quản lý có thể chuyển vòng, hủy cuộc thi đang mở hoặc ẩn kết quả khỏi Shop sau khi có quán quân.

### Shop – cửa hàng trực tuyến

- Trên Shop, mở **Bộ lọc** để chọn danh mục sách, nhà xuất bản hoặc thương hiệu. Có thể kết hợp với giá sau giảm, Flash Sale, hàng còn bán, tác giả, thể loại và năm xuất bản.
- Trên Shop, chọn khoảng giá nhanh hoặc nhập giá tùy ý. **Đang giảm giá** bao gồm cả Flash Sale và ưu đãi theo % trên sản phẩm trước voucher. Có thể chọn ngưỡng giảm từ 10%, 20%, 30%, 50% hoặc sắp xếp **Giảm nhiều nhất**. Với sách, nhập năm rồi chọn **Từ năm này trở đi**. Với sản phẩm khác, có thể lọc **Xuất xứ thương hiệu**. Bấm dấu × trên từng điều kiện để gỡ riêng. Đường dẫn giữ các bộ lọc đã áp dụng và cách sắp xếp khi tải lại.
- Trong Admin, dùng bộ lọc danh mục, nhà xuất bản và thương hiệu ở **Sản phẩm** và khi chọn mặt hàng trong **Khuyến mãi**. Chọn thương hiệu sẽ xóa các điều kiện riêng của sách và ngược lại. **Xóa bộ lọc** giữ nguyên các mặt hàng đã đánh dấu.
- Xem số đơn, chi tiêu trong năm và ưu đãi tại **Tài khoản**. Bốn hạng [hội viên](docs/FLASH_SALE.md#hạng-và-ưu-đãi-hội-viên) gồm Đồng, Bạc, Vàng và Kim cương.
- Tham gia [bình chọn sách](docs/BOOK_VOTE.md) ở `/binh-chon`, xem ảnh bìa, theo dõi từng nhánh trên sơ đồ và xem lại kết quả.
- Quản lý giỏ hàng, tài khoản khách hàng và sổ địa chỉ.
- Đặt hàng bằng COD hoặc thanh toán VNPay Sandbox. Mặc định Shop lấy phí từ GHN. Trên staging, Admin có thể [bật giao nội bộ đồng giá](docs/GHN_SETUP.md#thử-giao-hàng-nội-bộ). Cần có báo giá hợp lệ trước khi đặt hàng.
- [Đơn hàng của tôi](docs/COUNTER.md#lịch-sử-mua-hàng-trên-shop) hiển thị cả đơn online và hóa đơn tại quầy. Lọc theo kênh, trạng thái hoặc mã chứng từ.
- Tra cứu đơn hàng, xem trạng thái và thông tin vận chuyển.
- Khách đã đăng nhập có thể xác nhận hoàn tất đơn đã giao; worker tự hoàn tất đơn sau 24 giờ kể từ khi ghi nhận giao hàng thành công.

Các luồng thanh toán, xuất kho, giữ hàng và cập nhật trạng thái được xác minh ở backend/SQL; frontend không được tự quyết định giá hoặc trạng thái thanh toán.

## 3. Kiến trúc và bảo mật

- Nhân viên đăng nhập bằng SQL Login riêng. Backend kiểm tra SQL identity, role và hồ sơ nhân viên trên các request được bảo vệ.
- Shop sử dụng SQL Login dịch vụ riêng `bookhub_online_api`, chỉ thuộc role tối thiểu `rl_OnlineStoreApi`; không cấp `db_owner`.
- Session Admin và Shop được lưu trong SQL Server; token session chỉ lưu dạng hash.
- Phiên mặc định hết hạn sau 7 ngày không hoạt động hoặc 7 ngày tuyệt đối; cấu hình trong `.env` phải đặt cả hai biến thời hạn là `604800` giây.
- Cookie session dùng HttpOnly; request ghi dữ liệu được bảo vệ bằng CSRF.
- Mật khẩu SQL Login nhân viên được mã hóa bằng Fernet. Khóa `BOOKSTORE_SESSION_ENCRYPTION_KEY` nằm trong file `.env`, ngoài database.
- BookHub cho phép thử đăng nhập lại ngay. Khi công khai dịch vụ, lưu ý [rủi ro thử mật khẩu và gửi thư liên tục](docs/WEB_PUBLIC_DEPLOYMENT.md).
- Backend và các dịch vụ nội bộ bind loopback; khi triển khai công khai, Caddy là đầu mối nhận kết nối Internet.

## 4. Yêu cầu môi trường

- Windows 10/11 hoặc Windows Server cho launcher triển khai hiện tại.
- Python 3.11 trở lên.
- Node.js 20 trở lên.
- Microsoft SQL Server 2017 trở lên và Microsoft ODBC Driver 18 for SQL Server.
- Caddy trong PATH để chạy HTTPS bằng `caddy run`.
- Tài khoản SQL Server có quyền DBA/sysadmin để cài đặt schema và đối tượng SQL.

## 5. Cài đặt database

Shop dùng [địa chỉ GHN hai cấp](docs/GHN_SETUP.md) gồm tỉnh/thành và phường/xã. Dùng cơ sở dữ liệu có cấu trúc hai cấp tương ứng.

**Đã có dữ liệu** — Từ PR #24, chạy [bản lịch sử đơn Shop](BookHub-LichSuDonShop.sql). Từ PR #20 đến #23, dùng [bản gộp khách hàng](BookHub-GopKhachHang.sql). Từ PR #18 hoặc #19, dùng [bản nâng cấp xuất kho và hội viên](BookHub-XuatKhoVaHoiVien.sql). Từ PR #17, chạy [bản nhãn và hội viên](BookHub-NhanVaHoiVien.sql) trước rồi chạy bản xuất kho. Xem [thứ tự nâng cấp](docs/FLASH_SALE.md#cập-nhật-hệ-thống) nếu dùng bản cũ hơn.

[Nâng cấp nhóm sản phẩm và sắp xếp tự nhiên](docs/PRODUCT_GROUPS.md#nâng-cấp-cơ-sở-dữ-liệu-đang-dùng) trước khi cập nhật ứng dụng. Nếu đã có nhóm, chạy lại bản nâng cấp mới để thêm cột `THANH_VIEN_NHOM.LA_DAI_DIEN` lưu dấu sao độc lập với thứ tự.

Chạy [nâng cấp bình chọn sách](docs/BOOK_VOTE.md#cài-đặt) để bổ sung `VONG_BINH_CHON`, `CACH_DONG` và các thủ tục mới, kể cả khi đã có lịch sử bình chọn.

**Cài mới**

1. Mở `database/script.sql` bằng SSMS.
2. Trong cửa sổ SSMS, thay `NULL` ở `@AdminPassword` và `@ServicePassword` bằng hai mật khẩu mạnh, khác nhau theo cú pháp chuỗi `N'…'`. Chỉ điền cho login cần tạo mới. Không lưu mật khẩu vào Git.
3. Chọn `@GhnEnv` trùng với `BOOKSTORE_GHN_ENV` trong `.env`. Giữ `staging` cho dữ liệu mẫu. Chạy toàn bộ `database/script.sql` trên SQL Server chưa có database `CSDLQLNHASACH`.
4. Chọn database `CSDLQLNHASACH`, chạy toàn bộ `database/sql_objects.sql`.
5. [Cấu hình GHN](docs/GHN_SETUP.md) và chạy `python -m backend.check_ghn`. Hai file SQL trên đã bao gồm phần GHN.
6. Kiểm tra `bookhub_online_api` chỉ thuộc `rl_OnlineStoreApi`, không thuộc `db_owner` hoặc role nhân viên.

[Hướng dẫn cài mới và kiểm tra](docs/ONLINE_DATABASE_SETUP.md) có thứ tự chạy cả bốn tệp. Nếu cần dữ liệu mẫu, chọn `CSDLQLNHASACH` và chạy `01_BookHub_DanhMuc_CaiMoi.sql`. Chỉ chạy `02_BookHub_ThuNghiem_CaiMoi.sql` trên máy thử nghiệm sau file 01. Có thể [kiểm kê lược đồ](scripts/audit_schema.sql) và đối chiếu [kết quả rà soát BCNF](docs/ONLINE_DATABASE_SETUP.md#rà-soát-3nf-và-bcnf).

## 6. Cấu hình môi trường

1. Sao chép `.env.example` tại thư mục gốc thành `.env`.
2. Cấu hình nhóm `BOOKSTORE_SQL_*` cho SQL Server.
3. Điền `BOOKSTORE_ONLINE_SQL_USER` và `BOOKSTORE_ONLINE_SQL_PASSWORD` trùng với SQL Login dịch vụ đã tạo trong database.
4. Đặt `BOOKSTORE_SESSION_IDLE_SECONDS=604800` và `BOOKSTORE_SESSION_ABSOLUTE_SECONDS=604800` (7 ngày). Launcher không tự ghi đè giá trị đã có.
5. Cấu hình `BOOKSTORE_SESSION_ENCRYPTION_KEY`. Launcher có thể tạo khóa khi khởi chạy lần đầu; phải giữ nguyên và backup khóa này an toàn.
6. Điền Token, Shop ID và môi trường theo [hướng dẫn GHN](docs/GHN_SETUP.md).
7. Điền VNPay Sandbox nếu cần kiểm thử thanh toán.

Không commit `.env`, mật khẩu SQL, VNPay Hash Secret hoặc khóa mã hóa session. Tham khảo [backend/README.md](backend/README.md) và [docs/VNPAY_SANDBOX_SETUP.md](docs/VNPAY_SANDBOX_SETUP.md).

## 7. Khởi chạy

### Chạy tích hợp trên Windows

Cài dependencies:

```powershell
python -m pip install -r backend/requirements.txt
cd web
npm install
cd ..
```

Trên máy Windows mới, mở PowerShell tại thư mục dự án và chạy lệnh sau **một lần cho tài khoản Windows hiện tại**:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force
```

Thiết lập được lưu cho tài khoản Windows hiện tại và vẫn có hiệu lực sau khi đóng PowerShell hoặc khởi động lại máy; không cần chạy lại mỗi lần. `RemoteSigned` cho phép chạy script cục bộ; script mang dấu tải từ Internet cần chữ ký hợp lệ. Chỉ khi Windows chặn một file đã kiểm tra nguồn gốc, bỏ chặn riêng file đó, ví dụ `Unblock-File .\start.ps1`. Không cần quyền Administrator. Nếu Group Policy của tổ chức ghi đè chính sách, hãy liên hệ quản trị viên.

Cài Caddy và bảo đảm lệnh `caddy version` hoạt động, sau đó từ thư mục gốc chạy:

```powershell
.\start.ps1
```

Sau khi script build xong Admin và Shop, mở FastAPI và Admin static server, chạy lệnh sau ngay tại thư mục gốc nếu Caddy chưa chạy.

```powershell
caddy run
```

Caddy tự đọc `Caddyfile`. Giữ cửa sổ này mở để phục vụ HTTPS. Bạn có thể khởi động lại Backend và Admin bằng `.\start.ps1` mà vẫn để Caddy chạy.

| Thành phần | Đường dẫn |
|---|---|
| Shop | `https://<domain>/` |
| Admin | `https://<domain>/admin/` |
| API | `https://<domain>/api/` |
| OpenAPI docs | `https://<domain>/api/docs` |

### Chạy phát triển riêng

Mở terminal backend tại thư mục gốc:

```powershell
python -m backend
```

Mở terminal frontend tại thư mục `web`:

```powershell
npm install
npm run dev:admin
```

Có thể chạy Shop dev server ở terminal khác:

```powershell
npm run dev:shop
```

Hai Vite dev server proxy API về FastAPI tại `127.0.0.1:8000`. Chế độ Vite chỉ dùng cho phát triển, không phải cấu hình public production.

### Lưu ý mạng

Khi public qua Caddy, chỉ forward TCP 80/443 tới máy chủ. Không mở trực tiếp SQL Server 1433, FastAPI 8000, Admin static server 12345 hoặc Vite 5173 ra Internet. Cần DNS đúng và certificate HTTPS hợp lệ.

Hướng dẫn: [docs/WEB_PUBLIC_DEPLOYMENT.md](docs/WEB_PUBLIC_DEPLOYMENT.md).

## 8. Kiểm thử và CI

Các workflow trên GitHub Actions hiện bao gồm:

| Workflow | Phạm vi |
|---|---|
| CI - Kiểm thử hệ thống quản lý nhà sách | Compile và unit/API tests của ứng dụng hiện tại |
| BookHub Online API tests | Compile backend và kiểm thử storefront/worker |
| BookHub Online schema tests | Kiểm tra hợp đồng SQL và cài đặt/tích hợp SQL Server 2022 với quyền tối thiểu |
| BookHub Online storefront build | Build Shop/Admin và smoke test static server |
| CI - Web frontend | TypeScript, Vite build và Playwright E2E cho Admin/Shop |

CI xanh là điều kiện cần, không thay thế việc backup/restore, xác minh role bằng tài khoản SQL riêng, kiểm thử thanh toán và nghiệm thu trên máy chủ triển khai.

## 9. Tài liệu liên quan

- [web/README.md](web/README.md) – Frontend Admin và Shop.
- [backend/README.md](backend/README.md) – API, session, endpoint và chạy backend.
- [docs/ONLINE_DATABASE_SETUP.md](docs/ONLINE_DATABASE_SETUP.md) – Cài đặt SQL Login dịch vụ và database.
- [docs/WEB_PUBLIC_DEPLOYMENT.md](docs/WEB_PUBLIC_DEPLOYMENT.md) – Triển khai Windows/Caddy/HTTPS.
- [docs/VNPAY_SANDBOX_SETUP.md](docs/VNPAY_SANDBOX_SETUP.md) – Thiết lập VNPay Sandbox.
- [docs/BOOKHUB_ONLINE_ROADMAP.md](docs/BOOKHUB_ONLINE_ROADMAP.md) – Trạng thái và lộ trình phát triển.
- [database/seeds/README.md](database/seeds/README.md) – Nạp danh mục sản phẩm và dữ liệu thử nghiệm tùy chọn.
