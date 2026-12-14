# Bổ sung ISBN và ảnh cho dữ liệu mẫu

Manifest nguồn là data/sample_product_catalog.tsv, gồm 601 mã và tên sản phẩm do người dùng cung cấp.

## Nguồn và quy tắc

- Sách: tra Google Books với giới hạn ngôn ngữ tiếng Việt; phải khớp tên sách và số tập, có ISBN-10/13 hợp lệ theo checksum.
- Ảnh sách: ưu tiên ảnh bìa từ mục Google Books đã khớp.
- Sản phẩm khác và sách không tìm được bìa ở Google Books: tra ảnh theo tên sản phẩm qua Bing Images.
- Không tạo ISBN theo quy luật hoặc theo mã sản phẩm. Không tìm được bản tiếng Việt đủ chắc chắn thì giữ nguyên ISBN và ghi trạng thái cần xem lại trong CSV.
- Ảnh đã tồn tại trong ANH_SAN_PHAM được giữ nguyên.

## Chạy

Cần Python dependencies của dự án, pyodbc, ODBC Driver 18 for SQL Server và quyền SQL của role rl_QuanLy.

Chạy ở chế độ xem trước trước:

    python scripts/enrich_sample_product_catalog.py --limit 20

Báo cáo CSV mặc định ở reports/sample_product_metadata_preview.csv. Kiểm tra các cột isbn_result, image_result, match_title, source.

Khi kết quả phù hợp, chạy toàn bộ và ghi dữ liệu:

    python scripts/enrich_sample_product_catalog.py --apply

Thông tin SQL Server lấy từ .env (BOOKSTORE_SQL_SERVER, BOOKSTORE_SQL_DATABASE, BOOKSTORE_SQL_DRIVER). Tài khoản SQL được nhập tương tác; có thể đặt BOOKSTORE_CATALOG_SQL_USER và BOOKSTORE_CATALOG_SQL_PASSWORD trong môi trường chạy riêng. Không dùng tài khoản bookhub_online_api, vì tài khoản đó chỉ đọc dữ liệu storefront.

Chạy migration 038_sample_catalog_metadata_permissions.sql trước khi dùng --apply.

## Giới hạn

Tên mẫu không xác định được ấn bản, năm in và nhà xuất bản ở mọi trường hợp. Script chỉ tự động điền khi có kết quả tiếng Việt khớp tập và ISBN hợp lệ. Các trường hợp mơ hồ được để lại để kiểm tra thủ công, thay vì ghi ISBN của một bản in khác.
