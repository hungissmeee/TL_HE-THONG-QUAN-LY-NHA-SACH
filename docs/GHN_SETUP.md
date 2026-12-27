# Kết nối Giao Hàng Nhanh với BookHub

Mặc định BookHub dùng GHN cho đơn online mới, bao gồm COD và VNPay. Giỏ hàng hiển thị tiền hàng. Trang thanh toán tự lấy phí khi có đủ tỉnh/thành, phường/xã và địa chỉ chi tiết. Khách có thể kiểm tra phí và tổng thanh toán trước khi đặt đơn. Nếu thiếu Token, Shop ID, phần SQL hoặc báo giá hợp lệ, Shop giữ giỏ hàng và tạm dừng đặt đơn. Bán tại quầy hoạt động độc lập.

## Thử giao hàng nội bộ

Khi GHN staging gặp lỗi tính phí hoặc tạo vận đơn, đăng nhập bằng tài khoản `admin`, mở **Đơn hàng online**, nhập phí mỗi đơn (mặc định 30.000 đ) và chọn **Bật giao nội bộ** ngay dưới tiêu đề trang. Cấu hình dùng chung cho các phiên Shop trên CSDL này và mặc định tắt.

Nút chỉ hoạt động khi ứng dụng và CSDL cùng dùng GHN `staging`. Nếu nút bị khóa, xem lý do ngay cạnh nút. Sau khi sửa cấu hình, khởi động lại backend rồi bấm **Làm mới**. Nếu không thấy cả khung **Giao hàng nội bộ**, kiểm tra tài khoản `admin` và chạy lại `start.ps1` để cập nhật cả giao diện lẫn backend.

Shop vẫn cần danh mục tỉnh/thành và phường/xã GHN. Phí cố định tính một lần cho cả đơn trước khi áp dụng voucher vận chuyển. BookHub bỏ qua các bước hỏi giá, xem trước và tạo vận đơn tại GHN.

Sau khi xác nhận và chuẩn bị hàng, chọn **Bàn giao vận chuyển** để xuất kho và cấp mã `NB-<mã đơn>`. Nhân viên cập nhật hành trình trong chi tiết đơn. Sau khi giao thành công, Quản lý hoặc Admin có thể xác nhận thu COD.

Chọn **Tắt giao nội bộ** để đơn mới trở lại GHN. Đơn đã đặt giữ nguyên phương thức và phí. Khi phí hoặc phương thức thay đổi, khách cần kiểm tra lại báo giá trước khi đặt.

### Mô phỏng trả hàng nội bộ

Mở đơn có mã giao `NB-<mã đơn>` đã giao thành công, chọn **Lập phiếu trả hàng**, gửi duyệt và duyệt toàn bộ đơn. Để thử cả ba cách, dùng ba đơn khác nhau.

* **Tạo vận đơn ngược** mở bản xem trước chuyến từ địa chỉ khách về kho. Cước mô phỏng bằng phí nội bộ của lượt giao đi trước giảm giá. Chọn **Người bán trả** hoặc **Người mua trả**. COD vẫn là 0 đ. Chọn **Xác nhận tạo vận đơn nội bộ** để cấp mã `NB-TRA-<mã đơn>-<mã phiếu>`. Nhân viên lần lượt bấm **Đã lấy hàng từ khách** → **Bắt đầu giao về kho** → **Đã nhận tại kho**. Trước khi lấy, có thể chọn **Hủy lấy hàng** để chuyển sang tự gửi hoặc nhận tại quầy.
* **Khách tự gửi** điền sẵn đơn vị và mã mẫu `NB-GUI-<mã phiếu>`. Nhân viên hoặc chủ đơn trên Shop có thể sửa rồi xác nhận. Nhân viên bấm **Nhận kiện khách gửi** khi mô phỏng hàng về.
* **Nhận tại quầy** chỉ cần xác nhận đã nhận hàng trực tiếp.

