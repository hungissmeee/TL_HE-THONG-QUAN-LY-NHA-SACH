# Khuyến mãi tại quầy và voucher Shop

Mỗi hóa đơn tại quầy hoặc đơn Shop dùng tối đa **một** chương trình. Tại quầy, nhân viên chọn chương trình giảm theo phần trăm trên toàn hóa đơn như trước. Trên Shop, khách nhập một mã ở bước thanh toán. **Thay mã** sẽ tính lại đơn với mã mới. **Bỏ mã** đưa tiền hàng về giá gốc. Phí vận chuyển được tính riêng.

## Chọn phạm vi

Vào **Admin → Bán hàng → Khuyến mãi → Thêm khuyến mãi** bằng tài khoản Quản lý hoặc Admin.

| Phạm vi | Tại quầy | Shop |
| --- | --- | --- |
| Tại quầy · Toàn hóa đơn | Giảm % toàn hóa đơn | Không áp dụng |
| Shop · Toàn đơn | Không áp dụng | Giảm % toàn bộ tiền hàng |
| Shop · Theo mặt hàng | Không áp dụng | Giảm % hoặc số đồng cố định cho mỗi đơn vị của sản phẩm đã chọn |
| Cả hai kênh · Toàn đơn | Giảm % toàn hóa đơn | Cùng tỷ lệ giảm trên toàn bộ tiền hàng |

Mã Shop có 3–32 ký tự gồm chữ cái Latin không dấu, số, dấu gạch ngang hoặc gạch dưới. Ví dụ `SACH15`. Mã này khác mã quản lý chương trình do hệ thống sinh. Giờ hiệu lực là giờ Việt Nam. Khi nâng cấp, các mã đã tạo giữ nguyên phạm vi, điều kiện và tiền giảm. Chương trình từ phiên bản chỉ bán tại quầy vẫn áp dụng tại quầy.

## Đặt giá trị đơn tối thiểu

Nhập **Giá trị đơn tối thiểu (đ)** khi tạo hoặc sửa chương trình chưa dùng. Để trống hoặc nhập 0 nếu không giới hạn. Điều kiện áp dụng cho cả bốn phạm vi. Hệ thống xét tổng tiền hàng trước giảm, đã gồm VAT và chưa tính phí giao. Với voucher mặt hàng, toàn bộ giỏ được tính để xét ngưỡng, chỉ những món đã chọn được giảm.

Ví dụ, mã giảm 10% cho sách với ngưỡng 300.000 đ. Giỏ chỉ có 250.000 đ sách thì Shop báo mua thêm 50.000 đ. Nếu khách thêm bút giá 50.000 đ, đơn vừa đủ ngưỡng. Khách được giảm 25.000 đ và trả 275.000 đ tiền hàng cộng phí giao.

## Kiểm soát chi phí của mã Shop

Chọn **Shop · Toàn đơn** hoặc **Shop · Theo mặt hàng**. Trong **Hạn mức voucher Shop**, có thể đặt riêng ba giới hạn. Để trống hoặc nhập 0 cho giới hạn không cần dùng. Mã tại quầy và mã chung hai kênh vẫn giảm theo tỷ lệ trên toàn đơn.

| Trường | Ví dụ | Quy tắc |
| --- | ---: | --- |
| Giảm tối đa mỗi đơn | 60.000 đ | Với mã giảm 15%, đơn 500.000 đ chỉ giảm 60.000 đ. Phí giao tính riêng. |
| Tổng số lượt dùng | 100 | Một đơn dùng một lượt, bất kể số lượng sách. Hạn mức áp dụng cho toàn bộ khách hàng của chương trình. |
| Ngân sách chương trình | 3.000.000 đ | Trừ đúng số tiền giảm sau khi áp trần. Nếu còn 40.000 đ trong khi đơn cần giảm 60.000 đ, Shop báo khách chọn mã khác hoặc bỏ mã. Đơn cần giảm 40.000 đ vẫn dùng được nếu còn lượt. |

