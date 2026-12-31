# Web – Nhà sách Lạc Việt

Admin và Shop dùng React, TypeScript, Vite và lucide-react. Cả hai giao diện gọi FastAPI. Backend quản lý truy cập SQL Server.

## Chạy thử nghiệm

1. Cài Python 3.11+, Node.js 20+, SQL Server và Microsoft ODBC Driver 18.
2. Thực hiện [cài mới database](../docs/ONLINE_DATABASE_SETUP.md) và [cấu hình ứng dụng](../README.md). Sử dụng cùng phiên bản cho SQL, backend và web. Giữ cấu hình riêng ngoài Git.
3. Trên Windows, chạy `./start.ps1` tại thư mục gốc để build hai giao diện và mở Backend cùng Admin. Nếu Caddy chưa chạy, chạy `caddy run` trong cùng thư mục. Xem [hướng dẫn triển khai](../docs/WEB_PUBLIC_DEPLOYMENT.md) khi cần cấu hình HTTPS.
4. Để phát triển giao diện riêng, chạy `npm install` trong thư mục `web`. Chạy `npm run dev:admin` cho Admin tại `127.0.0.1:12345` hoặc `npm run dev:shop` cho Shop. Dùng `npm run build:admin` và `npm run build:shop` để build riêng từng ứng dụng.

## Địa chỉ giao hàng Shop

Khi khách đăng nhập, trang **Thanh toán** chọn địa chỉ mặc định trong sổ hoặc địa chỉ đầu tiên nếu chưa đặt mặc định. Chọn **Chỉnh sửa** để cập nhật địa chỉ đang chọn hoặc **Thêm địa chỉ** để tạo mục mới. Bấm **Lưu địa chỉ** để ghi vào sổ và tính lại phí. Bấm **Hủy** để quay về địa chỉ đã chọn. Trong lúc chỉnh sửa hoặc chưa có địa chỉ hợp lệ, khách chưa thể đặt hàng.

Email nhận thông báo lấy từ tài khoản. Lời nhắn chỉ áp dụng cho đơn đang đặt. Khách vãng lai điền thông tin giao hàng trực tiếp cho từng đơn.

Shop lấy dữ liệu từ [danh mục hai cấp](../docs/GHN_SETUP.md). Cả sổ địa chỉ và trang thanh toán đều dùng quy trình sau.

1. Lấy tỉnh/thành qua `GET /api/v1/storefront/shipping/ghn/provinces`. Dùng giá trị `_id` của tỉnh làm `province_id`.
2. Lấy phường, xã hoặc đặc khu qua `GET /api/v1/storefront/shipping/ghn/wards?province_id=…`. Dùng `_id` của mục đã chọn làm `ward_id`.
3. Gửi `province_id` và `ward_id` dạng số nguyên khi lưu địa chỉ, lấy phí và đặt hàng. Backend kiểm tra phường thuộc tỉnh đã chọn và lấy tên từ danh mục. Shop tự tính lại phí khi đổi địa chỉ, giỏ hàng hoặc phương thức thanh toán. Phí không có đồng hồ đếm ngược.
4. Khi tải sổ địa chỉ, dùng đúng cặp ID do backend trả về. Nếu cặp mã đã hết hiệu lực hoặc `requires_update` là `true`, yêu cầu khách chọn lại. Hai địa phương có thể trùng tên.

Sổ địa chỉ dùng danh mục chung. Đơn đã đặt giữ hai mã, tên và phần địa chỉ chi tiết tại thời điểm đặt. Môi trường thử nghiệm và môi trường thật được tách riêng.

## Giao diện Admin

### Giờ hệ thống

Thanh trên hiển thị ngày và giờ Việt Nam theo dạng `dd/MM/yyyy HH:mm:ss`. Đồng hồ chạy từng giây, đồng bộ với SQL Server mỗi phút và đồng bộ lại khi mở lại thẻ trình duyệt. Nếu hiện **Chưa đồng bộ**, trang sẽ tự thử lại sau 10 giây.

