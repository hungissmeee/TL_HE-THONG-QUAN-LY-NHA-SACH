# Cài mới cơ sở dữ liệu BookHub

Dùng SQL Server 2017 trở lên, bật xác thực SQL Server và mở SQL Server Management Studio (SSMS) bằng tài khoản quản trị. Chọn máy chủ chưa có CSDL `CSDLQLNHASACH`. Nếu tên này đã tồn tại, bộ cài sẽ dừng để tránh ghi đè.

**Nếu đã dùng phiếu xuất**, dừng API và sao lưu cơ sở dữ liệu. Chọn `CSDLQLNHASACH` trong cửa sổ SSMS mới rồi chạy lần lượt hai tệp sau.

1. [BookHub-PhieuXuat.sql](../BookHub-PhieuXuat.sql) bổ sung phiên bản phiếu để kiểm tra khi sửa, cho phép bỏ trống lý do trừ **Xuất khác** và giữ nguyên tồn kho, chứng từ cũ. Bỏ qua bước này nếu đã chạy bản mới của `BookHub-XuatKhoVaHoiVien.sql`.
2. [BookHub-NhanVien.sql](../BookHub-NhanVien.sql) thêm thủ tục `sp_SuaThongTinNhanVien` và cấp quyền thực thi cho `rl_QuanLy`. Thủ tục chỉ cập nhật họ tên và số điện thoại của nhân viên, giữ nguyên vai trò và tài khoản SQL.

Cập nhật API, Admin và cấu hình Caddy rồi đăng nhập lại. Bản cài mới bằng `database/script.sql` và `database/sql_objects.sql` đã có cả hai thay đổi.

Với bản đang dùng đã có thanh toán tại quầy, chạy [BookHub-BaoCao.sql](../BookHub-BaoCao.sql) trên `CSDLQLNHASACH` để tách nhân viên và nhà cung cấp trùng tên trong báo cáo chi tiết. Tệp cập nhật ba thủ tục đọc báo cáo và có thể chạy lại. Bản cài mới đã có thay đổi này trong `database/sql_objects.sql`.

Từ PR #24, sao lưu CSDL rồi chạy [BookHub-LichSuDonShop.sql](../BookHub-LichSuDonShop.sql) trên `CSDLQLNHASACH` trước khi triển khai API và Shop. Bản cài mới và các bản nâng cấp gộp khách hàng, xuất kho và hội viên hiện đã có chức năng này.

Với CSDL từ PR #20 đến #23, chạy [BookHub-GopKhachHang.sql](../BookHub-GopKhachHang.sql) theo [hướng dẫn sao lưu, chạy thử và gộp hồ sơ](COUNTER.md#nâng-cấp). Tệp giữ mã tại quầy và chuyển lịch sử Shop về cùng mã. Nếu đã gộp ở #23, chạy lại phiên bản mới để bỏ cột `SDT_QUAY` và cập nhật thủ tục.

Nếu chưa cập nhật PR #22, chạy thêm [BookHub-BoGioiHan.sql](../BookHub-BoGioiHan.sql) sau khi nâng cấp CSDL để bỏ giới hạn gửi tin nhắn. Thủ tục mới giữ lịch sử và vẫn nhận diện tin gửi trùng. Các bộ đếm cũ trong `BOOKHUB_RATE_LIMIT` không còn tác dụng. Bảng cũ có thể xuất hiện ngoài danh sách bản cài mới khi kiểm kê và không cần xóa.

Từ PR #18 hoặc #19, chạy [bản xuất kho, hội viên tại quầy, thứ tự nhãn và trang Khách hàng](../BookHub-XuatKhoVaHoiVien.sql). Từ PR #17, chạy [bản nâng cấp nhãn và hội viên](../BookHub-NhanVaHoiVien.sql) trước bản xuất kho theo [hướng dẫn nâng cấp](FLASH_SALE.md#cập-nhật-hệ-thống). Với bản cũ hơn, xem [nâng cấp nhóm sản phẩm và sắp xếp tự nhiên](PRODUCT_GROUPS.md#nâng-cấp-cơ-sở-dữ-liệu-đang-dùng). Nếu cần thêm bình chọn sách hoặc cập nhật lịch sử từng vòng, xem [cách nâng cấp cơ sở dữ liệu hiện có](BOOK_VOTE.md#cài-đặt).

