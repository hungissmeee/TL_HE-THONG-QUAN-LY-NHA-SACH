# Dữ liệu sản phẩm sách và nguồn đối chiếu

**Ngày chốt dữ liệu:** 16/12/2026  
**Nguồn đầu vào:** Danh sách 42 đầu sách do người dùng cung cấp.  
**Độ mở rộng:** 379 dòng sản phẩm; gồm 43 nhóm/ấn bản (tách Light Novel và Manga của Thiên sứ nhà bên).

## Quy tắc dữ liệu

- Mỗi tập đã phát hành tại Việt Nam đến ngày chốt là một dòng sản phẩm.
- Không dùng số tập đã phát hành ở Nhật thay cho số tập tại Việt Nam.
- Với đầu sách một tập hoặc sản phẩm độc lập, giữ một dòng.
- Combo được NXB bán như một SKU riêng vẫn là một dòng, đơn vị tính "bộ".
- ISBN được lưu thành 13 chữ số không có dấu gạch nối.
- Khi chỉ xác minh được ISBN, BARCODE dùng chính ISBN-13 (EAN-13 Bookland) và BARCODE_LOAI = ISBN_EAN13.
- BARCODE_LOAI = EAN13_NXB chỉ dùng khi có barcode riêng được nguồn ghi nhận.
- Không dùng mã SKU/mã sản phẩm nội bộ của NXB làm barcode.
- Ô ISBN/barcode không có nguồn đối chiếu đủ tin cậy được để trống; không tự sinh mã.
- Giá nhập, giá bán và tồn kho chưa được người dùng cung cấp nên script khởi tạo 0 cho các giá trị đó; cờ hiển thị online được bật cho danh mục đã seed. Sản phẩm mới vẫn hiển thị hết hàng và chưa thể đặt mua cho tới khi có giá bán và tồn kho thực tế.

## Thống kê định danh

| Chỉ tiêu | Số lượng |
|---|---:|
| Dòng sản phẩm | 379 |
| Có ISBN xác minh | 313 |
| Có barcode | 342 |
| Trong đó barcode riêng do nguồn ghi nhận | 62 |
| Chưa có ISBN xác minh | 66 |
| Chưa có barcode | 37 |

## Nhóm sách và phạm vi tập

| Đầu sách/ấn bản | Số tập/dòng | NXB | Ghi chú |
|---|---:|---|---|
| Cecilia & Lawrence | 13 | Kim Đồng | 13 tập đã phát hành tại Việt Nam |
| Dã ngoại thảnh thơi | 16 | Kim Đồng | Tập 16 nằm trong lịch phát hành tháng 09/2026 |
| Chu du ẩm thực tại Dị giới với kĩ năng không tưởng | 11 | Kim Đồng | Tập 11 theo danh mục series Việt Nam |
| Sui phiêu lưu ký | 8 | Kim Đồng | Series ngoại truyện riêng, 8 tập |
| Cô bạn tôi thầm thích lại quên mang kính rồi | 12 | Kim Đồng | Series hoàn thành tại Việt Nam, 12 tập |
| Nhất quỷ nhì ma, thứ ba Takagi | 20 | Kim Đồng | Boxset chính thức trọn bộ 20 tập |
| Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi | 23 | Kim Đồng | Series hoàn thành 23 tập |
| Yukari - Cô nàng mộng mơ | 5 | Kim Đồng | Series hoàn thành 5 tập |
| Tuyển tập truyện ngắn Soichiro Yamamoto - Thư Tình & Lãng Mạn (2 Tập) | 1 | Kim Đồng | SKU bán theo combo 2 tập; giữ một mã bộ |
| Mai là thứ bảy | 2 | Kim Đồng | Series hoàn thành 2 tập |
| Em gái cương thi - Kyoko | 7 | Kim Đồng | Series hoàn thành 7 tập |
| Bảng xếp hạng Quân Vương | 9 | Kim Đồng | ISBN đã đối chiếu với dữ liệu đăng ký xuất bản 1–9 |
| Thiên sứ nhà bên (Light Novel) | 10 | Kim Đồng | Tách riêng ấn bản Light Novel |
| Thiên sứ nhà bên (Manga) | 6 | Kim Đồng | Tách riêng ấn bản Manga; tập 6 có trên danh mục NXB |
| Thiên sứ nhà bên - After the rain | 2 | Kim Đồng | Manga ngoại truyện 2 tập |
| Đàn chị hay xấu hổ | 9 | Kim Đồng | Danh mục NXB đã có lựa chọn đến tập 9 |
| Blue Box | 19 | Kim Đồng | Tập 19 theo lịch phát hành tháng 08/2026 |
| Hội những người thích ở nhà | 1 | Kim Đồng | Ấn phẩm độc lập |
| Look Back | 1 | Trẻ | Ấn bản NXB Trẻ; ISBN theo ấn bản 2024 |
| Làm việc từ xa, yêu nhà hàng xóm | 1 | Kim Đồng | Ấn phẩm độc lập |
| Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu | 11 | IPM | Tập 11 được giới thiệu trong danh mục 2026 |
| Nai tơ ngơ ngác Nokotan | 6 | Kim Đồng | Tập 6 là tập mới nhất đã phát hành tại Việt Nam trong danh mục đã đối chiếu |
| Nhật kí ẩm thực của nàng hầu sành ăn | 1 | Kim Đồng | Một tập đã xác minh trong danh mục NXB |
| Hirayasumi - Những Tháng Ngày Chơi Vơi | 9 | Skybooks | Tập 9, ISBN và barcode theo trang phát hành 2026 |
| Nguyên tội của Takopi | 2 | Kim Đồng | 2 tập đã có ISBN lưu chiểu |
| Em đến cùng mưa | 7 | Kim Đồng | Tập 7 đã phát hành; tập 8 dự kiến sau ngày 16/12/2026 nên không đưa vào |
| Hoa thơm kiêu hãnh | 22 | Trẻ | Tập 22 theo danh mục NXB Trẻ |
| Nhà có 5 nàng dâu | 14 | Kim Đồng | Tập cuối 14 |
| Bocchi The Rock! | 6 | Kim Đồng | Tập 6 là tập mới nhất xác minh được |
| Frieren Pháp sư tiễn táng | 13 | Kim Đồng | Tập 13 có trong danh mục NXB 2026 |
| Tanukoi - Mùa xuân của Tanuki | 1 | Skybooks | Một tập đã phát hành/được liệt kê tại Việt Nam |
| Chàng đầu gấu và cô nàng khiếm thị | 8 | Kim Đồng | Series 8 tập |
| Những Ngày Thường Bất Ổn Của Yano | 12 | Kim Đồng | Tập 12 phát hành 30/11/2026 |
| Báo Cáo Hằng Ngày Về Đàn Chị Phù Thủy | 2 | Skybooks | Tập 2 đã được phát hành theo danh mục 2026; tập 1 có ISBN và barcode |
| 5 Giây Đếm Ngược, Phù Thủy Được Yêu | 1 | IPM | Một đầu sách độc lập trong danh mục IPM |
| Komi - Nữ Thần Sợ Giao Tiếp | 37 | Kim Đồng | Tập 37 đã phát hành tháng 11/2026 |
| Don't Like This | 1 | AMAK | Một ấn phẩm độc lập |
| Trái dấu hút nhau | 8 | Trẻ | Tập 8 theo NXB Trẻ |
| Mèo siêu đỉnh hôm nay lại buồn thinh | 8 | Kim Đồng | Tập 8 phát hành 04/12/2026 |
| Khi trai đẹp hẹn hò | 9 | Kim Đồng | Tập 9 phát hành 09/01/2026 |
| Chàng Yugami không có bạn bè | 13 | Kim Đồng | Tập 13 phát hành 07/12/2026; tập 14 dự kiến sau mốc kiểm tra |
| Hakumei và Mikochi | 8 | IPM | Tập 8 phát hành 01/12/2026; số tập cao hơn trong kế hoạch đăng ký chưa được tính là đã phát hành |
| Cô mèo bàn bên và Cậu bạn nai tơ | 4 | IPM | Tập 4 phát hành 15/12/2026 |

