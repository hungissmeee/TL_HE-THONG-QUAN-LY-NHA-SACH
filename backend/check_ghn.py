"""Read-only check of the local configuration and SQL access used by Shop checkout."""

import argparse
import re
import time
from contextlib import closing
from decimal import Decimal

import pyodbc
from fastapi import HTTPException

from backend import ghn, ghn_orders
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
        raise SetupError("Tài khoản SQL của Shop chưa thuộc rl_OnlineStoreApi. Xem docs/ONLINE_DATABASE_SETUP.md.")


def missing_access(cursor) -> list[str]:
    cursor.execute("""
        SELECT HAS_PERMS_BY_NAME(N'dbo.GHN_DON_HANG', N'OBJECT', N'SELECT'),
               HAS_PERMS_BY_NAME(N'dbo.GHN_DON_HANG', N'OBJECT', N'INSERT'),
               HAS_PERMS_BY_NAME(N'dbo.GHN_VAN_DON', N'OBJECT', N'SELECT'),
               HAS_PERMS_BY_NAME(N'dbo.sp_DongBoGHN', N'OBJECT', N'EXECUTE'),
               HAS_PERMS_BY_NAME(N'dbo.vw_LyDoHuyDon', N'OBJECT', N'SELECT'),
               CASE WHEN COL_LENGTH(N'dbo.GHN_VAN_DON', N'DONG_BO_LAN_CUOI') IS NOT NULL
                     AND COL_LENGTH(N'dbo.GHN_VAN_DON', N'TU_CHOI_HUY_LAN_CUOI') IS NOT NULL THEN 1 ELSE 0 END,
               CASE WHEN (SELECT COUNT(*) FROM sys.columns
                          WHERE object_id = OBJECT_ID(N'dbo.SAN_PHAM')
                            AND name IN (N'KHOI_LUONG_G', N'DAI_MM', N'RONG_MM', N'CAO_MM')
                            AND HAS_PERMS_BY_NAME(N'dbo.SAN_PHAM', N'OBJECT', N'SELECT', name, N'COLUMN') = 1
                         ) = 4 THEN 1 ELSE 0 END,
               CASE WHEN HAS_PERMS_BY_NAME(N'dbo.vw_TinNhanHoTro', N'OBJECT', N'SELECT') = 1
                     AND HAS_PERMS_BY_NAME(N'dbo.sp_GuiTinNhanHoTro', N'OBJECT', N'EXECUTE') = 1
                     AND HAS_PERMS_BY_NAME(N'dbo.YEU_CAU_TRA_HANG_ONLINE', N'OBJECT', N'SELECT', N'MAYC', N'COLUMN') = 1
                     AND HAS_PERMS_BY_NAME(N'dbo.CHI_TIET_TRA_HANG_ONLINE', N'OBJECT', N'SELECT') = 1
                    THEN 1 ELSE 0 END,
               CASE WHEN EXISTS (
                   SELECT 1 FROM sys.check_constraints
                   WHERE parent_object_id = OBJECT_ID(N'dbo.DON_HANG_ONLINE')
                     AND name = N'CK_DH_ONLINE_CHU_SO_HUU' AND is_disabled = 0 AND is_not_trusted = 0
               ) THEN 1 ELSE 0 END;
    """)
    permissions = ("GHN_DON_HANG (SELECT)", "GHN_DON_HANG (INSERT)",
                   "GHN_VAN_DON (SELECT)", "sp_DongBoGHN (EXECUTE)", "vw_LyDoHuyDon (SELECT)",
                   "thời điểm đồng bộ và từ chối hủy GHN",
                   "số đo trong SAN_PHAM (SELECT)",
                   "chat toàn hệ thống và trả hàng",
                   "ràng buộc chủ đơn hàng CK_DH_ONLINE_CHU_SO_HUU")
    missing = [name for name, granted in zip(permissions, cursor.fetchone()) if granted != 1]
    if not ghn_orders.location_storage_ready(cursor):
        missing.append("danh mục GHN ba cấp (kiểm tra database/script.sql và database/sql_objects.sql)")
    return missing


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
    config, invalid = ghn.read_config()
    errors = [f"{name} bị thiếu hoặc sai định dạng. Kiểm tra .env ở thư mục gốc." for name in invalid]
    try:
        with closing(connect_online_database()) as db, closing(db.cursor()) as cursor:
            check_database(cursor)
            missing = missing_access(cursor)
            if not missing and config:
                cursor.execute("SELECT dbo.fn_MoiTruongGHN();")
                if cursor.fetchone()[0] != config.environment:
                    errors.append("BOOKSTORE_GHN_ENV không khớp môi trường đã chọn khi cài CSDL.")
            if missing:
                errors.append("Shop thiếu đối tượng hoặc quyền " + ", ".join(missing)
                              + ". Đối chiếu database/script.sql và database/sql_objects.sql. Không cài đè dữ liệu cũ.")
    except SetupError as exc:
        errors.append(str(exc))
    except RuntimeError:
        errors.append("Kiểm tra BOOKSTORE_ONLINE_SQL_USER và BOOKSTORE_ONLINE_SQL_PASSWORD trong .env.")
    except pyodbc.Error as exc:
        errors.append(sql_error(exc))
    return errors


