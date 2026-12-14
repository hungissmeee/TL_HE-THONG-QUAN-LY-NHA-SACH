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

Muốn dùng ảnh có tên khác hoặc thêm nhiều ảnh cho một sản phẩm, đặt tệp ở thư mục này
rồi tự thêm đường dẫn tương ứng vào `dbo.ANH_SAN_PHAM.URL_ANH`, ví dụ
`/assets/products/SP001-back.webp`. Không dùng URL trang GitHub `blob`; dùng
đường dẫn website bắt đầu bằng `/assets/`.
