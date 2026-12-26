# Hội viên, hàng tồn, giảm theo % và Flash Sale

## Cập nhật hệ thống

Áp dụng cho BookHub Online từ bản `34cd953` đã hợp nhất thanh toán Shop và tại quầy. Sao lưu cơ sở dữ liệu, tạm ngừng ghi đơn rồi chạy lần lượt trong SSMS bằng tài khoản quản trị SQL Server.

1. Chạy [BookHub-FlashSale.sql](../BookHub-FlashSale.sql) để thêm cột, khóa ngoại, chỉ mục và điều kiện hợp lệ. Mặc định hàng cũ chưa gắn mã, voucher cũ giữ phạm vi khách hàng hiện có.
2. Chạy toàn bộ [database/sql_objects.sql](../database/sql_objects.sql) cùng phiên bản để cập nhật view, thủ tục và phân quyền.
3. Triển khai lại FastAPI, bản build Admin và Shop cùng phiên bản. Kiểm tra trên dữ liệu thử trước khi mở bán.

Khi cài mới, chỉ dùng `database/script.sql` rồi `database/sql_objects.sql` theo README. Không chạy script cài mới trên cơ sở dữ liệu đang dùng.

## Nhãn sản phẩm trên Shop

Với hệ thống đã có Flash Sale và nhóm sản phẩm, phần nhãn chỉ cần cập nhật API và hai giao diện. Không cần chạy thêm SQL.

- **Xu hướng** do Quản lý hoặc admin chọn ở **Quản lý kho → Sản phẩm → Xu hướng**. Danh sách mặc định xếp năm mới nhất trước. Sách dùng năm xuất bản đã nhập. Sản phẩm khác dùng phần năm của ngày sản xuất. Mục thiếu năm nằm cuối danh sách dù sắp xếp theo chiều nào.
- Tích sản phẩm rồi bấm **Lưu thay đổi**. Để gỡ nhãn, mở **Đã chọn**, bỏ tích và lưu. Lựa chọn giữ nguyên qua các lần sửa giá, thay năm hoặc khởi động lại. Sản phẩm bị ẩn không hiển thị trên Shop. Một nhóm nhận nhãn khi có ít nhất một phiên bản đang hiển thị được chọn.
- **Bán chạy** tự động dành cho tối đa 10 sản phẩm bán nhiều nhất trong 30 ngày gần đây, tối thiểu 5 đơn vị. Mỗi nhóm tính một vị trí theo tổng lượng bán của các phiên bản đang hiển thị. Đơn online cần giao thành công và đã thu tiền, loại đơn đã trả hoặc hoàn tiền. Hóa đơn tại quầy cần còn hiệu lực và được trừ số lượng trả lấy tiền.
- Khách có thể kết hợp các nhãn trong **Bộ lọc → Lọc nhanh**. Thứ tự mặc định đưa Flash Sale còn hiệu lực lên trước khi phân trang. Nếu khách chọn sắp xếp theo giá, tên hoặc mức giảm, Shop giữ lựa chọn đó.

### Lưu dữ liệu trên máy chủ

Giữ thư mục riêng `runtime/shop/` của backend khi cập nhật mã. Sao lưu `trending.json` cùng cấu hình nhà sách. Tệp này lưu danh sách mã đã chọn và phiên bản để tránh ghi đè khi hai quản lý cùng sửa. Các tiến trình API của cùng một nhà sách phải dùng chung thư mục có quyền đọc và ghi. Không đưa thư mục này vào phần tệp công khai của web.

Tài khoản Shop không có quyền đọc hóa đơn tại quầy. Backend dùng phiên nhân viên có quyền để cập nhật `counter.json` khi mở hoặc làm mới **Tổng quan → Sắp hết**, khi lập, hủy hóa đơn, nhận kết quả thanh toán tại quầy và xử lý đổi trả. Tệp chỉ lưu thời điểm, mã sản phẩm và số lượng. Sau lần cài đầu hoặc khôi phục dữ liệu, quản lý mở **Tổng quan** để đồng bộ số bán tại quầy. Khi chưa có bộ đệm, nhãn Bán chạy chỉ tính các đơn online. Số liệu quá 30 ngày tự hết hiệu lực.