## Nâng cấp thanh toán hóa đơn tại quầy

Khi cài mới chỉ cần hai tệp SQL chính. Nếu đang nâng cấp CSDL, chọn **một** tệp phù hợp với bản đang dùng.

- [BookHub-XoaBangCu.sql](../BookHub-XoaBangCu.sql) dành cho bản đã nâng cấp VNPAY tại quầy và còn bảng cũ. Tệp chuyển và đối chiếu giao dịch trước khi xóa `VNPAY_TAI_QUAY`, đổi khóa ngay trên `CHI_TIET_VNPAY_QUAY` và giữ nguyên các dòng hàng. Nếu đã gộp giao dịch và xóa bảng cũ thì có thể bỏ qua bước này.
- [BookHub-ThanhToan.sql](../BookHub-ThanhToan.sql) là bản nâng cấp đầy đủ cho CSDL có thanh toán Shop, ca làm việc, voucher và giữ hàng online. Dùng tệp này nếu chưa cài VNPAY tại quầy.

Nếu CSDL đã nâng cấp xong và chỉ cần sửa lỗi lựa chọn ngân hàng trên VNPAY, cập nhật mã nguồn và khởi động lại ứng dụng. Không cần chạy thêm SQL.

**Bản nâng cấp xóa bảng `NHAT_KY_KHUYEN_MAI` và hai trigger ghi lịch sử.** Sau khi nâng cấp chỉ có thể xem lại các lần chỉnh sửa cũ từ bản sao lưu. Chương trình, quy tắc voucher, hạn mức, hóa đơn, đơn hàng và số tiền giảm đã lưu vẫn được giữ lại.