Khi tổng giảm vượt trần, Shop phân bổ trần theo tỷ lệ tiền giảm ban đầu của các dòng đủ điều kiện. Ví dụ, hai dòng được giảm 40.000 đ và 10.000 đ, trần 30.000 đ thì thực giảm 24.000 đ và 6.000 đ. Hệ thống chia đến đồng nguyên rồi ưu tiên phần dư lớn hơn. Nếu bằng nhau, ưu tiên mã sản phẩm theo thứ tự tăng dần. Chỉ mặt hàng có tiền giảm thực tế dương bị khóa.

**Khi nào tính lượt?** Báo giá chưa giữ lượt. Shop kiểm tra lại khi đặt và chỉ ghi nhận nếu đơn được lưu thành công. Gửi lại cùng yêu cầu đặt hàng không tạo thêm lượt. Có thể xem lượt và ngân sách đã dùng trong chi tiết khuyến mãi. Hai số này tính cả đơn đang chờ xử lý. Chỉ khi trạng thái chuyển sang **Đã hủy** thì lượt và ngân sách của đơn được giải phóng. Chứng từ đó vẫn khóa điều kiện và mặt hàng đã giảm.

**Đối chiếu kết quả.** Hạn mức tính suốt chương trình. Báo cáo [Hiệu quả voucher Shop](REPORTS.md) tính lãi theo các đơn đặt trong kỳ đã giao thành công. Vì vậy, ngân sách đã dùng có thể lớn hơn tổng tiền giảm hiển thị trong báo cáo.

## Giảm cho một nhóm rồi đổi riêng từng món

1. Chọn **Shop · Theo mặt hàng**, nhập tên, mã và thời gian áp dụng.
2. Lọc theo danh mục, thể loại, tác giả, nhà xuất bản hoặc thương hiệu. Có thể tìm thêm theo tên, mã hàng, ISBN hay mã vạch.
3. Chọn % hoặc đ/món và bấm **Áp dụng cho … kết quả**. Nút này cập nhật toàn bộ kết quả lọc, kể cả các dòng chưa hiện trên màn hình. Có thể tích riêng từng món.
4. Lọc tiếp nhóm khác rồi áp dụng. Sản phẩm thuộc nhiều nhóm chỉ có một mức giảm, lần chỉnh cuối cùng được giữ. Bấm **Xem đã chọn** để rà lại giá sau giảm, điều chỉnh từng dòng và kiểm tra cảnh báo giá dưới giá nhập.
5. Bấm **Tạo khuyến mãi**. Danh sách được chốt theo sản phẩm tại lúc lưu. Khi có đầu sách mới, mở chi tiết chương trình để thêm. Thao tác này giữ nguyên các đơn đã đặt.

Giảm phần trăm trên Shop phải lớn hơn 0 và nhỏ hơn 100. Mức giảm cố định phải là số đồng nguyên dương và nhỏ hơn giá bán một đơn vị. Mức giảm theo dòng được làm tròn đến đồng. Với giảm toàn đơn, tổng tiền phân bổ cho các dòng luôn bằng mức giảm tính trên cả giỏ.

## Quyền sửa sau khi tạo

| Tình trạng | Thao tác của Quản lý và Admin |
| --- | --- |
| Chưa có hóa đơn hoặc đơn Shop dùng chương trình | **Sửa khuyến mãi** cho phép đổi tên, mã Shop, phạm vi, ngày giờ, ngưỡng, tỷ lệ, hạn mức và mặt hàng. Có thể ngừng chương trình. |
| Đã dùng mã giảm toàn đơn | Chỉ **Đổi tên**. Áp dụng chung cho hai kênh nếu mã dùng chung. |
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

Khi đổi giỏ, địa chỉ hoặc mã, Shop lấy lại báo giá. Nếu mã đã dừng hoặc mức giảm thay đổi trước khi đặt, khách cần kiểm tra lại tổng tiền. Chi tiết đơn lưu số tiền giảm từng dòng. Xem kết quả tại **Trung tâm báo cáo → Shop và tại quầy → Hiệu quả voucher Shop**. Quầy vẫn có mẫu **Hiệu quả khuyến mãi** riêng.

## Đánh giá và hướng điều chỉnh

