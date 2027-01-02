# Thiết lập và nghiệm thu VNPay Sandbox

Tài liệu này áp dụng cho môi trường TEST do đăng ký tại `https://pay.vnpaytest.vn/dev-registration`. Không dùng các khóa TEST cho giao dịch thật.

## 1. Cấu hình ứng dụng

Giữ các URL dưới đây thống nhất ở file `.env` của máy chủ:

```dotenv
BOOKSTORE_VNPAY_PAYMENT_URL=https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html
BOOKSTORE_VNPAY_RETURN_URL=https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/return
BOOKSTORE_VNPAY_IPN_URL=https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn
```

`BOOKSTORE_VNPAY_TMN_CODE` và `BOOKSTORE_VNPAY_HASH_SECRET` phải là cặp khóa TEST được cấp trong email đăng ký. Không ghi hai giá trị này vào Git, log, ảnh chụp hoặc ticket.

Ứng dụng tạo và xác minh chữ ký giao dịch bằng **HMAC-SHA512**; mọi callback chỉ được xử lý sau khi kiểm tra chữ ký, TmnCode, mã giao dịch, nội dung đơn và số tiền.

Return URL và IPN URL có vai trò khác nhau:

- Return URL là trình duyệt khách hàng quay về sau khi thanh toán; chỉ dùng hiển thị kết quả.
- IPN URL là request GET từ máy chủ VNPay đến máy chủ cửa hàng; đây mới là luồng cập nhật trạng thái thanh toán trong SQL Server.

Ứng dụng không thêm `vnp_IpnUrl` vào query thanh toán. IPN URL phải được khai báo riêng trong hệ thống quản lý merchant/SIT TEST của VNPay theo thông tin truy cập được cấp cho tài khoản.

## 2. Khai báo IPN ở VNPay TEST

1. Mở email cấp môi trường TEST và tìm phần **Thông tin truy cập hệ thống quản lý giao dịch** / hướng dẫn cấu hình TEST.
2. Đăng nhập vào đúng hệ thống TEST được nêu trong email. Không dùng tài khoản merchant LIVE.
3. Mở mục cấu hình website/Terminal hoặc mục cấu hình IPN.
4. Đặt IPN URL chính xác thành:

   `https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn`

5. Lưu cấu hình. Theo tài liệu tích hợp PAY của VNPay, IPN dùng GET, yêu cầu SSL; sau khi thiết lập cần gửi lại URL IPN cho VNPay để xác nhận cấu hình.
6. Nếu email đăng ký chỉ có TMN Code, Hash Secret, Payment URL và thẻ test mà không có thông tin đăng nhập hệ thống quản lý giao dịch, liên hệ VNPay qua kênh hỗ trợ ghi trong email để được cấp/hướng dẫn cấu hình IPN cho đúng TMN Code TEST. Không tự đăng ký thêm một merchant khác để thử sửa.

## 3. Kiểm tra tuyến IPN công khai

Sau khi backend và Caddy chạy, dùng PowerShell trên máy ngoài máy chủ:

```powershell
$ipn = "https://hungissmeee.ddns.net/api/v1/storefront/payments/vnpay/ipn"
$probe = "$ipn?vnp_TxnRef=1&vnp_ResponseCode=00&vnp_TransactionStatus=00&vnp_SecureHash=invalid"
Invoke-RestMethod -Uri $probe -Method Get
```

Kết quả mong đợi là JSON có `RspCode = "97"` và `Message = "Invalid signature"`. Đây là callback giả có chữ ký sai; endpoint chỉ từ chối trước khi truy vấn/cập nhật giao dịch, không thay đổi đơn hàng. Nếu nhận 404/502/503 hoặc lỗi TLS, kiểm tra Caddy, backend và kết nối SQL; không chuyển sang thanh toán thật khi probe chưa trả 97.

## 4. Nghiệm thu một giao dịch TEST

