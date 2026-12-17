# Cài mới cơ sở dữ liệu BookHub

Dùng SQL Server 2017 trở lên và hai tệp SQL cùng phiên bản với ứng dụng. Chạy từng tệp trong SQL Server Management Studio theo thứ tự dưới đây. Đọc phần hướng dẫn ở đầu mỗi tệp trước khi chạy.

| Bước | Tệp | Kết quả |
| --- | --- | --- |
| 1 | [script.sql](../database/script.sql) | Tạo cơ sở dữ liệu, bảng, ràng buộc và chỉ mục |
| 2 | [sql_objects.sql](../database/sql_objects.sql) | Tạo các view, hàm, thủ tục và trigger trên cấu trúc vừa cài |

Chỉ chạy bước 2 sau khi bước 1 hoàn tất. Nếu cơ sở dữ liệu đã tồn tại, bước 1 sẽ dừng để tránh ghi đè. Hãy giữ nguyên dữ liệu hiện tại, sao lưu và dùng môi trường trống để thử bản mới. Các khối nâng cấp bên dưới chỉ áp dụng cho đúng phiên bản được ghi ở từng mục.

## Cập nhật chức năng hủy đơn

Áp dụng cho CSDL BookHub đã có GHN hai cấp, đã chạy phiên bản trước với `sp_DongBoGHN`. Bản cài mới đã có đầy đủ các đối tượng này.

