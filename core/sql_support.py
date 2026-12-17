"""Tiện ích lấy kết nối SQL Server cho các repository."""


def resolve_connection(connection_source):
    """Lấy kết nối từ Database, hàm cung cấp kết nối hoặc kết nối có sẵn.

    Nơi tạo kết nối chịu trách nhiệm đóng sau khi dùng.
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
