# Thiết lập webhook cập nhật vận đơn

## Phạm vi

BookHub cung cấp một endpoint nhận payload đã được chuẩn hóa, có chữ ký HMAC-SHA256, timestamp chống phát lại và event ID chống xử lý trùng. Đây là lớp tiếp nhận chung; repository chưa tích hợp sẵn bộ chuyển đổi payload hoặc cơ chế xác minh chữ ký riêng của GHN, GHTK, Viettel Post hay hãng vận chuyển khác.

Vì vậy, không khai báo đây là kết nối đang hoạt động với một hãng cụ thể. Chỉ bật cấu hình sau khi hãng vận chuyển hoặc một dịch vụ trung gian có thể gửi đúng hợp đồng bên dưới. Nếu hãng ký payload theo quy tắc riêng, cần viết adapter xác minh chữ ký và ánh xạ trạng thái riêng trước khi đưa vào endpoint này.

## Cấu hình

Trong file .env của backend:

- BOOKSTORE_SHIPPING_WEBHOOK_PROVIDER: mã nhà cung cấp dạng chữ thường, ví dụ carrier_demo.
- BOOKSTORE_SHIPPING_WEBHOOK_CARRIER_NAME: tên phải khớp với VAN_DON.DON_VI_VAN_CHUYEN.
- BOOKSTORE_SHIPPING_WEBHOOK_SECRET: bí mật riêng tối thiểu 32 byte.

Tạo secret ngẫu nhiên bằng Python:

~~~bash
python -c "import secrets; print(secrets.token_hex(32))"
~~~

Không commit secret vào Git, không ghi secret vào SQL Server, log hoặc nội dung issue. Cấu hình xong cần khởi động lại backend.

## Endpoint và chữ ký

POST /api/v1/webhooks/shipping/{provider}

Headers bắt buộc:

- X-BookHub-Timestamp: Unix timestamp theo giây.
- X-BookHub-Event-Id: ID sự kiện duy nhất từ phía nhà cung cấp, tối đa 128 ký tự.
- X-BookHub-Signature: sha256=<hex HMAC-SHA256>.

Chuỗi được ký là timestamp dạng văn bản, dấu chấm ASCII, event ID, một dấu chấm ASCII nữa, rồi nguyên văn bytes của request body:

~~~text
timestamp + "." + event_id + "." + raw_request_body
~~~

Chữ ký:

~~~python
hmac.new(
    secret.encode("utf-8"),
    timestamp.encode("ascii") + b"." + event_id.encode("ascii") + b"." + raw_body,
    hashlib.sha256,
).hexdigest()
~~~

Header chữ ký phải có tiền tố sha256=. Timestamp chỉ được chấp nhận trong khoảng ±300 giây. Khi tính chữ ký, không parse rồi serialize lại JSON vì điều đó làm thay đổi bytes.

## Payload chuẩn hóa

~~~json
{
  "tracking_code": "TRACK-001",
  "status": "DANG_GIAO",
  "description": "Đơn hàng đang được giao",
  "location": "Đà Nẵng"
}
~~~

description và location là tùy chọn. Các trạng thái được chấp nhận:

- DA_LAY_HANG
- DANG_LUU_KHO
- DANG_GIAO
- GIAO_THANH_CONG
- GIAO_THAT_BAI
- DA_HOAN_VE

Tên hãng được xác định từ cấu hình backend, không lấy từ payload. Mã vận đơn phải khớp một vận đơn thuộc đúng hãng đã cấu hình.

## Xử lý và phản hồi

Sự kiện được lưu với khóa duy nhất (PROVIDER_CODE, EVENT_ID). SQL Server thực hiện kiểm tra trùng, kiểm tra chuyển trạng thái, cập nhật vận đơn và thêm lịch sử trong cùng transaction thông qua procedure có EXECUTE AS OWNER. SQL Login storefront chỉ được cấp EXECUTE trên procedure này, không được cấp quyền cập nhật trực tiếp bảng đơn hàng/vận đơn.

Khi trạng thái chuyển sang GIAO_THANH_CONG, đơn hàng DANG_GIAO được đồng bộ sang DA_GIAO và ghi lịch sử hệ thống. Webhook không thay đổi phương thức thanh toán, trạng thái thu COD, chi tiết đơn hàng hoặc tồn kho.

Gửi lại cùng event ID và cùng payload sẽ nhận 200 với duplicate: true mà không thêm lịch sử lần nữa. Dùng lại event ID với payload khác trả 409. Chữ ký sai/hết hạn trả 401; mã vận đơn không tồn tại trả 404; chuyển trạng thái không hợp lệ hoặc đơn đã hủy/đang yêu cầu hoàn trả trả 409.

## Triển khai

1. Sao lưu database.
2. Chạy database/migrations/038_signed_shipping_webhooks.sql trên database CSDLQLNHASACH (có thể dùng phần migration 038 được nối ở cuối database/script.sql).
3. Cập nhật code nhánh, cài dependency hiện có và khởi động lại backend.
4. Cấu hình ba biến môi trường nêu trên sau khi đã có adapter/nguồn gửi phù hợp.
5. Thử nghiệm với đơn hàng và secret riêng ở môi trường kiểm thử trước khi cho phép hãng gửi sự kiện thật.

Không cần cấp thêm quyền UPDATE trực tiếp cho rl_OnlineStoreApi.
