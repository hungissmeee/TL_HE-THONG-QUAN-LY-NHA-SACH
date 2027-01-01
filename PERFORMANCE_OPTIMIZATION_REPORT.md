# BookHub Online · Kết quả kiểm chứng PR #43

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

