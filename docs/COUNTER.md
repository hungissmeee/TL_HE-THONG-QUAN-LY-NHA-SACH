# Xuất kho và hội viên tại quầy

## Phiếu xuất

Vào **Quản lý kho → Phiếu xuất → Tạo phiếu xuất**. Nhân viên kho, quản lý và Admin có thể lập phiếu. Kế toán có thể xem danh sách, giá vốn và chi tiết. Chỉ quản lý và Admin có quyền hủy.

1. Tìm sản phẩm theo tên, mã, mã vạch hoặc ISBN. Có thể nhấn F2 để quét liên tục hoặc dùng camera.
2. Nhập số lượng và chọn **Xuất hủy**, **Trả nhà cung cấp**, **Dùng nội bộ**, **Xuất tặng** hoặc **Xuất khác**. Khi trả hàng, chọn nhà cung cấp nhận hàng.
3. Ghi lý do, chọn **Kiểm tra phiếu**, đối chiếu hàng thực tế và bấm **Xác nhận xuất**.

Kho chỉ trừ số lượng khả dụng sau khi trừ phần giữ cho Shop và VNPAY tại quầy. Nếu có một mặt hàng thiếu, toàn bộ phiếu bị từ chối. Hệ thống chốt giá vốn khi ghi phiếu và kiểm tra mã yêu cầu để tránh trừ hai lần khi gửi lại.

Mở mã phiếu để xem chi tiết. Nếu lập sai và hàng đã có lại trong kho, chọn **Hủy phiếu xuất**, ghi lý do và xác nhận **Hủy và hoàn kho**. Thẻ kho giữ cả lần xuất và lần hoàn. Mỗi phiếu chỉ hoàn một lần. **Xuất hủy** ghi giảm hàng hỏng. **Hủy phiếu xuất** đảo giao dịch đã lập sai.

Phiếu xuất ngoài bán hàng không làm tăng doanh thu, số bán hoặc hạng hội viên. Trả nhà cung cấp ghi nhận biến động kho. Việc đối soát tiền với nhà cung cấp thực hiện riêng.

## Hội viên tại quầy

Trong **Hóa đơn → Tạo hóa đơn**, nhập đủ số điện thoại hoặc email ở **Tích điểm hội viên**, nhấn Enter hoặc nút tra cứu. Đối chiếu tên và hạng trước khi thu tiền. Dùng nút × để bỏ chọn. Để trống nếu bán khách lẻ.

- Nếu chưa có hồ sơ, nhập họ tên và chọn **Tạo hồ sơ và chọn**. Khách được ghi nhận ngay trên hóa đơn đầu tiên sau khi thanh toán thành công.
- Nếu nhiều người dùng chung số điện thoại, tra riêng bằng email. Khi ghép hai máy, cả hai cùng thấy hội viên trên hóa đơn. Bản nháp dùng chung không lưu số điện thoại hoặc email đã nhập.
- Hồ sơ tại quầy chưa có mật khẩu đăng nhập. Nên ghi thêm email khi tạo bằng số điện thoại. Khi khách đăng ký trên Shop và xác minh cùng địa chỉ email, hệ thống cộng chung lịch sử và giữ mã khách gốc trên hóa đơn. Hồ sơ chỉ có số điện thoại vẫn tích tại quầy và không tự gộp với tài khoản Shop chỉ vì trùng số.

[Hạng hội viên](FLASH_SALE.md#hạng-và-ưu-đãi-hội-viên) dùng số đơn và tiền hàng sau giảm trong năm dương lịch theo giờ Việt Nam. Hóa đơn tại quầy tính theo ngày lập. Shop tính theo ngày giao thành công của đơn đã thu tiền. Phần trả hàng được hoàn tiền sẽ giảm chi tiêu. Hóa đơn bị hủy hoặc hoàn toàn bộ sẽ bị loại. Đổi ngang không phát sinh thêm đơn. Thanh toán VNPAY đang chờ chưa được tính.

Có thể kiểm tra số liệu tại **Trung tâm báo cáo → Shop và tại quầy → Hội viên Shop và tại quầy**.

## Nâng cấp

Xem [thứ tự nâng cấp](FLASH_SALE.md#cập-nhật-hệ-thống). Tệp [BookHub-XuatKhoVaHoiVien.sql](../BookHub-XuatKhoVaHoiVien.sql) có thể chạy lại. Hóa đơn cũ không được tự gắn khách. Sau khi nâng cấp, đăng nhập lại để tải quyền truy cập Phiếu xuất.
