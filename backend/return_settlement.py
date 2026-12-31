"""Whole-order returns after delivery. Original charge and delivery remain auditable."""
import json
from typing import Literal

from fastapi import HTTPException
from pydantic import Field, model_validator

from backend import ghn, reservations
from backend.ghn_orders import transaction
from backend.online_time import as_vietnam_time
from backend.order_support import ReturnLine, _Input, _check_code


class InspectedLine(ReturnLine):
    damaged: int = Field(strict=True, ge=0, le=2147483647)


class Inspection(_Input):
    items: list[InspectedLine] = Field(min_length=1, max_length=500)
    note: str | None = Field(default=None, max_length=500)
    confirmed: bool = Field(strict=True)

    @model_validator(mode="after")
    def validate_items(self):
        if not self.confirmed:
            raise ValueError("Cần xác nhận đã nhận đủ toàn bộ đơn hàng.")
        if len({i.product_code.casefold() for i in self.items}) != len(self.items):
            raise ValueError("Mỗi sản phẩm chỉ kiểm một lần.")
        if any(i.damaged > i.quantity for i in self.items):
            raise ValueError("Số lượng hỏng vượt số lượng đã giao.")
        if self.note and len(self.note.encode("utf-16-le")) > 1000:
            raise ValueError("Ghi chú quá dài.")
        return self


class Refund(_Input):
    amount: int = Field(strict=True, gt=0, le=9999999999999)
    method: Literal["TIEN_MAT", "CHUYEN_KHOAN", "VNPAY", "NOI_BO"]
    reference: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{2,99}$")
    confirmed: bool = Field(strict=True)


def inspect(db, code, payload):
    _check_code(code)
    with transaction(db) as cursor:
        if not reservations.lock_stock(cursor):
            raise HTTPException(409, "Kho đang bận. Vui lòng thử lại.")
        cursor.execute("EXEC dbo.sp_KiemNhanTraOnline ?, ?, ?;", code,
                       json.dumps([line.model_dump() for line in payload.items]), payload.note or None)
        if not cursor.fetchone()[0]:
            raise HTTPException(409, "Cần nhận đủ tất cả kiện và kiểm đúng toàn bộ đơn, mỗi đơn chỉ kiểm một lần.")
    return {"updated": True, "restocked": sum(line.quantity - line.damaged for line in payload.items)}


def confirm_refund(db, code, payload):
    _check_code(code)
    if not payload.confirmed:
        raise HTTPException(409, "Cần xác nhận đã hoàn đủ tiền cho khách.")
    if payload.method == "NOI_BO" and ghn.require_config().environment != "staging":
        raise HTTPException(409, "Chỉ mô phỏng hoàn tiền trên môi trường thử nghiệm.")
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_XacNhanHoanTraOnline ?, ?, ?, ?;",
                       code, payload.amount, payload.method, payload.reference)
        if not cursor.fetchone()[0]:
            raise HTTPException(409, "Kiểm tra lại trạng thái đơn, số tiền thực thu, phương thức và mã chứng từ đã dùng.")
    return {"updated": True, "refunded": payload.amount}


