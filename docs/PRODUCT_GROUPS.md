# Nhóm sản phẩm trên Shop

## Tạo nhóm

Vào **Admin → Quản lý kho → Nhóm sản phẩm** bằng tài khoản có quyền sửa sản phẩm, gồm quản lý, quản trị viên và nhân viên kho.

1. Chọn **Tạo nhóm mới**, nhập tên chung, ví dụ **YuruCamp**.
2. Nhập **Mô tả nhóm** nếu cần. Shop hiển thị nội dung này trong mục **Chi tiết sản phẩm** của mọi phiên bản. Để trống thì Shop ẩn mục này.
3. Tìm theo tên hoặc mã. Bấm từng sản phẩm hoặc dùng **Thêm cả … kết quả** sau khi tìm. Mỗi mã chỉ được thuộc một nhóm. Nếu cần chuyển nhóm, bỏ mã khỏi nhóm cũ và lưu trước.
4. Dùng mũi tên để sắp thứ tự hoặc chọn **Xếp theo tên A–Z** để xếp số tự nhiên, ví dụ 1, 2, 3, 10, 11, 20. Bấm ngôi sao cạnh sản phẩm muốn chọn làm đại diện. Sản phẩm giữ nguyên vị trí. Khi đổi thứ tự, dấu sao vẫn đi theo sản phẩm đã chọn.
5. Bấm **Tạo nhóm**. Mỗi lần mở **Tạo nhóm mới**, biểu mẫu đều trống.

## Tìm và sửa nhóm

1. Trong **Quản lý kho → Nhóm sản phẩm**, nhập tên nhóm, tên hoặc mã sản phẩm vào ô tìm kiếm. Có thể gõ không dấu, ví dụ `but mau` để tìm **Bút màu**.
2. Bấm một lần vào dòng kết quả để xem mô tả, thứ tự các sản phẩm và sản phẩm đại diện trên Shop. Nếu dùng bàn phím, chuyển đến tên nhóm rồi nhấn Enter.
3. Bấm **Chỉnh sửa nhóm**, cập nhật thông tin rồi bấm **Lưu thay đổi**. **Hủy** đưa bạn về màn hình chi tiết và bỏ các thay đổi vừa nhập.

Trong phần chi tiết, **Giải tán nhóm** yêu cầu xác nhận và chỉ xóa nhóm cùng các liên kết. Sản phẩm, mô tả gốc, ảnh, tồn kho và đơn hàng được giữ lại.

## Khách thấy gì

- Tên có chữ “Tập” vẫn hiển thị riêng cho đến khi quản trị viên tạo nhóm. Ví dụ có 13 quyển, chỉ chọn tập 1 đến 12 thì Shop hiển thị một thẻ **YuruCamp** và một thẻ **YuruCamp - Tập 13**.
- Tìm theo tên nhóm, tên hoặc mã sản phẩm con đều có thể tìm thấy nhóm. Shop gộp và sắp xếp trước khi chia trang. **Tên A–Z** so sánh theo giá trị của từng cụm số. Bộ lọc mới nhất và giá vẫn ưu tiên ngày và giá.
- Trên trang chi tiết, mỗi nút **Phiên bản** có ảnh thu nhỏ và tên đầy đủ. Đổi phiên bản cập nhật đường dẫn, ảnh, tên, giá và tồn khả dụng. Giỏ hàng nhận đúng mã sản phẩm đã chọn. Mô tả riêng của từng sản phẩm được giữ trong Admin và chỉ hiện lại trên Shop khi sản phẩm ra khỏi nhóm.
- Shop chỉ lấy sản phẩm chưa xóa, đang bật hiển thị và có giá bán dương. Nếu chưa chọn đại diện hoặc đại diện bị ẩn, Shop dùng thành viên đủ điều kiện đầu tiên theo thứ tự trong nhóm. Nếu cả nhóm đều ẩn, Shop ẩn nhóm. Sản phẩm hết kho vẫn xem được và không thể mua vượt tồn.
- Các mã vẫn tách riêng trong quản lý kho, bán tại quầy và voucher. Một nhóm sách có một đại diện trong danh sách mở [bình chọn](BOOK_VOTE.md).

## Quan hệ sản phẩm và ảnh trong SSMS

`SAN_PHAM.MASP` là khóa chính của sản phẩm. `ANH_SAN_PHAM.MAANH` là khóa chính riêng của ảnh và `ANH_SAN_PHAM.MASP` là khóa ngoại có thể lặp. Một sản phẩm có thể có từ 0 đến nhiều ảnh. Mỗi ảnh thuộc đúng một sản phẩm.

Chỉ mục duy nhất `UX_ANH_SAN_PHAM_DAI_DIEN` áp dụng cho cặp `(MASP, LA_ANH_DAI_DIEN)` khi `LA_ANH_DAI_DIEN = 1`. Mỗi sản phẩm có thể có nhiều ảnh thường và tối đa một ảnh đại diện.

Chạy [truy vấn kiểm tra chỉ đọc](../scripts/audit_product_images.sql) trên máy của bạn để xem khóa ngoại, danh sách chỉ mục và ví dụ mã có nhiều ảnh. Nếu có chỉ mục duy nhất khác trên riêng `MASP` áp dụng cho mọi dòng, truy vấn sẽ cảnh báo. Đóng rồi mở lại sơ đồ hoặc tạo sơ đồ mới để SSMS đọc lại thông tin.
