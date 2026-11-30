# Hệ thống quản lý nhà sách

Ứng dụng desktop hỗ trợ quản lý hoạt động của nhà sách, được xây dựng bằng **Python**, **PySide6** và **Microsoft SQL Server**. Hệ thống tập trung vào quản lý hàng hóa, nhập kho, bán hàng, đổi trả, nhân viên, ca làm việc, khuyến mãi và báo cáo.

## 1. Thông tin dự án

| Nội dung | Thông tin |
|---|---|
| Tên dự án | Hệ thống quản lý nhà sách |
| Môn học | Công nghệ phần mềm |
| Ngôn ngữ | Python 3.11 trở lên |
| Giao diện desktop | PySide6 / Qt |
| Cơ sở dữ liệu | Microsoft SQL Server |
| Kết nối cơ sở dữ liệu | pyodbc và Microsoft ODBC Driver for SQL Server |
| Xuất báo cáo | XlsxWriter (.xlsx) |
| Tên cơ sở dữ liệu mặc định | CSDLQLNHASACH |
| Nhánh phát triển được mô tả | refactor-app |

### Thành viên

| Thành viên | GitHub | Mã sinh viên |
|---|---|---|
| Nguyễn Quang Hưng | [hungissmeee](https://github.com/hungissmeee) | 25S1020043 |
| Nguyễn Trung Hậu | [nguyentrunghauqh2-netizen](https://github.com/nguyentrunghauqh2-netizen) | 25S1020033 |
| Trần Hưng Hiếu | [hiramytran-dev](https://github.com/hiramytran-dev) | 25S1020037 |
| Châu Nguyên Phúc | [pcphuc](https://github.com/pcphuc) | 25S1020079 |
| Nguyễn Văn Thuận | [vanthuan230620079865-lab](https://github.com/vanthuan230620079865-lab) | 25S1020105 |
| Cao Tiến Khang | [caotienkhang2007-dev](https://github.com/caotienkhang2007-dev) | 25S1020051 |
| Nguyễn Văn Hoàng | [nguyenvanhoang070207-arch](https://github.com/nguyenvanhoang070207-arch) | 25S1020040 |

---

## 2. Mục tiêu và phạm vi hệ thống

Hệ thống hỗ trợ nhân viên nhà sách thực hiện các nghiệp vụ trên một cơ sở dữ liệu tập trung:

- Quản lý thông tin sản phẩm, sách, sản phẩm khác và các danh mục liên quan.
- Quản lý nhà cung cấp và chứng từ nhập hàng.
- Theo dõi tồn kho và giá nhập bình quân theo các giao dịch nhập, bán và đổi trả.
- Lập hóa đơn bán hàng, áp dụng chương trình khuyến mãi và ghi nhận thanh toán.
- Tiếp nhận yêu cầu đổi trả theo điều kiện nghiệp vụ.
- Quản lý ca làm việc, đăng ký ca và ghi nhận tiền cuối ca.
- Quản lý nhân viên, tài khoản SQL Server và phân quyền.
- Tổng hợp hoạt động kinh doanh, kho, nhập hàng, đổi trả và ca làm việc thông qua Trung tâm báo cáo.

**Đối tượng sử dụng:** Admin, Quản lý, Thu ngân, Nhân viên kho và Kế toán.

**Phạm vi không triển khai trong phiên bản hiện tại:**

- Không có chức năng đăng ký tài khoản khách hàng.
- Không có hồ sơ hoặc cơ chế quản lý khách hàng trong cơ sở dữ liệu; hóa đơn bán lẻ không gắn với tài khoản khách hàng.
- Không có quản lý công nợ hoặc thanh toán với nhà cung cấp.
- Không có phiếu trả hàng cho nhà cung cấp.
- Không có phân hệ quản lý tài sản, máy móc hoặc thiết bị.
- Không có API backend/web app trong phạm vi mã nguồn desktop hiện tại.

---

## 3. Công nghệ sử dụng

| Công nghệ | Vai trò |
|---|---|
| Python 3.11+ | Ngôn ngữ lập trình |
| PySide6 | Xây dựng giao diện desktop |
| SQL Server | Lưu trữ dữ liệu quan hệ và quản lý tài khoản đăng nhập |
| pyodbc | Kết nối Python với SQL Server qua ODBC |
| Microsoft ODBC Driver 18 for SQL Server | Driver kết nối SQL Server được sử dụng trong cấu hình mẫu |
| XlsxWriter | Tạo tệp báo cáo Excel |
| unittest | Kiểm thử tự động các tiện ích và dịch vụ Python |
| GitHub Actions | Tự động chạy các bước kiểm tra Python trong CI |

Các thư viện Python được khai báo trong requirements.txt.

---

## 4. Vai trò và phân quyền

Hệ thống sử dụng SQL Server Login, Database User và database role để kiểm soát quyền truy cập dữ liệu. Giao diện chỉ hiển thị các phân hệ phù hợp với vai trò, trong khi các thao tác ghi dữ liệu quan trọng tiếp tục được kiểm tra ở tầng nghiệp vụ và SQL Server.

| Chức năng | Admin | Quản lý | Thu ngân | Nhân viên kho | Kế toán |
|---|:---:|:---:|:---:|:---:|:---:|
| Trang tổng quan | ✓ | ✓ | ✓ | ✓ | ✓ |
| Xem và tra cứu sản phẩm | ✓ | ✓ | ✓ | ✓ | ✓ |
| Thêm sản phẩm | ✓ | ✓ | — | ✓ | — |
| Sửa thông tin sản phẩm | ✓ | ✓ | — | ✓ | — |
| Sửa giá bán | ✓ | ✓ | — | — | — |
| Xóa mềm sản phẩm | ✓ | ✓ | — | — | — |
| Xem danh mục | ✓ | ✓ | — | ✓ | — |
| Thêm danh mục | ✓ | ✓ | — | ✓ | — |
| Sửa thông tin danh mục | ✓ | ✓ | — | ✓ | — |
| Xóa mềm danh mục | ✓ | ✓ | — | — | — |
| Xem nhà cung cấp | ✓ | ✓ | — | ✓ | ✓ |
| Thêm/sửa/đổi trạng thái nhà cung cấp | ✓ | ✓ | — | — | — |
| Xem phiếu nhập | ✓ | ✓ | — | ✓ | ✓ |
| Lập và chỉnh sửa phiếu nhập | ✓ | ✓ | — | ✓ | — |
| Hủy phiếu nhập | ✓ | ✓ | — | — | — |
| Xem hóa đơn | ✓ | ✓ | ✓ | — | ✓ |
| Lập hóa đơn | ✓ | ✓ | ✓ | — | — |
| Hủy hóa đơn | ✓ | ✓ | — | — | — |
| Xem lịch sử đổi trả | ✓ | ✓ | — | — | ✓ |
| Lập và xử lý đổi trả | ✓ | ✓ | — | — | — |
| Xóa phiếu đổi trả | ✓ | — | — | — | — |
| Đăng ký ca đang diễn ra | ✓ | ✓ | ✓ | ✓ | ✓ |
| Tạo/xóa ca chưa bắt đầu | ✓ | ✓ | — | — | — |
| Ghi tiền cuối ca | ✓ | — | — | — | ✓ |
| Xem và quản lý khuyến mãi | ✓ | ✓ | — | — | — |
| Xem Trung tâm báo cáo | ✓ | ✓ | — | — | ✓ |
| Quản lý tài khoản nhân viên | ✓ | — | — | — | — |

**Lưu ý về phân quyền:**

- Admin là tài khoản quản trị hệ thống, thuộc db_owner; được phép truy cập toàn bộ phân hệ.
- Chức năng tạo nhân viên, đổi vai trò, vô hiệu hóa/kích hoạt và xóa SQL Login chỉ dành cho Admin.
- Xóa tài khoản nhân viên là xóa SQL Login/Database User; hồ sơ nhân viên và lịch sử chứng từ vẫn được giữ.
- Thu ngân chỉ lập và tra cứu hóa đơn; không có quyền hủy hóa đơn.
- Nhân viên kho được lập, xem và chỉnh sửa chi tiết phiếu nhập theo điều kiện nghiệp vụ; không được hủy phiếu nhập, quản lý nhà cung cấp hoặc xóa mềm sản phẩm/danh mục.
- Kế toán chủ yếu tra cứu chứng từ và báo cáo; được đăng ký ca như nhân viên khác và ghi tiền cuối ca sau khi ca kết thúc.
- Quản lý được giám sát nghiệp vụ, xử lý đổi trả và hủy phiếu nhập/hóa đơn; không quản lý SQL Login của nhân viên.
- Quyền truy cập dữ liệu thực tế được quyết định bởi SQL Server role và các kiểm tra nghiệp vụ, không chỉ dựa vào việc ẩn/hiện nút trên giao diện.

Các database role được tạo bởi script cơ sở dữ liệu:

| Vai trò ứng dụng | SQL Server database role |
|---|---|
| Quản lý | rl_QuanLy |
| Thu ngân | rl_ThuNgan |
| Nhân viên kho | rl_NhanVienKho |
| Kế toán | rl_KeToan |
| Admin | db_owner |

---

## 5. Các phân hệ chức năng

### 5.1. Đăng nhập và tài khoản

- Xác thực nhân viên bằng SQL Server Login.
- Hiển thị thông tin hồ sơ nhân viên khi tài khoản được liên kết với hồ sơ tương ứng.
- Đăng xuất và đóng phiên kết nối.
- Đổi mật khẩu SQL Server bằng mật khẩu hiện tại.
- Admin quản lý hồ sơ nhân viên và tài khoản SQL Login/Database User.

### 5.2. Sản phẩm và danh mục

Sản phẩm được chia thành hai loại:

- **Sách:** quản lý ISBN, năm xuất bản, nhà xuất bản, tác giả và thể loại.
- **Sản phẩm khác:** quản lý ngày sản xuất và thương hiệu.

Thông tin sản phẩm chung gồm mã sản phẩm, tên, đơn vị tính, mã vạch, giá bán và VAT. Giá nhập và số lượng tồn được quản lý thông qua nghiệp vụ kho, không phải trường cho phép nhân viên tùy ý sửa trong biểu mẫu sản phẩm.

Các danh mục dùng chung gồm Tác giả, Thể loại, Nhà xuất bản và Thương hiệu. Bản ghi ngừng sử dụng được xử lý bằng xóa mềm nhằm bảo toàn quan hệ với dữ liệu lịch sử.

### 5.3. Nhà cung cấp và phiếu nhập

- Quản lý thông tin nhà cung cấp.
- Lập phiếu nhập với một nhà cung cấp và nhiều dòng sản phẩm.
- Theo dõi số hóa đơn nhà cung cấp, loại phiếu nhập, số lượng, đơn giá, VAT và tổng trị giá.
- Tự động cập nhật số lượng tồn và giá nhập bình quân khi nhập hàng.
- Cho phép chỉnh sửa thông tin chung và chi tiết phiếu nhập còn hiệu lực theo quyền.
- Chỉ Quản lý/Admin được hủy phiếu nhập.

**Quy tắc chỉnh sửa và hủy phiếu nhập:**

- Thông tin chung được phép chỉnh sửa là nhà cung cấp và số hóa đơn nhà cung cấp; không thay đổi mã phiếu, ngày nhập hoặc người lập.
- Có thể sửa chi tiết khi phiếu còn hiệu lực, có ít nhất một dòng sản phẩm và sản phẩm chưa phát sinh giao dịch kho tiếp theo.
- Khi sửa chi tiết, hệ thống điều chỉnh tồn kho và giá nhập bình quân theo chênh lệch dữ liệu cũ/mới.
- Hủy phiếu nhập yêu cầu sản phẩm trên phiếu chưa có giao dịch kho phát sinh sau thời điểm nhập và tồn kho đủ để hoàn tác.
- Nếu điều kiện hủy không thỏa mãn, toàn bộ giao dịch phải được rollback.

### 5.4. Hóa đơn bán hàng

- Tra cứu sản phẩm đủ điều kiện bán và thêm vào giỏ hàng.
- Cập nhật số lượng, loại bỏ sản phẩm khỏi giỏ.
- Áp dụng chương trình khuyến mãi đang có hiệu lực.
- Tính tiền hàng, tiền giảm giá, tổng thanh toán và tiền thừa.
- Lưu chi tiết hóa đơn, VAT và giá vốn tại thời điểm bán.
- Trừ tồn kho khi lưu hóa đơn.
- Chỉ bán hàng khi nhân viên có ca hợp lệ đang diễn ra; Admin có thể lập hóa đơn không cần đăng ký ca.

**Quy tắc hủy hóa đơn:** Chỉ Admin/Quản lý được hủy; hóa đơn đã có phiếu đổi trả không được hủy. Khi hủy thành công, số lượng hàng được hoàn lại kho trong cùng transaction với việc cập nhật trạng thái hóa đơn.

### 5.5. Đổi trả

- Chọn hóa đơn còn hiệu lực được lập trong cùng ngày.
- Chỉ xử lý sản phẩm thuộc hóa đơn gốc và số lượng chưa được xử lý trước đó.
- Hỗ trợ hai hình thức: hoàn tiền hoặc đổi sản phẩm cùng mã.
- Hàng còn nguyên vẹn chỉ được hoàn tiền.
- Đổi sản phẩm cùng mã chỉ áp dụng cho hàng đã hỏng và phải có đủ tồn kho để xuất hàng thay thế.
- Hàng nguyên vẹn được hoàn tiền sẽ được cộng lại tồn kho; hàng hỏng không được cộng lại tồn kho bán được.
- Tính tiền hoàn theo chênh lệch tổng hóa đơn trước và sau khi loại bỏ số lượng được hoàn tiền, áp dụng tỷ lệ khuyến mãi của hóa đơn.
- Nếu hàng hoàn nguyên vẹn thuộc sản phẩm đã xóa mềm, hệ thống yêu cầu xác nhận khôi phục sản phẩm trước khi cộng lại tồn kho.
- Chỉ Admin được xóa phiếu đổi trả; thao tác xóa đảo ngược biến động kho do phiếu tạo ra và phải thực hiện nguyên tử.

### 5.6. Ca làm việc

Hệ thống có ba ca cố định:

| Ca | Thời gian |
|---|---|
| Ca 1 | 07:00 – 12:00 |
| Ca 2 | 12:00 – 17:00 |
| Ca 3 | 17:00 – 22:00 |

- Admin/Quản lý tạo ca theo ngày; không tạo trùng số ca trong cùng ngày.
- Nhân viên đăng ký ca đang diễn ra theo giờ SQL Server.
- Không cho phép đăng ký trùng ca hoặc đăng ký hai ca chồng lấn thời gian.
- Ca đã chốt tiền cuối ca không nhận đăng ký mới.
- Kế toán/Admin được ghi tiền cuối ca sau khi ca kết thúc; mỗi ca chỉ ghi một lần.
- Admin/Quản lý chỉ được xóa ca chưa bắt đầu, chưa chốt tiền và chưa có hóa đơn liên kết.

### 5.7. Khuyến mãi

- Admin/Quản lý tạo chương trình khuyến mãi với tên, tỷ lệ giảm và thời gian áp dụng.
- Tỷ lệ giảm nằm trong khoảng 0–100%; thời gian kết thúc phải sau thời gian bắt đầu.
- Admin/Quản lý có thể đổi tên hoặc ngừng áp dụng chương trình.
- Sau khi tạo, tỷ lệ giảm và thời hạn chương trình được giữ cố định để không làm thay đổi cách tính của hóa đơn đã lập.
- Hóa đơn mới chỉ được áp dụng chương trình đang hoạt động và còn trong thời hạn.

### 5.8. Trung tâm báo cáo

Trung tâm báo cáo cung cấp các báo cáo dạng bảng chứng từ, có bộ lọc ngày hoặc từ khóa phù hợp với từng báo cáo và chức năng xuất Excel .xlsx.

| Nhóm | Báo cáo |
|---|---|
| Bán hàng | Báo cáo cuối ngày bán hàng |
| Bán hàng | Báo cáo bán hàng theo thời gian |
| Bán hàng | Báo cáo bán hàng theo nhân viên |
| Bán hàng | Báo cáo bán hàng theo sản phẩm |
| Bán hàng | Báo cáo hiệu quả khuyến mãi |
| Nhập hàng | Báo cáo chi tiết nhập hàng |
| Nhập hàng | Tổng hợp mua hàng theo mặt hàng |
| Nhập hàng | Báo cáo nhập hàng theo nhà cung cấp |
| Đổi trả | Báo cáo chi tiết đổi trả |
| Ca làm việc | Báo cáo ca làm việc |
| Hàng hóa/kho | Báo cáo tồn kho hiện tại |
| Hàng hóa/kho | Báo cáo nhập – xuất – tồn kho |
| Hàng hóa/kho | Báo cáo xuất nhập tồn chi tiết (thẻ kho) |
| Doanh thu | Báo cáo doanh thu |
| Doanh thu | Báo cáo doanh thu theo ca |

#### Quy ước số liệu báo cáo

- Hóa đơn đã hủy không được tính như doanh thu hợp lệ.
- Phiếu nhập đã hủy không được tính là nhập hàng thực tế.
- Doanh số bán được tính từ tiền hàng sau khuyến mãi.
- Báo cáo doanh thu theo kỳ nhóm doanh số theo ngày lập hóa đơn và tiền hoàn theo ngày lập phiếu đổi trả; đây là tổng hợp phát sinh trong kỳ, không phải phép truy ngược doanh thu thuần của từng hóa đơn gốc.
- Giá vốn báo cáo sử dụng GIAVON được lưu tại chi tiết hóa đơn.
- Báo cáo sản phẩm tổng hợp theo mặt hàng; không hỗ trợ nhóm theo khách hàng vì cơ sở dữ liệu không lưu hồ sơ khách hàng.
- Báo cáo nhập hàng chỉ sử dụng dữ liệu phiếu nhập. Hệ thống hiện không quản lý chiết khấu mua, công nợ nhà cung cấp hoặc phiếu trả hàng nhà cung cấp.
- Giá trị tồn kho là giá trị ước tính dựa trên số lượng tồn và giá nhập hiện tại.

---

## 6. Cấu trúc mã nguồn

~~~text
.
├── main.py
├── requirements.txt
├── .env.example
├── README.md
├── database/
│   ├── connection.py
│   ├── script.sql
│   └── migrations/
│       ├── 001_remove_return_unit_refund.sql
│       ├── 002_grant_return_history_to_warehouse.sql
│       ├── 003_add_invoice_cost_snapshot.sql
│       ├── 004_restrict_employee_write_permissions.sql
│       ├── 005_align_permissions_with_current_workflows.sql
│       ├── 006_refine_warehouse_permissions.sql
│       ├── 007_add_shift_close_procedure_and_audit.sql
│       └── 008_remove_return_detail_vat.sql
├── core/
│   ├── bao_cao/
│   │   ├── repository.py
│   │   └── service.py
│   ├── ca_lam_viec/
│   │   ├── repository.py
│   │   └── service.py
│   ├── danh_muc/
│   │   ├── repository.py
│   │   └── service.py
│   ├── doi_tra/
│   │   ├── calculation.py
│   │   ├── repository.py
│   │   └── service.py
│   ├── hoa_don/
│   │   ├── repository.py
│   │   └── service.py
│   ├── khuyen_mai/
│   │   ├── repository.py
│   │   └── service.py
│   ├── nha_cung_cap/
│   │   ├── repository.py
│   │   └── service.py
│   ├── nhan_vien/
│   │   ├── repository.py
│   │   └── service.py
│   ├── phieu_nhap/
│   │   ├── repository.py
│   │   └── service.py
│   ├── san_pham/
│   │   ├── repository.py
│   │   └── service.py
│   ├── catalog_config.py
│   └── sql_support.py
├── ui/
│   ├── bao_cao/
│   ├── ca_lam_viec/
│   ├── doi_tra/
│   ├── hoa_don/
│   ├── khuyen_mai/
│   ├── nha_cung_cap/
│   ├── nhan_vien/
│   ├── phieu_nhap/
│   ├── san_pham/
│   ├── danh_muc.py
│   ├── doi_mat_khau.py
│   ├── login.py
│   ├── main_windows.py
│   ├── permissions.py
│   ├── sidebar_navigation.py
│   └── tai_khoan.py
├── tests/
│   ├── __init__.py
│   ├── _test_support.py
│   ├── test_bao_cao.py
│   ├── test_ca_lam_viec.py
│   ├── test_dang_nhap.py
│   ├── test_doi_tra.py
│   ├── test_hoa_don.py
│   ├── test_khuyen_mai.py
│   ├── test_nha_cung_cap.py
│   ├── test_nhan_vien.py
│   ├── test_phieu_nhap.py
│   └── test_san_pham.py
└── .github/
    └── workflows/
        ├── python-ci.yml
        └── python-tests.yml
~~~

### 6.1. Trách nhiệm từng lớp

| Thành phần | Trách nhiệm |
|---|---|
| main.py | Khởi tạo QApplication, cấu hình giao diện, tạo đối tượng Database và mở màn hình đăng nhập. |
| database/connection.py | Đọc cấu hình môi trường, tạo kết nối SQL Server, đổi mật khẩu và đóng phiên đăng nhập. |
| database/script.sql | Tạo cơ sở dữ liệu, bảng, khóa, ràng buộc, role, tài khoản Admin và quyền ban đầu. |
| database/migrations/ | Đồng bộ schema và quyền SQL cho các cơ sở dữ liệu đã triển khai từ phiên bản trước. |
| ui/ | Nhận thao tác người dùng, hiển thị dữ liệu và gọi Service tương ứng. |
| core/<phan_he>/service.py | Kiểm tra dữ liệu đầu vào, áp dụng quy tắc nghiệp vụ và điều phối thao tác. |
| core/<phan_he>/repository.py | Truy vấn và cập nhật SQL Server; xử lý transaction dữ liệu. |
| core/sql_support.py | Hỗ trợ phân giải nguồn kết nối dùng chung. |
| tests/ | Chứa kiểm thử tự động Python cho dịch vụ, tiện ích và khả năng nạp các package. |

### 6.2. Nguyên tắc tổ chức mã nguồn

- ui/ không trực tiếp quản lý câu SQL; giao tiếp với tầng nghiệp vụ thông qua Service.
- service.py chịu trách nhiệm kiểm tra dữ liệu và quy tắc nghiệp vụ.
- repository.py chịu trách nhiệm truy vấn, ghi dữ liệu và transaction.
- Các nghiệp vụ làm thay đổi nhiều bảng, chẳng hạn lập hóa đơn, nhập hàng, đổi trả và hủy chứng từ, phải cập nhật dữ liệu liên quan trong cùng transaction.
- Quyền truy cập và các thao tác nhạy cảm phải được kiểm tra ở tầng SQL Server, không chỉ dựa vào giao diện.
- Mã nguồn sử dụng snake_case cho tên biến, hàm và module; PascalCase cho tên lớp; UPPER_SNAKE_CASE cho hằng số.

---

## 7. Cài đặt và cấu hình

### 7.1. Yêu cầu môi trường

Cần chuẩn bị:

1. Python 3.11 trở lên.
2. Microsoft SQL Server đang hoạt động và cho phép kết nối bằng SQL Server Authentication.
3. Microsoft ODBC Driver for SQL Server tương thích với máy triển khai (cấu hình mẫu dùng ODBC Driver 18).
4. Quyền quản trị SQL Server đủ để tạo database, Login, User, role và cấp quyền.
5. Git để tải mã nguồn.

### 7.2. Tải mã nguồn

~~~bash
git clone https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH.git
cd TL_HE-THONG-QUAN-LY-NHA-SACH
git checkout refactor-app
~~~

### 7.3. Tạo môi trường Python và cài thư viện

Windows PowerShell:

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
~~~

Linux/macOS:

~~~bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
~~~

### 7.4. Tạo cơ sở dữ liệu SQL Server

Mở SQL Server Management Studio (SSMS) hoặc công cụ quản trị SQL Server bằng tài khoản có quyền quản trị.

1. Mở tệp database/script.sql.
2. Thay chuỗi mật khẩu mẫu NHAP_MAT_KHAU_CUA_BAN trong lệnh tạo Login Admin bằng mật khẩu do người triển khai tự chọn.
3. Chạy toàn bộ script trên một SQL Server instance mới, chưa có database CSDLQLNHASACH.
4. Kiểm tra database, các bảng, role và Login/User Admin đã được tạo.
5. Chạy tiếp tệp database/sql_objects.sql trên cùng database. Tệp này tạo các View, Stored Procedure, Trigger và cấp quyền SELECT/EXECUTE cho các role của ứng dụng. SQL Server cần phiên bản 2016 SP1 trở lên và database compatibility level tối thiểu 130 (được script kiểm tra trước khi tạo đối tượng).
6. Không chạy lại nguyên script tạo database trên một database đang tồn tại. Script khởi tạo được thiết kế cho lần cài đặt mới và không tạo dữ liệu mẫu.

Script tự tạo SQL Server Login admin nếu Login chưa tồn tại. Nếu Login admin đã có, script giữ nguyên mật khẩu hiện tại. Script cũng tạo Database User admin, đưa vào db_owner, cấp quyền quản lý Login và tạo hồ sơ Admin trong bảng NHAN_VIEN.

Tệp database/sql_objects.sql có thể chạy lại để cập nhật các View, Stored Procedure và Trigger vì sử dụng CREATE OR ALTER. Tệp cũng cấp quyền SELECT/EXECUTE cần thiết và thu hồi quyền ghi trực tiếp trên bảng khỏi các role nghiệp vụ; từ thời điểm này ứng dụng phải ghi dữ liệu qua Stored Procedure. Nếu chạy lỗi giữa chừng, cần xử lý lỗi rồi chạy lại toàn bộ tệp để hoàn tất các đối tượng còn thiếu.

**Lưu ý:** Không sử dụng mật khẩu mẫu trong môi trường thực tế. Chỉ cấp quyền quản trị SQL Server cho người được ủy quyền.

### 7.5. Cập nhật cơ sở dữ liệu đã tồn tại

Trước khi nâng cấp database đang sử dụng:

1. Sao lưu database và ghi nhận trạng thái các migration đã chạy.
2. Kiểm tra database có đúng schema mà ứng dụng hiện tại yêu cầu hay không.
3. Nếu database chưa áp dụng thay đổi NOT NULL, chạy database/migrations/009_enforce_not_null.sql sau khi đã kiểm tra các cột được liệt kê trong migration không còn NULL.
4. Chạy database/migrations/010_install_views_procedures_triggers.sql để cài đặt/cập nhật các View, Stored Procedure, Trigger, cấp quyền EXECUTE/SELECT và thu hồi quyền ghi trực tiếp trên bảng.
5. Kiểm thử đăng nhập bằng từng vai trò và các luồng giao dịch chính trước khi đưa vào sử dụng.

Nhánh này hiện theo dõi trực tiếp hai migration nâng cấp gần nhất: 009_enforce_not_null.sql và 010_install_views_procedures_triggers.sql, cùng migration 008_remove_return_detail_vat.sql. Các migration cũ 001–007 không có trong thư mục database/migrations/ của nhánh này; database được nâng cấp từ phiên bản cũ hơn phải đối chiếu lịch sử thay đổi đã áp dụng và hoàn tất các thay đổi nền tảng còn thiếu trước khi chạy 009/010. Không chạy migration chỉ dựa vào số thứ tự nếu chưa xác định trạng thái schema.

| Tệp | Nội dung |
|---|---|
| 008_remove_return_detail_vat.sql | Xóa cột VAT và ràng buộc VAT không còn sử dụng trong CHI_TIET_DOI_TRA. |
| 009_enforce_not_null.sql | Chuyển các cột bắt buộc sang NOT NULL sau khi kiểm tra dữ liệu NULL. |
| 010_install_views_procedures_triggers.sql | Cài đặt các View, Stored Procedure, Trigger và cấp quyền sử dụng. |

Chạy migration bằng tài khoản DBA hoặc tài khoản có đủ quyền DDL/DCL. Sao lưu trước khi chạy và kiểm thử trên bản sao database trước khi triển khai thật.

### 7.6. Cấu hình kết nối SQL Server

Ứng dụng đọc trực tiếp biến môi trường của hệ điều hành. Tệp .env.example chỉ là tệp tham khảo; ứng dụng không tự nạp tệp .env.

Các biến cấu hình:

| Biến | Ý nghĩa | Giá trị mẫu |
|---|---|---|
| BOOKHUB_SQL_SERVER | Tên máy chủ hoặc SQL Server instance | localhost |
| BOOKHUB_SQL_DATABASE | Tên database | CSDLQLNHASACH |
| BOOKHUB_SQL_DRIVER | Tên ODBC Driver | ODBC Driver 18 for SQL Server |
| BOOKHUB_SQL_ENCRYPT | Bật/tắt mã hóa kết nối | yes |
| BOOKHUB_TRUST_SERVER_CERTIFICATE | Có tin cậy chứng chỉ máy chủ hay không | yes |

Windows PowerShell:

~~~powershell
$env:BOOKHUB_SQL_SERVER = "localhost"
$env:BOOKHUB_SQL_DATABASE = "CSDLQLNHASACH"
$env:BOOKHUB_SQL_DRIVER = "ODBC Driver 18 for SQL Server"
$env:BOOKHUB_SQL_ENCRYPT = "yes"
$env:BOOKHUB_TRUST_SERVER_CERTIFICATE = "yes"

python main.py
~~~

Linux/macOS:

~~~bash
export BOOKHUB_SQL_SERVER="localhost"
export BOOKHUB_SQL_DATABASE="CSDLQLNHASACH"
export BOOKHUB_SQL_DRIVER="ODBC Driver 18 for SQL Server"
export BOOKHUB_SQL_ENCRYPT="yes"
export BOOKHUB_TRUST_SERVER_CERTIFICATE="yes"

python main.py
~~~

Thay localhost bằng tên máy chủ/instance SQL Server thực tế nếu database không chạy trên máy đang mở ứng dụng.

Trong môi trường production, nên sử dụng chứng chỉ máy chủ được hệ điều hành tin cậy và đặt BOOKHUB_TRUST_SERVER_CERTIFICATE=no. Giá trị yes trong ví dụ chỉ nhằm hỗ trợ môi trường phát triển có chứng chỉ tự ký.

### 7.7. Khởi chạy ứng dụng

Sau khi cài đặt thư viện, tạo database và cấu hình kết nối:

~~~bash
python main.py
~~~

Ứng dụng sẽ mở màn hình đăng nhập. Người dùng đăng nhập bằng SQL Server Login đã được tạo và cấp quyền trong database. Admin có thể sử dụng chức năng quản lý nhân viên để tạo Login/User cho các vai trò còn lại.

---

## 8. Unit test

Bộ unit test gồm 10 tệp, tương ứng với 10 nhóm chức năng chính của hệ thống:

| Tệp | Chức năng được kiểm thử |
|---|---|
| tests/test_dang_nhap.py | Đăng nhập và xử lý kết quả đăng nhập. |
| tests/test_nhan_vien.py | Thêm, sửa thông tin, cập nhật vai trò và trạng thái tài khoản nhân viên. |
| tests/test_san_pham.py | Sản phẩm, tra cứu sản phẩm và danh mục. |
| tests/test_nha_cung_cap.py | Thêm, sửa và cập nhật nhà cung cấp. |
| tests/test_phieu_nhap.py | Lập, chỉnh sửa, hủy phiếu nhập và tính giá trị nhập. |
| tests/test_hoa_don.py | Lập, tính tiền, thanh toán, giá vốn và kiểm tra điều kiện nghiệp vụ hóa đơn. |
| tests/test_doi_tra.py | Lập đổi trả, tính tiền hoàn, cập nhật và khôi phục tồn kho. |
| tests/test_ca_lam_viec.py | Tạo ca, đăng ký ca, tra cứu lịch sử và ghi nhận tiền ca. |
| tests/test_khuyen_mai.py | Tạo, đổi tên và ngừng khuyến mãi. |
| tests/test_bao_cao.py | Tổng hợp, lọc và xuất dữ liệu báo cáo. |

Các bài test chỉ kiểm tra xử lý chức năng, dữ liệu đầu vào, kết quả tính toán và thay đổi dữ liệu nghiệp vụ. Bộ unit test không kiểm tra quyền truy cập, phân quyền vai trò hoặc quyền thao tác của từng tài khoản.

Chạy bộ unit test tại thư mục gốc:

~~~bash
python -m compileall -q main.py core database ui tests
python -m unittest discover -s tests -p "test_*.py" -v
~~~

Các Service được kiểm thử với repository giả lập; các bài test không yêu cầu kết nối SQL Server đang chạy. Bộ unit test không thay thế kiểm thử tích hợp với database triển khai.

### CI trên GitHub Actions

GitHub Actions biên dịch cú pháp Python và chạy toàn bộ 10 tệp unit test chức năng.

---

## 9. Dữ liệu và tính toàn vẹn

- Cơ sở dữ liệu khởi tạo không chèn dữ liệu mẫu hoặc tài khoản nhân viên mẫu.
- Tài khoản Admin được tạo trong quá trình khởi tạo database.
- Các mã sản phẩm, nhân viên, nhà cung cấp, danh mục, hóa đơn, phiếu nhập, phiếu đổi trả và khuyến mãi được sinh theo quy tắc ở tầng nghiệp vụ/repository.
- Các bảng chứng từ liên kết với bảng chi tiết bằng khóa ngoại; các thao tác thay đổi nhiều bảng phải đảm bảo transaction.
- Dữ liệu lịch sử được ưu tiên giữ lại bằng trạng thái hủy hoặc xóa mềm thay vì xóa vật lý.
- Số lượng tồn và giá nhập được cập nhật từ giao dịch nhập, bán và đổi trả; không nhập trực tiếp từ biểu mẫu sửa thông tin sản phẩm.
- Giá vốn được lưu tại chi tiết hóa đơn để báo cáo lịch sử không bị thay đổi khi giá nhập hiện tại thay đổi.

Khi kiểm thử hoặc triển khai nâng cấp, cần sao lưu dữ liệu trước các thao tác migration, hủy chứng từ, xóa tài khoản hoặc xóa phiếu đổi trả.

---

## 10. Hướng phát triển có thể xem xét

Các hướng sau không phải chức năng đã cam kết có trong phiên bản hiện tại:

- Bổ sung quản lý khách hàng nếu có yêu cầu lưu lịch sử mua hàng theo khách.
- Bổ sung quy trình đối soát công nợ hoặc trả hàng nhà cung cấp.
- Bổ sung kiểm kê kho và điều chỉnh tồn kho có phê duyệt nếu nghiệp vụ yêu cầu.
- Bổ sung kiểm thử tích hợp tự động với SQL Server trong môi trường CI riêng.
- Bổ sung cơ chế sao lưu/khôi phục và giám sát vận hành ở môi trường triển khai.

---

## 11. Tài liệu tham khảo trong repository

- database/script.sql: tạo cơ sở dữ liệu và quyền SQL Server cho cài đặt mới.
- database/migrations/: cập nhật database đã tồn tại.
- core/: nghiệp vụ và truy cập dữ liệu.
- ui/: các màn hình chức năng desktop.
- tests/: kiểm thử tự động Python.
- requirements.txt: thư viện Python cần cài đặt.
- .env.example: các biến môi trường cấu hình kết nối SQL Server.