def add_to_order(cursor, code, info, history, *, staff=False, manager=False):
    """Merge return events into the ordinary order timeline. No private notes on Shop."""
    if not info or not info["requests"]:
        return

    def event(at, status, text, actor=None, source="NHAN_VIEN"):
        if not at:
            return
        if staff:
            history.append(dict(from_status=None, to_status=status, source=source, updated_by=actor,
                                note=text, updated_at=at))
        else:
            history.append(dict(previous_status=None, status=status, source=source, updated_by=None,
                                note=text, created_at=at))

    for r in info["requests"]:
        label = f"Phiếu #{r['id']}"
        event(r["created_at"], "CHO_DUYET_TRA", label, r.get("created_by"))
        if r["status"] == "TU_CHOI":
            event(r["reviewed_at"], "TU_CHOI_TRA", label, r.get("reviewed_by"))
            continue
        event(r["reviewed_at"], "CHO_GUI_TRA", label, r.get("reviewed_by"))
        pickup = r.get("pickup")
        if r.get("pickup_requested_at"):
            message = ("Vận đơn ngược " + pickup["tracking_code"]) if pickup else "Đang kiểm tra mã lấy hàng."
            event(r["pickup_requested_at"], "DANG_TRA_HANG", message, (pickup or {}).get("created_by"))
        if pickup:
            state = pickup["ghn_status"]
            if state == "delivered":
                event(pickup["synced_at"], "CHO_KIEM_NHAN", "Kiện trả đã về nhà sách.", source="HE_THONG")
            elif state in ("cancel", "returned"):
                event(pickup["synced_at"], "CHO_GUI_TRA", pickup["description"], source="HE_THONG")
        if handoff := r.get("handoff"):
            if handoff["tracking_code"]:
                event(handoff["reported_at"], "DANG_TRA_HANG", "Khách tự gửi · " + handoff["tracking_code"],
                      handoff.get("reported_by"))
            event(handoff["received_at"], "CHO_KIEM_NHAN",
                  "Đã nhận kiện" if handoff["tracking_code"] else "Nhận tại quầy", handoff.get("received_by"))

    private = ", B.MANV AS NGUOI_KIEM, B.GHI_CHU" if staff else ""
    if staff and manager:
        private += ", H.MANV AS NGUOI_HOAN, H.CHUNG_TU"
    cursor.execute(f"""
        SELECT B.NGAY_KIEM, H.NGAY_HOAN, H.PHUONG_THUC, H.SO_TIEN,
               P.PHUONG_THUC AS GOC, P.TRANGTHAI, P.NGAYCAPNHAT {private}
        FROM dbo.BIEN_BAN_TRA_ONLINE B
        LEFT JOIN dbo.HOAN_TIEN_ONLINE H ON H.MADH=B.MADH
        OUTER APPLY (
            SELECT TOP (1) PHUONG_THUC, TRANGTHAI, NGAYCAPNHAT
            FROM dbo.vw_GiaoDichShop
            WHERE MADH=B.MADH AND TRANGTHAI IN ('THANH_CONG','CHO_THANH_TOAN')
            ORDER BY CASE WHEN TRANGTHAI='THANH_CONG' THEN 0 ELSE 1 END, MATT DESC
        ) P
        WHERE B.MADH=?;
    """, code)
    row = cursor.fetchone()
    if row:
        at = as_vietnam_time(row.NGAY_KIEM)
        checked = info["inspection"] = {"at": at}
        message = "Nhà sách đã nhận đủ toàn bộ đơn."
        if staff:
            cursor.execute("""
                SELECT I.MASP, I.SL_LOI, C.SOLUONG-I.SL_LOI AS SL_TOT
                FROM dbo.CHI_TIET_KIEM_TRA_ONLINE I
                JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=I.MADH AND C.MASP=I.MASP
                WHERE I.MADH=? ORDER BY I.MASP;
            """, code)
            rows = cursor.fetchall()
            checked.update(by=row.NGUOI_KIEM, note=row.GHI_CHU,
                           items=[dict(product_code=x.MASP, damaged=x.SL_LOI, restocked=x.SL_TOT) for x in rows])
            message = f"Nhập lại {sum(x.SL_TOT for x in rows)}, hỏng {sum(x.SL_LOI for x in rows)}."
        paid_at = as_vietnam_time(row.NGAYCAPNHAT) if row.TRANGTHAI == "THANH_CONG" else None
        cod_pending = row.GOC == "COD" and (not paid_at or paid_at > at)
        event(at, "CHO_DOI_SOAT_COD" if cod_pending else "CHO_HOAN_TIEN", message, checked.get("by"))
        if cod_pending and paid_at:
            event(paid_at, "CHO_HOAN_TIEN", "Đã đối soát COD.")
        if row.NGAY_HOAN:
            refund = info["refund"] = dict(at=as_vietnam_time(row.NGAY_HOAN), amount=row.SO_TIEN, method=row.PHUONG_THUC)
            if staff and manager:
                refund.update(by=row.NGUOI_HOAN, reference=row.CHUNG_TU)
            message = ("Đã mô phỏng hoàn tiền nội bộ." if row.PHUONG_THUC == "NOI_BO"
                       else "Đã hoàn toàn bộ tiền hàng và phí giao đã thu.")
            event(refund["at"], "DA_HOAN_TIEN", message, refund.get("by"))
    history.sort(key=lambda e: e["updated_at" if staff else "created_at"], reverse=staff)