## Nguồn tham khảo chính

### Nguồn chính thức nhà xuất bản và lịch phát hành

- Nhà xuất bản Kim Đồng, lịch phát hành định kỳ tháng 12/2026: https://nxbkimdong.com.vn/lich-phat-hanh-sach-dinh-ky-thang-12-2026
- Nhà xuất bản Kim Đồng, lịch tháng 09/2026 (Dã ngoại thảnh thơi tập 16): https://nxbkimdong.com.vn/blogs/lich-phat-hanh-sach-dinh-ky
- Nhà xuất bản Kim Đồng, Blue Box: https://nxbkimdong.com.vn/tap-le-blue-box
- Nhà xuất bản Kim Đồng, Frieren: https://nxbkimdong.com.vn/tap-le-frieren-phap-su-tien-tang
- Nhà xuất bản Kim Đồng, Đàn chị hay xấu hổ: https://nxbkimdong.com.vn/tap-le-dan-chi-hay-xau-ho
- Nhà xuất bản Kim Đồng, Thiên sứ nhà bên Light Novel tập 10: https://nxbkimdong.com.vn/products/thien-su-nha-ben-light-novel-tap-10
- Nhà xuất bản Kim Đồng, Thiên sứ nhà bên Manga và After the rain: https://nxbkimdong.com.vn/thien-su-nha-ben
- Nhà xuất bản Kim Đồng, Combo Thư Tình & Lãng Mạn: https://nxbkimdong.com.vn/tuyen-tap-truyen-ngan-soichiro-yamamoto-thu-tinh-lang-man-2-tap-tang-kem-shikishi-1
- Nhà xuất bản Kim Đồng, Sui phiêu lưu ký: https://thegioimanga.vn/series/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-sui-phieu-luu-ky/
- Nhà xuất bản Trẻ: https://nxbtre.com.vn/
- IPM: https://ipm.vn/
- Skybooks: https://skybooks.vn/
- AMAK: https://amak.vn/

### Cơ sở dữ liệu ISBN và lưu chiểu

- Cục Xuất bản, In và Phát hành — tra cứu lưu chiểu: https://ppdvn.gov.vn/web/guest/tra-cuu-luu-chieu
- Cục Xuất bản — đăng ký xuất bản: https://ppdvn.gov.vn/web/guest/ke-hoach-xuat-ban

### Cơ sở dữ liệu series hỗ trợ đối chiếu tập

- Thế Giới Manga — Cecilia & Lawrence: https://thegioimanga.vn/series/cecilia-lawrence/
- Thế Giới Manga — Cô bạn tôi thầm thích lại quên mang kính rồi: https://thegioimanga.vn/series/co-ban-toi-tham-thich-lai-quen-mang-kinh-roi/
- Thế Giới Manga — Dã ngoại thảnh thơi: https://thegioimanga.vn/xeri/da-ngoai-thanh-thoi/
- Thế Giới Manga — Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi: https://thegioimanga.vn/series/nhat-quy-nhi-ma-thu-ba-van-la-takagi/
- Thế Giới Manga — Yukari: https://thegioimanga.vn/series/yukari-co-nang-mong-mo/
- Thế Giới Manga — Mai là thứ bảy: https://thegioimanga.vn/series/mai-la-thu-bay/
- Thế Giới Manga — Em gái cương thi Kyoko: https://thegioimanga.vn/series/em-gai-cuong-thi-kyoko/
- Thế Giới Manga — Chu du ẩm thực tại Dị giới: https://thegioimanga.vn/series/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong/
- Thế Giới Manga — Nai tơ ngơ ngác Nokotan: https://thegioimanga.vn/series/nai-to-ngo-ngac-nokotan/
- Thế Giới Manga — Bocchi the Rock!: https://thegioimanga.vn/series/bocchi-the-rock/
- Thế Giới Manga — Blue Box: https://thegioimanga.vn/series/blue-box/

## Giới hạn xác minh

Số tập là số đã phát hành/được liệt kê cho thị trường Việt Nam tại mốc kiểm tra, không phải tổng số tập của bản Nhật. Một số ISBN và barcode không hiện công khai trên trang nhà xuất bản hoặc cơ sở dữ liệu lưu chiểu đã tra cứu; các ô đó được để trống để tránh tạo dữ liệu giả. Trước khi nhập hàng thực tế, nên đối chiếu ISBN/barcode trên bìa sau của bản in đang cầm trên tay, nhất là với bản tái bản, bản đặc biệt và sách combo.

### Tra cứu bổ sung ISBN theo tập (bổ sung ngày 16/12/2026)

- Chu du ẩm thực tại Dị giới với kĩ năng không tưởng, tập 11 — ISBN 9786042412599: https://nhanvan.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-tap-11
- Cô bạn tôi thầm thích lại quên mang kính rồi, tập 12 — ISBN 9786042235136: https://hikaru.vn/products/co-ban-toi-tham-thich-lai-quen-mang-kinh-roi-tap-12
- Komi - Nữ Thần Sợ Giao Tiếp, tập 37 — ISBN 9786042396981: https://hikaru.vn/products/komi-nu-than-so-giao-tiep-tap-37-tap-cuoi
- Thiên sứ nhà bên (Light Novel), tập 10 — ISBN 9786042251761: https://nxbkimdong.com.vn/products/thien-su-nha-ben-light-novel-tap-10

### Tra cứu ISBN bổ sung (đối chiếu ngày 16/12/2026)

- Dã ngoại thảnh thơi tập 3: ISBN 9786042232869; tập 11: 9786042283694; tập 12: 9786042283700. Nguồn: https://thegioimanga.vn/volume/da-ngoai-thanh-thoi-tap-03/ và https://ppdvn.gov.vn/en_GB/web/guest/tra-cuu-luu-chieu?p=903
- Cô bạn tôi thầm thích lại quên mang kính rồi tập 3: ISBN 9786042275521; tập 5: 9786042276221. Nguồn: https://thegioimanga.vn/volume/co-ban-toi-tham-thich-lai-quen-mang-kinh-roi-tap-03/ và https://thegioimanga.vn/volume/co-ban-toi-tham-thich-lai-quen-mang-kinh-roi-tap-05/
- Em gái cương thi Kyoko tập 1: ISBN 9786042268202; tập 2: 9786042268219; tập 6: 9786042268257. Nguồn: https://thegioimanga.vn/volume/em-gai-cuong-thi-kyoko-tap-01/ và https://thegioimanga.vn/volume/em-gai-cuong-thi-kyoko-tap-06/; tập 2 đối chiếu OPAC Thư viện Quốc gia.
- Sui phiêu lưu ký tập 1: ISBN 9786042284080. Nguồn: https://nxbkimdong.com.vn/tap-le-chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-sui-phieu-luu-ky
- Thiên sứ nhà bên Manga tập 1: ISBN 9786042340519; tập 3: 9786042381031; tập 4: 9786042243612; tập 6: 9786042399661. Nguồn: https://ppdvn.gov.vn/web/guest/tra-cuu-luu-chieu?id_nxb=8&p=32, https://nxbkimdong.com.vn/thien-su-nha-ben-manga-tap-4, https://nxbkimdong.com.vn/thien-su-nha-ben-manga-tap-6-tang-kem-poster
- Thiên sứ nhà bên Light Novel tập 1: ISBN 9786042232982; tập 2: 9786042238618; tập 3: 9786042268943; tập 4: 9786042273411; tập 5: 9786042277051; tập 6: 9786042320221; tập 7: 9786042329002; tập 8: 9786042335638. Nguồn đối chiếu danh sách ISBN: https://otonari-no-tenshisama-tieng-viet.fandom.com/vi/wiki/Thi%C3%AAn_S%E1%BB%A9_nh%C3%A0_b%C3%AAn_%28Light_Novel%29 và danh mục tập lẻ NXB Kim Đồng: https://nxbkimdong.com.vn/tap-le-thien-su-nha-ben-light-novel

- Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi tập 2: ISBN 9786042193689; tập 4: 9786042193702; tập 10: 9786042275484; tập 11: 9786042275491. Nguồn: https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-02/, https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-04/, https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-10/, https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-11/

- Hội những người thích ở nhà — ISBN 9786042242462: https://nxbkimdong.com.vn/hoi-nhung-nguoi-thich-o-nha-26
- Don't Like This — ISBN 9786044071664: https://amakstore.vn/products/don-t-like-this
- Những Ngày Thường Bất Ổn Của Yano, tập 12 — ISBN 9786042422185: https://suhamanga.vn/truyen/nhung-ngay-thuong-bat-on-cua-yano/tap-12
- Chàng Yugami không có bạn bè, tập 13 — ISBN 9786042420303: https://suhamanga.vn/truyen/chang-yugami-khong-co-ban-be/tap-13-tang-kem-bookmark


### Tra cứu ISBN bổ sung lần 3 (đối chiếu ngày 16/12/2026)

**Blue Box — Kim Đồng:**
- Tập 1: 9786042245517 — https://thegioimanga.vn/volume/blue-box-tap-01/
- Tập 2: 9786042245524 — https://thegioimanga.vn/volume/blue-box-tap-02/
- Tập 3: 9786042245531 — https://thegioimanga.vn/volume/blue-box-tap-03/
- Tập 4: 9786042245890 — https://thegioimanga.vn/volume/blue-box-tap-04/
- Tập 5: 9786042245906 — https://thegioimanga.vn/volume/blue-box-tap-05/
- Tập 6: 9786042246996 — https://thegioimanga.vn/volume/blue-box-tap-06/
- Tập 7: 9786042250672 — https://thegioimanga.vn/volume/blue-box-tap-07/
- Tập 8: 9786042250689 — https://thegioimanga.vn/volume/blue-box-tap-08/
- Tập 9: 9786042250696 — https://thegioimanga.vn/volume/blue-box-tap-09/
- Tập 10: 9786042250702 — https://thegioimanga.vn/volume/blue-box-tap-10/
- Tập 11: 9786042250719 — https://thegioimanga.vn/volume/blue-box-tap-11/
- Tập 12: 9786042250726 — https://thegioimanga.vn/volume/blue-box-tap-12/

**Komi - Nữ Thần Sợ Giao Tiếp — Kim Đồng:**
- Tập 1: 9786042231466 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-01/
- Tập 2: 9786042231473 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-02/
- Tập 3: 9786042231480 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-03/
- Tập 4: 9786042236683 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-04/
- Tập 5: 9786042236690 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-05/
- Tập 10: 9786042236744 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-10/
- Tập 13: 9786042236775 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-13/
- Tập 14: 9786042236782 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-14/
- Tập 16: 9786042236805 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-16/
- Tập 17: 9786042236812 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-17/
- Tập 18: 9786042283991 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-18/

**Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi — Kim Đồng:**
- Tập 3: 9786042193696 — https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-03/
- Tập 5: 9786042222396 — https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-05/
- Tập 6: 9786042222402 — https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-06/
- Tập 9: 9786042275477 — https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-09/
- Tập 12: 9786042286022 — https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-12/
- Tập 14: 9786042286046 — https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-14/
- Tập 15: 9786042286053 — https://thegioimanga.vn/volume/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-15/

Các ISBN trên được lưu không dấu gạch nối; BARCODE dùng cùng chuỗi ISBN-13 làm EAN-13 Bookland. Không dùng mã bán hàng nội bộ thay cho ISBN.

### Bổ sung tác giả

- 5 Giây Đếm Ngược, Phù Thủy Được Yêu — Sumiya Zeniko. Nguồn IPM: https://ipm.vn/products/5-giay-dem-nguoc-phu-thuy-duoc-yeu
- Don't Like This — Kaori Tsurutani. Nguồn AMAK Store: https://amakstore.vn/products/don-t-like-this

### Quy tắc chạy lại seed và bật hiển thị online

- Seed gọi `dbo.sp_LuuSanPham` đúng chữ ký hiện có bằng `EXEC` thông thường; không dùng `INSERT ... EXEC` và không yêu cầu thêm tham số output.
- Nếu sản phẩm đã tồn tại, seed chỉ bổ sung ISBN/barcode còn trống và liên kết tác giả còn thiếu; nếu mã định danh xung đột với sản phẩm khác hoặc khác dữ liệu đang có thì dừng transaction để kiểm tra thủ công.
- Sau khi đối chiếu, seed bật `HIEN_THI_ONLINE = 1` cho các sách trong danh sách. Giá bán và tồn kho vẫn giữ nguyên giá trị hiện có; sản phẩm mới chưa được nhập giá/tồn sẽ hiển thị hết hàng.


### Tra cứu bổ sung lần 4 — Nhà có 5 nàng dâu (đối chiếu ngày 16/12/2026)

**ISBN được đối chiếu theo từng trang tập trên Thế Giới Manga:**

- Tập 1: 9786042229227 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-01/
- Tập 2: 9786042229234 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-02/
- Tập 3: 9786042229241 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-03/
- Tập 4: 9786042229258 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-04/
- Tập 5: 9786042229265 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-05/
- Tập 6: 9786042229272 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-06/
- Tập 7: 9786042229289 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-07/
- Tập 8: 9786042237048 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-08/
- Tập 11: 9786042237079 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-11/
- Tập 12: 9786042237086 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-12/
- Tập 13: 9786042237093 — https://thegioimanga.vn/volume/nha-co-5-nang-dau-tap-13/

**Barcode riêng tra từ mã hàng nhà bán lẻ:**

- Tập 9: EAN-13 8935244868913 — https://nhanvan.vn/products/nha-co-5-nang-dau-tap-9
- Tập 10: EAN-13 8935244868920 — https://nhanvan.vn/products/nha-co-5-nang-dau-tap-10

Hai mã của tập 9–10 được ghi riêng ở BARCODE với BARCODE_LOAI = EAN13_NXB; cột ISBN tiếp tục để NULL vì các trang nhà bán lẻ được tra cứu chỉ cung cấp mã hàng, chưa có nguồn ISBN xác nhận. Các ISBN còn lại dùng cùng ISBN-13 làm BARCODE_EAN13.


