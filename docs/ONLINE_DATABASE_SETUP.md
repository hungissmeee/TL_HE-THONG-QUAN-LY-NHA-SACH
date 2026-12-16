# Cấu hình SQL Login dịch vụ cho BookHub Online

Tài liệu này hướng dẫn tạo và kiểm tra tài khoản SQL Server riêng mà Shop dùng để truy cập database. Không dùng tài khoản `admin` hoặc SQL Login của nhân viên cho kết nối storefront.

## 1. Khởi tạo database mới

Mở SQL Server Management Studio bằng tài khoản DBA/sysadmin và làm theo đúng thứ tự:

1. Sao lưu/đảm bảo đang cài lên SQL Server thử nghiệm hoặc instance mới.
2. Mở `database/script.sql`. Thay cả hai mật khẩu mẫu:
   - `ChangeMe_SQL_2026!` cho SQL Login `admin`.
   - `ChangeMe_Service_2026!` cho SQL Login `bookhub_online_api`.
   Dùng hai mật khẩu mạnh, khác nhau. Không lưu mật khẩu thật vào Git.
3. Chạy toàn bộ `database/script.sql`. Script tạo database `CSDLQLNHASACH`, schema gốc, role và SQL Login/User dịch vụ. Script chủ ý dừng nếu database `CSDLQLNHASACH` đã tồn tại; không dùng nó để nâng cấp database đang vận hành.
4. Chọn database `CSDLQLNHASACH` rồi chạy toàn bộ `database/sql_objects.sql`. Script cài VIEW, stored procedure, trigger, quyền SQL và các thay đổi schema tương thích cho bản hiện tại.

Với database đã có dữ liệu, hãy backup trước và thử `database/sql_objects.sql` trên bản restore/staging. Không chạy `database/script.sql` lên database cũ; không bỏ qua lỗi dữ liệu không nhất quán do bước chuẩn hóa tổng tiền.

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

## 5. Lưu ý nâng cấp và vận hành

- **Database mới:** chạy `database/script.sql` trước, sau đó chạy `database/sql_objects.sql`.
- **Database đang sử dụng:** sao lưu database và thử trên bản restore/staging. Chạy `database/address_administrative_upgrade.sql` trước để tạo/nạp danh mục tỉnh-xã và bổ sung mã hành chính, khóa ngoại. Sau đó chạy `database/sql_objects.sql` để cập nhật view và quyền. Không chạy `database/script.sql` trên database cũ vì đây là script khởi tạo mới và chủ ý từ chối khi database đã tồn tại.
- Script nâng cấp giữ nguyên `TINH_THANH`, `QUAN_HUYEN`, `PHUONG_XA` và `DIACHI_CHI_TIET` đã lưu. Địa chỉ cũ được giữ mã hành chính `NULL`, Shop hiển thị cảnh báo và yêu cầu khách tự chọn lại tỉnh/phường-xã mới; không tự suy đoán ánh xạ khi ranh giới cũ có thể đã chia/tách. Ảnh chụp địa chỉ trên đơn hàng cũ không bị sửa.
- Chạy script nâng cấp lặp lại được; sau khi chạy, kiểm tra `dbo.DON_VI_HANH_CHINH_TINH` có 34 tỉnh/thành và `dbo.DON_VI_HANH_CHINH_XA` có 3.321 phường/xã/đặc khu. Cuối cùng gọi `GET /api/v1/storefront/address-catalog` bằng tài khoản Shop để xác nhận API đọc được danh mục.
- Migration chuẩn hóa kiểm tra dữ liệu tổng tiền trước khi bỏ các cột lặp. Nếu có đơn hàng hoặc dòng chi tiết không khớp công thức, script dừng và rollback; phải đối chiếu dữ liệu trước, không ép bỏ cột.
- Sau khi đổi mật khẩu SQL Login dịch vụ, cập nhật `.env` tương ứng rồi khởi động lại backend.
- Không ghi mật khẩu vào log, ticket hoặc commit. Không dùng tài khoản dịch vụ này để đăng nhập giao diện Admin.

## 6. Khắc phục lỗi Shop không có quyền đọc danh mục sách

Nếu backend báo `The SELECT permission was denied on the object 'DANH_MUC_SACH'` khi gọi `/api/v1/storefront/products`, cấp đúng quyền đọc hai cột khóa và tên danh mục cho role Shop. Chạy bằng tài khoản DBA trong đúng database đang cấu hình ở `BOOKSTORE_SQL_DATABASE`:

```sql
GRANT SELECT (MADMS, TENDMS)
    ON dbo.DANH_MUC_SACH TO rl_OnlineStoreApi;
GO
```

Quyền này đủ cho truy vấn danh sách/chi tiết sản phẩm và không mở quyền đọc các cột khác của bảng danh mục. Không cấp `db_datareader` hoặc `db_owner`. Bản cài mới đã có quyền này trong `database/script.sql`; bản nâng cấp hiện hữu được cập nhật bằng `database/sql_objects.sql`. Thay đổi quyền có hiệu lực ngay, không cần khởi động lại backend.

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
