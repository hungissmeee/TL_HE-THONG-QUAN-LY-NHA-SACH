# Kiểm chứng hiệu năng BookHub · Nhà sách Lạc Việt

[PR 42](https://github.com/hungissmeee/TL_HE-THONG-QUAN-LY-NHA-SACH/pull/42) · Nhánh `perf/bookhub-025d6fa` · Nền `025d6fa2dde3a0b8978d6eb57645aa6e1e577e5b` trùng bản kiểm toán. Phạm vi là mã web, API và SQL của dự án TL. Chưa hợp nhất hay triển khai.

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

