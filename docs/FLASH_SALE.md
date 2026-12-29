# Hội viên, hàng tồn, giảm theo % và Flash Sale

## Cập nhật hệ thống

**Từ PR #20 đến #23**, chạy [BookHub-GopKhachHang.sql](../BookHub-GopKhachHang.sql) theo [hướng dẫn chạy thử và gộp hồ sơ](COUNTER.md#nâng-cấp). Tệp giữ mã tại quầy và đã bao gồm trang Khách hàng.

Nếu chưa nâng cấp lên PR #22, chạy thêm [BookHub-BoGioiHan.sql](../BookHub-BoGioiHan.sql) sau các tệp nâng cấp tương ứng và trước khi khởi động API mới.

**Từ PR #18 hoặc #19** hoặc đã cập nhật riêng thứ tự nhãn, dừng API, sao lưu CSDL và chọn `CSDLQLNHASACH` trong SSMS. Chạy [BookHub-XuatKhoVaHoiVien.sql](../BookHub-XuatKhoVaHoiVien.sql) trước khi triển khai API, Admin và Shop. Tệp bao gồm thứ tự nhãn, [phiếu xuất, hội viên tại quầy và trang Khách hàng](COUNTER.md). Các ngoại lệ đang dùng được giữ nguyên.

**Từ bản PR #17** đã có Flash Sale, nhóm sản phẩm và báo cáo giao hàng, thực hiện các bước sau.

1. Tạm dừng API, sao lưu CSDL và giữ bản sao thư mục `runtime/shop/` để đối chiếu các lựa chọn cũ.
2. Trong SSMS, chọn `CSDLQLNHASACH` bằng tài khoản quản trị và chạy toàn bộ [BookHub-NhanVaHoiVien.sql](../BookHub-NhanVaHoiVien.sql). Tệp tạo bảng ngoại lệ, bổ sung phạm vi hạng voucher và cập nhật các view, thủ tục cùng phân quyền liên quan. Bản này đã bao gồm thứ tự nhãn mới. Có thể chạy lại mà vẫn giữ các ngoại lệ.
3. Chạy tiếp [BookHub-XuatKhoVaHoiVien.sql](../BookHub-XuatKhoVaHoiVien.sql).
4. Triển khai cùng phiên bản FastAPI, Admin và Shop. Kiểm tra **Nhãn Shop**, thẻ hội viên và một voucher giới hạn hạng trước khi mở bán.

Bản mới đọc trực tiếp chứng từ trong SQL Server. Danh sách chọn tay trong `trending.json` và số bán cũ trong `counter.json` không được nhập tự động. Nếu muốn giữ một lựa chọn cũ, đặt ngoại lệ trong **Nhãn Shop**.

