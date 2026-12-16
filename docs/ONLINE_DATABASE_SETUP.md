# Cấu hình SQL Login dịch vụ cho BookHub Online

Tài liệu này hướng dẫn tạo và kiểm tra tài khoản SQL Server riêng mà Shop dùng để truy cập database. Không dùng tài khoản `admin` hoặc SQL Login của nhân viên cho kết nối storefront.

## 1. Khởi tạo database mới

Mở SQL Server Management Studio bằng tài khoản DBA/sysadmin và làm theo đúng thứ tự:

1. Sao lưu/đảm bảo đang cài lên SQL Server thử nghiệm hoặc instance mới.
2. Mở `database/script.sql` trong SSMS, thay `NULL` ở `@AdminPassword` và `@ServicePassword` bằng hai mật khẩu mạnh, khác nhau theo cú pháp chuỗi `N'…'`. Nếu mật khẩu có dấu nháy đơn, hãy viết hai dấu nháy đơn liên tiếp. Hai biến lần lượt dành cho `admin` và `bookhub_online_api`. Chỉ điền cho login cần tạo mới. Không lưu mật khẩu vào Git.
3. Chạy toàn bộ `database/script.sql`. Script tạo database `CSDLQLNHASACH`, schema gốc, role và SQL Login/User dịch vụ. Script chủ ý dừng nếu database `CSDLQLNHASACH` đã tồn tại; không dùng nó để nâng cấp database đang vận hành.
4. Chọn database `CSDLQLNHASACH` rồi chạy toàn bộ `database/sql_objects.sql` để cài view, stored procedure, trigger và quyền SQL.

### Cập nhật từ bản BookHub Online đã có dữ liệu

Sao lưu và khôi phục sang một máy chủ thử nghiệm trước. Cả hai script đều dùng tên database cố định `CSDLQLNHASACH`. Kiểm tra tên máy chủ trong SSMS để tránh thao tác nhầm trên hệ thống thật.

1. Đối chiếu các bảng với `database/script.sql`, đặc biệt là `THUOC_DMS` và bốn cột `SAN_PHAM.MO_TA_NGAN`, `MO_TA_CHI_TIET`, `HIEN_THI_ONLINE`, `NGAY_CAP_NHAT_WEB`. Nếu còn thiếu, cần chuyển đổi schema riêng trước khi áp dụng. Không chạy lại script cài mới trên dữ liệu cũ.
2. Tạm dừng backend khi chuyển phiên bản. Chạy `database/sql_objects.sql` rồi triển khai backend cùng phiên bản. Script này không thêm hoặc xóa cột. Backend mới đọc thêm các trường từ `vw_ThongTinSanPham` và truyền nội dung web vào `sp_LuuSanPham`.
3. Thử tạo và sửa sách, sản phẩm khác, chọn tác giả, thể loại và danh mục. Kiểm tra khi ẩn sản phẩm, khi bật lại và khi chỉ cập nhật thông tin tại quầy. Thử thêm vào giỏ, đặt hàng và kiểm tra số lượng khả dụng.
4. Kiểm tra quyền của quản lý và nhân viên kho. Nội dung web và danh mục sách được ghi qua thủ tục. Các tích hợp cũ ghi trực tiếp các trường này cần chuyển sang thủ tục tương ứng. Quyền cập nhật `SLTON` khi xuất kho và quyền quản lý ảnh vẫn được giữ.

Khi cần quay lại bản trước, khôi phục cả database và backend tương ứng. Chạy lại riêng file thủ tục cũ có thể không khôi phục đầy đủ quyền cũ.

### Phân biệt dữ liệu lịch sử và dữ liệu hiện tại

- Giá, VAT, tên hàng và địa chỉ lúc đặt phải giữ được giá trị cũ sau khi chỉnh sửa sản phẩm hay sổ địa chỉ. Tổng tiền đơn online được tính từ chi tiết qua `vw_TongTienDonHangOnline`.
- `SAN_PHAM.SLTON` là tồn thực tế. `GIU_HANG_DON_HANG` ghi riêng số lượng giữ, thời hạn và trạng thái để tính số lượng còn có thể bán.
- `UX_KHACH_HANG_ACCOUNT_EMAIL` chỉ bảo đảm email duy nhất cho hồ sơ có tài khoản. `IX_KHACH_HANG_EMAIL` còn bao gồm cả hồ sơ khách mua không đăng ký. Trước khi cân nhắc bỏ chỉ mục này hoặc `IX_KHACH_HANG_SDT`, cần kiểm tra truy vấn báo cáo bên ngoài và tần suất sử dụng trên SQL Server đang chạy.

