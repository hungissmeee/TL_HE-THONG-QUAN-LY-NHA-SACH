"""Trao đổi với khách hàng và tiếp nhận trả hàng sau giao tại nhà sách."""

import hashlib
import json
import os
from datetime import timedelta
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend import ghn, internal_shipping
from backend.online_time import as_vietnam_time, vietnam_now
from backend.ghn_orders import MESSAGES, transaction


RETURN_STATUSES = {"CHO_DUYET_TRA", "CHO_GUI_TRA", "DANG_TRA_HANG", "CHO_KIEM_NHAN",
                   "CHO_DOI_SOAT_COD", "CHO_HOAN_TIEN", "DA_HOAN_TIEN"}


def window_days() -> int:
    try:
        days = int(os.getenv("BOOKSTORE_RETURN_WINDOW_DAYS", "7"))
    except ValueError:
        return 0
    return days if 1 <= days <= 365 else 0


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("reason", "response", "text", check_fields=False)
    @classmethod
    def valid_text(cls, value, info):
        if value is not None:
            if any(not c.isprintable() and c not in "\r\n\t" for c in value):
                raise ValueError("Nội dung chứa ký tự không hợp lệ.")
            if len(value.encode("utf-16-le")) > (2000 if info.field_name == "text" else 1000):
                raise ValueError("Nội dung quá dài.")
        return value


class Message(_Input):
    text: str = Field(min_length=1, max_length=1000)
    client_id: str = Field(pattern=r"^[a-f0-9]{32}$")


class ReturnLine(_Input):
    product_code: str = Field(min_length=1, max_length=20)
    quantity: int = Field(strict=True, ge=1, le=2147483647)


class ReturnRequest(_Input):
    channel: Literal["CHAT", "DIEN_THOAI", "TRUC_TIEP"]
    reason: str = Field(min_length=1, max_length=500)
    items: list[ReturnLine] = Field(min_length=1, max_length=500)

    @field_validator("items")
    @classmethod
    def unique_lines(cls, items):
        if len({item.product_code.casefold() for item in items}) != len(items):
            raise ValueError("Mỗi sản phẩm chỉ được chọn một lần.")
        return items


class Decision(_Input):
    status: Literal["CHO_NHAN_HANG", "TU_CHOI"]
    response: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def explain_rejection(self):
        if self.status == "TU_CHOI" and not self.response:
            raise ValueError("Cần ghi lý do từ chối để khách hàng biết.")
        return self


class SelfShipment(_Input):
    carrier: str = Field(min_length=1, max_length=100)
    tracking_code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")

    @field_validator("carrier")
    @classmethod
    def valid_carrier(cls, value):
        if not value.isprintable() or len(value.encode("utf-16-le")) > 200:
            raise ValueError("Tên đơn vị gửi không hợp lệ.")
        return value


class Receipt(_Input):
    method: Literal["TAI_QUAY", "NHAN_KIEN"]


def record_handoff(db, code, request_id, payload: SelfShipment | Receipt, *, customer=None):
    _check_code(code)
    shipment = isinstance(payload, SelfShipment)
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_GhiNhanGuiTra ?, ?, ?, ?, ?, ?;",
                       code, request_id, customer, "TU_GUI" if shipment else payload.method,
                       payload.carrier if shipment else None, payload.tracking_code if shipment else None)
        if not cursor.fetchone()[0]:
            raise HTTPException(409, "Phiếu chưa được duyệt hoặc đã có cách gửi khác. Hãy tải lại chi tiết đơn.")
    return {"id": request_id, "received": not shipment}


def _check_code(code):
    # SQL Server truncates oversized procedure parameters.
    if not code.isascii() or len(code) > 24 or code.strip() != code:
        raise HTTPException(404, "Không tìm thấy đơn hàng.")


PICKUP_MESSAGES = {
    **MESSAGES,
    "ready_to_pick": "Chờ GHN đến lấy hàng",
    "picking": "GHN đang đến lấy hàng",
    "picked": "GHN đã lấy hàng từ khách",
    "delivering": "Đang giao về nhà sách",
    "delivered": "Đã giao về nhà sách, chờ kiểm nhận",
    "delivery_fail": "Chưa giao được về nhà sách",
    "cancel": "Đã hủy lấy hàng",
    "return": "GHN sẽ trả lại kiện cho khách",
    "returning": "Đang trả lại kiện cho khách",
    "returned": "Đã trả lại kiện cho khách",
}

