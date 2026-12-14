"""Kết nối SQL Server bằng tài khoản dịch vụ riêng cho storefront."""

from __future__ import annotations

import os

import pyodbc


def _odbc_value(value: str) -> str:
    return "{" + str(value).replace("}", "}}") + "}"


def connect_online_database():
    """Mở kết nối bằng SQL Login online có quyền giới hạn bởi rl_OnlineStoreApi."""
    username = os.getenv("BOOKSTORE_ONLINE_SQL_USER", "").strip()
    password = os.getenv("BOOKSTORE_ONLINE_SQL_PASSWORD", "")
    if not username or not password:
        raise RuntimeError(
            "Chưa cấu hình BOOKSTORE_ONLINE_SQL_USER/BOOKSTORE_ONLINE_SQL_PASSWORD."
        )

    driver = os.getenv("BOOKSTORE_SQL_DRIVER", "ODBC Driver 18 for SQL Server")
    server = os.getenv("BOOKSTORE_SQL_SERVER", "localhost")
    database = os.getenv("BOOKSTORE_SQL_DATABASE", "CSDLQLNHASACH")
    encrypt = os.getenv("BOOKSTORE_SQL_ENCRYPT", "yes")
    trust_certificate = os.getenv("BOOKSTORE_TRUST_SERVER_CERTIFICATE", "yes")
    connection_string = (
        f"DRIVER={_odbc_value(driver)};"
        f"SERVER={_odbc_value(server)};"
        f"DATABASE={_odbc_value(database)};"
        f"UID={_odbc_value(username)};"
        f"PWD={_odbc_value(password)};"
        f"Encrypt={encrypt};"
        f"TrustServerCertificate={trust_certificate};"
    )
    return pyodbc.connect(connection_string, timeout=8, autocommit=False)
