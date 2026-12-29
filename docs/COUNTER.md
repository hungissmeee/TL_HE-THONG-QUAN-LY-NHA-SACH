# Xuất kho và hội viên tại quầy

## Phiếu xuất

Vào **Quản lý kho → Phiếu xuất → Tạo phiếu xuất**. Nhân viên kho, quản lý và Admin có thể lập và chỉnh sửa phiếu đang có hiệu lực. Kế toán có thể xem danh sách, giá vốn và chi tiết. Chỉ quản lý và Admin có quyền hủy.

1. Tìm sản phẩm theo tên, mã, mã vạch hoặc ISBN. Có thể nhấn F2 để quét liên tục hoặc dùng camera.
2. Nhập số lượng và chọn **Xuất hủy**, **Trả nhà cung cấp**, **Dùng nội bộ**, **Xuất tặng** hoặc **Xuất khác**. Khi trả hàng, chọn nhà cung cấp nhận hàng.
3. **Chỉ Xuất khác bắt buộc nhập lý do.** Các loại còn lại có thể để trống hoặc ghi chú thêm. Chọn **Kiểm tra phiếu**, đối chiếu hàng thực tế và bấm **Xác nhận xuất**.

Để cùng lập phiếu, đăng nhập trên thiết bị thứ hai bằng cùng tài khoản, chọn **Phiếu xuất → Ghép thiết bị** rồi chọn đúng phiên. Cả hai máy có thể quét, sửa số lượng và xác nhận. Nếu phiếu thay đổi trong lúc xác nhận, hãy kiểm tra lại. Khi sửa một phiếu đã ghi kho, thiết bị thứ hai chỉ hỗ trợ quét mã qua **Ghép thiết bị → Chỉ quét mã**.

Chọn **Lưu nháp và đóng** để tạm dừng. Khi thiết bị cuối cùng rời phiên, chọn **Bản nháp → Mở lại** để tiếp tục. Nháp chưa trừ hoặc giữ hàng. Kiểm tra lại tồn khả dụng, giá vốn và nhà cung cấp khi mở lại. Máy chủ giữ tối đa 20 nháp mỗi tài khoản trong 24 giờ, khởi động lại API sẽ mất các nháp trong bộ nhớ. Nếu dịch vụ ghép không khả dụng lúc mở phiếu, nháp được lưu trên trình duyệt hiện tại.

Kho chỉ trừ số lượng khả dụng sau khi trừ phần giữ cho Shop và VNPAY tại quầy. Nếu có một mặt hàng thiếu, toàn bộ phiếu bị từ chối. Hệ thống chốt giá vốn khi ghi phiếu và kiểm tra mã yêu cầu để tránh trừ hai lần khi gửi lại.

Dùng **Lọc nhanh**, tìm theo mã phiếu, sản phẩm, nhà cung cấp, nhân viên hoặc lý do. Nhấn tiêu đề cột để sắp xếp, chọn **Xóa lọc** để xem toàn bộ. Mở mã phiếu để xem chi tiết, **In** hoặc **Chỉnh sửa**.

Khi sửa, kiểm tra thay đổi và bấm **Lưu thay đổi**. Kho chỉ điều chỉnh phần chênh lệch từng mặt hàng. Nếu đã có giao dịch kho tiếp theo của sản phẩm trong phiếu, chỉ được sửa thông tin chung. Hệ thống kiểm tra lại cả hàng thêm mới khi lưu. Phiếu đã hủy chỉ có thể xem và in.

Nếu lập sai và hàng đã có lại trong kho, chọn **Hủy phiếu xuất**, ghi lý do và xác nhận **Hủy và hoàn kho**. Thẻ kho giữ cả lần xuất và lần hoàn. Mỗi phiếu chỉ hoàn một lần. **Xuất hủy** ghi giảm hàng hỏng. **Hủy phiếu xuất** đảo giao dịch đã lập sai.

Phiếu xuất ngoài bán hàng không làm tăng doanh thu, số bán hoặc hạng hội viên. Trả nhà cung cấp ghi nhận biến động kho. Việc đối soát tiền với nhà cung cấp thực hiện riêng.

## Hội viên tại quầy

