# Kế hoạch chuyển ứng dụng desktop sang web

## Nguyên tắc

1. Nhánh làm việc: `refactor-web`, phát triển trên nền `refactor-sqlserver`.
2. Ứng dụng desktop tiếp tục được giữ nguyên làm mốc đối chiếu nghiệp vụ.
3. Tái sử dụng `core/*/service.py`, `core/*/repository.py` và SQL objects hiện tại; không viết lại nghiệp vụ ở React.
4. Backend là nơi xác thực, phân quyền, kiểm tra dữ liệu và gọi Service/Repository. Trình duyệt không kết nối trực tiếp SQL Server.
5. Mọi kết nối backend phải sử dụng đúng SQL Login của phiên người dùng vì SQL objects kiểm tra `ORIGINAL_LOGIN()`, `IS_ROLEMEMBER()` và danh tính nhân viên.
6. Không dùng chung SQL connection giữa người dùng; connection thuộc vòng đời từng request và phải được đóng sau khi xử lý.
7. Giao diện desktop 1600×750 là mốc so sánh ban đầu; web dùng responsive layout thực, không scale toàn bộ trang.

## Trạng thái triển khai tại 01/12/2026

| Giai đoạn | Trạng thái | Ghi chú |
|---|---|---|
| 1. Backend, xác thực và session | Đã triển khai nền tảng | SQL Login riêng, kiểm tra identity/role, CSRF, session idle 30 phút và tối đa 8 giờ. Store hiện ở RAM một tiến trình, chưa dùng Redis/kho dùng chung. |
| 2. Frontend shell và responsive | Đã triển khai cơ bản | React/TypeScript, đăng nhập, sidebar drawer, bảng cuộn ngang, dialog responsive. Chưa có đo kiểm Playwright ở nhiều viewport cho đến khi workflow E2E chạy. |
| 3. Danh mục và sản phẩm | Đã có API và trang web | Có sản phẩm và bốn danh mục. Cần kiểm thử đối chiếu với SQL Server thật. |
| 4. Nhập kho, nhà cung cấp, hóa đơn, đổi trả, khuyến mãi | Đã có API và trang web | Sử dụng Service/Repository hiện tại và SQL objects cho kiểm tra cuối cùng. Cần kiểm thử giao dịch trên database thử nghiệm. |
| 5. Ca làm việc, nhân sự và báo cáo | Đã có API và trang web | Đã có trang nhân viên, ca và trung tâm báo cáo; báo cáo có xuất Excel. Cần đối chiếu dữ liệu báo cáo với desktop. |
| 6. Kiểm thử hồi quy, triển khai và bàn giao | Đang hoàn thiện | CI unit/API và frontend build đã có; bổ sung Playwright E2E. SQL Server integration test, HTTPS production, secrets, log, backup và kiểm thử vận hành vẫn cần môi trường thật. |

## Chi tiết đã triển khai

### Backend và xác thực

- FastAPI, SQL Login riêng theo nhân viên, kiểm tra `ORIGINAL_LOGIN()`, hồ sơ `NHAN_VIEN` và role SQL.
- Cookie session HttpOnly; cookie CSRF double-submit cho mutation.
- Session idle timeout và absolute timeout; rate limit đăng nhập sai.
- Mỗi request xác thực lại SQL identity và mở/đóng connection riêng.
- API login, me, logout và change-password.
- Các router API cho sản phẩm, danh mục, nhà cung cấp, phiếu nhập, hóa đơn, khuyến mãi, đổi trả, nhân viên, ca và báo cáo.
- Báo cáo dùng lại `BaoCaoService/BaoCaoRepository`, có 15 mẫu và xuất XLSX.

### Frontend

- React + TypeScript + Vite.
- Login, sidebar, topbar, profile, logout và đổi mật khẩu SQL.
- Responsive desktop/tablet/mobile; bảng hỗ trợ cuộn ngang, dialog giới hạn chiều cao viewport.
- Các trang nghiệp vụ sản phẩm, danh mục, nhà cung cấp, nhập kho, hóa đơn, khuyến mãi, đổi trả, nhân viên, ca làm việc và trung tâm báo cáo.

## Việc còn phải làm trước khi phát hành

1. Chạy kiểm thử tích hợp trên SQL Server thử nghiệm, dùng tài khoản từng vai trò và xác nhận toàn bộ Stored Procedure/role.
2. Đối chiếu dữ liệu đầu ra của 15 mẫu báo cáo web với ứng dụng desktop, đặc biệt báo cáo hóa đơn hủy, doanh thu sau hoàn, thẻ kho và tồn kho.
3. Chạy Playwright trên workflow CI và kiểm tra desktop 1600×750, tablet, mobile.
4. Chuyển session store sang kho dùng chung nếu cần nhiều worker/instance; không chạy nhiều worker với store RAM.
5. Hoàn thiện HTTPS, `BOOKSTORE_COOKIE_SECURE=true`, quản lý secrets, logging, backup/restore và hướng dẫn production.