1. Dừng backend, sao lưu dữ liệu và chọn đúng CSDL `CSDLQLNHASACH` trong SSMS.
2. Nếu chưa có bảng `dbo.YEU_CAU_HUY_DON`, mở [script.sql](../database/script.sql), tìm và **chỉ bôi đen khối từ `CREATE TABLE dbo.YEU_CAU_HUY_DON (` đến dòng `GO` kế tiếp** rồi chạy vùng chọn. Không chạy toàn bộ tệp cài mới trên CSDL đang sử dụng.
3. Tiếp tục với [cập nhật P1.1](#cập-nhật-p11) bên dưới trước khi chạy `sql_objects.sql`.

Mỗi đơn chỉ có một yêu cầu hủy của nhà sách. Bảng `YEU_CAU_HUY_DON` lưu mã đơn, người yêu cầu, thời điểm và lý do. Shop chỉ đọc lý do của đơn đã hủy qua `vw_LyDoHuyDon`. Ghi chú lịch sử cũ và biên bản đối soát được giữ riêng.

## Cập nhật P1.1

Nếu đã cài mới bằng hai tệp SQL của P1.1, bỏ qua mục này. Với CSDL đang dùng đã có GHN hai cấp và bảng `dbo.YEU_CAU_HUY_DON`, dừng backend, sao lưu CSDL và mở một cửa sổ truy vấn mới trong SSMS. **Không chạy lại toàn bộ `script.sql`.**

1. Chạy khối dưới đây bằng tài khoản quản trị CSDL. Có thể chạy lại nếu một trong hai cột đã tồn tại.

```sql
USE CSDLQLNHASACH;
GO
IF DB_NAME() <> N'CSDLQLNHASACH' OR OBJECT_ID(N'dbo.GHN_VAN_DON', N'U') IS NULL
    THROW 53520, N'Kiểm tra lại CSDL và bảng GHN_VAN_DON.', 1;
IF COL_LENGTH(N'dbo.GHN_VAN_DON', N'DONG_BO_LAN_CUOI') IS NULL
    ALTER TABLE dbo.GHN_VAN_DON ADD DONG_BO_LAN_CUOI DATETIME2(3) NULL;
IF COL_LENGTH(N'dbo.GHN_VAN_DON', N'TU_CHOI_HUY_LAN_CUOI') IS NULL
    ALTER TABLE dbo.GHN_VAN_DON ADD TU_CHOI_HUY_LAN_CUOI DATETIME2(3) NULL;
GO
```

2. Tiếp tục với [cập nhật P1.2](#cập-nhật-p12) trước khi chạy `sql_objects.sql`.

Hai cột lưu giờ UTC. Vận đơn cũ có thể trống cả hai mốc. Không chép `CAP_NHAT_GHN` sang `DONG_BO_LAN_CUOI` vì thời điểm GHN cập nhật vận đơn có thể sớm hơn lần BookHub đồng bộ thành công.

## Cập nhật P1.2

Bỏ qua mục này nếu đã cài mới bằng hai tệp hiện tại. Với CSDL đang dùng P1.1 hoặc P1.2 có bảng đóng gói riêng, dừng backend và sao lưu CSDL. **Không chạy lại toàn bộ `script.sql`.**

1. Mở cửa sổ mới trong SSMS và chạy khối sau bằng tài khoản quản trị. Lần đầu thêm cột, khối này lấy số đo đã có theo mã sản phẩm. Bảng cũ được giữ lại để đối chiếu. Chạy lại sau khi đã có đủ bốn cột sẽ giữ nguyên các thay đổi mới, kể cả ô đã xóa.

```sql
USE CSDLQLNHASACH;
GO
SET XACT_ABORT ON;
BEGIN TRY
    IF DB_NAME() <> N'CSDLQLNHASACH' OR OBJECT_ID(N'dbo.SAN_PHAM', N'U') IS NULL
        THROW 53521, N'Kiểm tra lại CSDL và bảng SAN_PHAM.', 1;
    BEGIN TRANSACTION;
    DECLARE @SoCot INT = (SELECT COUNT(*) FROM sys.columns
        WHERE object_id = OBJECT_ID(N'dbo.SAN_PHAM')
          AND name IN (N'KHOI_LUONG_G', N'DAI_MM', N'RONG_MM', N'CAO_MM'));

    IF COL_LENGTH(N'dbo.SAN_PHAM', N'KHOI_LUONG_G') IS NULL
        ALTER TABLE dbo.SAN_PHAM ADD KHOI_LUONG_G INT NULL CHECK (KHOI_LUONG_G BETWEEN 1 AND 19999);
    IF COL_LENGTH(N'dbo.SAN_PHAM', N'DAI_MM') IS NULL
        ALTER TABLE dbo.SAN_PHAM ADD DAI_MM INT NULL CHECK (DAI_MM BETWEEN 1 AND 2000);
    IF COL_LENGTH(N'dbo.SAN_PHAM', N'RONG_MM') IS NULL
        ALTER TABLE dbo.SAN_PHAM ADD RONG_MM INT NULL CHECK (RONG_MM BETWEEN 1 AND 2000);
    IF COL_LENGTH(N'dbo.SAN_PHAM', N'CAO_MM') IS NULL
        ALTER TABLE dbo.SAN_PHAM ADD CAO_MM INT NULL CHECK (CAO_MM BETWEEN 1 AND 2000);

    IF @SoCot < 4 AND OBJECT_ID(N'dbo.DONG_GOI_SAN_PHAM', N'U') IS NOT NULL
        EXEC sys.sp_executesql N'
            UPDATE S SET KHOI_LUONG_G = COALESCE(S.KHOI_LUONG_G, P.KHOI_LUONG_G),
                         DAI_MM = COALESCE(S.DAI_MM, P.DAI_MM),
                         RONG_MM = COALESCE(S.RONG_MM, P.RONG_MM),
                         CAO_MM = COALESCE(S.CAO_MM, P.CAO_MM)
            FROM dbo.SAN_PHAM S JOIN dbo.DONG_GOI_SAN_PHAM P ON P.MASP = S.MASP;';
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
```

2. Khi khối trên chạy thành công, tiếp tục với [cập nhật P1.3A](#cập-nhật-p13a) trước khi chạy toàn bộ tệp thủ tục. Sau khi khởi động lại, kiểm tra hai cột **Khối lượng (g)** và **Kích thước (mm)** trong **Sản phẩm**.

Shop tự lấy số đo từ `SAN_PHAM` khi tính cước. Thông số còn trống dùng [cấu hình mặc định](GHN_SETUP.md#thông-số-và-giới-hạn). Việc nâng cấp giữ nguyên đơn và phí đã chốt.

Nếu đã nạp danh mục mẫu SP001–SP500 trước khi có số đo, có thể [bổ sung các ô còn trống](../database/seeds/README.md#bổ-sung-số-đo-cho-danh-mục-đã-nạp) mà không nạp lại sản phẩm và giao dịch.

## Cập nhật P1.3A

Dừng backend, sao lưu CSDL, mở cửa sổ truy vấn mới trong SSMS bằng tài khoản quản trị và chọn `CSDLQLNHASACH`. **Không chạy toàn bộ `script.sql` trên CSDL đang dùng.**

### Chat toàn hệ thống

Kiểm tra cấu trúc bằng [scripts/audit_schema.sql](../scripts/audit_schema.sql) với tài khoản quản trị. Tệp này chỉ đọc. Đối chiếu với bảng sau và chọn **một** cách nâng cấp.

| CSDL hiện tại | Cách nâng cấp |
| --- | --- |
| P1.3A đã có hai bảng trả hàng, đang dùng chat theo đơn, chat theo khách hoặc còn cả hai bảng chat | Chạy toàn bộ [scripts/upgrade_p13a.sql](../scripts/upgrade_p13a.sql) trong cửa sổ mới đã chọn `CSDLQLNHASACH`. |
| P1.2 chưa có hai bảng trả hàng và chưa có chat | Chỉ chọn từ `-- BEGIN P1.3A` đến `-- END P1.3A` trong [database/script.sql](../database/script.sql). |
| Đã nâng cấp bản này, chỉ còn chat theo khách và chi tiết trả không còn mã đơn | Bỏ qua bước chuyển bảng. |

**Khi nâng cấp P1.3A**, chương trình đối chiếu từng tin theo mã tin, chủ đơn, người gửi, giờ gửi và nội dung. Nếu có cả hai bảng, chương trình kiểm tra thêm mã đơn và khóa gửi trước khi gỡ liên kết. Nếu thiếu chủ đơn, sai tin hoặc trùng mã phiếu giữa các đơn, giao dịch sẽ hoàn tác. Khi gặp lỗi, giữ nguyên bản sao lưu, dừng tại đó và kiểm tra dữ liệu. Không tự xóa bảng để bỏ qua lỗi.

Sau khi đối chiếu thành công, lịch sử nằm trong `TIN_NHAN_HO_TRO`. Bảng `TIN_NHAN_DON_ONLINE`, hai view và thủ tục chat theo đơn cùng cột `MADH_CU` được gỡ bỏ. Mã đơn trong nội dung khách tự gõ vẫn giữ nguyên. Nhãn đơn cũ và khóa gửi chỉ dùng trong phạm vi đơn không được chuyển sang hội thoại chung. Có thể tra cứu liên kết cũ trong bản sao lưu. Khóa gửi của chat toàn hệ thống vẫn còn hiệu lực. Mã phiếu, đơn gốc của phiếu và số lượng trả được giữ nguyên.

1. Chạy toàn bộ [database/sql_objects.sql](../database/sql_objects.sql) **trước khi khởi động lại**. Bước này cập nhật view, quyền, thủ tục và ba trigger bảo vệ liên kết giữa phiếu trả và đơn hàng.
2. Chạy lại [scripts/audit_schema.sql](../scripts/audit_schema.sql). Kiểm tra ba cờ cấu trúc cũ đều bằng 0 và `SO_TRIGGER_TRA_HANG_CAN_DU_3` bằng 3. Xem [kết quả rà soát BCNF](#rà-soát-3nf-và-bcnf) để đọc các bảng kết quả còn lại.
3. Giữ `BOOKSTORE_API_WORKERS=1` trong `.env` để Shop và Admin dùng chung tiến trình phát sự kiện. SSE đi qua `/api/` trên cùng tên miền. Caddy đã loại hai đường dẫn sự kiện khỏi bộ nén.
4. Chạy `.\start.ps1` từ thư mục dự án. Kiểm tra bằng hai phiên trình duyệt riêng. Đăng nhập Shop bằng tài khoản chưa có đơn, mở **Liên hệ nhân viên** ở trang chủ và gửi tin. Trong Admin, vào **Bán hàng → Tin nhắn khách hàng** hoặc bấm biểu tượng tin nhắn trên thanh đầu trang. Tìm khách theo tên hoặc mã, chọn hội thoại và trả lời. Kiểm tra số khách **Chờ trả lời** giảm sau khi gửi. Cả hai bên phải nhận tin mà không tải lại trang. Thử ngắt mạng Shop, gửi thêm tin từ Admin rồi kết nối lại.

### Trả hàng

`BOOKSTORE_RETURN_WINDOW_DAYS=7` trong `.env` đặt hạn lập phiếu kể từ lúc giao thành công. Thiếu biến thì mặc định 7 ngày. Giá trị 0 hoặc ngoài khoảng 1–365 tạm dừng lập phiếu mới. Nhân viên vẫn có thể trả lời chat và xử lý phiếu đã lập. Mã nhân viên lấy từ người dùng SQL đang thao tác. Tài khoản dịch vụ không có quyền lập hoặc duyệt phiếu. Xem [quy trình P1.3A](BOOKHUB_ONLINE_ROADMAP.md#p13a--tiếp-nhận-và-duyệt-yêu-cầu).

## Kiểm tra sau khi cài

1. Làm theo [hướng dẫn cấu hình ứng dụng](../README.md) và [hướng dẫn GHN](GHN_SETUP.md). Giữ thông tin xác thực ngoài mã nguồn.
2. Chạy `python -m backend.check_ghn` để kiểm tra cấu hình và cấu trúc SQL. Nếu thiếu đối tượng SQL, kiểm tra lỗi đầu tiên trong cửa sổ chạy script và đối chiếu phiên bản của hai tệp.
3. Nếu cần dữ liệu thử, làm theo [hướng dẫn nạp dữ liệu mẫu](../database/seeds/README.md). Có thể nạp riêng danh mục 500 sản phẩm. Tài khoản và giao dịch mô phỏng là phần tùy chọn. Dùng cả hai file mẫu cùng phiên bản với bộ cài. File 02 cũ có cấu trúc địa chỉ và giữ hàng khác.
4. Kiểm tra danh mục ở Admin và Shop. Trên môi trường thử nghiệm, thêm sản phẩm còn hàng vào giỏ và lấy phí GHN. Kiểm tra địa chỉ gồm tỉnh/thành, phường/xã và phần địa chỉ chi tiết.

## Quy ước dữ liệu

- BookHub dùng trực tiếp ID của danh mục hai cấp. Khóa của `TINH_THANH` là `(MOI_TRUONG, PROVINCE_ID)`. Khóa của `PHUONG_XA` là `(MOI_TRUONG, WARD_ID)`. Mỗi phường tham chiếu một tỉnh trong cùng môi trường.
- Sổ địa chỉ lưu `MOI_TRUONG` và `WARD_ID`. Đọc `vw_DiaChiKhachHang` để lấy đủ hai mã và hai tên. Thủ tục `sp_LuuDiaGioi` cập nhật địa giới khi khách lưu địa chỉ đã xác thực. Không cần nạp trước danh sách toàn quốc.
- Đơn hàng lưu `PB_PHUONG_ID` và địa chỉ chi tiết. Đọc `vw_DiaGioiDonHang` theo khóa này để lấy đúng môi trường, hai ID và hai tên lúc đặt. Sửa sổ địa chỉ hay đổi tên địa giới vẫn giữ nguyên đơn cũ. Đơn thử nghiệm không dùng được với kho production.
- Thời hạn `HAN_GIU` và thời điểm kiểm nhận `NGAY_NHAP_LAI` thuộc `DON_HANG_ONLINE`. Mỗi dòng đã xuất phải có thời điểm và giá vốn khi xuất. Báo cáo và nhập lại hàng hoàn dùng giá vốn này dù giá nhập hiện tại thay đổi. Số lượng lấy từ dòng đơn tương ứng.
- Giao dịch phân biệt mã đối tác theo `(PHUONG_THUC, MA_GIAO_DICH_NCC)` khi có mã. Với các phương thức hiện tại, tên cổng được suy ra từ phương thức. Phiên nhân viên chỉ lưu tên đăng nhập ở cột `USERNAME`.
- Sách có thể thuộc nhiều danh mục qua `THUOC_DMS`. Đường dẫn sản phẩm được tạo từ tên và mã sản phẩm.
- Dùng `vw_DanhSachPhieuNhap` và `vw_TongTienDonHangOnline` để đọc tổng tiền tính từ các dòng chi tiết.
- Quầy và Shop cùng tính lượng giữ hàng qua `vw_SoLuongGiuOnline`. Đơn VNPay chờ tối đa 15 phút và đơn COD chưa xác nhận chờ 48 giờ. Sau khi thanh toán hoặc xác nhận COD, hàng được giữ đến khi xuất hoặc hủy.
- Khi vận đơn hoàn về, quản lý hủy đơn và ghi lý do cho khách. Chỉ nhập lại kho khi đã kiểm đếm đủ hàng nguyên vẹn. Muốn gửi hàng tiếp phải tạo đơn mới. Hệ thống ghi nhận giá vốn lúc xuất và hiển thị thời gian báo cáo theo giờ Việt Nam.
- Với khoản đã thu cần hoàn, đối chiếu giao dịch và thực hiện hoàn tiền bên ngoài BookHub. Thao tác xác nhận trong BookHub chỉ ghi nhận kết quả. Khách có thể xem mô tả hành trình vận chuyển nên cần giữ ghi chú nội bộ ở trang quản trị.


## Rà soát 3NF và BCNF

Rà soát theo các khóa và quy tắc nghiệp vụ đang dùng trong BookHub. Với mỗi phụ thuộc hàm không tầm thường, BCNF yêu cầu vế quyết định là siêu khóa. 3NF còn cho phép từng thuộc tính ở vế phải thuộc một khóa ứng viên. Giá trị lặp ở dữ liệu mẫu chưa đủ để kết luận có phụ thuộc hàm. Một số biện pháp dưới đây xử lý tính nhất quán giữa các bảng, ngoài phạm vi của hai dạng chuẩn.

### Kết quả trên bản cài mới

Đã đối chiếu 48 bảng với khóa, chỉ mục, view, thủ tục và các truy vấn ứng dụng. Bản cài thử SQL Server 2022 có 48 khóa chính, 58 khóa ngoại đang bật và đã được kiểm tra, 7 chỉ mục duy nhất bổ sung trên toàn bảng và 13 chỉ mục duy nhất có điều kiện. Chỉ mục có điều kiện chỉ bảo đảm duy nhất cho tập dòng thỏa điều kiện. Cột `IDENTITY` tự cấp số, tự nó không bảo đảm duy nhất.

| Phụ thuộc đã xử lý | Lý do và thay đổi |
| --- | --- |
| `TIN_NHAN_HO_TRO` trước đây có `MADH_CU → MAKH` trên tập tin nhập từ đơn | Một đơn thuộc một khách nhưng có nhiều tin. Đây là phụ thuộc **có điều kiện** vì tin mới không có mã đơn. Bỏ `MADH_CU` và khóa chính ghép cũ. Khóa chính mới là `MATIN`. Chỉ mục theo `(MAKH, MATIN)` phục vụ đọc lịch sử. |
| `CHI_TIET_TRA_HANG_ONLINE` trước đây có `MAYC → MADH` nếu mỗi mã phiếu nhận diện một phiếu toàn hệ thống | Một phiếu có nhiều sản phẩm nên `MAYC` không phải siêu khóa của chi tiết. Lược đồ cũ chỉ buộc duy nhất cặp `(MADH, MAYC)`. Bản mới kiểm tra trùng trước khi đặt `MAYC` làm khóa chính của đầu phiếu và bỏ `MADH` khỏi chi tiết. Phép nối theo `MAYC` khôi phục đơn gốc. Khóa chi tiết là `(MAYC, MASP)`, xác định `SOLUONG`. |

**Điểm còn phụ thuộc nghiệp vụ**

- Với đơn của khách đăng nhập, mã phiên được xoay khi đăng nhập và một phiên có thể đặt nhiều đơn. Nếu quy ước mỗi mã phiên luôn thuộc duy nhất một khách, `SESSION_KEY → MAKH` là phụ thuộc có điều kiện trên các dòng có cả hai mã. Khi đó tập này chưa đạt BCNF. Đơn vãng lai có thể thiếu `MAKH` và việc nhận đơn khi đăng nhập xóa mã phiên cũ. Bản này giữ nguyên đường kiểm tra quyền xem đơn, thanh toán và gửi lại yêu cầu. Nếu tách, ưu tiên chỉ lưu phiên cho đơn vãng lai và kiểm tra yêu cầu gửi lại của chủ tài khoản bằng khóa chống trùng đã gắn phạm vi cùng mã khách. Không nối lịch sử đơn với một bảng phiên có thể hết hạn rồi bị dọn.
- Nếu mọi dòng giữ kho của một đơn bắt buộc luôn cùng trạng thái thì `MADH → TRANGTHAI` trong `GIU_HANG_DON_HANG` sẽ vi phạm BCNF. Hiện trạng thái được kiểm tra riêng theo dòng. Bộ kiểm thử có tình huống một dòng được giải phóng, dòng khác vẫn giữ, khiến cả đơn bị chặn xuất. Chuyển trạng thái lên đơn sẽ làm mất thông tin này.
- Tên sách, giá, VAT và giá vốn trên chứng từ là giá trị tại thời điểm giao dịch. Cùng mã sản phẩm có thể có giá khác nhau ở các đơn. Phí báo khách và phí thực tế của hãng vận chuyển cũng có thể khác nhau. Giữ các giá trị lịch sử này. Số dư tồn kho và số tiền hoàn cần đối soát với giao dịch, đây là kiểm tra giữa nhiều bảng.

### Bảng có thể bỏ

- **Đã loại bỏ** `TIN_NHAN_DON_ONLINE` khi nâng cấp thành công. Bản cài mới chỉ có một bảng tin nhắn.
- **Có thể còn từ phiên bản trước** `DONG_GOI_SAN_PHAM`. Bản cài mới lưu bốn số đo trực tiếp trên `SAN_PHAM`. [Tệp kiểm kê](../scripts/audit_schema.sql) liệt kê cột bổ sung, đối tượng SQL tham chiếu, mã sản phẩm trùng hoặc trống và số dòng chưa khớp. Chỉ cân nhắc bỏ sau khi sao lưu, xử lý hết chênh lệch và xác nhận không còn báo cáo ngoài hệ thống, SQL động, trigger hoặc tác vụ dùng bảng này. Không ghi đè số đo đang dùng bằng bản cũ.
- **Chưa thấy bảng thừa khác** trong 48 bảng của bản cài. Bảng xuất hiện ngoài danh sách cần kiểm tra nguồn gốc. Bảng trống hoặc không có khóa ngoại trỏ đến vẫn có thể cần cho ứng dụng. Ví dụ, `BOOKHUB_RATE_LIMIT` được dùng trực tiếp để giới hạn yêu cầu.

Tệp kiểm kê chỉ đọc lược đồ `dbo`. Hai thống kê cuối tìm phản ví dụ cho các giả thiết về giữ kho và chủ phiên, không hiển thị mã phiên. Kết quả không có phản ví dụ trên một bộ dữ liệu chưa đủ chứng minh toàn bộ hệ thống đạt BCNF.

### Quy tắc theo nhóm bảng

| Nhóm bảng | Quy tắc và cách lưu |
| --- | --- |
| `TIN_NHAN_HO_TRO` | Mỗi tin thuộc một tài khoản. Người gửi là khách khi `MANV` trống. Cặp `(MAKH, KHOA_GUI)` duy nhất khi có khóa gửi. |
| `YEU_CAU_TRA_HANG_ONLINE`, `CHI_TIET_TRA_HANG_ONLINE` | Mã phiếu và cặp (đơn, khóa gửi) là hai khóa ứng viên trên đầu phiếu. Ba trigger chặn ghi dòng ngoài đơn, đổi đơn gốc của phiếu và xóa hoặc đổi mã dòng đặt hàng đã có phiếu. |
| `YEU_CAU_HUY_DON` | Mỗi đơn có tối đa một yêu cầu hủy của nhà sách, với lý do có thể công bố riêng cho khách. Lịch sử xử lý nội bộ có nhiều sự kiện trên một đơn. |
| `TINH_THANH`, `PHUONG_XA`, `DIA_CHI_KHACH_HANG` | Trong mỗi môi trường, mã phường xác định tỉnh và tên phường hiện tại. Sổ địa chỉ không lặp tỉnh. Cùng khách, địa giới, tên, điện thoại và địa chỉ chi tiết chỉ lưu một lần. |
| `PHIEN_BAN_TINH`, `PHIEN_BAN_PHUONG`, `DON_HANG_ONLINE` | Mỗi bộ (môi trường, mã tỉnh, tên tỉnh) và (phiên bản tỉnh, mã phường, tên phường) là một khóa ứng viên. `sp_ChotDiaGioi` dùng lại bản khớp hoặc tạo bản mới trong giao dịch. Khóa ngoại bắt buộc trên đơn và phường bảo đảm mỗi đơn nối lại đúng một cặp tên. Ứng dụng chỉ đọc các bản đã chốt. |
| `CHI_TIET_DON_HANG_ONLINE`, `GIU_HANG_DON_HANG` | Mỗi cặp (đơn, sản phẩm) có một số lượng. BookHub giữ đủ dòng và xuất đủ đơn. Khóa ngoại ghép ngăn giữ sản phẩm ngoài đơn. Nếu sau này giao một phần, cần ghi từng lần phân bổ và kiểm tra tổng. |
| `SAN_PHAM`, `SACH`, `SAN_PHAM_KHAC`, `ANH_SAN_PHAM` | Mã sản phẩm xác định thuộc tính chung. Hai bảng con loại trừ nhau. Từng ảnh có khóa riêng. Dữ liệu mẫu để trống mô tả ngắn, Shop ghép từ danh mục khi đọc và ưu tiên nội dung biên tập. |
| `TAC_GIA`, `THE_LOAI`, `DANH_MUC_SACH`, `THUOC_TG`, `THUOC_TL`, `THUOC_DMS`, `NHA_XUAT_BAN`, `THUONG_HIEU` | Dùng ba bảng liên kết riêng cho các quan hệ nhiều-nhiều. Giữ mã nhà xuất bản trên sách và mã thương hiệu trên sản phẩm khác. Tên trùng nhau chưa đủ để gộp hai tác giả. |
| `NHAN_VIEN`, `CA_LAM_VIEC`, `LAMCA`, `HOA_DON` | Ngày làm và số ca xác định một ca. Giờ mở, đóng có thể khác theo ngày. `vw_ThongTinCaLamViec` tính cả ca qua đêm. Khi hóa đơn có cả nhân viên và ca thì cặp này phải tồn tại trong phân công. |
| `NHA_CUNG_CAP`, `PHIEU_NHAP`, `CHI_TIET_PHIEU_NHAP` | Số hóa đơn nhà cung cấp chỉ duy nhất theo nhà cung cấp trên phiếu còn hiệu lực có số. Xem, sửa chi tiết và hủy phiếu cùng dùng `fn_BienDongSauNhap` để kiểm tra cả biến động online. |
| `CHUONG_TRINH_KM`, `CHI_TIET_HOA_DON`, `PHIEU_DOI_TRA`, `CHI_TIET_DOI_TRA` | Mã sản phẩm hiện tại không quyết định giá bán, thuế và giá vốn lịch sử. Một hóa đơn có thể được trả nhiều lần. Kiểm tra sản phẩm thuộc hóa đơn, tổng số đã xử lý và điều kiện đổi hàng lỗi. Giữ số tiền đã hoàn của từng phiếu. |
| `KHACH_HANG`, `GIO_HANG`, `CHI_TIET_GIO_HANG` | Giỏ có đúng một chủ là khách đăng nhập hoặc phiên khách vãng lai. Một sản phẩm chỉ có một dòng trên giỏ. Thông tin nhận hàng của từng đơn có thể khác hồ sơ người mua. |
| `GIAO_DICH_THANH_TOAN`, `LICH_SU_DON_HANG`, `VAN_DON`, `LICH_SU_VAN_DON`, `GHN_DON_HANG`, `GHN_VAN_DON` | Một đơn có thể có nhiều lần thanh toán hoặc cập nhật trạng thái. Giữ lịch sử vận đơn cũ, chỉ cấp một vận đơn cho đơn mới. Phí đã báo khách và phí nhà vận chuyển tính khi gửi có thể khác nhau. Thuộc tính riêng của GHN gắn với đơn hoặc vận đơn tương ứng. |
| `BOOKHUB_WEB_SESSION`, `BOOKHUB_STOREFRONT_SESSION`, `BOOKHUB_CUSTOMER_AUTH_TOKEN`, `BOOKHUB_RATE_LIMIT` | Phiên và giới hạn yêu cầu có vòng đời riêng. Phiên khách có mã khách phải tham chiếu khách tồn tại. Mỗi cặp khách và mục đích chỉ có tối đa một mã xác thực chưa dùng. |

### Kiểm tra sau khi nạp dữ liệu thử

Trên bộ mẫu mới, truy vấn đầu trả về 300 đơn và một phiên bản phường. Truy vấn sau không được có dòng nào. Kết quả đầu thay đổi khi có thêm đơn ở địa chỉ khác.

```sql
SELECT COUNT(*) AS SoDon, COUNT(DISTINCT D.PB_PHUONG_ID) AS SoPhienBanPhuong
FROM dbo.DON_HANG_ONLINE D
JOIN dbo.vw_DiaGioiDonHang DG ON DG.PB_PHUONG_ID = D.PB_PHUONG_ID;

SELECT G.MADH, G.MASP
FROM dbo.GIU_HANG_DON_HANG G
LEFT JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = G.MADH AND C.MASP = G.MASP
WHERE C.MADH IS NULL;
```