**Bản cũ hơn** cần có [nhóm sản phẩm](PRODUCT_GROUPS.md#nâng-cấp-cơ-sở-dữ-liệu-đang-dùng) với cột `THANH_VIEN_NHOM.LA_DAI_DIEN`, [Flash Sale](../BookHub-FlashSale.sql) với cột `CHUONG_TRINH_KM.HANG_TOI_THIEU` và view báo cáo `vw_DonGiaoBaoCao`. Hoàn tất các bước nâng cấp còn thiếu đến bản PR #17 trước khi chạy tệp trên.

**Cài mới** chỉ dùng `database/script.sql` rồi `database/sql_objects.sql` theo README. Không chạy script cài mới trên cơ sở dữ liệu đang dùng.

## Nhãn sản phẩm trên Shop

Vào **Admin → Quản lý kho → Sản phẩm → Nhãn Shop** bằng tài khoản Quản lý hoặc Admin. Chọn một trong hai thẻ để xem số liệu theo thứ tự hệ thống tự xét.

- **Xu hướng** xếp lần nhập gần nhất lên trước. Phiếu nhập còn hiệu lực có số lượng dương trong 30 ngày qua được tính, kể cả nhập bổ sung.
- **Phổ biến** xếp theo số lượng bán ròng trong 30 ngày qua. Tối đa 10 sản phẩm đứng đầu, mỗi sản phẩm bán ít nhất 5 đơn vị, được tự động gắn nhãn. Shop tính đơn đã giao và thu tiền, loại đơn đã trả hoặc hoàn tiền. Tại quầy chỉ tính hóa đơn còn hiệu lực và trừ số lượng trả lấy tiền.
- Mỗi nhóm chiếm một vị trí. Hệ thống lấy ngày nhập gần nhất và cộng số bán của các phiên bản đang hiển thị. Ngoại lệ của sản phẩm lẻ tạm ngừng hiệu lực khi sản phẩm vào nhóm.

Tìm theo tên hoặc mã, lọc **Đang hiện** hoặc **Ngoại lệ**. Chọn **Luôn hiện**, **Luôn ẩn** hoặc **Tự động** độc lập cho từng nhãn rồi bấm **Lưu thay đổi**. Ngoại lệ áp dụng sau khi xếp hạng. Đặt cả hai nhãn về **Tự động** để xóa ngoại lệ.

Khách có thể kết hợp các nhãn trong **Bộ lọc → Lọc nhanh**. Chế độ mặc định **Nổi bật** sắp xếp toàn bộ kết quả trước khi phân trang theo thứ tự **Flash Sale → Xu hướng → Phổ biến → sản phẩm còn lại**. Sản phẩm có nhiều nhãn chỉ xuất hiện một lần.

- Trong **Xu hướng**, lần nhập gần nhất đứng đầu, kể cả nhập bổ sung. Sản phẩm có cả hai nhãn vẫn xếp theo ngày nhập. Nếu trùng thời điểm nhập, sản phẩm có thêm nhãn Phổ biến được ưu tiên. Hàng được gắn nhãn thủ công nhưng chưa có phiếu nhập hợp lệ đứng cuối nhóm này.
- Trong **Phổ biến**, sản phẩm bán ròng nhiều nhất trong 30 ngày qua đứng đầu. Khi chỉ lọc Phổ biến, Shop xếp cả sản phẩm có hai nhãn theo số bán, vẫn ưu tiên Flash Sale.
- Khi các tiêu chí bằng nhau, Shop dùng ngày cập nhật mới nhất rồi mã sản phẩm để giữ thứ tự ổn định. Khách có thể chọn sắp xếp riêng theo giá, mức giảm hoặc tên.

Mỗi lần tải hiển thị tối đa 24 sản phẩm. Nút **Xem thêm sản phẩm** chỉ hiện khi còn kết quả. Nếu thứ tự giữa các trang thay đổi do nhập hàng hoặc bán hàng, Shop kiểm tra lại phần danh sách đã tải để tránh lặp hoặc bỏ sót sản phẩm.

## Chọn cách giảm giá sản phẩm

Vào **Admin → Bán hàng → Khuyến mãi → Thêm khuyến mãi**. Cả hai hình thức đều chọn sản phẩm đang hiển thị trên Shop, nhập MAKM, tỷ lệ và thời gian bắt đầu, kết thúc theo giờ Việt Nam. Mặc định **Mọi tuổi tồn** cho phép chọn cả hàng mới, hàng chưa có lịch sử nhập và hàng lâu năm.

Trong **Khuyến mãi**, nhấn tiêu đề **Loại khuyến mãi** để sắp xếp theo phạm vi áp dụng. Nhãn **Sắp diễn ra** có nền xanh biển nhạt.

Trong **Sản phẩm**, cột **MAKM**, ô tìm kiếm và bộ lọc khuyến mãi chỉ dùng mã đang giảm giá trên Shop. Chương trình chưa bắt đầu, đã kết thúc hoặc đã ngừng áp dụng hiển thị dấu **—**. Khi sản phẩm được giảm giá trở lại, danh sách hiển thị mã và giá Shop đang có hiệu lực. Trang kiểm tra lại khi đến hạn, khi quay lại thẻ trình duyệt và mỗi phút trong lúc mở danh sách.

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

Mở **Tài khoản** để xem số đơn, tiền hàng, hai thanh tiến độ và ưu đãi của hạng hiện tại. Hệ thống xét **đồng thời cả hai mốc** từ ngày 01/01 đến 31/12 theo giờ Việt Nam và tính lại từ đầu vào năm mới.

| Hạng | Số đơn tối thiểu | Chi tiêu tối thiểu |
| --- | ---: | ---: |
| Đồng | 0 | 0 đ |
| Bạc | 5 | 1.000.000 đ |
| Vàng | 15 | 3.000.000 đ |
| Kim cương | 75 | 15.000.000 đ |

Với [hóa đơn tại quầy](COUNTER.md#hội-viên-tại-quầy), ngày lập quyết định năm ghi nhận. Hóa đơn cần gắn hội viên và còn tiền hàng sau khi trừ khuyến mãi và hoàn tiền.

Ngày giao thành công quyết định năm ghi nhận đơn Shop đã thu tiền. Chi tiêu là tiền hàng sau giảm, không gồm phí giao. Hệ thống loại đơn đã kiểm nhận trả hoặc có hoàn tiền. Ví dụ, 15 đơn với 2.900.000 đ vẫn ở hạng Bạc và còn thiếu 100.000 đ để lên Vàng.

Quản lý có thể [chọn nhiều hạng cho từng voucher Shop](VOUCHERS.md#chọn-hạng-hội-viên). Máy chủ kiểm tra hạng khi xem ưu đãi, nhập mã, báo giá và tạo đơn.

**Trung tâm báo cáo → Shop và tại quầy → Hội viên Shop và tại quầy** cho phép tìm theo mã, họ tên và hạng. Mở **Biểu đồ** để chọn cách nhóm, chỉ tiêu và số nhóm hiển thị. Dữ liệu bao gồm toàn bộ kết quả đã áp dụng bộ lọc, kể cả các trang chưa mở. Tệp Excel giữ đủ các dòng của bảng.
