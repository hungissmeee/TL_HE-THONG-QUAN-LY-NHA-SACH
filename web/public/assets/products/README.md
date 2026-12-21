# Ảnh sản phẩm

Đặt ảnh trong thư mục này và đặt tên trùng với mã sản phẩm trong SQL Server.

| Mã sản phẩm | Tên tệp | Đường dẫn trên website |
|---|---|---|
| SP001 | `SP001.webp` | `/assets/products/SP001.webp` |
| SP002 | `SP002.webp` | `/assets/products/SP002.webp` |
| SP003 | `SP003.webp` | `/assets/products/SP003.webp` |

## Chọn ảnh hiển thị

Shop và Admin ưu tiên ảnh đại diện đã lưu trong `dbo.ANH_SAN_PHAM.URL_ANH`.
Khi sản phẩm chưa có đường dẫn ảnh, hệ thống thử `/assets/products/{MASP}.webp`.
Nếu thiếu tệp, Shop hiện bìa thay thế cho sách và ảnh mặc định cho các sản phẩm khác.

- **Chép ảnh thủ công** vào `web/public/assets/products/` trên máy chạy BookHub. Ví dụ, với SP502 chưa gán ảnh, dùng `SP502.webp`. Để thay ảnh đã gán, ghi đè đúng tên tệp trong đường dẫn đã lưu.
- **Gán tệp khác** tại **Admin → Sản phẩm → Chỉnh sửa → Hình ảnh sản phẩm → Hoặc thêm ảnh đã có trong assets**. Nhập đường dẫn như `/assets/products/SP502.jpg`, thêm ảnh, chọn làm đại diện và lưu. Tên tệp bắt đầu bằng chữ cái hoặc chữ số, chỉ gồm chữ và số ASCII, dấu chấm, gạch ngang và gạch dưới.
- **Tải lên từ máy** trong cùng biểu mẫu. Chọn JPEG, PNG hoặc WebP, tối đa 5 MB mỗi ảnh. Nếu sản phẩm đã có bìa, chọn **Đặt làm đại diện** cho ảnh mới trước khi lưu. Hệ thống tạo URL riêng cho mỗi lần tải lên.

## Khi web đang chạy

Sau khi [cập nhật ứng dụng và Caddy](../../../../docs/WEB_PUBLIC_DEPLOYMENT.md#4-cập-nhật-và-khởi-động), thêm, thay hoặc xóa ảnh không cần build lại hay khởi động lại dịch vụ. Danh sách và chi tiết sản phẩm trên Shop, cùng trang Sản phẩm trên Admin, kiểm tra thay đổi mỗi 10 giây khi tab đang hiển thị và khi quay lại tab.

Mở trực tiếp `/assets/products/SP502.webp` để kiểm tra tệp trên máy chủ. Nếu nhận 404, kiểm tra tên, đuôi tệp và chữ hoa, chữ thường. Nếu mở được nhưng bìa khác vẫn hiện, kiểm tra ảnh đại diện đã lưu. Không chép ảnh vào `dist-shop` hoặc `dist-admin`. Nếu dùng Git để chuyển ảnh giữa hai máy, cần đồng bộ tệp xuống máy chủ.
