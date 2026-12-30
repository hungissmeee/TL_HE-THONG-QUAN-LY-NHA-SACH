# Khuyến mãi tại quầy và voucher Shop

[Giảm theo % và Flash Sale](FLASH_SALE.md) tự giảm giá trên từng sản phẩm Shop theo `SAN_PHAM.MAKM`. Giá sau giảm theo % hoặc Flash Sale là cơ sở xét ngưỡng và tính voucher. Các voucher riêng của Shop có thể giới hạn theo hạng hội viên.

Mỗi hóa đơn tại quầy hoặc đơn Shop dùng tối đa **một mã do khách chọn**, kể cả mã miễn phí giao hàng. Tại quầy, gõ hoặc chọn mã trong ô **Khuyến mãi** khi lập hóa đơn. Trên Shop, khách chọn mã trong giỏ hoặc nhập tại bước thanh toán. **Thay mã** tính lại đơn với mã mới. **Bỏ mã** gỡ voucher và giữ giá ưu đãi sản phẩm còn hiệu lực.

## Phiếu giấy tại quầy

Chọn **Tại quầy · Toàn hóa đơn** rồi bấm **Tạo mã phiếu giấy** để sinh mã bắt đầu bằng `PHIEU-`. Nhập tỷ lệ giảm, thời gian và tiền hàng tối thiểu rồi lưu. Mở chi tiết khuyến mãi, bấm **Tải mã vạch để in phiếu**. Ảnh PNG dùng Code 128 và chứa đúng mã của chương trình. Khi in, giữ khoảng trắng hai đầu và tránh kéo dãn hình.

Mã có tiền tố này không hiện trong **Chọn mã** ở hóa đơn. Thu ngân quét hoặc nhập đúng mã. Ai có mã đều có thể dùng lại trong thời gian áp dụng, không ràng buộc hội viên. Mỗi hóa đơn dùng một mã. Kiểm tra ngưỡng trên giá trị hàng trước giảm. Các mã thông thường tại quầy hoặc cả hai kênh cũng có thể in mã vạch.

## Chọn phạm vi

Vào **Admin → Bán hàng → Khuyến mãi → Thêm khuyến mãi** bằng tài khoản Quản lý hoặc Admin.

| Phạm vi | Tại quầy | Shop |
| --- | --- | --- |
| Tại quầy · Toàn hóa đơn | Giảm % toàn hóa đơn | Không áp dụng |
| Shop · Giảm tự động theo % | Không áp dụng | Tự giảm % trên từng sản phẩm đã chọn, cho phép dùng thêm một voucher. |
| Shop · Flash Sale tự động | Không áp dụng | Tự giảm % và giới thiệu hàng còn bán tại khu Flash Sale trên trang chủ, cho phép dùng thêm một voucher. |
| Shop · Toàn đơn | Không áp dụng | Giảm % toàn bộ tiền hàng |
| Shop · Theo mặt hàng | Không áp dụng | Giảm % hoặc số đồng cố định cho từng đơn vị đủ điều kiện |
| Shop · Phí vận chuyển | Không áp dụng | Giảm từ 0,01% đến 100% phí GHN, có thể giới hạn số tiền |
| Cả hai kênh · Toàn đơn | Giảm % toàn hóa đơn | Cùng tỷ lệ giảm trên toàn bộ tiền hàng |

Nhập **Mã khuyến mãi** cho mọi phạm vi. Mã có 3–32 ký tự gồm chữ cái Latin không dấu, số, dấu gạch ngang hoặc gạch dưới. Hệ thống đổi chữ thường thành chữ hoa và kiểm tra trùng trên tất cả chương trình, kể cả mã đã ngừng. Mỗi chương trình có duy nhất mã này. Ví dụ, tạo một chương trình **Cả hai kênh** với mã `SACH15` để dùng cùng mã ở quầy và Shop. Thời gian hiệu lực tính theo giờ Việt Nam.