### Tra cứu bổ sung lần 5 — Cecilia & Lawrence và Chàng đầu gấu (đối chiếu ngày 16/12/2026)

**Cecilia & Lawrence — 13 tập:** ISBN-13 được đối chiếu theo danh sách mã hàng trong bảng mua sách cho thư viện (có tiêu đề sách, số tập và mã ISBN tương ứng):
- Cecilia & Lawrence - Tập 1: 9786042386821
- Cecilia & Lawrence - Tập 2: 9786042386838
- Cecilia & Lawrence - Tập 3: 9786042386845
- Cecilia & Lawrence - Tập 4: 9786042386852
- Cecilia & Lawrence - Tập 5: 9786042340366
- Cecilia & Lawrence - Tập 6: 9786042340373
- Cecilia & Lawrence - Tập 7: 9786042340694
- Cecilia & Lawrence - Tập 8: 9786042340700
- Cecilia & Lawrence - Tập 9: 9786042284639
- Cecilia & Lawrence - Tập 10: 9786042284646
- Cecilia & Lawrence - Tập 11: 9786042391511
- Cecilia & Lawrence - Tập 12: 9786042391528
- Cecilia & Lawrence - Tập 13: 9786042244152
Nguồn: https://dauthau.asia/ketqua/luachon-nhathau/mua-sach-cho-thu-vien-tinh-2796435.html

**Chàng đầu gấu và cô nàng khiếm thị — các tập đã đối chiếu được mã ISBN-13:**
- Tập 1: 9786042393621 — https://hikaru.vn/products/chang-dau-gau-va-co-nang-khiem-thi-tap-1
- Tập 3: 9786042393645 — https://nhanvan.vn/products/chang-dau-gau-va-co-nang-khiem-thi-tap-3
- Tập 4: 9786042393652 — https://hikaru.vn/products/chang-dau-gau-va-co-nang-khiem-thi-tap-4
- Tập 5: 9786042393669 — https://hikaru.vn/products/chang-dau-gau-va-co-nang-khiem-thi-tap-5
- Tập 6: 9786042396387 — https://ppdvn.gov.vn/en_GB/web/guest/tra-cuu-luu-chieu?p=1660
Tập 6 có bản ghi ISBN tại Cục Xuất bản, In và Phát hành. Các tập 1, 3, 4 và 5 dùng mã 978-ISBN-13 do nhà bán lẻ hiển thị khớp tên tập, nhà phát hành Kim Đồng và tác giả Uoyama; các tập 2, 7, 8 tiếp tục để trống vì chưa có mã định danh đủ chắc chắn.



### Tra cứu bổ sung lần 6 — Komi - Nữ Thần Sợ Giao Tiếp

Bổ sung 14 ISBN cho các tập 6, 19, 20, 21, 23, 24, 26, 27, 28, 29, 30, 32, 33 và 35:
- Tập 6: 9786042236706 — https://tecki.vn/p1.615904646.14364166225-sach-komi-nu-than-so-giao-tiep-tap-6-tai-ban
- Tập 19: 9786042284004 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-19/
- Tập 20: 9786042279499 — https://hikaru.vn/products/komi-nu-than-so-giao-tiep-tap-20
- Tập 21: 9786042284028 — https://www.emiclib.com/Item/ItemDetail/1739306
- Tập 23: 9786042284042 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-23/
- Tập 24: 9786042284059 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-24/
- Tập 26: 9786042396875 — https://hikaru.vn/products/komi-nu-than-so-giao-tiep-tap-26
- Tập 27: 9786042396882 — https://hikaru.vn/products/komi-nu-than-so-giao-tiep-tap-27
- Tập 28: 9786042396899 — https://suhamanga.vn/truyen/komi-nu-than-so-giao-tiep/tap-28-tang-kem-bookmark-pvc
- Tập 29: 9786042396905 — https://nhanvan.vn/products/komi-nu-than-so-giao-tiep-tap-29
- Tập 30: 9786042396912 — https://hikaru.vn/products/komi-nu-than-so-giao-tiep-tap-30
- Tập 32: 9786042396936 — https://hikaru.vn/products/komi-nu-than-so-giao-tiep-tap-32
- Tập 33: 9786042396943 — https://nhanvan.vn/products/komi-nu-than-so-giao-tiep-tap-33
- Tập 35: 9786042396967 — https://nhanvan.vn/products/komi-nu-than-so-giao-tiep-tap-35

Bổ sung 3 barcode EAN riêng, không suy ISBN từ mã barcode:
- Tập 9: 8935244872422 — https://minhkhai.com.vn/store2/index.aspx?SearchText=Ng%C6%B0%E1%BB%9Di&bookKind=&categoryID=&discount=&eventID=&more=&pageIndex=288&shopID=0
- Tập 20: 8935244883992 — https://hikaru.vn/products/komi-nu-than-so-giao-tiep-tap-20
- Tập 22: 8935244890013 — https://hikaru.vn/products/komi-nu-than-so-giao-tiep-tap-22

Tập 9, 20 và 22 có mã barcode 893…; riêng tập 20 đã có ISBN riêng. Tập 22 không điền ISBN vì thông tin ISBN hiển thị trên một trang bán lẻ không khớp chéo với các nguồn đã kiểm tra. Các tập còn lại chưa có mã đủ tin cậy vẫn để trống.


### Tra cứu bổ sung lần 7 — Frieren và Chàng Yugami

**Frieren - Pháp sư tiễn táng:** bổ sung ISBN cho các tập 1–7 và 9–13; tập 8 đã có mã:
- Tập 1: 9786042337441 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-1
- Tập 2: 9786042338219 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-2
- Tập 3: 9786042338226 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-3
- Tập 4: 9786042338233 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-4
- Tập 5: 9786042338240 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-5
- Tập 6: 9786042338257 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-6
- Tập 7: 9786042338264 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-7
- Tập 9: 9786042338288 — https://hikaru.vn/products/frieren-phap-su-tien-tang-tap-9
- Tập 10: 9786042338295 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-10
- Tập 11: 9786042378413 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-11
- Tập 12: 9786042378420 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-12
- Tập 13: 9786042412568 — https://nhanvan.vn/products/frieren-phap-su-tien-tang-tap-13

**Chàng Yugami không có bạn bè:**
- Tập 2: 9786042420198 — https://ppdvn.gov.vn/en_GB/web/guest/tra-cuu-luu-chieu?p=909 (Cục Xuất bản, In và Phát hành ghi tên sách, tác giả Jun Sakura, NXB Kim Đồng).



### Tra cứu bổ sung lần 8 — Chu du ẩm thực và Sui phiêu lưu ký

**Chu du ẩm thực tại Dị giới với kĩ năng không tưởng:**
- Tập 6: ISBN 9786042339919 — https://hikaru.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-tap-6
- Tập 8: ISBN 9786042339933 — https://hikaru.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-tap-8
- Tập 9: ISBN 9786042382762 — dữ liệu lưu chiểu: https://ppdvn.gov.vn/sr_RS_latin/web/guest/tra-cuu-luu-chieu?p=6723
- Tập 10: ISBN 9786042382779 — https://hikaru.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-tap-10
- Tập 3: EAN-13 8935244897975 — https://nhanvan.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-tap-3
- Tập 4: EAN-13 8935244897982 — https://nhanvan.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-tap-4

