# BookHub Web – Giai đoạn 2 (Frontend shell)

Frontend dùng React, TypeScript, Vite và lucide-react. Giao diện kế thừa palette từ ui/styles.py, sidebar 235px và nhóm điều hướng từ ui/main_windows.py.

## Chạy local

1. Chạy Redis và FastAPI theo hướng dẫn ở backend/README.md.
2. Cài Node.js 20 trở lên.
3. Tại thư mục web chạy npm install.
4. Chạy npm run dev.
5. Mở http://127.0.0.1:5173.

Vite proxy các request /api tới http://127.0.0.1:8000; có thể đổi bằng biến môi trường BOOKHUB_API_TARGET.

## Responsive

- Desktop trên 1100px: sidebar cố định 235px.
- Tablet và màn hình nhỏ hơn: sidebar chuyển thành drawer có lớp nền che.
- Mobile tối đa 640px: giảm padding, điều chỉnh topbar và nội dung; không scale toàn bộ trang.

## Phạm vi

Đã có màn hình đăng nhập SQL Login, khung điều hướng theo quyền backend, thông tin nhân viên, trang tổng quan, trạng thái tải/lỗi và đăng xuất. Các trang nghiệp vụ hiện chỉ là placeholder; chưa giả lập dữ liệu hay tuyên bố đã chuyển nghiệp vụ. Từng phân hệ sẽ được nối API/service lần lượt ở các giai đoạn sau.
