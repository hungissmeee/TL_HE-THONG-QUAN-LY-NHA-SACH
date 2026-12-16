"""Cấu hình bất biến cho năm nhóm danh mục dùng chung của nhà sách."""

CATALOGS = {
    "authors": {
        "title": "QUẢN LÝ TÁC GIẢ",
        "add_label": "Thêm tác giả",
        "table": "TAC_GIA",
        "id_column": "MATG",
        "code_prefix": "TG",
        "headers": ["Mã tác giả", "Tên tác giả"],
        "fields": [
            ("MATG", "Mã tác giả:", "Ví dụ: TG001", 20, True),
            ("TENTG", "Tên tác giả:", "Nhập tên tác giả", 100, True),
        ],
    },
    "genres": {
        "title": "QUẢN LÝ THỂ LOẠI",
        "add_label": "Thêm thể loại",
        "table": "THE_LOAI",
        "id_column": "MATL",
        "code_prefix": "TL",
        "headers": ["Mã thể loại", "Tên thể loại"],
        "fields": [
            ("MATL", "Mã thể loại:", "Ví dụ: TL001", 20, True),
            ("TENTL", "Tên thể loại:", "Nhập tên thể loại", 100, True),
        ],
    },
    "publishers": {
        "title": "QUẢN LÝ NHÀ XUẤT BẢN",
        "add_label": "Thêm nhà xuất bản",
        "table": "NHA_XUAT_BAN",
        "id_column": "MANXB",
        "code_prefix": "NXB",
        "headers": ["Mã NXB", "Tên nhà xuất bản", "Địa chỉ"],
        "fields": [
            ("MANXB", "Mã nhà xuất bản:", "Ví dụ: NXB001", 20, True),
            ("TENNXB", "Tên nhà xuất bản:", "Nhập tên nhà xuất bản", 100, True),
            ("DIACHI", "Địa chỉ:", "Nhập địa chỉ (không bắt buộc)", 255, False),
        ],
    },
    "book_categories": {
        "title": "QUẢN LÝ DANH MỤC SÁCH",
        "add_label": "Thêm danh mục sách",
        "table": "DANH_MUC_SACH",
        "id_column": "MADMS",
        "code_prefix": "DMS",
        "headers": ["Mã danh mục", "Tên danh mục sách"],
        "fields": [
            ("MADMS", "Mã danh mục sách:", "Ví dụ: DMS001", 20, True),
            ("TENDMS", "Tên danh mục sách:", "Nhập tên danh mục sách", 100, True),
        ],
    },
    "brands": {
        "title": "QUẢN LÝ THƯƠNG HIỆU",
        "add_label": "Thêm thương hiệu",
        "table": "THUONG_HIEU",
        "id_column": "MATH",
        "code_prefix": "TH",
        "headers": ["Mã thương hiệu", "Tên thương hiệu", "Xuất xứ"],
        "fields": [
            ("MATH", "Mã thương hiệu:", "Ví dụ: TH001", 20, True),
            ("TENTH", "Tên thương hiệu:", "Nhập tên thương hiệu", 100, True),
            ("XUATXU", "Xuất xứ:", "Nhập xuất xứ (không bắt buộc)", 100, False),
        ],
    },
}
