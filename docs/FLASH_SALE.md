# Hội viên, hàng tồn, giảm trực tiếp và Flash Sale

## Cập nhật hệ thống

Áp dụng cho BookHub Online từ bản `34cd953` đã hợp nhất thanh toán Shop và tại quầy. Sao lưu cơ sở dữ liệu, tạm ngừng ghi đơn rồi chạy lần lượt trong SSMS bằng tài khoản quản trị SQL Server.

1. Chạy [BookHub-FlashSale.sql](../BookHub-FlashSale.sql) để thêm cột, khóa ngoại, chỉ mục và điều kiện hợp lệ. Mặc định hàng cũ chưa gắn mã, voucher cũ giữ phạm vi khách hàng hiện có.
2. Chạy toàn bộ [database/sql_objects.sql](../database/sql_objects.sql) cùng phiên bản để cập nhật view, thủ tục và phân quyền.
3. Triển khai lại FastAPI, bản build Admin và Shop cùng phiên bản. Kiểm tra trên dữ liệu thử trước khi mở bán.

Khi cài mới, chỉ dùng `database/script.sql` rồi `database/sql_objects.sql` theo README. Không chạy script cài mới trên cơ sở dữ liệu đang dùng.

## Chọn cách giảm giá sản phẩm

Vào **Admin → Bán hàng → Khuyến mãi → Thêm khuyến mãi**. Cả hai hình thức đều chọn sản phẩm đang hiển thị trên Shop, nhập MAKM, tỷ lệ và thời gian bắt đầu, kết thúc theo giờ Việt Nam. Mặc định **Mọi tuổi tồn** cho phép chọn cả hàng mới, hàng chưa có lịch sử nhập và hàng lâu năm.

- **Shop · Giảm trực tiếp trên sản phẩm** gắn nhãn **Tiết kiệm** trên ảnh, tính bằng giá gốc trừ giá mới. Trong danh mục, giá mới màu xanh nằm trên giá gốc gạch ngang và tỷ lệ giảm. Ở trang chi tiết, giỏ hàng và khi thanh toán, khách thấy giá gốc và giá mới mà không kèm tỷ lệ.
- **Shop · Flash Sale tự động** đưa tối đa 12 nhóm sản phẩm còn hàng lên đầu trang chủ. Đồng hồ đếm ngược đến ưu đãi kết thúc gần nhất theo giờ Việt Nam. Từng sản phẩm có nhãn phần trăm ở góc ảnh và giá sau giảm màu đỏ. Khách bấm **Xem tất cả** để duyệt tiếp. Khu này kiểm tra lại mỗi phút và ẩn ưu đãi hết giờ.

Thanh dưới giá Flash Sale thể hiện số lượng đã đặt chia cho tổng số đã đặt và còn có thể mua, tính riêng theo mã sản phẩm và chương trình. Hệ thống tính từ khi xác nhận đơn, loại đơn đã hủy, trả hàng hoặc hoàn tiền. Thanh hiển thị **Đang mở bán** khi chưa có đơn xác nhận, **Đã đặt** kèm số lượng khi có đơn và **Đang bán chạy** khi lượng đã đặt bằng hoặc lớn hơn lượng còn có thể mua.

Vẫn có thể tạo voucher theo mặt hàng, toàn đơn, phí giao hàng và các chương trình tại quầy như trước. Voucher theo mặt hàng cần khách chọn hoặc nhập mã. Giá giảm trực tiếp áp dụng tự động.

## Ví dụ xử lý hàng tồn

1. Trong **Trung tâm báo cáo → Hàng hóa / Kho → Tuổi tồn kho**, chọn **Từ 1 năm** hoặc **Từ 2 năm**. Cột **SL cần xử lý** tính theo ngưỡng đã chọn. Giá vốn cần xử lý bằng lượng này nhân giá nhập hiện tại. Dùng **Tất cả** để kiểm tra cả hàng thiếu lịch sử.
2. Kiểm tra mã hàng, số tồn, khả năng bán trên Shop, giá vốn và MAKM đang gắn. Admin hoặc Quản lý mở **Bán hàng → Khuyến mãi → Thêm khuyến mãi → Shop · Giảm trực tiếp trên sản phẩm**. Nhập tên, mã, phần trăm giảm và giờ bắt đầu, kết thúc theo giờ Việt Nam.
3. Chọn cùng ngưỡng tuổi tồn, lọc tiếp theo lượng tồn, thể loại, tác giả, nhà xuất bản hoặc thương hiệu. Chọn từng sản phẩm hoặc áp dụng cho toàn bộ kết quả lọc. Kiểm tra **Xem đã chọn** và cảnh báo bán dưới giá nhập trước khi lưu.
4. Trong **Sản phẩm**, lọc theo **Đang giảm trực tiếp** hoặc **Đang Flash Sale** hoặc tìm MAKM. Xem **Giảm trực tiếp và Flash Sale** để đối chiếu lượng bán, tiền giảm tự động và tiền giảm bằng voucher theo ngày giao thành công.

