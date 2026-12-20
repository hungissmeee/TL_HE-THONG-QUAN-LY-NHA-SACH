"""GHN pickup after delivery. The original shipment and stock ledger are never updated."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from backend import ghn, ghn_orders
from backend.ghn_orders import transaction
from backend.order_support import _check_code


class PickupConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expires: int = Field(gt=0, le=9999999999)
    signature: str = Field(pattern=r"^[0-9a-f]{64}$")
    carrier_fee: int = Field(ge=0)
    confirm_ghn: bool


def _warehouse(config):
    # The registered shop has GHN's three-level district and ward codes.
    for shop in ghn.shops_for_account(config):
        if int(shop["_id"]) != config.shop_id:
            continue
        district, ward = str(shop.get("district_id", "")), shop.get("ward_code")
        if (str(shop.get("status")) != "1" or not re.fullmatch(r"[1-9][0-9]{0,9}", district)
                or not isinstance(ward, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", ward)
                or not ward.strip("0") or any(not isinstance(shop.get(k), str) or not shop[k].strip()
                                              for k in ("name", "phone", "address"))):
            break
        receiver = dict(to_name=shop["name"].strip(), to_phone=shop["phone"].strip(),
                        to_address=shop["address"].strip(), to_district_id=int(district),
                        to_ward_code=ward, is_new_to_address=False)
        # BookHub registers warehouses as "street, ward, district, province".
        # Keep authoritative codes for older profiles containing only a street.
        parts = [part.strip() for part in receiver["to_address"].split(",")]
        if parts[-1].casefold() in ("vietnam", "việt nam"):
            parts.pop()
        if len(parts) >= 4 and all(parts[-3:]) and parts[-3].casefold().startswith(("phường ", "xã ", "thị trấn ")):
            receiver.update(to_ward_name=parts[-3], to_district_name=parts[-2], to_province_name=parts[-1])
        return receiver
    raise HTTPException(409, "Cần kho GHN đang hoạt động, đủ tên, điện thoại, địa chỉ và mã địa giới của Shop ID.")


def _pickup(cursor, config, code, request_id):
    # Deliberately do not reapply the intake deadline after approval.
    cursor.execute("""
        SELECT D.MADH, D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN, D.DIA_CHI_GIAO_HANG, A.TENPX,
               CASE H.CACH_GHI_TINH WHEN 'city' THEN N'Thành phố ' WHEN 'tp' THEN N'TP. ' ELSE N'' END
                   + A.TENTT AS TINH, R.MA_VAN_DON
        FROM dbo.YEU_CAU_TRA_HANG_ONLINE Y
        JOIN dbo.DON_HANG_ONLINE D ON Y.MADH=D.MADH
        JOIN dbo.vw_DiaGioiDonHang A ON A.MAPX=D.MAPX
        LEFT JOIN dbo.GHN_DON_HANG H ON H.MADH=D.MADH
        LEFT JOIN dbo.GHN_TRA_HANG R ON R.MAYC=Y.MAYC
        CROSS APPLY (SELECT TOP (1) TRANGTHAI, MA_VAN_DON, NGAY_GIAO_THANH_CONG
                     FROM dbo.VAN_DON WHERE MADH=D.MADH ORDER BY MAVD DESC) V
        WHERE Y.MADH=? AND Y.MAYC=? AND Y.TRANGTHAI='CHO_NHAN_HANG'
          AND D.TRANGTHAI IN ('DA_GIAO','DA_HOAN_TAT') AND V.TRANGTHAI='GIAO_THANH_CONG'
          AND NULLIF(V.MA_VAN_DON,'') IS NOT NULL AND V.NGAY_GIAO_THANH_CONG IS NOT NULL
          AND dbo.fn_MoiTruongGHN()=? AND (H.SHOP_ID IS NULL OR H.SHOP_ID=?)
          AND (R.SHOP_ID IS NULL OR R.SHOP_ID=?)
          AND NOT EXISTS (SELECT 1 FROM dbo.GUI_TRA_HANG_ONLINE WHERE MAYC=Y.MAYC);
    """, code, request_id, config.environment, config.shop_id, config.shop_id)
    row = cursor.fetchone()
    if not row:
        raise HTTPException(409, "Cần phiếu đã duyệt của đơn giao thành công, đúng cửa hàng và môi trường GHN.")
    if row.MA_VAN_DON:
        raise HTTPException(409, "Phiếu này đã có vận đơn ngược. Hãy tải lại đơn hàng.")
    cursor.execute("""
        SELECT T.MASP, T.SOLUONG, C.DONGIA, C.TIEN_GIAM, C.SOLUONG, C.TENSP_TAI_THOI_DIEM_DAT
        FROM dbo.CHI_TIET_TRA_HANG_ONLINE T
        JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=? AND C.MASP=T.MASP
        WHERE T.MAYC=? ORDER BY T.MASP;
    """, row.MADH, request_id)
    lines = cursor.fetchall()
    quantities = {line[0]: line[1] for line in lines}
    value = sum(((price * bought - discount) * qty / bought for _, qty, price, discount, bought, _ in lines),
                Decimal(0)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    if not lines:
        raise HTTPException(409, "Phiếu không có sản phẩm để gửi trả.")
    package = ghn.parcel(sum(quantities.values()), value, measured=ghn_orders.measured_items(cursor, quantities),
                         allow_zero=True)
    customer = ghn.shipment_receiver(row.TEN_NGUOI_NHAN, row.SDT_NGUOI_NHAN, row.DIA_CHI_GIAO_HANG, row.TENPX, row.TINH)
    if not all(isinstance(v, str) and v.strip() for v in customer.values()):
        raise HTTPException(409, "Thiếu tên, số điện thoại hoặc địa chỉ lấy hàng của khách.")
    sender = {"from_" + k[3:]: v for k, v in customer.items()}
    fallback = {"return_" + k[3:]: v for k, v in customer.items()}
    # payment_type_id 2 charges the receiving bookstore. No collection at the customer's door.
    return {**sender, **fallback, **package, "is_new_from_address": True, "is_new_return_address": True,
            "items": [{"code": line[0], "quantity": line[1], "name": line[5]} for line in lines],
            "payment_type_id": 2, "cod_amount": 0,
            "required_note": "CHOXEMHANGKHONGTHU", "content": f"Hàng trả nhà sách · Phiếu {request_id}",
            "client_order_code": f"BHR-{row.MADH}-{request_id}"}


def _body(db, config, code, request_id):
    _check_code(code)
    with transaction(db) as cursor:
        body = _pickup(cursor, config, code, request_id)
    return {**body, **_warehouse(config)}


def _fingerprint(config, body):
    return hashlib.sha256(json.dumps([config.environment, config.shop_id, body], sort_keys=True).encode()).hexdigest()


def _signature(config, body, fee, expires):
    data = f"BookHub/return/{_fingerprint(config, body)}/{fee}/{expires}"
    return hmac.digest(config.token.encode(), data.encode(), "sha256").hex()


def preview(db, code, request_id):
    config = ghn.require_config()
    body = _body(db, config, code, request_id)
    fee = ghn.preview_body(config, body)
    expires = int(time.time()) + ghn.PREVIEW_TICKET_SECONDS
    return {"environment": config.environment, "carrier_fee": fee, "expires": expires,
            "signature": _signature(config, body, fee, expires),
            **{key: body[key] for key in ("from_name", "from_phone", "from_address", "to_name", "to_phone",
                                         "to_address", "weight", "length", "width", "height", "insurance_value")}}


def _save(db, config, request_id, client_code, tracking, fee, state=("ready_to_pick", None)):
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_LuuVanDonTra ?, ?, ?, ?, ?, ?, ?;",
                       request_id, config.shop_id, client_code, tracking, fee, *state)
        if not cursor.fetchone()[0]:
            raise HTTPException(409, "Không thể gắn mã vận đơn vào phiếu. Hãy kiểm tra lại mã GHN.")
    return {"tracking_code": tracking, "shipping_fee": fee, "ghn_status": state[0]}


def create(db, code, request_id, confirmation):
    config = ghn.require_config()
    if not confirmation.confirm_ghn:
        raise HTTPException(409, "Cần xác nhận yêu cầu GHN đến lấy hàng.")
    body = _body(db, config, code, request_id)
    expected = _signature(config, body, confirmation.carrier_fee, confirmation.expires)
    if time.time() >= confirmation.expires or not hmac.compare_digest(confirmation.signature, expected):
        raise HTTPException(409, "Thông tin đã thay đổi hoặc báo giá đã hết hạn. Hãy xem trước lại.")
    client_code = body["client_order_code"]
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_DatLayHangTra ?, ?, ?, ?, ?;",
                       code, request_id, config.shop_id, client_code, _fingerprint(config, body))
        attempt = cursor.fetchone()[0]
        if not attempt:
            raise HTTPException(409, "Phiếu đang được xử lý hoặc đã thay đổi. Hãy kiểm tra mã GHN trước khi gửi lại.")
    try:
        tracking, fee = ghn.create_body(config, body)
    except HTTPException as exc:
        # Only an explicit rejection of the FIRST call proves there is no earlier pickup.
        if attempt == 1 and isinstance(exc, ghn.RejectedRequest) and exc.client_rejection:
            with transaction(db) as cursor:
                cursor.execute("EXEC dbo.sp_BoDatLayHangTra ?, ?, ?;", request_id, config.shop_id, client_code)
            raise
        raise HTTPException(409, f"{exc.detail} Chọn Kiểm tra mã GHN để tra cứu vận đơn ngược.") from None
    return _save(db, config, request_id, client_code, tracking, fee)


def _find(db, config, code, request_id, tracking=None):
    if tracking is None:
        _check_code(code)
    condition = "R.MA_VAN_DON=?" if tracking is not None else "Y.MADH=? AND Y.MAYC=?"
    params = (tracking,) if tracking is not None else (code, request_id)
    with transaction(db) as cursor:
        cursor.execute(f"""
            SELECT R.MAYC, R.MA_YEU_CAU, R.MA_VAN_DON
            FROM dbo.GHN_TRA_HANG R JOIN dbo.YEU_CAU_TRA_HANG_ONLINE Y ON Y.MAYC=R.MAYC
            WHERE R.SHOP_ID=? AND dbo.fn_MoiTruongGHN()=? AND Y.TRANGTHAI='CHO_NHAN_HANG' AND {condition};
        """, config.shop_id, config.environment, *params)
        return cursor.fetchone()


def recover(db, code, request_id):
    config = ghn.require_config()
    row = _find(db, config, code, request_id)
    if not row or row.MA_VAN_DON:
        raise HTTPException(409, "Không có yêu cầu lấy hàng nào đang thiếu mã GHN.")
    data = ghn.detail_by_client_code(config, row.MA_YEU_CAU, 0)
    state = ghn_orders.parse_carrier_state(data)
    tracking = data["order_code"]
    return _save(db, config, request_id, row.MA_YEU_CAU, tracking, ghn.order_fee(config, tracking), state)


def sync(db, config, code=None, request_id=None, *, tracking=None):
    row = _find(db, config, code, request_id, tracking)
    if not row or not row.MA_VAN_DON:
        if tracking is not None:
            return None
        raise HTTPException(409, "Chưa có mã vận đơn ngược của cửa hàng này.")
    data = ghn.detail(config, row.MA_VAN_DON, row.MA_YEU_CAU)
    status, updated = ghn_orders.parse_carrier_state(data)
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_DongBoVanDonTra ?, ?, ?, ?, ?;",
                       row.MAYC, config.shop_id, row.MA_VAN_DON, status, updated)
        return {"updated": bool(cursor.fetchone()[0]), "ghn_status": status}