1. Đồng bộ code mới và khởi động lại backend.
2. Tạo một đơn test có tổng tiền hợp lệ với hạn mức Sandbox; chọn VNPay.
3. Thanh toán tại đúng Payment URL TEST bằng thẻ TEST trong email.
4. Sau khi VNPay chuyển trình duyệt về Return URL, kiểm tra log có dòng `VNPay browser Return received`. Dòng này tự nó **không** chứng minh đơn đã thanh toán.
5. Kiểm tra log tiếp theo có `VNPay IPN callback` với `result_code=00`.
6. Mở chi tiết đơn và xác nhận `payment_status = THANH_CONG`; trạng thái đơn vẫn tuân theo quy trình xác nhận/xử lý đơn nội bộ.
7. Kiểm tra callback lặp không ghi nhận thanh toán lần hai; kiểm thử các trường hợp sai chữ ký, sai số tiền và giao dịch bị hủy bằng các bài test tự động trước khi kết luận nghiệm thu.

Không chia sẻ toàn bộ query callback hoặc Hash Secret trong ảnh/log công khai. Nếu Return thành công nhưng không có dòng IPN, giao dịch vẫn có thể nằm ở trạng thái chờ thanh toán; cần hoàn thành cấu hình IPN với VNPay trước, không sửa Return để tự xác nhận tiền.

## 5. Thanh toán tại quầy

Quầy nhận tiền mặt và QR trên màn hình hiện tại. Shop vẫn tạo URL [PAY 2.1.0](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html). Hướng dẫn PAY công khai không xác nhận quyền GenQR của terminal.

### Chuẩn bị CSDL

- Với CSDL mới, dùng `database/script.sql`. Với CSDL BookHub GMT+7 từ `73f3f1e`, sao lưu, tạm dừng tạo giao dịch, chờ các yêu cầu cũ hoàn tất hoặc hết hạn rồi chạy `python -X utf8 scripts/export_pos_qr_update.py` để xuất nội dung SQL. Lưu kết quả dạng UTF-8 và chạy bằng SSMS trên đúng CSDL. Thử trên bản sao trước. Tệp nâng cấp thêm hai cột lưu QR, cập nhật thủ tục tạo hóa đơn, xử lý IPN và chỉ cấp quyền ghi QR cho tài khoản dịch vụ.
- Cập nhật đồng bộ API và Admin. Dùng một worker cho bản nháp ghép máy. Cả hai chế độ cần tài khoản dịch vụ `BOOKSTORE_ONLINE_SQL_USER` và `BOOKSTORE_ONLINE_SQL_PASSWORD`. Khởi động lại API sau khi đổi cấu hình. Khi chưa sẵn sàng, đặt `BOOKSTORE_POS_VNPAY_ENABLED=0` để chỉ thu tiền mặt. Giữ endpoint IPN hoạt động cho giao dịch cũ.
- Không đổi merchant, khóa hoặc môi trường khi còn giao dịch chờ. Khi cần quay lại phiên bản trước, dừng tạo mới, đối soát các khoản chờ, tắt mô phỏng và giữ các cột bổ sung để bảo toàn lịch sử.

### Thử hóa đơn khi chưa có thanh toán thật

Dùng CSDL thử có `BookHub.GHN_ENV=staging`, URL Sandbox ở mục 1 hoặc để trống. Cấu hình máy chủ như sau.

```dotenv
BOOKSTORE_GHN_ENV=staging
BOOKSTORE_POS_VNPAY_ENABLED=1
BOOKSTORE_POS_VNPAY_SIMULATE=1
BOOKSTORE_POS_VNPAY_GENQR=0
```

Vào **Hóa đơn → Tạo hóa đơn**, thêm hàng, chọn **Chuyển khoản QR → Thanh toán qua VNPAY**. Kiểm tra dòng **Staging · Mô phỏng**. QR chỉ chứa văn bản thử, mã và số tiền. Không gửi yêu cầu sang VNPAY. Bấm **Đã chuyển khoản** để thử tạo hóa đơn. Giao dịch có tham chiếu `POST` + 19 ký tự hex, mã giao dịch `TEST-…`. Thao tác này ghi dữ liệu, trừ kho và ảnh hưởng doanh thu, ca và điểm hội viên nếu có. Không dùng CSDL bán hàng thật. API từ chối xác nhận thử cho mã cổng thanh toán, kể cả khi bật mô phỏng.