def list_shops() -> int:
    account, invalid = ghn.read_account()
    if not account:
        raise SetupError("Kiểm tra biến " + ", ".join(invalid) + " trong .env.")
    print(f"[GHN] Đang tra cửa hàng trên {account.environment}.")
    active = {int(shop["_id"]): shop for shop in ghn.shops_for_account(account) if str(shop.get("status")) == "1"}
    if not active:
        raise SetupError("Tài khoản chưa có cửa hàng đang hoạt động. Liên hệ GHN để kiểm tra điểm lấy hàng.")
    if len(active) > 1:
        print("[GHN] Có nhiều cửa hàng. Chỉ chọn một dòng ứng với đúng kho lấy hàng.")
    for shop_id, shop in sorted(active.items()):
        missing = missing_pickup_fields(shop)
        print("Hồ sơ thiếu " + ", ".join(missing) if missing else "Có đủ thông tin kho lấy hàng")
        print(f"BOOKSTORE_GHN_SHOP_ID={shop_id}")
    return 0


def check_shop(config: ghn.Config) -> dict:
    matched_client = False
    for shop in ghn.shops_for_account(config):
        if str(shop.get("client_id")) == str(config.shop_id):
            matched_client = True
        if int(shop["_id"]) == config.shop_id:
            if str(shop.get("status")) != "1":
                raise SetupError("Cửa hàng GHN chưa ở trạng thái hoạt động.")
            return shop
    if matched_client:
        raise SetupError(
            "BOOKSTORE_GHN_SHOP_ID đang là mã khách hàng (client_id). "
            "Chạy python -m backend.check_ghn --shops để tra mã cửa hàng (_id)."
        )
    raise SetupError(
        "Token không truy cập được Shop ID đã cấu hình. Dùng mã cửa hàng (_id), "
        "chạy python -m backend.check_ghn --shops để tra mã."
    )


def missing_pickup_fields(shop: dict) -> list[str]:
    missing = [key for key in ("name", "phone", "address")
               if not isinstance(shop.get(key), str) or not shop[key].strip()]
    if not re.fullmatch(r"[1-9][0-9]{0,9}", str(shop.get("district_id"))):
        missing.append("district_id")
    ward = shop.get("ward_code")
    if not isinstance(ward, str) or not ward.strip("0 "):
        missing.append("ward_code")
    return missing


def check_services(config: ghn.Config, district: int, route: dict, service: int) -> None:
    print("[GHN] Đang kiểm tra dịch vụ từ kho đã đăng ký đến địa chỉ mẫu.")
    try:
        available = service in ghn.service_types(config, district, route)
    except HTTPException as exc:
        # A secondary check must not hide the result of the fee endpoint used by checkout.
        if isinstance(exc, ghn.RejectedRequest) and exc.http_status in (401, 403, 429):
            raise
        print(f"[GHN] {exc.detail}")
        if isinstance(exc, ghn.RejectedRequest):
            print_rejection(exc)
        return
    if available:
        print("[GHN] GHN có dịch vụ hàng nhẹ cho tuyến mẫu.")
    else:
        print("[GHN] GHN chưa liệt kê dịch vụ hàng nhẹ cho tuyến mẫu. Kiểm tra địa chỉ kho và bảng giá trên GHN.")