## Chọn cách giảm giá sản phẩm

Vào **Admin → Bán hàng → Khuyến mãi → Thêm khuyến mãi**. Cả hai hình thức đều chọn sản phẩm đang hiển thị trên Shop, nhập MAKM, tỷ lệ và thời gian bắt đầu, kết thúc theo giờ Việt Nam. Mặc định **Mọi tuổi tồn** cho phép chọn cả hàng mới, hàng chưa có lịch sử nhập và hàng lâu năm.

- **Shop · Giảm tự động theo %** gắn nhãn **Tiết kiệm** trên ảnh, tính bằng giá gốc trừ giá mới. Thẻ sản phẩm dùng màu đỏ của Shop cho nhãn và giá bán, kèm giá gốc gạch ngang cùng tỷ lệ giảm. Trang chi tiết, giỏ hàng, thanh toán và đơn đã đặt hiển thị mức giảm của từng món, ví dụ **Giảm 25%** khi giá từ 245.000 đ còn 183.750 đ. Nếu đơn có nhiều mức giảm, phần tổng chỉ ghi số tiền được giảm trên sản phẩm.
- **Shop · Flash Sale tự động** hiển thị tối đa 12 nhóm sản phẩm còn hàng ngay dưới banner trang chủ. Đồng hồ đếm ngược đến ưu đãi kết thúc gần nhất theo giờ Việt Nam. Từng sản phẩm có nhãn phần trăm ở góc ảnh và giá sau giảm màu đỏ. Khách bấm **Xem tất cả** để duyệt tiếp. Khu này kiểm tra lại mỗi phút và ẩn ưu đãi hết giờ.

Thanh **Đã bán** dưới mỗi giá Flash Sale hiển thị số lượng sản phẩm đã giao và thu tiền theo đúng mã hàng và mã chương trình, kể cả khi số lượng bằng 0. Không tính đơn hủy, trả hàng hoặc hoàn tiền. Phần tô màu bằng số lượng đã bán chia cho tổng số đã bán và số còn có thể mua.

Vẫn có thể tạo voucher theo mặt hàng, toàn đơn, phí giao hàng và các chương trình tại quầy như trước. Voucher theo mặt hàng cần khách chọn hoặc nhập mã. Giá giảm theo % được áp dụng tự động.

## Ví dụ xử lý hàng tồn

1. Trong **Trung tâm báo cáo → Hàng hóa / Kho → Tuổi tồn kho**, chọn **Từ 1 năm** hoặc **Từ 2 năm**. Cột **SL cần xử lý** tính theo ngưỡng đã chọn. Giá vốn cần xử lý bằng lượng này nhân giá nhập hiện tại. Dùng **Tất cả** để kiểm tra cả hàng thiếu lịch sử.
2. Kiểm tra mã hàng, số tồn, khả năng bán trên Shop, giá vốn và MAKM đang gắn. Admin hoặc Quản lý mở **Bán hàng → Khuyến mãi → Thêm khuyến mãi → Shop · Giảm tự động theo %**. Nhập tên, mã, phần trăm giảm và giờ bắt đầu, kết thúc theo giờ Việt Nam.
3. Chọn cùng ngưỡng tuổi tồn, lọc tiếp theo lượng tồn, thể loại, tác giả, nhà xuất bản hoặc thương hiệu. Chọn từng sản phẩm hoặc áp dụng cho toàn bộ kết quả lọc. Kiểm tra **Xem đã chọn** và cảnh báo bán dưới giá nhập trước khi lưu.
4. Trong **Sản phẩm**, lọc theo **Đang giảm theo %** hoặc **Đang Flash Sale** hoặc tìm MAKM. Xem **Giảm theo % và Flash Sale** để đối chiếu lượng bán, tiền giảm tự động và tiền giảm bằng voucher theo ngày giao thành công.