## 2. Cấu hình file .env

Mở file `.env` tại thư mục gốc repository. Điền thông tin SQL Login dịch vụ trùng với mật khẩu đặt trong `database/script.sql`:

```dotenv
BOOKSTORE_SQL_SERVER=localhost
BOOKSTORE_SQL_DATABASE=CSDLQLNHASACH
BOOKSTORE_SQL_DRIVER=ODBC Driver 18 for SQL Server
BOOKSTORE_SQL_ENCRYPT=yes
BOOKSTORE_TRUST_SERVER_CERTIFICATE=yes

BOOKSTORE_ONLINE_SQL_USER=bookhub_online_api
BOOKSTORE_ONLINE_SQL_PASSWORD="MAT_KHAU_DICH_VU_DA_DAT"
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

SELECT
    USER_NAME() AS current_user,
    IS_ROLEMEMBER(N'rl_OnlineStoreApi') AS is_online_store_api,
    IS_ROLEMEMBER(N'db_owner') AS is_db_owner;
```

Tài khoản dịch vụ phải là thành viên của `rl_OnlineStoreApi` và **không** được thuộc `db_owner`, `rl_QuanLy`, `rl_ThuNgan`, `rl_NhanVienKho` hoặc `rl_KeToan`. Script `database/sql_objects.sql` cấp quyền theo allow-list: đọc dữ liệu công khai/giỏ hàng, thao tác checkout, session và payment metadata; không cho đọc giá nhập hoặc tự ý sửa tồn kho.

Không cấp thêm quyền rộng như `db_datareader`, `db_datawriter` hay `db_owner` cho tài khoản này. Nếu kiểm tra role trả về sai, dừng triển khai và sửa role membership trước khi mở Shop.

## 4. Khởi động và kiểm tra readiness

1. Nếu đây là máy Windows mới, mở PowerShell tại thư mục gốc và chạy `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force` một lần để lưu chính sách cho tài khoản Windows hiện tại. Thiết lập vẫn có hiệu lực sau khi đóng cửa sổ hoặc khởi động lại máy. Sau đó chạy `.\start.ps1`.
2. Truy cập `https://<ten-mien-cua-ban>/api/v1/health/ready` qua Caddy. Kết quả mong đợi là HTTP 200 và các trường session store có giá trị `sqlserver`.
3. Nếu nhận HTTP 503, kiểm tra SQL Server, database, ODBC Driver 18, hai biến `BOOKSTORE_ONLINE_SQL_USER/PASSWORD`, role `rl_OnlineStoreApi`, các bảng session/rate-limit và khóa Fernet.
4. Kiểm tra Shop tải catalog, thêm giỏ, checkout COD thử nghiệm, tra cứu đơn và đăng xuất. Chỉ bật thanh toán thật sau khi cấu hình VNPay merchant/IPN và thực hiện checklist nghiệm thu.

Caddy chỉ mở cổng 80/443. Không forward các cổng SQL Server 1433, FastAPI 8000, Admin static server 12345 hoặc Vite 5173 ra Internet.

## 5. Cài đặt cơ sở dữ liệu trên máy mới

Cơ sở dữ liệu của nhánh này được thiết kế theo hướng **cài đặt mới hoàn toàn**. Không có quy trình nâng cấp hoặc giữ tương thích với schema cũ.

1. Đảm bảo máy đã cài SQL Server phiên bản được dự án hỗ trợ và SQL Server Management Studio hoặc công cụ chạy script tương đương.
2. Chạy `database/script.sql` bằng tài khoản có quyền tạo database, login, user và role. Script tạo database, bảng, khóa ngoại, chỉ mục, dữ liệu danh mục hành chính và quyền cơ sở.
3. Chạy `database/sql_objects.sql` trong cùng database. Script cài view, stored procedure, trigger và quyền thực thi.
4. Cấu hình `.env` theo mẫu của dự án, khởi động bằng `start.ps1` và kiểm tra `/api/v1/health/ready`.

**Không chạy hai script này trên database cũ cần giữ dữ liệu.** Khi cần áp dụng schema này, hãy tạo database mới từ hai script nói trên. Không còn `address_administrative_upgrade.sql` hoặc migration tương thích dữ liệu cũ.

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

Có thể xác nhận bằng tài khoản DBA:

```sql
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
GO
```

Hai giá trị cần trả về là `1`.