Mặc định danh sách hiển thị cả chương trình **Ngừng áp dụng**. Trạng thái **Đã kết thúc** có màu đỏ. Bỏ tích **Hiện cả khuyến mãi đã ngừng áp dụng** để ẩn các chương trình đã ngừng.

## Chọn hạng hội viên

Với voucher riêng của Shop dành cho toàn đơn, mặt hàng hoặc phí vận chuyển, dùng các nút trong **Ai được xem và dùng voucher?**

- Chọn một hay nhiều [hạng](FLASH_SALE.md#hạng-và-ưu-đãi-hội-viên). Ví dụ, chọn Đồng và Vàng chỉ cho hai hạng này xem và dùng mã. Chọn cả bốn hạng nếu muốn giới hạn cho khách đã đăng nhập. **Mọi khách hàng** bao gồm cả khách vãng lai.
- Bật **Công khai trong kho voucher Shop** để người đủ điều kiện thấy mã trong kho voucher. Mã giới hạn hạng còn xuất hiện trong **Tài khoản → Ưu đãi của tôi**. Khi tắt công khai, khách cần tự nhập mã và vẫn phải đúng hạng.
- Voucher cũ đặt hạng tối thiểu tiếp tục áp dụng cho hạng đó và mọi hạng cao hơn, kể cả Kim cương.

## Đặt giá trị đơn tối thiểu

Nhập **Giá trị đơn tối thiểu (đ)** khi tạo hoặc sửa chương trình chưa dùng. Để trống hoặc nhập 0 nếu không giới hạn. Với mọi phạm vi, hệ thống xét tổng tiền hàng trước giảm, đã gồm VAT và chưa tính phí giao. Với voucher mặt hàng, toàn bộ giỏ được tính để xét ngưỡng, chỉ những món đã chọn được giảm.

Ví dụ, mã giảm 10% cho sách với ngưỡng 300.000 đ. Giỏ chỉ có 250.000 đ sách thì Shop báo mua thêm 50.000 đ. Nếu khách thêm bút giá 50.000 đ, đơn vừa đủ ngưỡng. Khách được giảm 25.000 đ và trả 275.000 đ tiền hàng cộng phí giao.

## Kiểm soát chi phí của mã Shop

Các hạn mức sau áp dụng cho ba phạm vi riêng của Shop. Để trống hoặc nhập 0 cho giới hạn không cần dùng. Mã tại quầy và mã chung hai kênh giảm theo tỷ lệ trên toàn đơn.

| Trường | Ví dụ | Quy tắc |
| --- | ---: | --- |
| Giảm tối đa mỗi đơn | 60.000 đ | Với mã giảm 15%, đơn 500.000 đ chỉ giảm 60.000 đ. Phí giao tính riêng. |
| Tổng số lượt dùng | 100 | Một đơn dùng một lượt, bất kể số lượng sách. Hạn mức áp dụng cho toàn bộ khách hàng của chương trình. |
| Ngân sách chương trình | 3.000.000 đ | Nếu còn 40.000 đ và đơn đủ điều kiện giảm 60.000 đ thì khách vẫn được giảm đủ 60.000 đ. Quản lý thấy đã chi 3.020.000 đ, còn 0 đ và vượt 20.000 đ. Đơn tiếp theo bị chặn. |
| Lượt mỗi tài khoản | 1 | Khách phải đăng nhập. Mỗi tài khoản chỉ dùng được một lần cho mã này. |
| Số lượng tối thiểu | 3 | Đếm các sản phẩm đủ điều kiện. Với giảm toàn đơn hoặc phí giao, đếm mọi sản phẩm trong giỏ. |

Khi tổng giảm vượt trần, Shop phân bổ trần theo tỷ lệ tiền giảm ban đầu của các dòng đủ điều kiện. Ví dụ, hai dòng được giảm 40.000 đ và 10.000 đ, trần 30.000 đ thì thực giảm 24.000 đ và 6.000 đ. Hệ thống chia đến đồng nguyên rồi ưu tiên phần dư lớn hơn. Nếu bằng nhau, ưu tiên mã sản phẩm theo thứ tự tăng dần. Chỉ mặt hàng có tiền giảm thực tế dương bị khóa.

**Khi nào tính lượt?** Báo giá chưa giữ lượt. Khi nhiều đơn tranh phần ngân sách cuối, hệ thống kiểm tra lần lượt trong giao dịch đặt hàng. Chỉ một đơn có thể tiêu hết hoặc vượt phần còn lại. Gửi lại cùng yêu cầu đặt hàng không tạo thêm lượt. Đơn đang chờ đã tính vào hạn mức. Đơn chuyển sang **Đã hủy** trả lại lượt chung, lượt tài khoản và số tiền đã giảm. Shop tính lại số dư từ các đơn chưa hủy, chỉ mở lại khi còn tiền và còn lượt. Chứng từ đã hủy vẫn khóa điều kiện và các mặt hàng đã giảm.

**Đối chiếu kết quả.** Hạn mức tính suốt chương trình. Báo cáo [Hiệu quả voucher Shop](REPORTS.md) tính lãi theo các đơn đặt trong kỳ đã giao thành công. Vì vậy, ngân sách đã dùng có thể lớn hơn tổng tiền giảm hiển thị trong báo cáo.

## Giảm cho một nhóm rồi đổi riêng từng món

1. Chọn **Shop · Theo mặt hàng**, nhập tên, mã và thời gian áp dụng.
2. Có thể chọn đồng thời danh mục, thể loại, tác giả và nhà xuất bản để lọc sách. Với sản phẩm khác, chọn thương hiệu. Chuyển giữa hai nhóm sẽ bỏ các điều kiện không phù hợp. Tìm thêm theo tên, mã hàng, ISBN hay mã vạch. **Xóa bộ lọc** giữ nguyên lựa chọn và mức giảm đã đặt cho từng mặt hàng.
3. Chọn % hoặc đ/món và bấm **Áp dụng cho … kết quả**. Nút này cập nhật toàn bộ kết quả lọc, kể cả các dòng chưa hiện trên màn hình. Có thể tích riêng từng món.
4. Lọc tiếp nhóm khác rồi áp dụng. Sản phẩm thuộc nhiều nhóm chỉ có một mức giảm, lần chỉnh cuối cùng được giữ. Bấm **Xem đã chọn** để rà lại giá sau giảm, điều chỉnh từng dòng và kiểm tra cảnh báo giá dưới giá nhập.
5. Bấm **Tạo khuyến mãi**. Danh sách được chốt theo sản phẩm tại lúc lưu. Khi có đầu sách mới, mở chi tiết chương trình để thêm. Thao tác này giữ nguyên các đơn đã đặt.

Giảm phần trăm trên tiền hàng tại Shop phải lớn hơn 0 và nhỏ hơn 100. Mức giảm cố định phải là số đồng nguyên dương và nhỏ hơn giá bán một đơn vị. Mức giảm theo dòng được làm tròn đến đồng. Với giảm toàn đơn, tổng tiền phân bổ cho các dòng luôn bằng mức giảm tính trên cả giỏ.

## Mua theo số lượng và mua đủ bộ

Với **Shop · Theo mặt hàng**, số lượng tối thiểu chỉ tính những món được chọn. Chẳng hạn, mua ba cuốn trong danh sách được giảm 10% thì hai cuốn kèm một cây bút ngoài danh sách chưa đủ điều kiện.

Bật **Chỉ giảm khi mua đủ bộ** và chọn ít nhất hai mã sản phẩm. Một bộ gồm một cuốn của mỗi tập đã chọn. Giỏ có ba cuốn tập 1 và hai cuốn tập 2 thì có hai bộ đủ. Chỉ bốn cuốn thuộc hai bộ được giảm. Cuốn tập 1 dư giữ nguyên giá. Đặt số lượng tối thiểu bằng 4 để yêu cầu ít nhất hai bộ như vậy.

## Kho voucher và phí vận chuyển

- Tích **Công khai trong kho voucher Shop** khi tạo hoặc sửa mã chưa dùng. Mặc định các mã riêng và mã cũ được giữ kín. Khách biết mã riêng vẫn có thể nhập trực tiếp ở bước thanh toán.
- Trong giỏ hàng hoặc ở bước thanh toán, bấm **Chọn voucher**. Biểu tượng xe tải chỉ ưu đãi vận chuyển. Sau khi xác nhận, giỏ hàng và trang thanh toán chỉ hiển thị thông tin của mã đã chọn.
- Bấm **Điều kiện** để xem phạm vi, hạn dùng và các mặt hàng áp dụng. Mã chưa đủ điều kiện có biểu tượng khóa và lý do bên dưới. Khi có giới hạn theo tài khoản, khách đã đăng nhập thấy số lượt cá nhân còn lại và số lượt đã dùng.
- Mỗi thẻ hiển thị đầy đủ tên chương trình và mã voucher. Khi bấm chọn, thẻ có dấu tích, viền xanh và nhãn **Đã chọn**. Tên và mã cũng hiện dưới danh sách và trên nút **Đổi voucher** sau khi xác nhận.
- Bấm **Đồng ý** để xác nhận. Bấm **Đổi voucher** để chọn mã khác. Trong màn hình chọn, bấm lại mã hoặc **Bỏ mã** rồi **Đồng ý** để gỡ. Nút quay lại hoặc phím Escape giữ nguyên lựa chọn trước khi mở.
- Mỗi sản phẩm được giảm có thành tiền gốc gạch ngang, thành tiền mới và số tiền giảm. Mã vận chuyển hiển thị phí gốc và phí sau giảm ở mục **Phương thức vận chuyển**. Khi có báo giá, thanh cuối trang hiển thị **Tổng thanh toán** và số tiền **Tiết kiệm** cạnh nút đặt hàng.
- Đổi mã, địa chỉ hoặc giỏ sẽ lấy báo giá mới. Khách kiểm tra tổng cuối trước khi đặt.
- Để miễn phí giao, chọn **Shop · Phí vận chuyển**, nhập 100% và để trống trần giảm. Muốn hỗ trợ tối đa 20.000 đ, đặt trần 20.000 đ. Nếu GHN tính 21.800 đ thì khách trả 1.800 đ tiền giao. Số tiền COD hoặc VNPay chỉ gồm tiền hàng và phí khách thực trả.

## Quyền sửa sau khi tạo

| Tình trạng | Thao tác của Quản lý và Admin |
| --- | --- |
| Chưa có hóa đơn hoặc đơn Shop dùng chương trình | **Sửa khuyến mãi** cho phép đổi tên, mã, phạm vi, ngày giờ, ngưỡng, tỷ lệ, hạn mức, trạng thái công khai và mặt hàng. Có thể ngừng chương trình. |
| Đã dùng mã giảm toàn đơn hoặc phí vận chuyển | Chỉ **Đổi tên**. Áp dụng chung cho hai kênh nếu mã dùng chung. |
| Đã dùng mã theo mặt hàng | Đổi tên và **Điều chỉnh mặt hàng**. Những sản phẩm đã được giảm bằng mã này giữ nguyên mức giảm và không thể bỏ. Vẫn có thể thêm, chỉnh hoặc bỏ các sản phẩm khác. |
| Đã ngừng | Chỉ xem lại. |

Một đơn Shop được tính từ lúc đặt thành công. Hóa đơn hoặc đơn Shop đã hủy vẫn là chứng từ lịch sử. Khi lọc theo danh mục, thể loại hoặc nhóm khác, thao tác hàng loạt bỏ qua từng món đã khóa. Một cuốn sách thuộc nhiều nhóm vẫn có chung trạng thái khóa. Sản phẩm có trong đơn mà không được giảm bằng mã đó vẫn có thể thêm vào chương trình. Nếu khách dùng mã khi quản lý đang mở biểu mẫu, hệ thống kiểm tra lại lúc lưu và từ chối thay đổi xung đột.

## Ví dụ đối chiếu

Giỏ có hai cuốn sách giá 100.000 đ/cuốn và một cây bút 12.000 đ. Phí giao là 21.800 đ.

| Lựa chọn | Tiền giảm | Cần thanh toán |
| --- | ---: | ---: |
| Không dùng mã | 0 đ | 233.800 đ |
| Mã giảm 20% riêng sách | 40.000 đ | 193.800 đ |
| Thay bằng mã giảm 10% toàn đơn | 21.200 đ | 212.600 đ |
| Thay bằng mã miễn phí giao | 21.800 đ | 212.000 đ |

Khi đổi giỏ, địa chỉ hoặc mã, Shop lấy lại báo giá. Nếu mã đã dừng hoặc mức giảm thay đổi trước khi đặt, khách cần kiểm tra lại tổng tiền. Chi tiết đơn lưu số tiền giảm từng dòng. Xem kết quả tại **Trung tâm báo cáo → Shop và tại quầy → Hiệu quả voucher Shop**. Quầy vẫn có mẫu **Hiệu quả khuyến mãi** riêng.

## Đánh giá và hướng điều chỉnh

Khi theo dõi hiệu quả, so sánh số lượt dùng và lãi gộp trên mỗi đơn đã giao. Tách phần hỗ trợ phí giao khi đánh giá tổng chi phí. Chênh lệch với nhóm không dùng mã có thể đến từ cơ cấu sản phẩm trong giỏ.

Các ví dụ sau lấy từ trang công khai của nhà sách. Điều kiện từng đợt có thể thay đổi. Bảng chỉ so sánh những gì khách hàng có thể quan sát được.

| Mô hình tham khảo | BookHub hiện có | Hướng phát triển |
| --- | --- | --- |
| [Phương Nam có danh mục sách Saigonbook và Zenbook giảm 10%](https://nhasachphuongnam.com/collections/11-11-31-12-danh-muc-saigonbook-zenbook-giam-10) với giá cũ và giá sau giảm | Quản lý đã chọn được nhóm, đặt mức chung và chỉnh từng cuốn. Khách nhập mã tại thanh toán. | Tạo trang sách đủ điều kiện. Hiển thị giá dự kiến kèm mã và ngưỡng để khách hiểu khi nào được giảm. |
| [FAHASA có kho mã giảm giá](https://www.fahasa.com/ma-giam-gia-hot) | Khách có thể chọn mã công khai hoặc nhập mã riêng. | Đo tỷ lệ sử dụng voucher và tỷ lệ hoàn tất thanh toán. |
| [Phương Nam nêu mức hỗ trợ vận chuyển tối đa 29.000 đ cho đơn từ 400.000 đ](https://nhasachphuongnam.com/pages/phuong-thuc-van-chuyen) và [loại trừ phiếu quà tặng](https://nhasachphuongnam.com/pages/chinh-sach-ban-hang) | Có thể tạo mã giảm 100% phí giao với ngưỡng 400.000 đ và trần 29.000 đ. | Xem xét danh sách mặt hàng loại trừ khỏi ngưỡng. |
| [Nhã Nam bán bộ hai sách Pháp y Sue Black](https://nhanam.vn/combo-phap-y-sue-black-bao-cao-phap-y-loi-khai-cua-xuong) | Có thể yêu cầu đủ bộ và giảm theo từng cuốn. | Đo số bộ đã bán và số cuốn trong đơn đã giao. |
