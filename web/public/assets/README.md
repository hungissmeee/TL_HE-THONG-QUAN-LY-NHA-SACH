# Tài nguyên tĩnh của BookHub Online

Các tệp trong thư mục này được Vite phục vụ trực tiếp từ thư mục `public`.
Khi sử dụng trong giao diện, bỏ tiền tố `public` khỏi đường dẫn.

```text
web/public/assets/
├── README.md
├── products/
│   ├── README.md
│   ├── placeholder.svg
│   └── SP001.webp
├── categories/
│   └── README.md
└── banners/
    └── README.md
```

Đường dẫn ví dụ:

- Ảnh sản phẩm: `/assets/products/SP001.webp`
- Ảnh danh mục: `/assets/categories/manga.webp`
- Banner: `/assets/banners/home-main.webp`

Ảnh sản phẩm được đặt thủ công. Hệ thống không tự tìm ISBN, không tìm ảnh trên Internet
và không tải ảnh từ dịch vụ bên ngoài.
