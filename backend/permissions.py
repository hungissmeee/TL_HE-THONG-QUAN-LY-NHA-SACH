"""Phân quyền truy cập các trang quản trị BookHub."""

ROLE_PAGE_ACCESS = {
    "Quản lý": (
        "home", "products", "product_groups", "suppliers", "imports", "stock_issues", "invoices", "customers",
        "returns", "promotions", "book_vote", "authors", "genres", "publishers", "brands", "book_categories", "online_orders", "chat",
        "employees", "shifts", "report_center",
    ),
    "Thu ngân": ("home", "products", "invoices", "shifts"),
    "Nhân viên kho": (
        "home", "products", "product_groups", "suppliers", "imports", "stock_issues", "online_orders", "chat", "authors",
        "genres", "publishers", "brands", "book_categories", "shifts",
    ),
    "Kế toán": (
        "home", "products", "suppliers", "imports", "stock_issues", "invoices",
        "returns", "book_categories", "shifts", "report_center",
    ),
}

ALL_PAGE_KEYS = frozenset(
    page for pages in ROLE_PAGE_ACCESS.values() for page in pages
) | {"employees", "online_orders"}

SQL_ROLE_TO_DISPLAY = {
    "rl_QuanLy": "Quản lý",
    "rl_ThuNgan": "Thu ngân",
    "rl_NhanVienKho": "Nhân viên kho",
    "rl_KeToan": "Kế toán",
}


def permissions_for(username: str, role: str) -> list[str]:
    if str(username or "").strip().casefold() == "admin":
        return sorted(ALL_PAGE_KEYS)
    for role_name, pages in ROLE_PAGE_ACCESS.items():
        if role_name.casefold() == str(role or "").strip().casefold():
            return sorted(pages)
    return ["home"]
