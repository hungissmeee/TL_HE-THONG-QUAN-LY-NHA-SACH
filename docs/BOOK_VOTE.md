# Bình chọn sách yêu thích

## Tạo cuộc bình chọn

1. Đăng nhập Admin bằng tài khoản quản lý hoặc `admin`. Chọn **Bán hàng → Bình chọn sách**.
2. Đặt tên và chọn **2, 4, 8, 16, 32…** cuốn khác nhau. Mỗi lần tăng gấp đôi số sách sẽ thêm một vòng. Có thể tìm theo tên, tác giả hoặc mã. Danh sách chỉ lấy sách đang hiển thị trên Shop, chưa bị xóa và có giá bán dương.
3. Dùng mũi tên để đổi thứ tự hoặc chọn **Xáo trộn**. Xem trước các cặp ở hai nhánh. Khi có tám cuốn, bốn cuốn đầu thuộc nhánh A và bốn cuốn sau thuộc nhánh B. Hai cuốn đứng cạnh nhau trong mỗi nhánh gặp nhau ở tứ kết. Hai sách thắng ở mỗi nhánh gặp nhau tại bán kết. Mỗi nhánh đưa một sách vào chung kết.
4. Mặc định, hệ thống chốt vòng sau 24 giờ tính từ lúc mở. Bỏ chọn **Tự động chốt sau 24 giờ mỗi vòng** nếu muốn quản lý tự chuyển tất cả các vòng.
5. Chọn **Mở bình chọn trên Shop** để khóa danh sách và mở đồng thời mọi cặp của vòng đầu. Mỗi thời điểm chỉ có một cuộc bình chọn đang diễn ra.
6. Xem số phiếu và dùng **Chuyển vòng tiếp theo** để chốt sớm hoặc chuyển vòng thủ công. Sau khi xác nhận, cả hai nhánh cùng chuyển vòng. Vòng cuối có nút **Chốt chung kết**. Vòng đã chốt không mở lại được.

Mọi sách đều có đối thủ ngay từ vòng đầu. Với hai sách, cuộc bình chọn bắt đầu ngay ở chung kết. Với sáu sách, nút mở bình chọn bị khóa và Admin gợi ý chọn thêm hai cuốn để đủ tám hoặc bỏ hai cuốn để còn bốn. Nếu hai sách bằng phiếu, kể cả 0–0, SQL Server bốc thăm một lần khi chốt và lưu kết quả.

## Hủy hoặc ẩn cuộc bình chọn

- Khi cuộc thi đang diễn ra, chọn **Hủy bình chọn → Xác nhận hủy** để dừng nhận phiếu và ẩn cuộc thi khỏi Shop. Lịch sử Admin ghi **Đã hủy**, giữ số phiếu và các vòng đã chốt. Cuộc thi bị hủy không có quán quân.
- Khi đã có quán quân, chọn **Kết thúc bình chọn → Xác nhận kết thúc** để ẩn kết quả khỏi cả trang bình chọn và lịch sử Shop. Admin vẫn xem được quán quân, số phiếu và thời điểm chốt chung kết ban đầu. Để ẩn một cuộc cũ, mở cuộc đó trong **Lịch sử bình chọn** của Admin rồi chọn **Kết thúc bình chọn**.

Cả hai thao tác đều cần xác nhận và không thể hoàn tác. Sau khi hủy hoặc ẩn cuộc thi mới nhất, trang bình chọn sẽ chờ cuộc mới. Chỉ các cuộc chưa bị ẩn mới xuất hiện trong lịch sử Shop.

## Nhóm sản phẩm

Quản lý tạo [nhóm sản phẩm](PRODUCT_GROUPS.md) trong **Quản lý kho → Nhóm sản phẩm**. Mỗi nhóm có một vị trí trong danh sách chọn sách dự thi. Hệ thống ưu tiên sách có dấu sao. Nếu sản phẩm đại diện không phải sách hoặc đang bị ẩn, hệ thống lấy sách đủ điều kiện đầu tiên theo thứ tự trong nhóm. Tìm theo tên nhóm hoặc tên, mã của một cuốn đều có thể thấy nhóm. Sách chưa thuộc nhóm được chọn độc lập, kể cả khi tên có số tập.

