# Cấu hình SQL Login dịch vụ cho BookHub Online

Tài liệu này hướng dẫn tạo và kiểm tra tài khoản SQL Server riêng mà Shop dùng để truy cập database. Không dùng tài khoản `admin` hoặc SQL Login của nhân viên cho kết nối storefront.

## 1. Khởi tạo database mới

Mở SQL Server Management Studio bằng tài khoản DBA/sysadmin và làm theo đúng thứ tự:

1. Sao lưu/đảm bảo đang cài lên SQL Server thử nghiệm hoặc instance mới.
2. Mở `database/script.sql` trong SSMS, thay `NULL` ở `@AdminPassword` và `@ServicePassword` bằng hai mật khẩu mạnh, khác nhau theo cú pháp chuỗi `N'…'`. Nếu mật khẩu có dấu nháy đơn, hãy viết hai dấu nháy đơn liên tiếp. Hai biến lần lượt dành cho `admin` và `bookhub_online_api`. Chỉ điền cho login cần tạo mới. Không lưu mật khẩu vào Git.
3. Chạy toàn bộ `database/script.sql`. Script tạo database `CSDLQLNHASACH`, schema gốc, role và SQL Login/User dịch vụ. Script chủ ý dừng nếu database `CSDLQLNHASACH` đã tồn tại; không dùng nó để nâng cấp database đang vận hành.
4. Chọn database `CSDLQLNHASACH` rồi chạy toàn bộ `database/sql_objects.sql` để cài view, stored procedure, trigger và quyền SQL.
5. Trên cùng database, chạy [upgrade_ghn.sql](../database/upgrade_ghn.sql) và [cấu hình GHN](GHN_SETUP.md) để nhận đơn online.

### Cập nhật từ bản BookHub Online đã có dữ liệu

Sao lưu và khôi phục sang một máy chủ thử nghiệm trước. Cả hai script đều dùng tên database cố định `CSDLQLNHASACH`. Kiểm tra tên máy chủ trong SSMS để tránh thao tác nhầm trên hệ thống thật.

1. Đối chiếu các bảng với `database/script.sql`, đặc biệt là `THUOC_DMS` và bốn cột `SAN_PHAM.MO_TA_NGAN`, `MO_TA_CHI_TIET`, `HIEN_THI_ONLINE`, `NGAY_CAP_NHAT_WEB`. Nếu còn thiếu, cần chuyển đổi schema riêng trước khi áp dụng. Không chạy lại script cài mới trên dữ liệu cũ.
2. Tạm dừng API và tác vụ nền. Chạy `database/upgrade_online_fulfillment.sql` trên bản sao trước rồi chạy `database/sql_objects.sql`. Kiểm tra danh sách đơn thiếu giữ hàng do script trả về. Triển khai backend và hai giao diện cùng phiên bản sau khi kiểm thử. Backend mới đọc thêm các trường từ `vw_ThongTinSanPham` và truyền nội dung web vào `sp_LuuSanPham`.
3. Chạy [upgrade_ghn.sql](../database/upgrade_ghn.sql) sau khi cài thủ tục. Nếu đã cài GHN và chỉ cần cập nhật tuyến Huế, sao lưu rồi chạy riêng script này để thêm cột `GHN_DON_HANG.TEN_HUYEN`. Cấu hình GHN trước khi đặt thử. Thử tạo và sửa sách, sản phẩm khác, chọn tác giả, thể loại và danh mục. Kiểm tra khi ẩn sản phẩm, khi bật lại và khi chỉ cập nhật thông tin tại quầy. Thử thêm vào giỏ, đặt hàng và kiểm tra số lượng khả dụng.
4. Kiểm tra quyền của quản lý và nhân viên kho. Nội dung web và danh mục sách được ghi qua thủ tục. Các tích hợp cũ ghi trực tiếp các trường này cần chuyển sang thủ tục tương ứng. Quyền cập nhật `SLTON` khi xuất kho và quyền quản lý ảnh vẫn được giữ.

Khi cần quay lại bản trước, khôi phục cả database và backend tương ứng. Chạy lại riêng file thủ tục cũ có thể không khôi phục đầy đủ quyền cũ.

### Phân biệt dữ liệu lịch sử và dữ liệu hiện tại