Trong **Hóa đơn → Tạo hóa đơn**, nhập đủ số điện thoại hoặc email ở **Tích điểm hội viên**, nhấn Enter hoặc nút tra cứu. Đối chiếu tên và hạng trước khi thu tiền. Dùng nút × để bỏ chọn. Để trống nếu bán khách lẻ.

- Nếu chưa có hồ sơ, nhập **họ tên và email** rồi bấm **Tạo hồ sơ và chọn**. Số điện thoại là tùy chọn. Hệ thống điền sẵn thông tin vừa tra, bạn có thể sửa hoặc xóa số điện thoại trước khi lưu. Khách được ghi nhận ngay trên hóa đơn đầu tiên sau khi thanh toán thành công.
- Nếu nhiều người dùng chung số điện thoại, tra riêng bằng email. Khi ghép hai máy, cả hai cùng thấy hội viên trên hóa đơn. Bản nháp dùng chung không lưu số điện thoại hoặc email đã nhập.
- Khi khách đăng ký Shop và xác minh cùng email, hồ sơ giữ mã tại quầy và dùng tên cùng số điện thoại trên Shop. Số cũ được thay thế. Từ đó, hãy tra bằng email hoặc số hiện tại trên Shop.
- Hồ sơ cũ chỉ có số điện thoại vẫn tích điểm tại quầy. Hệ thống không tự gộp theo tên hay số điện thoại.