Cả ba cách đều dẫn tới **Chờ kiểm nhận hàng trả**. Bấm **Kiểm nhận và nhập kho**, khai số hỏng và xác nhận đã nhận đủ. Nếu cần, chọn **Xác nhận đã thu COD**. Quản lý hoặc Admin chọn **Mô phỏng hoàn tiền**, kiểm tra mã mẫu rồi xác nhận. Thao tác cập nhật tồn và báo cáo trong CSDL thử nghiệm, không gọi GHN lấy hàng hay chuyển tiền thật. Đơn nội bộ vẫn dùng phương thức này sau khi tắt công tắc. Đơn giao bằng GHN và yêu cầu đã gửi tới GHN từ trước vẫn theo GHN. Với CSDL cũ, hãy [nâng cấp phần kiểm nhận và hoàn tiền](ONLINE_DATABASE_SETUP.md#trả-hàng) kể cả khi đã cài vận đơn ngược. Sau đó khởi động lại Admin, Shop và tiến trình đồng bộ bằng `start.ps1`.

## Danh mục địa chỉ giao hàng hai cấp

Trang thanh toán và sổ địa chỉ lấy danh mục qua backend. Token và Shop ID chỉ dùng trên máy chủ. Shop tải danh sách phường/xã sau khi khách chọn một tỉnh/thành.

| Yêu cầu từ Shop | API GHN v3 |
| --- | --- |
| `GET /api/v1/storefront/shipping/ghn/provinces` | [Lấy Tỉnh/Thành (Mới)](https://developer.ghn.vn/vi/docs/master-data/get-province-new) |
| `GET /api/v1/storefront/shipping/ghn/wards?province_id=…` | [Lấy Phường/Xã (Mới)](https://developer.ghn.vn/vi/docs/master-data/get-ward-new) |

Backend chỉ trả `_id` và `name` của địa chỉ đang hoạt động, kiểm tra `parent_id` và lưu danh mục tối đa một giờ theo cấu hình GHN. Nếu không tải được danh sách, chọn **Tải lại địa chỉ GHN**. Khi đổi tỉnh, Shop xóa phường/xã và báo giá trước đó.

Shop gửi cặp số nguyên `province_id`, `ward_id` khi lấy phí, đặt đơn và lưu địa chỉ. Backend dùng `is_new_to_address=true`, `to_ward_id_v2` và `to_address_v2` khi [tính phí](https://developer.ghn.vn/vi/docs/order/calculate-fee). Tên tỉnh và phường do GHN trả về được giữ cùng báo giá để tạo vận đơn. Huế và các tỉnh/thành khác đều dùng quy trình này.

Mỗi CSDL dùng một môi trường GHN. Khi cài mới, chọn `@GhnEnv` trong `database/script.sql` trùng với `BOOKSTORE_GHN_ENV` trong `.env`. Nhập chính xác `staging` hoặc `production` bằng chữ thường, không thêm khoảng trắng. Bộ cài dừng trước khi tạo CSDL nếu giá trị sai. Để `staging` khi dùng bộ mẫu. Dùng CSDL riêng cho `production`. Lệnh `python -m backend.check_ghn` kiểm tra cấu hình này. Các thao tác tạo và đồng bộ vận đơn còn kiểm tra mã cửa hàng.

BookHub dùng trực tiếp `_id` của GHN làm `TINH_THANH.MATT` và `PHUONG_XA.MAPX`. Backend loại bỏ khoảng trắng ở hai đầu tên tỉnh và phường trước khi báo phí và lưu địa chỉ. Khi nạp trực tiếp bằng SQL, hãy loại bỏ khoảng trắng ở đầu và cuối tên để tránh lỗi khi nhập.

Khi lưu địa chỉ hoặc đặt hàng, kể cả đơn vãng lai, `sp_LuuDiaGioi` cho phép nhiều giao dịch cùng đọc mã đã có. Với mã còn thiếu, thủ tục khóa và kiểm tra lại trước khi thêm. Nếu GHN đổi tên hoặc chuyển phường sang tỉnh khác nhưng giữ nguyên mã, Shop dừng thao tác để nhà sách đối chiếu. Cập nhật trực tiếp tên hoặc quan hệ trong danh mục sẽ ảnh hưởng mọi đơn dùng mã đó.

Sổ địa chỉ và đơn hàng mỗi bên giữ `MAPX`, thông tin người nhận và địa chỉ chi tiết riêng. Đơn cũ vẫn tra được địa giới qua `vw_DiaGioiDonHang` khi khách sửa hoặc xóa địa chỉ. Với Huế, `GHN_DON_HANG.CACH_GHI_TINH` chỉ ghi kiểu tiền tố mà GHN chấp nhận lúc báo phí. Khi phát hành vận đơn, hệ thống ghép tiền tố với tên chuẩn từ danh mục.

### Đọc toàn bộ danh mục Huế

Chạy `python -m backend.check_ghn --hue-wards` trên máy có cấu hình GHN. Lệnh lấy ID của Huế từ danh mục tỉnh/thành rồi đọc hết các trang của [Lấy Phường/Xã (Mới)](https://developer.ghn.vn/vi/docs/master-data/get-ward-new). Mỗi dòng JSON gồm `_id`, `name`, `parent_id`, `type`, `status`, `extension_names`. Dòng cuối đếm các mục đang hoạt động có đúng mã tỉnh cha. Lệnh chỉ đọc danh mục, không cần kết nối SQL và không gọi API tính phí.

### Chọn dịch vụ trước khi tính phí

Shop gọi [Lấy dịch vụ](https://developer.ghn.vn/vi/docs/master-data/get-service) bằng POST. Header `ShopId` và trường số nguyên `shop_id` trong JSON đều dùng mã cửa hàng đã cấu hình vì đây cũng là cửa hàng có bảng giá mà Shop dùng. `from_district` lấy từ kho của cửa hàng trên GHN. Các số trong ví dụ cURL là dữ liệu mẫu. Điểm giao dùng `is_new_to_address=true`, `to_ward_id_v2` và `to_address_v2`.

Shop chỉ hỗ trợ một kiện dưới 20 kg. Khi GHN liệt kê dịch vụ, Shop chọn `service_type_id=2` và chặn báo giá nếu chỉ có hàng nặng hoặc danh sách rỗng. Với phường ở Huế, khi chưa có dịch vụ phù hợp, GHN trả `data: null` hoặc báo lỗi phường, Shop thử thêm địa chỉ kết thúc bằng “TP. Huế”. Nếu GHN nhận dạng cách viết này, Shop ưu tiên dùng nó để tính phí. Khi không đọc được danh sách hoặc GHN chưa xác định được phường, Shop vẫn tra cước trực tiếp với loại hàng nhẹ. Chỉ báo giá hợp lệ từ GHN mới mở nút đặt hàng.

### Khi GHN từ chối phường/xã

Shop luôn thử địa chỉ gốc trước. Riêng phường ở Huế, khi GHN trả HTTP 400 với mã lỗi phường/xã, Shop thử thêm tối đa ba cách viết tương đương trong cùng thời hạn. Các cách viết chỉ thay tiền tố thành phố và thêm hoặc bỏ chữ “Số” trước số nhà. Mã phường, tên phường, số nhà, tên đường và thông tin kiện hàng giữ nguyên. Shop dừng ngay khi có báo giá hợp lệ. Lỗi xác thực, quá tải hay thiếu dịch vụ không kích hoạt đổi cách viết.

Nếu GHN vẫn từ chối phường/xã, Shop trả HTTP 422 và cho khách kiểm tra lại địa chỉ. Khách có thể bấm **Cho phép xem trước với GHN**. Chỉ khi khách bấm nút, Shop mới gửi thêm tên và số điện thoại người nhận cho [API xem trước](https://developer.ghn.vn/vi/docs/order/preview). GHN nhận cùng địa chỉ hai cấp, thông tin kiện và tiền thu hộ như khi tạo vận đơn. Thao tác này không tạo vận đơn.

Các lần xem trước cũng dùng quy tắc trên. Đơn hàng lưu cách viết được GHN chấp nhận để gửi lại khi tạo vận đơn. Sổ địa chỉ vẫn lưu địa chỉ gốc với tên chuẩn GHN. Shop chỉ nhận báo giá xem trước khi GHN trả về `order_code` rỗng và `total_fee` hợp lệ. Nếu đổi tên hoặc số điện thoại sau khi xem trước, Shop tự tính lại phí theo địa chỉ. Muốn gửi thông tin người nhận mới cho API xem trước, khách cần đồng ý lại. Nếu cả hai cách đều thất bại, Shop giữ nguyên giỏ hàng, không đổi phường hoặc lấy cước của địa chỉ khác.

### Kiểm tra các tuyến Huế trên staging

Chạy `python -m backend.check_ghn --hue` để thử tính phí đến 16 Lê Lợi, Phường Thuận Hóa. Để so sánh Thuận Hóa, Thuận An, Phong Điền, Vỹ Dạ, Thủy Xuân và An Cựu, chạy từ thư mục gốc của dự án trên máy có cấu hình staging.

```powershell
python -m backend.check_ghn --hue-routes
```

Lệnh lấy mã phường đang hoạt động từ danh mục GHN và thử cùng một kiện COD tại sáu [địa chỉ công khai của thành phố Huế](https://hue.gov.vn/Portals/0/Uploads/00.00.H57/Nam2025/Thang6/00.00.H57_237_TB_UBND_2025_PL6.pdf). Nếu lỗi phường/xã, lệnh thử thêm API xem trước với người nhận mẫu. Lệnh không dùng dữ liệu khách hàng, không cần SQL và không tạo đơn. Kết quả chỉ áp dụng cho từng địa chỉ mẫu tại thời điểm thử.

Mỗi dòng ghi `ward_id`, `services`, `fee` và, nếu có, `preview`. Cột `services` cho biết kết quả tra dịch vụ với địa chỉ gốc. Nếu cần thử thêm, cột `services_tp` ghi kết quả với “TP. Huế”. `OK` cho biết có dịch vụ hàng nhẹ, `NOT_LISTED` là không thấy dịch vụ này, `NO_PICKUP_DISTRICT` là thiếu mã quận/huyện của kho, còn `WARD_IS_INVALID` cho biết GHN không xác định được quận/huyện từ địa chỉ mới.

Nếu GHN trả HTTP 200, `EMPTY_BODY` là nội dung phản hồi rỗng, `MISSING_DATA` là thiếu trường `data`, còn `NULL_DATA` là `data: null`. `INVALID_DATA_TYPE`, `INVALID_ROW` và `INVALID_SERVICE_TYPE` cho biết cấu trúc dữ liệu sai. Danh sách dịch vụ không đọc được vẫn cho phép thử tính phí riêng. Khi gặp lỗi tài khoản hoặc giới hạn yêu cầu, lệnh dừng để tránh gửi thêm.

Giá trị phí dạng số là cước tính bằng đồng. Khi thành công, `format` cho biết cách viết được chấp nhận. `original` dùng tên gốc, `city` dùng “Thành phố Huế”, `tp` dùng “TP. Huế”, còn `number` dùng “Thành phố Huế” và thay đổi tiền tố “Số” trước số nhà. Nếu cả hai API trả mã lỗi, giữ lại dòng đó cùng thời điểm và môi trường để đối chiếu với GHN. Không chia sẻ Token, tệp `.env` hoặc thông tin người nhận.

## Cài đặt trên môi trường thử nghiệm

1. Dùng SQL Server thử nghiệm và cài mới theo [hướng dẫn database](ONLINE_DATABASE_SETUP.md). Chạy `database/script.sql` rồi `database/sql_objects.sql`.
2. Tạo tài khoản thử nghiệm ở [GHN Staging](https://5sao.ghn.dev/), kiểm tra địa chỉ kho lấy hàng của cửa hàng. Lấy Token API ở mục Quản lý Token của [GHN Developer Staging](https://developer.ghn.dev/) và Shop ID của cửa hàng cùng môi trường. BookHub dùng địa chỉ lấy và trả hàng mặc định của shop.
3. Chép phần GHN từ [.env.example](../.env.example) vào `.env` ở gốc dự án. Điền Token và Shop ID ở máy chủ. Giữ `BOOKSTORE_GHN_ENV=staging`. Tạo một giá trị bí mật riêng bằng `python -c "import secrets; print(secrets.token_hex(32))"` cho `BOOKSTORE_GHN_WEBHOOK_SECRET`. Không dùng Token GHN làm giá trị này. Không đưa các giá trị bí mật vào frontend, URL hay Git.
4. Triển khai backend, Admin và Shop cùng phiên bản. Khởi động lại bằng `start.ps1` theo quy trình của dự án. Với bản dựng thủ công, chạy `npm run build` trong `web` rồi triển khai cả `dist-admin` và `dist-shop`.
5. Trên [Developer Staging](https://developer.ghn.dev/), vào cấu hình Webhook của tài khoản, chọn Order. Dùng phương thức POST với URL HTTPS công khai của Shop, đường dẫn `/api/v1/storefront/shipping/ghn/webhook`. Thêm custom header `X-BookHub-GHN` có giá trị bằng `BOOKSTORE_GHN_WEBHOOK_SECRET`. Chọn sự kiện chuyển trạng thái (`switch_status`). Đặt timeout 15 giây và bật thử lại. Cấu hình có thể cần khoảng 15 phút để có hiệu lực. Nếu chưa mở webhook, dùng **Đồng bộ GHN** trên Admin.
6. Chỉ chuyển sang `production` sau khi đã thử đủ trên Staging. Thay Token, Shop ID, khóa webhook và đăng ký URL trong [Developer Production](https://developer.ghn.vn/). Dùng database riêng cho hai môi trường. Không đổi cửa hàng hoặc môi trường trong lúc còn đơn đang giao. Các đơn lưu môi trường và Shop ID lúc đặt để ngăn tạo vận đơn nhầm tài khoản.

## Khi chỉ thấy Token và mã Client

1. Ở máy chạy backend, giữ `BOOKSTORE_GHN_ENV=staging` và đặt Token API thử nghiệm trong `.env`. Có thể để trống `BOOKSTORE_GHN_SHOP_ID` khi tra mã.
2. Chạy `python -m backend.check_ghn --shops` tại thư mục gốc. Lệnh gọi [Lấy Shop](https://developer.ghn.dev/vi/docs/shop/get-shop) bằng Token. Lệnh in mã cửa hàng đang hoạt động và tên trường còn thiếu của từng kho, không cần SQL và không sửa tệp.
3. Nếu có dòng `BOOKSTORE_GHN_SHOP_ID=...`, thay dòng tương ứng trong `.env`. Nếu có nhiều dòng, đối chiếu đúng điểm lấy hàng trước khi chọn một mã. Trường `client_id` là mã tài khoản, trường `_id` của từng shop mới là mã cần dùng.
4. Nếu danh sách trống, hãy kiểm tra thông tin điểm lấy hàng trên [5sao Staging](https://5sao.ghn.dev/). Khi chưa có điểm lấy hàng và không thấy tùy chọn tạo, liên hệ [hỗ trợ GHN](https://ghn.vn/pages/lien-he) để kiểm tra cửa hàng đầu tiên cho tài khoản thử nghiệm. [API tạo thêm cửa hàng](https://developer.ghn.dev/vi/docs/shop/create-shop) yêu cầu một cửa hàng đang hoạt động. Không dùng mã Client hoặc mã ví dụ để thay thế.
5. Chạy `python -m backend.check_ghn --api`. Khi lấy phí thử thành công, khởi động lại backend và lấy lại phí trong Shop.

## Kho staging chưa có địa chỉ lấy hàng

Cửa hàng có thể đang hoạt động nhưng thiếu `address`, `district_id` và `ward_code`. Nếu gặp `SHOP_INFO_ERROR` khi tính phí, hãy kiểm tra các trường này. Giữ Shop ID đang hoạt động trong `.env` để GHN xác nhận quyền đăng ký kho. Chạy tại thư mục gốc dự án trên máy của bạn.

```powershell
python -m backend.setup_ghn_shop
```

1. Nếu có kho đủ thông tin, nhập đúng Shop ID trong danh sách để thử phí với kho đó. Chọn `MOI` khi cần điểm lấy hàng khác. Nếu chưa có kho đủ thông tin, lệnh chuyển thẳng đến bước chọn địa chỉ.
2. Chọn số thứ tự tỉnh/thành, quận/huyện và phường/xã trong danh mục GHN có hỗ trợ lấy hàng. [API đăng ký kho](https://developer.ghn.dev/vi/docs/shop/create-shop) dùng danh mục ba cấp. Địa chỉ giao của khách vẫn dùng hai cấp.
3. Nhập số nhà và đường. Nhấn Enter ở phần tên và số điện thoại để dùng lại thông tin của cửa hàng hiện tại, hoặc nhập thông tin liên hệ của kho. Kiểm tra địa chỉ rồi gõ `TAO` để gửi yêu cầu tạo thêm một kho trong tài khoản thử nghiệm. Lệnh giữ nguyên kho cũ, không tạo vận đơn và từ chối chạy trên production.
4. Giữ lại dòng `BOOKSTORE_GHN_SHOP_ID=...` trên máy. Lệnh tự thử tính phí COD với mã vừa chọn hoặc đăng ký. Nếu nhận được phí mẫu và không còn đơn đang giao ở kho cũ, thay dòng tương ứng trong `.env` bằng dòng đã in. Chạy `python -m backend.check_ghn --api` để kiểm tra lại cấu hình và khởi động lại backend.

Nếu mất kết nối sau khi xác nhận, dùng `python -m backend.check_ghn --shops` trước khi thử lại để tránh tạo trùng. Nếu mã mới đã xuất hiện, chọn lại kho đó để thử phí. Nếu GHN từ chối đăng ký dù đã có Shop ID đang hoạt động, liên hệ GHN để cập nhật điểm lấy hàng trên staging. Không gửi ảnh màn hình có địa chỉ, số điện thoại, mã cửa hàng hoặc Token.

## Khi Shop báo “GHN tạm thời chưa sẵn sàng”

Thông báo này xuất hiện trước khi Shop gọi API tính phí. Bấm **Kiểm tra lại GHN** để tải lại giỏ. Nếu thông báo chỉ biến mất sau khi tải lại trang, hãy cập nhật và khởi động lại backend. Bản cũ bỏ sót trạng thái GHN khi thêm, đổi số lượng hoặc xóa sản phẩm.

Trên máy chạy backend, mở PowerShell ở thư mục gốc dự án. Dùng cùng môi trường Python với backend và chạy `python -m backend.check_ghn`. Nếu dùng môi trường ảo của dự án, chạy `.\.venv\Scripts\python.exe -m backend.check_ghn`. Lệnh chỉ đọc cấu hình và kiểm tra cấu trúc SQL bằng tài khoản Shop. Lệnh không in giá trị bí mật và không gọi GHN.

- Nếu lệnh báo tên biến GHN, kiểm tra `.env` ở thư mục gốc. Môi trường là `staging` hoặc `production`, Shop ID là số nguyên dương, Token phải thuộc cùng môi trường. Biến môi trường của tiến trình có ưu tiên cao hơn `.env`. Sau khi sửa, khởi động lại backend.
- Nếu tài khoản Shop chưa thấy đủ cấu trúc GHN, kiểm tra `BOOKSTORE_SQL_DATABASE`, quyền `rl_OnlineStoreApi` và cấu trúc hai file SQL ở trên. Không chạy bộ cài mới trên dữ liệu cũ.
- Khi kiểm tra cục bộ đạt, bấm **Kiểm tra lại GHN**, nhập đủ địa chỉ và đợi phí tự cập nhật để kiểm tra kết nối và thông tin tài khoản với dịch vụ thực tế.

## Khi GHN từ chối yêu cầu

Trên máy chạy Shop, chạy `python -m backend.check_ghn --api` ở thư mục gốc. Lệnh kiểm tra cả SQL và API GHN ở đúng môi trường cấu hình. Lệnh dùng [Get Shop](https://developer.ghn.vn/en/docs/shop/get-shop) để đối chiếu cửa hàng và báo trường hồ sơ còn thiếu. Khi có mã quận của kho, lệnh tra thêm [dịch vụ theo tuyến](https://developer.ghn.vn/vi/docs/master-data/get-service). Bước tính phí COD dùng một sản phẩm theo kích thước trong cấu hình và [địa chỉ mẫu của GHN](https://developer.ghn.vn/en/docs/order/calculate-fee). Lệnh không lấy dữ liệu khách hàng, không tạo kho hay vận đơn và không đổi môi trường.

| Kết quả | Cách xử lý |
|---|---|
| GHN từ chối xác thực | Dùng [Token API](https://developer.ghn.vn/en/docs/token/get-token) cùng môi trường với Shop. Nếu đã giới hạn IP, đối chiếu IP công cộng của máy chạy backend với danh sách cho phép. |
| Danh sách cửa hàng trống | Kiểm tra tài khoản đã [tạo cửa hàng lấy hàng](https://developer.ghn.vn/en/docs/shop/create-shop) đúng môi trường chưa. Lệnh vẫn thử lấy phí theo đúng cách Shop đang dùng. Nếu có phí nhưng danh sách trống, lệnh trả mã 1 vì chưa xác nhận được cửa hàng. |
| Không thấy cửa hàng hoặc `CLIENT_NOT_OWNER_OF_SHOP` | Kiểm tra `BOOKSTORE_GHN_SHOP_ID` là mã cửa hàng đang hoạt động (`_id`), tránh nhầm với mã khách hàng (`client_id`). Đối chiếu quyền của tài khoản lấy Token. |
| `SHOP_INFO_ERROR` | Kiểm tra hồ sơ kho ở trên. Nếu đủ thông tin mà vẫn lỗi, nhờ GHN kiểm tra điểm lấy hàng và quyền tính phí của cửa hàng trong đúng môi trường. |
| HTTP 400 với `SERVER_ERR_COMMON` hoặc `SERVER_ERROR_COMMON` khi **kiểm tra dịch vụ theo tuyến** trên staging | Nếu thấy `thử tính phí trực tiếp`, Shop đang hỏi GHN giá dịch vụ hàng nhẹ cho cùng địa chỉ. Kiểm tra kết quả của `/shipping/ghn/quote`. Nếu vẫn lỗi, xem dòng `[GHN] Shop` ở bước **tính phí**. |
| `SERVER_ERR_COMMON` kèm thông báo không lấy được thông tin kho | Thử **Xem trước vận đơn GHN** trong Admin. Kiểm tra kho lấy hàng, kho nhận hoàn và Shop ID trên GHN. Tính phí thành công chưa đảm bảo tạo được vận đơn. |
| `ROUTE_NOT_FOUND_SERVICE` hoặc `SERVICE_NOT_FOUND_CONFIG_FEE` | Kiểm tra khu vực lấy và giao hàng, dịch vụ hàng nhẹ và bảng giá của cửa hàng với GHN. |
| `WARD_IS_INVALID` | Kiểm tra số nhà, tên đường, phường/xã, tỉnh/thành và địa chỉ kho mặc định trên GHN. |
| `SEND_WARD_IS_INVALID` khi tính phí | BookHub tra đúng kho theo Shop ID và thử lại một lần với mã quận và phường lấy hàng do GHN trả về. Nếu vẫn bị từ chối, đối chiếu địa chỉ kho, kiểm tra số nhà, đường hoặc thôn/ấp của điểm giao và thử xem trước với địa chỉ hai cấp đã chọn. |
| `USER_ERR_COMMON` khi tính phí | Kiểm tra kho lấy hàng, kích thước, khối lượng và giá trị hàng. So sánh kết quả phí mẫu với giỏ đang gặp lỗi. |
| `ReadTimeout` hoặc `ConnectTimeout` khi tính phí | Xem thời gian và kết quả cuối của lệnh. Nếu vẫn lỗi 504, thử lấy phí lại sau. Khi cửa hàng và địa chỉ đã được xác nhận, không cần cài lại SQL. |
| `ConnectError`, `ProxyError`, `ReadError` hoặc `RemoteProtocolError` | Kiểm tra kết nối HTTPS từ máy chạy backend đến GHN và cấu hình proxy. Nếu lỗi kéo dài, ghi lại thời điểm, môi trường và loại lỗi để đối chiếu với GHN. |
| Lấy được phí mẫu | Thử lấy phí lại trong Shop với địa chỉ đầy đủ. Kiểm tra backend đang chạy cùng phiên bản và cấu hình với lệnh vừa chạy. |

BookHub chờ tối đa 20 giây cho mỗi lần đọc phản hồi tính phí. Các lượt tính lại tiền thu hộ COD dùng chung mốc 45 giây để giới hạn thời gian chờ của lượt tiếp theo. Khi gặp lỗi mạng tạm thời ở API tính phí, BookHub thử lại tối đa một lần cho cả báo giá. API xem trước không tự thử lại khi lỗi mạng. Dòng `retry=True` cho biết hệ thống đang thử lại. Thao tác tạo và hủy vận đơn không tự gửi lại. Nếu không lấy được cước, giỏ hàng vẫn được giữ và khách chưa thể đặt đơn.

Sau khi sửa `.env`, khởi động lại backend. Khi báo lỗi, chỉ gửi các dòng `[GHN]` từ lệnh kiểm tra. Giữ kín Token, OTP, tệp cấu hình và phản hồi thô của nhà vận chuyển.

## Thử một kho khác trên staging

Trong **Đơn hàng online**, mở đơn đã xác nhận, đang chuẩn bị hoặc đã xuất kho, chọn **Xem trước vận đơn GHN**. BookHub gửi thông tin người nhận, kiện hàng và tiền thu hộ của đơn đến [API xem trước](https://developer.ghn.dev/vi/docs/order/preview). Thao tác này không tạo vận đơn, không xuất kho và không thay đổi số tiền khách đã chốt. Với đơn GHN mới, kiểm tra xong thì chọn **Chuẩn bị hàng** để xuất kho và tạo vận đơn.

Để đối chiếu trước khi đổi kho, trên máy chạy Shop dùng lệnh sau với mã đơn thử nghiệm chưa từng có vận đơn.

```powershell
python -m backend.ghn_staging MA_DON --city "Đà Nẵng"
```

Danh sách dùng mã quận/huyện của kho đã đăng ký trên GHN, giới hạn ở các kho đang hoạt động cùng chủ tài khoản, có thông tin liên hệ và hỗ trợ lấy hàng. Chỉ chọn kho được phép xử lý đơn thử nghiệm. Nhấn Enter để hủy. Sau khi chọn, BookHub giữ nguyên địa chỉ giao hai cấp và COD, chỉ thay Shop ID trong yêu cầu xem trước. Không gửi ảnh chụp danh sách kho, thông tin khách hoặc Token khi báo lỗi.

## Có phí mẫu nhưng web báo 502

Lệnh `python -m backend.check_ghn --api` mở một tiến trình mới. Backend đang chạy có thể vẫn dùng mã nguồn hoặc cấu hình cũ. Trong cửa sổ backend, nhấn Ctrl+C rồi chạy `python -m backend` tại đúng thư mục vừa kiểm tra với cùng môi trường Python. Có thể giữ nguyên Caddy và Admin.

1. Lấy lại phí với giỏ hàng hiện tại. Nếu GHN từ chối, xem dòng `[GHN] Shop` ngay trên cửa sổ backend. Dòng này ghi bước gọi, HTTP của GHN và mã lỗi. Mã 502 trong nhật ký truy cập là trạng thái BookHub trả về trình duyệt.
2. Nếu dòng này báo `khác .env`, kiểm tra các biến được nêu tên trong môi trường chạy backend. Biến đã đặt ở tiến trình được ưu tiên hơn giá trị trong tệp. Backend không tự đổi cửa hàng khi đang chạy.
3. Nếu cấu hình khớp, có thể thử tính phí tự động với COD và địa chỉ mẫu `15 Thùy Vân, Phường Vũng Tàu, Hồ Chí Minh`. Giữ nguyên giỏ hàng, không đặt đơn. Nếu chỉ địa chỉ mẫu lấy được phí, kiểm tra tuyến và cách ghi địa chỉ giao thật. Khôi phục địa chỉ giao thật trước khi đặt hàng.

Trong ô địa chỉ chi tiết, chỉ cần nhập số nhà, đường, thôn/ấp hoặc tòa nhà. BookHub ghép tên phường/xã và tỉnh/thành đã chọn khi báo giá và tạo vận đơn. Ví dụ, với `16 Lê Lợi, Phường Thuận Hóa, Thành phố Huế`, nếu hai cấp đã chọn trùng khớp, BookHub lưu `16 Lê Lợi` vào phần chi tiết. Sổ địa chỉ, đơn hàng và vận đơn chỉ hiển thị mỗi cấp một lần. Khi GHN không xác định được tuyến, BookHub giữ nguyên điểm giao và không thay bằng phí của tuyến khác.

## Kiểm tra từ giỏ hàng đến giao hàng

- Chọn sản phẩm còn hàng rồi mở trang thanh toán. Với tài khoản Shop, chọn địa chỉ trong sổ hoặc chọn **Chỉnh sửa → Lưu địa chỉ** để cập nhật. Shop ngừng lấy phí khi đang sửa và tính lại sau khi lưu hoặc hủy. Khách vãng lai nhập đủ địa chỉ để xem phí. Khi địa chỉ, nội dung giỏ hoặc phương thức thanh toán thay đổi, Shop xóa phí cũ, chờ 550 ms rồi gửi yêu cầu mới. Kết quả đến muộn không thay thế kết quả hiện tại. Nếu gặp lỗi, kiểm tra địa chỉ hoặc chọn **Thử lại**.
- Phí đã nhận không hết hạn theo thời gian. Chữ ký xác thực phiên, kho, giỏ hàng, địa chỉ, cách thanh toán và kiện hàng. Sau khi thông tin thay đổi, khách phải kiểm tra lại tổng trước khi đặt. Quyền gửi thêm thông tin người nhận để xem trước khi GHN gặp lỗi tuyến vẫn có thời hạn riêng. Thời hạn giữ hàng và thanh toán VNPay giữ nguyên.
- Kiểm tra tổng và đặt đơn. Đối với COD, GHN thu hộ tổng giá hàng và phí khách đã duyệt. Với đơn VNPay đã thanh toán, tiền thu hộ bằng 0. Shop trả phí dịch vụ cho GHN trong cả hai trường hợp. Phí tại thời điểm tạo vận đơn được lưu riêng, không thay đổi số tiền trên đơn hàng.
- Vào **Đơn hàng online** trong Admin, chọn **Xác nhận đơn** rồi đối chiếu kiện hàng. Khi bấm **Chuẩn bị hàng**, BookHub kiểm tra giữ hàng, trừ tồn một lần và tự gửi yêu cầu tạo vận đơn cho GHN. Production yêu cầu xác nhận lấy hàng thật. Khi GHN trả mã, có thể bấm **In nhãn A5** trong lúc chờ lấy hàng. Đơn vẫn ở trạng thái **Đang chuẩn bị** cho đến khi GHN báo đã lấy hàng hoặc có diễn biến tiếp theo.
- Nếu đã xuất kho nhưng chưa lưu được mã, tải lại chi tiết và chọn **Kiểm tra mã GHN**. Giữ kiện tại kho cho đến khi xác định được vận đơn. Xem [cách khôi phục bên dưới](#khôi-phục-mã-vận-đơn-sau-khi-xuất-kho).
- Server tự đồng bộ qua webhook và kiểm tra định kỳ. Khi cần kiểm tra ngay, chọn **Đồng bộ GHN**. Backend tra cứu lại mã vận đơn, mã yêu cầu và Shop ID từ GHN, chỉ cập nhật vận đơn mới nhất. Theo dõi kết quả trong lịch sử giao hàng Admin và trang tra cứu đơn của khách. Trạng thái giao thành công không tự xác nhận COD. Quản lý xác nhận sau đối soát.
- Quản lý hoặc Admin chọn **Hủy đơn hàng**, nhập lý do dành cho khách rồi xác nhận. Khi đơn đã có mã và đang chờ lấy hàng, BookHub tự gửi yêu cầu hủy đến GHN. Nếu đang chờ xác nhận, giữ kiện hàng tại kho và chọn **Đồng bộ GHN** để kiểm tra. GHN có thể trả trống mã yêu cầu khi trạng thái là `cancel`. Mã vận đơn và cửa hàng vẫn phải khớp.
- Chỉ khi đơn đã hủy, khách mới thấy lý do trong chi tiết đơn hoặc trang tra cứu. Đơn đã hủy không thể mở lại hay cấp vận đơn khác. Khách muốn mua tiếp cần đặt đơn mới.
- Khi hàng đã xuất, quản lý kiểm đủ hàng có thể bán lại rồi chọn **Kiểm nhận và nhập lại kho** một lần. Với đơn GHN tự hủy hoặc hoàn về ngoài quy trình trên, kiểm tra đơn ở **Chờ kiểm nhận hàng hoàn** rồi bấm **Hủy đơn hàng** và ghi lý do. Đơn đã thu tiền chuyển sang chờ hoàn tiền. Kiểm tra và thực hiện hoàn tiền trước khi ghi nhận đối soát.

### Lọc đơn cần xử lý

Trong **Đơn hàng online**, Quản lý và Admin chọn một nhóm ở ô **Tất cả công việc**. Có thể lọc thêm theo trạng thái và tìm theo mã đơn, tên hoặc số điện thoại. Đơn chờ lâu nhất hiện trước. Chọn **Xóa bộ lọc** để xem lại toàn bộ danh sách.

| Nhóm | Thời gian chờ và cách xử lý |
| --- | --- |
| Giao thất bại, chờ xử lý | Đối chiếu các đơn GHN báo `delivery_fail` hoặc `waiting_to_return`. Xác minh khách có từ chối nhận hay còn chờ giao. |
| Chờ GHN xác nhận hủy | Tính từ lúc BookHub ghi yêu cầu. Giữ hàng tại kho, đồng bộ và liên hệ GHN nếu kết quả vẫn chưa rõ. |
| Đã xuất kho, thiếu mã vận đơn | Kiểm tra mã GHN trước khi bàn giao hoặc cấp mã. |
| COD chưa đối soát | Đơn đã giao hoặc hoàn tất còn chờ thu COD. Đối chiếu chứng từ trước khi xác nhận. |
| Chờ kiểm nhận và nhập lại | Tính từ khi vận đơn chuyển sang đã hoàn về, gồm cả hủy trước lấy hàng đã xuất kho. Sau khi chốt hủy và kiểm đếm thực tế, Quản lý hoặc Admin mở chi tiết đơn, chọn **Kiểm nhận và nhập lại kho** và nhập mã biên bản. Chỉ ghi nhận khi toàn bộ hàng có thể bán lại. |
| Chờ hoàn tiền | Tính từ khi giao dịch chuyển sang chờ hoàn, kể cả IPN đến muộn. Chỉ xác nhận khi đã hoàn đủ tiền và có chứng từ. |

Lọc các bước trả hàng sau giao bằng **Trạng thái đơn hàng**. Nhóm kiểm nhận và nhóm hoàn tiền cũng hiển thị đơn trả sau giao khi đến bước tương ứng. Riêng đơn hủy có thể cùng lúc chờ kiểm nhận và chờ hoàn tiền. Đối soát một việc không làm mất việc còn lại. Nếu dữ liệu cũ thiếu lịch sử, hệ thống dùng mốc cập nhật đơn hoặc ngày đặt để xếp thứ tự.

**Đồng bộ GHN gần nhất** là lúc BookHub lưu kết quả tra cứu hợp lệ, kể cả khi trạng thái giữ nguyên. Tra cứu lỗi, sai vận đơn hoặc trả về dữ liệu cũ hơn không làm mới mốc này. Khi GHN từ chối hủy rõ ràng và đơn còn chờ lấy hàng, chi tiết đơn hiển thị thời điểm từ chối cho Quản lý và Admin. Kiểm tra lại với GHN trước khi quyết định xử lý tiếp.

### Khôi phục mã vận đơn sau khi xuất kho

Nếu GHN đã cấp mã nhưng mất kết nối hoặc SQL Server chưa ghi được kết quả, **Kiểm tra mã GHN** sẽ [tra theo mã yêu cầu ban đầu](https://developer.ghn.vn/vi/docs/order/info-by-client-code) và [đọc cước vận đơn](https://developer.ghn.vn/vi/docs/order/fee). BookHub chỉ gửi GET đến GHN. Thao tác này không yêu cầu lấy hàng lần nữa, không trừ tồn và không đổi phí khách đã trả.

1. Khi mã yêu cầu, kho, tiền thu hộ và cước đã được xác minh, BookHub lưu mã cùng trạng thái GHN trong một giao dịch. Kiểm tra trạng thái mới trước khi in nhãn hoặc hủy đơn. Nếu tài xế đã lấy hàng, không hủy theo luồng chờ lấy hàng.
2. Nếu tra cứu lỗi hoặc dữ liệu không khớp, giữ nguyên đơn. Thử kiểm tra lại hoặc đối chiếu với GHN theo mã `BH-<mã đơn>-0`. Khi chưa xác định được vận đơn, BookHub chặn hủy và xuất kho lại.
3. Chỉ khi GHN xác nhận chưa cấp mã và vẫn cần giao, chọn **Tạo vận đơn GHN** để thử lại với [cùng mã yêu cầu](https://developer.ghn.vn/vi/docs/order/create). Không tạo thêm thủ công trên cổng GHN.

### Đối soát yêu cầu hủy đang chờ

BookHub ghi lý do và thời điểm trước khi gửi lệnh hủy. Nếu mất kết nối, lần tra cứu đầu có thể vẫn báo chờ lấy hàng. Tình huống này cũng có thể xảy ra khi backend dừng ngay sau khi ghi yêu cầu. **Không gửi lại lệnh hủy, in nhãn hoặc bàn giao kiện hàng** trong lúc chưa rõ kết quả.

| Kết quả | Cách xử lý |
| --- | --- |
| GHN từ chối rõ ràng | BookHub bỏ yêu cầu chưa chốt. Quản lý đồng bộ lại, kiểm tra nguyên nhân và chỉ thao tác tiếp nếu đơn vẫn đủ điều kiện. |
| GHN báo đã nhận hoặc chưa rõ đã nhận | API trả `accepted: true` hoặc `accepted: null`. Khi còn chờ lấy hàng, `pending_sync: true`. Nút **Đồng bộ GHN**, webhook và tác vụ nền chỉ tra cứu vận đơn. |
| GHN xác nhận `cancel` đúng vận đơn và kho | BookHub chốt `DA_HUY` một lần và công bố lý do. Kiểm nhận hàng và hoàn tiền vẫn là các bước riêng. |
| Tài xế đã lấy hàng | Kiểm tra trạng thái mới và làm việc với GHN về việc trả hàng nếu cần. Không chốt hủy trước lấy hàng. |

Nếu sau khi đồng bộ vẫn chưa có kết quả, Quản lý mở chi tiết đơn, đối chiếu mã vận đơn, kho, môi trường và thời điểm ghi nhận với GHN. Lưu mã hỗ trợ để theo dõi đến khi có kết luận. Nếu GHN đã nhận, yêu cầu GHN xác minh kết quả trên chính vận đơn đó rồi đồng bộ lại.

Chỉ khi GHN **xác nhận không nhận hoặc đã từ chối yêu cầu** và không còn lệnh đang gửi, Quản lý mới chuyển mã hỗ trợ cho người phụ trách CSDL. Trong một giao dịch, khóa đơn, đối chiếu đúng vận đơn hiện hành còn chờ lấy hàng và thời điểm của yêu cầu gốc trong `YEU_CAU_HUY_DON` trước khi dùng `dbo.sp_BoYeuCauHuyDon` cho riêng đơn đó. Dừng nếu thông tin thay đổi. Sau đó tải lại chi tiết để Quản lý quyết định bước tiếp theo. Thời gian chờ và trạng thái `ready_to_pick` không đủ để kết luận GHN từ chối.

## Chuyển trạng thái thủ công trên staging

Để thử luồng giao hàng khi GHN staging chưa phát sinh sự kiện, đăng nhập Admin bằng tài khoản **admin** hoặc vai trò **Quản lý**. Mở **Đơn hàng online**, chọn đơn rồi tìm mục **Vận đơn và theo dõi giao hàng**.

1. Chọn **Chuyển trạng thái** trên vận đơn GHN mới nhất. Nút chỉ hiện khi ứng dụng và CSDL cùng dùng staging, đúng cửa hàng và vận đơn còn bước hợp lệ. Đơn đang chờ GHN xác nhận hủy phải chờ xử lý xong.
2. Chọn bước tiếp theo và bấm **Xác nhận chuyển**. Từ lần đầu xác nhận, BookHub dừng đồng bộ GHN cho riêng vận đơn này, kể cả khi khởi động lại. Để thử webhook hoặc đồng bộ GHN, dùng một đơn khác.
3. Thử **Đã lấy hàng** → **Đang giao** → **Giao thành công**. Đơn chuyển sang **Đã giao**. Việc xác nhận thu COD vẫn thực hiện riêng. Nếu chọn **Giao thất bại** → **Đã hoàn về**, đơn chuyển sang **Chờ kiểm nhận hàng hoàn** và chưa cộng tồn kho.

BookHub lưu người thao tác trong lịch sử xử lý nội bộ. Mỗi bước ghi vào lịch sử vận đơn với điểm cập nhật `BookHub · thủ công (staging)`. Giữ nguyên dấu này để tác vụ nền và webhook nhận biết vận đơn thủ công. Trạng thái và thời điểm đồng bộ cuối cùng từ GHN được giữ nguyên. Tính năng dùng cấu trúc CSDL hiện có. Khi triển khai, cập nhật cả Admin, backend và tiến trình đồng bộ GHN.

## Đồng bộ trạng thái vận đơn

- Server tra tối đa 30 vận đơn giao đi và 30 vận đơn ngược đang mở của đúng kho và môi trường mỗi đợt, lần lượt theo mã nội bộ. Mặc định nghỉ 60 giây giữa các đợt, có thể đặt `BOOKSTORE_GHN_SYNC_INTERVAL_SECONDS` từ 15 giây. Khi chạy Uvicorn trực tiếp sẽ không có tiến trình này. Trang chi tiết đang mở đọc lại BookHub mỗi 30 giây. GHN staging có thể giữ nguyên trạng thái nếu chưa có sự kiện.
- Quản lý hoặc Admin có thể yêu cầu GHN thực hiện các thao tác sau trên vận đơn hiện tại. Hãy kiểm tra môi trường và mã đơn trước khi xác nhận.

| Thao tác | Trạng thái GHN cho phép trong BookHub |
| --- | --- |
| [Hủy tự động khi quản lý hủy đơn hàng](https://developer.ghn.vn/vi/docs/order/cancel) | `ready_to_pick`, `picking`, `money_collect_picking` |
| [Yêu cầu trả hàng](https://developer.ghn.vn/vi/docs/order/return) | `delivery_fail`, `storing`, `waiting_to_return` |

BookHub tra lại chi tiết trước khi gửi. Nếu GHN đã đổi trạng thái, hãy kiểm tra lại đơn. Với HTTP 200, BookHub vẫn kiểm tra `result` của đúng mã vận đơn, sau đó đọc lại trạng thái từ GHN. Khi chưa nhận được kết quả đồng bộ, chọn **Đồng bộ GHN** trước khi gửi yêu cầu khác.

## Trả hàng online

Mở **Admin → Bán hàng → Đơn hàng online**. Dùng bộ lọc **Trạng thái đơn hàng** để tìm đơn đang trả. Khách đăng nhập xem tiến độ tại **Đơn hàng của tôi → Xem chi tiết**. Lịch sử giao ban đầu vẫn còn trên đơn.

| Tình huống | Cách xử lý |
|---|---|
| Khách chưa nhận, bưu tá còn giữ kiện | Theo dõi hoàn về trên vận đơn giao đi. |
| Khách đã nhận rồi muốn trả | Trả toàn bộ đơn. Nhà sách hoàn đủ tiền thực thu sau khi nhận đủ hàng, kể cả hàng hỏng. |
| Khách muốn lấy sản phẩm khác | Xử lý trả và hoàn tiền. Khách đặt đơn mới hoặc chọn **Mua lại** rồi chỉnh giỏ hàng. BookHub chưa liên kết đơn thay thế hay tự tính chênh lệch. |

### Khách không nhận hàng

1. GHN báo `delivery_fail` hoặc `waiting_to_return`. BookHub cập nhật qua webhook hoặc tiến trình đồng bộ, mặc định mỗi 60 giây khi tiến trình đang chạy. Vào **Việc cần xử lý → Giao thất bại, chờ xử lý**. Xác minh với khách hoặc GHN, vì khách có thể chỉ tạm vắng.
2. Nếu khách từ chối, Quản lý hoặc Admin chọn **Yêu cầu GHN trả hàng** trên vận đơn gốc khi GHN cho phép. Nếu GHN đã bắt đầu hoàn, chỉ cần theo dõi. Tránh tạo thêm chuyến lấy hàng.
3. Khi vận đơn gốc báo `returned`, đơn hiện **Chờ kiểm nhận hàng hoàn**. Kiểm tra kiện thực nhận, chọn **Hủy đơn hàng**, ghi lý do, chẳng hạn *Khách không nhận hàng*. Đơn chuyển sang **Đã hủy**.
4. Với hàng đã xuất, Quản lý hoặc Admin chọn **Kiểm nhận và nhập lại kho** một lần khi đủ toàn bộ hàng có thể bán lại, nhập mã biên bản. Nếu thiếu hoặc hỏng, giữ lại để đối chiếu với bên vận chuyển trước khi chốt nhập.
5. COD chưa thu thì không có tiền phải hoàn. Nếu VNPay đã thu, hoàn tiền qua kênh thực tế, kiểm tra chứng từ rồi chọn **Xác nhận đã hoàn tiền**. Nhập kho và đối soát tiền của đơn hủy là hai thao tác độc lập.

### Khách đã nhận hàng

**Tiếp nhận.** Khách gửi mã đơn và lý do qua **Liên hệ nhân viên**, điện thoại hoặc trực tiếp. Tin nhắn không tự tạo phiếu. Nhân viên kho, Quản lý hoặc Admin xác minh chủ đơn, mở chi tiết đơn, chọn **Lập phiếu trả hàng**, nhập kênh và lý do rồi **Gửi duyệt**. Kênh Chat cần có tin của chủ đơn từ lúc đặt. Khách vãng lai có thể liên hệ qua điện thoại hoặc tại quầy.

**Điều kiện.** Đơn ở **Đã giao** hoặc **Hoàn tất**, có vận đơn mới nhất giao thành công và còn hạn. Mặc định 7 ngày tính từ lúc giao thành công, cấu hình bằng `BOOKSTORE_RETURN_WINDOW_DAYS`. Tự hoàn tất sau 24 giờ không đặt lại hạn. Mỗi đơn chỉ có một yêu cầu đang xử lý, đủ tất cả sản phẩm và số lượng đã giao. Phiếu đã lập đúng hạn vẫn được xử lý sau khi hết hạn.

**Xét duyệt.** Quản lý hoặc Admin lọc **Chờ duyệt trả hàng** và chọn **Duyệt phiếu** hoặc **Từ chối**. Nếu từ chối, phải ghi lý do cho khách. Đơn trở về trạng thái giao trước đó và có thể lập lại nếu còn hạn. Khi đang trả, khách và tác vụ 24 giờ đều không thể chốt hoàn tất đơn.

| Trạng thái đơn | Thao tác tiếp theo |
|---|---|
| Chờ duyệt trả hàng | Quản lý hoặc Admin xét yêu cầu cho toàn bộ đơn. |
| Chờ gửi trả hàng | Thống nhất cách trả với khách. |
| Đang trả hàng | Theo dõi chuyến lấy hàng hoặc kiện khách tự gửi. |
| Chờ kiểm nhận hàng trả | Đối chiếu hàng thực nhận với toàn bộ đơn gốc. |
| Chờ đối soát COD để hoàn tiền | Chỉ xuất hiện khi chưa xác nhận thu COD. Quản lý hoặc Admin kiểm tra tiền thu hộ rồi chọn **Xác nhận đã thu COD**. |
| Chờ hoàn tiền | Quản lý hoặc Admin hoàn tiền thực tế, đối chiếu và lưu chứng từ. |
| Đã hoàn tiền | Đơn kết thúc. Khách xem số tiền, phương thức và thời điểm hoàn. |

#### Ba cách nhận hàng

- **Tạo vận đơn ngược** tạo chuyến mới từ địa chỉ khách trên đơn gốc về kho của Shop ID. [API trả hàng GHN](https://developer.ghn.vn/vi/docs/order/return) áp dụng cho kiện còn ở GHN. Khi đã [giao thành công](https://developer.ghn.vn/vi/docs/master-data/order-status), vận đơn giao đi đã kết thúc. Lần bấm đầu chỉ xem thông tin hai đầu, kiện hàng và cước dự kiến. Kiểm tra và xác nhận để đặt lấy hàng. Trên production, xác nhận sẽ đặt chuyến thật. Chọn **Người bán trả** (mặc định, nhà sách nhận kiện) hoặc **Người mua trả** (khách gửi kiện). Mỗi lần đổi bên trả phí, cần đợi báo giá mới. COD bằng 0. Khi đã đặt lấy hàng, bên trả phí được giữ cố định kể cả khi gửi lại hoặc kiểm tra mã. Chủ đơn xem mã trên Shop. Nhân viên có thể chọn **Đồng bộ vận đơn ngược**. Khi chuyến về báo `delivered`, đơn chờ kiểm nhận.
- **Khách tự gửi**. Thống nhất địa chỉ nhận với khách. Sau khi giao kiện cho hãng, chủ đơn chọn **Tôi đã tự gửi hàng** trên Shop, nhập tên hãng và mã gửi. Nhân viên cũng có thể nhập thay. Mã này do người gửi cung cấp. Khi nhận đúng kiện, nhân viên chọn **Nhận kiện khách gửi** và xác nhận.
- **Nhận tại quầy**. Khi khách mang đủ hàng của đơn online tới nhà sách, nhân viên chọn **Nhận tại quầy → Xác nhận đã nhận** ngay trong đơn online. Hai cách tự trả đều không tạo chuyến GHN.

Nếu mất phản hồi khi tạo chuyến, dùng **Kiểm tra mã GHN** để tra theo mã đối tác `BHR-<mã đơn>-<mã phiếu>`. Chỉ gửi lại cùng yêu cầu sau 60 giây nếu đã đối chiếu với GHN và biết chưa cấp mã. Khi còn chờ xác minh, không chuyển sang tự gửi. Nếu chuyến ngược bị hủy hoặc GHN trả lại kiện cho khách, có thể chuyển sang tự gửi hoặc mang tới quầy. Nếu thất lạc hoặc có sự cố, đối chiếu với GHN trước khi xử lý tiếp.

#### Thử chuyển trạng thái vận đơn ngược

Trên staging, Quản lý hoặc Admin vào chi tiết đơn, tìm vận đơn ngược GHN rồi chọn **Chuyển trạng thái**. Chọn bước tiếp theo và bấm **Xác nhận chuyển**. Ví dụ, đi từ đã lấy hàng đến đang giao về nhà sách rồi đã giao về nhà sách. Có thể thử cả giao thất bại và trả lại kiện cho khách. Lần xác nhận đầu tiên dừng đồng bộ và webhook cho riêng vận đơn ngược này. GHN giữ nguyên trạng thái. Khi kiện về kho vẫn cần kiểm nhận trước khi hoàn tiền.

#### Kiểm nhận, nhập kho và hoàn tiền

1. **Nhận kiện** chỉ cập nhật tiến độ. Với đơn cũ có nhiều phiếu, phải xử lý xong các phiếu chờ duyệt và nhận đủ các kiện đã duyệt. Nếu thiếu hàng so với đơn gốc, giữ nguyên bước kiểm nhận và liên hệ khách để nhận bổ sung.
2. **Kiểm nhận và nhập kho** dành cho Nhân viên kho, Quản lý hoặc Admin. Kiểm đủ đơn, nhập số hỏng từng dòng, xem số nhập lại, đánh dấu xác nhận rồi chọn **Xác nhận kiểm nhận**. Kho chỉ cộng phần bán được và cập nhật giá vốn, thẻ kho. Hàng hỏng tính vào tổn thất. Biên bản chỉ ghi một lần cho mỗi đơn.
3. **Đối soát** đúng khoản đã thu. Tiền hoàn bằng tiền hàng sau giảm cộng phí giao ban đầu đã thu. Không trừ giá hàng hỏng hay cước vận đơn ngược. Với COD, chờ xác nhận đã thu. Với VNPay, cần giao dịch thành công khớp tổng thanh toán.
4. **Ghi nhận hoàn tiền** dành cho Quản lý hoặc Admin. Chuyển tiền, trả tiền mặt hoặc hoàn qua VNPay cho giao dịch VNPay trước. Chọn phương thức, nhập mã chứng từ chưa dùng, đánh dấu đã hoàn đủ và bấm **Xác nhận hoàn tiền**. BookHub chỉ ghi nhận kết quả, không gọi ngân hàng hay VNPay để chuyển tiền. Nếu mất phản hồi, kiểm tra lại chi tiết đơn và chứng từ trước khi thao tác tiếp.
5. **Đã hoàn tiền** kết thúc quy trình. Không thể nhập kho hoặc ghi nhận hoàn lần hai. Shop không hiển thị ghi chú kho, mã nhân viên hay mã chứng từ nội bộ.

**Ví dụ.** Đơn 3 cuốn giá 150.000 đồng/cuốn, không có giảm giá, phí giao đã thu 24.000 đồng. Khách trả đủ 3 cuốn, trong đó 1 cuốn hỏng. Kho cộng 2 cuốn, khách nhận lại **474.000 đồng**. Nếu cả 3 cuốn đều hỏng, kho cộng 0 và số tiền hoàn vẫn là **474.000 đồng**.

## Thông số và giới hạn

Shop tự lấy số đo của một đơn vị bán từ `dbo.SAN_PHAM` theo mã sản phẩm. `KHOI_LUONG_G` là khối lượng theo gram. `DAI_MM`, `RONG_MM`, `CAO_MM` là chiều dài, chiều rộng và chiều cao (độ dày của sách) theo milimét. Nếu bán theo bộ, dùng số đo của cả bộ.

Trong Admin, vào **Sản phẩm → Thêm sản phẩm** hoặc chọn một sản phẩm rồi bấm **Chỉnh sửa**. Phần **Khối lượng và kích thước** nằm ngay dưới giá và VAT. Nhập khối lượng từ 1 đến 19.999 g và mỗi chiều từ 1 đến 2.000 mm bằng số nguyên, chưa tính bao bì. Ô cuối là **Độ dày** với sách và **Chiều cao** với sản phẩm khác.

Có thể để trống từng ô hoặc xóa số đo cũ rồi lưu. “Mặc định” hoặc dấu “—” trong danh sách và chi tiết sản phẩm cho biết thông số còn trống. Shop lấy giá trị cấu hình tương ứng khi ước tính, giữ nguyên các số đo đã biết và không ghi giá trị ước tính vào sản phẩm.

BookHub tính một kiện xếp chồng. Mỗi món được xoay cạnh dài theo cùng hướng. Đáy kiện lấy cạnh dài lớn nhất và cạnh ngắn lớn nhất. Độ dày và khối lượng nhân theo số lượng rồi cộng bao bì một lần. Kích thước làm tròn lên cm sau khi cộng. Với món khó xếp chồng, cần kiểm tra kiện thực tế trước khi bàn giao.

Một kiện phải dưới 20 kg kể cả bao bì, mỗi chiều tối đa 200 cm, giá trị nguyên đồng tối đa 5 triệu đồng. Khách cần tách đơn khi vượt giới hạn. Các ô thiếu số đo dùng cấu hình dưới đây.

| Biến | Mặc định | Ý nghĩa |
|---|---:|---|
| `BOOKSTORE_GHN_ITEM_G` | 350 | Khối lượng mỗi sản phẩm theo gram |
| `BOOKSTORE_GHN_PACKING_G` | 100 | Bao bì mỗi kiện theo gram |
| `BOOKSTORE_GHN_LENGTH_CM` | 28 | Chiều dài theo cm |
| `BOOKSTORE_GHN_WIDTH_CM` | 22 | Chiều rộng theo cm |
| `BOOKSTORE_GHN_ITEM_CM` | 2 | Độ dày mỗi sản phẩm theo cm, cộng thêm 2 cm cho bao bì |

Nếu số đo thay đổi làm thay đổi thông số kiện trước khi đặt, Shop giữ giỏ và yêu cầu kiểm tra lại phí. Khi đặt xong, BookHub lưu thông số kiện trên đơn để xem trước và tạo vận đơn. Việc sửa sản phẩm sau đó không thay đổi đơn đã đặt. Chi tiết vận đơn cho Quản lý và Admin biết cước GHN chênh bao nhiêu so với phí đã chốt cho khách. Giá khách trả và số tiền thu hộ giữ nguyên.

Nếu kiện thực tế lệch đáng kể, dừng trước khi tạo vận đơn và kiểm tra với quản lý. Bản này chưa hỗ trợ nhiều kiện hoặc đồng bộ các điều chỉnh cước sau khi GHN cân lại.

## Kiểm tra kỹ thuật

Chạy `python -m unittest tests.test_ghn tests.test_ghn_tracking tests.test_ghn_staging tests.test_setup_ghn_shop -v` ở gốc dự án. Trong thư mục web, chạy `npm run build`, `npm run test:e2e -- -g GHN` và `npm run test:shop:e2e -- -g GHN` sau khi cài Chromium cho Playwright. Workflow SQL Server chạy kịch bản [ghn_sql.py](../tests/ghn_sql.py) trên database tạm, dùng phản hồi HTTP giả lập của GHN. Không chạy bộ tích hợp SQL Server trên máy chủ có dữ liệu cần giữ.

## Tài liệu API GHN

- [Tỉnh/thành](https://developer.ghn.vn/en/docs/master-data/get-province-new) và [phường/xã hai cấp](https://developer.ghn.vn/en/docs/master-data/get-ward-new)
- [Tính phí](https://developer.ghn.vn/en/docs/order/calculate-fee) và [tạo đơn](https://developer.ghn.vn/en/docs/order/create)
- [Thông tin vận đơn](https://developer.ghn.vn/en/docs/order/info), [hủy đơn](https://developer.ghn.vn/en/docs/order/cancel) và [bảng trạng thái](https://developer.ghn.vn/en/docs/master-data/order-status)
- [In nhãn vận đơn](https://developer.ghn.dev/vi/docs/order/print)
- [Đăng ký webhook](https://developer.ghn.vn/en/docs/webhook/callback-order-status)