def print_rejection(exc: ghn.RejectedRequest) -> None:
    print(f"[GHN] HTTP {exc.http_status} | code_message = {exc.ghn_code or 'không có mã chuẩn'}")
    if exc.ghn_code == "SHOP_INFO_ERROR":
        print("[GHN] Kiểm tra hồ sơ và địa chỉ lấy hàng của đúng Shop ID trên GHN. "
              "Nếu đã đủ thông tin, nhờ GHN kiểm tra quyền tính phí của cửa hàng ở môi trường này.")


def check_api(config: ghn.Config) -> bool:
    print(f"[GHN] Đang kiểm tra tài khoản trên {config.environment}.")
    shop = None
    district = None
    try:
        shop = check_shop(config)
        print("[GHN] Token truy cập được cửa hàng đang hoạt động.")
        missing = missing_pickup_fields(shop)
        if "district_id" not in missing:
            district = int(shop["district_id"])
        if missing:
            print("[GHN] Hồ sơ kho thiếu hoặc sai định dạng các trường " + ", ".join(missing) + ".")
            if config.environment == "staging":
                print("[GHN] Chọn hoặc đăng ký kho thử nghiệm bằng python -m backend.setup_ghn_shop.")
    except ghn.InvalidResponse as exc:
        print(f"[GHN] {exc.detail}")
        print("[GHN] Chưa xác minh được cửa hàng qua danh sách. Sẽ thử trực tiếp luồng lấy phí.")
    print("[GHN] Đang tra địa chỉ mẫu GHN.")
    # Three-level example from GHN's ward API. Only accept an active ward in this district.
    location = ghn.selected_location(config, 202, 1444, "90795")
    route = location.route()
    print(f"[GHN] {location.ward}, {location.district}, {location.province}.")
    package = ghn.parcel(1, Decimal(150000))
    if district:
        check_services(config, district, route, package["service_type_id"])
    print("[GHN] Đang tính phí COD cho một sản phẩm.")
    started = time.monotonic()
    try:
        fee = ghn.calculate_fee(config, route, package, 150000, "COD")
    finally:
        print(f"[GHN] Thời gian tính phí COD {time.monotonic() - started:.2f} giây.")
    print(f"[GHN] Đã lấy được phí mẫu {fee} đồng. Không tạo vận đơn.")
    return shop is not None


def hue_locations(config):
    """Group diagnostic addresses by the district returned by GHN, without guessing IDs."""
    province = ghn._match(ghn.regions(config), "Huế", "Thừa Thiên Huế", "Thừa Thiên - Huế", province=True)
    city = province["_id"]
    for district in ghn.regions(config, city):
        for ward in ghn.regions(config, city, district["_id"]):
            yield ghn.Location(city, district["_id"], ward["_id"], province["name"], district["name"], ward["name"])


def hue_location(rows, name):
    spellings = {"Vỹ Dạ": ("Vĩ Dạ",), "Thủy Xuân": ("Thuỷ Xuân",)}
    names = {ghn._region_name("Phường " + item) for item in (name, *spellings.get(name, ()))}
    matching = [item for item in rows if ghn._region_name(item.ward) in names]
    if len(matching) != 1:
        raise SetupError(f"Không xác định được duy nhất Phường {name}. Kiểm tra --hue-wards.")
    return matching[0]


def check_hue(config: ghn.Config) -> None:
    if config.environment != "staging":
        raise SetupError("Chỉ thử tuyến Huế mẫu trên staging.")
    location = hue_location(hue_locations(config), "Vỹ Dạ")
    print(f"[GHN] {location.ward}, {location.district}, {location.province}. Đang tính phí.")
    fee = ghn.price_destination(config, location, "20 Lâm Hoằng", ghn.parcel(1, Decimal(150000)), 150000, "COD")
    print(f"[GHN] Phí COD mẫu đến Huế là {fee} đồng. Không tạo vận đơn.")


def list_hue_wards(config: ghn.Config) -> None:
    for location in hue_locations(config):
        print(f"[GHN] {location.province} | {location.district} | district_id={location.district_id} "
              f"| {location.ward} | ward_code={location.ward_code}")


# Public samples for diagnostics, never substituted for a buyer's address.
HUE_ROUTES = (
    ("Phú Hội", "Lê Lợi"),
    ("Kim Long", "Kim Long"),
    ("Phú Nhuận", "Hùng Vương"),
    ("Vỹ Dạ", "20 Lâm Hoằng"),
    ("Thủy Xuân", "38 Lê Ngô Cát"),
    ("An Cựu", "67A Hoàng Quốc Việt"),
)