Trong **Khuyến mãi** và **Ca làm việc**, bấm vào ô giờ hoặc biểu tượng đồng hồ để chọn giờ và phút, rồi bấm **Xong**. Khuyến mãi có thêm cột giây. Có thể gõ liền các chữ số, chẳng hạn `235959` để nhập `23:59:59`. Nửa đêm là `00:00` và giữa trưa là `12:00`.

### Thu tiền tại quầy

- **Tiền mặt**. Nhập số tiền khách đưa, kiểm tra tiền thừa rồi chọn **Lưu hóa đơn**.
- **Chuyển khoản**. Khi VNPAY đã bật, thu ngân chọn **Thanh toán qua VNPAY**. Nếu trình duyệt chặn cửa sổ, chọn **Mở trang VNPAY**. Kiểm tra số tiền và chọn phương thức được hỗ trợ trên trang VNPAY. Khách có thể quét mã nếu trang có tùy chọn QR. Chờ màn hình tự mở chi tiết hóa đơn rồi mới giao hàng. Nếu quầy dùng chuyển khoản thủ công, kiểm tra tiền vào tài khoản cửa hàng trước khi chọn **Xác nhận đã nhận tiền**.

Nếu mất kết nối, mở **Hóa đơn** và chọn giao dịch VNPAY đang chờ hoặc tìm theo mã giao dịch. Nếu có cảnh báo **Cần đối soát**, báo quản lý và tránh thu thêm tiền. Xem [cách cấu hình và xử lý giao dịch](../docs/VNPAY_SANDBOX_SETUP.md#5-thanh-toán-tại-quầy).

### Đối chiếu tiền bán hàng

**Báo cáo cuối ngày** và **Chi tiết theo chứng từ** hiển thị hình thức thanh toán và mã giao dịch. Tìm theo mã VNPAY, mã tham chiếu, “tiền mặt” hoặc “chuyển khoản”. Báo cáo bán hàng theo thời gian, theo nhân viên, thu chi theo chứng từ, doanh thu theo thời gian, doanh thu theo ca, cuối ca và lịch sử ca cũng tách tiền mặt và chuyển khoản trên màn hình và trong Excel.

- Tiền thu là số phải trả sau giảm giá trên hóa đơn hợp lệ. Chuyển khoản gồm cả VNPAY. Tiền mặt loại trừ tiền thừa. Tiền đầu ca và cuối ca vẫn là các số kiểm đếm.
- Tiền hoàn được ghi riêng theo ngày xử lý vì phiếu đổi trả chưa lưu cách hoàn tiền.
- Vào **Trung tâm báo cáo → Báo cáo doanh thu → Đối soát VNPAY tại quầy** để kiểm tra từng yêu cầu, gồm cả giao dịch không có hóa đơn. Chọn khoảng ngày tạo yêu cầu theo giờ Việt Nam. Số tiền VNPAY đã thu căn cứ vào thông báo thành công, chưa trừ phí hoặc tiền hoàn qua ngân hàng. Các khoản đã thu thiếu hóa đơn hợp lệ vẫn được liệt kê để đối chiếu, kể cả sau khi xử lý hoàn bên ngoài BookHub.

### In phiếu nhập, xuất và đổi trả

Mở chi tiết phiếu và chọn **Xem trước phiếu nhập**, **Xem trước phiếu xuất** hoặc **Xem trước phiếu đổi trả**. Dùng mũi tên hoặc danh sách trang để kiểm tra từng tờ. Chọn **Vừa trang** để xem toàn bộ tờ A4 hoặc phóng to để đọc chi tiết. Bấm **Quay lại** hoặc nhấn Esc để về chi tiết phiếu.

Ứng dụng chia trang theo chiều cao thực tế của các dòng hàng. Phiếu nhiều trang ghi mã phiếu, số trang và tiêu đề bảng trên từng tờ. Tổng tiền và năm ô ký nằm ở cuối phiếu. Nút **In** gửi toàn bộ phiếu đến hộp thoại in, kể cả khi đang xem trang cuối hoặc phóng to.

Trong Chrome, mở **Chế độ cài đặt khác** và chọn **A4 dọc**, **1 trang mỗi tờ**, **Tỷ lệ 100%**. Tắt **Đầu trang và chân trang** để bỏ ngày giờ và địa chỉ trang web do trình duyệt thêm. Kiểm tra lại khổ giấy khi đổi máy in vì Chrome có thể nhớ thiết lập trước đó. Mức thu phóng trong cửa sổ xem trước chỉ dùng để đọc phiếu.

Ô **Người lập chứng từ** in tên nhân viên trên phiếu gốc. Nếu thiếu họ tên, bản in dùng mã nhân viên. Phiếu nhập do Admin lập khi chưa có mã nhân viên hiển thị **Admin**. Bốn ô còn lại dành cho thủ kho, người giao, người nhận và thủ trưởng đơn vị.

Phiếu nhập tách thuế theo từng mức VAT từ giá đã gồm thuế. Dấu **—** ở cột chiết khấu cho biết phiếu không lưu thông tin này. Phiếu xuất ghi giá vốn, phiếu đổi trả ghi cách xử lý từng dòng và số tiền hoàn đã lưu.

### In hóa đơn tại quầy

Vào **Hóa đơn**, chọn số hóa đơn rồi chọn **Xem trước hóa đơn → In hóa đơn**. Chọn giấy cuộn liên tục 80 mm, tỷ lệ 100% và tắt đầu trang, chân trang của trình duyệt. Trình điều khiển máy in quyết định chiều dài giấy. Các cột **Mã hàng, Đơn giá, SL, Thành tiền** chỉ có một hàng tiêu đề ở đầu danh sách, kể cả khi trình điều khiển chia hóa đơn thành nhiều trang.

Phiếu tính tiền Nhà sách Lạc Việt hiện số ca theo ngày làm việc nếu hóa đơn có ca. Mã hàng ưu tiên mã vạch, tiếp theo là ISBN rồi đến mã sản phẩm. Trên hóa đơn có khuyến mãi, thành tiền từng dòng đã trừ phần giảm giá tương ứng.

Admin và Shop dùng chung logo LV, phông chữ và bảng màu trong [BookstoreBrand.tsx](src/BookstoreBrand.tsx) và [brand.css](src/brand.css). Bấm logo để về **Tổng quan**. Gõ tên chức năng có dấu hoặc không dấu để lọc các mục được cấp quyền, rồi chọn một mục hoặc nhấn Enter để mở kết quả đầu tiên.

Trên màn hình rộng hơn 850 px, menu nằm bên trái và ô tìm chức năng nằm trên thanh đầu trang. Trên điện thoại và máy tính bảng, bấm **Mở menu** để tìm chức năng. Bảng nhiều cột có thể cuộn ngang.

Khi thêm hoặc chỉnh sửa sản phẩm, nhập **Khối lượng và kích thước** ngay dưới phần giá và VAT. Hai cột cuối trong danh sách hiển thị các số đo dùng để [ước tính cước GHN](../docs/GHN_SETUP.md#thông-số-và-giới-hạn).

### Định dạng mô tả sản phẩm

Trong **Sản phẩm → Mô tả** hoặc **Nhóm sản phẩm → Mô tả nhóm**, chọn đoạn chữ rồi bấm nút định dạng. Bấm lại cùng nút để bỏ định dạng. Bấm biểu tượng con mắt để xem trước ngay khi soạn. Có thể dùng Ctrl+B, Ctrl+I, Ctrl+U hoặc phím Command trên máy Mac.

| Kiểu chữ | Ký hiệu khi nhập |
| --- | --- |
| In đậm | `**Bản đặc biệt**` |
| In nghiêng | `*Tô Hoài*` |
| Đậm và nghiêng | `***Tái bản***` |
| Gạch chân | `++Tặng kèm thẻ đánh dấu sách++` |
| Gạch ngang | `~~Phiên bản cũ~~` |

Dùng `- ` hoặc `1. ` ở đầu dòng để tạo danh sách. Muốn hiển thị dấu sao theo nghĩa đen, gõ `\*`. Các ký hiệu được tính vào giới hạn 51.000 ký tự cho sản phẩm và 4.000 ký tự cho nhóm. Shop dùng mô tả nhóm cho các phiên bản trong nhóm. Danh sách trích nội dung từ cùng trường mô tả, ẩn các ký hiệu định dạng.

### Bản nháp sản phẩm

Khi thêm hoặc sửa sản phẩm, bấm **Lưu nháp** hoặc dấu **×** để đóng và giữ nội dung đang nhập. Biểu mẫu chưa thay đổi sẽ đóng mà không tạo nháp. **Hủy** bỏ các thay đổi sau khi xác nhận. Chỉ khi lưu sản phẩm chính thức, thông tin mới được ghi vào danh mục và ảnh mới được đưa lên cửa hàng.

Vào **Sản phẩm → Bản nháp → Mở lại** bằng cùng tài khoản trên máy tính hoặc điện thoại. Nháp sửa giữ mã sản phẩm gốc. Nháp thêm mới lấy lại mã dự kiến. Hãy kiểm tra giá, ảnh đại diện và trạng thái hiển thị trước khi lưu.

- Máy chủ giữ tối đa 20 nháp sản phẩm mỗi tài khoản trong 24 giờ hoặc đến khi API khởi động lại. Nếu định đóng tab, nên bấm **Lưu nháp** để chờ ảnh và mô tả dài tải xong. Khi tải lại hoặc đóng tab đột ngột, chỉ phần đã gửi tới máy chủ mới khôi phục được.
- Nháp **Trên máy này** lưu trong trình duyệt khi máy chủ không khả dụng. Hãy chọn lại tệp ảnh khi mở. Nháp cục bộ mất khi đăng xuất hoặc hết phiên.
- Nếu đã có mã sản phẩm nhưng tải ảnh lỗi, giữ biểu mẫu mở và bấm **Lưu thay đổi** để thử lại với cùng mã.

### Quét mã khi nhập kho

Trong **Thông tin phiếu nhập**, bấm **Chọn nhà cung cấp** rồi tìm theo mã hoặc tên, có thể gõ không dấu. Chọn đúng dòng theo mã hoặc dùng phím mũi tên và Enter. Ô tự khóa sau khi chọn. Để đổi nhà cung cấp, bấm ổ khóa bên phải rồi chọn lại. Phiếu mới chỉ lưu được khi đã chọn một nhà cung cấp trong danh sách.

Vào **Phiếu nhập → Lập phiếu nhập**. Chọn **Máy quét** (F2) để dùng đầu đọc USB hoặc Bluetooth gửi Enter hoặc Tab sau mã. Chọn **Camera** để quét trực tiếp. Có thể quét khi sửa phiếu nếu vẫn được phép thay đổi chi tiết hàng hóa.

Để cùng lập phiếu, mở phiếu nhập mới trên máy tính rồi đăng nhập cùng tài khoản nhân viên trên điện thoại. Chọn **Phiếu nhập → Ghép thiết bị** và chọn đúng số phiên nếu có nhiều phiếu đang chờ. Cả hai máy đều mở biểu mẫu đầy đủ và có thể quét mã, tìm hàng, chỉnh số lượng, đơn giá, VAT, nhà cung cấp, số hóa đơn và loại phiếu. Khi một máy lập phiếu thành công, cả hai máy nhận cùng mã phiếu.

Bấm **Quay lại** để rời phiên và cho phép ghép lại. Máy còn lại có thể tiếp tục nhập. Nếu đang sửa phiếu đã ghi kho và chỉ cần điện thoại làm đầu đọc, chọn **Chỉ quét mã** khi không tìm thấy phiên lập phiếu.

Mỗi lần quét thành công thêm một đơn vị, kể cả khi tồn kho bằng 0. Camera trên máy lập phiếu và điện thoại ghép thiết bị đều chỉ tính một cuốn khi đọc xen kẽ mã vạch và ISBN của cùng một sản phẩm. Có thể đưa sản phẩm khác vào ngay. Để thêm một cuốn cùng loại, đưa cả hai mã ra khỏi khung khoảng một giây rồi quét lại. Quét thêm cùng sản phẩm sẽ giữ giá nhập và VAT đã chỉnh trên dòng đó. Nếu mã khớp nhiều sản phẩm, hãy dùng **Tìm kiếm** để chọn đúng mặt hàng. Kiểm tra giá nhập trước khi lưu, nhất là lần nhập đầu tiên của một sản phẩm.

### Mở lại phiếu nhập đang lập

Với phiếu mới đã có hàng, khi máy cuối cùng bấm **Đóng** hoặc **Quay lại**, hệ thống giữ bản nháp. Khi đóng tab hoặc tải lại trang, trình duyệt cũng gửi các thay đổi còn chờ. Dùng cùng tài khoản, chọn **Phiếu nhập → Bản nháp → Mở lại**. Kiểm tra nhà cung cấp, loại phiếu, số hóa đơn và từng dòng hàng trước khi lập phiếu. Chỉ khi lập phiếu thành công hệ thống mới cập nhật kho.

Máy chủ giữ tối đa 20 nháp phiếu nhập mỗi tài khoản trong 24 giờ hoặc đến khi API khởi động lại. Nháp có nhãn **Trên máy này** chỉ mở được trong trình duyệt đã tạo nháp, và bị xóa khi đăng xuất.

### Quét vào ô Mã vạch và ISBN

Trong **Sản phẩm → Thêm sản phẩm** hoặc **Chỉnh sửa**, bấm biểu tượng camera cạnh ô cần điền. Nếu dùng đầu đọc USB hoặc Bluetooth, đặt con trỏ vào ô rồi quét. Để dùng điện thoại làm đầu đọc, bấm biểu tượng điện thoại bên cạnh ô trên máy tính rồi chọn **Sản phẩm → Ghép thiết bị → Camera** trên điện thoại. Chỉ ô đã chọn nhận mã. Kiểm tra lại rồi lưu sản phẩm. Ô ISBN dành cho sách, hỗ trợ quét ISBN-10 và ISBN-13.

### Mở lại hóa đơn đang nhập

Nếu lỡ bấm **Quay lại**, **Đóng**, tải lại trang hoặc đóng tab khi giỏ đã có hàng, vào **Hóa đơn → Bản nháp**, đối chiếu sản phẩm, số lượng và giờ cập nhật rồi chọn **Mở lại**. Nếu máy kia vẫn mở hóa đơn, chọn **Ghép thiết bị** để tiếp tục trên cùng giỏ.

Kiểm tra lại giá, khuyến mãi và tiền khách đưa trước khi thanh toán. Máy chủ giữ tối đa 20 bản nháp mỗi tài khoản trong 24 giờ hoặc đến khi API khởi động lại. Nháp có nhãn **Trên máy này** được lưu riêng trên trình duyệt khi dịch vụ ghép không khả dụng và sẽ bị xóa khi đăng xuất. Xem [cách lưu và khôi phục](../backend/README.md#khôi-phục-hóa-đơn-đang-nhập).

### Quét mã vạch tại quầy

Khi dùng **Camera** hoặc **Máy quét** trên hóa đơn và phiếu nhập, thiết bị quét phát một tiếng bíp ngắn sau khi thêm hàng thành công. Quét bằng camera vào ô Mã vạch hoặc ISBN cũng phát tiếng bíp khi điền được mã. Điện thoại ghép thiết bị chờ máy nhận xác nhận rồi mới phát âm thanh. Nếu thiết bị tắt tiếng hoặc trình duyệt chặn âm thanh, hãy xem kết quả trên màn hình.

Để quét bằng điện thoại cho hóa đơn trên máy tính, đăng nhập cùng tài khoản nhân viên trên hai máy. Mở **Hóa đơn → Tạo hóa đơn** trên máy tính, sau đó bấm **Hóa đơn → Ghép thiết bị** trên điện thoại. Nếu có nhiều hóa đơn đang chờ, chọn số phiên hiển thị trên máy tính. Cả hai máy đều có thể chỉnh giỏ hàng và thanh toán. Xem [cách ngắt và ghép lại](../backend/README.md#nhập-một-hóa-đơn-trên-hai-thiết-bị).

Trong **Bán hàng → Hóa đơn → Tạo hóa đơn**, chọn cách thêm sản phẩm.

- **Máy quét** hoặc **F2** đưa con trỏ vào ô nhận mã. Đặt đầu đọc USB hoặc Bluetooth ở chế độ bàn phím (HID), gửi Enter hoặc Tab sau mỗi mã. Quét liên tục để thêm từng sản phẩm. Nếu vừa sửa số lượng hoặc nhập tiền, nhấn F2 trước khi quét tiếp.
- **Camera** ưu tiên camera sau và mở ở mức **2×**. Cho phép truy cập trên HTTPS hoặc localhost. Đặt mã nằm ngang giữa khung, chuyển về **1×** nếu hai đầu mã bị cắt. Khi thiết bị không hỗ trợ zoom, ứng dụng phóng to vùng giữa ảnh. Hình ảnh được xử lý tại thiết bị.
  - Camera kiểm tra mã mỗi 40 ms và cần hai lần đọc khớp trong khoảng 100 ms. Thời gian thực tế còn tùy vào tốc độ lấy nét, xử lý của thiết bị và phản hồi của máy chủ.
  - Nếu camera hỗ trợ, chạm vào mã để lấy nét hoặc chọn **Thủ công** và kéo thanh **Lấy nét** đến khi thấy rõ từng vạch. Chọn **Tự động** để camera tự lấy nét lại. Các điều khiển phụ thuộc vào trình duyệt và thiết bị.
  - Sau khi nhận kết quả, đưa sản phẩm khác vào khung. Camera vẫn mở và giữ mức zoom, lấy nét đã chọn. Khi mã vạch và ISBN cùng trỏ đến một sản phẩm, camera chỉ cộng và bíp một lần dù đọc xen kẽ hai mã. Để thêm một cuốn cùng loại, đưa cả hai mã ra khỏi khung khoảng một giây rồi quét lại. Khi xong, bấm **Đóng camera**.
- **Tìm kiếm** dùng khi nhãn bị mờ, chưa có mã hoặc cần phân biệt các sản phẩm trùng mã. Nhập tên hoặc mã rồi chọn sản phẩm phù hợp.

Máy quét và camera đối chiếu mã vạch, ISBN hoặc mã sản phẩm với danh sách hàng bán được tại quầy. Kiểm tra các trường này ở **Sản phẩm** nếu quét không ra hàng. Mỗi lần quét thành công thêm một đơn vị và tính lại số tiền, kể cả điều kiện khuyến mãi. Kiểm tra giỏ hàng rồi chọn hình thức thanh toán.

## Phân hệ đã nối API

Danh sách dài trong Admin mặc định hiển thị **30 dòng** mỗi trang. Chọn **50 dòng**, **100 dòng** hoặc **Toàn bộ** để xem nhiều hơn. Tìm kiếm, lọc và sắp xếp áp dụng cho cả danh sách. Các bảng tóm tắt trên Tổng quan giữ 5 dòng mỗi trang.

- **Sản phẩm:** tìm kiếm, sắp xếp, xem chi tiết, thêm, chỉnh sửa và xóa mềm.
- **Danh mục:** tác giả, thể loại, nhà xuất bản và thương hiệu; tìm kiếm, xem, thêm, sửa và xóa mềm.
- **Nhà cung cấp:** tìm kiếm, lọc trạng thái, xem, thêm, chỉnh sửa, ngừng hoạt động và kích hoạt lại.
- **Phiếu nhập:** lọc, xem chi tiết, lập phiếu nhiều sản phẩm, sửa thông tin/chi tiết và hủy theo điều kiện nghiệp vụ.
- [**Phiếu xuất**](../docs/COUNTER.md#phiếu-xuất) hỗ trợ lọc, sắp xếp, in, lưu nháp, ghép thiết bị, chỉnh sửa và hủy phiếu theo quyền. Chỉ **Xuất khác** bắt buộc nhập lý do xuất.
- **Hóa đơn:** lọc, xem và in chi tiết, lập hóa đơn, hủy theo quyền/điều kiện đổi trả.
- **Đổi trả:** tra cứu, xem, lập phiếu, xem trước tiền hoàn và xử lý tồn kho.
- **Nhân viên** cho phép Quản lý và Admin tra cứu và sửa hồ sơ. Chỉ Admin được tạo nhân viên, thay đổi vai trò, khóa hoặc mở khóa tài khoản.
- **Ca làm việc:** xem/đăng ký ca, quản lý lịch, lịch sử, danh sách nhân viên và chốt tiền cuối ca theo quyền.
- [**Khuyến mãi**](../docs/VOUCHERS.md) hỗ trợ giảm toàn đơn tại quầy và trên Shop. Chỉ Shop có thêm voucher theo mặt hàng. Mỗi đơn dùng tối đa một mã.
- [**Trung tâm báo cáo**](../docs/REPORTS.md) có 27 mẫu, gồm đề xuất nhập hàng, lợi nhuận thực tế theo kênh và hiệu quả voucher Shop. Hỗ trợ lọc, sắp xếp, phân trang và xuất Excel.
- **Tài khoản:** đổi mật khẩu SQL Login từ giao diện, giữ phiên hiện tại sau khi SQL Server xác nhận thành công.
- **Xác thực:** SQL Login riêng từng nhân viên, cookie session HttpOnly, CSRF token, kiểm tra lại SQL identity/role ở mỗi request và thu hồi session khi đăng xuất hoặc identity bị vô hiệu hóa.

## Sửa hồ sơ nhân viên

Vào **Quản lý nhân sự → Nhân viên**, tìm và chọn mã nhân viên. Sửa **Họ tên nhân viên**, **Số điện thoại** hoặc cả hai rồi chọn **Lưu thông tin**. Chọn **Hoàn tác** để bỏ các thay đổi chưa lưu.

Họ tên bắt buộc, tối đa 100 ký tự. Số điện thoại tối đa 15 ký tự, có thể xóa bằng cách để trống rồi lưu. Chỉ những trường đã sửa được gửi lên máy chủ. Hồ sơ Admin chỉ cho phép xem. Khi cần đổi cả vai trò và thông tin liên hệ, Admin lưu từng phần riêng.

## Tạo và đăng ký ca làm việc

Trong **Ca làm việc → Thêm ca**, chọn ngày bắt đầu và nhập giờ làm. SQL Server tự cấp số ca theo ngày khi lưu. Giờ kết thúc sớm hơn giờ bắt đầu thuộc ngày hôm sau. Nếu đã có ca từ 22:00 đến 05:30, ca hôm sau bắt đầu lúc 05:29 sẽ bị từ chối. Ca bắt đầu lúc 05:30 hợp lệ nếu không trùng ca khác.

Với tài khoản **Quản lý** hoặc **Thu ngân**, cột **Đăng ký** hiển thị **Chưa đăng ký** hoặc **Đã đăng ký**. Bấm vào dòng hoặc mã ca để mở chi tiết, chọn **Đăng ký ca** rồi xác nhận. Nút này chỉ xuất hiện khi ca đang diễn ra, chưa chốt và bạn chưa đăng ký. Mỗi người chỉ tự đăng ký cho mình. Tài khoản hệ thống `admin` không đăng ký ca.

### Ghi tiền cuối ca

Quản lý và Admin mở **Ca làm việc → Lịch làm việc và lịch sử ca**. Kế toán mở danh sách ca chờ chốt tiền. Chọn một ca đã kết thúc, chưa chốt, bấm **Ghi tiền cuối ca**, nhập số tiền không âm rồi chọn **Xác nhận chốt ca**. Mỗi ca chỉ ghi một lần, kể cả khi số tiền bằng 0. Nếu người khác vừa ghi, tải lại danh sách để đối chiếu. Thu ngân và Nhân viên kho không có quyền này.

## Kiểm thử

Trong thư mục `web`, chạy `npm run build`, sau đó chạy `npm run test:e2e` và `npm run test:shop:e2e` với Chromium đã cài cho Playwright. Kiểm thử trình duyệt sử dụng phản hồi API mô phỏng. CI chạy thêm kiểm thử tích hợp trên SQL Server, bao gồm kiểm tra quyền và đối chiếu đơn cũ sau khi cập nhật tên địa giới.