Danh sách xếp theo thứ tự số tự nhiên, ví dụ tập 2 đứng trước tập 10. Thay đổi nhóm không xóa các cặp đấu hay phiếu đã lưu.

## Tham gia trên Shop

Khi có cuộc bình chọn đang mở, trang chủ hiển thị banner bình chọn đầu tiên, sau đó luân phiên với banner giới thiệu nhà sách. Chọn **Tham gia ngay** để đến cuộc thi. Có thể vuốt ngang, chọn từng banner hoặc tạm dừng. Sau khi chốt chung kết, banner tự ẩn. Khách vẫn xem được kết quả ở **Bình chọn** cho đến khi quản lý chọn **Kết thúc bình chọn**.

Mở **Bình chọn** tại `/binh-chon`. Khách vãng lai xem được sơ đồ, số phiếu và kết quả. Đăng nhập tài khoản khách hàng để chọn một sách cho mỗi cặp ở vòng đang mở. Khách có thể bình chọn ở cả hai nhánh. Mỗi lựa chọn được lưu ngay và không thể đổi. Admin chỉ điều hành.

- Đọc sơ đồ từ hai mép vào giữa. Mỗi lá là một sách có ảnh sản phẩm, tên và số phiếu. Nếu chưa có ảnh, Shop dùng bìa minh họa theo tên sách.
- Bấm vào lá để đến đúng cặp. Dùng nút **Bình chọn** bên dưới sách để gửi phiếu. Trái tim đánh dấu sách mình đã chọn.
- Khi chốt vòng, nét đậm đi từ sách thắng đến vị trí tiếp theo. Đỏ là nhánh A, xanh là nhánh B. Cuốn thắng chung kết nằm giữa sơ đồ. Có thể xem lại từng vòng.
- Lăn chuột trên sơ đồ hoặc dùng nút **−** và **+** để thu phóng. Bấm vào số phần trăm để về 100%, hoặc chọn **Vừa khung** để xem toàn bộ sơ đồ.
- Khi sơ đồ lớn hơn khung, giữ chuột trái và kéo hoặc vuốt trên màn hình cảm ứng. Có thể kéo ngay trên bìa sách. Dùng **Nhánh A**, **Chung kết**, **Nhánh B** để đến nhanh từng vị trí. Nút **Thu gọn** giúp xem danh sách cặp nhanh hơn.

## Xem lại các vòng và kết quả

Trong **Bán hàng → Bình chọn sách** của Admin hoặc **Bình chọn** của Shop, bấm **Lịch sử bình chọn**. Danh sách hiển thị các cuộc đã kết thúc, mới nhất trước, cùng ngày giờ bắt đầu và kết thúc theo giờ Việt Nam. Mỗi trang có tối đa 10 cuộc.

Chọn một cuộc để xem quán quân, sau đó chọn vòng để xem giờ mở, giờ chốt, các cặp đấu, số phiếu và sách thắng. Khách đăng nhập còn thấy lựa chọn của mình. Với cuộc đang diễn ra, xem các vòng đã chốt ngay trên trang chính.

Các cuộc tạo trước khi nâng cấp giữ nguyên cặp đấu, kể cả sách được miễn vòng đầu, phiếu và kết quả. Ngày tạo cuộc là ngày bắt đầu vòng đầu tiên. Những vòng cũ thiếu thời điểm bắt đầu sẽ hiển thị **Chưa có dữ liệu**. Hệ thống ghi thời điểm thực tế cho các vòng mở sau khi nâng cấp.

## Cài đặt

**Cài mới** theo [hướng dẫn cơ sở dữ liệu](ONLINE_DATABASE_SETUP.md). Hai tệp `database/script.sql` và `database/sql_objects.sql` đã có phần bình chọn.

