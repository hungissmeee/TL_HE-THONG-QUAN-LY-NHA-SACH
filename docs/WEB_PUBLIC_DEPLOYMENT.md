# Triển khai Web qua DDNS và Internet

## Kiến trúc

Sử dụng Caddy phục vụ frontend đã build và reverse proxy API:

- TCP 80: nhận HTTP và chuyển hướng sang HTTPS.
- TCP 443: phục vụ React và API qua HTTPS.
- FastAPI: chỉ lắng nghe `127.0.0.1:8000`.
- SQL Server: không mở cổng SQL ra Internet.

Frontend dùng đường dẫn API tương đối `/api`, vì vậy không cần cấu hình domain riêng trong React hoặc bật CORS khi frontend và backend cùng hostname.

## Điều kiện

1. Có hostname DDNS đầy đủ, ví dụ `ten-may.ddns.net`, cập nhật đúng IP WAN hiện tại.
2. DNS từ mạng ngoài phân giải hostname về IP WAN.
3. Router có thể chuyển tiếp TCP 80 và 443 đến máy chạy Caddy.
4. Máy chủ có IP LAN cố định.
5. IP WAN phải truy cập được từ Internet. Nếu router nằm sau CGNAT, port forwarding thông thường sẽ không hoạt động.

## Cấu hình router và firewall

Tạo hai quy tắc chuyển tiếp:

| Giao thức | Cổng ngoài | Máy đích trong LAN | Cổng đích |
|---|---:|---|---:|
| TCP | 80 | IP LAN máy chủ | 80 |
| TCP | 443 | IP LAN máy chủ | 443 |

Cho phép TCP 80/443 trên firewall máy chủ. Không chuyển tiếp TCP 8000, 5173 hoặc 1433 (SQL Server) ra Internet.

## Build frontend

Từ thư mục `web`:

```bash
npm ci
npm run build
```

Kết quả nằm trong `web/dist`. Không chạy Vite dev server trên Internet.

## Chạy backend

Cấu hình biến môi trường trong môi trường chạy backend:

```text
BOOKSTORE_COOKIE_SECURE=true
BOOKSTORE_WEB_ALLOWED_ORIGINS=
BOOKSTORE_SESSION_IDLE_SECONDS=1800
BOOKSTORE_SESSION_ABSOLUTE_SECONDS=28800
```

Đồng thời cấu hình các biến `BOOKSTORE_SQL_*` theo SQL Server thực tế. Với môi trường production, nên dùng chứng chỉ SQL Server được tin cậy và đặt `BOOKSTORE_TRUST_SERVER_CERTIFICATE=no`.

Chạy từ thư mục gốc dự án:

```bash
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips=127.0.0.1
```

Giữ `--workers 1`: session và giới hạn đăng nhập sai hiện lưu trong RAM của một tiến trình. Khởi động lại backend sẽ làm người dùng phải đăng nhập lại.

## Cấu hình Caddy

Tệp mẫu nằm ở `deploy/Caddyfile`. Đặt hai biến môi trường cho tiến trình Caddy:

- `BOOKSTORE_DOMAIN`: hostname DDNS đầy đủ, ví dụ `ten-may.ddns.net` (không thêm `http://` hoặc `https://`).
- `BOOKSTORE_WEB_ROOT`: đường dẫn tuyệt đối tới thư mục `web/dist`.

Ví dụ Linux:

```bash
export BOOKSTORE_DOMAIN="ten-may.ddns.net"
export BOOKSTORE_WEB_ROOT="/opt/bookstore/web/dist"
sudo -E caddy run --config deploy/Caddyfile
```

Đây là lệnh chạy thử ở foreground. Khi vận hành lâu dài, cài Caddy thành service để tự khởi động cùng máy chủ và cấp quyền đọc thư mục `web/dist` cho user chạy Caddy. Khi chạy Caddy dưới systemd, cần đặt hai biến trên trong môi trường của chính service; biến export ở terminal không tự truyền sang systemd service.

Caddy tự xin và gia hạn chứng chỉ HTTPS cho hostname nếu DNS trỏ đúng và challenge từ Internet tới được máy chủ qua cổng 80/443. Không cần tự tạo hoặc mua chứng chỉ SSL. Khi chứng chỉ chưa được cấp, kiểm tra DNS, port forwarding, firewall và log Caddy.

## Kiểm tra

1. Trên máy chủ, backend phải phản hồi tại `http://127.0.0.1:8000/api/v1/health/live`.
2. Mở hostname từ mạng ngoài, ví dụ dùng 4G/5G thay vì cùng Wi-Fi.
3. Truy cập `https://<hostname-ddns>`; HTTP phải chuyển hướng sang HTTPS.
4. Xác nhận login hoạt động và cookie session có thuộc tính Secure.
5. Kiểm tra cổng 8000 và cổng SQL Server không truy cập được từ Internet.

## Giới hạn và lưu ý bảo mật

- DDNS chỉ cập nhật bản ghi DNS theo IP; nó không tự mở cổng router và không vượt qua CGNAT.
- Nếu ISP dùng CGNAT hoặc chặn kết nối vào, cần dùng tunnel (ví dụ Cloudflare Tunnel) hoặc VPS làm reverse proxy.
- Không gửi mật khẩu SQL qua HTTP thuần, không log mật khẩu và không mở SQL Server trực tiếp cho Internet.
- Backend hiện giữ mật khẩu SQL Login trong RAM để kết nối theo danh tính từng nhân viên; session cũng ở RAM. Cần đánh giá bảo mật, backup, giám sát và phương án vận hành trước khi dùng với dữ liệu thật.
- Cấu hình hiện tại phù hợp một máy backend/worker, chưa phù hợp chạy nhiều instance.
