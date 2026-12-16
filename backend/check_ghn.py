"""Read-only check of the local configuration and SQL access used by Shop checkout."""

import argparse
from contextlib import closing
from decimal import Decimal

import pyodbc
from fastapi import HTTPException

from backend import ghn
from backend.online_database import connect_online_database


class SetupError(Exception):
    """A diagnostic suitable for the local operator, without credentials."""


def check_database(cursor) -> None:
    cursor.execute("""
        SELECT IS_ROLEMEMBER(N'rl_OnlineStoreApi'),
               OBJECT_ID(N'dbo.GIO_HANG', N'U'), OBJECT_ID(N'dbo.VAN_DON', N'U'),
               OBJECT_ID(N'dbo.vw_SoLuongGiuOnline', N'V');
    """)
    member, *base_objects = cursor.fetchone()
    if member is None or None in base_objects:
        raise SetupError(
            "Chưa thấy đủ cấu trúc BookHub Online. Kiểm tra BOOKSTORE_SQL_SERVER, "
            "BOOKSTORE_SQL_DATABASE và quyền của tài khoản Shop."
        )
    if member != 1:
        raise SetupError("Tài khoản SQL của Shop chưa thuộc rl_OnlineStoreApi. Kiểm tra mục 3 của docs/ONLINE_DATABASE_SETUP.md.")


def missing_access(cursor) -> list[str]:
    cursor.execute("""
        SELECT HAS_PERMS_BY_NAME(N'dbo.GHN_DON_HANG', N'OBJECT', N'SELECT'),
               HAS_PERMS_BY_NAME(N'dbo.GHN_DON_HANG', N'OBJECT', N'INSERT'),
               HAS_PERMS_BY_NAME(N'dbo.GHN_VAN_DON', N'OBJECT', N'SELECT'),
               HAS_PERMS_BY_NAME(N'dbo.sp_DongBoGHN', N'OBJECT', N'EXECUTE');
    """)
    permissions = ("GHN_DON_HANG (SELECT)", "GHN_DON_HANG (INSERT)",
                   "GHN_VAN_DON (SELECT)", "sp_DongBoGHN (EXECUTE)")
    return [name for name, granted in zip(permissions, cursor.fetchone()) if granted != 1]


def sql_error(exc: pyodbc.Error) -> str:
    # Never include the raw ODBC message. It can contain connection details.
    state = exc.args[0] if exc.args else ""
    if state in ("IM002", "IM003"):
        return "Kiểm tra ODBC Driver và BOOKSTORE_SQL_DRIVER."
    if state == "28000":
        return "SQL Server từ chối đăng nhập. Kiểm tra tài khoản Shop và quyền mở BOOKSTORE_SQL_DATABASE."
    if state in ("08001", "08S01", "HYT00", "HYT01"):
        return "Không kết nối được SQL Server. Kiểm tra BOOKSTORE_SQL_SERVER, dịch vụ SQL và chứng chỉ."
    return "Không kiểm tra được SQL Server. Kiểm tra kết nối và quyền của tài khoản Shop."


def problems() -> list[str]:
    _, invalid = ghn.read_config()
    errors = [f"{name} bị thiếu hoặc sai định dạng. Kiểm tra .env ở thư mục gốc." for name in invalid]
    try:
        with closing(connect_online_database()) as db, closing(db.cursor()) as cursor:
            check_database(cursor)
            missing = missing_access(cursor)
            if missing:
                errors.append("Shop thiếu đối tượng hoặc quyền " + ", ".join(missing)
                              + ". Chạy database/upgrade_ghn.sql trên đúng database của Shop.")
    except SetupError as exc:
        errors.append(str(exc))
    except RuntimeError:
        errors.append("Kiểm tra BOOKSTORE_ONLINE_SQL_USER và BOOKSTORE_ONLINE_SQL_PASSWORD trong .env.")
    except pyodbc.Error as exc:
        errors.append(sql_error(exc))
    return errors


def check_shop(config: ghn.Config) -> None:
    offset = 0
    for _ in range(50):
        data = ghn.request(config, ghn.SHOP_LIST, query={"offset": offset, "limit": 20})
        shops = data.get("shops")
        if not isinstance(shops, list) or not all(isinstance(shop, dict) for shop in shops):
            raise ghn.bad_response()
        for shop in shops:
            if shop.get("_id") == config.shop_id:
                if shop.get("status") != 1:
                    raise SetupError("Cửa hàng GHN chưa ở trạng thái hoạt động.")
                return
        next_offset = data.get("last_offset")
        if not shops or next_offset in (None, 0):
            break
        if type(next_offset) is not int or next_offset <= offset:
            raise SetupError("Không đọc được trang tiếp theo trong danh sách cửa hàng GHN.")
        offset = next_offset
    else:
        raise SetupError("Chưa kiểm tra hết danh sách cửa hàng. Hãy đối chiếu Shop ID trên GHN.")
    raise SetupError(
        "Token không truy cập được Shop ID đã cấu hình. Dùng mã cửa hàng (_id), "
        "kiểm tra lại nếu đang điền mã khách hàng (client_id)."
    )


def check_api(config: ghn.Config) -> None:
    print(f"[GHN] Đang kiểm tra tài khoản trên {config.environment}.")
    check_shop(config)
    print("[GHN] Token truy cập được cửa hàng đang hoạt động. Đang tra địa chỉ mẫu GHN.")
    # Public example from GHN Calculate Fee. Never read a real customer's address.
    _, _, route = ghn.destination(config, "Hồ Chí Minh", "Phường Vũng Tàu", "15 Thùy Vân")
    print("[GHN] Đã tra được tỉnh và phường. Đang tính phí COD cho một sản phẩm.")
    package = ghn.parcel(1, Decimal(150000))
    fee = ghn.calculate_fee(config, route, package, 150000, "COD")
    print(f"[GHN] Đã lấy được phí mẫu {fee} đồng. Không tạo vận đơn.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra cấu hình GHN của BookHub.")
    parser.add_argument("--api", action="store_true", help="Kiểm tra cửa hàng và lấy phí mẫu qua API GHN.")
    args = parser.parse_args(argv)
    errors = problems()
    for error in errors:
        print(f"[GHN] {error}")
    if not errors:
        print("[GHN] Cấu hình cục bộ và cấu trúc SQL đã sẵn sàng.")
    config = ghn.configured()
    if args.api and config:
        try:
            check_api(config)
        except SetupError as exc:
            print(f"[GHN] {exc}")
            return 1
        except HTTPException as exc:
            print(f"[GHN] {exc.detail}")
            print("[GHN] Kiểm tra Token API, môi trường, IP được phép và địa chỉ kho lấy hàng trên GHN.")
            return 1
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
