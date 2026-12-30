# Dữ liệu BookHub

## Tạo bộ dữ liệu mới

Nếu đã có các tệp SQL, chuyển đến [nhập bằng SSMS](#nhập-bằng-sql-server-management-studio). Để tạo bộ khác, chạy từ thư mục gốc dự án với Python 3.11 trở lên và các thư viện của backend.

```sh
python -m scripts.bookhub_seed ../bookhub-data --demo
```

Bỏ `--demo` nếu chỉ cần danh mục. Khi có `--demo`, nhập mật khẩu khách thử nghiệm khi được hỏi. Không lưu mật khẩu hoặc file đã tạo lên Git. Chạy lại công cụ sẽ ghi lại các file trong thư mục đích.

File 01 lấy đủ bốn số đo cho 500 sản phẩm từ `catalog.csv`. Nếu tùy chỉnh danh mục, nhập số nguyên theo gram và milimét hoặc bỏ trống thông số chưa biết. Shop dùng [cấu hình mặc định](../../docs/GHN_SETUP.md#thông-số-và-giới-hạn) cho phần còn thiếu. Chạy lại file 01 trên danh mục đã đủ 500 sản phẩm sẽ giữ nguyên dữ liệu cũ.

## Nhập bằng SQL Server Management Studio

1. Chọn đúng CSDL đã cài `database/script.sql`. Không chạy lại trình cài mới trên CSDL đang sử dụng. Sao lưu trước khi nạp.
2. Mở `01_BookHub_DanhMuc_CaiMoi.sql` và chạy toàn bộ. File dùng CSDL đang chọn. Mã nội bộ từ SP001 đến SP500. Giá nhập, thuế và tồn khởi tạo bằng 0. Sản phẩm được bật hiển thị online. Shop ghép mô tả từ thông tin danh mục hiện tại khi chưa có mô tả biên tập. Kiểm tra giá, thuế và quyền dùng ảnh trước khi bán.
3. Chỉ trong CSDL thử nghiệm, chạy `02_BookHub_ThuNghiem_CaiMoi.sql` ngay sau file 01. Tắt kết nối dịch vụ thật. Có 150 email từ `kh001@bookhub.test` đến `kh150@bookhub.test`. Tất cả tên khách, địa chỉ cụ thể, chi phí, nhà cung cấp và nghiệp vụ đều mô phỏng. Bộ mẫu đi kèm dùng một cặp mã từ [ví dụ GHN staging](https://developer.ghn.vn/vi/docs/master-data/get-ward-new) cho Hồ Chí Minh và Phường Vũng Tàu. File 02 dùng chung một tỉnh và một phường cho 150 địa chỉ. Mỗi khách có hai đơn. Cả 300 đơn chỉ lưu `MAKH` làm chủ, dùng chung `MAPX = 1003646` và giữ riêng địa chỉ chi tiết. Qua `PHUONG_XA` lấy được `MATT = 1000001`. File 02 chỉ nạp được khi CSDL dùng `staging`. Hạn giữ hàng và ngày nhập lại thuộc đơn. Số lượng giữ lấy từ chi tiết đơn. Mã vận đơn và giao dịch của nhà cung cấp mang dấu DEMO- để nhận biết dữ liệu mô phỏng.

4. Để tái hiện cột **Sau nạp** của Bảng 5.5, chạy `03_BookHub_BaoCao.sql` ngay sau 02, trên bản staging mới còn hồ sơ admin, trước khi mở ứng dụng. Tệp này kiểm tra số dòng đầu vào của từng bảng và tự hủy giao dịch nếu số liệu, tồn kho hoặc thanh toán không khớp. Kết quả cuối là 62 bảng, 16.297 dòng. Nếu đã nạp 01 và 02 từ lần xuất khác, chỉ dùng tệp 03 khi dữ liệu vẫn nguyên trạng.

Mỗi tệp dùng một giao dịch riêng. Chạy lại cùng bộ tệp ngay sau khi hoàn tất sẽ giữ nguyên dữ liệu. Mỗi lần xuất mới tạo bộ mã khách và đơn khác nhau. Chỉ dùng file 02 trên bản cài mới sau file 01, trước khi thêm nhà cung cấp, khuyến mãi hoặc chứng từ. Khi phát hiện trùng một phần, hãy kiểm tra thông báo và dữ liệu hiện có. File 02 dừng nếu các sản phẩm đã có biến động hoặc thay đổi giá. Mật khẩu tài khoản cũ không được đặt lại. Nếu không có hồ sơ admin, bỏ qua phân công ca và phiếu đổi trả cần mã nhân viên. Không sửa bảng nhân viên.

## Dữ liệu báo cáo sau tệp 03

| Nhóm | Sau 02 | Sau 03 |
| --- | ---: | ---: |
| Sản phẩm | 500 | 552 |
| Khách hàng | 150 | 163 |
| Hóa đơn tại quầy | 600 | 633 |
| Đơn trực tuyến | 300 | 337 |
| Phiếu xuất | 0 | 10 |
| Hoàn tiền trực tuyến | 0 | 19 |
| Nhóm sản phẩm | 0 | 21 |

Tệp 03 thêm các giao dịch mô phỏng và in số dòng của từng bảng. Hai cột đầu trong báo cáo mô tả bản khảo sát cũ. Mốc sau tệp 02 khác mốc khảo sát, chỉ đối chiếu kết quả cuối. Mã khách, mã đơn, thời gian và khóa tự tăng có thể thay đổi. Ảnh chưa có tệp dùng ảnh giữ chỗ. Địa giới bổ sung mang tên [Mẫu], không dùng để báo giá hoặc gửi hàng. Hồ sơ nhân viên bổ sung không có SQL Login. Các phiên và mã xác thực minh họa đã hết hạn, có thể được ứng dụng dọn tự động.

Nếu kiểm tra đầu vào thất bại, dùng một bản cài thử mới. Không xóa dữ liệu đang sử dụng để hợp thức hóa các số đếm.

## Mã sinh sau tệp 02

| Đối tượng | Mã mẫu | Mã tiếp theo |
| --- | --- | --- |
| Sản phẩm | SP001 – SP500 | SP501 |
| Nhà cung cấp | NCC001 – NCC005 | NCC006 |
| Khuyến mãi | QUAY5, QUAY10, QUAY15 | Nhập tay, dùng một mã duy nhất cho chương trình |
| Phiếu nhập | PN000001 – PN000025 | PN000026 |
| Hóa đơn | HD000001 – HD000600 | HD000601 |
| Phiếu đổi trả khi có hồ sơ admin | PDT000001 – PDT000030 | PDT000031 |

Tác giả, thể loại, nhà xuất bản, thương hiệu và danh mục sách lần lượt dùng tiền tố TG, TL, NXB, TH, DMS và tối thiểu ba chữ số. Nếu đã có tên đang sử dụng thì giữ mã cũ. Mã mới nối tiếp số lớn nhất, kể cả mã đã xóa mềm.

Mã khách gồm KH và 18 ký tự đầu của UUID4 dạng hex viết hoa. Mã đơn online gồm DH và 20 ký tự đầu theo cùng quy tắc. SQL Server tự cấp các khóa IDENTITY.

## Nguồn và cách ước tính số đo

Các số đo dùng để thử tính cước GHN cho **một đơn vị bán**, chưa cộng bao bì vận chuyển. Cạnh dài và cạnh ngắn của mặt đáy lần lượt là `DAI_MM` và `RONG_MM`. `CAO_MM` là độ dày sách hoặc chiều cao món hàng khi xếp. Cân và đo lại trước khi dùng để gửi hàng thật.

| Mã mẫu | Căn cứ |
| --- | --- |
| SP001–SP378 | Khổ và số trang tham khảo theo từng bộ Kim Đồng. Lấy khối lượng theo đúng biến thể `variant` của mỗi tập. |
| SP379 | Ước tính cả bốn số đo theo [tập 16 cùng bộ Takagi](https://nxbkimdong.com.vn/nhat-quy-nhi-ma-thu-ba-takagi-tap-16-tang-kem-postcard) do chưa xác minh được tập 1. |
| SP380 | Khổ, số trang và khối lượng theo trang Hikaru của sản phẩm. |
| SP381–SP434 | Khổ và số trang theo NXB Trẻ. Ước tính khối lượng từ diện tích giấy, số tờ và bìa. SP392 được hiểu là khổ 10 × 14,5 cm. |
| SP435–SP470 | Khổ, khối lượng và số trang theo trang từng cuốn của Kim Đồng. |
| SP471–SP500 | Dùng bảng thông số Thiên Long nếu có. Phần lớn kích thước là ước tính theo loại hàng. SP487 và SP496 làm tròn lên mm và g. SP491–SP493 dùng chiều dài công bố. |

Độ dày của toàn bộ sách là ước tính. Tính một tờ cho hai trang, khoảng 0,10 mm mỗi tờ, cộng 1 mm cho bìa mềm hoặc 5 mm cho bìa cứng. Với SP383, SP403, SP405 và SP406, giả định bìa cứng và giấy in màu 0,12 mm mỗi tờ. Làm tròn lên mm.

Khối lượng ước tính cho sách NXB Trẻ dùng giấy 70 g/m² hoặc 120 g/m² cho bốn bản in màu trên. Cộng phần bìa theo diện tích một mặt nhân 600 g/m² cho bìa mềm hoặc 3.500 g/m² cho bìa cứng, thêm 5 g cho gáy rồi làm tròn lên bội số 5 g. SP433 tính theo bìa cứng.

SP488 ước tính theo bút gel cùng loại. SP494 và SP495 lấy 100 g chia cho 10 viên theo [gói gôm Thiên Long](https://thienlong.vn/products/combo-10-gom-tay-thien-long-nhieu-mau-ma-hoa-tiet). SP497 và SP499 tính theo cả hộp. Riêng SP499 dùng khối lượng vận chuyển 200 g của biến thể 20 cây do bảng mô tả ghi 50 g. Cần cân lại hộp này.

## Nguồn danh mục

`catalog.csv` chứa 380 tập của 23 bộ truyện tranh, 90 sách thuộc các nhóm khác và 30 văn phòng phẩm. Cột `url` dẫn đến nguồn từng dòng. `variant` ghi lựa chọn tập trên trang nhiều tập của NXB Kim Đồng. Khi có `variant`, `price` là giá niêm yết tham khảo trên trang chung, có thể khác từng lần in. Giá còn lại lấy từ trang từng sản phẩm. Giá tính theo đồng và có thể thay đổi.

Năm dựa trên biến thể hoặc lần in công bố. Danh mục và thể loại là cách xếp kệ của bộ dữ liệu. Các tên tác giả hoặc cộng tác viên được phân tách bằng dấu `|`. ISBN và mã vạch chỉ điền khi tìm được mã phù hợp với sản phẩm và mã có số kiểm tra hợp lệ. Không dùng mã sản phẩm riêng của nhà cung cấp thay cho barcode. Không tải ảnh bìa hoặc sao chép mô tả thương mại. File SQL giữ URL trong danh sách đầu vào để đối chiếu, không thêm cột vào CSDL.