**Ngoại truyện Sui phiêu lưu ký:**
- Tập 2: 9786042284097 — https://hikaru.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-sui-phieu-luu-ky-tap-2
- Tập 3: 9786042284288 — https://hikaru.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-sui-phieu-luu-ky-tap-3
- Tập 4: 9786042284295 — https://hikaru.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-sui-phieu-luu-ky-tap-4
- Tập 5: 9786042284325 — https://nhanvan.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-sui-phieu-luu-ky-tap-5
- Tập 6: 9786042284394 — https://hikaru.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-sui-phieu-luu-ky-tap-6
- Tập 7: 9786042284400 — https://nhanvan.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-sui-phieu-luu-ky-tap-7
- Tập 8: 9786042284585 — https://nhanvan.vn/products/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong-sui-phieu-luu-ky-tap-8

Các mã EAN riêng ở Tập 3–4 phần chính truyện được lưu dưới BARCODE; không tự gán ISBN cho các mã này.


### Tra cứu bổ sung lần 9 — Những Ngày Thường Bất Ổn Của Yano

Bổ sung ISBN-13 cho các tập 2, 3, 4, 5, 6, 8, 9, 10 và 11:
- Tập 2: 9786042251945 — https://hikaru.vn/products/nhung-ngay-thuong-bat-on-cua-yano-tap-2
- Tập 3: 9786042264181 — https://nhanvan.vn/products/nhung-ngay-thuong-bat-on-cua-yano-tap-3
- Tập 4: 9786042264198 — https://hikaru.vn/products/nhung-ngay-thuong-bat-on-cua-yano-tap-4
- Tập 5: 9786042264204 — https://nhanvan.vn/products/nhung-ngay-thuong-bat-on-cua-yano-tap-5
- Tập 6: 9786042399395 — https://hikaru.vn/products/nhung-ngay-thuong-bat-on-cua-yano-tap-6
- Tập 8: 9786042399418 — https://hikaru.vn/products/nhung-ngay-thuong-bat-on-cua-yano-tap-8
- Tập 9: 9786042399616 — https://nhanvan.vn/products/nhung-ngay-thuong-bat-on-cua-yano-tap-9
- Tập 10: 9786042399623 — https://nhanvan.vn/products/nhung-ngay-thuong-bat-on-cua-yano-tap-10
- Tập 11: 9786042422178 — https://nhanvan.vn/products/nhung-ngay-thuong-bat-on-cua-yano-tap-11

Tập 7 chưa được điền do nguồn tra cứu hiện chỉ trả về mã 12 chữ số, không phải ISBN-13 hợp lệ. Tập 1 và 12 đã có ISBN trong dữ liệu trước đó.


### Tra cứu bổ sung lần 10 — Hậu truyện Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi

- Tập 16: ISBN 9786042384605 — https://nxbkimdong.com.vn/products/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-16-tang-kem-postcard
- Tập 19: ISBN 9786042267175 — https://nxbkimdong.com.vn/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-19

Hai mã được xác nhận ngay trên trang sản phẩm NXB Kim Đồng và đúng series hậu truyện “(vẫn là) Takagi”; không nhầm với series chính “Nhất quỷ nhì ma, thứ ba Takagi”.


### Tra cứu bổ sung lần 11 — Mèo siêu đỉnh và Bocchi The Rock!

**Mèo siêu đỉnh hôm nay lại buồn thinh:**
- Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 1: ISBN 9786042417945 — https://nhanvan.vn/products/meo-sieu-dinh-hom-nay-lai-buon-thinh-tap-1
- Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 4: ISBN 9786042417976 — https://nhanvan.vn/products/meo-sieu-dinh-hom-nay-lai-buon-thinh-tap-4
- Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 7: ISBN 9786042418003 — https://nhanvan.vn/products/meo-sieu-dinh-hom-nay-lai-buon-thinh-tap-7

**Bocchi The Rock!:** các trang nhà bán lẻ hiển thị mã hàng EAN-13 893… nhưng không cung cấp ISBN-13 cho các tập dưới đây; chỉ ghi vào BARCODE_LOAI = EAN13_NXB:
- Bocchi The Rock! - Tập 1: 8935352604601 — https://nhanvan.vn/products/bocchi-the-rock-tap-1-new
- Bocchi The Rock! - Tập 2: 8935352604618 — https://nhanvan.vn/products/bocchi-the-rock-tap-2
- Bocchi The Rock! - Tập 4: 8935352604632 — https://nhanvan.vn/products/bocchi-the-rock-tap-4
- Bocchi The Rock! - Tập 5: 8935352604649 — https://nhanvan.vn/products/bocchi-the-rock-tap-5
- Bocchi The Rock! - Tập 6: 8935352604656 — https://nhanvan.vn/products/bocchi-the-rock-tap-6

Không tự suy ISBN từ dãy EAN riêng của NXB.


### Tra cứu bổ sung lần 12 — Đàn chị hay xấu hổ và Hakumei & Mikochi

**Đàn chị hay xấu hổ — Makoto Kudo, NXB Kim Đồng:**
- Đàn chị hay xấu hổ - Tập 1: 9786042242493 — https://hikaru.vn/products/dan-chi-hay-xau-ho-tap-1
- Đàn chị hay xấu hổ - Tập 2: 9786042242530 — https://hikaru.vn/products/dan-chi-hay-xau-ho-tap-2
- Đàn chị hay xấu hổ - Tập 3: 9786042242547 — https://hikaru.vn/products/dan-chi-hay-xau-ho-tap-3
- Đàn chị hay xấu hổ - Tập 4: 9786042242646 — https://nhanvan.vn/products/dan-chi-hay-xau-ho-tap-4-manga
- Đàn chị hay xấu hổ - Tập 5: 9786042243650 — https://hikaru.vn/products/dan-chi-hay-xau-ho-tap-5
- Đàn chị hay xấu hổ - Tập 7: 9786042243674 — https://hikaru.vn/products/dan-chi-hay-xau-ho-tap-7

**Hakumei & Mikochi — Takuto Kashiki, IPM:**
- Tập 8: 9786320713028 — https://hikaru.vn/products/hakumei-mikochi-the-gioi-ti-hon-trong-rung-sau-tap-08

Các tập 6, 8, 9 của Đàn chị hay xấu hổ và 1–7 của Hakumei & Mikochi vẫn chưa có mã định danh đủ tin cậy để điền.


### Tra cứu bổ sung lần 13 — Blue Box và hậu truyện Takagi

**Blue Box — Kim Đồng:**
- Tập 13: ISBN 9786042412582 — https://nhanvan.vn/products/blue-box-tap-13
- Tập 14: ISBN 9786042398114 — https://nhanvan.vn/products/blue-box-tap-14-cach-biet-1-nam
- Tập 17: ISBN 9786042420341 — https://nhanvan.vn/products/blue-box-tap-17-lan-cuoi-ngam-phao-hoa-tang-kem-card-pvc

**Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi — hậu truyện:**
- Tập 21: ISBN 9786042267267 — https://nhanvan.vn/products/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-21

Các tập Blue Box 15, 16, 18, 19 vẫn giữ trống cho tới khi tìm được mã đủ chắc chắn.


### Tra cứu bổ sung lần 14 — Khi Trai Đẹp Hẹn Hò, Yukari và Nokotan

