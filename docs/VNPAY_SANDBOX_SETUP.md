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

Quầy dùng chung terminal, Return URL và IPN HTTPS của Shop ở mục 1. Giao dịch tại quầy có mã bắt đầu bằng `POS`. Shop vẫn dùng mã số. Cả hai dùng chung hàm tạo liên kết [VNPAY PAY 2.1.0](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) và để VNPAY hiển thị các phương thức mà terminal hỗ trợ. Liên kết gửi đi không có `vnp_BankCode`.

Nếu quầy báo **Ngân hàng thanh toán không được hỗ trợ** trong khi Shop vẫn hoạt động, hãy cập nhật và khởi động lại API. Đóng trang lỗi, kiểm tra trạng thái giao dịch và xác minh khách chưa bị trừ tiền. Nếu yêu cầu còn chờ và còn hạn, mở lại từ **Hóa đơn** để lấy liên kết mới. Tránh dùng lại liên kết cũ có `vnp_BankCode=VNPAYQR`.

### Trước khi bật

1. Trên bản đang dùng, [nâng cấp SQL](ONLINE_DATABASE_SETUP.md#nâng-cấp-thanh-toán-hóa-đơn-tại-quầy). Dùng CSDL riêng để thử nghiệm. **Sandbox không chuyển tiền thật nhưng IPN thành công vẫn lập hóa đơn và trừ kho trong CSDL đang kết nối.**
2. Trong `.env` của máy chủ, kiểm tra `BOOKSTORE_ONLINE_SQL_USER`, `BOOKSTORE_ONLINE_SQL_PASSWORD` và năm biến `BOOKSTORE_VNPAY_*` ở mục 1. Khai báo IPN trong cổng quản trị VNPAY. Nếu Shop đã nhận được IPN thì quầy dùng lại chính địa chỉ này.
3. Quầy tự bật khi đủ cấu hình. Đặt `BOOKSTORE_POS_VNPAY_ENABLED=0` để tắt riêng VNPAY tại quầy. Khi tắt hoặc thiếu cấu hình, thu ngân phải kiểm tra tiền vào tài khoản và xác nhận thủ công. Khởi động lại API sau khi chỉnh `.env`.
4. Với giao dịch thật, dùng terminal, khóa và Payment URL chính thức do VNPAY cấp. Kiểm tra HTTPS, đồng hồ máy chủ và IPN với VNPAY trước khi thu tiền. Kết thúc các yêu cầu đang chờ trước khi đổi môi trường hoặc đổi khóa.

### Nghiệm thu

- Vào **Hóa đơn → Tạo hóa đơn**, thêm hàng, chọn **Chuyển khoản → Thanh toán qua VNPAY**. Kiểm tra cảnh báo Sandbox, tổng tiền sau khuyến mãi và hạn giữ. Số tiền qua VNPAY phải là số nguyên đồng dương. Nếu có phần lẻ, có thể dùng tiền mặt.
- Máy thu ngân mở cửa sổ VNPAY. Nếu trình duyệt chặn cửa sổ, bấm **Mở trang VNPAY**. Đối chiếu người nhận và số tiền, rồi chọn phương thức thanh toán trên trang VNPAY. Chỉ chọn QR khi VNPAY hiển thị tùy chọn này. Với Sandbox, dùng công cụ thử nghiệm theo chỉ dẫn của VNPAY. Khi trình duyệt báo thành công, BookHub vẫn phải nhận được IPN hợp lệ. Quầy giữ hàng tối đa 15 phút, đến giờ kết ca nếu sớm hơn. Chỉ giao hàng khi BookHub hiển thị hóa đơn đã thanh toán. Kiểm tra mã VNPAY trên bản in 80 mm và tồn kho.
- Chọn **Về danh sách** để đóng cửa sổ mà vẫn giữ yêu cầu. Mở lại từ danh sách **Hóa đơn**. Nếu khách đã bị trừ tiền, kiểm tra mã giao dịch với VNPAY trước khi yêu cầu thanh toán lại.
- Đóng cửa sổ VNPAY và kiểm tra với khách trước khi bấm **Dừng chờ** để giải phóng hàng tại quầy. Liên kết đã mở vẫn có thể thu tiền tại cổng. Nếu khách thanh toán muộn, hoặc kho và ca không còn đáp ứng, BookHub hiển thị **Cần đối soát** kèm mã giao dịch và số tiền. Quản lý đối chiếu trên cổng VNPAY và xử lý hoàn tiền riêng. Hủy hóa đơn đã lập cũng không tự hoàn tiền ngân hàng.
- Nếu thiếu chi tiết giỏ hàng hoặc tổng sau giảm giá khác số tiền VNPAY đã thu, BookHub ghi nhận **Cần đối soát**, giữ nguyên tồn kho và chưa lập hóa đơn. Kiểm tra dữ liệu gốc trước khi giao hàng hoặc hoàn tiền.
- Vào **Báo cáo doanh thu → Đối soát VNPAY tại quầy**. Tìm theo mã tham chiếu `POS…`, mã giao dịch VNPAY, số hóa đơn hoặc trạng thái. [Hướng dẫn đối chiếu tiền bán hàng](../web/README.md#đối-chiếu-tiền-bán-hàng).