- Giá, VAT, tên hàng và địa chỉ lúc đặt phải giữ được giá trị cũ sau khi chỉnh sửa sản phẩm hay sổ địa chỉ. Tổng tiền đơn online được tính từ chi tiết qua `vw_TongTienDonHangOnline`.
- `SAN_PHAM.SLTON` là tồn thực tế. `GIU_HANG_DON_HANG` ghi riêng số lượng giữ, thời hạn và trạng thái để tính số lượng còn có thể bán.
- `UX_KHACH_HANG_ACCOUNT_EMAIL` chỉ bảo đảm email duy nhất cho hồ sơ có tài khoản. `IX_KHACH_HANG_EMAIL` còn bao gồm cả hồ sơ khách mua không đăng ký. Trước khi cân nhắc bỏ chỉ mục này hoặc `IX_KHACH_HANG_SDT`, cần kiểm tra truy vấn báo cáo bên ngoài và tần suất sử dụng trên SQL Server đang chạy.

## 2. Cấu hình file .env

Trong file `.env` riêng ở thư mục gốc, nhập mật khẩu của tài khoản dịch vụ vào biến `BOOKSTORE_ONLINE_SQL_PASSWORD`. Mẫu bên dưới để trống giá trị này. Không lưu mật khẩu trong Git.

```dotenv
BOOKSTORE_SQL_SERVER=localhost
BOOKSTORE_SQL_DATABASE=CSDLQLNHASACH
BOOKSTORE_SQL_DRIVER=ODBC Driver 18 for SQL Server
BOOKSTORE_SQL_ENCRYPT=yes
BOOKSTORE_TRUST_SERVER_CERTIFICATE=yes

BOOKSTORE_ONLINE_SQL_USER=bookhub_online_api
BOOKSTORE_ONLINE_SQL_PASSWORD=
```

`BOOKSTORE_TRUST_SERVER_CERTIFICATE=yes` phù hợp cho môi trường thử nghiệm hoặc SQL Server dùng chứng chỉ tự ký. Khi triển khai production, nên cấu hình chứng chỉ SQL Server tin cậy và chuyển sang `no`.

`start.ps1` tự tạo `BOOKSTORE_SESSION_ENCRYPTION_KEY` nếu chưa có. Giữ nguyên khóa này qua các lần khởi động và backup an toàn file `.env`; nếu mất/đổi khóa, session nhân viên đã lưu mã hóa sẽ không đọc lại được. Không commit file `.env`.

## 3. Kiểm tra role và quyền

Chạy bằng tài khoản DBA trong database `CSDLQLNHASACH`:

```sql
SELECT
    dp.name AS database_user,
    rp.name AS database_role
FROM sys.database_role_members drm
JOIN sys.database_principals rp
    ON rp.principal_id = drm.role_principal_id
JOIN sys.database_principals dp
    ON dp.principal_id = drm.member_principal_id
WHERE dp.name = N'bookhub_online_api';

EXECUTE AS USER = N'bookhub_online_api';
SELECT
    USER_NAME() AS current_user,
    IS_ROLEMEMBER(N'rl_OnlineStoreApi') AS is_online_store_api,
    IS_ROLEMEMBER(N'db_owner') AS is_db_owner;
REVERT;
```

Tài khoản dịch vụ phải là thành viên của `rl_OnlineStoreApi` và **không** được thuộc `db_owner`, `rl_QuanLy`, `rl_ThuNgan`, `rl_NhanVienKho` hoặc `rl_KeToan`. Script `database/sql_objects.sql` cấp quyền theo allow-list: đọc dữ liệu công khai/giỏ hàng, thao tác checkout, session và payment metadata; không cho đọc giá nhập hoặc tự ý sửa tồn kho.

Không cấp thêm quyền rộng như `db_datareader`, `db_datawriter` hay `db_owner` cho tài khoản này. Nếu kiểm tra role trả về sai, dừng triển khai và sửa role membership trước khi mở Shop.

## 4. Khởi động và kiểm tra readiness

