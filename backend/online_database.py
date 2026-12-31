"""Kết nối SQL Server bằng tài khoản dịch vụ riêng cho storefront."""

from __future__ import annotations

import os

import pyodbc

from database.connection import Database


def connect_online_database():
    """Mở kết nối bằng SQL Login online có quyền giới hạn bởi rl_OnlineStoreApi."""
    username = os.getenv("BOOKSTORE_ONLINE_SQL_USER", "").strip()
    password = os.getenv("BOOKSTORE_ONLINE_SQL_PASSWORD", "")
    if not username or not password:
        raise RuntimeError(
            "Chưa cấu hình BOOKSTORE_ONLINE_SQL_USER/BOOKSTORE_ONLINE_SQL_PASSWORD."
        )

    connection_string = Database().connection_string(username, password)
    return pyodbc.connect(connection_string, timeout=8, autocommit=False)


def require_vietnam_clock(connection):
    """Do not let expiry workers run against the legacy UTC schema."""
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT CONVERT(nvarchar(32), value) FROM sys.extended_properties
            WHERE class=0 AND name=N'BookHub.TimeZone';
        """)
        if cursor.fetchval() != "+07:00":
            raise RuntimeError(
                "CSDL chưa dùng GMT+7. Sao lưu và chạy ChuyenGioVietNam.sql trước khi khởi động BookHub."
            )
    finally:
        cursor.close()
