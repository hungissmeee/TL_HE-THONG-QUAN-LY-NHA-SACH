# Cài mới cơ sở dữ liệu BookHub

Dùng SQL Server 2017 trở lên và hai tệp SQL cùng phiên bản với ứng dụng. Chạy từng tệp trong SQL Server Management Studio theo thứ tự dưới đây. Đọc phần hướng dẫn ở đầu mỗi tệp trước khi chạy.

| Bước | Tệp | Kết quả |
| --- | --- | --- |
| 1 | [script.sql](../database/script.sql) | Tạo cơ sở dữ liệu, bảng, ràng buộc và chỉ mục |
| 2 | [sql_objects.sql](../database/sql_objects.sql) | Tạo các view, thủ tục và trigger trên cấu trúc vừa cài |

Chỉ chạy bước 2 sau khi bước 1 hoàn tất. Nếu cơ sở dữ liệu đã tồn tại, bước 1 sẽ dừng để tránh ghi đè. Hãy giữ nguyên dữ liệu hiện tại, sao lưu và dùng môi trường trống để thử bản mới. Hai tệp trên không chuyển đổi dữ liệu cũ.

## Kiểm tra sau khi cài

1. Làm theo [hướng dẫn cấu hình ứng dụng](../README.md) và [hướng dẫn GHN](GHN_SETUP.md). Giữ thông tin xác thực ngoài mã nguồn.
2. Chạy `python -m backend.check_ghn` để kiểm tra cấu hình và cấu trúc SQL. Nếu thiếu đối tượng SQL, kiểm tra lỗi đầu tiên trong cửa sổ chạy script và đối chiếu phiên bản của hai tệp.
3. Nếu cần dữ liệu thử, làm theo [hướng dẫn nạp dữ liệu mẫu](../database/seeds/README.md). Có thể nạp riêng danh mục 500 sản phẩm. Tài khoản và giao dịch mô phỏng là phần tùy chọn. Tạo lại file thử nghiệm từ phiên bản này. File 02 cũ có cấu trúc địa chỉ và giữ hàng khác.
4. Kiểm tra danh mục ở Admin và Shop. Trên môi trường thử nghiệm, thêm sản phẩm còn hàng vào giỏ và lấy phí GHN. Kiểm tra địa chỉ gồm tỉnh/thành, phường/xã và phần địa chỉ chi tiết.

## Quy ước dữ liệu

- BookHub dùng trực tiếp ID của danh mục hai cấp. Khóa của `TINH_THANH` là `(MOI_TRUONG, PROVINCE_ID)`. Khóa của `PHUONG_XA` là `(MOI_TRUONG, WARD_ID)`. Mỗi phường tham chiếu một tỉnh trong cùng môi trường.
- Sổ địa chỉ lưu `MOI_TRUONG` và `WARD_ID`. Đọc `vw_DiaChiKhachHang` để lấy đủ hai mã và hai tên. Thủ tục `sp_LuuDiaGioi` cập nhật địa giới khi khách lưu địa chỉ đã xác thực. Không cần nạp trước danh sách toàn quốc.
- Đơn hàng lưu riêng môi trường, hai ID, tên địa giới và số nhà tại thời điểm đặt. Sửa sổ địa chỉ hay đổi tên địa giới không sửa đơn cũ. Đơn thử nghiệm không dùng được với kho production.
- Thời hạn `HAN_GIU` và thời điểm kiểm nhận `NGAY_NHAP_LAI` thuộc `DON_HANG_ONLINE`. Trạng thái giữ hàng, số lượng và giá vốn xuất vẫn thuộc từng sản phẩm.
- Giao dịch phân biệt mã đối tác theo `(PHUONG_THUC, MA_GIAO_DICH_NCC)` khi có mã. Với các phương thức hiện tại, tên cổng được suy ra từ phương thức. Phiên nhân viên chỉ lưu tên đăng nhập ở cột `USERNAME`.
- Sách có thể thuộc nhiều danh mục qua `THUOC_DMS`. Đường dẫn sản phẩm được tạo từ tên và mã sản phẩm.
- Dùng `vw_DanhSachPhieuNhap` và `vw_TongTienDonHangOnline` để đọc tổng tiền tính từ các dòng chi tiết.
- Quầy và Shop cùng tính lượng giữ hàng qua `vw_SoLuongGiuOnline`. Đơn VNPay chờ tối đa 15 phút và đơn COD chưa xác nhận chờ 48 giờ. Sau khi thanh toán hoặc xác nhận COD, hàng được giữ đến khi xuất hoặc hủy.
- Khi vận đơn hoàn về, kiểm đếm trước khi nhập lại kho hoặc giao lại. Giữ đơn chờ kiểm nhận nếu hàng thiếu hoặc hỏng. Hệ thống ghi nhận giá vốn lúc xuất và hiển thị thời gian báo cáo theo giờ Việt Nam.
- Với khoản đã thu cần hoàn, đối chiếu giao dịch và thực hiện hoàn tiền bên ngoài BookHub. Thao tác xác nhận trong BookHub chỉ ghi nhận kết quả. Khách có thể xem mô tả hành trình vận chuyển nên cần giữ ghi chú nội bộ ở trang quản trị.