Hệ thống ước tính lô còn lại theo nguyên tắc nhập trước, xuất trước. Ví dụ còn 20 cuốn, các lần nhập từ mới đến cũ lần lượt có 5 cuốn dưới 1 năm, 6 cuốn từ 1 đến dưới 2 năm và 14 cuốn từ 2 năm. Ước tính 15 cuốn tồn từ 1 năm, trong đó 9 cuốn từ 2 năm. Bỏ phiếu đã hủy hoặc có ngày nhập trong tương lai. Phần vượt lịch sử nhập được ghi **Chưa rõ tuổi**. Ngưỡng dùng ngày kỷ niệm theo lịch Việt Nam.

**Lưu ý** Cơ sở dữ liệu theo dõi tồn theo mã sản phẩm. Khi chọn một mã, mọi đơn vị của mã đó trên Shop đều được giảm, kể cả lô mới. Thao tác này không tự xóa hàng hoặc trừ kho. Nhân viên cần rà lại hàng tồn trước khi xác nhận.

## Hai lớp giảm giá

- `SAN_PHAM.MAKM` gắn một chương trình giảm trực tiếp hoặc Flash Sale với mỗi sản phẩm. Không cho ghi đè mã khác đang chạy hoặc đã lên lịch. Khi hết hạn hoặc ngừng, giá tự trở về giá bán và có thể gắn mã mới. Khách không thể dùng MAKM của hai hình thức tự động làm voucher. Giá bán tại quầy giữ nguyên.
- Tiền giảm được làm tròn đến đồng cho từng đơn vị. Shop xét ngưỡng voucher trên tiền hàng sau giảm trực tiếp hoặc Flash Sale. Một đơn có thể chứa nhiều sản phẩm với các chương trình khác nhau và dùng thêm một voucher riêng, kể cả voucher vận chuyển.
- Ví dụ hai cuốn giá 100.000 đ/cuốn giảm trực tiếp 20% còn 160.000 đ. Voucher toàn đơn 10% giảm thêm 16.000 đ. Tiền hàng còn 144.000 đ, phí giao tính riêng.
- Máy chủ kiểm tra lại giá khi đặt hàng. Nếu giá đổi, khách cần xem lại giỏ và báo giá mới. Đơn lưu `MAKM_SP`, `GIA_GOC` và `DONGIA` sau giảm trực tiếp hoặc Flash Sale trên từng dòng. `DON_HANG_ONLINE.MAKM` và `TIEN_GIAM` từng dòng dành riêng cho voucher. Khi đã có đơn, có thể ngừng chương trình tự động hoặc đổi tên mà vẫn giữ giá của đơn cũ.

## Hạng và ưu đãi hội viên

Mỗi tài khoản Shop hoạt động có một thẻ tại **Tài khoản**. Điểm bằng phần nguyên của tổng tiền hàng hợp lệ chia 10.000. Tiền hàng tính sau hai lớp ưu đãi, loại phí giao, đơn chưa thu tiền, chưa giao hoặc đã kiểm nhận trả. Điểm được tính lại từ chứng từ, dùng để xét hạng. Hạng Đồng từ 0 điểm, Bạc từ 100 điểm và Vàng từ 300 điểm.

Trong các loại voucher riêng của Shop, đặt **Hạng hội viên tối thiểu** để giới hạn người dùng. Máy chủ kiểm tra hạng tài khoản khi xem ưu đãi, báo giá và tạo đơn. Khách vãng lai vẫn được giá Flash Sale và có thể dùng voucher không giới hạn hội viên.

**Trung tâm báo cáo → Shop và tại quầy → Hội viên Shop** cho phép tìm theo mã, họ tên và hạng. Mở **Biểu đồ** để chọn cách nhóm, chỉ tiêu và số nhóm hiển thị. Dữ liệu bao gồm toàn bộ kết quả đã áp dụng bộ lọc, kể cả các trang chưa mở. Tệp Excel giữ đủ các dòng của bảng.