INTERNAL_PICKUP_MESSAGES = {
    **PICKUP_MESSAGES,
    "ready_to_pick": "Chờ lấy hàng tại địa chỉ của khách",
    "picked": "Đã lấy hàng từ khách",
}


def pickup_steps(status):
    """Only the next test steps for a GHN parcel travelling from customer to shop."""
    if status in ("ready_to_pick", "picking", "money_collect_picking"):
        return ("picked", "cancel")
    if status == "picked":
        return ("delivering", "storing")
    if status in ("storing", "sorting", "transporting"):
        return ("delivering",)
    if status in ("delivering", "money_collect_delivering"):
        return ("delivered", "delivery_fail")
    if status == "delivery_fail":
        return ("delivering", "returning")
    if status in ("waiting_to_return", "return", "return_transporting", "return_sorting", "return_fail"):
        return ("returning",)
    if status == "returning":
        return ("returned",)
    return ()


def return_info(cursor, code, status, shipment, items, *, staff, can_manage=False):
    if status not in ("DA_GIAO", "DA_HOAN_TAT") and status not in RETURN_STATUSES:
        return None
    # The storefront SQL role cannot read staff identities or intake channel.
    config = ghn.configured() if staff and can_manage else None
    extra = (", Y.MANV_LAP, Y.MANV_DUYET, Y.KENH, R.MANV_TAO, R.SHOP_ID, dbo.fn_MoiTruongGHN() AS GHN_ENV,"
             " S.MANV_BAO, S.MANV_NHAN") if staff else ""
    cursor.execute(f"""
        SELECT Y.MAYC, Y.NGAY_YEU_CAU, Y.LY_DO, Y.TRANGTHAI, Y.NGAY_DUYET, Y.PHAN_HOI,
               T.MASP, T.SOLUONG, R.MA_VAN_DON, R.TRANGTHAI_GHN, R.DONG_BO_LAN_CUOI,
               R.MA_YEU_CAU, R.NGAY_GUI, R.BEN_TRA_PHI, R.PHI_VAN_CHUYEN, R.MO_PHONG,
               S.DON_VI_GUI, S.MA_GUI, S.NGAY_BAO, S.NGAY_NHAN {extra}
        FROM dbo.YEU_CAU_TRA_HANG_ONLINE Y
        JOIN dbo.CHI_TIET_TRA_HANG_ONLINE T ON T.MAYC = Y.MAYC
        LEFT JOIN dbo.GHN_TRA_HANG R ON R.MAYC=Y.MAYC
        LEFT JOIN dbo.GUI_TRA_HANG_ONLINE S ON S.MAYC=Y.MAYC
        WHERE Y.MADH = ? ORDER BY Y.MAYC DESC, T.MASP;
    """, code)
    requests = {}
    remaining = {item["product_code"]: item["quantity"] for item in items}
    for row in cursor.fetchall():
        if row.MAYC not in requests:
            entry = {"id": row.MAYC, "created_at": as_vietnam_time(row.NGAY_YEU_CAU), "reason": row.LY_DO,
                     "status": row.TRANGTHAI, "reviewed_at": as_vietnam_time(row.NGAY_DUYET),
                     "response": row.PHAN_HOI, "items": []}
            if staff:
                entry.update(created_by=row.MANV_LAP, reviewed_by=row.MANV_DUYET, channel=row.KENH)
            internal = (row.MA_YEU_CAU.startswith(internal_shipping.RETURN_PREFIX) if row.MA_YEU_CAU
                        else bool(shipment and shipment["tracking_code"] == "NB-" + code))
            if internal:
                entry["internal_shipping"] = True
            if row.MA_YEU_CAU:
                entry["pickup_requested_at"] = as_vietnam_time(row.NGAY_GUI)
                entry["fee_payer"] = row.BEN_TRA_PHI
            if row.MA_VAN_DON:
                messages = INTERNAL_PICKUP_MESSAGES if internal else PICKUP_MESSAGES
                entry["pickup"] = {
                    "tracking_code": row.MA_VAN_DON, "ghn_status": row.TRANGTHAI_GHN,
                    "description": messages.get(row.TRANGTHAI_GHN, "Chờ cập nhật hành trình"),
                    "synced_at": as_vietnam_time(row.DONG_BO_LAN_CUOI),
                    "manual": bool(row.MO_PHONG),
                }
                if staff or row.BEN_TRA_PHI == "buyer":
                    entry["pickup"]["shipping_fee"] = row.PHI_VAN_CHUYEN
                if staff:
                    entry["pickup"]["created_by"] = row.MANV_TAO
                if (config and config.environment == row.GHN_ENV == "staging" and row.SHOP_ID == config.shop_id
                        and not internal and not row.NGAY_BAO and row.TRANGTHAI == "CHO_NHAN_HANG"):
                    entry["pickup"]["manual_steps"] = [
                        {"status": step, "label": PICKUP_MESSAGES[step]} for step in pickup_steps(row.TRANGTHAI_GHN)
                    ]
            elif row.MA_YEU_CAU:
                entry["pickup_pending"] = True
            if row.NGAY_BAO:
                entry["handoff"] = {"carrier": row.DON_VI_GUI, "tracking_code": row.MA_GUI,
                                    "reported_at": as_vietnam_time(row.NGAY_BAO), "received_at": as_vietnam_time(row.NGAY_NHAN)}
                if staff:
                    entry["handoff"].update(reported_by=row.MANV_BAO, received_by=row.MANV_NHAN)
            requests[row.MAYC] = entry
        requests[row.MAYC]["items"].append({"product_code": row.MASP, "quantity": row.SOLUONG})
        if row.TRANGTHAI != "TU_CHOI":
            remaining[row.MASP] -= row.SOLUONG

    days = window_days()
    now = vietnam_now()
    delivered = as_vietnam_time(shipment["delivered_at"]) if shipment else None
    deadline = None
    blocked = None
    if not days:
        blocked = "Nhà sách đang tạm dừng tiếp nhận yêu cầu trả hàng mới."
    elif (not delivered or delivered > now or shipment["status"] != "GIAO_THANH_CONG"
          or not (shipment["tracking_code"] or "").strip()):
        blocked = "Chưa đủ thông tin vận đơn để xác nhận giao hàng thành công."
    else:
        deadline = delivered + timedelta(days=days)
        if now > deadline:
            blocked = "Đã hết hạn tiếp nhận yêu cầu trả hàng."
        elif any(r["status"] != "TU_CHOI" for r in requests.values()):
            blocked = "Đơn hàng đã có yêu cầu trả hàng."
    return {"window_days": days, "deadline": deadline, "blocked": blocked,
            "remaining": remaining, "requests": list(requests.values())}


