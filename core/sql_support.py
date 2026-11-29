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



def fetch_keyset_rows(
    cursor,
    select_sql,
    params=(),
    *,
    page_cursor=None,
    page_size=50,
    sort_by=None,
    sort_order="ASC",
    sort_columns=None,
    default_sort_by=None,
    tie_breaker=None,
):
    """Truy vấn trang tiếp theo bằng keyset/seek predicate trên SQL Server.

    Chỉ trang đầu tính tổng số bản ghi. Các trang tiếp theo dùng TOP(page_size+1)
    để xác định còn dữ liệu mà không cần OFFSET hoặc COUNT toàn tập lần nữa.
    page_cursor có dạng (null_rank, sort_value, tie_value).
    """
    try:
        page_size = int(page_size)
    except (TypeError, ValueError):
        raise ValueError("Kích thước trang không hợp lệ.")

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

    tie_expression = tie_breaker
    if isinstance(tie_expression, (list, tuple)):
        if len(tie_expression) != 1:
            raise ValueError("Keyset hiện yêu cầu đúng một khóa phụ duy nhất.")
        tie_expression = tie_expression[0]
    if not tie_expression:
        raise ValueError("Keyset cần một khóa duy nhất để bảo đảm thứ tự ổn định.")

    for expression in (sort_expression, tie_expression):
        if (
            not isinstance(expression, str)
            or len(expression) < 3
            or expression[0] != "["
            or expression[-1] != "]"
            or not expression[1:-1].replace("_", "").isalnum()
        ):
            raise ValueError("Biểu thức sắp xếp SQL không hợp lệ.")

    base_query = str(select_sql or "").strip().rstrip(";")
    if base_query[:6].casefold() != "select":
        raise ValueError("Truy vấn keyset phải bắt đầu bằng SELECT.")

    same_key = sort_expression.casefold() == tie_expression.casefold()
    order_clause = f"__SORT_NULL ASC, __SORT_VALUE {direction}"
    if not same_key:
        order_clause += ", __TIE_VALUE ASC"

    seek_sql = ""
    seek_params = ()
    if page_cursor is not None:
        try:
            null_rank, last_sort_value, last_tie_value = page_cursor
            null_rank = int(null_rank)
            if null_rank not in (0, 1):
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError("Con trỏ phân trang không hợp lệ.")

        if same_key:
            if null_rank == 1:
                seek_sql = "WHERE 1 = 0"
            else:
                operator = ">" if direction == "ASC" else "<"
                seek_sql = f"WHERE __SORT_VALUE {operator} ?"
                seek_params = (last_sort_value,)
        elif null_rank == 1:
            seek_sql = "WHERE __SORT_NULL = 1 AND __TIE_VALUE > ?"
            seek_params = (last_tie_value,)
        else:
            operator = ">" if direction == "ASC" else "<"
            seek_sql = f"""
                WHERE __SORT_NULL = 1
                   OR (
                        __SORT_NULL = 0
                        AND (
                            __SORT_VALUE {operator} ?
                            OR (
                                __SORT_VALUE = ?
                                AND __TIE_VALUE > ?
                            )
                        )
                   )
            """
            seek_params = (
                last_sort_value, last_sort_value, last_tie_value
            )

    include_total = page_cursor is None
    if include_total:
        cte_sql = f"""
            WITH FilteredRows AS (
                {base_query}
            ),
            CountedRows AS (
                SELECT FilteredRows.*, COUNT_BIG(*) OVER () AS __TOTAL_COUNT
                FROM FilteredRows
            ),
            KeyedRows AS (
                SELECT
                    CountedRows.*,
                    CASE WHEN {sort_expression} IS NULL THEN 1 ELSE 0 END
                        AS __SORT_NULL,
                    {sort_expression} AS __SORT_VALUE,
                    {tie_expression} AS __TIE_VALUE
                FROM CountedRows
            )
        """
    else:
        cte_sql = f"""
            WITH FilteredRows AS (
                {base_query}
            ),
            KeyedRows AS (
                SELECT
                    FilteredRows.*,
                    CASE WHEN {sort_expression} IS NULL THEN 1 ELSE 0 END
                        AS __SORT_NULL,
                    {sort_expression} AS __SORT_VALUE,
                    {tie_expression} AS __TIE_VALUE
                FROM FilteredRows
            )
        """

    paged_sql = f"""
        {cte_sql}
        SELECT TOP (?) *
        FROM KeyedRows
        {seek_sql}
        ORDER BY {order_clause}
    """
    query_params = tuple(params or ()) + (page_size + 1,) + tuple(seek_params)
    cursor.execute(paged_sql, *query_params)
    fetched = cursor.fetchall()

    if not fetched:
        return [], (0 if include_total else None), None, False

    has_more = len(fetched) > page_size
    fetched = fetched[:page_size]

    rows = []
    if include_total:
        total_count = int(tuple(fetched[0])[-4] or 0)
        for row in fetched:
            rows.append(tuple(row)[:-4])
        cursor_values = tuple(fetched[-1])[-3:]
    else:
        total_count = None
        for row in fetched:
            rows.append(tuple(row)[:-3])
        cursor_values = tuple(fetched[-1])[-3:]

    next_cursor = (
        int(cursor_values[0]),
        cursor_values[1],
        cursor_values[2],
    )
    return rows, total_count, next_cursor, has_more