**Nâng cấp BookHub đang sử dụng** trên nhánh `feature/bookhub-online`

1. Dừng ứng dụng và sao lưu cơ sở dữ liệu trước khi nâng cấp. Kể cả khi đã có lịch sử bình chọn, hãy chạy bản nâng cấp mới để hỗ trợ hủy và ẩn kết quả. Dùng tệp `BookHub_BinhChon_HuyVaKetThuc.sql` đi kèm bản tải hoặc tạo từ thư mục gốc dự án đã cập nhật bằng lệnh sau.

   ```powershell
   python -m scripts.export_book_vote_upgrade BookHub_BinhChon_HuyVaKetThuc.sql
   ```

2. Chạy [nâng cấp nhóm sản phẩm](PRODUCT_GROUPS.md#nâng-cấp-cơ-sở-dữ-liệu-đang-dùng) nếu cơ sở dữ liệu chưa có nhóm. Mở SSMS bằng tài khoản quản trị, chọn đúng `CSDLQLNHASACH`, rồi chạy toàn bộ tệp nâng cấp trong một cửa sổ mới. Tệp bổ sung các bảng còn thiếu, cập nhật view, thủ tục và quyền. Tránh chạy bộ cài mới trên cơ sở dữ liệu đang dùng.
3. Build lại Admin và Shop, khởi động lại backend theo [README](../README.md). Có thể dùng `.\start.ps1` trong PowerShell tại thư mục gốc sau khi thiết lập môi trường.
4. Trên máy thử nghiệm, chọn sáu cuốn để kiểm tra nút mở bị khóa, sau đó chọn thêm hai cuốn để mở bình chọn. Trong Shop, bỏ phiếu ở cả hai nhánh. Chốt vòng ở Admin, kiểm tra bốn sách vào bán kết và nét đậm trên sơ đồ. Chốt các vòng còn lại rồi mở **Lịch sử bình chọn** để kiểm tra thời gian và kết quả.

## Vận hành và dữ liệu

- Backend chạy bằng `python -m backend` kiểm tra hạn mỗi 30 giây. Khi tải dữ liệu, API cũng kiểm tra hạn theo giờ UTC của SQL Server. Giao diện hiển thị giờ Việt Nam và tự cập nhật sau tối đa khoảng 20 giây khi đang mở trang. Sau thời gian ngừng máy, vòng quá hạn được chốt một lần và vòng mới có đủ 24 giờ.
- API quản lý dùng `/api/v1/book-vote` cùng các đường dẫn con `/books`, `/next`, `/cancel` và `/close`. Gửi `POST /cancel` khi cuộc thi đang mở hoặc `POST /close` sau khi chốt chung kết, kèm `game_id` và `round`. API khách hàng dùng `/api/v1/storefront/book-vote`. Lệnh bỏ phiếu xác định khách từ phiên Shop và yêu cầu mã CSRF.
- Hai API có thêm `GET /history` để liệt kê các cuộc đã kết thúc và `GET /history/{game_id}` để xem kết quả. Dùng `?before=` với mã cuối trang để lấy trang tiếp theo.
- `BINH_CHON_SACH` lưu ngày tạo, vòng hiện tại, hạn và thời điểm chốt chung kết hoặc hủy. `CACH_DONG` có giá trị `HUY` khi hủy, `DONG` khi ẩn kết quả và `NULL` khi còn công khai. `VONG_BINH_CHON` lưu thời điểm bắt đầu của từng vòng theo UTC. Thời điểm chốt một vòng cũng là thời điểm mở vòng kế tiếp. `CAP_BINH_CHON` lưu các cặp và sách thắng. Khóa chính của `PHIEU_BINH_CHON` chỉ cho phép một phiếu theo cuộc, vòng, cặp và khách hàng.
- Khi chốt vòng, giao dịch khóa cuộc bình chọn và kiểm tra lại vòng hiện tại. Nếu hai quản lý thao tác đồng thời, hoặc quản lý chốt đúng lúc đến hạn, hệ thống chỉ chuyển một vòng.