**Khi Trai Đẹp Hẹn Hò — Nana Aokawa, NXB Kim Đồng:**
- Khi trai đẹp hẹn hò - Tập 1: 9786042340595 — https://hikaru.vn/products/khi-trai-dep-hen-ho-tap-1
- Khi trai đẹp hẹn hò - Tập 2: 9786042380812 — https://hikaru.vn/products/khi-trai-dep-hen-ho-tap-2
- Khi trai đẹp hẹn hò - Tập 3: 9786042380829 — https://hikaru.vn/products/khi-trai-dep-hen-ho-tap-3
- Khi trai đẹp hẹn hò - Tập 4: 9786042380836 — https://hikaru.vn/products/khi-trai-dep-hen-ho-tap-4
- Khi trai đẹp hẹn hò - Tập 5: 9786042383813 — https://hikaru.vn/products/khi-trai-dep-hen-ho-tap-5
- Khi trai đẹp hẹn hò - Tập 6: 9786042383851 — https://hikaru.vn/products/khi-trai-dep-hen-ho-tap-6
- Khi trai đẹp hẹn hò - Tập 7: 9786042383899 — https://hikaru.vn/products/khi-trai-dep-hen-ho-tap-7
- Khi trai đẹp hẹn hò - Tập 8: 9786042252034 — https://hikaru.vn/products/khi-trai-dep-hen-ho-tap-8
Mã được lấy từ trường Mã sản phẩm trên trang Hikaru; cùng tập, tác giả và NXB được thể hiện trên từng trang.

**Yukari - Cô nàng mộng mơ — Soichiro Yamamoto, Yuma Suzu, NXB Kim Đồng:**
- Yukari - Cô nàng mộng mơ - Tập 1: 9786042255943 — https://hikaru.vn/products/yukari-co-nang-mong-mo-tap-1
- Yukari - Cô nàng mộng mơ - Tập 2: 9786042255950 — https://hikaru.vn/products/yukari-co-nang-mong-mo-tap-2
- Yukari - Cô nàng mộng mơ - Tập 3: 9786042255967 — https://hikaru.vn/products/yukari-co-nang-mong-mo-tap-3
- Yukari - Cô nàng mộng mơ - Tập 4: 9786042255974 — https://hikaru.vn/products/yukari-co-nang-mong-mo-tap-4
Tập 5 chưa điền vì trang danh mục chỉ xác nhận có tập 5 mà không cung cấp ISBN/mã sản phẩm có thể đối chiếu.

**Nai Tơ Ngơ Ngác Nokotan — Oshioshio, NXB Kim Đồng:**
- Nai tơ ngơ ngác Nokotan - Tập 2: ISBN 9786042235181 — https://hikaru.vn/products/nai-to-ngo-ngac-nokotan-tap-2
- Nai tơ ngơ ngác Nokotan - Tập 3: ISBN 9786042235198 — https://hikaru.vn/products/nai-to-ngo-ngac-nokotan-tap-3
- Nai tơ ngơ ngác Nokotan - Tập 4: ISBN 9786042235204 — https://hikaru.vn/products/nai-to-ngo-ngac-nokotan-tap-4
- Nai tơ ngơ ngác Nokotan - Tập 5: ISBN 9786042235341 — https://hikaru.vn/products/nai-to-ngo-ngac-nokotan-tap-5
**Barcode EAN riêng:**
- Tập 1: 8935352627488 — https://nhanvan.vn/products/nai-to-ngo-ngac-nokotan-tap-1
- Tập 2: 8935352627495 — https://hikaru.vn/products/nai-to-ngo-ngac-nokotan-tap-2

Với Nokotan tập 1–2, EAN 893… được giữ ở BARCODE_LOAI = EAN13_NXB; ISBN (nếu có) không bị thay bằng EAN. Tập 6 không được lấy mã từ trang kết quả gắn nhầm series “Lời Hứa Lọ Lem”.


### Tra cứu bổ sung lần 15 — Em Đến Cùng Mưa và Hirayasumi

**Em Đến Cùng Mưa — Ko Nikaido, NXB Kim Đồng:**
- Em đến cùng mưa - Tập 2: ISBN 9786042260428 — https://hikaru.vn/products/em-den-cung-mua-with-you-and-the-rain-tap-2
- Em đến cùng mưa - Tập 3: ISBN 9786042260435 — https://hikaru.vn/products/em-den-cung-mua-with-you-and-the-rain-tap-3
- Em đến cùng mưa - Tập 4: ISBN 9786042260442 — https://hikaru.vn/products/em-den-cung-mua-with-you-and-the-rain-tap-4
- Em đến cùng mưa - Tập 5: ISBN 9786042260459 — https://hikaru.vn/products/em-den-cung-mua-with-you-and-the-rain-tap-5
- Em đến cùng mưa - Tập 6: ISBN 9786042260466 — https://hikaru.vn/products/em-den-cung-mua-with-you-and-the-rain-tap-6
Tập 1 và tập 7 đã có ISBN từ dữ liệu trước; các tập 2–6 nay được bổ sung.

**Hirayasumi — Keigo Shinzo, Sky Books:**
- Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 1: ISBN 9786047731398 — https://hikaru.vn/products/hirayasumi-nhung-thang-ngay-choi-voi-tap-1
- Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 2: ISBN 9786047731459 — https://hikaru.vn/products/hirayasumi-nhung-thang-ngay-choi-voi-tap-2
- Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 3: ISBN 9786047731466 — https://hikaru.vn/products/hirayasumi-nhung-thang-ngay-choi-voi-tap-3
- Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 4: ISBN 9786047731480 — https://hikaru.vn/products/hirayasumi-nhung-thang-ngay-choi-voi-tap-4
- Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 6: ISBN 9786326042337 — https://hikaru.vn/products/hirayasumi-nhung-thang-ngay-choi-voi-tap-6
- Tập 5: EAN-13 riêng 8935325027994 — https://hikaru.vn/products/hirayasumi-nhung-thang-ngay-choi-voi-tap-5

Tập 5 chỉ hiển thị mã 893… ở trường Mã sản phẩm, do đó chỉ ghi BARCODE_LOAI = EAN13_NXB; không tự suy ISBN. Tập 7–8 hiện chưa có mã đủ tin cậy trong nguồn đã tra cứu nên tiếp tục để trống.


### Tra cứu bổ sung lần 16 — Chàng đầu gấu, Úm Ba La và Hirayasumi

**Chàng đầu gấu và cô nàng khiếm thị — Uoyama, NXB Kim Đồng:**
- Tập 2: ISBN 9786042393638 — https://hikaru.vn/products/chang-dau-gau-va-co-nang-khiem-thi-tap-2
- Tập 7: ISBN 9786042396394 — https://hikaru.vn/products/chang-dau-gau-va-co-nang-khiem-thi-tap-7
- Tập 8: ISBN 9786042396400 — https://hikaru.vn/products/chang-dau-gau-va-co-nang-khiem-thi-tap-8

**Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu — Banjo Azusa, IPM/NXB Dân Trí:**
- Tập 2: ISBN 9786044069104 — Cục Xuất bản, In và Phát hành: https://ppdvn.gov.vn/ca_ES/web/guest/ke-hoach-xuat-ban?p=14320
- Tập 3: ISBN 9786044078083 — Cục Xuất bản, In và Phát hành: https://ppdvn.gov.vn/en_GB/web/guest/ke-hoach-xuat-ban?p=12546
- Tập 4: ISBN 9786044078090 — Cục Xuất bản, In và Phát hành: https://ppdvn.gov.vn/en_GB/web/guest/ke-hoach-xuat-ban?p=12546

