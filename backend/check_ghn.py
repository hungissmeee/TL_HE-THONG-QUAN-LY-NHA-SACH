"""Read-only check of the local configuration and SQL access used by Shop checkout."""

import argparse
import re
import time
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


def shops_for_account(config: ghn.Account):
    offset = 0
    for _ in range(50):
        data = ghn.request(config, ghn.SHOP_LIST, query={"offset": offset, "limit": 20})
        if "shops" not in data:
            raise ghn.InvalidResponse("GHN không trả về trường data.shops.")
        shops = data["shops"]
        if shops is None or shops == []:
            if offset == 0:
                raise ghn.InvalidResponse(
                    "GHN trả về danh sách cửa hàng trống. Kiểm tra xem tài khoản đã có cửa hàng "
                    "và địa chỉ lấy hàng trong môi trường này chưa."
                )
            break
        if not isinstance(shops, list) or not all(isinstance(shop, dict) for shop in shops):
            raise ghn.InvalidResponse("Danh sách data.shops không đúng định dạng.")
        for shop in shops:
            if not re.fullmatch(r"[1-9][0-9]{0,9}", str(shop.get("_id", ""))):
                raise ghn.InvalidResponse("GHN trả về cửa hàng thiếu mã _id hợp lệ.")
            yield shop
        next_offset = data.get("last_offset")
        if next_offset in (None, 0):
            break
        if type(next_offset) is not int or next_offset <= offset:
            raise ghn.InvalidResponse("Không đọc được trang tiếp theo trong danh sách cửa hàng GHN.")
        offset = next_offset
    else:
        raise SetupError("Chưa kiểm tra hết danh sách cửa hàng. Hãy đối chiếu Shop ID trên GHN.")


def list_shops() -> int:
    account, invalid = ghn.read_account()
    if not account:
        raise SetupError("Kiểm tra biến " + ", ".join(invalid) + " trong .env.")
    print(f"[GHN] Đang tra cửa hàng trên {account.environment}.")
    active = sorted({int(shop["_id"]) for shop in shops_for_account(account) if str(shop.get("status")) == "1"})
    if not active:
        raise SetupError("Tài khoản chưa có cửa hàng đang hoạt động. Liên hệ GHN để kiểm tra điểm lấy hàng.")
    if len(active) > 1:
        print("[GHN] Có nhiều cửa hàng. Chỉ chọn một dòng ứng với đúng kho lấy hàng.")
    for shop_id in active:
        print(f"BOOKSTORE_GHN_SHOP_ID={shop_id}")
    return 0


def check_shop(config: ghn.Config) -> None:
    matched_client = False
    for shop in shops_for_account(config):
        if str(shop.get("client_id")) == str(config.shop_id):
            matched_client = True
        if int(shop["_id"]) == config.shop_id:
            if str(shop.get("status")) != "1":
                raise SetupError("Cửa hàng GHN chưa ở trạng thái hoạt động.")
            return
    if matched_client:
        raise SetupError(
            "BOOKSTORE_GHN_SHOP_ID đang là mã khách hàng (client_id). "
            "Chạy python -m backend.check_ghn --shops để tra mã cửa hàng (_id)."
        )
    raise SetupError(
        "Token không truy cập được Shop ID đã cấu hình. Dùng mã cửa hàng (_id), "
        "chạy python -m backend.check_ghn --shops để tra mã."
    )


def check_api(config: ghn.Config) -> bool:
    print(f"[GHN] Đang kiểm tra tài khoản trên {config.environment}.")
    # Listing shops is diagnostic only. Checkout calls the catalog and fee APIs directly.
    verified = False
    try:
        check_shop(config)
        verified = True
        print("[GHN] Token truy cập được cửa hàng đang hoạt động.")
    except ghn.InvalidResponse as exc:
        print(f"[GHN] {exc.detail}")
        print("[GHN] Chưa xác minh được cửa hàng qua danh sách. Sẽ thử trực tiếp luồng lấy phí.")
    print("[GHN] Đang tra địa chỉ mẫu GHN.")
    # Public example from GHN Calculate Fee. Never read a real customer's address.
    _, _, route = ghn.destination(config, "Hồ Chí Minh", "Phường Vũng Tàu", "15 Thùy Vân")
    print("[GHN] Đã tra được tỉnh và phường. Đang tính phí COD cho một sản phẩm.")
    package = ghn.parcel(1, Decimal(150000))
    started = time.monotonic()
    try:
        fee = ghn.calculate_fee(config, route, package, 150000, "COD")
    finally:
        print(f"[GHN] Thời gian tính phí COD {time.monotonic() - started:.2f} giây.")
    print(f"[GHN] Đã lấy được phí mẫu {fee} đồng. Không tạo vận đơn.")
    return verified


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra cấu hình GHN của BookHub.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--shops", action="store_true", help="Tra mã cửa hàng đang hoạt động bằng Token, không cần SQL hoặc Shop ID.")
    mode.add_argument("--api", action="store_true", help="Kiểm tra cửa hàng và lấy phí mẫu qua API GHN.")
    args = parser.parse_args(argv)
    try:
        if args.shops:
            return list_shops()
        errors = problems()
        for error in errors:
            print(f"[GHN] {error}")
        if not errors:
            print("[GHN] Cấu hình cục bộ và cấu trúc SQL đã sẵn sàng.")
        config = ghn.configured()
        if args.api and config and not check_api(config):
            return 1
        return int(bool(errors))
    except SetupError as exc:
        print(f"[GHN] {exc}")
    except HTTPException as exc:
        print(f"[GHN] {exc.detail}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
