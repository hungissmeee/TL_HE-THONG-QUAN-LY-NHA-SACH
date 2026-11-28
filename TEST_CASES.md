# Bộ kiểm thử chức năng – Hệ thống quản lý nhà sách

## 1. Mục đích và phạm vi

Tài liệu mô tả các test case kiểm thử chức năng của ứng dụng Hệ thống quản lý nhà sách trên nhánh \`refactor-app\`.

Chỉ kiểm thử chức năng nghiệp vụ mà người dùng có thể thực hiện: đăng nhập, quản lý dữ liệu, lập chứng từ, xử lý kho, đổi trả, quản lý ca, khuyến mãi và xem báo cáo. Không đưa kiểm thử giao diện thuần túy, hiệu năng, bảo mật tổng quát, kiểm thử import mã nguồn hoặc kiểm thử unit vào danh sách này.

Mỗi test case gồm mã định danh, chức năng, vai trò thực hiện, tiền điều kiện, các bước và kết quả mong đợi. Test case được đánh giá **Đạt** khi toàn bộ kết quả mong đợi xảy ra.

## 2. Quy ước kiểm thử

- **Admin**: tài khoản SQL Server \`admin\`, được tạo bởi \`database/script.sql\`.
- **Quản lý**: tài khoản thuộc database role \`rl_QuanLy\`.
- **Thu ngân**: tài khoản thuộc database role \`rl_ThuNgan\`.
- **Nhân viên kho**: tài khoản thuộc database role \`rl_NhanVienKho\`.
- **Kế toán**: tài khoản thuộc database role \`rl_KeToan\`.
- Trạng thái chứng từ: \`TRANGTHAI = 1\` là còn hiệu lực; \`TRANGTHAI = 0\` là đã hủy.
- Trạng thái xóa mềm: \`IS_DELETED = 1\` là ngừng sử dụng; bản ghi vẫn được giữ để bảo toàn lịch sử.
- Thời gian nghiệp vụ phải đối chiếu với giờ SQL Server, không lấy giờ trên máy trạm làm căn cứ.
- Các test case có thay đổi dữ liệu phải ghi nhận trạng thái trước và sau khi thực hiện, đặc biệt là \`SLTON\`, \`GIANHAP\`, trạng thái chứng từ, số tiền và các dòng chi tiết.
- Nên chạy trên cơ sở dữ liệu kiểm thử riêng. Không thực hiện các case tạo, sửa, hủy hoặc xóa trên dữ liệu nhà sách đang vận hành.

## 3. Dữ liệu kiểm thử tối thiểu

Chuẩn bị các dữ liệu sau bằng tài khoản Admin và các chức năng hiện có:

| Nhóm dữ liệu | Dữ liệu cần chuẩn bị |
|---|---|
| Tài khoản | Một tài khoản cho mỗi vai trò Quản lý, Thu ngân, Nhân viên kho và Kế toán; một tài khoản Admin. Chuẩn bị thêm một tài khoản nhân viên có thể vô hiệu hóa/xóa Login trong lúc kiểm thử. |
| Danh mục | Ít nhất hai tác giả, hai thể loại, hai nhà xuất bản và hai thương hiệu. Mỗi loại có một bản ghi đang hoạt động. |
| Sản phẩm | Một sách còn hàng; một sản phẩm khác còn hàng; một sản phẩm có tồn kho bằng 0; một sản phẩm đã có lịch sử chứng từ; một sản phẩm có mã vạch; một sản phẩm đã xóa mềm. |
| Nhà cung cấp | Một nhà cung cấp đang hoạt động và một nhà cung cấp đã ngừng hoạt động. |
| Phiếu nhập | Một phiếu nhập còn hiệu lực chưa có giao dịch kho phát sinh sau đó; một phiếu nhập có sản phẩm đã phát sinh bán/nhập/đổi trả sau thời điểm nhập; một phiếu nhập đã hủy. |
| Hóa đơn | Một hóa đơn còn hiệu lực trong ngày hiện tại; một hóa đơn có khuyến mãi; một hóa đơn đã phát sinh đổi trả; một hóa đơn đã hủy; một hóa đơn có nhiều dòng sản phẩm. |
| Đổi trả | Dữ liệu cho phép thử hàng nguyên vẹn, hàng hỏng, hoàn tiền, đổi sản phẩm cùng mã và sản phẩm đã xóa mềm. |
| Ca làm việc | Các ca sắp bắt đầu, đang diễn ra và đã kết thúc; một ca có hóa đơn; một ca đã chốt tiền cuối ca; một ca chưa có hóa đơn và chưa chốt tiền. |
| Khuyến mãi | Một chương trình đang có hiệu lực, một chương trình chưa bắt đầu, một chương trình đã hết hạn và một chương trình đã ngừng áp dụng. |

Khi kiểm thử số tiền, chuẩn bị một hóa đơn/phiếu nhập có số lượng và đơn giá đã biết để có thể tự đối chiếu phép tính. Khi kiểm thử điều kiện ngày, tạo dữ liệu ở các ngày khác nhau và sử dụng giờ SQL Server.

---

## 4. Đăng nhập, đăng xuất và đổi mật khẩu

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| AUTH-01 | Đăng nhập – bỏ trống thông tin | Tất cả | Đang ở màn hình đăng nhập. | Bỏ trống tên đăng nhập hoặc mật khẩu; thực hiện đăng nhập. | Hệ thống yêu cầu nhập đủ thông tin; không tạo phiên đăng nhập và không mở cửa sổ chính. |
| AUTH-02 | Đăng nhập – thông tin xác thực sai | Tất cả | Có kết nối tới SQL Server. | Nhập tài khoản không hợp lệ hoặc mật khẩu sai. | Đăng nhập thất bại; thông báo dễ hiểu; không mở chức năng nghiệp vụ và không hiển thị trực tiếp lỗi kỹ thuật thô từ SQL Server. |
| AUTH-03 | Đăng nhập bằng tài khoản nhân viên hợp lệ | Quản lý/Thu ngân/Nhân viên kho/Kế toán | Tài khoản SQL Login, Database User, database role và hồ sơ nhân viên đã được tạo đúng. | Đăng nhập bằng tài khoản và mật khẩu hợp lệ. | Đăng nhập thành công; hệ thống nhận diện đúng mã nhân viên và vai trò để áp dụng quyền tương ứng. |
| AUTH-04 | Đăng nhập bằng Admin | Admin | Login \`admin\` đã được tạo và có quyền truy cập database. | Đăng nhập bằng Admin. | Đăng nhập thành công; nhận diện là tài khoản quản trị hệ thống; được phép truy cập các phân hệ theo quyền Admin. |
| AUTH-05 | Đăng nhập bằng tài khoản bị vô hiệu hóa | Tài khoản đã bị vô hiệu hóa | Login nhân viên đã bị Admin vô hiệu hóa. | Thử đăng nhập bằng tài khoản đó. | SQL Server từ chối đăng nhập; hệ thống thông báo tài khoản đã bị vô hiệu hóa; không mở cửa sổ chính. |
| AUTH-06 | Đăng xuất | Tất cả | Đã đăng nhập thành công. | Chọn chức năng đăng xuất và xác nhận. | Phiên kết nối hiện tại được đóng; trạng thái tài khoản trong ứng dụng được xóa; quay về màn hình đăng nhập. |
| AUTH-07 | Đổi mật khẩu – mật khẩu cũ không đúng | Nhân viên/Admin | Đã đăng nhập. | Mở chức năng đổi mật khẩu; nhập mật khẩu cũ sai và mật khẩu mới hợp lệ. | SQL Server từ chối đổi mật khẩu; mật khẩu hiện tại không thay đổi. |
| AUTH-08 | Đổi mật khẩu – xác nhận không khớp | Nhân viên/Admin | Đã đăng nhập. | Nhập mật khẩu mới và xác nhận bằng hai chuỗi khác nhau. | Hệ thống thông báo mật khẩu xác nhận không khớp; không gửi yêu cầu đổi mật khẩu. |
| AUTH-09 | Đổi mật khẩu – mật khẩu mới trùng mật khẩu hiện tại | Nhân viên/Admin | Đã đăng nhập. | Nhập đúng mật khẩu hiện tại vào cả trường mật khẩu cũ và mật khẩu mới. | Hệ thống từ chối; yêu cầu mật khẩu mới phải khác mật khẩu hiện tại. |
| AUTH-10 | Đổi mật khẩu thành công | Nhân viên/Admin | Đã đăng nhập; biết mật khẩu hiện tại. | Nhập đúng mật khẩu cũ, mật khẩu mới hợp lệ và xác nhận trùng khớp; đăng xuất; đăng nhập lại. | Đổi mật khẩu thành công; mật khẩu mới đăng nhập được; mật khẩu cũ không còn đăng nhập được. |

## 5. Quản lý nhân viên và tài khoản

> Các thao tác quản lý tài khoản SQL Server chỉ dành cho Admin. Xóa tài khoản ở đây là xóa Login/User, không phải xóa hồ sơ nhân viên và lịch sử chứng từ.

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| NV-01 | Tra cứu danh sách nhân viên | Admin | Có nhiều hồ sơ nhân viên. | Mở danh sách; tìm theo mã nhân viên; tìm theo một phần họ tên; xóa từ khóa. | Danh sách trả về đúng nhân viên theo từ khóa; khi xóa từ khóa, danh sách được tải lại đầy đủ. |
| NV-02 | Tạo nhân viên và tài khoản | Admin | Đang đăng nhập bằng Admin; mã nhân viên kế tiếp chưa được sử dụng. | Nhập họ tên, vai trò, số điện thoại và mật khẩu hợp lệ; tạo nhân viên. | Hệ thống sinh mã nhân viên; tạo SQL Login, Database User, gán đúng database role và lưu hồ sơ nhân viên. |
| NV-03 | Tạo nhân viên – dữ liệu không hợp lệ | Admin | Đang ở chức năng tạo nhân viên. | Thử bỏ trống họ tên, không chọn vai trò, bỏ trống mật khẩu, xác nhận mật khẩu sai hoặc nhập số điện thoại không hợp lệ. | Từng dữ liệu không hợp lệ bị từ chối; không tạo tài khoản hoặc hồ sơ dở dang. |
| NV-04 | Tạo nhân viên – tài khoản đã tồn tại | Admin | Chuẩn bị SQL Login hoặc Database User trùng với mã dự kiến tạo. | Thực hiện tạo nhân viên với mã/tài khoản đã tồn tại. | Hệ thống từ chối tạo trùng; không ghi đè Login, User hoặc role hiện có. |
| NV-05 | Xem thông tin và quyền tài khoản nhân viên | Admin | Có nhân viên đã được cấp Login và database role. | Mở chi tiết nhân viên; xem trạng thái tài khoản và quyền được gán. | Hiển thị đúng hồ sơ, vai trò, trạng thái Login và role SQL hiện tại. |
| NV-06 | Thay đổi vai trò nhân viên | Admin | Nhân viên mục tiêu đã có SQL Login và Database User. | Chuyển nhân viên từ một vai trò sang vai trò khác; đăng nhập lại bằng tài khoản nhân viên đó. | Role cũ được gỡ, role mới được gán; trường vai trò trong hồ sơ nhân viên đồng bộ; quyền sử dụng chức năng thay đổi theo vai trò mới. |
| NV-07 | Vô hiệu hóa và kích hoạt lại tài khoản | Admin | Nhân viên có Login đang hoạt động. | Vô hiệu hóa Login; thử đăng nhập; sau đó kích hoạt lại và đăng nhập lần nữa. | Khi bị vô hiệu hóa, đăng nhập bị từ chối; khi kích hoạt lại, tài khoản đăng nhập được; hồ sơ nhân viên và chứng từ lịch sử không bị xóa. |
| NV-08 | Xóa tài khoản SQL của nhân viên | Admin | Nhân viên có Login và Database User. | Thực hiện xóa tài khoản SQL của nhân viên; kiểm tra lại danh sách nhân viên và các chứng từ cũ. | Login và Database User bị xóa; hồ sơ nhân viên và lịch sử chứng từ vẫn được giữ. |
| NV-09 | Bảo vệ tài khoản Admin | Admin | Đang đăng nhập bằng Admin; hồ sơ Admin tồn tại. | Thử đổi vai trò, vô hiệu hóa hoặc xóa tài khoản Admin. | Hệ thống từ chối; tài khoản Admin vẫn hoạt động và không bị thay đổi vai trò. |

## 6. Quản lý sản phẩm

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| SP-01 | Tra cứu và xem chi tiết sản phẩm | Tất cả vai trò có quyền xem sản phẩm | Có sách và sản phẩm khác trong danh mục. | Tìm theo mã, tên, mã vạch, ISBN, tác giả, thể loại, nhà xuất bản hoặc thương hiệu; mở chi tiết một sản phẩm. | Kết quả khớp thông tin tìm kiếm; chi tiết hiển thị đúng loại sản phẩm và các thông tin liên quan. |
| SP-02 | Thêm sản phẩm loại Sách | Admin/Quản lý/Nhân viên kho | Có nhà xuất bản đang hoạt động; có thể chuẩn bị tác giả và thể loại. | Chọn loại Sách; nhập tên, đơn vị tính, giá bán, VAT, ISBN và năm xuất bản; chọn nhà xuất bản; chọn tác giả/thể loại; lưu. | Sản phẩm được cấp mã mới; lưu đúng thông tin chung, thông tin Sách và các liên kết tác giả/thể loại; tồn kho và giá nhập khởi tạo bằng 0. |
| SP-03 | Thêm sản phẩm loại Sản phẩm khác | Admin/Quản lý/Nhân viên kho | Có thương hiệu đang hoạt động. | Chọn loại Sản phẩm khác; nhập tên, đơn vị tính, giá bán, VAT và ngày sản xuất; chọn thương hiệu; lưu. | Sản phẩm được cấp mã mới; lưu đúng thông tin chung và thông tin sản phẩm khác; tồn kho và giá nhập khởi tạo bằng 0. |
| SP-04 | Thêm sản phẩm – dữ liệu bắt buộc không hợp lệ | Admin/Quản lý/Nhân viên kho | Đang mở biểu mẫu thêm sản phẩm. | Bỏ trống tên, đơn vị tính hoặc giá bán; nhập giá âm; nhập VAT ngoài khoảng 0–100; thiếu nhà xuất bản đối với Sách hoặc thiếu thương hiệu đối với Sản phẩm khác. | Hệ thống từ chối lưu và nêu trường dữ liệu không hợp lệ; không tạo bản ghi sản phẩm. |
| SP-05 | Thêm sản phẩm – mã vạch bị trùng | Admin/Quản lý/Nhân viên kho | Đã có sản phẩm sử dụng một mã vạch. | Tạo sản phẩm mới và nhập lại mã vạch đang được sản phẩm khác sử dụng. | Hệ thống từ chối mã vạch trùng; không tạo sản phẩm mới. |
| SP-06 | Chỉnh sửa thông tin sản phẩm | Admin/Quản lý/Nhân viên kho | Sản phẩm đang hoạt động; tài khoản có quyền sửa các trường được phép. | Mở sản phẩm; thay đổi tên, đơn vị tính, mã vạch, VAT và thông tin riêng theo loại; lưu. | Các trường được phép cập nhật chính xác; mã sản phẩm và loại sản phẩm được giữ nguyên; liên kết tác giả/thể loại được cập nhật theo lựa chọn mới. |
| SP-07 | Chỉnh sửa sản phẩm – không cho đổi loại | Admin/Quản lý/Nhân viên kho | Có một sách và một sản phẩm khác đã tạo. | Mở chỉnh sửa từng sản phẩm; thử thay đổi loại sản phẩm. | Không thể đổi loại sản phẩm đã tạo; dữ liệu subtype và liên kết hiện tại không bị chuyển đổi hoặc mất. |
| SP-08 | Phân quyền sửa giá bán | Quản lý/Nhân viên kho | Có sản phẩm đang hoạt động. | Đăng nhập bằng Quản lý và sửa giá bán; đăng nhập bằng Nhân viên kho và thử sửa giá bán. | Quản lý được phép sửa giá bán; Nhân viên kho không được thay đổi giá bán. Các trường thông tin được cấp quyền cho Nhân viên kho vẫn sửa được. |
| SP-09 | Bảo vệ số lượng tồn và giá nhập khi sửa sản phẩm | Admin/Quản lý/Nhân viên kho | Có sản phẩm đang có tồn kho và giá nhập khác 0. | Mở chỉnh sửa thông tin sản phẩm; lưu thay đổi tên, đơn vị hoặc thông tin khác. | Biểu mẫu không cho thay đổi trực tiếp số lượng tồn và giá nhập; thao tác sửa thông tin không làm thay đổi \`SLTON\` hoặc \`GIANHAP\`. |
| SP-10 | Xóa mềm sản phẩm | Admin/Quản lý | Có một sản phẩm tồn kho bằng 0 và một sản phẩm còn tồn. | Thử xóa mềm sản phẩm còn tồn; sau đó xóa mềm sản phẩm hết tồn. | Sản phẩm còn tồn bị từ chối xóa; sản phẩm hết tồn được đánh dấu ngừng sử dụng; lịch sử chứng từ cũ vẫn còn. |
| SP-11 | Không bán sản phẩm hết hàng hoặc đã ngừng sử dụng | Thu ngân/Quản lý/Admin | Có sản phẩm tồn kho bằng 0 và sản phẩm đã xóa mềm. | Tìm và thử thêm từng sản phẩm vào hóa đơn. | Sản phẩm hết hàng hoặc đã xóa mềm không được đưa vào giao dịch bán hàng; tồn kho không thay đổi. |

## 7. Quản lý danh mục

Phân hệ dùng chung cho bốn loại danh mục: Tác giả, Thể loại, Nhà xuất bản và Thương hiệu.

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| DM-01 | Thêm danh mục | Admin/Quản lý/Nhân viên kho | Có quyền thêm danh mục tương ứng. | Lần lượt thêm Tác giả, Thể loại, Nhà xuất bản và Thương hiệu bằng dữ liệu hợp lệ. | Mỗi bản ghi được cấp mã đúng tiền tố TG, TL, NXB hoặc TH; thông tin được lưu đúng bảng danh mục tương ứng. |
| DM-02 | Thêm danh mục – thiếu dữ liệu bắt buộc | Admin/Quản lý/Nhân viên kho | Đang mở biểu mẫu thêm danh mục. | Bỏ trống tên tác giả, tên thể loại, tên nhà xuất bản hoặc tên thương hiệu; thử lưu. | Hệ thống từ chối lưu khi thiếu trường bắt buộc; không tạo bản ghi. |
| DM-03 | Chỉnh sửa danh mục | Admin/Quản lý/Nhân viên kho | Có danh mục đang hoạt động. | Chỉnh sửa tên và các trường được phép như địa chỉ nhà xuất bản hoặc xuất xứ thương hiệu; lưu. | Thông tin mới được lưu; mã danh mục không đổi; dữ liệu sản phẩm đang tham chiếu vẫn liên kết đúng. |
| DM-04 | Tìm kiếm danh mục | Admin/Quản lý/Nhân viên kho | Danh mục có nhiều bản ghi. | Tìm kiếm theo mã, tên hoặc thông tin liên quan; xóa từ khóa. | Danh sách hiển thị đúng bản ghi phù hợp; xóa từ khóa thì tải lại danh sách mặc định. |
| DM-05 | Xóa mềm danh mục | Admin/Quản lý | Có danh mục đang được ít nhất một sản phẩm tham chiếu. | Xóa mềm danh mục đó; mở lại chi tiết sản phẩm đang sử dụng danh mục. | Danh mục bị ẩn khỏi danh sách chọn mặc định nhưng bản ghi và khóa liên kết không bị xóa; sản phẩm lịch sử vẫn giữ được thông tin tham chiếu. |
| DM-06 | Phân quyền xóa danh mục | Nhân viên kho | Có danh mục đang hoạt động. | Đăng nhập bằng Nhân viên kho và thử xóa mềm danh mục. | Nhân viên kho không được xóa mềm danh mục; dữ liệu không thay đổi. |
| DM-07 | Sinh mã danh mục sau khi xóa mềm | Admin/Quản lý/Nhân viên kho | Có danh mục đã xóa mềm với hậu tố mã lớn nhất. | Thêm một bản ghi mới cùng loại danh mục. | Mã mới tiếp tục tăng theo mã lớn nhất đã từng cấp; không tái sử dụng mã đã xóa mềm. |

## 8. Quản lý nhà cung cấp

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| NCC-01 | Thêm nhà cung cấp | Admin/Quản lý | Có quyền quản lý nhà cung cấp. | Nhập tên, số điện thoại, địa chỉ và mã số thuế hợp lệ; lưu. | Nhà cung cấp được cấp mã mới; thông tin được lưu; trạng thái mặc định là đang hoạt động. |
| NCC-02 | Thêm nhà cung cấp – thiếu tên | Admin/Quản lý | Đang mở biểu mẫu nhà cung cấp. | Bỏ trống tên nhà cung cấp và lưu. | Hệ thống từ chối lưu; không tạo bản ghi. |
| NCC-03 | Tra cứu nhà cung cấp | Admin/Quản lý/Nhân viên kho/Kế toán | Có nhà cung cấp đang hoạt động và ngừng hoạt động. | Tìm theo mã, tên, số điện thoại, địa chỉ hoặc mã số thuế; bật chế độ hiển thị nhà cung cấp ngừng hoạt động. | Kết quả phù hợp với từ khóa và trạng thái lọc; nhà cung cấp ngừng hoạt động không xuất hiện trong danh sách chọn nhập hàng. |
| NCC-04 | Chỉnh sửa nhà cung cấp | Admin/Quản lý | Nhà cung cấp đang hoạt động. | Mở chỉnh sửa; thay đổi tên, số điện thoại, địa chỉ và mã số thuế; lưu. | Thông tin được cập nhật; mã nhà cung cấp và liên kết trên các phiếu nhập cũ không đổi. |
| NCC-05 | Ngừng hoạt động nhà cung cấp | Admin/Quản lý | Nhà cung cấp đang hoạt động và có lịch sử phiếu nhập. | Chọn ngừng hoạt động nhà cung cấp. | Nhà cung cấp được xóa mềm; không xóa vật lý hồ sơ và không làm mất liên kết chứng từ cũ. |
| NCC-06 | Kích hoạt lại nhà cung cấp | Admin/Quản lý | Nhà cung cấp đang ở trạng thái ngừng hoạt động. | Chọn khôi phục/kích hoạt lại nhà cung cấp. | Trạng thái trở lại đang hoạt động; nhà cung cấp xuất hiện lại trong danh sách chọn khi lập phiếu nhập. |
| NCC-07 | Phân quyền quản lý nhà cung cấp | Nhân viên kho/Kế toán/Thu ngân | Có nhà cung cấp đang hoạt động. | Đăng nhập lần lượt bằng Nhân viên kho, Kế toán và Thu ngân; thử thêm, sửa hoặc thay đổi trạng thái nhà cung cấp. | Nhân viên kho và Kế toán chỉ được tra cứu; Thu ngân không có quyền quản lý nhà cung cấp; chỉ Admin/Quản lý được thêm, sửa và thay đổi trạng thái. |

## 9. Quản lý phiếu nhập

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| PN-01 | Tra cứu phiếu nhập | Admin/Quản lý/Nhân viên kho/Kế toán | Có phiếu nhập ở nhiều ngày và nhiều trạng thái. | Lọc theo khoảng ngày; tìm theo mã phiếu, số hóa đơn nhà cung cấp, nhà cung cấp hoặc nhân viên. | Danh sách trả về đúng các phiếu phù hợp với điều kiện lọc; không thay đổi dữ liệu chứng từ. |
| PN-02 | Xem chi tiết phiếu nhập | Admin/Quản lý/Nhân viên kho/Kế toán | Có phiếu nhập còn hiệu lực và phiếu nhập đã hủy. | Mở chi tiết từng phiếu. | Hiển thị đúng thông tin chung, nhà cung cấp, người lập, sản phẩm, số lượng, đơn giá, VAT, thành tiền và trạng thái. |
| PN-03 | Lập phiếu nhập hợp lệ | Admin/Quản lý/Nhân viên kho | Có nhà cung cấp đang hoạt động và sản phẩm có thể nhập. | Chọn nhà cung cấp, loại phiếu nhập; thêm nhiều sản phẩm với số lượng, đơn giá và VAT hợp lệ; lưu. | Sinh mã phiếu nhập; lưu đầu phiếu và chi tiết; tăng tồn kho từng sản phẩm đúng số lượng; tính lại giá nhập bình quân theo số lượng và đơn giá nhập. |
| PN-04 | Lập phiếu nhập – dữ liệu thiếu hoặc không hợp lệ | Admin/Quản lý/Nhân viên kho | Đang mở biểu mẫu lập phiếu nhập. | Thử không chọn nhà cung cấp, không chọn loại phiếu, không có sản phẩm, số lượng bằng 0/âm, đơn giá bằng 0/âm hoặc VAT ngoài khoảng 0–100. | Hệ thống từ chối lưu; không tạo phiếu; tồn kho và giá nhập không thay đổi. |
| PN-05 | Lập phiếu nhập – nhà cung cấp không còn hoạt động | Admin/Quản lý/Nhân viên kho | Có nhà cung cấp đã ngừng hoạt động. | Thử chọn nhà cung cấp ngừng hoạt động để lập phiếu. | Nhà cung cấp không được chấp nhận; không tạo phiếu và không thay đổi tồn kho. |
| PN-06 | Kiểm tra trùng số hóa đơn nhà cung cấp | Admin/Quản lý/Nhân viên kho | Đã có phiếu nhập còn hiệu lực ghi nhận số hóa đơn của một nhà cung cấp. | Lập phiếu mới với cùng nhà cung cấp và cùng số hóa đơn nhà cung cấp. | Hệ thống từ chối trùng chứng từ; không tạo phiếu mới và không tăng tồn kho. |
| PN-07 | Kiểm tra sản phẩm trùng dòng trong phiếu nhập | Admin/Quản lý/Nhân viên kho | Đang lập phiếu nhập. | Thử đưa cùng mã sản phẩm thành nhiều dòng riêng biệt trong dữ liệu gửi lưu. | Hệ thống từ chối danh sách sản phẩm trùng; không ghi phiếu và không cập nhật tồn kho. |
| PN-08 | Chỉnh sửa thông tin chung phiếu nhập | Admin/Quản lý/Nhân viên kho | Phiếu nhập còn hiệu lực; nhà cung cấp thay thế đang hoạt động. | Mở chỉnh sửa thông tin chung; đổi nhà cung cấp hoặc số hóa đơn nhà cung cấp; lưu. | Chỉ thông tin nhà cung cấp và số hóa đơn nhà cung cấp được cập nhật; mã phiếu, ngày nhập và người lập được giữ nguyên. |
| PN-09 | Chỉnh sửa thông tin chung – nhà cung cấp không hợp lệ hoặc chứng từ trùng | Admin/Quản lý/Nhân viên kho | Có phiếu nhập còn hiệu lực; có nhà cung cấp ngừng hoạt động hoặc số hóa đơn đã được ghi nhận cho nhà cung cấp được chọn. | Thử chọn nhà cung cấp ngừng hoạt động; sau đó thử nhập số hóa đơn bị trùng. | Từng thao tác bị từ chối; thông tin chung phiếu nhập giữ nguyên. |
| PN-10 | Chỉnh sửa chi tiết phiếu nhập | Admin/Quản lý/Nhân viên kho | Phiếu nhập còn hiệu lực; các sản phẩm trong phiếu chưa có giao dịch kho phát sinh sau phiếu. | Thêm một sản phẩm; sửa số lượng/đơn giá/VAT; bỏ một dòng; lưu. | Chi tiết được cập nhật; tồn kho và giá nhập bình quân được điều chỉnh tương ứng với chênh lệch nhập; tổng trị giá phiếu nhập được tính lại. |
| PN-11 | Không cho chỉnh sửa chi tiết khi đã có giao dịch kho tiếp theo | Admin/Quản lý/Nhân viên kho | Ít nhất một sản phẩm trên phiếu nhập đã được bán, nhập thêm hoặc có giao dịch đổi trả phát sinh sau thời điểm phiếu nhập. | Mở chỉnh sửa chi tiết phiếu nhập và thử thay đổi danh sách sản phẩm. | Hệ thống từ chối chỉnh sửa chi tiết do đã có phát sinh kho tiếp theo; toàn bộ chi tiết, tồn kho và giá nhập giữ nguyên. |
| PN-12 | Không cho chỉnh sửa phiếu nhập đã hủy | Admin/Quản lý/Nhân viên kho | Có phiếu nhập đã hủy. | Thử sửa thông tin chung và chi tiết của phiếu đã hủy. | Hệ thống từ chối; dữ liệu phiếu nhập đã hủy không thay đổi. |
| PN-13 | Hủy phiếu nhập hợp lệ | Admin/Quản lý | Phiếu nhập còn hiệu lực; chưa có giao dịch kho phát sinh sau phiếu đối với các sản phẩm trên phiếu; tồn kho đủ để hoàn tác. | Hủy phiếu nhập. | Phiếu chuyển sang trạng thái đã hủy; số lượng nhập được trừ khỏi tồn kho; giá nhập bình quân được tính lại bằng cách đảo giá trị lần nhập; các thay đổi được thực hiện đồng bộ. |
| PN-14 | Không cho hủy phiếu nhập khi đã có giao dịch kho tiếp theo | Admin/Quản lý | Sản phẩm thuộc phiếu nhập đã có lần nhập khác, bán hàng hoặc giao dịch đổi trả phát sinh sau phiếu. | Thử hủy phiếu nhập. | Hệ thống từ chối hủy do có phát sinh kho tiếp theo; trạng thái phiếu, tồn kho và giá nhập không thay đổi. |
| PN-15 | Phân quyền hủy phiếu nhập và ngăn hủy lặp | Nhân viên kho/Thu ngân/Kế toán/Admin/Quản lý | Có phiếu nhập còn hiệu lực. | Thử hủy bằng Nhân viên kho, Thu ngân, Kế toán; sau đó dùng Quản lý/Admin hủy thành công và thử hủy lại. | Chỉ Quản lý/Admin được hủy; vai trò khác bị từ chối; phiếu đã hủy không thể hủy lần hai và không hoàn tác tồn kho thêm lần nữa. |
| PN-16 | In phiếu nhập | Admin/Quản lý/Nhân viên kho/Kế toán | Có phiếu nhập đã lập. | Mở chi tiết phiếu và chọn in. | Nội dung in thể hiện đúng thông tin phiếu, nhà cung cấp, sản phẩm, số lượng, đơn giá, VAT, tổng trị giá và người lập. |

## 10. Quản lý hóa đơn

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| HD-01 | Tra cứu hóa đơn | Admin/Quản lý/Thu ngân/Kế toán | Có hóa đơn ở nhiều ngày, nhiều nhân viên và trạng thái. | Lọc theo khoảng ngày; tìm theo mã hóa đơn, nhân viên, ca, chương trình khuyến mãi hoặc sản phẩm. | Danh sách trả về đúng hóa đơn theo điều kiện lọc; không thay đổi dữ liệu. |
| HD-02 | Xem chi tiết hóa đơn | Admin/Quản lý/Thu ngân/Kế toán | Có hóa đơn gồm nhiều sản phẩm và có/không có khuyến mãi. | Mở chi tiết từng hóa đơn. | Hiển thị đúng mã hóa đơn, nhân viên, ca, sản phẩm, số lượng, đơn giá, VAT, khuyến mãi, tiền khách đưa và tổng thanh toán. |
| HD-03 | Lập hóa đơn trong ca hợp lệ | Thu ngân/Quản lý | Nhân viên đã đăng ký ca đang diễn ra; có sản phẩm còn tồn. | Tạo hóa đơn; thêm một hoặc nhiều sản phẩm; nhập số lượng và tiền khách đưa đủ; lưu. | Hóa đơn được tạo; lưu đúng chi tiết; tồn kho giảm đúng số lượng bán; giá vốn tại thời điểm bán được lưu ở chi tiết hóa đơn. |
| HD-04 | Lập hóa đơn khi chưa có ca hợp lệ | Thu ngân/Quản lý | Nhân viên chưa đăng ký ca hiện tại, đăng ký ca đã kết thúc hoặc ca đã chốt tiền. | Thử lập hóa đơn. | Hệ thống từ chối; không tạo hóa đơn và không trừ tồn kho. |
| HD-05 | Lập hóa đơn – giỏ hàng hoặc số lượng không hợp lệ | Thu ngân/Quản lý | Đang mở chức năng lập hóa đơn. | Thử lưu giỏ hàng rỗng, số lượng bằng 0/âm, số lượng vượt tồn kho hoặc sản phẩm đã ngừng sử dụng. | Hệ thống từ chối; không tạo hóa đơn và tồn kho không thay đổi. |
| HD-06 | Lập hóa đơn – tiền khách đưa không đủ | Thu ngân/Quản lý | Có sản phẩm còn tồn và hóa đơn có tổng thanh toán lớn hơn 0. | Nhập tiền khách đưa nhỏ hơn tổng tiền cần thanh toán; lưu. | Hệ thống từ chối thanh toán; không tạo hóa đơn và không trừ tồn kho. |
| HD-07 | Tính tiền hóa đơn có VAT và khuyến mãi | Thu ngân/Quản lý | Có chương trình khuyến mãi đang hiệu lực; sản phẩm có giá bán và VAT đã cấu hình. | Lập hóa đơn có nhiều sản phẩm; áp dụng khuyến mãi; nhập tiền khách đưa lớn hơn tổng thanh toán. | Tiền hàng, tiền giảm giá, tổng thanh toán và tiền thừa được tính đúng; VAT được lưu theo dòng hàng và không bị cộng thêm lần thứ hai vào giá bán đã cấu hình. |
| HD-08 | Không áp dụng khuyến mãi hết hạn/chưa bắt đầu/đã ngừng sử dụng | Thu ngân/Quản lý | Có các chương trình khuyến mãi ở trạng thái hoặc thời hạn không hợp lệ. | Thử chọn từng chương trình khi lập hóa đơn. | Chỉ chương trình đang hoạt động và còn trong thời hạn được áp dụng; chương trình không hợp lệ không làm thay đổi tổng thanh toán. |
| HD-09 | Kiểm tra giá và khuyến mãi tại thời điểm lưu | Thu ngân/Quản lý | Đang lập hóa đơn; sau khi tải sản phẩm hoặc khuyến mãi, dữ liệu giá/khuyến mãi nguồn được thay đổi ở một phiên khác. | Tiếp tục lưu hóa đơn bằng giá hoặc tỷ lệ giảm cũ. | Hệ thống kiểm tra lại dữ liệu nguồn và từ chối lưu khi giá hoặc khuyến mãi không còn khớp; không trừ tồn kho. |
| HD-10 | Lập hóa đơn bằng Admin không cần đăng ký ca | Admin | Đang đăng nhập bằng tài khoản Admin; có sản phẩm còn tồn. | Lập hóa đơn mà không đăng ký ca; thanh toán đủ. | Admin được phép lập hóa đơn không cần ca làm việc; thông tin nhân viên được gắn theo hồ sơ Admin hiện có và mã ca để trống nếu không có ca. |
| HD-11 | Hủy hóa đơn hợp lệ | Admin/Quản lý | Hóa đơn còn hiệu lực và chưa phát sinh phiếu đổi trả. | Hủy hóa đơn. | Hóa đơn chuyển sang trạng thái đã hủy; toàn bộ số lượng sản phẩm trong hóa đơn được hoàn lại kho đúng một lần. |
| HD-12 | Không cho hủy hóa đơn đã phát sinh đổi trả hoặc đã hủy | Admin/Quản lý | Có hóa đơn đã phát sinh phiếu đổi trả và một hóa đơn đã hủy. | Thử hủy từng hóa đơn. | Hệ thống từ chối; không hoàn kho lặp hoặc làm sai lịch sử đổi trả. |
| HD-13 | Phân quyền hủy hóa đơn | Thu ngân/Kế toán/Nhân viên kho/Admin/Quản lý | Có hóa đơn còn hiệu lực. | Thử hủy bằng Thu ngân, Kế toán và Nhân viên kho; sau đó thử bằng Quản lý/Admin. | Chỉ Quản lý/Admin được hủy hóa đơn; các vai trò còn lại không thay đổi được trạng thái hóa đơn. |

## 11. Quản lý đổi trả

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| DT-01 | Tra cứu danh sách phiếu đổi trả | Admin/Quản lý/Kế toán | Có nhiều phiếu đổi trả khác ngày, lý do và nhân viên xử lý. | Lọc theo khoảng ngày; tìm theo mã phiếu, hóa đơn gốc, lý do hoặc nhân viên. | Danh sách hiển thị đúng các phiếu phù hợp; dữ liệu không bị thay đổi. |
| DT-02 | Xem danh sách hóa đơn đủ điều kiện đổi trả | Admin/Quản lý | Có hóa đơn còn hiệu lực lập trong ngày, hóa đơn đã hủy và hóa đơn của ngày trước. | Mở chức năng lập đổi trả; tìm hóa đơn theo mã. | Chỉ hóa đơn còn hiệu lực và lập trong cùng ngày hiện tại được đưa vào danh sách đủ điều kiện. |
| DT-03 | Xem sản phẩm và số lượng còn được đổi trả | Admin/Quản lý | Có hóa đơn nhiều sản phẩm và một phần sản phẩm đã được xử lý đổi trả trước đó. | Chọn hóa đơn; kiểm tra danh sách sản phẩm và số lượng còn được xử lý. | Hiển thị đúng sản phẩm thuộc hóa đơn; số lượng còn lại bằng số lượng đã mua trừ số lượng đã được xử lý trước đó. |
| DT-04 | Hoàn tiền hàng còn nguyên vẹn | Admin/Quản lý | Hóa đơn còn hiệu lực trong ngày; sản phẩm còn số lượng được xử lý. | Chọn sản phẩm; nhập số lượng; chọn tình trạng còn nguyên vẹn và hình thức hoàn tiền; nhập lý do; lưu. | Phiếu đổi trả được tạo; tiền hoàn được tính theo chênh lệch tổng hóa đơn sau khi áp dụng lại tỷ lệ khuyến mãi; số lượng hàng nguyên vẹn được cộng lại kho. |
| DT-05 | Hoàn tiền hàng đã hỏng | Admin/Quản lý | Hóa đơn đủ điều kiện; sản phẩm được chọn đã hỏng. | Chọn số lượng; chọn tình trạng đã hỏng và hình thức hoàn tiền; lưu. | Tiền hoàn được tính đúng theo quy tắc hóa đơn sau khuyến mãi; hàng hỏng không được cộng vào tồn kho bán được. |
| DT-06 | Đổi sản phẩm cùng mã khi hàng trả bị hỏng | Admin/Quản lý | Hóa đơn đủ điều kiện; sản phẩm cùng mã còn đủ tồn kho để xuất đổi. | Chọn sản phẩm đã hỏng; chọn hình thức đổi sản phẩm cùng mã; lưu. | Phiếu đổi trả được tạo; không phát sinh tiền hoàn cho dòng đổi; tồn kho giảm theo số lượng sản phẩm mới xuất để đổi. |
| DT-07 | Không cho đổi hàng nguyên vẹn hoặc đổi khi thiếu tồn | Admin/Quản lý | Có hóa đơn đủ điều kiện; chuẩn bị một sản phẩm nguyên vẹn và một sản phẩm không đủ tồn để đổi. | Thử chọn đổi sản phẩm cùng mã cho hàng nguyên vẹn; thử đổi sản phẩm khi tồn kho không đủ. | Cả hai trường hợp bị từ chối; không tạo phiếu và không thay đổi tồn kho. |
| DT-08 | Kiểm tra giới hạn số lượng và sản phẩm thuộc hóa đơn | Admin/Quản lý | Có hóa đơn đủ điều kiện với sản phẩm đã mua. | Thử trả sản phẩm không thuộc hóa đơn; trả số lượng lớn hơn số lượng còn được xử lý; chọn trùng cùng mã sản phẩm trong nhiều dòng. | Hệ thống từ chối dữ liệu không hợp lệ; không tạo phiếu và không cập nhật tồn kho. |
| DT-09 | Kiểm tra lý do và điều kiện hóa đơn | Admin/Quản lý | Có hóa đơn đã hủy, hóa đơn lập ngày trước và hóa đơn còn hiệu lực trong ngày. | Thử tạo đổi trả không có lý do, lý do vượt giới hạn, từ hóa đơn đã hủy và từ hóa đơn khác ngày. | Các trường hợp không hợp lệ bị từ chối; không tạo phiếu đổi trả. |
| DT-10 | Khôi phục sản phẩm đã xóa mềm khi hoàn hàng nguyên vẹn | Admin/Quản lý | Hóa đơn gốc có sản phẩm sau đó đã bị xóa mềm; hàng trả còn nguyên vẹn và chọn hoàn tiền. | Lập phiếu; kiểm tra danh sách sản phẩm cần khôi phục; từ chối xác nhận ở lần đầu; thực hiện lại và xác nhận khôi phục. | Khi từ chối xác nhận, không tạo phiếu và không đổi dữ liệu. Khi xác nhận, sản phẩm được kích hoạt lại và cộng tồn kho trong cùng giao dịch với phiếu đổi trả. |
| DT-11 | Xem chi tiết phiếu đổi trả | Admin/Quản lý/Kế toán | Có phiếu đổi trả đã lập. | Mở chi tiết phiếu. | Hiển thị đúng hóa đơn gốc, lý do, nhân viên xử lý, sản phẩm, số lượng, tình trạng hàng, hình thức xử lý và tổng tiền hoàn. |
| DT-12 | Xóa phiếu đổi trả và đảo biến động kho | Admin | Có phiếu đổi trả đã lập; tồn kho hiện tại đủ để đảo các biến động kho do phiếu tạo ra. | Xóa phiếu đổi trả. | Phiếu và chi tiết được xóa theo quyền Admin; biến động kho do phiếu tạo ra được đảo ngược đúng; các cập nhật được thực hiện trong cùng transaction. |
| DT-13 | Không cho nhân viên xóa phiếu đổi trả | Quản lý/Kế toán/Thu ngân/Nhân viên kho | Có phiếu đổi trả đã lập. | Thử xóa phiếu đổi trả bằng từng vai trò không phải Admin. | Hệ thống từ chối; phiếu, chi tiết và tồn kho không thay đổi. |
| DT-14 | Không xóa phiếu đổi trả khi không thể đảo kho | Admin | Có phiếu đổi trả làm tăng tồn kho hàng nguyên vẹn; sau đó lượng hàng này đã được bán khiến tồn kho không đủ để đảo. | Thử xóa phiếu đổi trả. | Hệ thống từ chối xóa; transaction rollback; phiếu và toàn bộ số liệu tồn kho được giữ nguyên. |

## 12. Quản lý ca làm việc

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| CA-01 | Tạo ca làm việc | Admin/Quản lý | Có quyền quản lý ca; ngày tạo ca hợp lệ. | Tạo lần lượt ca 1, ca 2 hoặc ca 3 cho một ngày. | Ca được tạo với giờ cố định: ca 1 từ 07:00 đến 12:00, ca 2 từ 12:00 đến 17:00, ca 3 từ 17:00 đến 22:00; tiền đầu ca được lưu đúng. |
| CA-02 | Tạo ca – dữ liệu không hợp lệ hoặc trùng ca | Admin/Quản lý | Đã có một ca trong ngày kiểm thử. | Thử số ca ngoài 1–3, ngày không hợp lệ, tiền đầu ca âm/không phải số hoặc tạo trùng số ca trong cùng ngày. | Hệ thống từ chối từng dữ liệu không hợp lệ; không tạo ca trùng. |
| CA-03 | Xem ca đang diễn ra | Tất cả nhân viên | SQL Server đang ở trong khoảng thời gian của ít nhất một ca đã tạo. | Mở chức năng Ca làm việc. | Nhân viên nhìn thấy các ca đang diễn ra; trạng thái và thông tin đăng ký được đối chiếu theo giờ SQL Server. |
| CA-04 | Đăng ký ca đang diễn ra | Quản lý/Thu ngân/Nhân viên kho/Kế toán | Tài khoản SQL Login khớp mã nhân viên; ca đang diễn ra; nhân viên chưa đăng ký ca đó và không có ca khác bị trùng thời gian. | Chọn ca đang diễn ra và xác nhận đăng ký. | Bản ghi đăng ký được tạo; trạng thái chuyển thành đã đăng ký; nhân viên có thể dùng ca hợp lệ để lập hóa đơn nếu thuộc vai trò được bán hàng. |
| CA-05 | Không đăng ký ca trùng hoặc ngoài thời gian | Quản lý/Thu ngân/Nhân viên kho/Kế toán | Có ca đã kết thúc, ca chưa bắt đầu, ca đã đăng ký và một ca khác chồng lấn thời gian. | Thử đăng ký từng ca; thử đăng ký bằng tài khoản SQL không khớp mã nhân viên. | Hệ thống từ chối ca không trong thời gian hiện tại, đăng ký trùng, ca chồng lấn hoặc tài khoản không khớp; không tạo bản ghi đăng ký. |
| CA-06 | Xem lịch sử ca | Admin/Quản lý | Có ca ở nhiều ngày và trạng thái khác nhau. | Chọn các bộ lọc hôm nay, hôm qua, 7 ngày, 30 ngày, tuần/tháng/năm và tùy chỉnh khoảng ngày; tìm theo từ khóa. | Lịch sử trả về đúng ca theo bộ lọc; khoảng tùy chỉnh không chấp nhận ngày bắt đầu lớn hơn ngày kết thúc. |
| CA-07 | Xem danh sách nhân viên của ca | Admin/Quản lý | Có ca với nhiều nhân viên đăng ký. | Mở chi tiết ca và xem danh sách nhân viên. | Danh sách và số lượt đăng ký khớp dữ liệu bảng đăng ký ca; mỗi nhân viên không bị đếm trùng trong cùng lượt đăng ký. |
| CA-08 | Ghi tiền cuối ca bằng Kế toán | Kế toán | Ca đã kết thúc và chưa có tiền cuối ca. | Mở ca đã kết thúc; nhập số tiền cuối ca hợp lệ; xác nhận ghi. | Tiền cuối ca được lưu chính xác; trạng thái ca chuyển sang đã chốt tiền. |
| CA-09 | Kiểm tra quyền và điều kiện ghi tiền cuối ca | Thu ngân/Nhân viên kho/Quản lý/Kế toán/Admin | Có ca đang diễn ra, ca đã kết thúc chưa chốt và ca đã chốt. | Thử ghi tiền bằng Thu ngân, Nhân viên kho, Quản lý; thử ghi trước khi ca kết thúc, nhập số âm/không hợp lệ và ghi lần thứ hai; thử ghi bằng Kế toán/Admin sau khi ca kết thúc. | Chỉ Kế toán/Admin được ghi; chỉ ghi sau khi ca kết thúc; tiền phải là số không âm và mỗi ca chỉ ghi một lần. |
| CA-10 | Xóa ca chưa bắt đầu | Admin/Quản lý | Có ca chưa bắt đầu, chưa chốt tiền và chưa có hóa đơn liên kết. | Xóa ca; kiểm tra các đăng ký nhân viên thuộc ca. | Ca được xóa; các đăng ký phụ thuộc được xử lý theo ràng buộc dữ liệu; không làm ảnh hưởng ca khác. |
| CA-11 | Không xóa ca đã bắt đầu hoặc có hóa đơn | Admin/Quản lý | Có ca đang diễn ra, đã kết thúc hoặc đã phát sinh hóa đơn. | Thử xóa từng ca. | Hệ thống từ chối; lịch sử ca, đăng ký và hóa đơn liên kết được bảo toàn. |
| CA-12 | Phân quyền tạo và xóa ca | Thu ngân/Nhân viên kho/Kế toán | Có dữ liệu ca để kiểm thử. | Thử tạo và xóa ca bằng các vai trò không phải Admin/Quản lý. | Thao tác bị từ chối; dữ liệu ca không thay đổi. |

## 13. Quản lý khuyến mãi

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| KM-01 | Tra cứu chương trình khuyến mãi | Admin/Quản lý/Thu ngân/Nhân viên kho/Kế toán theo quyền trang | Có chương trình đang hoạt động, chưa bắt đầu, hết hạn và đã ngừng sử dụng. | Tìm theo mã hoặc tên; xem danh sách chương trình. | Danh sách mặc định không đưa chương trình đã xóa mềm vào lựa chọn áp dụng; kết quả tìm kiếm đúng. |
| KM-02 | Tạo chương trình khuyến mãi | Admin/Quản lý | Có quyền quản lý khuyến mãi. | Nhập tên, tỷ lệ giảm từ 0 đến 100, thời gian bắt đầu và kết thúc hợp lệ; lưu. | Chương trình được cấp mã mới và lưu đầy đủ thông tin. |
| KM-03 | Tạo khuyến mãi – dữ liệu không hợp lệ | Admin/Quản lý | Đang mở biểu mẫu tạo khuyến mãi. | Thử bỏ trống tên; nhập tên vượt giới hạn; nhập tỷ lệ giảm âm, lớn hơn 100 hoặc không phải số; nhập thời gian kết thúc không sau thời gian bắt đầu. | Hệ thống từ chối; không tạo chương trình khuyến mãi. |
| KM-04 | Đổi tên chương trình khuyến mãi | Admin/Quản lý | Có chương trình đã tạo. | Đổi tên chương trình và lưu. | Tên mới được cập nhật; mã, tỷ lệ giảm và thời hạn áp dụng được giữ nguyên. |
| KM-05 | Ngừng sử dụng chương trình khuyến mãi | Admin/Quản lý | Có chương trình đang hoạt động và đã được dùng trên hóa đơn cũ. | Thực hiện xóa mềm/ngừng sử dụng chương trình; thử chọn lại khi lập hóa đơn. | Chương trình không còn được áp dụng cho hóa đơn mới; lịch sử hóa đơn cũ và thông tin chương trình vẫn được giữ. |
| KM-06 | Phân quyền quản lý khuyến mãi | Thu ngân/Nhân viên kho/Kế toán | Có chương trình khuyến mãi đang hoạt động. | Thử tạo, đổi tên và ngừng sử dụng chương trình bằng các vai trò trên. | Các vai trò không có quyền quản lý bị từ chối; chỉ Admin/Quản lý được thực hiện thay đổi. |

## 14. Báo cáo và xuất dữ liệu

> Các báo cáo được truy cập trong Trung tâm báo cáo. Quyền xem báo cáo được cấp cho Admin, Quản lý và Kế toán. Các báo cáo có dữ liệu thời gian phải dùng khoảng ngày hợp lệ.

| ID | Chức năng | Vai trò | Tiền điều kiện | Các bước thực hiện | Kết quả mong đợi |
|---|---|---|---|---|---|
| BC-01 | Kiểm tra khoảng thời gian báo cáo | Admin/Quản lý/Kế toán | Có dữ liệu chứng từ ở nhiều ngày. | Chọn ngày bắt đầu lớn hơn ngày kết thúc; thử ngày không hợp lệ; chọn khoảng ngày hợp lệ. | Khoảng ngày sai bị từ chối; khoảng ngày hợp lệ được dùng để tải báo cáo. |
| BC-02 | Báo cáo cuối ngày bán hàng | Admin/Quản lý/Kế toán | Có hóa đơn hợp lệ, hóa đơn đã hủy và phiếu đổi trả. | Chọn báo cáo cuối ngày và khoảng ngày có dữ liệu. | Hiển thị đúng chứng từ, số lượng, tiền hàng, giảm giá, thực thu, tiền hoàn, doanh thu sau hoàn, nhân viên, ca và trạng thái; hóa đơn hủy không được tính như doanh thu hợp lệ. |
| BC-03 | Báo cáo bán hàng theo thời gian | Admin/Quản lý/Kế toán | Có hóa đơn và phiếu đổi trả phát sinh trong các ngày khác nhau. | Chọn báo cáo theo thời gian; lần lượt tổng hợp theo ngày, tháng và năm. | Số đơn, tiền hàng, giảm giá, doanh số và tiền hoàn được nhóm đúng theo kỳ; doanh số sau hoàn của kỳ bằng doanh số bán trong kỳ trừ tiền hoàn phát sinh trong kỳ. |
| BC-04 | Báo cáo bán hàng theo nhân viên | Admin/Quản lý/Kế toán | Có hóa đơn do nhiều nhân viên lập và các phiếu đổi trả liên quan. | Mở báo cáo; lọc theo mã hoặc tên nhân viên. | Số hóa đơn, tiền hàng, giảm giá, doanh số và tiền hoàn được tổng hợp đúng theo dữ liệu nguồn và bộ lọc nhân viên. |
| BC-05 | Báo cáo bán hàng theo sản phẩm | Admin/Quản lý/Kế toán | Có nhiều sản phẩm đã bán, có sản phẩm đã hoàn tiền và đổi hàng. | Mở báo cáo; tìm theo mã hoặc tên sản phẩm. | Hiển thị số lượng bán, doanh số bán, doanh thu sau khuyến mãi, số hóa đơn, số lượng hoàn tiền, số lượng đổi hàng và tồn hiện tại đúng theo từng sản phẩm. |
| BC-06 | Báo cáo hiệu quả khuyến mãi | Admin/Quản lý/Kế toán | Có hóa đơn sử dụng nhiều chương trình khuyến mãi và có/không có hoàn tiền. | Mở báo cáo; tìm theo mã hoặc tên khuyến mãi. | Hiển thị đúng số hóa đơn, tiền hàng, tiền giảm, doanh số, tiền hoàn lũy kế và giá trị còn lại sau hoàn của từng chương trình. |
| BC-07 | Báo cáo chi tiết nhập hàng | Admin/Quản lý/Kế toán | Có phiếu nhập hợp lệ và phiếu nhập đã hủy. | Mở báo cáo chi tiết nhập hàng; lọc theo thời gian và từ khóa. | Hiển thị đúng từng dòng của phiếu nhập còn hiệu lực; phiếu đã hủy không được tính là nhập hàng hợp lệ. |
| BC-08 | Tổng hợp mua hàng theo mặt hàng | Admin/Quản lý/Kế toán | Có nhiều phiếu nhập cùng một sản phẩm với đơn giá khác nhau. | Mở báo cáo tổng hợp mua hàng theo mặt hàng. | Tổng số lượng mua, giá trị mua, đơn giá bình quân và số phiếu nhập được tổng hợp đúng; phiếu nhập đã hủy bị loại khỏi số liệu. |
| BC-09 | Báo cáo nhập hàng theo nhà cung cấp | Admin/Quản lý/Kế toán | Có phiếu nhập từ nhiều nhà cung cấp, trong đó có phiếu đã hủy. | Mở báo cáo nhập hàng theo nhà cung cấp; tìm theo mã hoặc tên nhà cung cấp. | Số phiếu, số lượng nhập và tổng trị giá được tổng hợp đúng; chỉ tính phiếu nhập còn hiệu lực. |
| BC-10 | Báo cáo chi tiết đổi trả | Admin/Quản lý/Kế toán | Có phiếu hoàn tiền và phiếu đổi sản phẩm; có cả hàng nguyên vẹn và hàng hỏng. | Mở báo cáo chi tiết đổi trả; lọc theo thời gian hoặc từ khóa. | Hiển thị đúng số dòng, số lượng hoàn tiền, số lượng đổi hàng, số lượng hàng nguyên vẹn/hỏng và tổng tiền hoàn. |
| BC-11 | Báo cáo ca làm việc | Admin/Quản lý/Kế toán | Có ca đã kết thúc chưa chốt và ca đã chốt tiền; có hóa đơn/đổi trả. | Mở báo cáo ca làm việc và chọn khoảng ngày. | Hiển thị đúng lượt nhân viên đăng ký, hóa đơn, số lượng bán, doanh số, phiếu đổi trả, tiền hoàn, tiền đầu ca, tiền cuối ca và trạng thái chốt. Tiền cuối ca không bị tính nhầm thành doanh thu. |
| BC-12 | Báo cáo tồn kho hiện tại | Admin/Quản lý/Kế toán | Có sản phẩm tồn kho bằng 0, tồn thấp và tồn cao. | Mở báo cáo; lần lượt lọc tất cả, sắp hết, hết hàng; thay đổi ngưỡng và tìm theo mã/tên/mã vạch. | Danh sách và trạng thái tồn kho khớp \`SLTON\`; ngưỡng sắp hết được áp dụng đúng; giá trị tồn được tính theo số lượng và giá nhập hiện tại. |
| BC-13 | Báo cáo nhập – xuất – tồn kho | Admin/Quản lý/Kế toán | Có giao dịch nhập, bán, hoàn hàng và các giao dịch nằm ngoài kỳ báo cáo. | Chọn báo cáo nhập – xuất – tồn và khoảng ngày; tìm theo sản phẩm. | Tồn đầu kỳ, tổng nhập, tổng xuất và tồn cuối kỳ được tính đúng; các giao dịch trong và ngoài kỳ được phân loại đúng. |
| BC-14 | Báo cáo xuất nhập tồn chi tiết (thẻ kho) | Admin/Quản lý/Kế toán | Một sản phẩm có nhiều lần nhập, bán và đổi trả trong kỳ. | Mở báo cáo thẻ kho; lọc theo khoảng ngày và mã/tên sản phẩm. | Hiển thị đúng thứ tự giao dịch, mã chứng từ, loại chứng từ, số lượng nhập/xuất và tồn lũy kế sau từng giao dịch. |
| BC-15 | Báo cáo doanh thu | Admin/Quản lý/Kế toán | Có hóa đơn hợp lệ, dữ liệu giá vốn tại thời điểm bán, hàng hỏng và tiền hoàn. | Chọn báo cáo doanh thu; tổng hợp theo ngày, tháng và năm. | Doanh thu, giá vốn, giá trị hàng hỏng, tiền hoàn và lợi nhuận được tính đúng; giá vốn sử dụng \`GIAVON\` đã lưu tại thời điểm bán, không thay bằng giá nhập hiện tại. |
| BC-16 | Báo cáo doanh thu theo ca | Admin/Quản lý/Kế toán | Có hóa đơn và phiếu đổi trả liên quan đến nhiều ca. | Mở báo cáo doanh thu theo ca và chọn khoảng ngày. | Số lượng bán, doanh thu, giá vốn, giá trị hàng hỏng, tiền hoàn và lợi nhuận được tổng hợp đúng theo ngày và ca. |
| BC-17 | Xuất báo cáo Excel | Admin/Quản lý/Kế toán | Báo cáo đang hiển thị dữ liệu. | Chọn xuất Excel; lưu tệp .xlsx; mở tệp và đối chiếu với báo cáo đang xem. | Tệp Excel được tạo; có tiêu đề, tiêu đề cột, dữ liệu, định dạng số/ngày và dòng tổng cộng tương ứng; số liệu khớp báo cáo nguồn. |
| BC-18 | Xuất báo cáo không có dữ liệu | Admin/Quản lý/Kế toán | Chọn báo cáo hoặc khoảng thời gian không có dữ liệu. | Thực hiện xuất Excel. | Hệ thống thông báo báo cáo không có dữ liệu; không tạo tệp báo cáo rỗng gây hiểu nhầm. |

---

## 15. Kết quả thực hiện kiểm thử

Ghi nhận kết quả sau khi thực hiện từng test case:

| ID test case | Kết quả thực tế | Trạng thái (Đạt/Không đạt) | Người kiểm thử | Ngày kiểm thử | Ghi chú/Bằng chứng |
|---|---|---|---|---|---|
| Ví dụ: AUTH-01 | Nhập thiếu mật khẩu, hệ thống yêu cầu nhập đủ thông tin. | Đạt | ... | ... | ... |
| ... | ... | ... | ... | ... | ... |

**Lưu ý:** Đây là bộ test case chức năng để kiểm thử chấp nhận thủ công theo hành vi của ứng dụng. Việc viết test case không có nghĩa là các test case đã được chạy hoặc toàn bộ chức năng đã được xác nhận đạt.