**Hirayasumi — Keigo Shinzo, Sky Books:**
- Tập 8: ISBN 9786320211074 — https://hikaru.vn/products/hirayasumi-nhung-thang-ngay-choi-voi-tap-8

Nokotan tập 1 đã có EAN riêng từ nguồn Nhân Văn trong lần cập nhật trước; không ghi trùng lại.


### Tra cứu bổ sung lần 17 — Em gái cương thi, Yugami và Dã ngoại thảnh thơi

**Em gái cương thi Kyoko — Soichiro Yamamoto, NXB Kim Đồng:**
- Tập 5: ISBN 9786042268240 — https://thegioimanga.vn/volume/em-gai-cuong-thi-kyoko-tap-05/ (trang tập ghi số XNĐKXB 412-2022/CXBIPH/19-27/KĐ).

**Chàng Yugami không có bạn bè — Jun Sakura, NXB Kim Đồng:**
- Chàng Yugami không có bạn bè - Tập 6: ISBN 9786042420235 — https://nhanvan.vn/products/chang-yugami-khong-co-ban-be-tap-6
- Chàng Yugami không có bạn bè - Tập 7: ISBN 9786042420242 — https://nhanvan.vn/products/chang-yugami-khong-co-ban-be-tap-7-tang-kem-bookmark-ivory
- Chàng Yugami không có bạn bè - Tập 8: ISBN 9786042420259 — https://nhanvan.vn/products/chang-yugami-khong-co-ban-be-tap-8-tang-kem-bookmark-ivor
- Chàng Yugami không có bạn bè - Tập 9: ISBN 9786042420266 — https://nhanvan.vn/products/chang-yugami-khong-co-ban-be-tap-9
- Chàng Yugami không có bạn bè - Tập 10: ISBN 9786042420273 — https://nhanvan.vn/products/chang-yugami-khong-co-ban-be-tap-10-tang-kem-bookmark
- Chàng Yugami không có bạn bè - Tập 11: ISBN 9786042420280 — https://nhanvan.vn/products/chang-yugami-khong-co-ban-be-tap-11-tang-kem-bookmark
Nguồn nhà bán lẻ Nhân Văn hiển thị mã ở trường SKU/Mã sản phẩm và kèm tác giả, nhà cung cấp/NXB, tên tập.

**Dã ngoại thảnh thơi — Afro, NXB Kim Đồng:**
- Tập 15: ISBN 9786042417815 — https://nhanvan.vn/products/da-ngoai-thanh-thoi-yurucamp-tap-15 (mã sản phẩm; dự kiến phát hành 07/08/2026).



### Tra cứu bổ sung lần 18 — Blue Box, Nokotan, Komi và Thiên Sứ Nhà Bên

**Blue Box — Kouji Miura, NXB Kim Đồng:**
- Blue Box - Tập 15: ISBN 9786042398121 — https://hikaru.vn/products/blue-box-tap-15-khong-co-chuyen-do-dau
- Blue Box - Tập 16: ISBN 9786042398138 — https://suhamanga.vn/truyen/blue-box/tap-16
- Blue Box - Tập 18: ISBN 9786042420358 — https://suhamanga.vn/truyen/blue-box/tap-18
- Blue Box - Tập 19: ISBN 9786042420365 — https://suhamanga.vn/truyen/blue-box/tap-19-tang-kem-kep-file-giay

**Nai tơ ngơ ngác Nokotan — Oshioshio, NXB Kim Đồng:**
- Tập 6: ISBN 9786042235358 — https://nhanvan.vn/products/nai-to-ngo-ngac-nokotan-tap-6

**Komi - Nữ Thần Sợ Giao Tiếp — Tomohito Oda, NXB Kim Đồng:**
- Komi - Nữ Thần Sợ Giao Tiếp - Tập 25: ISBN 9786042284066 — https://thegioimanga.vn/volume/komi-nu-than-so-giao-tiep-volume-25/
- Komi - Nữ Thần Sợ Giao Tiếp - Tập 31: ISBN 9786042396929 — https://hikaru.vn/products/komi-nu-than-so-giao-tiep-tap-31

**Thiên Sứ Nhà Bên (Manga) — tập 5:**
- ISBN 9786042399678 — https://nhanvan.vn/products/thien-su-nha-ben-tap-5-manga

**Hoa Thơm Kiêu Hãnh — Saka Mikami: barcode riêng của NXB/nhà bán lẻ:**
- Hoa thơm kiêu hãnh - Tập 4: EAN-13 8934974210849 — https://nhanvan.vn/products/hoa-thom-kieu-hanh-tap-4
- Hoa thơm kiêu hãnh - Tập 8: EAN-13 8934974211884 — https://nhanvan.vn/products/hoa-thom-kieu-hanh-tap-8
- Hoa thơm kiêu hãnh - Tập 9: EAN-13 8934974212133 — https://nhanvan.vn/products/hoa-thom-kieu-hanh-tap-9
Các mã 893… được lưu vào BARCODE_LOAI = EAN13_NXB, không điền vào ISBN.

### Điều chỉnh dữ liệu cần xác minh lại — Hirayasumi tập 6

Đã xoá mã 9786326042337 khỏi ISBN và barcode của Hirayasumi tập 6. Trang bán lẻ đang dùng chung mã này cho sản phẩm Tập 6 và combo Tập 1–6, nên không đủ căn cứ xác định là mã riêng của từng cuốn. Dữ liệu tiếp tục để trống cho tới khi có ảnh/mã trên bản in hoặc xác nhận ISBN riêng.


### Tra cứu bổ sung lần 19 — Hirayasumi và Úm Ba La Hô Biến

**Hirayasumi — Keigo Shinzo, Skycomics/NXB Thế Giới:**
- Tập 6: ISBN 9786326042337; EAN-13 riêng 8935325029448 — https://azvietnam.vn/products/sach-hirayasumi-nhung-thang-ngay-choi-voi-tap-6
- Tập 7: ISBN 9786326042344; EAN-13 riêng 8935325031717 — https://azvietnam.vn/products/sach-hirayasumi-nhung-thang-ngay-choi-voi-tap-7
Trang sản phẩm hiển thị tách biệt trường “Mã code” và “Mã ISBN”, nên lưu riêng vào BARCODE và ISBN. Đây là nguồn cụ thể xác nhận mã riêng từng tập.

**Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu — Banjo Azusa, IPM/NXB Dân Trí:**
- Tập 8: EAN-13 8935250715874 — https://lichtruyen.com/truyen/um-ba-la-ho-bien-tap-8/
- Tập 10: EAN-13 8935250718066 — https://lichtruyen.com/truyen/um-ba-la-ho-bien-tap-10/
Lịch Truyện hiển thị các mã 893… trong trường ISBN; vì đây là tiền tố EAN Việt Nam, dự án chỉ lưu các mã này vào BARCODE_LOAI = EAN13_NXB, không coi chúng là ISBN-13.

### Đồng bộ SQL seed với danh mục TSV

