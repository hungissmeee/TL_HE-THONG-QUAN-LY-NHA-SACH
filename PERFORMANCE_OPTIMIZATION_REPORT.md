# BookHub Online · Đo tiếp PR #44 ngày 02/01/2027

[PR #44](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/pull/44) · Nhánh review trên `main@32a327e`. Mốc A cho phần mới là [d496388](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/commit/d49638834aa0bddeb21396f84e1802338f455934). Dùng dữ liệu tổng hợp và một worker. Không lấy bản sao lưu công khai, không gọi hãng hoặc cổng thật. Xem [kiểm thử tại đầu PR](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/pull/44/checks) trước khi duyệt.

**Trang đầu tồn kho giảm trên 70% lượt đọc logic ở cả hai cỡ. Hai báo cáo còn lại và tải hỗn hợp chưa đạt.** Không thay đổi đường đọc cho biểu đồ, Excel, sắp xếp toàn kỳ và các trang sau. Không thay API, cấu trúc dữ liệu hay quyền ứng dụng.

### Tồn kho · Trang đầu 30 dòng

Trong `database/script.sql`, `sp_BaoCaoTonKho` dùng STT sau lọc theo tên và mã. Giữ một nhóm riêng cho từng dòng cần trả và gom các dòng còn lại vào nhóm 0 chỉ để tính tổng. Bảng tạm tối đa bằng kích thước trang cộng một. Cả hai tập kết quả lấy từ cùng bảng tạm. Bỏ so sánh chuỗi ngoài trang trong MAX. Các trang sau dùng nhánh cũ để không phải đọc lại dữ liệu khi số trang co lại.

Đo riêng SQL rồi HTTP, cùng dữ liệu và quyền quản lý, MAXDOP 2, SQL Server 2022 Developer giới hạn 3.456 MB. Mỗi đường 3 cặp mồi, 100 cặp AB/BA. S và L là hai bộ lịch sử 365 ngày ở phần ngày 01/01. L có thêm 2.500 SKU Flash Sale. Cặp A/B là hai thủ tục tên riêng cùng DB. Đo execute và fetch đủ qua ODBC, chênh lệch DMV cùng session kể cả SPID, xem actual plan riêng. Mỗi GET qua Caddy gọi cùng API, thay lựa chọn thủ tục qua một bit ở lab trước khi bấm giờ. Đăng nhập thật vào DB thử, cố định giờ báo cáo 23:59:59 ngày 31/12/2026 GMT+7. Thời gian tính đến khi nhận hết body. Phân vị theo hạng gần nhất.

| Bộ | Đọc logic | CPU ms | Trang tempdb user | Grant cao nhất KiB | SQL p50 / 95 / 99 ms |
|---|---:|---:|---:|---:|---|
| S · 10.000 SKU | 1.352 → 316 | 41 → 40 | 280 → 8 | 7.832 → 7.832 | 43,47 / 48,45 / 61,42 → 43,01 / 47,02 / 54,62 |
| L · 50.000 SKU | 4.999 → 1.300 | 425 → 267 | 1.056 → 8 | 25.656 → 23.008 | 371,64 / 582,89 / 623,69 → 269,31 / 290,06 / 307,14 |

Đọc, CPU và trang cấp phát là trung vị. Tempdb nội bộ 0 ở trung vị hai bên, không có spill trong kế hoạch lấy riêng. Đọc giảm 76,6% và 74,0% so với phiên bản đã phân trang. Kiểm từng dòng theo thứ tự và đủ tổng, gồm toàn tập S 149.901 cuốn trị giá 2.998.020.000 đồng và L 749.986 cuốn trị giá 14.999.720.000 đồng. Thử thêm kích thước 1/100, trang 12, trang vượt cuối, trạng thái low/out, tiếng Việt, lọc mã và không có kết quả. JSON trùng từng cặp. Kiểm thêm dữ liệu biểu đồ và tệp Excel lọc K23. SHA-256 của sheet1.xml và sharedStrings.xml trùng từng cặp trên mỗi bộ.

Biến thể đầu giữ cả chuỗi ngoài trang trong MAX. S giảm đọc 1.352,5 → 316 nhưng p95 HTTP tăng 103,51 → 112,71 ms. L p95 HTTP giảm 609,65 → 322,33 ms. Loại biến thể này, đo riêng phiên bản xử lý chuỗi nêu trên.

| HTTP qua Caddy | Cặp | Byte mỗi trang | p50 / p95 / p99 (ms) trước → sau |
|---|---:|---:|---|
| S | 100 | 3.425 | 54,88 / 74,16 / 81,76 → 54,07 / 77,22 / 111,84 |
| L | 100 | 3.427 | 365,53 / 599,11 / 683,66 → 231,43 / 252,33 / 274,81 |
| S chạy lại riêng | 400 | 3.425 | 59,18 / 80,34 / 97,21 → 58,53 / 75,72 / 86,31 |

Trên L p95 giảm 57,9% nhưng vẫn trượt 250 ms. Trên S, 100 cặp đầu tăng p95 3,06 ms và p99 30,08 ms nên thử riêng thêm 400 cặp sau khi các tác vụ khác dừng. Lượt mới giảm lần lượt 4,62 và 10,90 ms. Không gộp hai lượt. Bootstrap 4.000 lần lấy lại theo cặp trên 400 mẫu, khoảng 95% của chênh p95 là −9,43 đến −1,01 ms, của p99 là −53,81 đến +4,64 ms. Chưa đủ cơ sở kết luận p99 trên S ổn định. Khoảng này chưa điều chỉnh tự tương quan. Giữ thay đổi trên nhánh duyệt để kiểm tiếp tải cạnh tranh và chưa đề xuất phát hành.

### Lịch sử một triệu hóa đơn

Thử trên DB hoàn toàn mới tạo từ SQL của bản đang xét. 50.000 SKU, 50.000 phiếu nhập, 1.000.000 hóa đơn, 100.000 đơn Shop, 365 ngày. Phân bố SKU như lượt L với phép nhân dùng BIGINT. Một lần mỗi thủ tục, 30 dòng đầu, cùng điều kiện ngày 01/01–31/12/2026 cho hai sổ kỳ. Lượt đơn gồm chi phí biên dịch có thể phát sinh. Chỉ dùng thăm dò quy mô và kiểm tổng. Không phải A/B hoặc phân vị.

| Đường SQL | ms | Đọc logic | CPU ms | Trang tempdb user / nội bộ |
|---|---:|---:|---:|---:|
| Tồn | 476,97 | 4.638 | 466 | 16 / 0 |
| Nhập–xuất–tồn | 3.083,20 | 33.517 | 3.795 | 1.848 / 0 |
| Chi tiết bán | 15.376,45 | 4.356.641 | 18.482 | 31.640 / 1.144 |

Tồn đầu 801.527 + nhập 1.948.459 − xuất 2.000.000 = tồn cuối 749.986 cuốn, đúng với tồn kho. Sổ bán 1.100.000 dòng, 2.100.000 cuốn, tiền hàng 105.000.000.000 đồng, giảm 2.000.000 đồng, ròng 104.998.000.000 đồng. Ưu tiên tiếp theo là gom chi tiết một lần theo hóa đơn trong phạm vi báo cáo, giữ đúng làm tròn mỗi hóa đơn và thử cả kỳ hẹp. Chưa có thử tải dài trên DB này.

### Tải hỗn hợp qua Caddy trong 15 phút

**Chưa đạt** p95 < 250 ms và p99 < 500 ms. Đo riêng trên mã API, web và ba thủ tục báo cáo tại `d496388` trước khi thử thay đổi mới. Không so trực tiếp với #43 vì đã đổi dữ liệu, trang thật, nhịp gửi và kết nối. Cấu hình lab L như bên dưới, SQL Server Developer 2022 lắng nghe loopback, 50.000 SKU, 100.000 hóa đơn, 10.000 đơn Shop, 2.500 SKU có Flash Sale 10%. Build cả hai SPA. Caddy 2.11.2 trên HTTP loopback, một worker Uvicorn, ODBC 18, phiên nhân viên mã hóa trong SQL. Không có nhà cung cấp thật.

Bốn luồng đọc song song, mỗi luồng chờ phản hồi rồi nghỉ. Một luồng luân phiên hai HTML cách 0,5 giây, một luồng đọc hồ sơ cách 0,75 giây, tồn trang đầu 30 dòng cách 3 giây và 24 thẻ Flash Sale cách 6 giây. Dùng chung một phiên đã đăng nhập, keep-alive, timeout 5 giây, kiểm mã và nội dung, phân vị hạng gần nhất tính đến khi nhận hết body. Một URL chi tiết sản phẩm dùng mã thô trả 404 khi mồi nên bị loại trước lần tính giờ. Bài này không mô phỏng 128 kết nối đến cùng lúc, thao tác ghi hay thời gian trình duyệt dựng trang.

| Đường đo | Lượt đúng | p50 / p95 / p99 (ms) |
|---|---:|---:|
| Hỗn hợp | 3.342/3.342 | 5,53 / 504,88 / 1.112,64 |
| Chỉ API | 1.557/1.557 | 25,19 / 917,58 / 1.197,18 |
| Tồn kho | 264 | 391,70 / 634,14 / 783,56 |
| Danh mục Flash Sale | 129 | 943,04 / 1.274,37 / 1.453,97 |
| Hồ sơ đăng nhập | 1.164 | 22,97 / 36,35 / 53,60 |
| HTML Admin | 893 | 2,73 / 5,85 / 11,45 |
| HTML Shop | 892 | 2,73 / 5,93 / 12,24 |

Không có timeout trong cửa sổ đo. Khoảng 3,71 phản hồi/s theo nhịp đã đặt. Lấy mẫu mỗi giây, CPU p95 của API, Caddy và tiến trình SQL có RSS lớn nhất lần lượt 3%, 1% và 108,8% theo đơn vị một lõi. RSS đỉnh lần lượt 80.448, 69.984 và 1.060.348 KiB. SQL có tối đa 5 phiên người dùng ngoài kết nối quan sát, trong đó tối đa 2 ở trạng thái running. ODBC bật pooling, chưa đo tỉ lệ tái sử dụng kết nối. Vòng lặp API lấy mẫu 100 ms kể cả mồi, p95/p99 trễ 1,28/2,91 ms, cực đại 118,81 ms. AnyIO dùng tối đa 3/40 token quan sát được. Không suy ra nguyên nhân sự cố thật hoặc đổi số worker từ các mẫu này.

### Những phương án đã loại

Thăm dò 365 ngày, trang đầu 30 dòng, một cặp mồi rồi ba cặp AB/BA. Thử giữ các dòng trong trang và gom các dòng khác thành một nhóm. Trong lượt lấy kế hoạch riêng trên L, sổ bán có một spill, grant cao nhất 78.112 → 90.848 KiB. Trung vị 511.016 → 499.286 lượt đọc và 1.450 → 2.049 ms. Kế hoạch A thực hiện 100.000 lần tra chi tiết hóa đơn. Nhập–xuất–tồn giảm 7.840 → 3.402 lượt đọc nhưng CPU trung vị 990 → 1.041 ms và grant 32.008 → 44.352 KiB. Trên S chỉ giảm 45.741 → 44.629 lượt đọc. Loại cả hai, không thay view chung, chỉ mục hoặc khóa. Chưa đạt yêu cầu cho hai báo cáo này.

### Biên tích hợp và ảnh

- Thêm kiểm thử ở `tests/test_ghn.py` cho trường hợp đối tác giả đã ghi nhận đơn rồi phản hồi 429, 503 hoặc mất phản hồi. Mỗi ca gọi một POST tạo và một GET tra theo mã yêu cầu, kiểm mã vận đơn và COD. Kiểm thử gọi rõ bước tra cứu, không khẳng định UI tự đối soát. VNPay tạo URL chuyển hướng và nhận IPN. Không tự gửi lại POST thanh toán khi chưa xác minh trạng thái.
- Đổi nội dung tệp cùng kích thước trong thư mục tạm và giữ nguyên tên, mtime, ctime quan sát bằng stat giả lập. Qua GET `/api/v1/products/images/revision`, cả sáu mốc 2–12 giây đều giữ phiên bản cũ. Đổi mốc thư mục sau khi ghi làm phiên bản đổi ở GET tiếp theo. Với công cụ ghi ngoài ứng dụng, cập nhật mtime thư mục sau khi thay tệp thành công hoặc phát tín hiệu thay đổi rõ ràng. Khi mọi thuộc tính quan sát đều bất biến, không đảm bảo phát hiện trong 12 giây. Không băm lại toàn bộ tệp mỗi 2 giây.

### Tab, tự làm mới và giao dịch cạnh tranh

- Chromium Headless 156, bản build thật qua Caddy, một worker, 25 phiên đăng nhập SQL độc lập của cùng tài khoản quản lý. Mở dần bốn tab mỗi phiên, tải biểu đồ rồi bấm **Bảng chi tiết**. Trên DB thử 100 SKU, trên 100.000 hóa đơn, cả 100 tab cùng hiển thị, đều nhận thông điệp SSE và làm mới với X-Report-Refresh. Trong cửa sổ quan sát có 152/152 GET nền thành công, 30 dòng/trang, p50/95/99 từ Request Timing là 17,29 / 79,42 / 130,57 ms. Ngắt mạng một context 1,8 giây, kiểm tab đầu nhận thông điệp trên kết nối mới. Chưa đo 100 người độc lập hoặc 100 tab cùng khởi phát trên 50.000 SKU.
- Hai DB ghi riêng cùng trạng thái từ lượt IPN ngày trước. Mỗi lần hai kết nối quản lý chờ nhau trước khi mua cùng mã còn đủ hàng. Mồi 5 cặp mỗi DB, luân phiên 50 vòng, 100 mẫu ghi mỗi bên. Từ execute sp_TaoHoaDon đến commit. Cả hai có cùng 110 mã phân biệt tính cả mồi, tăng 5.500.000 đồng, giảm đúng 110 tồn thực và khả dụng. p50/95/99 là 92,80 / 153,06 / 172,93 → 134,19 / 156,55 / 217,00 ms. **p95 +2,28% nằm trong giới hạn +5%, p99 tăng 25,5%.**
- XE thu 880 sự kiện khóa APPLICATION đúng bốn session, không bị cắt hoặc rớt, không thấy 1205/1222. Hai khóa lồng nhau mỗi giao dịch, khoảng từ lấy khóa đầu đến nhả khóa cuối p50/95/99 là 75 / 88 / 92 → 75 / 90 / 142 ms. Chưa đạt giảm 50%. Không đổi logic ghi, thứ tự khóa hoặc cấp mã. A/B chỉ khác thủ tục đọc tồn trên hai DB ghi cũ. Không quy chênh lệch thời gian ghi cho thay đổi đọc.
- Hai bài trên dùng phương án tồn đầu tiên trước khi rút gọn xử lý chuỗi. Kết quả không xác nhận tải hỗn hợp ở phiên bản chốt. Máy Linux chưa kiểm launcher Windows.

### Nháp POS 50.000 SKU

Thử gửi tên thuộc tính một lần kèm các hàng giá trị trong lab. Cùng fixture TestClient giả lập quầy như lượt trước, bốn đợt mỗi bên theo ABBAABBA, mồi một lần mỗi đợt rồi đo năm lần. Kiểm sau giải mã tất cả 50.000 sản phẩm, thêm mã cuối, rời quầy, mở lại, xóa mã và bỏ nháp. Mỗi bên 20 mẫu. Chưa có thời gian truy vấn SQL, nén HTTP hay giải mã trên máy thu ngân trong số đo này.

| Chỉ số | Định dạng hiện hành | Thử nghiệm |
|---|---:|---:|
| Byte mở nháp | 6.278.413 | 3.278.492 |
| Mở p50 / p95 / p99 (ms) | 285,50 / 349,26 / 359,01 | 234,79 / 283,91 / 286,38 |
| Khôi phục (ms) | 273,16 / 341,83 / 348,32 | 225,09 / 302,22 / 310,01 |
| Thêm mã (ms) | 3,84 / 6,89 / 7,20 | 4,04 / 13,06 / 17,57 |
| RSS đỉnh tiến trình thử (KiB) | 246.248 | 176.168 |

**Giữ giao thức cũ.** Kích thước giảm 47,8% nhưng p95 thêm mã tăng, chưa chứng minh an toàn khi ghép máy khác phiên bản. RSS gồm cả client thử. Dữ liệu mô phỏng có tám trường, dữ liệu thật của repository có thể có 16. Cần thử tra cứu theo nhu cầu với ràng buộc mã trùng, ISBN, mã vạch và kiểm tra tồn ngay khi thêm cũng như lúc lưu.

Kiểm riêng bản build Admin hiện hành trên Chromium 156 với API mô phỏng, bốn trang mới. Cả bốn tìm và thêm SP50000, bỏ khỏi giỏ, chuyển F2 và nhận lại đúng mã từ barcode 150000. Từ thao tác mở đến ô tìm hiện ra 727–1.128 ms, tìm và thêm 145–233 ms, quét 32–63 ms. Giá trị lớn nhất theo interactionId từ Event Timing trên từng trang là 56, 40, 32, 32 ms. Đây là tín hiệu trong lab, chưa có phân bố INP của người dùng hoặc camera thật. Máy có lượt A/B HTTP L thứ nhất đang chạy, có thể gây nhiễu.

### Kiểm đúng và quay lui

- SQL Server 2022 Developer 16.0.4335.5 độc lập, ODBC 18. Chạy 6 bài chọn lọc trong `tests/sqlserver_integration.py`. Bao gồm kiểm trang đầu mới với tên trùng, giá vốn 100,25, lọc hết hàng/sắp hết/trống, kích thước 1/3/7/100. Đối chiếu với toàn tập, kiểm doanh số hỗn hợp và giờ Việt Nam, quyền, checkout cạnh tranh với POS, hủy, giữ hàng và IPN giả lập. Không có sự kiện 1205/1222 trên instance này. Lượt đầu chạy harness riêng mở kết nối trước khi tắt pooling, làm sót transaction và EXECUTE AS. Đã tắt pooling trước kết nối đầu trong bộ thử, chạy lại trên instance mới đạt 6/6. Không chỉnh cấu hình pool trong ứng dụng.
- Sinh bằng `python scripts/export_report_update.py`, kiểm trùng từng byte với bản đã thử bằng SHA-256 `d6c4d0524361a993eb8729efa2f2a7811a1e5f989968be00d556f32180ba64fd`. Dùng bản sao cấu trúc độc lập tạo từ `d496388`, marker BookHub.TimeZone +07:00. Sau cập nhật, trong 26 định nghĩa chỉ nội dung thủ tục tồn thay đổi sau khi loại chú thích đầu. 822 dòng quyền đối tượng/cột trùng. 120 lượt đọc trang một dòng đồng thời với 120 cập nhật thay đổi tồn một SKU giữa 10 và 11, quan sát cả hai trạng thái. Mỗi lần, tổng số lượng và giá trị toàn tập bằng dòng hiển thị cộng SKU còn lại. Không khẳng định nhiều GET thấy cùng ảnh chụp dữ liệu.
- Ghi một hóa đơn sau cập nhật. Sinh lại định nghĩa từ SQL của `d496388` rồi chạy trên cùng bản sao, 26 định nghĩa và quyền trở lại như ban đầu. Vẫn còn hóa đơn 200 đồng và tồn 10. Khi xét triển khai phải xác minh nền thực, quyền, marker và bản quy đổi giờ. Nếu hệ thống còn ở `32a327e`, lấy bản quay lui từ chính nền đó và kiểm lại độc lập. Không chạy bộ cài trên DB hiện hữu, không khôi phục đè giao dịch. Chưa merge hoặc triển khai.
- Kiểm thử cục bộ `python -m unittest discover -s tests` đạt 709 bài, `python -m unittest backend.test_product_image_upload` đạt 17. Build Admin và Shop thành công. Bộ tích hợp chọn lọc chạy riêng, không xem kết quả CI của SHA cũ là bằng chứng cho mã mới.

### Đọc lại số liệu danh mục của lượt trước

Lượt đảo A/B tách riêng ghi trong mô tả PR tại `d496388`, khớp từng trang. Tìm K3456 trên S, 10 cặp, p50 497 → 302 ms, p95 1.040 → 925 ms, đọc 87.319 → 19.815. Trang đầu L, 12 cặp, p50 8.377 → 3.077 ms, p95 9.885 → 8.946 ms và đọc 436.740 → 99.236. Grant 166.008 → 207.360 KiB, không spill. Khác hướng với p95 và grant của lượt 5 cặp ở phần cũ, chưa ổn định.

---

## Phụ lục lưu trữ · PR #44 tại d496388 ngày 01/01/2027

### BookHub Online · Kiểm chứng sau khi gộp #43

[PR #44](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/pull/44) · Nền `main@32a327e` · Lab ngày 01/01/2027 GMT+7 · Một worker. Chưa triển khai.

**Dự báo và cảnh báo giảm trên 80% lượt đọc logic ở cả hai bộ dữ liệu.** Kết quả chỉ áp dụng cho các truy vấn ghi trong bảng. Ba báo cáo phân trang của #43 vẫn chưa qua ngưỡng giảm 30%. Báo cáo theo từng thay đổi, kết quả chạy lại và trạng thái CI được liên kết trong PR. Thời gian phản hồi còn biến động và có trường hợp chậm hơn.

## Lịch sử 365 ngày và chi phí SQL

SQL Server 2022 Developer 16.0.4335.5, ODBC 18.7, pyodbc 5.5, Python 3.12, FastAPI 0.141.1. SQL nghe riêng trên loopback, bộ nhớ giới hạn 3.456 MB, MAXDOP 2 cho hai DB đọc trong lab. Không đề xuất đổi cấu hình máy chạy thật. Tài nguyên máy dùng chung. Một số lượt trùng với kiểm thử Python.

- S gồm 10.000 SKU, 20.000 hóa đơn, 2.000 đơn giao thành công. L gồm 50.000 SKU, 100.000 hóa đơn, 10.000 đơn giao thành công. Tạo mới từ script, chỉ dùng dữ liệu tổng hợp. Công thức cố định dồn 60% lượt chọn vào 5% mã đầu, 10% mã thuộc nhóm đôi. Mỗi SKU có một phiếu nhập cách ngày chốt 0–539 ngày. POS có 1–3 cuốn mỗi hóa đơn. Đơn Shop có COD đã thu hoặc chờ thu, giảm giá 20. Chưa mô phỏng đầy đủ giỏ nhiều dòng, hoàn trả, thay vận đơn và chiến dịch khuyến mãi trong tải lớn.
- `d63d385`, `database/script.sql` từ dòng 7180. Chỉ trong `fn_BanRongSanPham`, xếp vận đơn theo từng đơn bằng `NGAYTAO DESC, MAVD DESC` rồi xét trạng thái và khoảng ngày nửa mở. Giữ nguyên view dùng chung. Kế hoạch cũ thực thi Index Spool 2.000 hoặc 10.000 lần. Kế hoạch mới bỏ thao tác này, đồng thời tăng mức cấp bộ nhớ ở một số ca. Không thêm index, quyền hoặc thay transaction.
- `tests/sqlserver_integration.py` từ dòng 1983 ở mốc này kiểm cùng thời điểm, vận đơn chèn muộn có ngày tạo cũ, giao lúc 23:59:59.999 và 00:00 hôm sau qua thủ tục theo giờ. CI ở `d63d385` qua 60 bài tích hợp SQL và 22 bài cấu trúc, gồm kiểm quyền.
- Cài hai bộ định nghĩa A/B mang tên riêng trên cùng dữ liệu và đảo thứ tự mỗi cặp. Ngày chốt 31/12/2026 GMT+7, lịch sử 90 ngày, dự trữ 7 ngày, dự phòng 2, tuổi tồn 90. Đối chiếu tất cả các dòng sau sắp xếp ở cặp mồi đầu. Đo execute và fetch hết qua ODBC. Login quản lý gọi thủ tục, login Shop chỉ đọc danh mục. Tài khoản thiết lập lab dùng cho SELECT trực tiếp hàm nội bộ và xem kế hoạch. Không cấp quyền đọc hàm mới cho ứng dụng.
- S mồi 3 cặp rồi 20 cặp, L mồi 1 cặp rồi 6 cặp. Các phân vị là hạng gần nhất theo ms, p99 trùng cực đại khi dưới 100 mẫu. Lượt đọc và CPU là trung vị chênh lệch DMV theo session, gồm cả truy vấn SPID kiểm tra. Cột tempdb là trang nội bộ 8 KiB cấp phát theo session, không phải dung lượng đỉnh. Trang đối tượng người dùng bằng 0. Chạy riêng STATISTICS XML/IO/TIME để lấy grant KiB và spill. Cả bốn cặp kế hoạch dưới đây không ghi nhận spill.

| Bộ và đường đọc | Dòng | p50 / p95 / p99 A → B | Đọc logic A → B | CPU ms | Trang tempdb | Grant KiB |
|---|---:|---|---:|---:|---:|---:|
| S · fn_KeHoachNhapHang | 10.000 | 646 / 1.024 / 1.037 → 579 / 809 / 842 | 8.907 → 718 | 607 → 559 | 16 → 0 | 3.872 → 7.968 |
| S · sp_CanhBaoTonKho | 8.100 | 288 / 799 / 859 → 297 / 1.008 / 1.059 | 9.530 → 1.344 | 277 → 287 | 16 → 0 | 8.088 → 9.776 |
| L · fn_KeHoachNhapHang | 50.000 | 1.311 / 1.855 / 1.855 → 1.305 / 1.927 / 1.927 | 44.865 → 3.576 | 1.194 → 1.249 | 120 → 0 | 16.352 → 17.280 |
| L · sp_CanhBaoTonKho | 40.791 | 4.024 / 5.479 / 5.479 → 4.926 / 5.848 / 5.848 | 51.142 → 10.054 | 3.148 → 3.985 | 120 → 0 | 25.424 → 34.496 |

**Giới hạn**. Với S, p95 dự báo giảm 21% nhưng cảnh báo tăng 26%. Với L, p95 hai đường tăng 3,9% và 6,7%. Lượt thăm dò trước đó trên L cũng ghi nhận p95 tăng (4 cặp, 4.756 → 7.132 và 4.577 → 5.025 ms). Không suy từ giảm IO ra cải thiện độ trễ. Cần kiểm tra CPU và cấp bộ nhớ khi đọc đồng thời trên máy đích trước khi chọn triển khai SQL.

Trên S, thử thêm cảnh báo 1/365 ngày (4 cặp mỗi kỳ, 8.028/8.219 dòng), đọc lần lượt 9.526 → 1.343 và 9.530 → 1.344. Đề xuất nhập 90 ngày (5 cặp, 738 dòng) đọc 8.904 → 718, p95 255 → 184 ms.

## Phản hồi cảnh báo

`7ac68db`, `backend/routes/common.py` từ 9 và `backend/routes/overview.py` từ 212. Tạo JSON một lượt cho từ điển trả về, ủy quyền kiểu đặc biệt cho bộ mã hóa FastAPI, không lưu cache. Chỉ dùng ở đường trả dữ liệu đã chọn rõ từng trường. Giữ nguyên phân quyền và cách tính theo ngày Việt Nam.

TestClient trong tiến trình, xác thực giả lập, login quản lý và hai thủ tục SQL thật. Cố định đồng hồ router lúc 23:59:59 ngày chốt. GET `/api/v1/overview/stock-alerts?history=90&coverage=7&reserve=2&age=90`, mồi 2 rồi 20 cặp, đo đến khi nhận hết body. Đối chiếu JSON đã giải mã, kể cả thứ tự và chuỗi theo giờ. Không tính Caddy, TLS hay kết xuất trình duyệt.

- Chỉ đổi SQL, 8.078 mục, 1.715.768 byte. p50/95/99 từ 673 / 2.085 / 2.176 thành 671 / 2.261 / 2.686 ms.
- Tách riêng API với repository giả lập trả 8.078 dòng cố định, 1.694.326 byte, 20 cặp. p50/95/99 từ 1.133 / 1.992 / 2.227 thành 241 / 475 / 606 ms, p95 CPU tiến trình 1.980 → 466 ms.
- Kết hợp SQL và JSON trong một lượt A/B mới, 40/40 GET khớp, cùng 1.715.768 byte. p50/95/99 từ 565 / 683 / 1.098 thành 443 / 593 / 1.036 ms. p95 giảm 13,2%. Tốc độ tuần tự tính theo thời gian GET từ 1,65 lên 2,11 lượt/s. Chỉ so trong từng lượt vì tải nền khác nhau.

## Danh mục Shop

`03882e1`, `backend/storefront_catalog.py` dòng 337 và 369–394. Xếp các phiên bản theo cùng tiêu chí rồi gom mỗi nhóm thành một dòng. Các trường giá và ưu đãi lấy cùng phiên bản đứng đầu. Giữ quy tắc cộng tồn, giá cao nhất và lọc từ khóa trên nhóm. Kiểm chi tiết giá trong `tests/sqlserver_integration.py` từ 1463. Không cache kết quả tìm kiếm.

Dùng login Shop, 24 thẻ/trang, mồi một cặp, đối chiếu đúng thứ tự ở cặp mồi. Đo SQL cùng fetch toàn trang, không gồm HTTP. Trang đầu S và L không có spill, trang tempdb cả hai loại bằng 0 tại điểm quan sát. Bộ nhớ cấp trên S từ 56.752 xuống 33.392 KiB, trên L từ 166.008 xuống 122.664 KiB.

| Ca | n | Lượt đọc | p50 / p95 / p99 A → B, ms | CPU trung vị, ms |
|---|---:|---:|---|---:|
| S · đầu trang | 10 | 88.277 → 20.773 | 773 / 1.963 / 1.963 → 670 / 2.061 / 2.061 | 1.044 → 1.042 |
| S · offset 9.000 | 5 | 88.277 → 20.773 | 641 / 1.792 / 1.792 → 523 / 1.810 / 1.810 | 632 → 512 |
| S · K3456, 1 dòng | 5 | 87.319 → 19.815 | 421 / 1.049 / 1.049 → 982 / 1.084 / 1.084 | 416 → 961 |
| L · đầu trang | 5 | 436.740 → 99.236 | 4.190 / 4.793 / 4.793 → 4.191 / 7.598 / 7.598 | 4.181 → 4.092 |

**Đạt về lượt đọc, chưa đạt về p95**. Mẫu L nhỏ, thời gian B từ 2.770 tới 7.598 ms. Cần kiểm riêng trước khi phát hành, nhất là tìm mã hiếm và danh mục lớn. Đối chiếu thêm còn hàng, thứ tự tên, giá tối thiểu và bán chạy. Hai bộ lọc ưu đãi cùng trả rỗng nên chưa chứng minh được hành vi khi có chiến dịch thật trong dữ liệu lớn.

Đã loại thử nghiệm đổi view giao hàng dùng chung cùng cách lấy thành viên nhóm (578.530 lượt đọc và 8 spill trên S, p50 tăng từ 1.061 lên 41.654 ms). Thử rút gọn khóa sắp xếp mã giảm p95 ở trang đầu S nhưng giữ nguyên 88.277 lượt đọc và làm p95 trang sâu tăng từ 2.351 lên 4.727 ms. Cả hai phương án không được đưa vào PR.

Các mẫu ít lượt chỉ có giá trị thăm dò. Khi xét phát hành, đối chiếu thêm lượt chạy riêng cho tìm kiếm trên S và trang đầu trên L trong mô tả PR và gói bằng chứng.

## Ghi POS và giữ khóa

- Hai DB mới từ `32a327e` và `d63d385`. Mỗi DB có 100.000 hóa đơn, 100 SKU, 100 đơn online hết hạn. Luân phiên thứ tự, mồi 5 rồi đo 100 lần mỗi bên. Login admin thực thi `sp_TaoHoaDon` đến commit, 5 mã × 50.000 đồng. Đủ dãy HD100001–HD100105, cùng tổng 5.026.250.000 đồng, cùng 3.895 cuốn mỗi mã đã bán. p50/95/99 là 205 / 415 / 481 → 94 / 304 / 433 ms. Năng suất tính riêng thời gian lệnh 4,78 → 6,21 giao dịch/s. **Đạt giới hạn +5% cho mẫu này**. Thủ tục ghi không đổi và độ phân tán lớn. Chưa thể quy mức chênh cho tối ưu hay mở rộng kết luận ra checkout, hủy, hoàn, cấp mã dưới tải song song.
- Kiểm riêng thay đổi đã gộp trước đây. So hàm quét hết hạn từ `025d6fa` với bản hiện hành trên cùng helper và schema tương ứng của hai DB lab. Login `bookhub_online_api`. Extended Events lọc đúng hai session và khóa APPLICATION. Ghép 176 sự kiện lấy/nhả, không mất sự kiện. Đo từ khi lấy được khóa đến khi nhả, loại thời gian chờ. Mồi 2 rồi 20 cặp mỗi cỡ lô. Lô rỗng p50/95/99 là 5 / 16 / 18 → 5 / 7 / 7 ms. Lô 100 là 489 / 1.898 / 2.389 → 38 / 85 / 94 ms. **p95 giảm 56% và 95,5%** trong lab không tranh chấp. Đối chiếu số đơn, trạng thái thanh toán, giữ hàng và đếm lịch sử sau mỗi lần. Chưa có phân bố lỗi 1205/1222 dưới tải.
- VNPay giả lập trên hai DB sau loạt POS. Mỗi DB dùng thu ngân trong ca và tài khoản Shop để xử lý 20 giao dịch. Mỗi giao dịch thử sai tiền (04), sai chữ ký (97), IPN hợp lệ (00) rồi lặp hai lần như khi mất xác nhận (02, 02). Cả 40 giao dịch chỉ tạo một hóa đơn mỗi giao dịch, giảm đúng một đơn vị, một thanh toán thành công. Từng DB từ 100.105 lên 100.125 hóa đơn, tồn và khả dụng 3.895 → 3.875. Mô phỏng tại hàm xử lý, không có kết nối cổng thật.

## Nháp POS và GHN

`75617c9` và `7ac68db`, `backend/routes/invoices.py` từ 164, `invoice_drafts.py` từ 193. Chuyển tạo JSON của mở, ghép và khôi phục nháp sang thread pool sau khi kiểm quyền và chốt trạng thái. Không lưu danh sách giá hay quyền vào cache dùng chung. Kiểm kiểu số, ngày và tiếng Việt.

TestClient với dịch vụ quầy và xác thực mô phỏng, 4 đợt AB/BA xen kẽ. Mỗi đợt bỏ lần đầu. Mở nháp, thêm một mã ở cuối danh mục, rời, khôi phục, kiểm mặt hàng và toàn bộ tra cứu, rời và bỏ nháp. Có tải khác trên máy. Đây là thời gian API, chưa gồm SQL tra cứu, camera hoặc thao tác trình duyệt.

| SKU | n/bản | Byte khi mở | Mở p50/95/99 A → B, ms | Khôi phục p50/95/99 A → B, ms | Thêm mã p95 | RSS đỉnh KiB A → B |
|---:|---:|---:|---|---|---:|---:|
| 500 | 20 | 61.409 | 17 / 114 / 165 → 12 / 45 / 50 | 16 / 146 / 150 → 12 / 76 / 87 | 33 → 42 | 71.840 → 70.556 |
| 10.000 | 20 | 1.238.413 | 581 / 1.189 / 1.420 → 140 / 439 / 446 | 614 / 1.487 / 1.958 → 172 / 426 / 455 | 33 → 38 | 110.444 → 110.180 |
| 50.000 | 8 | 6.278.413 | 920 / 4.445 / 4.445 → 1.421 / 4.183 / 4.183 | 1.208 / 3.402 / 3.402 → 1.232 / 6.064 / 6.064 | 24 → 23 | 243.492 → 259.864 |

RSS là cực đại lũy kế tiến trình ở từng cỡ. 50.000 mã vẫn trả toàn bộ dữ liệu, p95 khôi phục và RSS xấu hơn. Chưa đạt yêu cầu ổn định ở quy mô này.

Đo lại riêng 50.000 mã khi SQL đã dừng, 4 đợt mỗi bản, bỏ lần đầu rồi 5 lần/đợt (n=20). Cùng 6.278.413 byte. Mở nháp p50/95/99 từ 855 / 1.282 / 1.768 xuống 287 / 375 / 815 ms, khôi phục từ 818 / 1.042 / 1.557 xuống 293 / 381 / 896 ms. Tốc độ mở tuần tự 1,09 → 3,07 lượt/s. p95 thêm mã 11,90 → 16,09 ms và RSS đỉnh 253.468 → 271.028 KiB. Như vậy mở và khôi phục nhanh hơn trong lượt riêng, vẫn cần giảm kích thước phản hồi và đo khi cạnh tranh CPU.

`b5376d7`, `backend/ghn.py` từ 367 và `tests/test_ghn.py` từ 105. Cùng cấu hình, địa giới và giờ thì dùng chung lần đọc đang chạy, kể cả khi lỗi. Bỏ mục đang chạy ngay sau đó, lần kế tiếp thử lại được. Giữ LRU thành công. Không tự gửi lại yêu cầu tạo vận đơn.

GHN giả lập trễ 40 ms. Mỗi trạng thái có 5 đợt × 16 yêu cầu mỗi bản. Thành công giữ 1 lần gọi/đợt, p95 54 → 43 ms. Với 429, 503 và timeout, mỗi đợt từ 16 xuống 1 lần gọi. p95 tương ứng 668 → 50, 655 → 49 và 652 → 46 ms. Xác minh lần sau lỗi gọi lại và thành công. Không suy ra độ trễ nhà cung cấp.

## Điều kiện trước khi phát hành

- P0, ảnh sản phẩm. Thử 16 yêu cầu có 1 lần quét. Ghi đè tệp thử cùng kích thước, giả lập giữ nguyên mtime, ctime và tên. Cả 6 lần kiểm cách nhau 2 giây đều không phát hiện nội dung mới. Sau tín hiệu chủ động của ứng dụng, phiên bản thay đổi. Còn thiếu cách xử lý ghi ngoài ứng dụng với thuộc tính không đổi và kiểm trên Windows. Không băm lại toàn bộ nội dung ảnh mỗi 2 giây.
- Còn mở việc kiểm tra ba báo cáo phân trang, thử 1 triệu chứng từ, biến động dữ liệu đang đọc, khuyến mãi đang hoạt động ở tải lớn, tranh chấp khi ghi và ngoại lệ giao hàng sau khi nhà cung cấp đã nhận yêu cầu. Chưa kiểm lại Caddy hỗn hợp, launcher Windows, tải liên tục 15–30 phút, pool, INP, đa thiết bị, SSE và 100 tab trình duyệt thật. Không sử dụng lượt 100 GET một phiên của báo cáo cũ làm kết quả cho 100 tab.
- Đã sinh thử bản cập nhật bằng `python scripts/export_report_update.py`. Chỉ sau phê duyệt riêng mới kiểm tra marker BookHub.TimeZone +07:00, schema, quyền, bản ghi đã quy đổi và thử trên bản sao cách ly. Không chạy script cài mới trên DB hiện hữu. Giữ một worker. Nếu sai tổng, tồn, quyền hoặc độ trễ vượt yêu cầu, dừng phát hành, bảo toàn nháp, khôi phục định nghĩa SQL và API tương thích từ `32a327e` đã thử. Không phục hồi đè giao dịch.

---

## Phụ lục lưu trữ · PR #43 đã gộp tại 32a327e

### BookHub Online · Kết quả kiểm chứng PR #43

[PR #43](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/pull/43) trên `main@f3baa2c` (đã gộp #42). Bản chốt mã để duyệt là `6fc5186`. Chưa triển khai. **Đã đối chiếu chính xác dữ liệu và Excel ở các ca bên dưới. Chưa đạt mục tiêu giảm 30% lượt đọc SQL.** Giữ một worker. Không dùng dữ liệu khách hàng hay BAK của kho mã.

## Các thay đổi cần duyệt

| Mốc Git | Đường dẫn và phạm vi |
|---|---|
| Đến `f72735f` | `database/script.sql` dòng 5953–6059, 6672 và 6986, `core/bao_cao/repository.py` từ 36, `backend/routes/reports.py` từ 419, `scripts/export_report_update.py` từ 7. Chốt tập lọc trong bảng tạm, trả tổng và trang chi tiết qua hai tập kết quả. ODBC đọc hết một dòng tổng trước khi chuyển tập. SQL giới hạn trang cho sổ bán ngày/kỳ, tồn và nhập–xuất–tồn. Excel, Toàn bộ và sắp xếp toàn cục vẫn đọc đủ. |
| Đến `f72735f` | `backend/routes/overview.py` từ 76 và `web/src/SalesOverview.tsx` đối chiếu giờ với thẻ doanh thu. Hai lần đọc vẫn có thể thấy hai trạng thái khác nhau. `web/src/reportUpdates.ts` từ 19 đặt hạn 90 giây và nhận tín hiệu hủy. Giữ nhịp 30 giây. |
| Đến `f72735f` | `backend/routes/storefront.py` từ 405 gộp giỏ theo tập có chặn tràn. `backend/routes/online_orders.py` từ 343 đọc lịch sử vận đơn sau kiểm quyền. `backend/online_order_expiry.py` từ 131 cập nhật theo lô, ghi lịch sử đúng đơn đổi trạng thái và giữ khóa giao dịch. |
| `370c310`, `e6162ea` | `tests/sqlserver_integration.py` từ 2887. Fixture PG10K từng bán 10.000 cuốn từ tồn 0 nên trigger trả 51021. Cấp 10.000 cuốn, kiểm tồn cuối 0 và 8 tổng. Thêm 100 đơn Shop cùng thời điểm, có COD, giảm giá và một đơn cũ thiếu chi tiết. Kiểm cả trang cắt qua ranh giới Shop/POS. Không thay trigger, quyền hay kiểm tồn. |
| `6fc5186` | `backend/routes/online_orders.py` từ 225, `web/src/OnlineOrdersPage.tsx` từ 439, `tests/sqlserver_integration.py` từ 2836 và `web/e2e/web-smoke.spec.ts` từ 6777. Khi chọn Toàn bộ, lấy tiếp theo cặp thời điểm và mã. Danh sách thường giảm dần theo ngày đặt, hàng chờ tăng dần theo giờ chờ. Giữ điều kiện tìm, quyền và giới hạn 100 dòng. Lượt đầu có tổng, lượt tiếp nối trả `total=null` và `has_more`. Trang đánh số vẫn dùng offset như trước. |

## A/B qua HTTP và SQL Server

Debian 13 dùng chung tài nguyên, Python 3.12, SQL Server 2022 Developer 16.0.4335.5, ODBC 18.7, loopback. Hai cơ sở dữ liệu thử mới từ script từng bản, chỉ đổi tên DB và điền mật khẩu ngẫu nhiên. Cùng 10.000 SKU, 10.000 hóa đơn hợp lệ, 1 hóa đơn hủy. Thêm 100 đơn Shop, 99 đơn có dòng hàng, mỗi đơn 2 cuốn × 50.000, giảm 10.000. Phí vận chuyển 25.000 tách riêng. Không đặt đơn hay gọi dịch vụ thật.

A = `f3baa2c`, B = `370c310`. Các commit sau chỉ thêm kiểm thử và đổi đường đọc danh sách đơn online, không sửa mã báo cáo. Mỗi bản chạy Uvicorn một worker, gọi đăng nhập nhân viên qua HTTP, dùng phiên SQL và các GET thực. Cố định đồng hồ Python của hai router lúc 23:59:59 ngày 31/12/2026 GMT+7. Mỗi đường mồi 3 cặp rồi 20 cặp A/B đảo thứ tự, keep-alive. Phân vị hạng gần nhất, ms, p99 là mẫu lớn nhất. Có Playwright chạy cùng máy. 120/120 GET tính giờ thành công và cùng JSON sau giải mã.

| Trang đầu 30 dòng | Byte toàn tập A / trang A / trang B | A p50 / p95 / p99 | B p50 / p95 / p99 | Giảm p95 |
|---|---:|---:|---:|---:|
| Chi tiết bán 10.101 | 1.526.696 / 6.529 / 6.527 | 821,08 / 1.166,10 / 1.306,65 | 455,18 / 812,32 / 872,38 | 30,34% |
| Tồn 10.000 | 937.653 / 3.773 / 3.767 | 298,13 / 710,72 / 958,53 | 236,87 / 495,68 / 599,19 | 30,26% |
| Nhập–xuất–tồn 10.000 | 818.820 / 3.543 / 3.535 | 584,70 / 884,84 / 939,34 | 387,82 / 726,29 / 812,13 | 17,92% |

Trang đầu nhỏ hơn 99% so với toàn tập. #42 đã phân trang phản hồi HTTP nên thay đổi byte giữa **hai trang** rất nhỏ. Lợi ích mới chính là giảm số dòng SQL gửi về API. Các số trên gồm đăng nhập lại SQL theo phiên và xử lý JSON, không dùng thay cho p95 của riêng truy vấn.

- Với 10.001 dòng POS, tính 10.000 dòng và 500.000.000 đồng. Với 10.101 dòng, tính 10.100 dòng, 10.198 cuốn, giảm 990.000 đồng, ròng 508.910.000 đồng. Chi tiết kỳ và cuối ngày cùng kết quả. Đã thử lọc Shop, lọc rỗng và yêu cầu trang 1, 99, 1.000.000. Kiểm toàn tập giữa hai bản, so từng trang với lát cắt và tổng toàn tập. Không gặp lại 422/400 của các lần đo bán hàng trước.
- Thêm 50.000 đồng hoàn POS và hoàn Shop 115.000 đồng gồm phí vận chuyển. Sổ 10.103 dòng tính hoàn 140.000 đồng. Thẻ ngày, sổ và tổng 24 mốc giờ bằng 508.770.000 đồng ở cả hai bản. Mốc 12 giờ âm 140.000 đồng. Tồn đầu 1.000.000, nhập 0, xuất 10.000, tồn cuối 990.000.
- Xuất qua `/api/v1/reports/{key}/export.xlsx`. SHA-256 của `sheet1.xml` và `sharedStrings.xml` trùng từng cặp ở 3 cỡ sổ bán, tồn và nhập–xuất–tồn. Chưa kiểm mọi loại báo cáo hay mọi phần tử ZIP. Chưa đo đồng thời nhiều lượt xuất và ngưỡng bộ nhớ.

### Chi phí SQL cần theo dõi

Một lượt đo nóng riêng sau hoàn, thu chênh lệch DMV theo session. Đọc actual plan trong lượt tách riêng với STATISTICS XML/IO/TIME. Query Store READ_WRITE. Các cặp A → B bên dưới là chỉ báo một lượt, không phải p95.

| SQL | Dòng trả | Đọc logic | CPU ms | Grant tối đa KB | Trang tempdb user B |
|---|---:|---:|---:|---:|---:|
| Bán | 10.103 → 31 | 23.237 → 24.612 | 376 → 173 | 15.864 → 5.144 | 528 |
| Tồn | 10.000 → 31 | 280 → 1.424 | 44 → 149 | 5.520 → 5.520 | 296 |
| Nhập–xuất–tồn | 10.000 → 31 | 428 → 1.654 | 281 → 402 | 5.840 → 4.744 | 320 |

Không có cảnh báo SpillToTempDb trong các plan đã thu. B có một hàng tổng và 30 chi tiết. Bảng tạm làm tăng chi phí đọc và cấp phát. Chưa đủ căn cứ thêm chỉ mục hoặc thay thứ tự khóa. Với kỳ 1/7/90/365 ngày trên B, `fn_BanRongSanPham` 457 lượt đọc, `fn_KeHoachNhapHang` 21.103, `sp_CanhBaoTonKho` 21.505–21.520. Dữ liệu tập trung một ngày, chưa đại diện lịch sử dài. Không áp dụng lại thử nghiệm ép hash join hoặc bỏ spool của #42.

## Đơn hàng, phiên và trình duyệt

- TestClient dùng đăng nhập và SQL thật. Với 10.000 đơn trùng mốc thời gian, thêm một mã xếp trước trang đầu. Offset 100 lặp lại mã ở ranh giới. Cách mới đi hết 100 lô, đủ 10.000 mã ban đầu đúng thứ tự. Tại 100.101 đơn kiểm đếm và bước cuối, offset 100.100 vẫn trả 422 đúng giới hạn cũ, con trỏ sau mã áp chót lấy đúng mã cuối. Chưa duyệt hết 1.002 lượt hay render 100.101 DOM. Thử SQL riêng cả hàng chờ COD, cùng mốc mili giây, chèn trước mốc, bộ lọc và tham số sai. Con trỏ không đóng băng toàn bộ tập khi trạng thái hoặc giờ chờ đổi. UI báo lỗi nếu thấy cùng mã lặp.
- Mô phỏng 1/16/50/100 GET đồng thời vào tồn trống bằng một phiên, header X-Report-Refresh. p95 lần lượt 166,01 / 422,84 / 981,56 / 6.234,08 ms. Không đổi LAST_SEEN_AT. Thu hồi phiên trả 401. Đây là một đợt mỗi cỡ, chưa thay cho 100 tab thực hoặc 100 người khác nhau.
- Tải Caddy 2.11.2, HTML mẫu 2.363 byte, API giả lập 24 dòng, HTTP/1.1 kết nối mới, timeout 5 giây, 10 × 128. Có SQL và trình duyệt chạy đồng thời. Admin 1.280/1.280 đúng, p95/p99 336,88/369,14 ms, trượt p95 250 ms. Hỗn hợp 1.280/1.280 đúng, p95/p99 2.132,82/2.525,71 ms. p95 API/Shop/Admin 2.184,72/1.954,51/2.038,62 ms. Bốn đường dẫn JS/CSS thiếu trả 404. Revision 5.000 tệp rỗng × 10 × 16 GET lạnh, 160 đúng, mỗi đợt một lần quét, p95 485,08 ms. Không dùng lượt này để suy ra nguyên nhân 502 thực tế.
- Tại `370c310` đã chạy SQL riêng 1/1, toàn bộ 58/58, Python 706 + 17, build, HTTPS và [5 workflow](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/commit/370c31007ad4837a8f401a45a9a2695308a6f39c/checks). Bản `6fc5186` đã đạt hai bài SQL chọn lọc gồm sổ hỗn hợp và con trỏ, 706 bài Python (gồm 33 bài API đã chạy riêng), 18 bài HTTPS/ảnh, build và 2 bài Playwright đơn hàng bằng Chromium 156. Xem [CI của đầu PR hiện tại](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/pull/43/checks) trước khi duyệt. Bằng chứng lab riêng gồm ab.log, sql.json, orders.log, p0.log và script đo.

## Phần còn lại và quay lui

Kết quả bàn giao cũ, không gán cho bản mới. Đã đối chiếu 7 tệp × 1.000 vòng duy nhất mỗi nhóm. IPN lặp 457/543 theo thứ tự 00/02, hủy–IPN 1.000 ca hoàn, hủy/xuất 403/597, hết hạn–IPN 562/438, cùng SKU POS/checkout 993/7, khác SKU cả hai thành công 1.000 lần, bán lại 1.000 cặp (1,201). Lượt cũ n=20 cho thấy gộp giỏ 100 mã p95 296,44 → 62,07 ms nhưng một mã 3,66 → 6,19 ms. Lịch sử 30 vận đơn 34,09 → 2,90 ms, hoàn tất 100 đơn 513,00 → 33,71 ms nhưng lô rỗng 6,05 → 10,24 ms. Chưa chứng minh p95 ghi ≤ +5% hay giảm 50% thời gian giữ khóa. Cần đo khóa thực và XE, 1205/1222, cấp mã, tra cứu và nháp POS lớn, thử lại hợp đồng GHN/VNPay giả lập khi timeout/429/5xx và mất phản hồi. Không gửi lại POST khi chưa đối soát.

Còn thiếu đo trên lịch sử 50.000 SKU và 100.000–1 triệu chứng từ bán, catalog và báo cáo khác, các ca biến động dữ liệu khi đọc, ảnh ghi đè giữ mọi metadata trong 12 giây, Windows launcher, tải liên tục 15–30 phút, bộ nhớ, pool, INP và phục hồi SSE/nháp đa thiết bị. Giữ một worker. Không dùng cache quyền để thay xác thực SQL.

Chỉ cập nhật sau phê duyệt riêng. Kiểm marker GMT+7, lịch sử đồng hồ, schema và quyền trên bản sao cô lập. Sinh script bằng `python scripts/export_report_update.py` tại đúng revision. Không dùng bộ cài mới trên DB hiện hữu. Thử SQL trước API và UI tương thích. Bảo toàn nháp trước khi dừng API. Nếu lệch số tiền, quyền, tồn hoặc tăng lỗi, quay lại API, phiên bản tĩnh, định nghĩa SQL và quyền đã kiểm thử đồng bộ. ReleaseId chỉ đổi static, không khôi phục đè giao dịch mới.

---

## Phụ lục lưu trữ · Báo cáo #42 tại thời điểm viết

[PR 42](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/pull/42) · Nhánh `perf/bookhub-025d6fa` · Nền `025d6fa2dde3a0b8978d6eb57645aa6e1e577e5b` trùng bản kiểm toán. Phạm vi là mã web, API và SQL của dự án TL. PR #42 đã được gộp tại f3baa2c. Các mốc kiểm thử dưới đây thuộc phiên #42.

## Kết luận để xét duyệt

Đạt ngưỡng trong lượt đo riêng cho Admin, tài nguyên thiếu, số lần quét ảnh và kích thước trang báo cáo. Mức trễ tĩnh còn nhạy với tải cạnh tranh. SQL có cải thiện rõ về lượt đọc ở một số truy vấn nhưng chưa đạt đồng đều. Chưa đủ căn cứ kết luận p95 ghi tăng dưới 5% hoặc mọi cặp giao dịch đều an toàn qua 1.000 vòng. Giữ một worker. Chỉ dùng máy thử riêng, SQL Server 2022 Developer và dữ liệu tổng hợp từ bộ cài cùng revision. Không mở BAK trong kho mã, không ghi lên hệ thống nhà sách, không gọi hãng vận chuyển hay cổng thanh toán thật.

| Commit GitHub | Thay đổi và vị trí kiểm tra |
|---|---|
| `07320197` | P0, Caddyfile 16–75, scripts/serve_admin.py 52–92, scripts/build_release.py 19–76, start.ps1 và start-with-caddy.ps1 từ dòng 9. Kiểm tra cổng trước thao tác thay đổi tài nguyên. Tạo hai build ở thư mục tạm, kiểm tra HTML và các tệp được dẫn, đổi tên cùng ổ đĩa, truyền một gốc phát hành cho tiến trình con. |
| `2009f4a7` | P1, backend/routes/products.py 300–365 và 569, backend/storefront_catalog.py 90, web/src/productImages.ts 10–66, BusinessPages.tsx 483 và 629, StorefrontApp.tsx 1361. Đồng bộ lần trượt cache, lấy riêng bìa và tránh PATCH lặp. |
| `2009f4a7` | P1, backend/sql_identity.py 24–68, session_store.py 201, web/src/useOverview.ts 41, reportUpdates.ts 4, ShiftsPage.tsx 279 và 404. Gộp danh tính và hồ sơ, kiểm tra lại phiên, chặn kết quả cũ. |
| `2009f4a7` | P1, backend/routes/reports.py 419, 598 và 710, core/bao_cao/repository.py 18, web/src/ReportsPage.tsx 172–277, ReportChart.tsx 199. Phân trang chi tiết và tổng toàn kỳ. |
| `2009f4a7` | P1, backend/routes/invoices.py 259, core/hoa_don/repository.py 106, backend/routes/online_orders.py 268, online_order_expiry.py 37–105, ghn.py 366 và ghn_tracking.py 55. Chọn SKU, lấy đúng trang đơn, hủy theo tập và giảm đọc GHN. |
| `84c3b98e` | P2, web/src/App.tsx 17–30, InvoicesPage.tsx 536, CustomerMessagesPage.tsx 21, StorefrontApp.tsx 765 và 1563, OnlineOrdersPage.tsx 491, SystemClock.tsx 24, bookVote.ts 57 và VoteHistory.tsx 94. Đo ở backend/app.py 292, database/connection.py 49, core/bao_cao/repository.py 30. |
| `23361558` | Đối chiếu P1 sau đo và CI. database/script.sql 7050, 7334, 8573, scripts/export_report_update.py 7–48, backend/storefront_catalog.py 380, web/src/ReportsPage.tsx 254, tests/ghn_sql.py 96, tests/test_web_reports.py 117 và web/e2e/web-smoke.spec.ts 4512–4586. |

## Phương pháp và số liệu

Máy Linux dùng chung tài nguyên giữa tiến trình thử. Các mốc là mili giây. Các lần đo không tương đương hạ tầng thực. Mỗi cặp dùng cùng dữ liệu và cùng công cụ. Dùng đồng hồ monotonic và xếp thời gian của các phản hồi hợp lệ. Tách riêng lỗi và timeout 5 giây. Chỉ so trực tiếp hai cột trong cùng hàng.

| Kịch bản | Trước | Sau | Nhận xét |
|---|---|---|---|
| Admin chạy tuần tự hai cấu hình, 10 × 128 | 1.094/1.280, 140 timeout, 46 sai mã hoặc nội dung | 1.280/1.280, 0 lỗi | 22,6 lên 1.036,1 phản hồi đúng mỗi giây |
| Admin p50 / p95 / p99 | 1.392,54 / 3.960,95 / 4.692,62 | 65,46 / 193,68 / 215,19 | Đạt 250 và 500 ở lượt ghép cặp |
| Admin khi có tác vụ khác | 1.026 đúng, 153 timeout, 101 sai, p95 3.184,45 | 1.280 đúng, p95 526,79 và p99 598,98 | Không đạt độ trễ. Lượt phụ 309,41 / 431,52 cũng trượt p95 |
| Hỗn hợp 64 API + 32 Shop + 32 Admin mỗi đợt | 1.280 đúng, p95 1.631,91 | 1.280 đúng, p95 449,49 | API danh mục dùng 24 bản ghi giả, không đo SQL |
| Bốn URL thiếu JS/CSS | Có HTML 200 | 4/4 trả 404, không HTML | Không gắn immutable cho đường dẫn thiếu |
| 5.000 ảnh, 10 × 16, cache lạnh | 78/160 đúng, 82 timeout, 16 lần quét/đợt | 160/160 đúng, 1 lần quét/đợt | p50 / p95 / p99 từ 3.805,35 / 4.913,79 / 4.998,31 xuống 88,23 / 252,34 / 270,24. p95 giảm 94,9% |
| Tồn kho 10.000 dòng, trang đầu 30 | 947.646 byte, p95 797,68 | 3.681 byte, p95 108,58 | Giảm 99,61% số byte. Cặp phụ 430,32 và 74,97 ms |
| POS, giỏ 5 SKU trên 1.017 mặt hàng bán được | p50 / p95 59,21 / 83,59 | 1,92 / 3,80 | Khớp giá, VAT và tồn của cả 5 mã |
| 100 đơn quá hạn | 402 lần gọi execute | 2 lần, gồm khóa và lô | Đếm ở biên cursor giả lập, không phải thời gian hay số câu SQL bên trong lô |
| JavaScript đầu vào Vite | Admin 549.265 byte, Shop 349.358 | Admin 287.227, Shop 350.248 | Admin giảm 47,7%, Shop tăng 890 byte. Chưa đo tổng JS tải theo từng hành trình |

### Cách tái lập

1. Dùng hai checkout riêng, không lấy tệp dữ liệu. Caddy 2.11.2 trên loopback, Uvicorn một worker, HTML tĩnh mẫu 2.363 byte, giữ định tuyến BookHub và bỏ virtual host khác trong cấu hình thử. Bản cũ qua máy chủ Python ở 12345. Mỗi kịch bản mồi 3 GET rồi chạy 10 đợt tuần tự, trong một đợt gửi đồng thời bằng aiohttp HTTP/1.1, kết nối mới, không nén. Kiểm tra cả mã và tiền tố nội dung. Các URL thiếu gồm `/assets/gone.js`, `/admin/assets/gone.css`, `/gone.js`, `/admin/gone.css`. Thử TLS riêng bằng `python -m unittest tests.caddy_https` với build thật.
2. Tạo 5.000 tệp webp rỗng trong thư mục tạm. Mỗi đợt xóa cache khi vừa sang cửa sổ 2 giây, GET `/api/v1/products/images/revision` và đọc số cache miss. Khóa chỉ trong một tiến trình. Mốc thư mục cho thay ảnh chính và băm metadata từng tệp cho ghi đè cùng tên vẫn được giữ. Không nhận biết ghi đè đồng thời giữ nguyên mọi metadata. Lấy bìa theo nhóm tối đa 100 mã đã nạp, không tải lại mô tả, giá hay xếp hạng. Tab ẩn/offline không polling. Tách thời hạn 10 giây của revision và 120 giây của cập nhật. Chưa có nhật ký delta theo từng SKU.
3. FastAPI TestClient gọi `/api/v1/reports/current_inventory?page=1&page_size=30` với quyền báo cáo giả lập. Thay kết quả _run_report bằng 10.000 dòng 12 cột, số thứ tự 0–9999, mã SP và 5 chữ số, tên Sách thử k, tồn 100, giá trị 1.500.000, giữ 2, khả dụng 98. Mồi một lượt, 10 lượt tuần tự, p95 là mẫu lớn nhất. Không gồm thời gian SQL. Cố định 10 giờ 01/01/2027 GMT+7 để so nội dung Excel qua export.xlsx. Bốn tổng lần lượt 1.000.000, 15.000.000.000, 20.000, 980.000. SHA-256 của sheet1.xml ở hai bản là `6d0c5c6f8481b09c7fdc031b263b0b400bcc9b1af233ffa3026d4a1e5039e1b8` và sharedStrings.xml là `78fad7f518caf48612c759550185900dc0813684fa01d318505ed577b8862ff5`. Khi không cố định giờ, tiêu đề in thời gian xuất khác nhau. Chưa đối chiếu nhị phân mọi loại báo cáo.
4. Khi yêu cầu trang chi tiết, API đọc ODBC theo khối 256, cộng Decimal trên toàn bộ dữ liệu trước chuyển JSON, chỉ giữ trang cần dùng và trang cuối khi dữ liệu co lại. SQL vẫn gửi toàn tập cho API. Chế độ biểu đồ ban đầu, Excel, Toàn bộ và sắp xếp tiếng Việt toàn cục vẫn lấy đủ dòng. Số byte trang chi tiết không đại diện cho lần mở biểu đồ. Cần tách dữ liệu chuỗi biểu đồ trước khi bỏ đường đọc đầy đủ.

## SQL Server và tranh chấp

Thử bằng pyodbc trên cùng CSDL thử sau kiểm thử giao dịch. Kỳ 03/12/2026–01/01/2027, ngày chốt tính đủ theo GMT+7. Dùng `SET STATISTICS XML ON`, `IO ON`, `TIME ON` trong lượt tách riêng, đọc tổng logical_reads từ chênh lệch sys.dm_exec_sessions bằng kết nối giám sát, kiểm tra Query Store ở trạng thái READ_WRITE. Thử từng định nghĩa rồi phục hồi bản nền. Không thêm chỉ mục. Chưa có dữ liệu Query Store dài hạn hoặc đồ thị khóa đại diện môi trường thật.

| Phép dò | Lượt đọc logic trung vị trước → sau | p50 ms | Phần đuôi ms | Đánh giá |
|---|---|---|---|---|
| sp_BanRongTheoGio | 7.145 → 298 | 102,94 → 98,15 | 278,00 → 126,75 | Bảng tạm theo SKU/giờ, xếp hạng sau gom. Lượt 20 mẫu trước đó có p95 262,44 → 243,33, chưa ổn định |
| vw_NhanShop | 8.542 → 122 | 396,01 → 205,37 | 658,65 → 306,85 | Tổng hợp hoàn tiền trước nối, dùng khung ROWS theo thứ tự thành viên duy nhất. Khớp 1.032 dòng |
| sp_BaoCaoBanTheoKenh | 2.093 → 80 | 71,80 → 64,23 | 98,04 → 107,17 | Gom chi tiết từng hóa đơn rồi mới làm tròn giảm giá. Lượt 20 mẫu có p95 206,40 → 64,56. Cần kiểm kỳ hẹp khi lịch sử lớn |
| Catalog 24 thẻ, nhãn mới ở cả hai bên | 12.017 → 9.001 | 527,66 → 434,05 | 641,32 → 497,26 | Chọn trang rồi ghép tác giả, thể loại, bìa. Cả 6 cách xếp trả cùng kết quả trang đầu. Giữ khóa tự nhiên và các bộ lọc trước phân trang |
| POS sau cuộc đua, 17 SKU khả dụng, giỏ 5 | 135 → 74 | 17,37 → 6,19 | 35,69 → 11,24 | 20 mẫu. Đọc riêng giá, VAT và tồn qua view, không thay kiểm tra trong sp_TaoHoaDon |

Phần đuôi SQL lấy phần tử thứ floor(0,95 × n) sau sắp tăng, với n = 12 cho ba đối tượng đầu và 8 cho catalog. Đây là chỉ báo thăm dò, chưa đủ để nghiệm thu p95. Một số phép đo chạy cùng Playwright nên có nhiễu. Đã so giá trị từng dòng giữa hai định nghĩa trên cùng dữ liệu, không suy rộng sang mọi phân bố. Bảng tạm theo giờ cần theo dõi tempdb và độ trễ khi nhiều người mở kỳ 365 ngày.

- fn_BanRongSanPham trả 1.007 SKU sau gom, 64 lần đọc, chỉ giới hạn các nhánh theo kỳ. Giữ định nghĩa và tối ưu nơi sử dụng. Chưa vật hóa dùng chung giữa dự báo và biểu đồ. Với fn_KeHoachNhapHang, ép hash join vào dữ liệu nhập tăng từ 2.383 lên 2.422 lượt đọc. sp_CanhBaoTonKho thử bỏ spool giảm từ 2.360 xuống 190 lần đọc nhưng p50 tăng từ 115,49 lên 186,62 ms. Bỏ cả hai thử nghiệm. Chưa chứng minh được phương án tốt hơn cho hai hàm và cảnh báo.
- Phân trang đơn dùng cùng bộ lọc và COUNT_BIG OVER trước khi đọc dòng hàng, thanh toán và vận đơn mới nhất. Chỉ đếm riêng khi đi quá trang cuối. Chưa đo sâu OFFSET hay catalog có tìm kiếm không dấu. Không thay quy ước mã chứng từ. Chưa có bằng chứng tách bộ cấp mã khỏi giao dịch sẽ cải thiện an toàn.
- Cùng SKU, hai kết nối admin độc lập vào sp_TaoHoaDon, hàng rào đồng bộ trước mỗi cặp. Mỗi vòng một SKU mới, tồn 2, giá 50.000, VAT 0, mua 2, trả 100.000. Sau 1.000 vòng có 1.000 mã hóa đơn khác nhau, 1.000 lỗi hết hàng 51021, 0 deadlock, 2.000 cuốn, tồn nhỏ nhất và lớn nhất đều 0, tổng chi tiết và tiền khách đưa đều 100.000.000. p95 ghi thành công xấp xỉ 33,08 ms. Không có cặp đo ghi đối chứng trước sửa nên chưa kết luận ngưỡng +5%. Đây là thử ở thủ tục thật. Bộ tích hợp riêng có cuộc đua giữa HTTP checkout và POS, IPN, hủy và xuất kho, chưa chạy 1.000 lần cho mỗi tổ hợp. Không thay thứ tự khóa khi chưa tái hiện deadlock.
- Hủy lô giữ khóa ứng dụng và khóa hàng, chọn đúng giao dịch, giải phóng giữ hàng, ghi thanh toán, trạng thái và lịch sử trong một giao dịch. Số dòng lệch sẽ rollback. Không thêm retry tạo đơn, thanh toán hoặc hủy. Cache GHN dùng khóa phân vùng, lấy dư một mã để quyết định còn trang tiếp, vẫn dừng khi nhận 429. Chưa kiểm chứng độ trễ khi hãng liên tục giới hạn, chưa đo đuôi IPN thật.
- Tổng quan giữ chu kỳ 30 giây, bảng xếp hạng và cảnh báo cùng nhịp, doanh số, đơn và kho lệch 0,6 / 1,2 / 1,8 giây. Thay bộ lọc và qua nửa đêm vẫn tải ngay. Không kéo dài phiên bằng polling. Không cache quyền SQL. Chat gộp sự kiện badge trong 150 ms, giữ SSE, tạm ngưng tác vụ định kỳ khi offline hoặc ẩn ở các màn hình liên quan.
- ASGI ghi mã yêu cầu tự sinh, mẫu đường dẫn, trạng thái, thời gian tiêu đề và khung cuối, số byte và cờ hoàn tất. Không ghi URL thô, cookie, nội dung truy vấn hoặc token. Thời gian đến khung ASGI cuối không bao gồm mạng phía người nhận. Log SQL bao phủ kết nối nhân viên và execute báo cáo, không bao phủ toàn bộ fetch. GHN đã đo timeout theo loại lỗi. Chưa có chuỗi đo pool, event-loop lag, CPU và RAM toàn hệ thống để nâng worker. Trạng thái SSE, nháp và scan chưa chia sẻ đa tiến trình.

## Kiểm thử và CI

- Chạy `python -m unittest discover -s tests` đạt 703 bài trước lần cập nhật SQL cuối. `python -m unittest backend.test_product_image_upload` đạt 17. Lượt sau gồm test_web_reports, test_sql_objects và test_storefront_online đạt 117 bài, bao gồm đọc theo khối từ API.
- `python -m unittest tests.sqlserver_integration -v` đạt 55/55 trên máy riêng ở lượt trước khi thay đổi con trỏ cuối trang GHN và ba đối tượng SQL. Chỉ chạy lệnh này trên máy SQL Server dùng một lần, với biến môi trường cho chính máy thử. Bộ thử tạo CSDL và dữ liệu riêng.
- `cd web`, `npm run build` thành công. `npm run test:e2e` và `npm run test:shop:e2e` dùng cấu hình mặc định của repo trên GitHub. Máy cục bộ chạy Chromium riêng có timeout khi chạy đồng thời SQL và unit, không dùng lượt này để kết luận đạt.
- Lượt GitHub đầu ở 84c3b98e đạt 3/5 workflow. [SQL](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/actions/runs/53109890559) yêu cầu trả mã cuối dù hết danh sách. [Admin](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/actions/runs/53109890528) đạt 133/135, còn mock trả toàn bộ 101 dòng và so URL cũ. Đã sửa kỳ vọng, giả lập trang, kiểm yêu cầu chuyển trang và giữ kích thước khi sắp xếp. Các xác nhận về trạng thái, số tiền, phiên và dữ liệu xuất vẫn giữ. Xem [Checks của PR 42](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/pull/42/checks) tại SHA mới nhất để xác nhận kết quả sau commit báo cáo.

## Triển khai có kiểm soát và quay lui

1. Trước khi duyệt, chạy lại các phép đo trên dữ liệu giả gần quy mô dự kiến, ưu tiên lịch sử dài, kiểm tra p95 ghi và các cặp giao dịch còn thiếu. Không tự áp dụng script cài mới vào hệ thống đang dùng.
2. Sao lưu và thử khôi phục trên máy riêng. Lưu định nghĩa cũ của các đối tượng SQL, quyền, mã nguồn, Caddyfile và mã phát hành. Trên CSDL thử đúng cấu trúc có GMT+7, chạy `python scripts/export_report_update.py` tại revision dự định dùng. Soát CapNhatBaoCaoVaQuay.sql vì file cập nhật cả nhóm đối tượng. Kiểm tra chọn đúng CSDL và các quyền cột của vw_NhanShop. Kiểm thử lại báo cáo và vai trò sau cập nhật.
3. Khi được duyệt, dùng quy trình README trong cửa sổ bảo trì. Kiểm tra 80/443/8000, chạy `.\start-with-caddy.ps1` và ghi lại ID. Thử readiness, đăng nhập, liên kết sâu, camera, ảnh, SSE, POS, báo cáo và hai trang. Máy thử Linux chưa chạy trực tiếp launcher Windows. Luồng có dừng và khởi động lại, không cam kết không gián đoạn.
4. Khi có lỗi, dừng tiến trình mới, phục hồi mã API và Caddyfile tương thích, khôi phục định nghĩa SQL và quyền đã lưu theo quy trình đã thử. Không phục hồi đè CSDL có phát sinh giao dịch mới. Với bản đã hỗ trợ thư mục phiên bản, dùng `.\start-with-caddy.ps1 -ReleaseId "<ID đã kiểm tra>" -SkipInstall`. Nếu quay về trước P0, dùng đúng launcher và máy chủ Admin của phiên bản cũ. Kiểm tra lại cả hai SPA và các giao dịch thử. ReleaseId chỉ đổi tài nguyên tĩnh.

