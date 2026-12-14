# BookHub Online – Trạng thái triển khai và lộ trình tiếp theo

## Mục tiêu và kiến trúc

BookHub bổ sung kênh bán trực tuyến song song với bán hàng tại quầy. Hai kênh dùng chung dữ liệu sản phẩm và tồn kho nhưng lưu nghiệp vụ đơn hàng riêng:
- Bán tại quầy: `HOA_DON`, `CHI_TIET_HOA_DON`.
- Bán trực tuyến: `DON_HANG_ONLINE`, `CHI_TIET_DON_HANG_ONLINE`, lịch sử đơn, giữ hàng và giao dịch thanh toán.
- Khách hàng đăng nhập bằng email và mật khẩu đã băm trong `KHACH_HANG`; nhân viên đăng nhập bằng SQL Login của hệ thống quản trị.
- Backend tự tính giá, phí giao hàng và tồn kho khả dụng. Frontend không phải nguồn dữ liệu tin cậy cho giá hoặc trạng thái thanh toán.
- Không lưu số thẻ, CVV hoặc thông tin xác thực thanh toán trong SQL Server.

## Trạng thái hiện tại

### 1. Cơ sở dữ liệu – đã triển khai

Migration 027–033 đã xây dựng và mở rộng:
- Thuộc tính hiển thị trực tuyến và ảnh sản phẩm.
- Tài khoản khách hàng, sổ địa chỉ và giỏ hàng của cả khách đã đăng ký/khách vãng lai.
- Đơn hàng online, chi tiết chụp lại giá/tên/VAT và lịch sử trạng thái.
- Giữ hàng có thời hạn, giao dịch thanh toán, vận đơn và lịch sử tracking.
- Role SQL giới hạn quyền cho API; không cấp `db_owner`, không cho API đọc giá vốn hoặc tự sửa tồn kho.
- Quyền địa chỉ khách hàng và đọc thông tin vận đơn cho storefront được cấp qua migration 033.

Các migration cần áp dụng theo thứ tự trong `database/script.sql` hoặc theo hướng dẫn triển khai. Khi cập nhật máy chủ hiện hữu, kiểm tra trạng thái migration và backup trước khi chạy bản mới.

### 2. Backend storefront – đã triển khai

- Danh sách, tìm kiếm, sắp xếp, lọc thể loại và chi tiết sản phẩm đang được bật bán online.
- Phiên khách vãng lai, CSRF, đăng ký/đăng nhập/đăng xuất khách hàng; giỏ hàng được hợp nhất khi đăng nhập.
- Giỏ hàng CRUD và kiểm tra tồn khả dụng.
- Sổ địa chỉ CRUD, đặt mặc định; lịch sử đơn hàng theo tài khoản; tra cứu khách vãng lai bằng mã đơn và số điện thoại.
- Checkout COD/VNPay dùng transaction, khóa kiểm tra tồn, tạo chi tiết đơn và giữ hàng; backend không lấy giá từ client.
- Idempotency ở backend để chống tạo đơn trùng khi cùng phiên gửi lại cùng khóa.
- VNPay redirect và kiểm tra chữ ký HMAC-SHA512 ở IPN; trạng thái ghi nhận bởi IPN, không tin vào trang Return của trình duyệt.
- API quản lý đơn cho nhân viên: danh sách, chi tiết, chuyển trạng thái, xuất kho khi chuyển sang giao và xác nhận đã thu COD theo quyền.

### 3. Giao diện – đã triển khai phần cốt lõi

- Shop: trang chủ, danh mục, tìm kiếm, chi tiết sách, giỏ hàng, checkout, tài khoản, sổ địa chỉ, lịch sử/chi tiết đơn và tra cứu khách vãng lai.
- Admin: phân hệ đơn hàng online bên cạnh các phân hệ quản lý hiện có.
- Caddy phục vụ Shop công khai qua HTTPS và proxy API về backend; Admin vẫn chạy cổng riêng, không nên public trực tiếp.

## Các hạng mục cần ưu tiên tiếp

### Ưu tiên 0 – ổn định và an toàn trước khi mở bán thật

