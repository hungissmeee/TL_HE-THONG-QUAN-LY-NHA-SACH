# BookHub Online · Lộ trình sau P1.3A

**Đã triển khai [P1.3A](#p13a--tiếp-nhận-và-duyệt-yêu-cầu)** trên nhánh `feature/bookhub-online`. Khách liên hệ nhân viên qua chat toàn hệ thống hoặc trao đổi trực tiếp. Nhân viên lập phiếu trong 7 ngày kể từ lúc giao thành công. Quản lý hoặc Admin xét duyệt.

**Tiếp theo là [P1.3B](#p13b--kiểm-nhận-từng-món)** để kho đối chiếu hàng thực nhận với từng phiếu đã duyệt. Các ô trống đánh dấu việc còn làm hoặc cần xác minh tại nơi vận hành.

| Ưu tiên | Kết quả cần đạt | Trạng thái |
| --- | --- | --- |
| [P0](#p0) | Khôi phục được dữ liệu và vận hành ổn định trên máy chủ thật | Nghiệm thu song song, trước khi mở bán |
| [P1.2](#p12) | Đối chiếu số đo mẫu với kiện thật và cước GHN | Đã có mã nguồn, cần cân đo tại kho |
| [P1.3](#p13) | Tiếp nhận yêu cầu trả hàng, kiểm hàng, ghi nhận hoàn tiền và xử lý đổi hàng | Đã có P1.3A, tiếp tục P1.3B |
| [P1.4–P1.6](#p14-đến-p16) | Quản trị tài khoản khách, voucher và thông báo đơn hàng | Đã có voucher, còn quản trị tài khoản và thông báo |
| [P2](#p2) | Báo cáo hai kênh, vận chuyển, hiệu năng và trải nghiệm Shop | Xếp thứ tự theo số liệu vận hành |

## P1.2

### Những phần đã có trong mã nguồn

- **Shop** hỗ trợ đăng ký, xác minh email, quên và đổi mật khẩu, cập nhật hồ sơ, sổ địa chỉ, giỏ hàng, thanh toán COD hoặc VNPay, tra cứu và theo dõi đơn. Khách đã đăng nhập có thể xác nhận hoàn tất đơn đã giao.
- **Admin** có cùng nhận diện Lạc Việt với Shop. Nhân viên nhập khối lượng, dài, rộng và độ dày hoặc chiều cao ngay trong biểu mẫu sản phẩm. [Danh mục mẫu](../database/seeds/README.md) có đủ bốn số đo cho SP001–SP500, gồm cả giá trị ước tính.
- **Tổng quan** tách hàng sắp hết (còn 1–5 sau khi trừ hàng giữ) và hết hàng. Mục **Đơn cần xử lý** của Quản lý và Admin chỉ có **Chờ xác nhận** và **Chưa hoàn tất**. Đơn cũ còn hợp lệ vẫn hiện. Từ bước đang chuẩn bị, bỏ qua đơn thiếu mã trên vận đơn mới nhất. Đơn chờ VNPay được đếm riêng và chưa thể xác nhận.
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
| Khách nhận hàng rồi muốn trả một phần hoặc cả đơn | Tạo yêu cầu hậu mãi riêng, gắn với mã đơn và từng dòng sản phẩm. Giữ lịch sử giao thành công. |
| Khách mang hàng mua tại quầy đến đổi trả | Giữ quy trình phiếu đổi trả theo hóa đơn tại quầy. |

### P1.3A · Tiếp nhận và duyệt yêu cầu

- [x] **Shop → Liên hệ nhân viên**. Khách đăng nhập nhắn tin từ mọi trang, kể cả khi chưa đặt hàng. Mỗi tài khoản có một lịch sử riêng. Khi muốn trả hàng, khách gửi mã đơn, tên sản phẩm, số lượng và lý do. Tin nhắn không tự tạo phiếu.
- [x] **Admin → Bán hàng → Tin nhắn khách hàng**. Nhân viên kho, Quản lý và Admin mở trang riêng để tìm khách theo tên hoặc mã và trả lời. Biểu tượng trên thanh đầu trang dẫn tới hộp thư và hiển thị số khách **Chờ trả lời** (tin cuối do khách gửi). Trên điện thoại, dùng mũi tên quay lại danh sách. Khi chuyển giữa các khách trên trang, hệ thống giữ bản nháp riêng cho từng người. Bản nháp được xóa khi rời trang. Hộp thư và cuộc trò chuyện nhận cập nhật qua SSE và tự tải tin thiếu khi kết nối lại.
- [x] **Lập phiếu trả hàng**. Nhân viên xác minh người liên hệ, mở đúng đơn và chọn kênh Chat, Điện thoại hoặc Trực tiếp. Kênh Chat yêu cầu có tin của chủ đơn từ lúc đặt hàng. Nhân viên đối chiếu mã đơn và nội dung trước khi lập phiếu. Khách mua vãng lai được nhân viên tiếp nhận ngoài chat sau khi xác minh.
- [x] **Điều kiện**. Khi lập phiếu, đơn phải ở `DA_GIAO` hoặc `DA_HOAN_TAT`. Vận đơn mới nhất phải có mã, đã giao thành công và còn trong hạn 7 ngày kể từ `NGAY_GIAO_THANH_CONG`. Tự hoàn tất sau 24 giờ không đặt lại thời hạn. Chỉ tính phần còn lại sau khi trừ số lượng đang chờ duyệt hoặc đã duyệt.
- [x] **Admin → Đơn hàng online → Việc cần xử lý → Chờ duyệt trả hàng**. Quản lý hoặc Admin quyết định toàn bộ phiếu một lần. Duyệt chuyển sang *Chờ nhận hàng trả*. Từ chối phải ghi lý do và giải phóng số lượng để lập lại nếu còn hạn. Sau hạn vẫn xử lý được phiếu đã lập đúng hạn.
- [x] **Lịch sử**. Chủ đơn xem kết quả và phản hồi trong chi tiết đơn. Nhân viên xem thêm người lập, kênh tiếp nhận và người duyệt. Giữ nguyên đơn gốc, vận đơn, tiền và tồn kho. Chốt chính sách kiểm nhận và hoàn tiền trong khi chờ P1.3B–C.
- [x] **[Vận chuyển hàng trả](GHN_SETUP.md#trả-hàng-online)**. Dùng vận đơn giao đi nếu khách từ chối nhận. Với phiếu sau giao đã duyệt, tạo vận đơn ngược GHN, ghi nhận mã khách tự gửi hoặc nhận tại quầy. Khi hàng về chỉ ghi nhận để chờ kiểm tra.

**Cần chốt trước các bước sau**

| Quyết định | Phương án đề xuất để phát triển và thử nghiệm |
| --- | --- |
| Ai chịu phí và số tiền hoàn tính thế nào? | Dựa trên tiền thực trả của từng dòng, có phân bổ giảm giá và xử lý làm tròn. Chốt riêng phí giao đi, phí gửi trả và cách xác minh người nhận tiền COD. |
| Hàng nào được bán lại và khi nào được đổi? | Phân loại hàng bán lại được, hàng lỗi và hàng còn thiếu. Xử lý đổi sản phẩm sau khi có quy tắc về chênh lệch giá, phí vận chuyển và tồn thay thế. |

### P1.3B · Kiểm nhận từng món

- [ ] Nhân viên kho đối chiếu từng dòng với yêu cầu đã duyệt. Ghi mã biên bản, số lượng nhận, phần bán lại được, phần lỗi, phần thiếu và người kiểm.
- [ ] Chỉ cộng lại hàng đủ điều kiện bán. Cập nhật tồn, giá vốn và thẻ kho trong cùng giao dịch. Giữ riêng phần thiếu để xử lý tiếp. Không dùng thao tác nhập lại **toàn bộ** đơn đã hủy cho trường hợp này.
- [ ] **Nghiệm thu** với đơn bán ba cuốn, khách trả hai, một cuốn tốt và một cuốn lỗi. Tồn bán được chỉ tăng một. Gửi lại cùng biên bản không tăng thêm.

### P1.3C · Ghi nhận hoàn tiền

- [ ] Tính số tiền được hoàn theo số lượng được chấp nhận và giá đã chốt. Đối chiếu khoản thực thu, các lần hoàn trước và khoản đang chờ xử lý. Với COD chưa đối soát, giữ yêu cầu chờ xác minh.
- [ ] Quản lý hoặc Admin ghi nhận số tiền, phương thức, mã chứng từ, thời điểm và người xác nhận sau khi kiểm tra hoàn tiền bên ngoài. Shop hiển thị kết quả. Chưa tích hợp tự động chuyển tiền.
- [ ] **Nghiệm thu** với cả COD và VNPay. Trả một phần vẫn giữ đúng số tiền còn lại của đơn. Từ chối chứng từ trùng hoặc tổng hoàn vượt tiền đã thu. Hàng lỗi không bán lại vẫn có thể được hoàn tiền theo chính sách.

### P1.3D · Đổi hàng

- [ ] Liên kết hàng trả với đơn thay thế. Kiểm tra và giữ tồn cho món thay thế trước khi hẹn giao. Ghi rõ tiền bù hoặc hoàn chênh lệch.
- [ ] **Nghiệm thu** khi món thay thế vừa hết hàng, hủy đổi hoặc thao tác gửi lại. Không xuất kho hai lần, không vừa đổi vừa hoàn toàn bộ cho cùng một món.

### Nghiệm thu P1.3A

| Tình huống thử | Kết quả mong đợi |
| --- | --- |
| Đơn đã giao ba cuốn. Khách đề nghị trả hai | Lưu một yêu cầu, còn một cuốn có thể đề nghị trả. Số lượng trong kho giữ nguyên. |
| Nhân viên gửi lại phiếu do mất mạng hoặc hai người cùng lập phiếu vượt số lượng | Trả về yêu cầu đã tạo khi gửi lặp. Tổng số lượng yêu cầu trả của đơn ba cuốn không vượt ba. |
| Quản lý từ chối yêu cầu trả hai cuốn | Khách thấy lý do. Nếu còn trong hạn, nhân viên có thể lập lại phiếu tối đa ba cuốn. |
| Nhân viên lập phiếu trước và sau khi hết hạn | API xét thời điểm giao thành công. Tự hoàn tất đơn không làm bắt đầu lại thời hạn. |
| Khách khác hoặc tra cứu vãng lai | Không đọc hay ghi được hội thoại của chủ đơn và không xem được phiếu. |
| Khách chưa có đơn gửi tin từ trang chủ | Admin thấy hội thoại ngay. Chỉ khách đó và nhân viên được phân quyền đọc được tin. |
| Nhân viên trả lời khi khách thu gọn chat | Khách thấy báo tin mới. Hội thoại rời bộ lọc chờ trả lời. |
| Mất mạng, kết nối lại hoặc đổi trang | Lịch sử liền mạch, tin bị lỡ xuất hiện đúng một lần. |
| Đơn chưa giao | Có thể trao đổi qua chat. API từ chối lập phiếu. |
| Hai quản lý duyệt và từ chối cùng lúc | Chỉ một quyết định có hiệu lực. Người thao tác sau thấy trạng thái mới. |
| Khách xác nhận hoặc tác vụ nền tự hoàn tất đơn lúc đang chờ duyệt | Yêu cầu vẫn tra được, thời hạn vẫn tính từ lúc giao và lịch sử không bị nhân đôi. |
| GHN hoàn kiện, đơn cũ thiếu mã vận đơn, hoặc đơn đã hủy | Không tạo yêu cầu trả sau giao khi thiếu bằng chứng giao thành công. Quy trình hủy và nhập lại cũ vẫn hoạt động. |

## P1.4 đến P1.6

| Mốc đề xuất | Phạm vi | Dấu hiệu hoàn thành |
| --- | --- | --- |
| P1.4 · Quản trị khách hàng | Tìm khách, xem lịch sử đơn theo quyền, khóa và mở tài khoản có lý do | Khi khóa, hệ thống thu hồi các phiên đang dùng. Mở khóa cho phép đăng nhập lại và giữ nguyên đơn cũ. |
| P1.5 · Voucher online | [Một mã nhập tay trên mỗi đơn](VOUCHERS.md). Kho mã công khai, giới hạn theo tài khoản, ngưỡng tiền và số lượng, giảm theo bộ, phí giao và nhật ký chỉnh sửa. | Kiểm tra trần giảm, đơn cuối vượt ngân sách, cạnh tranh lượt cuối, trả lượt khi hủy, sửa mã chưa dùng và khóa chứng từ. |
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
- [ ] **Vận hành** kiểm tra HTTPS, IP khách thực qua Caddy, giới hạn tra cứu và `Retry-After`. Thử cảnh báo bên ngoài khi dịch vụ mất kết nối hoặc chưa sẵn sàng. Xác nhận người nhận cảnh báo.
- [x] **VNPay Sandbox** đã ghi nhận giao dịch thành công và thất bại qua IPN trên tên miền HTTPS trong lần nghiệm thu trước. [Hướng dẫn thử lại](VNPAY_SANDBOX_SETUP.md).
- [ ] **Bán hàng và kho** thử COD, VNPay, thanh toán đến muộn, hủy, giữ chỗ, xuất kho và hai kênh cùng bán món cuối. Thử callback lặp, sai chữ ký, sai mã cửa hàng và sai số tiền trong môi trường thử.
- [ ] **Quản lý** kiểm tra quyền Quản lý, Admin và Nhân viên kho. Thử giao thành công, khách bấm hoàn tất đồng thời với tác vụ 24 giờ, kiểm tra chỉ có một lần chuyển trạng thái. Phân công người phụ trách vận đơn, hàng hoàn và đối soát tiền.

## Quy tắc giữ nguyên khi triển khai

- Bán tại quầy dùng `HOA_DON`. Shop dùng `DON_HANG_ONLINE`. Cả hai cùng dùng tồn khả dụng bằng `SAN_PHAM.SLTON` trừ số lượng đang giữ còn hiệu lực.
- Backend tính giá, kiểm tra tồn và chống tạo đơn trùng khi khách gửi lại. Tạo đơn, chi tiết và giữ hàng trong cùng giao dịch. Giữ chỗ chưa trừ tồn vật lý. Hủy hoặc hết hạn giải phóng giữ hàng một lần. Xuất kho trừ tồn và chuyển giữ hàng sang `DA_XUAT` cùng lúc.
- Đơn online mới cần báo giá GHN hợp lệ. Khi hủy đơn đang chờ lấy hàng, chỉ công bố lý do cho khách sau khi GHN xác nhận hủy. Khi giao thành công, khách có thể hoàn tất hoặc hệ thống tự hoàn tất sau 24 giờ tính từ `VAN_DON.NGAY_GIAO_THANH_CONG`. Nhân viên không tự đánh dấu hoàn tất. COD được đối soát riêng.
- VNPay chỉ ghi nhận thành công qua IPN hợp lệ. Khi chốt hủy đơn đã thu qua VNPay, chuyển sang chờ hoàn trong cùng giao dịch. Chỉ ghi đã hoàn khi có chứng từ. Không dùng trang chuyển hướng về Shop làm bằng chứng đã thu tiền.
- [Phân quyền và phiên đăng nhập](../backend/README.md) dựa trên SQL Login riêng của nhân viên và tài khoản dịch vụ tối thiểu của Shop. SQL Server lưu mã phiên dưới dạng băm SHA-256 và dùng chung giới hạn tần suất. Mật khẩu SQL của phiên nhân viên được mã hóa bằng Fernet, khóa lưu ngoài CSDL.
- Caddy phục vụ Shop và Admin qua HTTPS. Giữ cổng nội bộ trên máy chủ. Khi mở rộng API, duy trì kiểm tra quyền, CSRF và nhật ký an toàn. Không ghi cookie, nội dung yêu cầu, chuỗi truy vấn hay chữ ký thanh toán vào log.

## Bàn giao cho lần phát triển tiếp theo

Bắt đầu với **P1.3B**. Dùng phiếu `CHO_NHAN_HANG` và các dòng `CHI_TIET_TRA_HANG_ONLINE` để lập biên bản. Chốt quy tắc nhận thiếu, hàng lỗi và cách đối chiếu với kho trước khi thay đổi tồn.

| Phần việc | Điểm bắt đầu trong dự án |
| --- | --- |
| SQL Server | [Bảng và quyền](../database/script.sql), [thủ tục và báo cáo](../database/sql_objects.sql), [cài mới](ONLINE_DATABASE_SETUP.md), [rà soát BCNF và bảng dư](ONLINE_DATABASE_SETUP.md#rà-soát-3nf-và-bcnf) |
| Chat toàn hệ thống | [API và SSE](../backend/routes/chat.py), [hộp chat](../web/src/SupportChat.tsx), [trang quản lý tin nhắn](../web/src/CustomerMessagesPage.tsx), [kiểm thử phân quyền và sự kiện](../tests/test_chat.py) |
| Tiếp nhận và duyệt | [Dịch vụ](../backend/order_support.py), [lịch sử trả hàng](../web/src/OrderSupport.tsx), [lập và duyệt phiếu](../web/src/StaffReturns.tsx), [kiểm thử tích hợp](../tests/order_support_sql.py) |
| API và quyền sở hữu đơn | [Shop](../backend/routes/storefront.py), [Admin](../backend/routes/online_orders.py) |
| Giao diện | [Đơn của khách](../web/src/StorefrontApp.tsx), [chi tiết đơn Admin](../web/src/OnlineOrdersPage.tsx) |
| Kiểm thử | [SQL Server riêng](../tests/sqlserver_integration.py), [quy tắc giao hàng](../tests/test_online_order_delivery_rules.py), [Admin](../web/e2e/web-smoke.spec.ts), [Shop](../web/e2e-shop/storefront.spec.ts) |
