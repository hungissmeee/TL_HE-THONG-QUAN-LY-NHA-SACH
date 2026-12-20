# Bình chọn sách yêu thích

## Tạo cuộc bình chọn

1. Đăng nhập Admin bằng tài khoản quản lý hoặc `admin`. Chọn **Bán hàng → Bình chọn sách**.
2. Đặt tên và chọn số chẵn từ hai cuốn trở lên. Có thể tìm theo tên, tác giả hoặc mã. Danh sách chỉ lấy sách đang hiển thị trên Shop, chưa bị xóa và có giá bán dương.
3. Dùng mũi tên để đổi thứ tự hoặc chọn **Xáo trộn**. Xem trước các cặp ở hai nhánh. Khi có tám cuốn, bốn cuốn đầu thuộc nhánh A và bốn cuốn sau thuộc nhánh B. Hai cuốn đứng cạnh nhau trong mỗi nhánh gặp nhau ở tứ kết. Hai sách thắng ở mỗi nhánh gặp nhau tại bán kết. Mỗi nhánh đưa một sách vào chung kết.
4. Mặc định, hệ thống chốt vòng sau 24 giờ tính từ lúc mở. Bỏ chọn **Tự động chốt sau 24 giờ mỗi vòng** nếu muốn quản lý tự chuyển tất cả các vòng.
5. Chọn **Mở bình chọn trên Shop** để khóa danh sách và mở đồng thời mọi cặp của vòng đầu. Mỗi thời điểm chỉ có một cuộc bình chọn đang diễn ra.
6. Xem số phiếu và dùng **Chuyển vòng tiếp theo** để chốt sớm hoặc chuyển vòng thủ công. Sau khi xác nhận, cả hai nhánh cùng chuyển vòng. Vòng cuối có nút **Chốt chung kết**. Vòng đã chốt không mở lại được.

Với hai sách, cuộc bình chọn bắt đầu ngay ở chung kết. Với sáu sách, mỗi nhánh có một cặp và cuốn cuối nhánh được miễn vòng đầu. Quy tắc này áp dụng cho mọi số chẵn cần miễn đấu. Nếu hai sách bằng phiếu, kể cả 0–0, SQL Server bốc thăm một lần khi chốt và lưu kết quả.

## Nhóm sản phẩm

Quản lý tạo [nhóm sản phẩm](PRODUCT_GROUPS.md) trong **Quản lý kho → Nhóm sản phẩm**. Mỗi nhóm có một vị trí trong danh sách chọn sách dự thi. Hệ thống ưu tiên sách có dấu sao. Nếu sản phẩm đại diện không phải sách hoặc đang bị ẩn, hệ thống lấy sách đủ điều kiện đầu tiên theo thứ tự trong nhóm. Tìm theo tên nhóm hoặc tên, mã của một cuốn đều có thể thấy nhóm. Sách chưa thuộc nhóm được chọn độc lập, kể cả khi tên có số tập.

Danh sách xếp theo thứ tự số tự nhiên, ví dụ tập 2 đứng trước tập 10. Thay đổi nhóm không xóa các cặp đấu hay phiếu đã lưu.

## Tham gia trên Shop

Khi cuộc bình chọn đang mở, trang chủ luân phiên hiển thị banner nhà sách và banner bình chọn. Chọn **Tham gia ngay** để đến cuộc thi. Có thể vuốt ngang, chọn từng banner hoặc tạm dừng. Khi cuộc thi kết thúc, banner bình chọn tự ẩn và kết quả vẫn xem được ở **Bình chọn**.

Mở **Bình chọn** tại `/binh-chon`. Khách vãng lai xem được sơ đồ, số phiếu và kết quả. Đăng nhập tài khoản khách hàng để chọn một sách cho mỗi cặp ở vòng đang mở. Khách có thể bình chọn ở cả hai nhánh. Mỗi lựa chọn được lưu ngay và không thể đổi. Admin chỉ điều hành.

