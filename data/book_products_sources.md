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
- Giá nhập, giá bán và tồn kho chưa được người dùng cung cấp nên script khởi tạo bằng 0 và tắt hiển thị online.

## Thống kê định danh

| Chỉ tiêu | Số lượng |
|---|---:|
| Dòng sản phẩm | 379 |
| Có ISBN xác minh | 126 |
| Có barcode | 126 |
| Trong đó barcode riêng do nguồn ghi nhận | 27 |
| Chưa có ISBN xác minh | 253 |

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
