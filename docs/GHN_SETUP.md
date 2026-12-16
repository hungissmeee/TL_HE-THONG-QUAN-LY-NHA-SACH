# Kết nối Giao Hàng Nhanh với BookHub

GHN là lựa chọn bổ sung ở trang thanh toán. Giao nội bộ vẫn là mặc định. Khi thiếu Token, Shop ID hoặc phần SQL của GHN, Shop chỉ hiện giao nội bộ. Đơn đã chọn GHN vẫn được bảo vệ khỏi thao tác vận đơn thủ công nếu tắt cấu hình.

## Cài đặt trên môi trường thử nghiệm

1. Dùng bản sao database BookHub Online đã cài đầy đủ theo [hướng dẫn database](ONLINE_DATABASE_SETUP.md). Sao lưu trước khi nâng cấp. Trong SSMS, chọn đúng database rồi chạy [upgrade_ghn.sql](../database/upgrade_ghn.sql). Nếu đã ở bản `679461b`, đây là script bổ sung duy nhất. Script dùng database đang chọn, có thể chạy lại, tạo hai bảng GHN, một thủ tục đồng bộ và các quyền tương ứng. Tránh chạy lại script cài mới trên database có dữ liệu.
2. Tạo tài khoản thử nghiệm ở [GHN Staging](https://5sao.ghn.dev/), kiểm tra địa chỉ kho lấy hàng của cửa hàng. Lấy Token và Shop ID cùng môi trường theo [GHN Developer](https://developer.ghn.vn/en). BookHub dùng địa chỉ lấy và trả hàng mặc định của shop.
3. Chép phần GHN từ [.env.example](../.env.example) vào `.env` ở gốc dự án. Điền Token và Shop ID ở máy chủ. Giữ `BOOKSTORE_GHN_ENV=staging`. Tạo một giá trị bí mật riêng bằng `python -c "import secrets; print(secrets.token_hex(32))"` cho `BOOKSTORE_GHN_WEBHOOK_SECRET`. Không dùng Token GHN làm giá trị này. Không đưa các giá trị bí mật vào frontend, URL hay Git.
4. Triển khai backend, Admin và Shop cùng phiên bản. Khởi động lại bằng `start.ps1` theo quy trình của dự án. Với bản dựng thủ công, chạy `npm run build` trong `web` rồi triển khai cả `dist-admin` và `dist-shop`.
5. Trên [Developer Staging](https://developer.ghn.dev/), vào cấu hình Webhook của tài khoản, chọn Order. Dùng phương thức POST với URL HTTPS công khai của Shop, đường dẫn `/api/v1/storefront/shipping/ghn/webhook`. Thêm custom header `X-BookHub-GHN` có giá trị bằng `BOOKSTORE_GHN_WEBHOOK_SECRET`. Chọn sự kiện chuyển trạng thái (`switch_status`). Đặt timeout 15 giây và bật thử lại. Cấu hình có thể cần khoảng 15 phút để có hiệu lực. Nếu chưa mở webhook, dùng **Đồng bộ GHN** trên Admin.
6. Chỉ chuyển sang `production` sau khi đã thử đủ trên Staging. Thay Token, Shop ID, khóa webhook và đăng ký URL trong [Developer Production](https://developer.ghn.vn/). Dùng database riêng cho hai môi trường. Không đổi cửa hàng hoặc môi trường trong lúc còn đơn đang giao. Các đơn lưu môi trường và Shop ID lúc đặt để ngăn tạo vận đơn nhầm tài khoản.

## Kiểm tra từ giỏ hàng đến giao hàng

- Trong Shop chọn một sản phẩm còn hàng, điền địa chỉ hai cấp và số nhà, tên đường. Chọn **Giao Hàng Nhanh (GHN)** và **Lấy phí GHN**. Báo giá hiệu lực 10 phút, gắn với phiên, giỏ, địa chỉ và phương thức thanh toán. Đổi phường hoặc chuyển COD sang VNPay phải lấy lại phí. Khi không xác định được địa chỉ duy nhất, kiểm tra địa chỉ hoặc chọn giao nội bộ.
- Kiểm tra tổng và đặt đơn. Đối với COD, GHN thu hộ tổng giá hàng và phí khách đã duyệt. Với đơn VNPay đã thanh toán, tiền thu hộ bằng 0. Shop trả phí dịch vụ cho GHN trong cả hai trường hợp. Phí tại thời điểm tạo vận đơn được lưu riêng, không thay đổi số tiền trên đơn hàng.
- Vào **Đơn hàng online** trong Admin, xác nhận, chuẩn bị rồi xuất kho. Đối chiếu kiện và nhấn **Tạo vận đơn GHN**. Nếu mất phản hồi, mở lại chi tiết và thử lại cùng thao tác. BookHub dùng cùng mã yêu cầu cho đến khi có vận đơn, kể cả khi GHN đã nhận yêu cầu trước đó. Không tạo thêm thủ công trên cổng GHN.
- Chọn **Đồng bộ GHN** hoặc chờ webhook. Backend tra cứu lại mã vận đơn, mã yêu cầu và Shop ID từ GHN, chỉ cập nhật vận đơn mới nhất. Theo dõi kết quả trong lịch sử giao hàng Admin và trang tra cứu đơn của khách. Trạng thái giao thành công không tự xác nhận COD. Quản lý xác nhận sau đối soát.
- Quản lý hoặc Admin có thể **Hủy vận đơn GHN** trước khi lấy hàng. Sau khi GHN xác nhận hủy hoặc hoàn về, kiểm nhận hàng thật rồi chọn nhập lại hoặc giao lại. Giao lại sinh mã yêu cầu mới và không xuất kho lần hai. Sự cố mất, hỏng, tiêu hủy và hoàn một phần cần đối soát riêng. Tích hợp này không tự hoàn tiền hay nhập kho một phần.

## Thông số và giới hạn

BookHub đang hỗ trợ một kiện nhẹ dưới 20 kg, giá trị nguyên đồng tối đa 5 triệu đồng. Khách có thể tách đơn hoặc chọn giao nội bộ khi vượt giới hạn. Tham số dưới đây là ước tính do danh mục chưa có số đo từng SKU. Cần cân đo và hiệu chỉnh theo hàng thực tế trước khi bật sản xuất.

| Biến | Mặc định | Ý nghĩa |
|---|---:|---|
| `BOOKSTORE_GHN_ITEM_G` | 350 | Khối lượng mỗi sản phẩm theo gram |
| `BOOKSTORE_GHN_PACKING_G` | 100 | Bao bì mỗi kiện theo gram |
| `BOOKSTORE_GHN_LENGTH_CM` | 28 | Chiều dài theo cm |
| `BOOKSTORE_GHN_WIDTH_CM` | 22 | Chiều rộng theo cm |
| `BOOKSTORE_GHN_ITEM_CM` | 2 | Độ dày mỗi sản phẩm theo cm, cộng thêm 2 cm cho bao bì |

Thông số khi lấy phí được giữ trên đơn. Nếu kiện thực tế lệch đáng kể, dừng trước khi tạo vận đơn và kiểm tra với quản lý. Bản này chưa hỗ trợ nhiều kiện, in tem hay đồng bộ các điều chỉnh cước sau khi GHN cân lại.

## Kiểm tra kỹ thuật

Chạy `python -m unittest tests.test_ghn -v` ở gốc dự án. Trong thư mục web, chạy `npm run build`, `npm run test:e2e -- -g GHN` và `npm run test:shop:e2e -- -g GHN` sau khi cài Chromium cho Playwright. Workflow SQL Server chạy kịch bản [ghn_sql.py](../tests/ghn_sql.py) trên database tạm, dùng phản hồi HTTP giả lập của GHN. Không chạy bộ tích hợp SQL Server trên máy chủ có dữ liệu cần giữ.

## Tài liệu API GHN

- [Tỉnh/thành](https://developer.ghn.vn/en/docs/master-data/get-province-new) và [phường/xã hai cấp](https://developer.ghn.vn/en/docs/master-data/get-ward-new)
- [Tính phí](https://developer.ghn.vn/en/docs/order/calculate-fee) và [tạo đơn](https://developer.ghn.vn/en/docs/order/create)
- [Thông tin vận đơn](https://developer.ghn.vn/en/docs/order/info), [hủy đơn](https://developer.ghn.vn/en/docs/order/cancel) và [bảng trạng thái](https://developer.ghn.vn/en/docs/master-data/order-status)
- [Đăng ký webhook](https://developer.ghn.vn/en/docs/webhook/callback-order-status)