- Đọc sơ đồ từ hai mép vào giữa. Mỗi lá là một sách có ảnh sản phẩm, tên và số phiếu. Nếu chưa có ảnh, Shop dùng bìa minh họa theo tên sách.
- Bấm vào lá để đến đúng cặp. Dùng nút **Bình chọn** bên dưới sách để gửi phiếu. Trái tim đánh dấu sách mình đã chọn.
- Khi chốt vòng, nét đậm đi từ sách thắng đến vị trí tiếp theo. Đỏ là nhánh A, xanh là nhánh B. Cuốn thắng chung kết nằm giữa sơ đồ. Có thể xem lại từng vòng.
- Trên màn hình nhỏ, cuộn sơ đồ hoặc bấm **Nhánh A**, **Chung kết**, **Nhánh B**. Nút **Thu gọn** giúp xem danh sách cặp nhanh hơn.

Shop và Admin hiển thị cuộc bình chọn mới nhất. Khi cuộc mới bắt đầu, kết quả cũ vẫn được lưu trong cơ sở dữ liệu.

## Cài đặt

**Cài mới** theo [hướng dẫn cơ sở dữ liệu](ONLINE_DATABASE_SETUP.md). Hai tệp `database/script.sql` và `database/sql_objects.sql` đã có phần bình chọn.

**Nâng cấp BookHub đang sử dụng** trên nhánh `feature/bookhub-online`

1. Sao lưu cơ sở dữ liệu trước khi nâng cấp. Dùng tệp `BookHub_BinhChon_NangCap.sql` đi kèm bản tải hoặc tạo từ thư mục gốc dự án bằng lệnh sau.

   ```powershell
   python -m scripts.export_book_vote_upgrade BookHub_BinhChon_NangCap.sql
   ```

2. Chạy [nâng cấp nhóm sản phẩm](PRODUCT_GROUPS.md#nâng-cấp-cơ-sở-dữ-liệu-đang-dùng) nếu cơ sở dữ liệu chưa có nhóm. Mở SSMS bằng tài khoản quản trị, chọn đúng `CSDLQLNHASACH`, rồi chạy toàn bộ tệp nâng cấp trong một cửa sổ mới. Tệp thêm ba bảng nếu chưa có, cập nhật view, thủ tục và quyền. Tránh chạy bộ cài mới trên cơ sở dữ liệu đang dùng.
3. Build lại Admin và Shop, khởi động lại backend theo [README](../README.md). Có thể dùng `.\start.ps1` trong PowerShell tại thư mục gốc sau khi thiết lập môi trường.
4. Kiểm tra bằng hai phiên trình duyệt. Trong Admin, tạo cuộc bình chọn sáu cuốn. Trong Shop, bỏ phiếu cả hai nhánh. Chốt vòng ở Admin, kiểm tra bốn sách vào bán kết và nét đậm trên sơ đồ. Xem lại vòng trước để kiểm tra các phiếu đã lưu.

## Vận hành và dữ liệu

- Backend chạy bằng `python -m backend` kiểm tra hạn mỗi 30 giây. Khi tải dữ liệu, API cũng kiểm tra hạn theo giờ UTC của SQL Server. Giao diện hiển thị giờ Việt Nam và tự cập nhật sau tối đa khoảng 20 giây khi đang mở trang. Sau thời gian ngừng máy, vòng quá hạn được chốt một lần và vòng mới có đủ 24 giờ.
- API quản lý dùng `/api/v1/book-vote`, `/books` và `/next` bên dưới đường dẫn đó. API khách hàng dùng `/api/v1/storefront/book-vote`. Lệnh bỏ phiếu xác định khách từ phiên Shop và yêu cầu mã CSRF.
- `BINH_CHON_SACH` lưu cuộc bình chọn, vòng và hạn. `CAP_BINH_CHON` lưu các cặp và sách thắng. Khóa chính của `PHIEU_BINH_CHON` chỉ cho phép một phiếu theo cuộc, vòng, cặp và khách hàng.
- Khi chốt vòng, giao dịch khóa cuộc bình chọn và kiểm tra lại vòng hiện tại. Nếu hai quản lý thao tác đồng thời, hoặc quản lý chốt đúng lúc đến hạn, hệ thống chỉ chuyển một vòng.
