# Hội viên, hàng tồn, giảm theo % và Flash Sale

## Cập nhật hệ thống

Áp dụng cho BookHub Online từ bản `34cd953` đã hợp nhất thanh toán Shop và tại quầy. Sao lưu cơ sở dữ liệu, tạm ngừng ghi đơn rồi chạy lần lượt trong SSMS bằng tài khoản quản trị SQL Server.

1. Chạy [BookHub-FlashSale.sql](../BookHub-FlashSale.sql) để thêm cột, khóa ngoại, chỉ mục và điều kiện hợp lệ. Mặc định hàng cũ chưa gắn mã, voucher cũ giữ phạm vi khách hàng hiện có.
2. Cài [nhãn sản phẩm trên Shop](#nhãn-sản-phẩm-trên-shop) nếu chưa có bảng `RA_MAT_SHOP`.
3. Chạy toàn bộ [database/sql_objects.sql](../database/sql_objects.sql) cùng phiên bản để cập nhật view, thủ tục và phân quyền.
4. Triển khai lại FastAPI, bản build Admin và Shop cùng phiên bản. Kiểm tra trên dữ liệu thử trước khi mở bán.

Khi cài mới, chỉ dùng `database/script.sql` rồi `database/sql_objects.sql` theo README. Không chạy script cài mới trên cơ sở dữ liệu đang dùng.

## Nhãn sản phẩm trên Shop

Với CSDL đã có Flash Sale, nhóm sản phẩm và báo cáo đơn đã giao, chỉ cần nâng cấp nhãn một lần. Từ thư mục gốc của dự án, tạo tệp SQL nếu chưa có sẵn.

```powershell
python -m scripts.export_shop_highlights_upgrade BookHub-NhanSanPham.sql
```

Dừng API, sao lưu dữ liệu rồi chọn `CSDLQLNHASACH` trong một cửa sổ SSMS mới. Chạy toàn bộ `BookHub-NhanSanPham.sql` bằng tài khoản quản trị trước khi khởi động lại backend và hai giao diện. Tệp chạy lại được và giữ ngày ra mắt đã lưu.

- **Xu hướng** áp dụng trong 30 ngày kể từ lần đầu sản phẩm có giá lớn hơn 0 và hiển thị trên Shop. Sửa giá, sửa mô tả hoặc ẩn rồi hiện lại không đặt lại ngày. Hàng đã hiển thị hoặc đã có đơn online trước khi nâng cấp có ngày chưa rõ, nên chưa nhận nhãn. Nếu có hồ sơ ra mắt, quản trị viên có thể bổ sung mốc UTC đã xác minh vào `dbo.RA_MAT_SHOP.NGAY_UTC`.
- **Bán chạy** dành cho tối đa 10 sản phẩm có số lượng bán cao nhất trong 30 ngày gần nhất và đã bán ít nhất 5 đơn vị. Tại quầy, tính từ ngày lập hóa đơn còn hiệu lực, trừ số lượng đã trả lấy tiền. Online, tính từ ngày giao thành công của đơn đã thu tiền, loại đơn đã trả hoặc hoàn tiền.
- Mỗi nhóm tính một vị trí theo tổng số bán của các phiên bản đang hiển thị. Nhóm chỉ nhận **Xu hướng** nếu tất cả phiên bản đang hiển thị đều mới. Hai nhãn có thể xuất hiện cùng lúc. Lọc theo nhãn không tính lại thứ hạng theo trang hoặc từ khóa.

Khách có thể kết hợp các nút trong **Bộ lọc → Lọc nhanh** rồi bấm **Áp dụng**. Danh sách mặc định đưa sản phẩm và nhóm có Flash Sale đang hiệu lực lên trước, sau đó xếp theo ngày cập nhật. Khi khách chọn giá, mức giảm hoặc tên, Shop sắp xếp theo lựa chọn đó.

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
