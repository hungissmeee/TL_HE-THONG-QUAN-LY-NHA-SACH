"""Trao đổi theo đơn và tiếp nhận trả hàng sau giao tại nhà sách."""

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.ghn_orders import transaction


def window_days() -> int:
    try:
        days = int(os.getenv("BOOKSTORE_RETURN_WINDOW_DAYS", "7"))
    except ValueError:
        return 0
    return days if 1 <= days <= 365 else 0


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value else None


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


def _check_code(code):
    # SQL Server truncates oversized procedure parameters.
    if not code.isascii() or len(code) > 24 or code.strip() != code:
        raise HTTPException(404, "Không tìm thấy đơn hàng.")


def messages(db, code: str, *, customer: str | None, before: int, after: int):
    _check_code(code)
    if before and after:
        raise HTTPException(422, "Chỉ chọn một mốc tin nhắn.")
    with transaction(db) as cursor:
        cursor.execute("""
            SELECT MADH FROM dbo.DON_HANG_ONLINE
            WHERE MADH = ? AND MAKH IS NOT NULL AND (? IS NULL OR MAKH = ?);
        """, code, customer, customer)
        if not cursor.fetchone():
            raise HTTPException(404, "Không tìm thấy cuộc trò chuyện.")
        direction = "ASC" if after else "DESC"
        cursor.execute(f"""
            SELECT TOP (41) MATIN, NOI_DUNG, NGAY_GUI, NHAN_VIEN
            FROM dbo.vw_TinNhanDonOnline
            WHERE MADH = ? AND MATIN > ? AND (? = 0 OR MATIN < ?)
            ORDER BY MATIN {direction};
        """, code, after, before, before)
        rows = cursor.fetchall()
    batch = rows[:40]
    if not after:
        batch.reverse()
    return {"more": len(rows) > 40, "items": [
        {"id": r.MATIN, "text": r.NOI_DUNG, "sent_at": _utc(r.NGAY_GUI),
         "sender": "staff" if r.NHAN_VIEN else "customer"} for r in batch
    ]}


def send_message(db, code: str, payload: Message, *, customer: str | None):
    _check_code(code)
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_GuiTinNhanDonOnline ?, ?, ?, ?;",
                       code, customer, payload.client_id, payload.text)
        result, message_id = cursor.fetchone()
        if result == "missing":
            raise HTTPException(404, "Không tìm thấy cuộc trò chuyện.")
        if result == "limited":
            raise HTTPException(429, "Bạn đã gửi nhiều tin liên tiếp. Vui lòng thử lại sau một phút.")
        if result != "sent":
            raise HTTPException(409, "Mã tin nhắn đã được dùng.")
        return {"id": message_id}


def return_info(cursor, code, status, shipment, items, *, staff):
    if status not in ("DA_GIAO", "DA_HOAN_TAT"):
        return None
    # The storefront SQL role cannot read staff identities or intake channel.
    extra = ", Y.MANV_LAP, Y.MANV_DUYET, Y.KENH" if staff else ""
    cursor.execute(f"""
        SELECT Y.MAYC, Y.NGAY_YEU_CAU, Y.LY_DO, Y.TRANGTHAI, Y.NGAY_DUYET, Y.PHAN_HOI,
               T.MASP, T.SOLUONG {extra}
        FROM dbo.YEU_CAU_TRA_HANG_ONLINE Y
        JOIN dbo.CHI_TIET_TRA_HANG_ONLINE T ON T.MADH = Y.MADH AND T.MAYC = Y.MAYC
        WHERE Y.MADH = ? ORDER BY Y.MAYC DESC, T.MASP;
    """, code)
    requests = {}
    remaining = {item["product_code"]: item["quantity"] for item in items}
    for row in cursor.fetchall():
        if row.MAYC not in requests:
            entry = {"id": row.MAYC, "created_at": _utc(row.NGAY_YEU_CAU), "reason": row.LY_DO,
                     "status": row.TRANGTHAI, "reviewed_at": _utc(row.NGAY_DUYET),
                     "response": row.PHAN_HOI, "items": []}
            if staff:
                entry.update(created_by=row.MANV_LAP, reviewed_by=row.MANV_DUYET, channel=row.KENH)
            requests[row.MAYC] = entry
        requests[row.MAYC]["items"].append({"product_code": row.MASP, "quantity": row.SOLUONG})
        if row.TRANGTHAI != "TU_CHOI":
            remaining[row.MASP] -= row.SOLUONG

    days = window_days()
    now = datetime.now(timezone.utc)
    delivered = _utc(shipment["delivered_at"]) if shipment else None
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
        elif not any(remaining.values()):
            blocked = "Tất cả sản phẩm đã có yêu cầu đang chờ duyệt hoặc đã được duyệt."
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
                "no_contact": "Chưa có tin nhắn của khách trong đơn này.",
                "quantity": "Sản phẩm không thuộc đơn hoặc số lượng vượt quá số còn được trả.",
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
