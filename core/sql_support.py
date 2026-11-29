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



def fetch_paged_rows(
    cursor,
    select_sql,
    params=(),
    *,
    offset=0,
    page_size=50,
    sort_by=None,
    sort_order="ASC",
    sort_columns=None,
    default_sort_by=None,
    tie_breaker=None,
):
    """Thực thi truy vấn phân trang SQL Server với sort key được whitelist.

    select_sql phải là một SELECT không có ORDER BY hoặc dấu chấm phẩy cuối.
    Hàm bọc SELECT trong CTE, đếm tổng số bản ghi sau lọc bằng COUNT_BIG OVER,
    rồi mới áp dụng ORDER BY/OFFSET/FETCH. Mỗi trang vì vậy có thứ tự ổn định
    trên toàn bộ tập kết quả, không phụ thuộc vào số dòng đã render ở giao diện.
    """
    try:
        offset = int(offset)
        page_size = int(page_size)
    except (TypeError, ValueError):
        raise ValueError("Thông số phân trang không hợp lệ.")

    if offset < 0:
        raise ValueError("Vị trí bắt đầu trang không được âm.")
    if page_size < 1 or page_size > 200:
        raise ValueError("Kích thước trang phải nằm trong khoảng 1 đến 200.")

    sort_columns = dict(sort_columns or {})
    if not sort_columns:
        raise ValueError("Chưa cấu hình các cột được phép sắp xếp.")
    if default_sort_by not in sort_columns:
        raise ValueError("Cột sắp xếp mặc định không hợp lệ.")

    selected_key = sort_by if sort_by in sort_columns else default_sort_by
    sort_expression = sort_columns[selected_key]
    direction = str(sort_order or "ASC").strip().upper()
    if direction not in {"ASC", "DESC"}:
        direction = "ASC"

    # Các biểu thức ORDER BY chỉ được lấy từ map hằng số do Repository cung cấp.
    # Không nhận tên cột SQL trực tiếp từ đầu vào giao diện.
    tie_breakers = (
        list(tie_breaker)
        if isinstance(tie_breaker, (list, tuple))
        else ([tie_breaker] if tie_breaker else [])
    )
    for expression in [sort_expression, *tie_breakers]:
        if expression is None:
            continue
        if (
            not isinstance(expression, str)
            or len(expression) < 3
            or expression[0] != "["
            or expression[-1] != "]"
            or not expression[1:-1].replace("_", "").isalnum()
        ):
            raise ValueError("Biểu thức sắp xếp SQL không hợp lệ.")

    tie_clause = "".join(
        f", {expression} ASC"
        for expression in tie_breakers
        if expression.casefold() != sort_expression.casefold()
    )

    base_query = str(select_sql or "").strip().rstrip(";")
    if not base_query[:6].casefold() == "select":
        raise ValueError("Truy vấn phân trang phải bắt đầu bằng SELECT.")

    paged_sql = f"""
        WITH FilteredRows AS (
            {base_query}
        )
        SELECT FilteredRows.*, COUNT_BIG(*) OVER () AS __TOTAL_COUNT
        FROM FilteredRows
        ORDER BY {sort_expression} {direction}{tie_clause}
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """
    query_params = tuple(params or ()) + (offset, page_size)
    cursor.execute(paged_sql, *query_params)
    fetched = cursor.fetchall()

    if not fetched:
        # Trang đầu rỗng nghĩa là tập kết quả hiện tại không có bản ghi.
        # Trang sau rỗng có thể do dữ liệu vừa bị thay đổi; caller giữ total cũ.
        return [], (0 if offset == 0 else None)

    rows = []
    total_count = int(tuple(fetched[0])[-1] or 0)
    for row in fetched:
        values = tuple(row)
        rows.append(values[:-1])
    return rows, total_count
