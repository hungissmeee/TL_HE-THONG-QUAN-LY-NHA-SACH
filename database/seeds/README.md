# Dữ liệu BookHub

Chạy từ thư mục gốc dự án với Python 3.11 trở lên và các thư viện của backend.

```sh
python -m scripts.bookhub_seed ../bookhub-data --demo
```

Bỏ `--demo` nếu chỉ cần danh mục. Khi có `--demo`, nhập mật khẩu khách thử nghiệm khi được hỏi. Không lưu mật khẩu hoặc file đã tạo lên Git. Chạy lại công cụ sẽ ghi lại các file trong thư mục đích.

Khi tạo danh mục mới, `catalog.csv` có thể kèm các cột `KHOI_LUONG_G`, `DAI_MM`, `RONG_MM`, `CAO_MM`. Công cụ tự lấy số nguyên theo gram và milimét, bỏ trống thông số chưa biết. Danh mục mẫu chưa có số đo. Shop dùng [cấu hình mặc định](../../docs/GHN_SETUP.md#thông-số-và-giới-hạn) cho phần còn thiếu. Chạy lại file 01 trên danh mục đã đủ 500 sản phẩm sẽ giữ nguyên dữ liệu cũ.

## Nhập bằng SQL Server Management Studio

1. Chọn đúng CSDL đã cài `database/script.sql` và `database/sql_objects.sql`. Không chạy lại trình cài mới trên CSDL đang sử dụng. Sao lưu trước khi nạp.
2. Mở `01_BookHub_DanhMuc.sql` và chạy toàn bộ. File dùng CSDL đang chọn. Mã nội bộ từ SP001 đến SP500. Giá nhập, thuế và tồn khởi tạo bằng 0. Sản phẩm được bật hiển thị online. Shop ghép mô tả ngắn từ thông tin danh mục hiện tại khi chưa có mô tả biên tập. Kiểm tra giá, thuế và quyền dùng ảnh trước khi bán.
3. Chỉ trong CSDL thử nghiệm, chạy `02_BookHub_ThuNghiem.sql` ngay sau file 01. Tắt kết nối dịch vụ thật. Có 150 email từ `kh001@bookhub.test` đến `kh150@bookhub.test`. Tất cả tên khách, địa chỉ cụ thể, chi phí, nhà cung cấp và nghiệp vụ đều mô phỏng. Bộ mẫu đi kèm dùng một cặp mã từ [ví dụ GHN staging](https://developer.ghn.vn/vi/docs/master-data/get-ward-new) cho Hồ Chí Minh và Phường Vũng Tàu. File 02 dùng chung một tỉnh và một phường cho 150 địa chỉ. 300 đơn dùng chung một phiên bản địa giới và giữ riêng địa chỉ chi tiết. Hạn giữ hàng và ngày nhập lại thuộc đơn. Số lượng giữ lấy từ chi tiết đơn. Dùng file 02 tạo từ phiên bản hiện tại. Mã vận đơn và giao dịch của nhà cung cấp mang dấu DEMO- để nhận biết dữ liệu mô phỏng.

Hai file dùng giao dịch riêng. Khi đã nạp đủ, chạy lại đúng hai file sẽ bỏ qua. Mỗi lần xuất mới tạo bộ mã khách và đơn khác nhau. Chỉ dùng file 02 trên bản cài mới sau file 01, trước khi thêm nhà cung cấp, khuyến mãi hoặc chứng từ. Khi phát hiện trùng một phần, hãy kiểm tra thông báo và dữ liệu hiện có. File 02 dừng nếu các sản phẩm đã có biến động hoặc thay đổi giá. Mật khẩu tài khoản cũ không được đặt lại. Nếu không có hồ sơ admin, bỏ qua phân công ca và phiếu đổi trả cần mã nhân viên. Không sửa bảng nhân viên.

## Mã sinh trên bản cài mới

| Đối tượng | Mã mẫu | Mã tiếp theo |
| --- | --- | --- |
| Sản phẩm | SP001 – SP500 | SP501 |
| Nhà cung cấp | NCC001 – NCC005 | NCC006 |
| Khuyến mãi | KM000001 – KM000003 | KM000004 |
| Phiếu nhập | PN000001 – PN000025 | PN000026 |
| Hóa đơn | HD000001 – HD000600 | HD000601 |
| Phiếu đổi trả khi có hồ sơ admin | PDT000001 – PDT000030 | PDT000031 |

Tác giả, thể loại, nhà xuất bản, thương hiệu và danh mục sách lần lượt dùng tiền tố TG, TL, NXB, TH, DMS và tối thiểu ba chữ số. Nếu đã có tên đang sử dụng thì giữ mã cũ. Mã mới nối tiếp số lớn nhất, kể cả mã đã xóa mềm.

Mã khách gồm KH và 18 ký tự đầu của UUID4 dạng hex viết hoa. Mã đơn online gồm DH và 20 ký tự đầu theo cùng quy tắc. SQL Server tự cấp các khóa IDENTITY.

## Nguồn danh mục

`catalog.csv` chứa 380 tập của 23 bộ truyện tranh, 90 sách thuộc các nhóm khác và 30 văn phòng phẩm. Cột `url` dẫn đến nguồn từng dòng. `variant` ghi lựa chọn tập trên trang nhiều tập của NXB Kim Đồng. Khi có `variant`, `price` là giá niêm yết tham khảo trên trang chung, có thể khác từng lần in. Giá còn lại lấy từ trang từng sản phẩm. Giá tính theo đồng và có thể thay đổi.

Năm dựa trên biến thể hoặc lần in công bố. Danh mục và thể loại là cách xếp kệ của bộ dữ liệu. Các tên tác giả hoặc cộng tác viên được phân tách bằng dấu `|`. ISBN và mã vạch chỉ điền khi tìm được mã phù hợp với sản phẩm và mã có số kiểm tra hợp lệ. Không dùng mã sản phẩm riêng của nhà cung cấp thay cho barcode. Không tải ảnh bìa hoặc sao chép mô tả thương mại. File SQL giữ URL trong danh sách đầu vào để đối chiếu, không thêm cột vào CSDL.
