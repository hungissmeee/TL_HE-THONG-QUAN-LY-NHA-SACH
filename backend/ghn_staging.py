"""Check an existing staging pickup against a saved order without creating a shipment."""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import replace

import pyodbc
from fastapi import HTTPException

from backend import ghn, ghn_orders
from backend.check_ghn import SetupError, missing_pickup_fields, print_rejection, sql_error
from backend.online_database import connect_online_database


def existing_shops(config, city):
    """Use registered pickup codes, never a city substring in a shop's display name."""
    if config.environment != "staging":
        raise SetupError("Chỉ được thử kho khác trên staging.")
    shops = {int(row["_id"]): row for row in ghn.shops_for_account(config)
             if str(row.get("status")) == "1"}
    current = shops.get(config.shop_id)
    if not current:
        raise SetupError("Không xác minh được cửa hàng staging hiện tại.")
    province = ghn._match([{"name": row.get("ProvinceName"), "_id": row.get("ProvinceID")}
                           for row in ghn.request(config, "/master-data/province")], city, province=True)
    districts = ghn.request(config, "/master-data/district", query={"province_id": province["_id"]})
    eligible = {str(row["DistrictID"]) for row in districts
                if type(row.get("DistrictID")) is int and row.get("Status", 1) == 1 and row.get("SupportType") in (1, 3)
                and row.get("ProvinceID", province["_id"]) == province["_id"]}
    return {key: shop for key, shop in shops.items()
            if str(shop.get("district_id")) in eligible and not missing_pickup_fields(shop)
            and current.get("client_id") and shop.get("client_id") == current["client_id"]}


def try_shop(config, order_code, city):
    shops = existing_shops(config, city)
    if not shops:
        raise SetupError(f"Chưa tìm thấy kho {city} đang hoạt động, đủ địa chỉ và cùng chủ tài khoản. Chưa đổi kho.")
    with closing(connect_online_database()) as db, closing(db.cursor()) as cursor:
        snapshot = ghn_orders._dispatch_snapshot(cursor, config, order_code, 0, preview=True)
    print(f"[GHN] Chọn kho {city} có sẵn. Chỉ xem trước, không tạo vận đơn.")
    options = sorted(shops)
    for index, key in enumerate(options, 1):
        flag = " (đang dùng)" if key == config.shop_id else ""
        print(f"{index}. {' '.join(shops[key]['name'].split())} · Shop ID {key}{flag}")
    choice = input("Số thứ tự kho để thử với thông tin người nhận trên đơn (Enter để dừng) > ").strip()
    if not choice.isdecimal() or len(choice) > 5 or not 1 <= int(choice) <= len(options):
        raise SetupError("Chưa chọn kho. Không gửi thông tin đơn.")
    target = replace(config, shop_id=options[int(choice) - 1])
    fee = ghn.preview_shipment(target, *snapshot)
    print(f"[GHN] {city} | staging | preview={fee} đồng | Không tạo vận đơn.")
    if target.shop_id == config.shop_id:
        print("[GHN] Đơn đã gắn với kho này.")
    else:
        print("[GHN] Chưa đổi .env hoặc SQL. Đơn hiện tại vẫn gắn với kho ban đầu.")
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description="Thử kho có sẵn trên GHN staging bằng API xem trước.")
    parser.add_argument("order_code", help="Mã đơn thử nghiệm đang chuẩn bị hoặc đã xuất kho, chưa có vận đơn.")
    parser.add_argument("--city", required=True, help="Tỉnh/thành của kho đã đăng ký với GHN.")
    args = parser.parse_args(argv)
    try:
        try_shop(ghn.require_config(), args.order_code, args.city)
        return 0
    except SetupError as exc:
        print(f"[GHN] {exc}")
    except (KeyboardInterrupt, EOFError):
        print("[GHN] Đã dừng.")
    except pyodbc.Error as exc:
        print(f"[GHN] {sql_error(exc)}")
    except RuntimeError:
        print("[GHN] Kiểm tra cấu hình SQL của Shop.")
    except HTTPException as exc:
        print(f"[GHN] {exc.detail}")
        if isinstance(exc, ghn.RejectedRequest):
            print_rejection(exc)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