Hệ thống ước tính lô còn lại theo nguyên tắc nhập trước, xuất trước. Ví dụ còn 20 cuốn, các lần nhập từ mới đến cũ lần lượt có 5 cuốn dưới 1 năm, 6 cuốn từ 1 đến dưới 2 năm và 14 cuốn từ 2 năm. Ước tính 15 cuốn tồn từ 1 năm, trong đó 9 cuốn từ 2 năm. Bỏ phiếu đã hủy hoặc có ngày nhập trong tương lai. Phần vượt lịch sử nhập được ghi **Chưa rõ tuổi**. Ngưỡng dùng ngày kỷ niệm theo lịch Việt Nam.

**Lưu ý** Cơ sở dữ liệu theo dõi tồn theo mã sản phẩm. Khi chọn một mã, mọi đơn vị của mã đó trên Shop đều được giảm, kể cả lô mới. Thao tác này không tự xóa hàng hoặc trừ kho. Nhân viên cần rà lại hàng tồn trước khi xác nhận.

## Hai lớp giảm giá

- `SAN_PHAM.MAKM` gắn một chương trình giảm theo % hoặc Flash Sale với mỗi sản phẩm. Không cho ghi đè mã khác đang chạy hoặc đã lên lịch. Khi hết hạn hoặc ngừng, giá tự trở về giá bán và có thể gắn mã mới. Khách không thể dùng MAKM của hai hình thức tự động làm voucher. Giá bán tại quầy giữ nguyên.
- Tiền giảm được làm tròn đến đồng cho từng đơn vị. Shop xét ngưỡng voucher trên tiền hàng sau giảm theo % hoặc Flash Sale. Một đơn có thể chứa nhiều sản phẩm với các chương trình khác nhau và dùng thêm một voucher riêng, kể cả voucher vận chuyển.
- Ví dụ hai cuốn giá 100.000 đ/cuốn giảm 20% còn 160.000 đ. Voucher toàn đơn 10% giảm thêm 16.000 đ. Tiền hàng còn 144.000 đ, phí giao tính riêng.
- Máy chủ kiểm tra lại giá khi đặt hàng. Nếu giá đổi, khách cần xem lại giỏ và báo giá mới. Đơn lưu `MAKM_SP`, `GIA_GOC` và `DONGIA` sau giảm theo % hoặc Flash Sale trên từng dòng. `DON_HANG_ONLINE.MAKM` và `TIEN_GIAM` từng dòng dành riêng cho voucher. Khi đã có đơn, có thể ngừng chương trình tự động hoặc đổi tên mà vẫn giữ giá của đơn cũ.

## Hạng và ưu đãi hội viên

Mỗi tài khoản Shop hoạt động có một thẻ tại **Tài khoản**. Điểm bằng phần nguyên của tổng tiền hàng hợp lệ chia 10.000. Tiền hàng tính sau hai lớp ưu đãi, loại phí giao, đơn chưa thu tiền, chưa giao hoặc đã kiểm nhận trả. Điểm được tính lại từ chứng từ, dùng để xét hạng. Hạng Đồng từ 0 điểm, Bạc từ 100 điểm và Vàng từ 300 điểm.

Trong các loại voucher riêng của Shop, đặt **Hạng hội viên tối thiểu** để giới hạn người dùng. Máy chủ kiểm tra hạng tài khoản khi xem ưu đãi, báo giá và tạo đơn. Khách vãng lai vẫn được giá Flash Sale và có thể dùng voucher không giới hạn hội viên.

**Trung tâm báo cáo → Shop và tại quầy → Hội viên Shop** cho phép tìm theo mã, họ tên và hạng. Mở **Biểu đồ** để chọn cách nhóm, chỉ tiêu và số nhóm hiển thị. Dữ liệu bao gồm toàn bộ kết quả đã áp dụng bộ lọc, kể cả các trang chưa mở. Tệp Excel giữ đủ các dòng của bảng.