1. Nếu đây là máy Windows mới, mở PowerShell tại thư mục gốc và chạy `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force` một lần để lưu chính sách cho tài khoản Windows hiện tại. Thiết lập vẫn có hiệu lực sau khi đóng cửa sổ hoặc khởi động lại máy. Sau đó chạy `.\start.ps1`.
2. Truy cập `https://<ten-mien-cua-ban>/api/v1/health/ready` qua Caddy. Kết quả mong đợi là HTTP 200 và các trường session store có giá trị `sqlserver`.
3. Nếu nhận HTTP 503, kiểm tra SQL Server, database, ODBC Driver 18, hai biến `BOOKSTORE_ONLINE_SQL_USER/PASSWORD`, role `rl_OnlineStoreApi`, các bảng session/rate-limit và khóa Fernet.
4. Kiểm tra Shop tải catalog, thêm giỏ, checkout COD thử nghiệm, tra cứu đơn và đăng xuất. Chỉ bật thanh toán thật sau khi cấu hình VNPay merchant/IPN và thực hiện checklist nghiệm thu.

Caddy chỉ mở cổng 80/443. Không forward các cổng SQL Server 1433, FastAPI 8000, Admin static server 12345 hoặc Vite 5173 ra Internet.

## 5. Phạm vi nâng cấp

Dùng `database/script.sql` duy nhất khi tạo cơ sở dữ liệu mới theo mục 1. Với BookHub Online đã có đủ bảng và cột của bản `28d90c4`, làm theo phần **Cập nhật từ bản BookHub Online đã có dữ liệu**. Script nâng cấp giữ hàng không chuyển đổi cấu trúc Desktop, địa chỉ cũ hoặc quan hệ danh mục sách cũ.

Kết quả cuối của `database/upgrade_online_fulfillment.sql` liệt kê các đơn đang xử lý cần đối soát. Kiểm tra đơn thiếu chi tiết, thiếu dòng giữ hàng, sai số lượng, đã hết hạn hoặc có sản phẩm mà tổng giữ vượt tồn thực tế. Khi nhiều đơn giữ cùng một mặt hàng bị thiếu, danh sách sẽ bao gồm tất cả đơn liên quan. Đối chiếu hàng thực tế và chứng từ trước khi quyết định bổ sung hàng hoặc hủy và hoàn tiền. Script không tự chọn đơn ưu tiên.

Có thể chạy lại trên bản thử nghiệm. Đơn đã duyệt giao lại vẫn ở trạng thái đang giao trong khi chờ lập vận đơn mới. Kiểm thử SQL Server tạo riêng database thử nghiệm cho cấu trúc cũ và chạy lại cả hai script để kiểm tra điều này.

Trước khi triển khai phiên bản bỏ cột `SLUG` trên database đã chạy từ phiên bản cũ, hãy backup dữ liệu và chạy `database/remove_product_slug.sql` bằng DBA. File thu hồi quyền cột cũ, xóa chỉ mục `UX_SAN_PHAM_SLUG`, rồi xóa cột; cần chạy trước khi deploy backend mới. Không chạy file này nếu vẫn triển khai mã nguồn cũ đang phụ thuộc `SLUG`.

Trong mô hình dữ liệu mới:
- Sách liên kết với nhiều danh mục qua `THUOC_DMS`; không còn cột danh mục đơn `SACH.MADMS`.
- Sổ địa chỉ khách hàng chỉ lưu mã xã và địa chỉ chi tiết. Tỉnh, tên xã và mã bưu chính được tra từ danh mục hành chính. Đơn hàng giữ địa chỉ giao hàng dạng snapshot để không bị thay đổi khi danh mục hành chính được cập nhật.
- Tổng tiền phiếu nhập được tính từ chi tiết phiếu nhập qua `vw_DanhSachPhieuNhap`; tổng tiền đơn online được tính từ chi tiết đơn qua `vw_TongTienDonHangOnline`. Không lưu lại các tổng này trên bảng header.
- URL sản phẩm được tự sinh từ tên đã bỏ dấu và mã sản phẩm, ví dụ `/products/bo-but-mau-sp002`. Không lưu slug/URL trong bảng `SAN_PHAM`; mã sản phẩm ở cuối URL giúp phân biệt sản phẩm trùng tên.
- Sau khi đổi mật khẩu SQL Login dịch vụ, cập nhật `.env` tương ứng rồi khởi động lại backend.
- Không ghi mật khẩu vào log, ticket hoặc commit. Không dùng tài khoản dịch vụ này để đăng nhập giao diện Admin.

## 6. Khắc phục lỗi Shop không có quyền đọc danh mục sách

