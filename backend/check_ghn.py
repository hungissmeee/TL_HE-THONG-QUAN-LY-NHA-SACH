"""Read-only check of the two local conditions behind the Shop's GHN button."""

from contextlib import closing

import pyodbc

from backend import ghn, ghn_orders
from backend.online_database import connect_online_database


def problems() -> list[str]:
    _, invalid = ghn.read_config()
    errors = [f"{name} bị thiếu hoặc sai định dạng. Kiểm tra .env ở thư mục gốc." for name in invalid]
    try:
        with closing(connect_online_database()) as db, closing(db.cursor()) as cursor:
            if not ghn_orders.installed(cursor):
                errors.append(
                    "Tài khoản SQL của Shop chưa thấy đủ cấu trúc GHN. Kiểm tra database, "
                    "quyền rl_OnlineStoreApi và database/upgrade_ghn.sql."
                )
    except RuntimeError:
        errors.append("Kiểm tra BOOKSTORE_ONLINE_SQL_USER và BOOKSTORE_ONLINE_SQL_PASSWORD trong .env.")
    except pyodbc.Error:
        errors.append("Không kiểm tra được SQL Server. Kiểm tra kết nối và quyền của tài khoản Shop.")
    return errors


def main() -> int:
    errors = problems()
    if errors:
        for error in errors:
            print(f"[GHN] {error}")
        return 1
    print("[GHN] Cấu hình cục bộ và cấu trúc SQL đã sẵn sàng. Hãy thử lấy phí trong Shop để kiểm tra API GHN.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
