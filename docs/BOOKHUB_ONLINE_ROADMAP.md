# BookHub Online – trạng thái và lộ trình

## Kiến trúc hiện tại

BookHub chạy hai luồng bán riêng nhưng chia sẻ dữ liệu sản phẩm/tồn kho:

- Bán tại quầy: `HOA_DON`, `CHI_TIET_HOA_DON`.
- Bán online: `DON_HANG_ONLINE`, chi tiết đơn, lịch sử, giữ hàng, thanh toán, vận đơn và tracking.
- Nhân viên xác thực bằng SQL Login riêng; khách hàng xác thực bằng email/mật khẩu đã băm trong `KHACH_HANG`.
- Shop dùng SQL Login dịch vụ `bookhub_online_api` với role tối thiểu `rl_OnlineStoreApi`.
- Backend tính giá và kiểm tra tồn khả dụng; không tin giá hoặc trạng thái thanh toán từ frontend.

## Đã triển khai trong mã nguồn

### Database

Hai file `database/script.sql` và `database/sql_objects.sql` chứa schema cho storefront, tài khoản khách hàng, địa chỉ, giỏ hàng, đơn hàng, giữ hàng, thanh toán, vận đơn, tracking, quyền SQL tối thiểu, session và rate-limit dùng chung.

### Backend và bảo mật

- Catalog, tài khoản khách, giỏ hàng, sổ địa chỉ, checkout COD/VNPay, tra cứu đơn và lịch sử đơn.
- Idempotency checkout, transaction/locking tồn kho, giữ hàng có hạn và xử lý callback VNPay.
- IPN callback ghi log chẩn đoán an toàn (mã giao dịch, trạng thái và mã phản hồi; không ghi SecureHash/query string); có smoke-test route và hướng dẫn đăng ký IPN cho tài khoản Developer TEST.
- Worker nền tự động hoàn tất đơn ở trạng thái `DA_GIAO` sau 24 giờ tính từ `VAN_DON.NGAY_GIAO_THANH_CONG`; sweep chạy theo chu kỳ cấu hình của worker.
- Khách hàng đã đăng nhập có thể chủ động xác nhận `Hoàn tất đơn` sau khi nhận hàng; endpoint kiểm tra đúng chủ đơn, vận đơn giao thành công và ghi lịch sử. Thao tác lặp được xử lý idempotent.
- Session khách Shop và Admin lưu SQL Server, token chỉ lưu dạng SHA-256.
- Mật khẩu SQL nhân viên được lưu dạng Fernet ciphertext, khóa mã hóa ở `.env` ngoài database.
- Giới hạn đăng nhập và tra cứu đơn khách vãng lai dùng bảng rate-limit SQL; chỉ lưu hash của danh tính bucket.
- Health liveness/readiness, log request không có body/cookie/query string và log file luân phiên.

### Giao diện

