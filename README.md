# Hệ thống quản lý nhà sách Lạc Việt

[Cài mới trên Windows](#4-chuẩn-bị-máy-thử-nghiệm) · [Chạy thử](#71-chạy-trên-máy-cá-nhân) · [Xử lý lỗi](#73-xử-lý-lỗi-thường-gặp)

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
- Hóa đơn tại quầy nhận tiền mặt hoặc chuyển khoản. Shop và quầy lưu giao dịch VNPAY trong cùng một bảng. Xem [cách bật VNPAY](docs/VNPAY_SANDBOX_SETUP.md#5-thanh-toán-tại-quầy).
- Quản lý và Admin có thể [sửa họ tên và số điện thoại nhân viên](web/README.md#sửa-hồ-sơ-nhân-viên). Chỉ Admin được tạo tài khoản, đổi vai trò và khóa hoặc mở khóa tài khoản.
- Tạo ca làm việc với số ca tự tăng theo ngày, tùy chỉnh giờ bắt đầu và kết thúc, hỗ trợ ca qua đêm, đăng ký và chốt tiền cuối ca.
- [Lập phiếu nhập trên hai thiết bị](web/README.md#quét-mã-khi-nhập-kho) và [in phiếu tính tiền Lạc Việt khổ 80 mm](web/README.md#in-hóa-đơn-tại-quầy).
- Theo dõi đơn hàng online, xử lý đơn, vận đơn và cập nhật hành trình giao hàng.
- [Trả hàng online](docs/GHN_SETUP.md#trả-hàng-online) khi khách không nhận, tạo vận đơn lấy hàng về, nhận kiện khách tự gửi hoặc nhận tại quầy. Sau khi giao thành công, chỉ nhận trả toàn bộ đơn, nhập lại hàng tốt và ghi nhận hoàn đủ tiền trên chính đơn hàng. Có thể [mô phỏng trả hàng nội bộ](docs/GHN_SETUP.md#mô-phỏng-trả-hàng-nội-bộ) trên staging.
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

## 4. Chuẩn bị máy thử nghiệm

Các bước dưới đây dành cho Windows 10/11 hoặc Windows Server. Để chạy thử trên máy cá nhân, hãy làm lần lượt từ mục 4 đến mục 7.3. Caddy và tên miền chỉ cần cho phần HTTPS ở mục 7.4.

| Thành phần | Yêu cầu |
|---|---|
| Python 3.11 trở lên | Có lệnh `python`, mô-đun `venv` và `pip` |
| Node.js 20 trở lên | Cài kèm npm để chạy Admin và Shop |
| SQL Server 2017 trở lên | Bật xác thực SQL Server và Windows (Mixed Mode). Khởi động lại dịch vụ nếu vừa đổi chế độ. |
| SQL Server Management Studio (SSMS) | Dùng tài khoản có quyền tạo CSDL và SQL Login để cài mới |
| Microsoft ODBC Driver 18 for SQL Server | Chọn bản cùng kiến trúc với Python, thường là x64 |

Mở PowerShell. Nếu đã tải và giải nén mã nguồn, chuyển đến thư mục chứa `start.ps1` và bỏ qua hai lệnh Git.

```powershell
git clone --branch main https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH.git
Set-Location TL_HE-THONG-QUAN-LY-NHA-SACH
```

Kiểm tra các lệnh sau trước khi cài thư viện. Dòng cuối cần trả về trình điều khiển ODBC 18.

```powershell
python --version
node --version
npm --version
Get-OdbcDriver -Name "ODBC Driver 18 for SQL Server"
```

## 5. Cài mới cơ sở dữ liệu

**Đã có dữ liệu?** [Chuyển CSDL đang dùng sang GMT+7](docs/GIO_VIET_NAM.md) trước khi chạy API mới. Bản cài mới đã lưu giờ Việt Nam cho cả quầy và Shop, không cần chuyển thêm.

**Chỉ chạy [database/script.sql](database/script.sql) một lần trên máy chủ chưa có `CSDLQLNHASACH`.** Tệp tạo CSDL, bảng, chỉ mục, tài khoản, vai trò, view, hàm, thủ tục, trigger và quyền. Nếu tên CSDL đã tồn tại, bộ cài sẽ dừng. Hãy dùng một SQL Server instance riêng để thử nghiệm và giữ nguyên dữ liệu đang có.

1. Trong SSMS, kết nối đúng máy chủ bằng tài khoản quản trị. Ghi lại tên máy chủ để điền vào `.env`. Mở tệp bằng **File → Open → File**.
2. Trong cửa sổ truy vấn, thay `NULL` của `@AdminPassword` và `@ServicePassword` bằng hai mật khẩu mạnh, khác nhau, theo cú pháp `N'…'`. Mật khẩu đầu dùng cho `admin`, mật khẩu sau dùng cho `bookhub_online_api`. Nếu login đã tồn tại, giữ `NULL` cho login đó và dùng mật khẩu hiện tại.
3. Giữ `@GhnEnv = 'staging'` trên máy thử. Không chọn riêng đoạn lệnh nào. Nhấn **F5** để chạy toàn bộ tệp, kiểm tra **Messages** và đóng cửa sổ mà không lưu mật khẩu vào mã nguồn.
4. Làm mới **Databases**, chọn `CSDLQLNHASACH` rồi chạy [truy vấn kiểm tra](scripts/audit_schema.sql). Bản cài hiện tại có 62 bảng có khóa chính. Đối chiếu [kết quả mong đợi](docs/ONLINE_DATABASE_SETUP.md#kiểm-tra-sau-khi-cài). Tài khoản Shop chỉ thuộc `rl_OnlineStoreApi`, không cấp `db_owner`.

### Cập nhật báo cáo và quầy cho CSDL đang dùng

Chỉ dùng bản cập nhật báo cáo sau khi CSDL đã chuyển sang GMT+7. Tệp này không chuyển dữ liệu thời gian cũ.

Bản cập nhật này gồm báo cáo hai kênh, biểu đồ sức bán của nhóm nguy cơ hết hàng, tên khách trong gợi ý số điện thoại và quyền chốt ca của Quản lý. Biểu đồ cần hàm `fn_BanRongSanPham` và thủ tục `sp_BanRongTheoGio`. Cần cập nhật cả thủ tục sp_ChotCa và quyền thực thi của vai trò rl_QuanLy trước khi dùng giao diện mới. Nếu đã chạy bản cập nhật cũ, hãy tạo lại tệp từ mã nguồn hiện tại. Nếu CSDL đã có báo cáo tuổi tồn, đề xuất nhập và hội viên tại quầy, hãy sao lưu CSDL, sau đó chạy lệnh sau từ thư mục dự án.

```powershell
python -m scripts.export_report_update
```

Lệnh chỉ tạo tệp `CapNhatBaoCaoVaQuay.sql` từ các định nghĩa trong bộ cài. Trong SSMS, mở cửa sổ mới, **chọn đúng CSDL nhà sách đang dùng** và chạy toàn bộ tệp vừa tạo bằng tài khoản quản trị. Tệp cập nhật hàm và thủ tục trong cùng một giao dịch, giữ nguyên dữ liệu và tài khoản. Khởi động lại API và cập nhật giao diện quản trị cùng phiên bản. Xem [cách đọc cảnh báo trên Tổng quan](docs/REPORTS.md#cảnh-báo-trên-tổng-quan).

## 6. Cấu hình môi trường

### 6.1. Cài thư viện và tạo tệp cấu hình

Từ thư mục gốc, chạy lần lượt trong cùng cửa sổ PowerShell. Lệnh sao chép giữ nguyên `.env` nếu tệp đã có.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
Set-Location web
npm install
Set-Location ..
```

Nếu PowerShell chặn tập lệnh và chính sách máy cho phép, chạy `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` rồi thử lại trong cửa sổ đó. Có thể dùng trực tiếp `.\.venv\Scripts\python.exe` thay cho `python` sau bước tạo môi trường và dùng `npm.cmd` thay cho `npm`.

### 6.2. Kết nối SQL Server và tạo khóa phiên

Khi đã kích hoạt môi trường Python, chạy lệnh sau một lần để tạo khóa Fernet. Sao chép toàn bộ kết quả, kể cả dấu `=` cuối. Giữ nguyên khóa giữa các lần chạy và sao lưu ở nơi an toàn.

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Mở `.env` ở thư mục gốc, sửa trực tiếp các dòng tương ứng. Thay cả phần nằm trong dấu `< >` và bỏ hai dấu đó. Dùng `localhost\SQLEXPRESS` nếu đây là tên instance trong SSMS. Nếu mật khẩu chứa dấu `#` hoặc khoảng trắng, đặt giá trị trong dấu nháy phù hợp. Không đưa `.env`, khóa hay mật khẩu thật lên Git.

```dotenv
BOOKSTORE_SQL_SERVER=localhost
BOOKSTORE_SQL_DATABASE=CSDLQLNHASACH
BOOKSTORE_ONLINE_SQL_USER=bookhub_online_api
BOOKSTORE_ONLINE_SQL_PASSWORD=<mat_khau_dich_vu>
BOOKSTORE_SESSION_ENCRYPTION_KEY=<khoa_phien>
BOOKSTORE_SESSION_IDLE_SECONDS=604800
BOOKSTORE_SESSION_ABSOLUTE_SECONDS=604800
BOOKSTORE_API_WORKERS=1
BOOKSTORE_STOREFRONT_URL=http://127.0.0.1:5173
BOOKSTORE_GHN_ENV=staging
BOOKSTORE_GHN_TOKEN=<token_thu>
BOOKSTORE_GHN_SHOP_ID=<ma_cua_hang_thu>
BOOKSTORE_POS_VNPAY_ENABLED=0
```

Hai thời hạn phiên đều là 7 ngày. Dùng một tiến trình API để các thiết bị chia sẻ bản nháp và nhận tin nhắn. Khởi động lại API sau mỗi lần sửa `.env`.

### 6.3. Chuẩn bị dữ liệu và dịch vụ thử nghiệm

- **Dữ liệu mẫu tùy chọn.** Chạy `python -m scripts.bookhub_seed ..\bookhub-data --demo` rồi nhập mật khẩu khách thử khi được hỏi. Trong SSMS, chọn `CSDLQLNHASACH`, chạy `01_BookHub_DanhMuc_CaiMoi.sql` trước, sau đó chạy `02_BookHub_ThuNghiem_CaiMoi.sql` trong thư mục vừa tạo. Tệp 01 tạo 500 sản phẩm với tồn kho bằng 0. Tệp 02 thêm tồn kho, khách hàng và giao dịch thử. Để khớp Bảng 5.5 của báo cáo, chạy tiếp `03_BookHub_BaoCao.sql` ngay sau tệp 02 trên bản cài mới staging có admin (62 bảng, 16.297 dòng). [Xem hướng dẫn dữ liệu mẫu](database/seeds/README.md).
- **GHN staging.** Dùng token và Shop ID cùng môi trường với `@GhnEnv`. Nếu chưa biết Shop ID, điền token rồi chạy `python -m backend.check_ghn --shops`. Kiểm tra cấu hình bằng `python -m backend.check_ghn` và thử báo phí bằng `python -m backend.check_ghn --api`. Shop cần báo giá hợp lệ để đặt hàng giao qua GHN. [Cách thiết lập GHN](docs/GHN_SETUP.md).
- **Email.** Muốn thử đăng ký, xác minh hoặc quên mật khẩu, điền nhóm `BOOKSTORE_SMTP_*` cho hộp thư thử và kiểm tra liên kết trỏ về đúng Shop. Không gửi thư thật đến địa chỉ mẫu.
- **Thanh toán.** Giữ `BOOKSTORE_POS_VNPAY_ENABLED=0` khi chỉ thu tiền mặt. Xem [QR tại quầy và mô phỏng trên staging](docs/VNPAY_SANDBOX_SETUP.md#5-thanh-toán-tại-quầy). Để thử VNPAY Sandbox, xem mục 7.4. Để trống thông tin dịch vụ chưa dùng.

## 7. Khởi chạy

### 7.1. Chạy trên máy cá nhân

Mở ba cửa sổ PowerShell tại thư mục gốc và giữ cả ba chạy. Mỗi cửa sổ thực hiện một dòng trong bảng.

| Cửa sổ | Lệnh PowerShell | Địa chỉ |
|---|---|---|
| API | Kích hoạt `.\.venv\Scripts\Activate.ps1` rồi chạy `python -m backend` | [Kiểm tra API](http://127.0.0.1:8000/api/v1/health/live) |
| Admin | `Set-Location web` rồi `npm run dev:admin` | http://127.0.0.1:12345/ |
| Shop | `Set-Location web` rồi `npm run dev:shop` | http://127.0.0.1:5173/ |

Hai giao diện tự chuyển tiếp yêu cầu API đến cổng 8000. Nhấn **Ctrl+C** trong từng cửa sổ để dừng. Lần chạy sau chỉ cần mở lại ba tiến trình nếu thư viện và cấu hình không đổi.

### 7.2. Kiểm tra sau khi chạy

Trong cửa sổ PowerShell khác, gọi hai địa chỉ sau.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/live
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

1. `live` trả về `status = ok`. `ready` trả về `status = ready` và cả hai kho phiên có giá trị `sqlserver`.
2. Đăng nhập Admin bằng `admin` và mật khẩu ở mục 5. Tạo tài khoản nhân viên thử cho từng vai trò, đăng xuất rồi đăng nhập lại để kiểm tra quyền quản lý, thu ngân, kho và kế toán. Không dùng `bookhub_online_api` để đăng nhập giao diện.
3. Nếu đã nạp dữ liệu mẫu, đăng nhập Shop bằng `kh001@bookhub.test` và mật khẩu đã nhập khi tạo dữ liệu. Thêm sản phẩm còn hàng vào giỏ, chọn địa chỉ, kiểm tra phí GHN staging và đặt đơn COD. Đối chiếu mã đơn và tổng tiền ở Admin.

### 7.3. Xử lý lỗi thường gặp

| Hiện tượng | Cách kiểm tra |
|---|---|
| Không kết nối được `live` | Xem cửa sổ API, kiểm tra môi trường Python và cổng 8000 bằng `Test-NetConnection 127.0.0.1 -Port 8000`. |
| `ready` trả HTTP 503 | Kiểm tra tên instance, ODBC 18, đăng nhập SQL của dịch vụ, khóa Fernet và bảng phiên. Sửa `.env` rồi chạy lại API. |
| Admin hoặc Shop báo cổng đã dùng | Dừng tiến trình cũ hoặc bộ khởi chạy Caddy trước khi chạy Vite. |
| Shop chưa có hàng để bán | Kiểm tra giá và tồn kho. Nếu chỉ nạp tệp 01, hãy nhập kho hoặc nạp tệp 02 trên CSDL thử nghiệm đúng điều kiện. |
| GHN không báo phí | So khớp môi trường, token, Shop ID và địa chỉ hai cấp rồi chạy lại bước 6.3. |

### 7.4. Chạy HTTPS với Caddy và VNPAY Sandbox

Dừng ba tiến trình phát triển. Cài Caddy vào PATH, kiểm tra bằng `caddy version`. Trỏ DNS về máy chủ, mở TCP 80/443 và thay tên miền mẫu trong `Caddyfile`, `BOOKSTORE_WEB_ALLOWED_ORIGINS` và `BOOKSTORE_STOREFRONT_URL`. Dùng HTTPS cho tên miền của bạn. Không công khai trực tiếp các cổng 1433, 8000, 12345 hoặc 5173.

**Lưu ý về tên miền.** Cả `start.ps1` và `start-with-caddy.ps1` đều thay các tên miền dạng `*.ddns.net` trong `.env` bằng `hungissmeee.ddns.net`. Nếu dùng tên miền DDNS riêng, hãy sao lưu `.env` và sửa tên miền mẫu trong tập lệnh trước khi khởi chạy. Kiểm tra lại các URL sau khi chạy.

Nếu thử VNPAY, sửa các dòng sau trong `.env`. Đăng ký đúng URL IPN trên cổng quản trị Sandbox. Return đưa khách về trình duyệt, IPN gửi kết quả thanh toán tới máy chủ. Quầy cần cấu hình [Merchant Hosted QR](docs/VNPAY_SANDBOX_SETUP.md#5-thanh-toán-tại-quầy) riêng. IPN thành công có thể lập hóa đơn và trừ tồn trong CSDL thử nghiệm.

```dotenv
BOOKSTORE_VNPAY_TMN_CODE=<ma_thu>
BOOKSTORE_VNPAY_HASH_SECRET=<bi_mat_thu>
BOOKSTORE_VNPAY_RETURN_URL=https://<ten_mien>/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=https://<ten_mien>/api/v1/storefront/payments/vnpay/ipn
```

Giữ `BOOKSTORE_API_WORKERS=1`. Từ thư mục gốc chạy `.\start-with-caddy.ps1`. Mở Shop tại `https://<ten_mien>/`, Admin tại `https://<ten_mien>/admin/` và kiểm tra lại hai đường dẫn sức khỏe trên cùng tên miền. Caddy phục vụ trực tiếp hai bản build trong cùng thư mục phiên bản. Dùng -ReleaseId với mã thư mục cũ để quay lui sau khi dừng hai tiến trình. start.ps1 dành cho chạy cục bộ.

Xem [triển khai HTTPS](docs/WEB_PUBLIC_DEPLOYMENT.md) và [nghiệm thu VNPAY Sandbox](docs/VNPAY_SANDBOX_SETUP.md).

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
- [database/seeds/README.md](database/seeds/README.md) – Nạp danh mục sản phẩm và dữ liệu thử nghiệm tùy chọn.
