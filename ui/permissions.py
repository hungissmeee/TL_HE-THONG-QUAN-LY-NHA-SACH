"""Các tiện ích phân quyền dùng chung cho giao diện nhà sách."""

ROLE_PAGE_ACCESS = {
    "Quản lý": (
        "home", "products", "suppliers", "imports", "invoices",
        "returns", "promotions", "authors", "genres", "publishers", "brands",
        "shifts", "report_center",
    ),
    "Thu ngân": ("home", "products", "invoices", "shifts"),
    "Nhân viên kho": (
        "home", "products", "suppliers", "imports", "authors",
        "genres", "publishers", "brands", "shifts",
    ),
    "Kế toán": (
        "home", "products", "suppliers", "imports", "invoices",
        "returns", "shifts", "report_center",
    ),
}

ALL_PAGE_KEYS = frozenset(
    page for pages in ROLE_PAGE_ACCESS.values() for page in pages
) | {"employees"}


def is_admin_account(username):
    """Nhận diện tài khoản quản trị hệ thống, không phân biệt hoa thường."""
    return str(username or "").strip().casefold() == "admin"


def allowed_pages_for_user(username, employee_role, role_page_access, all_page_keys):
    """Trả về các trang được phép mở; Admin được truy cập toàn bộ trang."""
    if is_admin_account(username):
        return set(all_page_keys)
    role = str(employee_role or "").strip().casefold()
    allowed = next(
        (
            pages for role_name, pages in role_page_access.items()
            if role_name.casefold() == role
        ),
        ("home",),
    )
    return set(allowed)


def current_employee_role(db):
    """Lấy vai trò của tài khoản đang đăng nhập; không suy đoán khi lỗi."""
    username = str(getattr(db, "username", "") or "").strip()
    if is_admin_account(username):
        return "Quản trị hệ thống"
    if not username:
        return ""
    try:
        from core.nhan_vien.repository import NhanVienRepository

        employee = NhanVienRepository(db).get_employee(username)
        return str(employee[2] or "").strip() if employee else ""
    except Exception:
        return ""


def can_access_page(username, employee_role, page_key):
    """Kiểm tra quyền mở phân hệ theo chính sách sidebar."""
    if is_admin_account(username):
        return str(page_key or "").strip() in ALL_PAGE_KEYS
    role = str(employee_role or "").strip().casefold()
    allowed = next(
        (
            pages for role_name, pages in ROLE_PAGE_ACCESS.items()
            if role_name.casefold() == role
        ),
        ("home",),
    )
    return str(page_key or "").strip() in allowed


def can_view_page(db, page_key):
    """Kiểm tra quyền mở trang đích của liên kết."""
    username = str(getattr(db, "username", "") or "").strip()
    role = current_employee_role(db)
    return can_access_page(username, role, page_key)


def can_view_shift_record(db, shift_id):
    """Chỉ mở ca trong phạm vi mà vai trò hiện tại được phép truy cập."""
    username = str(getattr(db, "username", "") or "").strip()
    role = current_employee_role(db).strip().casefold()
    if not can_access_page(username, role, "shifts"):
        return False
    if role in {"quản trị hệ thống", "quản lý"}:
        return True
    if not username:
        return False
    try:
        from core.ca_lam_viec.repository import CaLamViecRepository

        rows = CaLamViecRepository(db).list_employee_shifts(
            username, is_accountant=(role == "kế toán")
        )
        return any(int(row[0]) == int(shift_id) for row in rows)
    except Exception:
        return False


def can_view_reference(db, page_key, record_id=None):
    """Quyền xem đích tham chiếu; mã ca còn phải thỏa phạm vi bản ghi."""
    if not can_view_page(db, page_key):
        return False
    if page_key == "shifts":
        return (
            record_id is not None
            and can_view_shift_record(db, record_id)
        )
    return True