- Shop: trang chủ, danh mục, tìm kiếm, chi tiết sản phẩm, giỏ hàng, checkout, tài khoản, địa chỉ, đơn hàng, tracking, tra cứu khách vãng lai và nút khách hàng chủ động hoàn tất đơn đã giao.
- Admin tự xin mã GHN khi chuẩn bị hàng, hỗ trợ in nhãn A5, đồng bộ vận đơn và đối soát COD. Quản lý hoặc Admin hủy đơn kèm lý do. Khi còn chờ lấy hàng, lý do chỉ hiện cho khách sau khi GHN xác nhận hủy.
- P1.1 đã bổ sung [bộ lọc việc cần xử lý](GHN_SETUP.md#lọc-đơn-cần-xử-lý), thời gian chờ, lần đồng bộ GHN gần nhất và hướng xử lý khi bị từ chối hủy. CSDL đang dùng cần [cập nhật P1.1](ONLINE_DATABASE_SETUP.md#cập-nhật-p11).
- P1.2 dùng [số đo từng sản phẩm](GHN_SETUP.md#thông-số-và-giới-hạn) cho kiện GHN và giữ phí khách đã chốt. Xem [cách cập nhật P1.2](ONLINE_DATABASE_SETUP.md#cập-nhật-p12).
- Trang Tổng quan hiển thị hàng sắp hết, hàng đã hết, tiến độ đơn online và hai nhóm **Chờ xác nhận**, **Chưa hoàn tất** cho Quản lý và Admin.
- Caddy phục vụ Shop và Admin qua HTTPS; Admin truy cập tại `/admin/`, dịch vụ nội bộ bind `127.0.0.1:12345`.

## Các hạng mục cần tiếp tục

### P0 – cần nghiệm thu trên máy chủ thật trước khi mở bán

1. Trên database mới, chạy `database/script.sql` rồi `database/sql_objects.sql`. Kiểm tra SQL Login `bookhub_online_api` chỉ thuộc role `rl_OnlineStoreApi` và thử quyền bằng tài khoản dịch vụ.
2. Sao lưu và bảo vệ file `.env`, đặc biệt `BOOKSTORE_SESSION_ENCRYPTION_KEY`; diễn tập backup/restore database.
3. Kiểm thử Shop/Admin sau restart backend, xác nhận phiên vẫn dùng được và đăng nhập lại nếu bị thu hồi.
4. Kiểm thử giới hạn tra cứu đơn qua IP thật sau Caddy; kiểm tra `Retry-After` khi vượt ngưỡng.
5. VNPay Sandbox trên `https://hungissmeee.ddns.net`: đã chạy giao dịch thành công và thất bại; SQL Server xác nhận IPN cập nhật đúng `THANH_CONG`/`THAT_BAI`, đơn thành công/đơn hủy và lịch sử. Bộ kiểm thử chữ ký, TmnCode, số tiền, callback lặp và callback giả lập vẫn cần được duy trì.
6. Thiết lập giám sát uptime bên ngoài và cảnh báo khi readiness lỗi. Log hiện được ghi cục bộ, chưa có hệ thống gom log/alert tập trung.

### P1 – hoàn thiện nghiệp vụ thương mại

1. Nhập số đo thực tế cho danh mục và đối chiếu cước với kiện đã cân tại kho.
2. Hậu mãi đơn online: yêu cầu đổi/trả, duyệt, kiểm tra hàng hoàn, cập nhật tồn và ghi nhận hoàn tiền có mã tham chiếu đối soát.
3. Tài khoản khách: xác minh email, quên/đặt lại mật khẩu, cập nhật hồ sơ và quy trình khóa/mở tài khoản.
4. Voucher online: mã khuyến mãi, điều kiện, thời hạn, hạn mức, số lượt và chống áp dụng trùng.
5. Email/SMS xác nhận đơn, thanh toán, vận chuyển, hủy và hoàn tiền.

### P2 – tối ưu và tăng trưởng

1. Dashboard doanh thu online/offline, tỷ lệ chuyển đổi, hàng bán chạy, đơn hủy và hiệu quả voucher.
2. Tìm kiếm nâng cao, đánh giá sách, yêu thích và gợi ý sản phẩm.
3. Đối soát điều chỉnh cước sau khi GHN cân lại và hỗ trợ đơn nhiều kiện.
4. Tối ưu chỉ mục/truy vấn, phân trang lịch sử, cache catalog và kiểm thử tải.
5. Tách môi trường staging/production và CI/CD có bước phê duyệt triển khai.

## Quy tắc vận hành

`Tồn khả dụng = SAN_PHAM.SLTON - tổng số lượng giữ còn hiệu lực`.

- Giữ hàng không giảm tồn vật lý ngay.
- Checkout phải tạo đơn, chi tiết và giữ hàng trong cùng transaction.
- Hủy/hết hạn giải phóng giữ hàng đúng một lần.
- Xuất kho giảm tồn vật lý và đổi trạng thái giữ hàng sang `DA_XUAT` cùng transaction.
- Đơn online mới luôn lấy phí từ GHN. Khi GHN xác nhận giao thành công, BookHub chuyển đơn sang `DA_GIAO`.
- Từ thời điểm `VAN_DON.NGAY_GIAO_THANH_CONG`, khách hàng có thể chủ động hoàn tất; nếu không thao tác, worker tự chuyển `DA_GIAO` sang `DA_HOAN_TAT` sau 24 giờ. Không cho nhân viên hoàn tất thủ công.
- Trạng thái thanh toán COD vẫn được đối soát riêng; hoàn tất đơn không tự đồng nghĩa với COD đã thu.
- VNPay chỉ được xác nhận bởi IPN hợp lệ; Return URL không phải bằng chứng thanh toán thành công.
- Không hủy đơn đã thanh toán trước khi quy trình hoàn tiền được ghi nhận.

## Tiêu chí nghiệm thu

CI xanh là điều kiện cần, không thay cho nghiệm thu trên server thật:

- [ ] Backup database và file .env được lưu ngoài máy chủ.
- [ ] Restore thử vào database riêng và kiểm tra tính toàn vẹn.
- [ ] Session Shop/Admin vẫn sử dụng được sau restart và trên worker khác.
- [ ] Rate-limit hoạt động đúng qua Caddy với IP client thực.
- [ ] Checkout COD/VNPay, callback lặp, hủy đơn, xuất kho và chống oversell được kiểm thử.
- [ ] Admin phân quyền đúng giữa Quản lý và Nhân viên kho.
- [x] VNPay Sandbox thành công/thất bại được xác nhận trên tên miền HTTPS và SQL Server.
- [ ] Kiểm thử trên SQL Server thật: vận đơn giao thành công, khách chủ động hoàn tất, worker tự hoàn tất sau 24 giờ và hai cơ chế chạy đồng thời không ghi lịch sử trùng.
- [ ] Quy trình vận đơn, đổi trả và đối soát COD/VNPay có người chịu trách nhiệm và nhật ký kiểm toán.