def create_return(db, code: str, payload: ReturnRequest, key: str):
    _check_code(code)
    lines = [i.model_dump() for i in sorted(payload.items, key=lambda i: i.product_code)]
    canonical = json.dumps([payload.channel, payload.reason, lines], ensure_ascii=False)
    fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_LapYeuCauTraHangOnline ?, ?, ?, ?, ?, ?, ?;",
                       code, key, fingerprint, payload.reason, json.dumps(lines), window_days(), payload.channel)
        result, request_id = cursor.fetchone()
        if result == "missing":
            raise HTTPException(404, "Không tìm thấy đơn hàng.")
        if result not in ("created", "replay"):
            raise HTTPException(409, {
                "conflict": "Mã gửi đã dùng cho một yêu cầu khác.",
                "undelivered": "Đơn chưa có vận đơn giao thành công hợp lệ.",
                "expired": "Đơn đã hết hạn hoặc tạm ngừng tiếp nhận trả hàng.",
                "no_contact": "Chưa có tin nhắn của chủ đơn kể từ khi đặt hàng.",
                "quantity": "Chỉ nhận trả toàn bộ đơn, mỗi đơn chỉ có một yêu cầu đang xử lý.",
            }[result])
        return {"id": request_id, "idempotent_replay": result == "replay"}


def review_return(db, code: str, request_id: int, payload: Decision):
    _check_code(code)
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_DuyetTraHangOnline ?, ?, ?, ?;",
                       code, request_id, payload.status, payload.response)
        if not cursor.fetchone()[0]:
            raise HTTPException(409, "Yêu cầu không còn chờ duyệt. Vui lòng xem lại quyết định mới nhất.")
    return {"id": request_id, "status": payload.status}