Bảng `@BookSeed` trong `seed_book_products.sql` đã được dựng lại từ toàn bộ 379 dòng TSV. Việc này bổ sung 3 sản phẩm trước đó bị thiếu khỏi seed SQL (5 Giây Đếm Ngược, Don't Like This, Cô mèo bàn bên tập 4) và đồng bộ ISBN/barcode/tác giả của tất cả dòng. Không thay đổi stored procedure.


### Tra cứu bổ sung lần 20 — Hoa Thơm Kiêu Hãnh và Cô Bạn Tôi Thầm Thích

**Hoa Thơm Kiêu Hãnh — Saka Mikami, NXB Trẻ:**
- Tập 7: EAN-13 bản thường 8934974211600 — https://suhamanga.vn/truyen/hoa-thom-kieu-hanh/tap-7-tang-kem-standee-pvc-bap-benh
- Tập 20: ISBN 9786041276826 — https://thuvien.hanoiacademy.edu.vn/courses/hoa-thom-kieu-hanh-tap-20-saka-mikami/

**Cô Bạn Tôi Thầm Thích Lại Quên Mang Kính Rồi — Koume Fujichika, NXB Kim Đồng:**
- Tập 1: EAN-13 8935244875942 — https://hikaru.vn/products/co-ban-toi-tham-thich-lai-quen-mang-kinh-roi-tap-1
- Tập 7: EAN-13 8935244877908 — https://minhkhai.com.vn/store2/index.aspx?isbn=8935244877908&q=view
Các mã 893… được lưu riêng ở BARCODE_LOAI = EAN13_NXB; không điền vào ISBN.


### Tra cứu bổ sung lần 21 — Em gái cương thi và 5 Giây Đếm Ngược

- Em gái cương thi Kyoko, tập 3: EAN-13 8935244871562 — https://nhanvan.vn/products/em-gai-cuong-thi-kyoko-tap-3
- 5 Giây Đếm Ngược, Phù Thủy Được Yêu: EAN-13 8935250717304 — https://lichtruyen.com/truyen/5-giay-dem-nguoc-phu-thuy-duoc-yeu/
Mã 893… được ghi vào BARCODE_LOAI = EAN13_NXB; không ghi vào ISBN.

### Tra cứu bổ sung lần 15 — Chu du ẩm thực, Dã ngoại thảnh thơi và hậu truyện Takagi

**Chu du ẩm thực tại Dị giới với kĩ năng không tưởng — Ren Eguchi, NXB Kim Đồng:**
- Tập 1: ISBN 9786042333184 — https://thegioimanga.vn/series/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong/
- Tập 2: ISBN 9786042333191 — https://thegioimanga.vn/series/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong/
- Tập 3: ISBN 9786042333207 — https://thegioimanga.vn/series/chu-du-am-thuc-tai-di-gioi-voi-ki-nang-khong-tuong/
Tập 3 giữ riêng barcode EAN 8935244897975 đã có trước đó.

**Dã ngoại thảnh thơi — Afro, NXB Kim Đồng:**
- Tập 14: ISBN 9786042417808 — https://hikaru.vn/products/da-ngoai-thanh-thoi-yurucamp-tap-15
- Tập 16: ISBN 9786042417822 — https://hikaru.vn/products/da-ngoai-thanh-thoi-yurucamp-tap-17
Hai trang sản phẩm Hikaru ghi rõ số tập, tác giả Afro, NXB Kim Đồng và mã 978-604-2-41780-8 / 978-604-2-41782-2.

**Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi — hậu truyện, NXB Kim Đồng:**
- Tập 7: ISBN 9786042222419 — https://hikaru.vn/products/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-7
- Tập 8: ISBN 9786042277402 — https://hikaru.vn/products/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-8
- Tập 17: ISBN 9786042384612 — https://hikaru.vn/products/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-17
- Tập 18: ISBN 9786042384629 — https://hikaru.vn/products/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-18
- Tập 13: barcode EAN riêng 8935244887303 — https://hikaru.vn/products/nhat-quy-nhi-ma-thu-ba-van-la-takagi-tap-13
Tập 13 không điền ISBN vì trường ISBN trên trang Hikaru trùng với ISBN đang được gán cho một sản phẩm Komi khác. Mã EAN riêng được giữ ở BARCODE_LOAI = EAN13_NXB.
Không dùng ISBN của series chính “Nhất quỷ nhì ma, thứ ba Takagi” thay cho hậu truyện “(vẫn là) Takagi”.

### Tra cứu bổ sung lần 16 — Tanukoi, Witch Senpai, Hirayasumi, Kyoko, Mie/Koume và Komi

**Tanukoi — Mùa xuân của Tanuki:** ISBN 9786044472997 — https://hikaru.vn/products/tanukoi-mua-xuan-cua-tanuki-tap-1 (tác giả Uraroji, Sky Books).
**Báo Cáo Hằng Ngày Về Đàn Chị Phù Thủy — Tập 2:** ISBN 9786320008537 — https://hikaru.vn/products/bao-cao-hang-ngay-ve-dan-chi-phu-thuy-tap-2 (tác giả Maka Mochida, Sky Books).
**Hirayasumi — Tập 5:** ISBN 9786326042320 — https://skybooks.vn/hirayasumi-nhung-thang-ngay-choi-voi-tap-5; giữ barcode EAN riêng 8935325027994 theo trang Hikaru.
**Úm Ba La Hô — Tập 6:** EAN riêng 8935250715843 — https://adcbook.net.vn/um-ba-la-ho-bien-ra-co-ban-biet-yeu-06-ipm.
**Em gái cương thi Kyoko:** Tập 4 EAN 8935244871579 — https://minhkhai.com.vn/store2/index.aspx?isbn=8935244871579&q=view; Tập 7 EAN 8935244871609 — https://minhkhai.com.vn/store2/index.aspx?SearchText=Soichiro+YAMAMOTO&bookKind=&categoryID=&discount=&eventID=&more=&pageIndex=0&shopID=0.
**Cô bạn tôi thầm thích lại quên mang kính rồi:** Tập 4 EAN 8935244875973 — https://minhkhai.com.vn/store2/index.aspx?ShopID=0&searchText=Koume+Fujichika&ss=; Tập 6 EAN 8935244877892 — https://minhkhai.com.vn/store2/index.aspx?isbn=8935244877892&q=view.
**Komi — Tập 15:** EAN riêng 8935244876277 — https://minhkhai.com.vn/store2/index.aspx?SearchText=&bookKind=&categoryID=96&discount=&eventID=&more=&pageIndex=22&shopID=1.
Những mã EAN bắt đầu bằng 893 được lưu ở BARCODE_LOAI = EAN13_NXB, không điền vào ISBN.

### Tra cứu bổ sung lần 18 — Úm Ba La Hô, Tập 5

- EAN-13 riêng 8935250715836 — https://hikaru.vn/products/um-ba-la-ho-bien-ra-co-ban-biet-yeu-tap-05. Trang Hikaru ghi đúng tựa tập, tác giả Banjo Azusa và nhà phát hành IPM. Mã 893… được lưu ở BARCODE_LOAI = EAN13_NXB; ISBN để trống.

### Tra cứu bổ sung lần 19 — Cô Mèo Bàn Bên và Cậu Bạn Nai Tơ

- Tập 3: ISBN 9786320713684 — https://weeboo.vn/shop/truyen-tranh-co-meo-ban-ben-va-cau-ban-nai-to-3-ipm/
- Tập 4: ISBN 9786320713691 — https://weeboo.vn/shop/truyen-tranh-co-meo-ban-ben-va-cau-ban-nai-to-4-ipm/

Weeboo ghi rõ ISBN, tác giả Akinoko, nhà phát hành IPM và NXB Hà Nội. Hai mã được lưu làm ISBN và BARCODE_EAN13 cho các dòng tập thường.
