"""Tiện ích lấy kết nối SQL mà không phụ thuộc vào giao diện Desktop hay Web."""

def resolve_connection(connection_source):
    """Lấy connection từ Database Desktop, callable dependency hoặc connection trực tiếp.

    Backend nên truyền một callable trả về connection dành riêng cho request.
    Desktop có thể truyền đối tượng Database hiện tại.
    Repository không tự đóng connection vì quyền sở hữu vòng đời thuộc về nơi
    tạo connection (Desktop Database hoặc dependency của Backend).
    """
    if connection_source is None:
        raise RuntimeError("Chưa cấu hình nguồn kết nối SQL Server.")

    getter = getattr(connection_source, "get_connection", None)
    if callable(getter):
        connection = getter()
    elif callable(connection_source) and not callable(
        getattr(connection_source, "cursor", None)
    ):
        connection = connection_source()
    else:
        connection = connection_source

    if connection is None:
        raise RuntimeError("Chưa có kết nối SQL Server.")
    return connection


def assert_employee_identity(cursor, employee_code):
    """Đối chiếu nhân viên lập chứng từ với SQL login thực tế.

    Chỉ SQL login admin mới được lập chứng từ không gắn nhân viên (hoặc
    gắn hồ sơ admin). Không tin mã nhân viên/cờ Admin do giao diện truyền lên.
    Trả về True khi phiên SQL thực sự là Admin.
    """
    cursor.execute("""
        SELECT LOWER(LTRIM(RTRIM(ORIGINAL_LOGIN())))
    """)
    row = cursor.fetchone()
    login = str(row[0] or "").strip() if row else ""
    code = str(employee_code or "").strip()

    if not login:
        raise PermissionError("Không xác định được tài khoản SQL Server đang đăng nhập.")

    normalized_login = login.casefold()
    normalized_code = code.casefold()

    if normalized_login == "admin":
        if normalized_code and normalized_code != "admin":
            raise PermissionError(
                "Tài khoản Admin không được ghi chứng từ dưới mã nhân viên khác."
            )
        return True

    if not normalized_code or normalized_login != normalized_code:
        raise PermissionError(
            "Tài khoản SQL Server không khớp với nhân viên lập chứng từ."
        )
    return False


def restore_and_activate_product(cursor, product_code, quantity):
    """Kích hoạt lại sản phẩm và cộng tồn kho trong cùng transaction."""
    cursor.execute("""
        UPDATE dbo.SAN_PHAM
        SET IS_DELETED = 0,
            SLTON = ISNULL(SLTON, 0) + ?
        WHERE MASP = ?
    """, quantity, product_code)
    return cursor.rowcount == 1
