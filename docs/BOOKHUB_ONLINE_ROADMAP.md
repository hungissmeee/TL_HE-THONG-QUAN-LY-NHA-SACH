# BookHub Online · Lộ trình sau P1.3C

**Đã triển khai P1.3A–C** trên nhánh `feature/bookhub-online`. Nhân viên tiếp nhận trả toàn bộ đơn, kiểm hàng và ghi nhận hoàn tiền ngay trong chi tiết đơn. Xem [quy trình và cách thử](GHN_SETUP.md#trả-hàng-online). Đổi sang sản phẩm thay thế thuộc P1.3D.

| Ưu tiên | Kết quả cần đạt | Trạng thái |
| --- | --- | --- |
| [P0](#p0) | Khôi phục được dữ liệu và vận hành ổn định trên máy chủ thật | Nghiệm thu song song, trước khi mở bán |
| [P1.2](#p12) | Đối chiếu số đo mẫu với kiện thật và cước GHN | Đã có mã nguồn, cần cân đo tại kho |
| [P1.3](#p13) | Tiếp nhận yêu cầu trả hàng, kiểm hàng, ghi nhận hoàn tiền và xử lý đổi hàng | Đã có P1.3A–C, còn P1.3D |
| [P1.4–P1.6](#p14-đến-p16) | Quản trị tài khoản khách, voucher và thông báo đơn hàng | Đã có voucher, còn quản trị tài khoản và thông báo |
| [P2](#p2) | Báo cáo hai kênh, vận chuyển, hiệu năng và trải nghiệm Shop | Xếp thứ tự theo số liệu vận hành |

## P1.2

### Những phần đã có trong mã nguồn

- **Shop** hỗ trợ đăng ký, xác minh email, quên và đổi mật khẩu, cập nhật hồ sơ, sổ địa chỉ, giỏ hàng, thanh toán COD hoặc VNPay, tra cứu và theo dõi đơn. Khách đã đăng nhập có thể xác nhận hoàn tất đơn đã giao.
- **Admin** có cùng nhận diện Lạc Việt với Shop. Nhân viên nhập khối lượng, dài, rộng và độ dày hoặc chiều cao ngay trong biểu mẫu sản phẩm. [Danh mục mẫu](../database/seeds/README.md) có đủ bốn số đo cho SP001–SP500, gồm cả giá trị ước tính.
- [Tổng quan](WEB_PUBLIC_DEPLOYMENT.md#theo-dõi-công-việc-trên-trang-tổng-quan) hiển thị doanh thu ngày, tháng, quý và xếp hạng bán chạy theo quyền. Cảnh báo kho tách hàng sắp hết (ngưỡng tùy chọn, mặc định 5) và hết hàng. Mục **Đơn cần xử lý** của Quản lý và Admin chỉ có **Chờ xác nhận** và **Chưa hoàn tất**. Đơn đang trả nằm trong nhóm **Chưa hoàn tất** đến khi ghi nhận hoàn tiền. Từ bước đang chuẩn bị, bỏ qua đơn thiếu mã trên vận đơn mới nhất. Đơn chờ VNPay được đếm riêng và chưa thể xác nhận.
- **Đơn hàng online** có xem trước vận đơn, tạo và khôi phục mã GHN, in nhãn A5, đồng bộ hành trình, hủy có lý do và đối soát COD. Giữ các [bộ lọc nghiệp vụ](GHN_SETUP.md#lọc-đơn-cần-xử-lý) tại đây cùng thời gian chờ và mốc đồng bộ gần nhất. Không thêm lại khối cảnh báo tổng hợp.
- **Hàng hoàn do vận chuyển** đã có thao tác kiểm nhận toàn bộ kiện đủ điều kiện bán lại sau khi chốt hủy. Với đơn VNPay đã thu tiền, Quản lý hoặc Admin xác nhận đã hoàn tiền sau khi đối chiếu chứng từ bên ngoài. Hai thao tác độc lập.

### Việc còn lại tại kho

- [ ] Kiểm tra `KHOI_LUONG_G`, `DAI_MM`, `RONG_MM` và `CAO_MM` trong `SAN_PHAM` sau khi nạp [danh mục mẫu](../database/seeds/README.md).
- [ ] Cân thử một cuốn mỏng, một cuốn bìa cứng, một hộp bút và một kiện nhiều món. Ghi mã sản phẩm, số lượng, số đo dự kiến và thực tế, cước khách đã chốt, cước GHN báo và nguyên nhân lệch. Ưu tiên [các số đo ước tính](../database/seeds/README.md#nguồn-và-cách-ước-tính-số-đo).
- [ ] Sửa số đo **một đơn vị bán** trong Admin, chưa cộng bao bì. Lấy lại báo giá trên Shop và kiểm tra đơn cũ vẫn giữ thông số kiện, phí và tiền thu hộ đã chốt.

Với **hai cuốn SP068**, mỗi cuốn 135 g và 176 × 113 × 11 mm, hệ thống cộng bao bì mặc định 100 g và 20 mm để tính ra kiện **370 g, 18 × 12 × 5 cm**. Đây là kết quả dự kiến của [quy tắc đóng gói](GHN_SETUP.md#thông-số-và-giới-hạn). Kho cần cân kiện thật để đối chiếu.

## P1.3

### Trả hàng sau khi khách đã nhận

| Tình huống | Cách xử lý |
| --- | --- |
| GHN không giao được và trả kiện về kho | Dùng luồng vận chuyển hiện có. Khi đủ điều kiện, chốt hủy rồi kiểm nhận toàn bộ kiện một lần. |
| Khách muốn trả sau khi đã nhận | Chỉ trả toàn bộ đơn. Theo dõi tiến độ ngay trên trạng thái đơn và giữ lịch sử giao thành công. |
| Khách mang hàng mua tại quầy đến đổi trả | Giữ quy trình phiếu đổi trả theo hóa đơn tại quầy. |

### P1.3A · Tiếp nhận và duyệt yêu cầu

- [x] **Shop → Liên hệ nhân viên**. Khách đăng nhập nhắn tin từ mọi trang, kể cả khi chưa đặt hàng. Mỗi tài khoản có một lịch sử riêng. Khi muốn trả hàng, khách gửi mã đơn và lý do. Tin nhắn không tự tạo phiếu.
- [x] **Admin → Bán hàng → Tin nhắn khách hàng**. Nhân viên kho, Quản lý và Admin mở trang riêng để tìm khách theo tên hoặc mã và trả lời. Biểu tượng trên thanh đầu trang dẫn tới hộp thư và hiển thị số khách **Chờ trả lời** (tin cuối do khách gửi). Trên điện thoại, dùng mũi tên quay lại danh sách. Khi chuyển giữa các khách trên trang, hệ thống giữ bản nháp riêng cho từng người. Bản nháp được xóa khi rời trang. Hộp thư và cuộc trò chuyện nhận cập nhật qua SSE và tự tải tin thiếu khi kết nối lại.
- [x] **Lập phiếu trả hàng**. Nhân viên xác minh người liên hệ, mở đúng đơn và chọn kênh Chat, Điện thoại hoặc Trực tiếp. Kênh Chat yêu cầu có tin của chủ đơn từ lúc đặt hàng. Nhân viên đối chiếu mã đơn và nội dung trước khi lập phiếu. Khách mua vãng lai được nhân viên tiếp nhận ngoài chat sau khi xác minh.
- [x] **Điều kiện**. Khi lập phiếu, đơn phải ở `DA_GIAO` hoặc `DA_HOAN_TAT`. Vận đơn mới nhất phải có mã, đã giao thành công và còn trong hạn 7 ngày kể từ `NGAY_GIAO_THANH_CONG`. Tự hoàn tất sau 24 giờ không đặt lại thời hạn. Mọi mặt hàng phải khớp số lượng gốc. Đơn chỉ có một yêu cầu đang xử lý.
- [x] **Admin → Đơn hàng online → Trạng thái đơn hàng → Chờ duyệt trả hàng**. Quản lý hoặc Admin quyết định toàn bộ phiếu một lần. Duyệt chuyển sang *Chờ gửi trả hàng*. Từ chối phải ghi lý do. Có thể lập lại nếu còn hạn. Sau hạn vẫn xử lý được phiếu đã lập đúng hạn.
- [x] **Lịch sử**. Chủ đơn xem kết quả và phản hồi trong chi tiết đơn. Nhân viên xem thêm người lập, kênh tiếp nhận và người duyệt. Quá trình trả hàng hiển thị trong lịch sử xử lý của đơn. Khi có yêu cầu đang xử lý, cả khách lẫn tác vụ 24 giờ đều không thể hoàn tất đơn.
- [x] **[Vận chuyển hàng trả](GHN_SETUP.md#trả-hàng-online)**. Dùng vận đơn giao đi nếu khách từ chối nhận. Với phiếu sau giao đã duyệt, tạo vận đơn ngược GHN, ghi nhận mã khách tự gửi hoặc nhận tại quầy. Khi hàng về chỉ ghi nhận để chờ kiểm tra.

### P1.3B · Kiểm nhận từng món

- [x] Kho đối chiếu toàn bộ đơn gốc và khai số lượng hỏng từng dòng. Chưa đủ hàng thì chờ bổ sung. Đơn cũ có nhiều phiếu cần nhận đủ các kiện đã duyệt.
- [x] Mỗi đơn có một biên bản. Chỉ cộng lại hàng bán được, cập nhật giá vốn bình quân và ghi thẻ kho trong cùng giao dịch. Hàng hỏng được ghi nhận là tổn thất.
- [x] Với ba cuốn trả đủ, một cuốn hỏng, tồn bán được tăng hai. Gửi lại biên bản hoặc hai người kiểm cùng lúc chỉ cập nhật một lần.

### P1.3C · Ghi nhận hoàn tiền

- [x] Hoàn đủ số thực thu gồm tiền hàng sau giảm và phí giao đã thu. Đơn COD phải đối soát trước. Hàng hỏng vẫn hoàn đủ tiền.
- [x] Quản lý hoặc Admin xác nhận sau khi đã trả khách bên ngoài BookHub. Ghi nhận phương thức, chứng từ, thời điểm và người xác nhận. Chủ đơn có thể xem kết quả. Đơn nội bộ chỉ mô phỏng trên staging.
- [x] Kiểm thử COD, VNPay, giảm giá, hàng hỏng toàn bộ, hai người xác nhận đồng thời, chứng từ trùng và số tiền sai.

### P1.3D · Đổi hàng

- [ ] Liên kết hàng trả với đơn thay thế. Kiểm tra và giữ tồn cho món thay thế trước khi hẹn giao. Ghi rõ tiền bù hoặc hoàn chênh lệch.
- [ ] **Nghiệm thu** khi món thay thế vừa hết hàng, hủy đổi hoặc thao tác gửi lại. Không xuất kho hai lần, không vừa đổi vừa hoàn toàn bộ cho cùng một món.

### Nghiệm thu P1.3A

| Tình huống thử | Kết quả mong đợi |
| --- | --- |
| Đơn đã giao ba cuốn. Khách đề nghị trả hai | API từ chối. Nhân viên chỉ lập được yêu cầu trả đủ ba cuốn. |
| Nhân viên gửi lại phiếu do mất mạng hoặc hai người cùng lập phiếu | Trả về yêu cầu đã tạo khi gửi lặp. Chỉ một yêu cầu được tạo. |
| Quản lý từ chối yêu cầu | Khách thấy lý do. Nếu còn trong hạn, nhân viên có thể lập lại phiếu cho toàn bộ đơn. |
| Nhân viên lập phiếu trước và sau khi hết hạn | API xét thời điểm giao thành công. Tự hoàn tất đơn không làm bắt đầu lại thời hạn. |
| Khách khác hoặc tra cứu vãng lai | Không đọc hay ghi được hội thoại của chủ đơn và không xem được phiếu. |
| Khách chưa có đơn gửi tin từ trang chủ | Admin thấy hội thoại ngay. Chỉ khách đó và nhân viên được phân quyền đọc được tin. |
| Nhân viên trả lời khi khách thu gọn chat | Khách thấy báo tin mới. Hội thoại rời bộ lọc chờ trả lời. |
| Mất mạng, kết nối lại hoặc đổi trang | Lịch sử liền mạch, tin bị lỡ xuất hiện đúng một lần. |
| Đơn chưa giao | Có thể trao đổi qua chat. API từ chối lập phiếu. |
| Hai quản lý duyệt và từ chối cùng lúc | Chỉ một quyết định có hiệu lực. Người thao tác sau thấy trạng thái mới. |
| Khách xác nhận hoặc tác vụ nền tự hoàn tất đơn lúc đang chờ duyệt | Giữ trạng thái chờ duyệt trả hàng. Không ghi thêm sự kiện hoàn tất. |
| GHN hoàn kiện, đơn cũ thiếu mã vận đơn, hoặc đơn đã hủy | Không tạo yêu cầu trả sau giao khi thiếu bằng chứng giao thành công. Quy trình hủy và nhập lại cũ vẫn hoạt động. |

## P1.4 đến P1.6

| Mốc đề xuất | Phạm vi | Dấu hiệu hoàn thành |
| --- | --- | --- |
| P1.4 · Quản trị khách hàng | Tìm khách, xem lịch sử đơn theo quyền, khóa và mở tài khoản có lý do | Khi khóa, hệ thống thu hồi các phiên đang dùng. Mở khóa cho phép đăng nhập lại và giữ nguyên đơn cũ. |
| P1.5 · Voucher online | [Một mã nhập tay trên mỗi đơn](VOUCHERS.md). Kho mã công khai, giới hạn theo tài khoản, ngưỡng tiền và số lượng, giảm theo bộ và phí giao. | Kiểm tra trần giảm, đơn cuối vượt ngân sách, cạnh tranh lượt cuối, trả lượt khi hủy, sửa mã chưa dùng và khóa chứng từ. |
| P1.6 · Thông báo đơn hàng | Ưu tiên email khi đặt, thanh toán, giao, hủy và hoàn tiền. Xem xét SMS sau khi có chi phí và sự đồng ý | Gửi lại sau lỗi tạm thời. Cùng một sự kiện không phát thông báo trùng. Lỗi gửi thư không làm mất đơn. |

## P2

| Thứ tự đề xuất | Hạng mục | Cách nghiệm thu |
| --- | --- | --- |
| P2.1 | Đã có [báo cáo hai kênh](REPORTS.md), đề xuất nhập hàng, lợi nhuận gộp theo kênh và theo voucher | Đối chiếu theo giờ Việt Nam, phân biệt ngày đặt và ngày giao. Xem thêm [đề xuất cho khuyến mãi](VOUCHERS.md#đánh-giá-và-hướng-điều-chỉnh). |
| P2.2 | Đối soát cước sau khi GHN cân lại, sau đó hỗ trợ nhiều kiện | Tra được chênh lệch từng vận đơn. Hai kiện giao khác thời điểm không gây xuất kho hoặc tính COD hai lần. |
| P2.3 | Truy vấn, phân trang lịch sử, bộ nhớ đệm danh mục và kiểm thử tải | Ghi số liệu trước và sau trên cùng dữ liệu và tải. Kiểm tra lại giá, tồn tại thời điểm đặt hàng. |
| P2.4 | Tìm kiếm nâng cao, yêu thích, đánh giá sách và gợi ý | Thử với tên có dấu, không dấu và tên bộ truyện. Yêu thích tách theo tài khoản. Chỉ người mua đủ điều kiện được đánh giá. |
| P2.5 | Tự động hóa triển khai có phê duyệt | Thử nâng cấp và quay lại phiên bản trước trên môi trường riêng. Kiểm tra tương thích CSDL và tách cấu hình thử nghiệm với cấu hình thật. |

## P0

### Nghiệm thu vận hành trước khi mở bán

Có thể làm song song với P1.3. Khi đánh dấu hoàn thành, ghi môi trường, phiên bản, người kiểm tra và kết quả đã loại thông tin nhạy cảm. Xem [hướng dẫn vận hành Windows và Caddy](WEB_PUBLIC_DEPLOYMENT.md#11-nghiệm-thu-vận-hành-trước-khi-mở-bán).

- [ ] **Quản trị CSDL** lưu bản sao CSDL và `.env` được bảo vệ ngoài máy chủ. Thử [sao lưu](../scripts/backup_database.ps1) và [khôi phục vào CSDL riêng](../scripts/restore_database_test.ps1), kiểm tra toàn vẹn, số đơn và quyền của `bookhub_online_api` trong `rl_OnlineStoreApi`.
- [ ] **Vận hành** kiểm tra phiên Shop và Admin sau khởi động lại, giữa các tiến trình và sau thu hồi. Giữ khóa `BOOKSTORE_SESSION_ENCRYPTION_KEY`. Kiểm tra tác vụ hết hạn, tự hoàn tất và đồng bộ GHN đã chạy.
- [ ] **Vận hành** kiểm tra HTTPS, IP khách thực qua Caddy và kết quả tra cứu đơn liên tiếp. Thử cảnh báo bên ngoài khi dịch vụ mất kết nối hoặc chưa sẵn sàng. Xác nhận người nhận cảnh báo.
- [x] **VNPay Sandbox** đã ghi nhận giao dịch thành công và thất bại qua IPN trên tên miền HTTPS trong lần nghiệm thu trước. [Hướng dẫn thử lại](VNPAY_SANDBOX_SETUP.md).
- [ ] **Bán hàng và kho** thử COD, VNPay, thanh toán đến muộn, hủy, giữ chỗ, xuất kho và hai kênh cùng bán món cuối. Thử callback lặp, sai chữ ký, sai mã cửa hàng và sai số tiền trong môi trường thử.
- [ ] **Quản lý** kiểm tra quyền Quản lý, Admin và Nhân viên kho. Thử giao thành công, khách bấm hoàn tất đồng thời với tác vụ 24 giờ, kiểm tra chỉ có một lần chuyển trạng thái. Phân công người phụ trách vận đơn, hàng hoàn và đối soát tiền.

## Quy tắc giữ nguyên khi triển khai

- Bán tại quầy dùng `HOA_DON`. Shop dùng `DON_HANG_ONLINE`. Cả hai cùng dùng tồn khả dụng bằng `SAN_PHAM.SLTON` trừ số lượng đang giữ còn hiệu lực.
- Backend tính giá, kiểm tra tồn và chống tạo đơn trùng khi khách gửi lại. Tạo đơn, chi tiết và giữ hàng trong cùng giao dịch. Giữ chỗ chưa trừ tồn vật lý. Hủy hoặc hết hạn giải phóng giữ hàng một lần. Xuất kho trừ tồn và chuyển giữ hàng sang `DA_XUAT` cùng lúc.
- Đơn online mới cần báo giá GHN hợp lệ. Khi hủy đơn đang chờ lấy hàng, chỉ công bố lý do cho khách sau khi GHN xác nhận hủy. Khi giao thành công, khách có thể hoàn tất hoặc hệ thống tự hoàn tất sau 24 giờ tính từ `VAN_DON.NGAY_GIAO_THANH_CONG`. Nhân viên không tự đánh dấu hoàn tất. COD được đối soát riêng.
- VNPay chỉ ghi nhận thành công qua IPN hợp lệ. Khi chốt hủy đơn đã thu qua VNPay, chuyển sang chờ hoàn trong cùng giao dịch. Chỉ ghi đã hoàn khi có chứng từ. Không dùng trang chuyển hướng về Shop làm bằng chứng đã thu tiền.
- [Phân quyền và phiên đăng nhập](../backend/README.md) dựa trên SQL Login riêng của nhân viên và tài khoản dịch vụ tối thiểu của Shop. SQL Server lưu mã phiên dưới dạng băm SHA-256. Mật khẩu SQL của phiên nhân viên được mã hóa bằng Fernet, khóa lưu ngoài CSDL.
- Caddy phục vụ Shop và Admin qua HTTPS. Giữ cổng nội bộ trên máy chủ. Khi mở rộng API, duy trì kiểm tra quyền, CSRF và nhật ký an toàn. Không ghi cookie, nội dung yêu cầu, chuỗi truy vấn hay chữ ký thanh toán vào log.

## Bàn giao cho lần phát triển tiếp theo

Mỗi đơn đã kiểm nhận chỉ có thể hoàn tiền một lần. Nếu triển khai đơn thay thế, cần xác định rõ quy tắc thanh toán và loại trừ việc vừa hoàn đủ tiền vừa cấp hàng thay thế.

| Phần việc | Điểm bắt đầu trong dự án |
| --- | --- |
| SQL Server | [Bảng và quyền](../database/script.sql), [thủ tục và báo cáo](../database/sql_objects.sql), [cài mới](ONLINE_DATABASE_SETUP.md), [rà soát BCNF và bảng dư](ONLINE_DATABASE_SETUP.md#rà-soát-3nf-và-bcnf) |
| Chat toàn hệ thống | [API và SSE](../backend/routes/chat.py), [hộp chat](../web/src/SupportChat.tsx), [trang quản lý tin nhắn](../web/src/CustomerMessagesPage.tsx), [kiểm thử phân quyền và sự kiện](../tests/test_chat.py) |
| Tiếp nhận và duyệt | [Dịch vụ](../backend/order_support.py), [lịch sử trả hàng](../web/src/OrderSupport.tsx), [lập và duyệt phiếu](../web/src/StaffReturns.tsx), [kiểm thử tích hợp](../tests/order_support_sql.py) |
| Kiểm nhận và hoàn tiền | [API](../backend/return_settlement.py), [giao diện](../web/src/ReturnSettlement.tsx), [nâng cấp CSDL](../scripts/export_return_pickup_upgrade.py) |
| API và quyền sở hữu đơn | [Shop](../backend/routes/storefront.py), [Admin](../backend/routes/online_orders.py) |
| Giao diện | [Đơn của khách](../web/src/StorefrontApp.tsx), [chi tiết đơn Admin](../web/src/OnlineOrdersPage.tsx) |
| Kiểm thử | [SQL Server riêng](../tests/sqlserver_integration.py), [quy tắc giao hàng](../tests/test_online_order_delivery_rules.py), [Admin](../web/e2e/web-smoke.spec.ts), [Shop](../web/e2e-shop/storefront.spec.ts) |