[Hạng hội viên](FLASH_SALE.md#hạng-và-ưu-đãi-hội-viên) dùng số đơn và tiền hàng sau giảm trong năm dương lịch theo giờ Việt Nam. Hóa đơn tại quầy tính theo ngày lập. Shop tính theo ngày giao thành công của đơn đã thu tiền. Phần trả hàng được hoàn tiền sẽ giảm chi tiêu. Hóa đơn bị hủy hoặc hoàn toàn bộ sẽ bị loại. Đổi ngang không phát sinh thêm đơn. Thanh toán VNPAY đang chờ chưa được tính.

Có thể kiểm tra số liệu tại **Trung tâm báo cáo → Shop và tại quầy → Hội viên Shop và tại quầy**.

## Lịch sử mua hàng trên Shop

Đăng nhập rồi vào **Tài khoản → Đơn hàng của tôi** (`/orders`). Mặc định, mục **Tất cả** hiển thị cả hai kênh theo thời gian mua, mới nhất trước. Chọn **Online** hoặc **Tại quầy** để xem riêng từng kênh. Có thể kết hợp với bộ lọc trạng thái và tìm theo một phần mã đơn hoặc mã hóa đơn.

- **Online** có biểu tượng túi mua hàng màu xanh dương. Chọn **Xem chi tiết** để xem thông tin giao nhận và các thao tác áp dụng cho đơn.
- **Tại quầy** có biểu tượng cửa hàng màu xanh lá. Chọn **Xem hóa đơn** để đối chiếu tiền hàng, giảm giá, tiền hoàn và số thực trả. Hóa đơn đã hủy, đổi hàng hoặc hoàn tiền vẫn xuất hiện trong lịch sử.

Khách chỉ thấy hóa đơn gắn với mã hội viên của mình. Hóa đơn bán lẻ chưa gắn mã không được tìm theo số điện thoại. Khi khách xác minh tài khoản Shop bằng email đã đăng ký tại quầy, các hóa đơn cũ của mã đó cũng xuất hiện.

## Quản lý khách hàng

Quản lý và Admin vào **Bán hàng → Khách hàng**. Tìm theo tên, mã khách hàng, điện thoại hoặc email. Có thể lọc riêng hạng Đồng, Bạc, Vàng hoặc Kim cương. Mặc định, danh sách ưu tiên hội viên có lần tích lũy gần nhất trong năm. Có thể sắp xếp theo chi tiêu, số đơn hoặc tên.

Chọn một khách để xem tiến độ lên hạng và lịch sử mua hàng. Hai chỉ số ở đầu trang dùng cùng cách tính với thẻ hội viên trên Shop, theo năm dương lịch hiện tại ở Việt Nam. Hồ sơ chưa được xét hạng hiển thị dấu gạch ngang ở hai cột này.

- **Tất cả** hiển thị giao dịch của mọi năm theo thời gian đặt hàng hoặc lập hóa đơn, mới nhất trước. Chọn **Online** hoặc **Tại quầy** để xem riêng từng kênh.
- **Chỉ đơn tính hạng** giới hạn lịch sử ở các đơn được tính vào hạng trong năm. Đơn đặt cuối năm và giao thành công đầu năm sau được tính vào năm giao nếu đã thu tiền.
- Bấm mã giao dịch để xem các mặt hàng, số lượng, đơn giá, giảm giá, phí giao, tiền hoàn và số tiền được tính hạng. Đơn hủy và đơn hoàn toàn bộ vẫn có trong lịch sử đầy đủ.

Mỗi khách có một mã dùng cho cả hai kênh. Khi chuyển đổi dữ liệu cũ, hệ thống giữ mã tại quầy. Nhập mã Shop cũ vẫn tìm được hồ sơ này. Hóa đơn khách lẻ chưa gắn mã không xuất hiện trong lịch sử cá nhân.

## Nâng cấp

**Nếu đã cập nhật đến PR #24**, sao lưu CSDL, mở cửa sổ SSMS mới, chọn `CSDLQLNHASACH` rồi chạy [BookHub-LichSuDonShop.sql](../BookHub-LichSuDonShop.sql) trước khi cập nhật API và Shop. Tệp chỉ cài view và thủ tục đọc lịch sử, cấp quyền thực thi cho API. Có thể chạy lại.

Với CSDL từ PR #20 đến #23 đã có hội viên tại quầy, dùng [BookHub-GopKhachHang.sql](../BookHub-GopKhachHang.sql). Tệp đã gồm các thủ tục và quyền cho trang Khách hàng. Với bản cũ hơn, xem [thứ tự nâng cấp](FLASH_SALE.md#cập-nhật-hệ-thống).

**Nếu đã chạy bản #23**, chạy lại tệp mới theo các bước dưới đây. Bản #23 đã lưu số Shop vào `SDT` và chuyển các đơn về một mã. Bản mới xóa cột `SDT_QUAY` và cập nhật quy tắc tạo hồ sơ. Khi không còn cặp cần gộp, bảng kết quả sẽ trống. Xem thông báo ở **Messages**.

1. Dừng API và các tiến trình đang ghi dữ liệu. Sao lưu CSDL rồi mở cửa sổ SSMS mới bằng tài khoản quản trị và chọn `CSDLQLNHASACH`.
2. Để chạy thử, đổi `@ChiKiemTra BIT=0` thành `@ChiKiemTra BIT=1` và chạy toàn bộ tệp. Kiểm tra cặp mã cũ và mã giữ lại, số hóa đơn, số đơn online, chi tiêu, điểm và hạng trong kết quả. Chế độ này hoàn tác mọi thay đổi.
3. Nếu có nhiều hồ sơ trùng email, hồ sơ bị khóa trong cặp hoặc liên kết sai, script dừng và hoàn tác. Đối chiếu các mã báo lỗi với chủ hồ sơ trước khi chạy lại.
4. Đặt lại `@ChiKiemTra BIT=0` để áp dụng. Kiểm tra thông báo thành công trong **Messages**. Nếu chưa cập nhật PR #22, chạy thêm [BookHub-BoGioiHan.sql](../BookHub-BoGioiHan.sql).
5. Cập nhật API, Admin và Shop rồi khởi động lại. Đăng nhập lại và đối chiếu một khách tại **Bán hàng → Khách hàng** với thẻ hội viên trên Shop.

Script chuyển các giao dịch về mã tại quầy khi xác định được đúng một cặp có cùng email. Với đăng ký chưa xác minh, hệ thống chỉ chuyển yêu cầu đang chờ và giữ nguyên thông tin tại quầy cho đến khi khách xác minh. Nếu tài khoản chưa xác minh đã có hoạt động online, script dừng để kiểm tra. Khách có thể đăng ký lại nếu yêu cầu cũ đã hết hạn.

Các đơn cũ giữ nguyên mã đơn, ngày mua, trạng thái, số tiền và thông tin giao nhận. Hệ thống tính điểm từ giao dịch đủ điều kiện trên cả hai kênh và đối chiếu với số liệu trước khi gộp. Nếu số chứng từ, chi tiêu hoặc điểm không khớp, script hoàn tác toàn bộ. Có thể chạy lại tệp sau khi nâng cấp mà không cộng điểm lần thứ hai.