1. Triển khai bản mới trên staging/backup, chạy migrations còn thiếu, xác nhận quyền của SQL Login online bằng chính tài khoản dịch vụ.
2. Kiểm thử thủ công toàn bộ luồng guest và customer: đăng ký, đăng nhập, hợp nhất giỏ, lưu địa chỉ, đặt COD, đặt VNPay, callback thành công/thất bại/lặp lại, hủy đơn và kiểm tra tồn.
3. Bổ sung giới hạn tần suất cho tra cứu đơn khách vãng lai; chỉ trả dữ liệu cần thiết và tránh để lộ địa chỉ/chi tiết cá nhân quá mức.
4. Chuyển session và rate-limit từ RAM sang kho dùng chung (SQL/Redis) trước khi chạy nhiều worker, nhiều bản backend hoặc cần giữ phiên qua lần restart. Hiện backend chủ ý giới hạn một worker.
5. Thêm log có cấu trúc, health check, theo dõi lỗi/latency, quy trình backup và phục hồi database; không ghi token, mật khẩu, CSRF hoặc dữ liệu thanh toán vào log.
6. Kiểm tra lại chứng chỉ HTTPS, firewall, Caddy, IPN URL và bí mật VNPay thật; không dùng credential sandbox ở production.

### Ưu tiên 1 – hoàn thiện nghiệp vụ thương mại

1. Quản lý vận đơn: nhân viên tạo/cập nhật hãng vận chuyển, mã vận đơn, URL tra cứu và lịch sử trạng thái; hiện storefront đọc được dữ liệu tracking nhưng phần quản trị tracking cần hoàn thiện.
2. Hậu mãi: yêu cầu đổi/trả, duyệt yêu cầu, nhập kho hàng hoàn, hoàn tiền và đối soát giao dịch VNPay/COD.
3. Tài khoản khách: xác minh email, quên/đặt lại mật khẩu, chỉnh sửa hồ sơ và quy trình khóa/mở tài khoản.
4. Khuyến mãi/voucher online: quy tắc áp dụng, thời hạn, giới hạn lượt, ngân sách, chống dùng trùng; hiện đơn online chưa áp dụng khuyến mãi.
5. Thông báo email/SMS: xác nhận đơn, trạng thái thanh toán, giao hàng, hủy và hoàn tiền.

### Ưu tiên 2 – vận hành và tăng trưởng

1. Phân trang lịch sử đơn, lọc đơn quản trị, tối ưu truy vấn và chỉ mục khi dữ liệu tăng.
2. Dashboard doanh thu online/offline, tỷ lệ chuyển đổi, hàng bán chạy, đơn hủy và hiệu quả khuyến mãi.
3. Tìm kiếm nâng cao, lọc giá/tác giả/NXB, đánh giá sách, yêu thích và gợi ý sản phẩm.
4. Tích hợp đơn vị vận chuyển, tính phí theo khu vực/khối lượng và đồng bộ tracking tự động.
5. Tách cấu hình staging/production, CI/CD có bước phê duyệt triển khai và kiểm thử hồi quy sau deploy.

## Quy tắc tồn kho và đơn hàng

`SL khả dụng = SAN_PHAM.SLTON - tổng số lượng giữ còn hiệu lực`.

- Giữ hàng không trừ tồn vật lý ngay.
- Checkout phải kiểm tra tồn khả dụng và tạo đơn/chi tiết/giữ hàng trong cùng transaction.
- Hủy hoặc hết hạn giải phóng giữ hàng đúng một lần.
- Khi xuất đơn, trừ tồn vật lý và chuyển giữ hàng sang `DA_XUAT` trong cùng transaction.
- VNPay chỉ xác nhận giao dịch khi IPN có chữ ký hợp lệ, đúng mã terminal, đúng mã đơn và đúng số tiền.
- Không cho phép hủy đơn đã thanh toán trước khi xử lý quy trình hoàn tiền phù hợp.

## Kiểm thử và tiêu chí nghiệm thu

CI gồm unit/API tests, build frontend, Playwright và kiểm thử schema/SQL Server trên database CI dùng một lần. CI xanh là điều kiện cần, không thay cho nghiệm thu trên máy chủ thật.

Trước khi bật bán thật, cần hoàn thành checklist:
- [ ] Chạy migrations trên bản backup/staging và xác minh role quyền tối thiểu.
- [ ] Guest checkout và customer checkout chạy đủ COD/VNPay.
- [ ] Không tạo đơn trùng khi double-click, retry hoặc timeout response.
- [ ] Không oversell khi hai khách đặt đồng thời; tồn vật lý chỉ giảm khi xuất hàng.
- [ ] Hủy/timeout/thanh toán thất bại giải phóng giữ hàng và đồng bộ trạng thái thanh toán.
- [ ] Admin phân quyền đúng giữa Quản lý, Nhân viên kho và các vai trò khác.
- [ ] Backup/restore, cảnh báo lỗi và hướng dẫn xử lý sự cố đã được diễn tập.
- [ ] Kiểm thử trên HTTPS host thật và xác minh IPN từ VNPay sandbox/live.