1. Chọn lúc vắng khách, chờ các lượt thanh toán đang diễn ra hoàn tất nếu có thể. Dừng API và sao lưu toàn bộ CSDL. Giữ lại `.env`.
2. Mở cửa sổ mới trong SSMS bằng tài khoản quản trị. Chọn `CSDLQLNHASACH` rồi chạy toàn bộ tệp nâng cấp. Tệp giữ nguyên mã giao dịch Shop và tham chiếu `POS…` của quầy, chuyển cả các yêu cầu chưa lập hóa đơn và chi tiết giỏ hàng. Hóa đơn cũ chỉ được mặc định là tiền mặt khi trước đó chưa có cột `PHUONG_THUC`.
3. Nếu gặp lỗi 54032, cùng một số giao dịch VNPAY xuất hiện ở cả hai kênh. Tệp hoàn tác toàn bộ thay đổi. Đối chiếu với VNPAY trước khi sửa dữ liệu và chạy lại.
4. Chạy [truy vấn kiểm tra liên kết](../scripts/check_vnpay_links.sql). Cả hai dòng khóa ngoại cần có `KICH_HOAT` và `DA_KIEM_TRA` bằng 1. Bảng kết quả sau liệt kê tối đa 100 giao dịch gần nhất của cả hai kênh. Điền `@Ma` nếu cần tra một chứng từ hoặc giao dịch.
5. Dùng mã nguồn cùng phiên bản, khởi động lại bằng `.\start.ps1` hoặc `.\start-with-caddy.ps1`. Kiểm tra [cấu hình VNPAY tại quầy](VNPAY_SANDBOX_SETUP.md#5-thanh-toán-tại-quầy). Đối chiếu các giao dịch đang chờ trong thời gian API tạm dừng trước khi thu lại.

### Liên kết giao dịch VNPAY

Mỗi lần thanh toán có một khóa `MATT` trong `GIAO_DICH_THANH_TOAN`. Cột `MA_GIAO_DICH_NCC` lưu số giao dịch do VNPAY cấp và có ràng buộc duy nhất trên cả hai kênh đối với VNPAY.

| Kênh | Liên kết chứng từ | Tham chiếu gửi VNPAY |
| --- | --- | --- |
| Shop | `MADH → DON_HANG_ONLINE.MADH`. Mỗi đơn có thể có nhiều lần thanh toán. | `MATT` dạng số |
| Quầy | `MAHD → HOA_DON.MAHD`. Chỉ gắn hóa đơn sau khi nhận IPN thành công và đủ điều kiện bán hàng. | `THAM_CHIEU` bắt đầu bằng `POS` |

Ràng buộc trên bảng ngăn một giao dịch gắn đồng thời với cả đơn Shop và hóa đơn. Mỗi hóa đơn chỉ liên kết với tối đa một giao dịch VNPAY. Chuyển khoản do nhân viên xác nhận thủ công chỉ ghi `HOA_DON.PHUONG_THUC`.

Shop lưu từng mặt hàng trong `CHI_TIET_DON_HANG_ONLINE` theo mã đơn `MADH`. Tại quầy, lúc khách bắt đầu thanh toán chưa có mã hóa đơn. Vì vậy, `sp_TaoHoaDon` lưu mã sản phẩm, số lượng, đơn giá và VAT trong `CHI_TIET_VNPAY_QUAY` theo mã giao dịch `MATT`. View `vw_SoLuongGiuOnline` dùng các dòng này để tính số lượng đang giữ. Khi VNPAY xác nhận và đủ điều kiện bán, `sp_IpnVnpayQuay` dùng đúng các dòng đã lưu để lập `CHI_TIET_HOA_DON` theo `MAHD`, kể cả khi thu ngân đã đóng trình duyệt.

Hai view `vw_GiaoDichShop` và `vw_VnpayQuay` lọc cùng một bảng. API Shop ghi giao dịch qua view Shop. Việc lập hóa đơn VNPAY tại quầy chỉ diễn ra trong thủ tục xử lý IPN. [Báo cáo đối soát tại quầy](REPORTS.md#đối-soát-vnpay-tại-quầy) loại trừ giao dịch Shop.

## Gộp mô tả trên cơ sở dữ liệu đang dùng

Nếu bảng `SAN_PHAM` còn hai cột `MO_TA_NGAN` và `MO_TA_CHI_TIET`, hãy sao lưu, dừng API và nâng cấp trước khi chạy phiên bản mới.

1. Tại thư mục gốc dự án, chạy `python -m scripts.export_product_description_upgrade Nang-cap-MO_TA.sql`.
2. Trong SSMS, chọn `CSDLQLNHASACH` và chạy toàn bộ `Nang-cap-MO_TA.sql`. Tệp gộp hai cột thành `MO_TA NVARCHAR(MAX)`, cập nhật view, thủ tục và quyền Shop trong một giao dịch. Mô tả ngắn đứng trước chi tiết, cách một dòng trống. Nội dung trùng chỉ giữ một lần. Mô tả nhóm giữ nguyên.
3. Kiểm tra dữ liệu bằng `SELECT MASP, MO_TA FROM dbo.vw_ThongTinSanPham` rồi khởi động lại API và cập nhật cả Admin lẫn Shop. Bỏ qua các bước cài mới bên dưới.

## Thứ tự cài mới trong SSMS

| Bước | Tệp | Thao tác |
| --- | --- | --- |
| 1 | [database/script.sql](../database/script.sql) | Trong cửa sổ SSMS, thay `NULL` tại `@AdminPassword` và `@ServicePassword` bằng hai mật khẩu mạnh khác nhau dạng `N'…'` cho các login cần tạo. Chọn `@GhnEnv` trùng `BOOKSTORE_GHN_ENV` trong `.env`. Giữ `staging` khi nạp dữ liệu mẫu. Chạy toàn bộ tệp. |
| 2 | [database/sql_objects.sql](../database/sql_objects.sql) | Chọn `CSDLQLNHASACH` rồi chạy toàn bộ tệp để cài view, hàm, thủ tục, trigger và quyền. |
| 3 | `01_BookHub_DanhMuc_CaiMoi.sql` | Tùy chọn. Nạp 500 sản phẩm có số đo, tồn kho ban đầu bằng 0. |
| 4 | `02_BookHub_ThuNghiem_CaiMoi.sql` | Chỉ trên máy thử nghiệm, chạy ngay sau bước 3 để tạo khách, tồn kho và giao dịch mô phỏng. |

Chỉ chuyển sang bước tiếp theo khi bước hiện tại thành công. Mở từng tệp dữ liệu trong cửa sổ mới và chọn đúng CSDL. Không lưu bản chứa mật khẩu vào Git. Xem [cách tạo bộ dữ liệu](../database/seeds/README.md) nếu cần tự chọn mật khẩu khách thử nghiệm.

## Kiểm tra sau khi cài

1. Chạy [scripts/audit_schema.sql](../scripts/audit_schema.sql) trong `CSDLQLNHASACH` bằng tài khoản quản trị. Tệp chỉ đọc. Kết quả đầu có 62 bảng với khóa chính. Kết quả thứ hai phải trống. `RANG_BUOC_CHU_DON` bằng 1, `DON_SAI_CHU` bằng 0 và `SO_TRIGGER_TRA_HANG_CAN_DU_3` bằng 3.
2. [Cấu hình ứng dụng](../README.md#6-cấu-hình-môi-trường) trong `.env`. Dùng `bookhub_online_api` thuộc `rl_OnlineStoreApi` cho Shop. Tài khoản `admin` thuộc `db_owner`. Không cấp quyền này cho Shop.
3. [Cấu hình GHN](GHN_SETUP.md), chạy `python -m backend.check_ghn`, rồi chạy `.\start.ps1`. Trên máy thử nghiệm, dùng GHN staging, VNPay sandbox và tắt gửi thư thật. Kiểm tra một giỏ có hàng, địa chỉ hai cấp và báo giá trước khi đặt.

### Chat toàn hệ thống

Giữ `BOOKSTORE_API_WORKERS=1` để Shop và Admin dùng chung tiến trình phát sự kiện SSE. Mở hai phiên trình duyệt. Trong Shop, đăng nhập và chọn **Liên hệ nhân viên** để gửi tin. Trong Admin, mở **Bán hàng → Tin nhắn khách hàng** và trả lời. Hai bên phải thấy tin mà không cần tải lại trang. Tài khoản chưa có đơn cũng có thể nhắn tin.

### Cập nhật ca làm việc trên CSDL hiện có

1. Sao lưu CSDL, dừng API và cập nhật mã nguồn. Giữ lại tệp `.env` của máy đang dùng.
2. Nếu chỉ cần sửa ca làm việc, mở [BookHub-CaLamViec.sql](../BookHub-CaLamViec.sql) trong cửa sổ SSMS mới. Chọn `CSDLQLNHASACH` rồi chạy toàn bộ tệp. Nếu cần nâng cấp cả trả hàng, chạy [BookHub-CapNhat.sql](../BookHub-CapNhat.sql) một lần theo mục bên dưới. Tệp này đã bao gồm phần ca làm việc.
3. Kiểm tra bảng kết quả cuối. Mỗi dòng là một cặp ca trùng giờ, kèm mã, số ca và thời điểm bắt đầu, kết thúc. Bảng trống nghĩa là không có ca trùng. Hai tệp đều giữ nguyên ca và lượt đăng ký cũ.
4. Khởi động lại bằng `.\start.ps1`. Đăng nhập tài khoản **Quản lý**, mở **Ca làm việc** và chọn một ca đang diễn ra, chưa chốt mà bạn chưa đăng ký. Kiểm tra nút **Đăng ký ca** trong cửa sổ chi tiết.

Để tạo lại tệp riêng cho ca làm việc, chạy `python -m scripts.export_return_pickup_upgrade --shifts-only BookHub-CaLamViec.sql` từ thư mục gốc.

### Trả hàng

Để nâng cấp cả trả hàng và cách đánh số ca trên CSDL hiện có, hãy sao lưu, dừng API và dùng tệp `BookHub-CapNhat.sql`. Có thể tạo lại tệp này bằng lệnh sau.

```powershell
python -m scripts.export_return_pickup_upgrade --include-shifts BookHub-CapNhat.sql
```

Chạy toàn bộ tệp trong cửa sổ SSMS mới đã chọn `CSDLQLNHASACH`. Thủ tục `sp_TaoCa` giữ nguyên các ca cũ và tự cấp số kế tiếp theo ngày làm việc, bắt đầu từ 1. Khởi động lại bằng `.\start.ps1` với `BOOKSTORE_API_WORKERS=1`. Nếu dùng Caddy, nạp lại Caddyfile để áp dụng cấu hình SSE cho phiếu nhập. Khi đã chạy tệp này, bỏ qua bước nâng cấp riêng phần trả hàng bên dưới.

Bản cài mới đã có đủ cấu trúc trả hàng. Nếu CSDL đã có chức năng duyệt phiếu trả hàng online, kể cả đã cài vận đơn ngược, sao lưu CSDL và xuất bản nâng cấp từ thư mục gốc dự án.

```powershell
python -m scripts.export_return_pickup_upgrade BookHub-TraHangOnline.sql
```

Trong SSMS, chọn `CSDLQLNHASACH` và chạy toàn bộ tệp vừa xuất ở cửa sổ mới. Bản nâng cấp bổ sung bên trả phí và chế độ mô phỏng cho vận đơn ngược. Vận đơn cũ giữ nhà sách trả phí và cách đồng bộ hiện tại. Tệp tạo các bảng vận chuyển còn thiếu, thêm ba bảng kiểm nhận và hoàn tiền, cập nhật thủ tục, quyền, trạng thái và báo cáo. Có thể chạy lại. Không chạy lại `database/script.sql` trên CSDL hiện có. Giữ nguyên các phiếu cũ. Sau đó chạy lại `.\start.ps1` và kiểm tra [các cách trả hàng online](GHN_SETUP.md#trả-hàng-online).

`BOOKSTORE_RETURN_WINDOW_DAYS=7` trong `.env` đặt hạn lập phiếu kể từ lúc giao thành công. Thiếu biến thì mặc định 7 ngày. Giá trị 0 hoặc ngoài khoảng 1–365 tạm dừng lập phiếu mới. Nhân viên vẫn có thể trả lời chat và xử lý phiếu đã lập. Mã nhân viên lấy từ người dùng SQL đang thao tác. Tài khoản dịch vụ không có quyền lập hoặc duyệt phiếu. Xem [quy trình P1.3A](BOOKHUB_ONLINE_ROADMAP.md#p13a--tiếp-nhận-và-duyệt-yêu-cầu).

## Quy ước dữ liệu

- Một CSDL chỉ dùng một môi trường GHN, lưu một lần trong thuộc tính `BookHub.GHN_ENV`. Đọc bằng `SELECT dbo.fn_MoiTruongGHN()`. Dùng CSDL riêng cho thử nghiệm và vận hành.
- Hai bảng `TINH_THANH(MATT, TENTT)` và `PHUONG_XA(MAPX, TENPX, MATT)` dùng ID gốc của GHN. Mỗi lần lưu địa chỉ hoặc đặt hàng, `sp_LuuDiaGioi` thêm mã còn thiếu. Thủ tục từ chối tên hoặc tỉnh cha khác với danh mục, kể cả khi đặt đơn vãng lai. Nạp trước toàn bộ địa giới là tùy chọn.
- Sổ địa chỉ và đơn hàng cùng tham chiếu `PHUONG_XA.MAPX`. Đơn giữ riêng người nhận, số điện thoại và địa chỉ chi tiết. Dùng `vw_DiaChiKhachHang` cho sổ địa chỉ và nối `vw_DiaGioiDonHang` theo `MAPX` cho đơn. Khi truy vấn cả thanh toán, ghi rõ `DG.MATT` cho mã tỉnh và `GD.MATT` cho mã giao dịch.
- Thời hạn `HAN_GIU` và thời điểm nhập lại đơn hủy `NGAY_NHAP_LAI` thuộc `DON_HANG_ONLINE`. Mỗi dòng đã xuất phải có thời điểm và giá vốn khi xuất. Báo cáo và nhập lại hàng hoàn dùng giá vốn này dù giá nhập hiện tại thay đổi. Số lượng lấy từ dòng đơn tương ứng.
- Giao dịch phân biệt mã đối tác theo `(PHUONG_THUC, MA_GIAO_DICH_NCC)` khi có mã. Với các phương thức hiện tại, tên cổng được suy ra từ phương thức. Phiên nhân viên chỉ lưu tên đăng nhập ở cột `USERNAME`.
- Sách có thể thuộc nhiều danh mục qua `THUOC_DMS`. Đường dẫn sản phẩm được tạo từ tên và mã sản phẩm.
- Dùng `vw_DanhSachPhieuNhap` và `vw_TongTienDonHangOnline` để đọc tổng tiền tính từ các dòng chi tiết.
- Quầy và Shop cùng tính lượng giữ hàng qua `vw_SoLuongGiuOnline`. Đơn VNPay chờ tối đa 15 phút và đơn COD chưa xác nhận chờ 48 giờ. Sau khi thanh toán hoặc xác nhận COD, hàng được giữ đến khi xuất hoặc hủy.
- Khi khách chưa nhận và vận đơn giao đi hoàn về, quản lý hủy đơn và ghi lý do cho khách. Chỉ nhập lại kho khi đã kiểm đếm đủ hàng nguyên vẹn. Muốn gửi hàng tiếp phải tạo đơn mới. Hệ thống ghi nhận giá vốn lúc xuất và hiển thị thời gian báo cáo theo giờ Việt Nam.
- Với khoản đã thu cần hoàn, đối chiếu giao dịch và thực hiện hoàn tiền bên ngoài BookHub. Thao tác xác nhận trong BookHub chỉ ghi nhận kết quả. Khách có thể xem mô tả hành trình vận chuyển nên cần giữ ghi chú nội bộ ở trang quản trị.

## Rà soát 3NF và BCNF

Rà soát theo các khóa và quy tắc nghiệp vụ đang dùng trong BookHub. Với mỗi phụ thuộc hàm không tầm thường, BCNF yêu cầu vế quyết định là siêu khóa. 3NF còn cho phép từng thuộc tính ở vế phải thuộc một khóa ứng viên. Giá trị lặp ở dữ liệu mẫu chưa đủ để kết luận có phụ thuộc hàm. Một số biện pháp dưới đây xử lý tính nhất quán giữa các bảng, ngoài phạm vi của hai dạng chuẩn.

### Kết quả trên bản cài mới

Bản cài trên SQL Server 2022 có 62 bảng với đầy đủ khóa chính. Ngoài khóa chính, có 12 chỉ mục duy nhất trên toàn bảng và 19 chỉ mục duy nhất có điều kiện. Chỉ mục có điều kiện chỉ bảo đảm duy nhất cho các dòng thỏa điều kiện.

| Quan hệ | Quy tắc áp dụng |
| --- | --- |
| `DON_HANG_ONLINE` | `CK_DH_ONLINE_CHU_SO_HUU` bắt buộc mỗi đơn có đúng một chủ. Đơn tài khoản lưu `MAKH`. Đơn vãng lai lưu `SESSION_KEY` là mã băm phiên. Khi đăng nhập, Shop gán mã khách và xóa mã phiên của đơn trong cùng một lệnh. Không có dòng lưu cả hai mã nên không còn phụ thuộc có điều kiện `SESSION_KEY → MAKH` giữa hai giá trị đã biết trên đơn. |
| `TIN_NHAN_HO_TRO` | Tin nhắn có khóa chính `MATIN` và khóa duy nhất `(MAKH, KHOA_GUI)`. Mỗi hội thoại thuộc một tài khoản, độc lập với đơn hàng. |
| `GHN_TRA_HANG`, `GUI_TRA_HANG_ONLINE` | Mỗi bảng dùng khóa chính `MAYC` của phiếu trả. Các thủ tục khóa cùng phiếu trước khi ghi để tránh vừa tạo vận đơn vừa nhận mã khách tự gửi. |
| `BIEN_BAN_TRA_ONLINE`, `CHI_TIET_KIEM_TRA_ONLINE` | Khóa biên bản là `MADH`. Mỗi dòng lưu số hỏng theo khóa `(MADH,MASP)`. Số nhập lại bằng số đã giao trừ số hỏng. |
| `HOAN_TIEN_ONLINE` | Khóa `MADH` cho phép một lần hoàn sau kiểm nhận. Chứng từ hoàn là duy nhất. Giao dịch thu ban đầu được giữ lại để đối soát. |
| `vw_TrangThaiTraOnline` | Admin và Shop dùng trạng thái trả làm trạng thái chính khi có yêu cầu hợp lệ. Bảng đơn và vận đơn vẫn lưu kết quả giao gốc. |
| `CHI_TIET_TRA_HANG_ONLINE` | `MAYC` xác định đơn gốc trên phiếu. Mỗi dòng có khóa `(MAYC, MASP)` và chỉ lưu thêm số lượng. |
| `SAN_PHAM` | Mã sản phẩm xác định bốn số đo của một đơn vị bán. Khối lượng và kích thước nằm trực tiếp trên sản phẩm. |

Shop băm khóa chống trùng theo tài khoản hoặc theo phiên khách vãng lai. Khi gửi lại yêu cầu, Shop đối chiếu chủ đơn và nội dung. Tài khoản có thể nhận lại kết quả sau khi đăng nhập lại. Báo giá GHN cho giao dịch mới vẫn gắn với phiên yêu cầu.

Các dòng giữ hàng cùng đơn có thể khác trạng thái. Giá, VAT, giá vốn và tên sản phẩm trên chứng từ là giá trị tại thời điểm giao dịch. Các quy tắc này giải thích vì sao cần giữ thông tin theo dòng. Việc kiểm tra lược đồ và dữ liệu mẫu không chứng minh mọi quan hệ đều đạt BCNF với mọi quy tắc nghiệp vụ có thể phát sinh.

### Quy tắc theo nhóm bảng

| Nhóm bảng | Quy tắc và cách lưu |
| --- | --- |
| `TIN_NHAN_HO_TRO` | Mỗi tin thuộc một tài khoản. Người gửi là khách khi `MANV` trống. Mỗi tin phải có khóa gửi. |
| `YEU_CAU_TRA_HANG_ONLINE`, `CHI_TIET_TRA_HANG_ONLINE` | Mã phiếu và cặp (đơn, khóa gửi) là hai khóa ứng viên trên đầu phiếu. Ba trigger chặn ghi dòng ngoài đơn, đổi đơn gốc của phiếu và xóa hoặc đổi mã dòng đặt hàng đã có phiếu. |
| `YEU_CAU_HUY_DON` | Mỗi đơn có tối đa một yêu cầu hủy của nhà sách, với lý do có thể công bố riêng cho khách. Lịch sử xử lý nội bộ có nhiều sự kiện trên một đơn. |
| `TINH_THANH`, `PHUONG_XA` | `MATT → TENTT` và `MAPX → TENPX, MATT`. Cả hai mã đều là khóa chính trong bảng tương ứng. |
| `DIA_CHI_KHACH_HANG`, `DON_HANG_ONLINE` | Mỗi dòng giữ một `MAPX`. Tỉnh và tên địa giới được tra qua khóa ngoại. Xóa địa chỉ trong sổ không làm mất địa chỉ giao hàng của đơn. Nếu quản trị viên sửa danh mục trực tiếp, tên hiển thị trên đơn cũ cũng thay đổi. |
| `CHI_TIET_DON_HANG_ONLINE`, `GIU_HANG_DON_HANG` | Mỗi cặp (đơn, sản phẩm) có một số lượng. BookHub giữ đủ dòng và xuất đủ đơn. Khóa ngoại ghép ngăn giữ sản phẩm ngoài đơn. Nếu sau này giao một phần, cần ghi từng lần phân bổ và kiểm tra tổng. |
| `NHOM_SAN_PHAM`, `THANH_VIEN_NHOM` | Tên và mô tả chung thuộc nhóm. Khóa chính `MASP` ở bảng thành viên bảo đảm một sản phẩm có tối đa một nhóm. Mỗi vị trí trong một nhóm là duy nhất. |
| `NHAN_SAN_PHAM_SHOP` | Mỗi dòng thuộc một sản phẩm lẻ hoặc một nhóm. Hai chỉ mục duy nhất có điều kiện ngăn lưu trùng. Mỗi nhãn có thể theo số liệu tự động, luôn hiện hoặc luôn ẩn. |
| `SAN_PHAM`, `SACH`, `SAN_PHAM_KHAC`, `ANH_SAN_PHAM` | Mã sản phẩm xác định thuộc tính chung. Hai bảng con loại trừ nhau. Từng ảnh có khóa riêng. Dữ liệu mẫu để trống mô tả, Shop ghép từ danh mục khi đọc và ưu tiên nội dung biên tập. |
| `TAC_GIA`, `THE_LOAI`, `DANH_MUC_SACH`, `THUOC_TG`, `THUOC_TL`, `THUOC_DMS`, `NHA_XUAT_BAN`, `THUONG_HIEU` | Dùng ba bảng liên kết riêng cho các quan hệ nhiều-nhiều. Giữ mã nhà xuất bản trên sách và mã thương hiệu trên sản phẩm khác. Tên trùng nhau chưa đủ để gộp hai tác giả. |
| `NHAN_VIEN`, `CA_LAM_VIEC`, `LAMCA`, `HOA_DON` | Ngày làm và số ca xác định một ca. Giờ mở, đóng có thể khác theo ngày. `vw_ThongTinCaLamViec` tính cả ca qua đêm. Khi hóa đơn có cả nhân viên và ca thì cặp này phải tồn tại trong phân công. |
| `NHA_CUNG_CAP`, `PHIEU_NHAP`, `CHI_TIET_PHIEU_NHAP` | Số hóa đơn nhà cung cấp chỉ duy nhất theo nhà cung cấp trên phiếu còn hiệu lực có số. Xem, sửa chi tiết và hủy phiếu cùng dùng `fn_BienDongSauNhap` để kiểm tra cả biến động online. |
| `CHI_TIET_VOUCHER` | Mỗi chương trình có một mã nhập tay. Cặp (mã, sản phẩm) xác định một kiểu và mức giảm. Mỗi đơn có tối đa một `MAKM`. Tiền giảm từng món lưu ở chi tiết đơn, phần giảm phí giao lưu ở `GIAM_VAN_CHUYEN`. |
| `CHUONG_TRINH_KM`, `CHI_TIET_HOA_DON`, `PHIEU_DOI_TRA`, `CHI_TIET_DOI_TRA` | Mã sản phẩm hiện tại không quyết định giá bán, thuế và giá vốn lịch sử. Một hóa đơn có thể được trả nhiều lần. Kiểm tra sản phẩm thuộc hóa đơn, tổng số đã xử lý và điều kiện đổi hàng lỗi. Giữ số tiền đã hoàn của từng phiếu. |
| `KHACH_HANG`, `LICH_SU_GOP_KHACH` | Mỗi email có giá trị gắn với một mã khách. Bảng đối chiếu chỉ lưu mã Shop đã gộp, mã tại quầy còn sử dụng và thời điểm gộp, giúp tra cứu và nhận diện yêu cầu đặt lại đơn cũ. |
| `GIO_HANG`, `CHI_TIET_GIO_HANG` | Giỏ có đúng một chủ là khách đăng nhập hoặc phiên khách vãng lai. Một sản phẩm chỉ có một dòng trên giỏ. Thông tin nhận hàng của từng đơn có thể khác hồ sơ người mua. |
| `GIAO_DICH_THANH_TOAN`, `CHI_TIET_VNPAY_QUAY` | Mỗi lần thanh toán gắn với một kênh. Các dòng sản phẩm chờ VNPAY tại quầy có khóa ghép `(MATT, MASP)`. |
| `LICH_SU_DON_HANG`, `VAN_DON`, `LICH_SU_VAN_DON`, `GHN_DON_HANG`, `GHN_VAN_DON` | Một đơn có thể có nhiều lần thanh toán hoặc cập nhật trạng thái. Giữ lịch sử vận đơn cũ, chỉ cấp một vận đơn cho đơn mới. Phí đã báo khách và phí nhà vận chuyển tính khi gửi có thể khác nhau. Thuộc tính riêng của GHN gắn với đơn hoặc vận đơn tương ứng. |
| `BOOKHUB_WEB_SESSION`, `BOOKHUB_STOREFRONT_SESSION`, `BOOKHUB_CUSTOMER_AUTH_TOKEN` | Phiên và mã xác thực có vòng đời riêng. Phiên khách có mã khách phải tham chiếu khách tồn tại. Mỗi cặp khách và mục đích chỉ có tối đa một mã xác thực chưa dùng. |

### Kiểm tra sau khi nạp dữ liệu thử

Sau file 02, truy vấn đầu trả về 300 đơn tài khoản và một mã phường. Truy vấn sau không được có dòng nào. Kết quả đầu thay đổi khi có thêm đơn ở địa chỉ khác.

```sql
SELECT COUNT(*) AS SoDon, COUNT(DISTINCT D.MAPX) AS SoPhuongXa
FROM dbo.DON_HANG_ONLINE D
JOIN dbo.vw_DiaGioiDonHang DG ON DG.MAPX = D.MAPX
WHERE D.MAKH IS NOT NULL AND D.SESSION_KEY IS NULL;

SELECT G.MADH, G.MASP
FROM dbo.GIU_HANG_DON_HANG G
LEFT JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH = G.MADH AND C.MASP = G.MASP
WHERE C.MADH IS NULL;
```