### Thử Merchant Hosted QR với VNPAY

[Bản đặc tả VPG_DTKN_HOSTEDQR 1.0.1, tháng 1/2024](https://github.com/user-attachments/files/26433247/VNPAYQR-GenQR-DeepLink-Techspec.pdf) được chia sẻ trên GitHub. Cần yêu cầu VNPAY đối chiếu bản hiện hành, xác nhận quyền Merchant Hosted QR cho đúng TmnCode và môi trường, URL, chữ ký mẫu và IPN HTTPS trước khi bật. Việc dùng được PAY chưa xác nhận các điều kiện này.

- Mục 2.2.1 và lịch sử sửa đổi ghi API 2.1.1, dù ô ví dụ còn ghi 2.1.0. Máy chủ gửi GET `vnp_Command=genqr` tới đường dẫn `/paymentv2/vpcpay.html`. Bản đặc tả ghi host `sandbox.vnpayment.vn`, còn cấu hình TEST của repo dùng `sandbox.vnpaytest.vn`. Quầy dùng chính `BOOKSTORE_VNPAY_PAYMENT_URL` và cặp TmnCode, Hash Secret của Shop. Chỉ bật nếu VNPAY xác nhận dùng chung được. Không thay URL Shop để thử phỏng đoán.
- Dùng số tiền SQL sau giảm giá nhân 100, tham chiếu `POS` + 20 ký tự hex, thời gian GMT+7 và hạn giữ tối đa 15 phút hoặc đến giờ kết ca. Gửi Return URL theo đặc tả, không mở nó. Không ép `vnp_BankCode`. Dùng HMAC-SHA512 với query sắp xếp và form-encode như PAY. Cần đối chiếu cách chuẩn hóa này với mẫu 2.1.1 của merchant. Không ghi URL đã ký, khóa hay nội dung QR vào log.
- Phản hồi JSON gồm `code`, `message`, `qrcontent`. Chỉ khi `code=00` và chuỗi QR hợp lệ (160–200 ký tự theo đặc tả), Admin mới dựng ảnh cục bộ. Mã này chưa chứng minh đã thu tiền. Cấu hình IPN ở mục 2. Chỉ IPN đúng chữ ký, terminal, tham chiếu, nội dung, số tiền, mã giao dịch và hai trạng thái thành công mới có thể lập hóa đơn.
- Khi đủ điều kiện, đặt `BOOKSTORE_POS_VNPAY_ENABLED=1`, `BOOKSTORE_POS_VNPAY_SIMULATE=0`, `BOOKSTORE_POS_VNPAY_GENQR=1`. Thử trên CSDL riêng và bằng công cụ TEST do VNPAY chỉ định. Kiểm tra mã trên máy ghép, số tiền, người nhận, IPN lặp, tồn kho và bản in. Không có nút xác nhận thủ công trong chế độ này.

### Xử lý tại quầy

- **Kiểm tra** chỉ đọc trạng thái. **Về danh sách** giữ giao dịch để mở lại từ **Hóa đơn**. Hai thiết bị cùng tài khoản ghép với một bản nháp dùng chung QR và hạn giữ.
- Chỉ thử lại trực tiếp khi lỗi trước lúc gửi hoặc tải lại QR đã lưu. Nếu mất phản hồi sau khi gửi, không phát lại yêu cầu GenQR. Đối chiếu với VNPAY trước khi **Dừng chờ** và quay lại giỏ. Dừng giữ hàng không hủy thanh toán tại ngân hàng.
- Khoản thành công muộn hoặc không đủ điều kiện lập hóa đơn chuyển sang **Cần đối soát**. Không thu lại. Kiểm tra **Báo cáo doanh thu → Đối soát VNPAY tại quầy** và xử lý hoàn tiền riêng. Chỉ giao hàng khi hệ thống có hóa đơn đã thanh toán.
