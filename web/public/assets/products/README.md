# Ảnh sản phẩm

Đặt ảnh trong thư mục này và đặt tên trùng với mã sản phẩm trong SQL Server.

| Mã sản phẩm | Tên tệp | Đường dẫn trên website |
|---|---|---|
| SP001 | `SP001.webp` | `/assets/products/SP001.webp` |
| SP002 | `SP002.webp` | `/assets/products/SP002.webp` |
| SP003 | `SP003.webp` | `/assets/products/SP003.webp` |

Frontend ưu tiên đường dẫn ảnh đã lưu trong trường `URL_ANH` của bảng
`dbo.ANH_SAN_PHAM`. Nếu sản phẩm chưa có đường dẫn ảnh, website tự dùng
`/assets/products/{MASP}.webp`. Nếu tệp đó chưa tồn tại, website hiển thị
`placeholder.svg`.

Ảnh mẫu `SP001.webp` chỉ minh họa quy tắc đặt tên. Hãy thay bằng ảnh sản phẩm thật
nhưng giữ nguyên tên tệp. Khuyến nghị ảnh WebP, ảnh bìa dọc, nền rõ và dung lượng tối ưu.

## Thêm ảnh thủ công

1. Chép ảnh vào `web/public/assets/products/`, ví dụ `SP001.webp`.
2. Thêm tệp ảnh vào Git và đẩy lên repository cùng đợt triển khai website.
3. Trong trang **Sản phẩm**, mở thêm mới hoặc chỉnh sửa sản phẩm.
4. Tại **Hình ảnh sản phẩm → Đường dẫn ảnh trong assets**, nhập
   `/assets/products/SP001.webp`.
5. Lưu sản phẩm. Backend kiểm tra tệp tồn tại trong thư mục assets và lưu đường dẫn
   vào `dbo.ANH_SAN_PHAM.URL_ANH`.

Có thể tải ảnh lên trực tiếp tại cùng biểu mẫu, nhưng đây là thao tác do người dùng chủ động
chọn tệp; hệ thống không tự tìm hoặc tải ảnh. Không dùng URL trang GitHub `blob`; dùng
đường dẫn website bắt đầu bằng `/assets/`.