Nếu backend báo `The SELECT permission was denied on the object 'DANH_MUC_SACH'` khi gọi `/api/v1/storefront/products`, cấp đúng quyền đọc hai cột khóa và tên danh mục cho role Shop. Chạy bằng tài khoản DBA trong đúng database đang cấu hình ở `BOOKSTORE_SQL_DATABASE`:

```sql
GRANT SELECT (MADMS, TENDMS)
    ON dbo.DANH_MUC_SACH TO rl_OnlineStoreApi;
GO
```

Quyền này đủ cho truy vấn danh sách/chi tiết sản phẩm và không mở quyền đọc các cột khác của bảng danh mục. Không cấp `db_datareader` hoặc `db_owner`. Bản cài mới cấp quyền cần thiết trong hai script cài đặt. Thay đổi quyền có hiệu lực ngay, không cần khởi động lại backend.

Có thể dùng tài khoản DBA để kiểm tra quyền trong ngữ cảnh của tài khoản dịch vụ mặc định. Nếu dùng tên khác, thay tên người dùng bên dưới.

```sql
EXECUTE AS USER = N'bookhub_online_api';
SELECT
    HAS_PERMS_BY_NAME(
        N'dbo.DANH_MUC_SACH',
        N'OBJECT',
        N'SELECT',
        N'MADMS',
        N'COLUMN'
    ) AS CanReadCategoryCode,
    HAS_PERMS_BY_NAME(
        N'dbo.DANH_MUC_SACH',
        N'OBJECT',
        N'SELECT',
        N'TENDMS',
        N'COLUMN'
    ) AS CanReadCategoryName;
REVERT;
GO
```

Hai giá trị cần trả về là `1`.

## Tồn kho, hàng hoàn và đối soát VNPay

- Cài mới dùng `script.sql` rồi `sql_objects.sql`. Khi nâng cấp từ bản trước, sao lưu và thử khôi phục trước khi dùng `upgrade_online_fulfillment.sql` rồi `sql_objects.sql`. Giữ API và tác vụ nền ở trạng thái dừng cho đến khi hoàn tất cả hai bước. Nếu nâng cấp thất bại, khôi phục bản sao lưu và phiên bản ứng dụng tương ứng.
- `vw_SoLuongGiuOnline` dùng chung cho quầy và Shop. Đơn VNPay chờ tối đa 15 phút, đơn COD chưa xác nhận chờ 48 giờ. Sau khi trả tiền hoặc xác nhận COD, `HAN_GIU = NULL` giữ hàng đến khi xuất hoặc hủy. Các đơn cũ đã mất giữ hàng cần quản lý đối soát, hủy và xử lý hoàn tiền nếu đã thu. Không khôi phục giữ hàng đã hết hạn tự động.
- Vận đơn hoàn về chuyển đơn sang chờ kiểm nhận. Quản lý chọn giao lại để lập vận đơn mới cho hàng đã xuất, hoặc nhập lại toàn bộ sau khi kiểm đủ và xác nhận hàng còn bán được. Với hàng thiếu hoặc hỏng, giữ đơn chờ kiểm nhận để đối soát thủ công.
- Giá vốn xuất được chụp lúc giao hàng. Với dòng đã xuất trước nâng cấp và không có giá vốn, báo cáo và nhập lại dùng giá nhập hiện tại để ước tính. Thời điểm xuất và nhập lại lưu UTC, báo cáo chuyển sang giờ Việt Nam.
- Đơn đã thu bị hủy hoặc được VNPay báo thu tiền muộn chuyển sang chờ hoàn tiền. Quản lý thực hiện hoàn tiền bên ngoài BookHub và kiểm tra chứng từ trước khi nhập mã xác nhận. Nút xác nhận chỉ ghi nhận kết quả, không gọi lệnh chuyển tiền. Với đơn hủy trước nâng cấp, đối chiếu sao kê VNPay vì callback thành công có thể đã bị bỏ qua.
- Lịch sử trạng thái đơn trên Shop chỉ hiển thị các lần chuyển trạng thái. Tên đăng nhập nhân viên, ghi chú xử lý và mã chứng từ hoàn tiền được giữ trong trang quản trị. Tránh ghi thông tin nội bộ trong mô tả hành trình vận chuyển vì khách có thể xem mục này.
