# Dữ liệu BookHub

Chạy từ thư mục gốc dự án với Python 3.11 trở lên và các thư viện của backend.

```sh
python -m scripts.bookhub_seed ../bookhub-data --demo
```

Bỏ `--demo` nếu chỉ cần danh mục. Khi có `--demo`, nhập mật khẩu khách thử nghiệm khi được hỏi. Không lưu mật khẩu hoặc file đã tạo lên Git. Chạy lại công cụ sẽ ghi lại các file trong thư mục đích.

## Nhập bằng SQL Server Management Studio

1. Chọn đúng CSDL đã cài `database/script.sql` và `database/sql_objects.sql`. Không chạy lại trình cài mới trên CSDL đang sử dụng. Sao lưu trước khi nạp.
2. Mở `01_BookHub_DanhMuc.sql` và chạy toàn bộ. File dùng CSDL đang chọn. Mã nội bộ từ SPBH0001 đến SPBH0500. Giá nhập, thuế và tồn khởi tạo bằng 0. Sản phẩm được bật hiển thị online. Kiểm tra giá, thuế và quyền dùng ảnh trước khi bán.
3. Chỉ trong CSDL thử nghiệm, chạy `02_BookHub_ThuNghiem.sql` ngay sau file 01. Tắt kết nối dịch vụ thật. Có 150 email từ `kh001@bookhub.test` đến `kh150@bookhub.test`. Tất cả tên khách, địa chỉ cụ thể, chi phí, nhà cung cấp và nghiệp vụ đều mô phỏng. Bộ mẫu đi kèm dùng một cặp mã từ [ví dụ GHN staging](https://developer.ghn.vn/vi/docs/master-data/get-ward-new) cho Hồ Chí Minh và Phường Vũng Tàu. Tạo lại file 02 từ mẫu mới để dùng với cấu trúc hai cấp. File cũ dùng mã xã quốc gia cần được chuyển đổi riêng.

Hai file dùng giao dịch riêng. Khi đã nạp đủ, chạy lại sẽ bỏ qua. Khi phát hiện trùng một phần, hãy kiểm tra thông báo và dữ liệu hiện có. File 02 dừng nếu các sản phẩm đã có biến động hoặc thay đổi giá. Mật khẩu tài khoản cũ không được đặt lại. Nếu không có hồ sơ admin, bỏ qua phân công ca và phiếu đổi trả cần mã nhân viên. Không sửa bảng nhân viên.

## Nguồn danh mục

`catalog.csv` chứa 380 tập của 23 bộ truyện tranh, 90 sách thuộc các nhóm khác và 30 văn phòng phẩm. Cột `url` dẫn đến nguồn từng dòng. `variant` ghi lựa chọn tập trên trang nhiều tập của NXB Kim Đồng. Khi có `variant`, `price` là giá niêm yết tham khảo trên trang chung, có thể khác từng lần in. Giá còn lại lấy từ trang từng sản phẩm. Giá tính theo đồng và có thể thay đổi.

Năm dựa trên biến thể hoặc lần in công bố. Danh mục và thể loại là cách xếp kệ của bộ dữ liệu. Các tên tác giả hoặc cộng tác viên được phân tách bằng dấu `|`. ISBN và mã vạch chỉ điền khi tìm được mã phù hợp với sản phẩm và mã có số kiểm tra hợp lệ. Không dùng mã sản phẩm riêng của nhà cung cấp thay cho barcode. Không tải ảnh bìa hoặc sao chép mô tả thương mại. File SQL giữ URL trong danh sách đầu vào để đối chiếu, không thêm cột vào CSDL.