**BookHub phù hợp với nhà sách bán tại quầy và online, đặc biệt khi mỗi đơn chỉ được dùng một mã.** Quản lý có thể chọn cả thể loại rồi chỉnh riêng từng cuốn, đặt ngưỡng giỏ hàng, kiểm soát ngân sách mã Shop và đối chiếu lãi gộp. Với chiến dịch quảng bá rộng, khách vẫn phải biết mã trước khi thanh toán và một khách có thể dùng nhiều lượt qua nhiều đơn. Nên giải quyết hai điểm này trước khi mở rộng sang khuyến mãi theo bộ.

Các ví dụ sau lấy từ trang công khai của nhà sách. Điều kiện từng đợt có thể thay đổi. Bảng chỉ so sánh những gì khách hàng có thể quan sát được.

| Mô hình tham khảo | BookHub hiện có | Hướng phát triển |
| --- | --- | --- |
| [Phương Nam có danh mục sách Saigonbook và Zenbook giảm 10%](https://nhasachphuongnam.com/collections/11-11-31-12-danh-muc-saigonbook-zenbook-giam-10) với giá cũ và giá sau giảm | Quản lý đã chọn được nhóm, đặt mức chung và chỉnh từng cuốn. Khách nhập mã tại thanh toán. | Tạo trang sách đủ điều kiện. Hiển thị giá dự kiến kèm mã và ngưỡng để khách hiểu khi nào được giảm. |
| [FAHASA có kho mã giảm giá](https://www.fahasa.com/ma-giam-gia-hot) | Shop cho nhập, thay hoặc bỏ một mã. | Cho phép công khai một số mã. Trong giỏ, xếp các mã đủ điều kiện theo tiền tiết kiệm, cho khách chọn **một** mã và giữ kín các mã riêng. |
| [Phương Nam nêu mức hỗ trợ vận chuyển tối đa 29.000 đ cho đơn từ 400.000 đ](https://nhasachphuongnam.com/pages/phuong-thuc-van-chuyen) và [loại trừ phiếu quà tặng](https://nhasachphuongnam.com/pages/chinh-sach-ban-hang) | Có ngưỡng tiền hàng và trần giảm tiền hàng cho mã riêng của Shop. Phí giao luôn tính riêng. Có thể bỏ sản phẩm khỏi danh sách của mã theo món. | Thêm danh sách loại trừ cho mã toàn đơn và tùy chọn mã hỗ trợ giao hàng. Nếu triển khai mã phí giao, vẫn giữ giới hạn một mã cho mỗi đơn Shop. |
| [Nhã Nam bán bộ hai sách Pháp y Sue Black](https://nhanam.vn/combo-phap-y-sue-black-bao-cao-phap-y-loi-khai-cua-xuong) | Chọn hai sách trong cùng mã sẽ giảm từng cuốn độc lập. | Thêm điều kiện mua đủ bộ hoặc đủ số lượng trên Shop. Quy định cách chia tiền giảm cho từng cuốn khi trả một phần. |

### Thứ tự đề xuất

1. **Giới hạn lượt theo tài khoản và ghi nhật ký thay đổi.** Ưu tiên mã dành cho thành viên nếu mỗi người chỉ được dùng một lần. Xác định cách xử lý khách vãng lai trước khi phát hành. Ghi người sửa, thời điểm và các mặt hàng thay đổi để đối chiếu khi có tranh chấp.
2. **Giúp khách tìm mã.** Chỉ hiện trong giỏ các mã quản lý chủ động công khai. Xếp theo số tiền tiết kiệm sau khi áp trần, cho biết cần mua thêm bao nhiêu và để khách chọn một mã. Đo tỷ lệ sử dụng và lãi gộp trên mỗi đơn đã giao. Chênh lệch với nhóm không mã có thể do cơ cấu hàng mua khác nhau.
3. **Thử ưu đãi riêng cho ngành sách.** Thử một bộ truyện hoặc nhóm sách theo tác giả, sau đó xem xét ưu đãi phí giao. Đo lãi gộp và số cuốn trên mỗi đơn đã giao. Giữ quầy ở phạm vi toàn hóa đơn và mỗi đơn dùng tối đa một mã.
