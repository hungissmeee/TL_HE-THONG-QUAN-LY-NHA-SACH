"""Select or register a staging pickup point, then test it without changing .env."""
from __future__ import annotations

import re
from dataclasses import replace

from fastapi import HTTPException

from backend import check_ghn, ghn
from backend.check_ghn import SetupError


def choose_area(config, level, label, **query):
    rows = ghn.request(config, "/master-data/" + level.lower(), query=query or None)
    id_field = "WardCode" if level == "Ward" else level + "ID"
    areas = []
    for row in rows:
        if level != "Province" and row.get("SupportType") not in (1, 3):
            continue
        if row.get("Status", 1) != 1:
            continue
        name, code = row.get(level + "Name"), row.get(id_field)
        if not isinstance(name, str) or not name.strip() or not name.isprintable():
            continue
        if level == "Ward":
            if not isinstance(code, str) or not code.strip("0 ") or not code.isprintable():
                continue
        elif type(code) is not int or code <= 0:
            continue
        areas.append((name.strip(), code))
    if not areas:
        raise SetupError(f"Không tìm thấy {label} hỗ trợ lấy hàng trong danh mục GHN.")
    areas.sort()
    for index, (name, _) in enumerate(areas, 1):
        print(f"{index:>3}. {name}")
    while True:
        choice = input(f"Chọn số thứ tự {label} (Enter để dừng) > ").strip()
        if not choice:
            raise SetupError("Đã dừng trước khi gửi yêu cầu đăng ký.")
        if re.fullmatch(r"[0-9]{1,5}", choice) and 1 <= int(choice) <= len(areas):
            return areas[int(choice) - 1]
        print("Chọn một số trong danh sách trên.")


def register(config, current):
    print("[GHN] Chọn địa chỉ kho theo danh mục ba cấp của API tạo cửa hàng.")
    city, province_id = choose_area(config, "Province", "tỉnh/thành")
    district, district_id = choose_area(config, "District", "quận/huyện", province_id=province_id)
    ward, ward_code = choose_area(config, "Ward", "phường/xã", district_id=district_id)
    street = input("Nhập số nhà và tên đường lấy hàng > ").strip()
    if not street:
        raise SetupError("Thiếu địa chỉ chi tiết. Chưa gửi yêu cầu đăng ký.")
    name = input("Tên kho (Enter dùng tên cửa hàng hiện tại) > ").strip() or current.get("name")
    phone = input("Số điện thoại kho (Enter dùng số của cửa hàng hiện tại) > ").strip() or current.get("phone")
    if not all(isinstance(s, str) and s.strip() for s in (name, phone)):
        raise SetupError("Cần có tên và số điện thoại của kho. Chưa gửi yêu cầu đăng ký.")
    address = f"{street}, {ward}, {district}, {city}"
    print(f"Địa chỉ lấy hàng đã chọn là {address}")
    print("GHN staging sẽ nhận tên, số điện thoại và địa chỉ để tạo thêm một cửa hàng thử nghiệm.")
    if input("Gõ TAO để xác nhận, phím khác để hủy > ").strip() != "TAO":
        raise SetupError("Đã hủy. Chưa gửi yêu cầu đăng ký.")

    # Registration is a mutation. Never retry if the response is lost.
    try:
        result = ghn.request(config, ghn.SHOP_REGISTER, body={
            "name": name, "phone": phone, "address": address,
            "district_id": district_id, "ward_code": ward_code,
        })
        shop_id = result.get("shop_id")
        if type(shop_id) is not int or not 0 < shop_id < 10**10:
            raise ghn.InvalidResponse()
    except HTTPException:
        print("[GHN] Chưa xác nhận được kết quả. Chạy python -m backend.check_ghn --shops trước khi tạo lại.")
        raise
    print("[GHN] GHN đã trả về mã cửa hàng. Giữ lại mã này, kể cả khi kiểm tra phí chưa thành công.")
    return shop_id


def select_shop(config):
    if config.environment != "staging":
        raise SetupError("Lệnh thiết lập kho chỉ dùng cho staging.")
    active = {int(shop["_id"]): shop for shop in check_ghn.shops_for_account(config)
              if str(shop.get("status")) == "1"}
    if config.shop_id not in active:
        raise SetupError("Cần Shop ID đang hoạt động của tài khoản. Chạy python -m backend.check_ghn --shops.")
    available = {key: shop for key, shop in active.items() if not check_ghn.missing_pickup_fields(shop)}
    if available:
        print("[GHN] Đã có kho đủ thông tin. Ưu tiên dùng lại đúng điểm lấy hàng.")
        for key, shop in sorted(available.items()):
            print(f"Shop ID {key}  {' '.join(shop['name'].split())}")
        choice = input("Nhập Shop ID để thử phí, MOI để tạo kho khác, Enter để dừng > ").strip()
        if re.fullmatch(r"[1-9][0-9]{0,9}", choice) and int(choice) in available:
            return int(choice)
        if choice != "MOI":
            raise SetupError("Chưa chọn kho. Không tạo thêm cửa hàng.")
    return register(config, active[config.shop_id])


def main() -> int:
    try:
        config = ghn.require_config()
        shop_id = select_shop(config)
        print(f"BOOKSTORE_GHN_SHOP_ID={shop_id}")
        print("[GHN] Đang thử phí với mã trên. Tệp .env vẫn giữ nguyên.")
        if not check_ghn.check_api(replace(config, shop_id=shop_id)):
            return 1
        print("[GHN] Nếu đây là đúng kho và không còn đơn đang giao ở kho cũ, "
              "thay dòng BOOKSTORE_GHN_SHOP_ID trong .env bằng dòng trên và khởi động lại backend.")
        return 0
    except (EOFError, KeyboardInterrupt):
        print("\n[GHN] Đã dừng. Nếu đã xác nhận tạo kho, kiểm tra bằng python -m backend.check_ghn --shops.")
    except SetupError as exc:
        print(f"[GHN] {exc}")
    except HTTPException as exc:
        print(f"[GHN] {exc.detail}")
        if isinstance(exc, ghn.RejectedRequest):
            check_ghn.print_rejection(exc)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