def _account_unavailable(exc: ghn.RejectedRequest) -> bool:
    return (exc.http_status in (401, 403, 429) or exc.status_code == 503
            or exc.ghn_code in ("TOKEN_IS_INVALID", "UNAUTHORIZED", "CLIENT_NOT_OWNER_OF_SHOP",
                                "CLIENT_NOT_BELONG_OF_SHOP", "SHOP_NO_ACTIVE"))


def check_hue_routes(config: ghn.Config) -> bool:
    """Compare the same parcel at six public addresses without touching customer data."""
    if config.environment != "staging":
        raise SetupError("Chỉ thử các tuyến Huế mẫu trên staging.")
    package = ghn.parcel(1, Decimal(150000))
    shop = check_shop(config)
    district = None if "district_id" in missing_pickup_fields(shop) else int(shop["district_id"])
    print("[GHN] Huế | staging | COD mẫu | Không tạo vận đơn.")
    ok = True
    rows = list(hue_locations(config))
    for name, street in HUE_ROUTES:
        label = "Phường " + name
        stage = "catalog"
        try:
            location = hue_location(rows, name)
            label = f"{location.ward} | {location.district} | ward_code={location.ward_code}"
            stage = "services"
            budget = ghn.FeeBudget()
            availability = ghn.service_availability(config, district, location, package["service_type_id"], budget=budget)
            label += f" | services={availability}"
            stage = "fee"
            try:
                fee = ghn.price_destination(config, location, street, package, 150000, "COD",
                                            availability=availability, budget=budget)
                print(f"[GHN] {label} | fee={fee}")
                continue
            except ghn.RejectedRequest as exc:
                if not ghn.ward_rejected(exc):
                    raise
                label += f" | fee={exc.ghn_code}"
            stage = "preview"
            # Same public test contact as GHN's staging preview documentation.
            fee = ghn.price_destination(config, location, street, package, 150000, "COD",
                                        contact=("BookHub Test", "0987654321"))
            print(f"[GHN] {label} | preview={fee}")
        except SetupError as exc:
            ok = False
            print(f"[GHN] {label} | {exc}")
        except ghn.RejectedRequest as exc:
            ok = False
            print(f"[GHN] {label} | {stage}={exc.ghn_code or exc.http_status}")
            if _account_unavailable(exc) or (stage == "catalog" and exc.status_code != 422):
                break
        except ghn.InvalidResponse as exc:
            ok = False
            print(f"[GHN] {label} | {stage}={exc.reason}")
            if stage == "catalog":
                break
        except HTTPException as exc:
            ok = False
            print(f"[GHN] {label} | {stage}={exc.detail}")
            if exc.status_code != 422:
                break
    return ok


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra cấu hình GHN của BookHub.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--shops", action="store_true", help="Tra mã cửa hàng đang hoạt động bằng Token, không cần SQL hoặc Shop ID.")
    mode.add_argument("--api", action="store_true", help="Kiểm tra cửa hàng và lấy phí mẫu qua API GHN.")
    mode.add_argument("--hue", action="store_true", help="Thử phí mẫu ba cấp ở phường Vỹ Dạ trên staging.")
    mode.add_argument("--hue-wards", action="store_true", help="Liệt kê toàn bộ phường/xã Huế theo quận/huyện, không tính phí.")
    mode.add_argument("--hue-routes", action="store_true", help="So sánh sáu tuyến Huế trên staging, không tạo đơn.")
    args = parser.parse_args(argv)
    try:
        if args.shops:
            return list_shops()
        if args.hue_wards:
            list_hue_wards(ghn.require_config())
            return 0
        if args.hue_routes:
            return int(not check_hue_routes(ghn.require_config()))
        errors = problems()
        for error in errors:
            print(f"[GHN] {error}")
        if not errors:
            print("[GHN] Cấu hình cục bộ và cấu trúc SQL đã sẵn sàng.")
        config = ghn.configured()
        if args.hue and config:
            check_hue(config)
        if args.api and config and not check_api(config):
            return 1
        return int(bool(errors))
    except SetupError as exc:
        print(f"[GHN] {exc}")
    except ghn.RejectedRequest as exc:
        print(f"[GHN] {exc.detail}")
        print_rejection(exc)
    except HTTPException as exc:
        print(f"[GHN] {exc.detail}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
