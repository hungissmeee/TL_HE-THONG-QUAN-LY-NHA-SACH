# Trung tâm báo cáo

Vào **Admin → Báo cáo → Trung tâm báo cáo** bằng tài khoản Quản lý, Kế toán hoặc Admin. Chọn nhóm rồi chọn mẫu. Đổi mẫu sẽ tải dữ liệu ngay và xóa từ khóa cũ. Sau khi sửa bộ lọc, bấm **Xem báo cáo** hoặc nhấn Enter trong ô tìm kiếm.

## Chọn kỳ

| Nhu cầu | Chọn mẫu | Kỳ và cách tính |
| --- | --- | --- |
| Chốt ngày tại quầy | Báo cáo cuối ngày | Chỉ hôm nay theo giờ Việt Nam. Mỗi hóa đơn và phiếu đổi trả là một dòng. Hóa đơn hủy vẫn có thể tra cứu và được loại khỏi tổng. |
| Tra cứu ngày cũ | Chi tiết theo chứng từ | Chọn một ngày hoặc khoảng ngày. Tìm mã hóa đơn để xem cả phiếu trả liên quan phát sinh trong kỳ. |
| Chốt ca | Báo cáo cuối ca | Các ca đã chốt và kết thúc hôm nay, kể cả ca mở tối qua. Tiền cuối ca bằng 0 vẫn là đã chốt. |
| Tra cứu ca | Lịch sử ca làm việc | Theo ngày mở ca, gồm cả ca chưa chốt. Toàn bộ hóa đơn gắn với ca được cộng, kể cả sau nửa đêm. |
| Xem lượng có thể bán | Tồn kho hiện tại | Ảnh chụp tại thời điểm truy vấn. Lượng khả dụng bằng tồn thực tế trừ lượng giữ còn hiệu lực cho Shop. Hết hàng nếu khả dụng không dương. Sắp hết nếu khả dụng dương và không vượt ngưỡng. |
| Xem thu chi | Thu chi theo chứng từ | Thu bán tại quầy trừ trị giá nhập và tiền hoàn tại quầy theo ngày chứng từ. Đây là số liệu theo chứng từ, chưa bao gồm thu chi ngoài hệ thống. |

Ngày đầu và ngày cuối đều thuộc kỳ. Với báo cáo cuối ngày và cuối ca, máy chủ xác định ngày hiện tại theo UTC+7. API xem và xuất từ chối kỳ khác. Các bộ lọc nhanh như **Tháng này** tính lại theo ngày Việt Nam khi mở lại trang. Dữ liệu thời gian tại quầy sử dụng giờ địa phương của SQL Server. Máy chủ ghi nhận giao dịch tại quầy cần chạy theo giờ Việt Nam. Các mốc trực tuyến được lưu UTC và chuyển sang giờ Việt Nam khi lập báo cáo.

## Shop và tại quầy

| Mẫu | Cách đối chiếu |
| --- | --- |
| Doanh số theo kênh | Quầy theo ngày bán và ngày lập phiếu hoàn. Shop theo ngày giao thành công trên vận đơn mới nhất của đơn đã giao hoặc hoàn tất. Tính tiền hàng sau giảm. Phí khách trả và COD được trình bày riêng. |
| Sản phẩm bán chạy | Xếp theo lượng bán gộp của cả hai kênh, trước trả hàng. Tiền hàng trước giảm và chưa tính phí giao. |
| Chi tiết đơn Shop đã giao | Một dòng mỗi đơn. COD gồm cả phí giao. Hai cột COD phản ánh tình trạng đối soát hiện tại của đơn giao trong kỳ. Không cộng COD lần nữa vào doanh số. |
| Đơn hủy và hoàn tiền | Chọn theo mốc hủy trong lịch sử đơn. Hiển thị tình trạng nhập lại và số tiền chờ hoàn hoặc đã hoàn toàn đơn đến thời điểm xem. Đơn hủy chưa giao không phát sinh doanh số. |
| Yêu cầu trả hàng Shop | Chọn theo ngày lập phiếu. Số lượng gồm các yêu cầu đang chờ, đã duyệt và bị từ chối. Yêu cầu chưa phải biên bản nhận hàng hay chứng từ hoàn tiền. |

Ví dụ, đơn Shop có tiền hàng 200.000 đ, giảm 10.000 đ và phí giao 15.000 đ. Doanh số là 190.000 đ. Nếu khách thanh toán COD, số cần đối soát là 205.000 đ. Chuyển từ chờ đối soát sang đã đối soát giữ nguyên doanh số.

## Đọc và xuất số liệu

- Báo cáo theo nhân viên quy tiền hoàn về nhân viên bán trên hóa đơn gốc. Báo cáo theo ca dùng phân công của người xử lý lúc lập phiếu. Thiếu phân công thì xem mục **Chưa xác định** trong doanh thu theo ca.
- Báo cáo theo sản phẩm có số hóa đơn riêng từng mặt hàng. Một hóa đơn nhiều mặt hàng chỉ được tính một lần trong báo cáo theo thời gian.
- Hiệu quả khuyến mãi tính hoàn lũy kế của các hóa đơn trong kỳ đến hết ngày cuối kỳ. Báo cáo doanh thu tại quầy tính tiền hoàn theo ngày phát sinh.
- Tồn đầu kỳ được suy ngược từ tồn thực tế và biến động đã ghi nhận từ đầu kỳ đến hiện tại. Hàng trả nguyên vẹn ghi nhập, hàng xuất đổi ghi xuất. Giá trị tồn có dấu * dùng giá nhập hiện tại. Thiếu chứng từ hoặc sửa tồn trực tiếp có thể ảnh hưởng số dư lịch sử.
- Bảng hiển thị tối đa 100 dòng mỗi trang. Dòng tổng và Excel áp dụng cho toàn bộ kết quả. Xuất Excel truy vấn lại cùng bộ lọc, nên giao dịch mới phát sinh sau khi xem có thể làm thay đổi số liệu. Bấm **Làm mới** khi cần đối chiếu.

## Cập nhật bản đang chạy

Với cơ sở dữ liệu đã có đủ bảng của nhánh BookHub Online, chạy lại [database/sql_objects.sql](../database/sql_objects.sql) trên đúng CSDL trước khi cập nhật API và bản dựng web. Bản này thay đổi view, hàm, thủ tục báo cáo và quyền thực thi. Giữ nguyên bảng và dữ liệu hiện có. Tệp `database/script.sql` dành cho cài mới.

Kiểm tra sau cập nhật bằng cách mở **Báo cáo cuối ngày**, **Doanh số theo kênh** và **Tồn kho hiện tại**. So sánh tổng trên màn hình và Excel với cùng kỳ, cùng từ khóa. Nếu có ca qua đêm, đối chiếu theo ngày kết thúc khi xem cuối ca và ngày bắt đầu khi tra lịch sử.
