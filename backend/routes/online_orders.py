"""API quản lý đơn hàng trực tuyến dành cho nhân viên."""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.online_time import as_vietnam_time, order_date_bounds
from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page
from backend.routes.storefront import get_online_db
from backend import reservations, ghn, ghn_orders, ghn_returns, internal_shipping, order_support, return_settlement

logger = logging.getLogger("bookstore.web.online_orders")
router = APIRouter(prefix="/api/v1/online-orders", tags=["online-orders"])

ORDER_STATUSES = {
    *order_support.RETURN_STATUSES,
    "CHO_XAC_NHAN", "DA_XAC_NHAN", "DANG_CHUAN_BI",
    "DANG_GIAO", "DA_GIAO", "DA_HUY", "YEU_CAU_HOAN_TRA", "DA_HOAN_TAT",
}
# The first two stages precede shipment creation. Once packing starts,
# use only the latest tracking code, including for older, non-GHN orders.
OVERVIEW_ORDERS = """
    NULLIF(D.MADH, '') IS NOT NULL
    AND COALESCE(Z.TRANGTHAI, '') <> 'DA_HOAN_TIEN'
    AND (
        Z.TRANGTHAI IS NOT NULL
        OR (D.TRANGTHAI = 'CHO_XAC_NHAN'
         AND D.TRANGTHAI_THANH_TOAN IN ('COD_CHO_THU', 'THANH_CONG', 'CHO_THANH_TOAN')
         AND (D.HAN_GIU IS NULL OR D.HAN_GIU > DATEADD(HOUR, 7, SYSUTCDATETIME())))
        OR D.TRANGTHAI = 'DA_XAC_NHAN'
        OR (D.TRANGTHAI IN ('DANG_CHUAN_BI', 'DANG_GIAO', 'DA_GIAO')
            AND NULLIF((
                SELECT TOP (1) V.MA_VAN_DON FROM dbo.VAN_DON V
                WHERE V.MADH = D.MADH ORDER BY V.MAVD DESC
            ), '') IS NOT NULL)
    )
"""
TRANSITIONS = {
    "CHO_XAC_NHAN": {"DA_XAC_NHAN"},
    "DA_XAC_NHAN": {"DANG_CHUAN_BI"},
    "DANG_CHUAN_BI": {"DANG_GIAO"},
    "DANG_GIAO": set(),
    "DA_GIAO": set(),
    "YEU_CAU_HOAN_TRA": set(),
    "DA_HOAN_TAT": set(),
    "DA_HUY": set(),
}


class OrderStatusWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal[
        "DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO",
    ]
    note: str | None = Field(default=None, max_length=500)
    confirm_ghn: bool = Field(default=False, strict=True)


class OrderCancellation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=500)
    shipment_id: int | None = Field(default=None, gt=0, strict=True)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        if any(not char.isprintable() and char not in "\r\n\t" for char in value):
            raise ValueError("Lý do hủy chứa ký tự không hợp lệ.")
        if len(value.encode("utf-16-le")) > 1000:
            raise ValueError("Lý do hủy tối đa 500 ký tự.")
        return value


ShipmentStep = Literal[
    "DA_LAY_HANG", "DANG_LUU_KHO", "DANG_GIAO",
    "GIAO_THANH_CONG", "GIAO_THAT_BAI", "DA_HOAN_VE",
]


class ManualShipmentWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    previous_status: str = Field(min_length=1, max_length=30)
    status: ShipmentStep


class ShipmentStatusWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: ShipmentStep
    description: str | None = Field(default=None, max_length=500)
    location: str | None = Field(default=None, max_length=255)

    @field_validator("description", "location")
    @classmethod
    def normalize_event_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


SHIPMENT_TRANSITIONS = {
    "CHO_LAY_HANG": {"DA_LAY_HANG", "GIAO_THAT_BAI"},
    "DA_LAY_HANG": {"DANG_LUU_KHO", "DANG_GIAO", "GIAO_THAT_BAI"},
    "DANG_LUU_KHO": {"DANG_GIAO", "GIAO_THAT_BAI"},
    "DANG_GIAO": {"GIAO_THANH_CONG", "GIAO_THAT_BAI"},
    "GIAO_THAT_BAI": {"DA_HOAN_VE"},
    "GIAO_THANH_CONG": set(),
    "DA_HOAN_VE": set(),
}


MANUAL_LABELS = {
    "DA_LAY_HANG": "Đã lấy hàng", "DANG_LUU_KHO": "Đang lưu kho", "DANG_GIAO": "Đang giao",
    "GIAO_THANH_CONG": "Giao thành công", "GIAO_THAT_BAI": "Giao thất bại", "DA_HOAN_VE": "Đã hoàn về",
}


def _manual_steps(status, carrier_status, order_status, payment_status, cancel_requested):
    if (order_status not in {"DANG_CHUAN_BI", "DANG_GIAO"}
            or payment_status not in {"COD_CHO_THU", "THANH_CONG"}
            or carrier_status in {"exception", "lost", "damage", "scrap", "cancel", "returned", "delivered"}):
        return []
    if status == "CHO_LAY_HANG":
        return ["DA_LAY_HANG"] if not cancel_requested and ghn.can_cancel(carrier_status) else []
    return [step for step in MANUAL_LABELS if step in SHIPMENT_TRANSITIONS.get(status, ())]


def _identity(context: AuthenticatedContext) -> tuple[str, str, bool]:
    user = context.principal.get("user") or {}
    username = str(user.get("username") or "").strip()
    role = str(user.get("role") or "").strip()
    return username, role, username.casefold() == "admin"


def _require_online_orders(context: AuthenticatedContext) -> tuple[str, str, bool]:
    require_page(context, "online_orders")
    username, role, is_admin = _identity(context)
    if not (is_admin or role.casefold() in {"quản lý", "nhân viên kho"}):
        raise HTTPException(status_code=403, detail="Chỉ Quản lý, Nhân viên kho hoặc Admin được xử lý đơn online.")
    return username, role, is_admin


def _can_manage_all(context: AuthenticatedContext) -> bool:
    username, role, is_admin = _identity(context)
    return is_admin or role.casefold() == "quản lý"


def _order_summary(row) -> dict:
    return {
        "order_code": row[0],
        "created_at": as_vietnam_time(row[1]),
        "receiver_name": row[2],
        "receiver_phone": row[3],
        "total": row[4],
        "status": row[5],
        "payment_status": row[6],
        "payment_method": row[7],
        "line_count": int(row[8] or 0),
        "item_count": int(row[9] or 0),
        "carrier_name": row[10],
        "tracking_code": row[11],
        "shipment_status": row[12],
        "waiting_since": as_vietnam_time(row[13]),
        "ghn_synced_at": as_vietnam_time(row[14]),
    }


class InternalShippingWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = Field(strict=True)
    fee: int = Field(strict=True, ge=1, le=internal_shipping.MAX_FEE)


def _require_shipping_admin(context):
    if not _require_online_orders(context)[2]:
        raise HTTPException(403, "Chỉ Admin được cấu hình vận chuyển nội bộ.")


def _internal_shipping_problem(cursor) -> str | None:
    config, invalid = ghn.read_config()
    if not config:
        return "Kiểm tra " + ", ".join(invalid) + " trong .env rồi khởi động lại backend."
    if config.environment != "staging":
        return "Chỉ có thể bật trên GHN staging. Ứng dụng đang dùng production."
    if not ghn_orders.installed(cursor) or not ghn_orders.location_storage_ready(cursor):
        return "Cơ sở dữ liệu chưa có đủ cấu trúc GHN và địa chỉ hai cấp."
    cursor.execute("SELECT dbo.fn_MoiTruongGHN();")
    if cursor.fetchone()[0] != "staging":
        return "Cơ sở dữ liệu chưa dùng GHN staging. Hãy kết nối với cơ sở dữ liệu thử nghiệm."
    return None


@router.get("/settings/internal-shipping")
def get_internal_shipping(context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_shipping_admin(context)
    with ghn_orders.transaction(context.db.get_connection()) as cursor:
        problem = _internal_shipping_problem(cursor)
        if problem:
            return {"available": False, "reason": problem}
        fee = internal_shipping.active_fee(cursor, "staging")
        return {"available": True, "enabled": fee is not None, "fee": fee or internal_shipping.DEFAULT_FEE}


@router.put("/settings/internal-shipping")
def set_internal_shipping(payload: InternalShippingWrite,
                          context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_shipping_admin(context)
    with ghn_orders.transaction(context.db.get_connection()) as cursor:
        problem = _internal_shipping_problem(cursor)
        if problem:
            raise HTTPException(403, problem)
        # Serialize a switch with checkout so it cannot change between validation and commit.
        if not reservations.lock_stock(cursor):
            raise HTTPException(409, "Kho đang có giao dịch khác. Vui lòng thử lại.")
        internal_shipping.set_fee(cursor, payload.fee if payload.enabled else 0)
        return {"available": True, "enabled": payload.enabled, "fee": payload.fee}


@router.get("")
def list_online_orders(
    from_overview: bool = False,
    queue: Literal["cancel", "restock", "refund", "cod", "missing", "returns", "pickup", "failed", "self_sent"] | None = None,
    status: str | None = Query(default=None, max_length=30),
    keyword: str = Query(default="", max_length=150),
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100000),
    after_time: datetime | None = None,
    after_code: str | None = Query(default=None, min_length=1, max_length=24),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_online_orders(context)
    can_manage = _can_manage_all(context)
    if queue and not can_manage:
        raise HTTPException(status_code=403, detail="Chỉ Quản lý hoặc Admin được lọc đơn cần xử lý.")
    if status and status not in ORDER_STATUSES:
        raise HTTPException(status_code=422, detail="Trạng thái đơn hàng không hợp lệ.")
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="Ngày bắt đầu không được lớn hơn ngày kết thúc.")
    continuation = after_time is not None
    if continuation != (after_code is not None) or (continuation and offset):
        raise HTTPException(422, "Vui lòng dùng cả thời điểm và mã đơn, không kèm độ lệch.")
    # Both the count and the page use exactly the same filters. Only managers
    # query the work view, which contains the private cancellation timestamp.
    source = "FROM dbo.DON_HANG_ONLINE D LEFT JOIN dbo.vw_TrangThaiTraOnline Z ON Z.MADH=D.MADH"
    times, ordering = "NULL AS WAITING, NULL AS SYNCED", "D.NGAYDAT DESC, D.MADH DESC"
    keyword = keyword.strip()
    lower, upper = order_date_bounds(start_date, end_date)
    params = [status, status, keyword, keyword, keyword, keyword, lower, lower, upper, upper]
    if queue:
        source += " JOIN dbo.vw_ViecCanXuLyDonOnline Q ON Q.MADH = D.MADH AND Q.LOAI = ?"
        params.insert(0, queue)
        times, ordering = "Q.CHO_TU AS WAITING, Q.DONG_BO_LAN_CUOI AS SYNCED", "Q.CHO_TU, D.MADH"
    filters = """
        WHERE (? IS NULL OR COALESCE(Z.TRANGTHAI, D.TRANGTHAI) = ?)
          AND (? = N'' OR D.MADH LIKE N'%' + ? + N'%'
               OR D.TEN_NGUOI_NHAN LIKE N'%' + ? + N'%'
               OR D.SDT_NGUOI_NHAN LIKE N'%' + ? + N'%')
          AND (? IS NULL OR D.NGAYDAT >= ?)
          AND (? IS NULL OR D.NGAYDAT < ?)
    """
    if from_overview:
        filters += " AND " + OVERVIEW_ORDERS
    # The first page is counted once. When loading all orders, continue past
    # the last (Vietnam wall time, code) pair even if newer orders arrived.
    matches = "COUNT_BIG(*) OVER ()"
    if continuation:
        try:
            moment = as_vietnam_time(after_time).replace(tzinfo=None)
        except (OverflowError, ValueError) as exc:
            raise HTTPException(422, "Thời điểm đơn hàng không hợp lệ.") from exc
        column, op = ("Q.CHO_TU", ">") if queue else ("D.NGAYDAT", "<")
        filters += f" AND ({column} {op} ? OR ({column} = ? AND D.MADH {op} ?))"
        params.extend((moment, moment, after_code))
        matches = "NULL"
    cursor = context.db.get_connection().cursor()
    try:
        cursor.execute(f"""
            WITH PageOrders AS (
                SELECT D.MADH, D.NGAYDAT, D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN,
                       COALESCE(Z.TRANGTHAI, D.TRANGTHAI) AS TRANGTHAI,
                       COALESCE(Z.THANH_TOAN, D.TRANGTHAI_THANH_TOAN) AS THANH_TOAN,
                       {times}, {matches} AS MATCHES
                {source}
                {filters}
                ORDER BY {ordering}
                OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            )
            SELECT
                D.MADH, D.NGAYDAT, D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN,
                T.TONG_THANH_TOAN, D.TRANGTHAI, D.THANH_TOAN,
                P.PHUONG_THUC, CT.LINES, CT.ITEMS,
                V.DON_VI_VAN_CHUYEN, V.MA_VAN_DON, V.TRANGTHAI, D.WAITING, D.SYNCED, D.MATCHES
            FROM PageOrders D
            LEFT JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
            CROSS APPLY (
                SELECT COUNT(*) AS LINES, SUM(SOLUONG) AS ITEMS
                FROM dbo.CHI_TIET_DON_HANG_ONLINE WHERE MADH = D.MADH
            ) CT
            OUTER APPLY (
                SELECT TOP (1) GD.PHUONG_THUC
                FROM dbo.vw_GiaoDichShop GD
                WHERE GD.MADH = D.MADH
                ORDER BY GD.MATT DESC
            ) P
            OUTER APPLY (
                SELECT TOP (1) VD.DON_VI_VAN_CHUYEN, VD.MA_VAN_DON, VD.TRANGTHAI
                FROM dbo.VAN_DON VD
                WHERE VD.MADH = D.MADH
                ORDER BY VD.MAVD DESC
            ) V
            ORDER BY {ordering.replace("Q.CHO_TU", "D.WAITING")};
        """, *params, offset, limit + 1 if continuation else limit)
        page = cursor.fetchall()
        rows = [_order_summary(row) for row in page[:limit]]
        total_rows = None if continuation else (int(page[0][15]) if page else 0)
        if not page and offset:
            cursor.execute(f"SELECT COUNT_BIG(*) {source} {filters};", *params)
            total_rows = int(cursor.fetchone()[0])
        return {
            "items": rows, "total": total_rows, "limit": limit, "offset": offset,
            "has_more": len(page) > limit if continuation else offset + len(rows) < total_rows,
            "permissions": {
                "can_manage": can_manage,
                "can_prepare": True,
            },
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể tải danh sách đơn hàng online")
        raise HTTPException(status_code=400, detail="Không thể tải danh sách đơn hàng online.") from exc
    finally:
        cursor.close()


def _shipment_histories(cursor, order_code):
    """Read history only for shipments of this already authorized order."""
    cursor.execute("""
        SELECT L.MAVD, L.TRANGTHAI, L.MO_TA, L.DIEM_CAP_NHAT, L.NGAYCAPNHAT
        FROM dbo.LICH_SU_VAN_DON L
        JOIN dbo.VAN_DON V ON V.MAVD = L.MAVD
        WHERE V.MADH = ?
        ORDER BY L.MAVD DESC, L.NGAYCAPNHAT DESC, L.MALICH_VD DESC;
    """, order_code)
    histories = {}
    for shipment_id, status, description, location, timestamp in cursor.fetchall():
        histories.setdefault(int(shipment_id), []).append({
            "status": status, "description": description,
            "location": location, "updated_at": as_vietnam_time(timestamp),
        })
    return histories


@router.get("/{order_code}")
def get_online_order(
    order_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_online_orders(context)
    cursor = context.db.get_connection().cursor()
    try:
        # Warehouse staff only have column grants for MADH and LY_DO.
        can_manage = _can_manage_all(context)
        request_time = "Y.NGAY_YEU_CAU" if can_manage else "NULL"
        cursor.execute(f"""
            SELECT D.MADH, D.MAKH, D.NGAYDAT, COALESCE(Z.TRANGTHAI, D.TRANGTHAI) AS TRANGTHAI,
                   COALESCE(Z.THANH_TOAN, D.TRANGTHAI_THANH_TOAN) AS TRANGTHAI_THANH_TOAN,
                   D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN, D.EMAIL_NGUOI_NHAN,
                   DG.MATT, DG.MAPX, DG.TENTT, DG.TENPX,
                   D.DIA_CHI_GIAO_HANG, D.GHICHU,
                   T.TIEN_HANG, T.TIEN_GIAM, D.PHI_VAN_CHUYEN,
                   T.TONG_THANH_TOAN, D.MANV_XULY, D.NGAYCAPNHAT, D.NGAY_NHAP_LAI, Y.LY_DO,
                   {request_time} AS CANCEL_REQUESTED_AT, T.MAKM, T.GIAM_VAN_CHUYEN
            FROM dbo.DON_HANG_ONLINE D
            LEFT JOIN dbo.vw_TrangThaiTraOnline Z ON Z.MADH=D.MADH
            LEFT JOIN dbo.YEU_CAU_HUY_DON Y ON Y.MADH = D.MADH
            JOIN dbo.vw_DiaGioiDonHang DG ON DG.MAPX = D.MAPX
            LEFT JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
            WHERE D.MADH = ?;
        """, order_code)
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
        cursor.execute("""
            SELECT
                CT.MASP, CT.TENSP_TAI_THOI_DIEM_DAT, CT.DONGIA, CT.VAT,
                CT.SOLUONG, CT.TIEN_GIAM, CAST(CT.DONGIA * CT.SOLUONG - CT.TIEN_GIAM AS DECIMAL(15,2)) AS THANH_TIEN,
                S.ISBN, S.NAMXB, NXB.TENNXB,
                (SELECT STRING_AGG(TG.TENTG, N', ')
                 FROM dbo.THUOC_TG TTG
                 INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                 WHERE TTG.MASP = CT.MASP) AS AUTHORS,
                (SELECT STRING_AGG(TL.TENTL, N', ')
                 FROM dbo.THUOC_TL TTL
                 INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                 WHERE TTL.MASP = CT.MASP) AS GENRES,
                TH.TENTH, TH.XUATXU, SPK.NGAYSX,
                SP.MO_TA, A.URL_ANH, CT.MAKM_SP, CT.GIA_GOC
            FROM dbo.CHI_TIET_DON_HANG_ONLINE CT
            LEFT JOIN dbo.SACH S ON S.MASP = CT.MASP
            LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
            LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = CT.MASP
            LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
            LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
            OUTER APPLY (
                SELECT TOP (1) URL_ANH
                FROM dbo.ANH_SAN_PHAM
                WHERE MASP = CT.MASP
                ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
            ) A
            WHERE CT.MADH = ? ORDER BY CT.MASP;
        """, order_code)
        items = [{
            "product_code": x[0], "product_name": x[1], "unit_price": x[2],
            "vat": x[3], "quantity": int(x[4]), "discount": x[5], "line_total": x[6],
            "isbn": x[7], "publication_year": x[8], "publisher": x[9],
            "authors": x[10], "genres": x[11], "brand": x[12],
            "brand_origin": x[13], "manufactured_at": x[14],
            "description": x[15], "image_url": x[16],
            **({"makm": x[17], "original_price": x[18]} if len(x) > 18 and x[17] else {}),
        } for x in cursor.fetchall()]
        cursor.execute("""
            SELECT MATT, PHUONG_THUC, MA_GIAO_DICH_NCC,
                   SOTIEN, TRANGTHAI, NGAYTAO, NGAYCAPNHAT
            FROM dbo.vw_GiaoDichShop
            WHERE MADH = ? ORDER BY MATT DESC;
        """, order_code)
        payments = [{
            "id": x[0], "method": x[1], "gateway": None if x[1] in ("COD", "BANK_TRANSFER") else x[1],
            "gateway_transaction": x[2], "amount": x[3], "status": x[4], "created_at": as_vietnam_time(x[5]), "updated_at": as_vietnam_time(x[6]),
        } for x in cursor.fetchall()]
        cursor.execute("""
            SELECT TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT,
                   NGUOI_CAP_NHAT, GHICHU, NGAYCAPNHAT
            FROM dbo.LICH_SU_DON_HANG
            WHERE MADH = ? ORDER BY NGAYCAPNHAT DESC, MALICH_SU DESC;
        """, order_code)
        history = [{
            "from_status": x[0], "to_status": x[1], "source": x[2],
            "updated_by": x[3], "note": x[4], "updated_at": as_vietnam_time(x[5]),
        } for x in cursor.fetchall()]

        cursor.execute("""
            SELECT MAVD, DON_VI_VAN_CHUYEN, MA_VAN_DON, URL_TRA_CUU,
                   PHI_VAN_CHUYEN, TRANGTHAI, NGAYTAO, NGAY_GIAO_THANH_CONG
            FROM dbo.VAN_DON
            WHERE MADH = ?
            ORDER BY MAVD DESC;
        """, order_code)
        shipment_rows = cursor.fetchall()
        selection = ghn_orders.selection(cursor, order_code)
        ghn_states = {}
        if selection:
            cursor.execute("""
                SELECT G.MAVD, G.TRANGTHAI_GHN, G.DONG_BO_LAN_CUOI, G.TU_CHOI_HUY_LAN_CUOI
                FROM dbo.GHN_VAN_DON G
                INNER JOIN dbo.VAN_DON V ON G.MAVD = V.MAVD WHERE V.MADH = ?;
            """, order_code)
            ghn_states = {r.MAVD: r for r in cursor.fetchall()}
        histories = _shipment_histories(cursor, order_code) if shipment_rows else {}
        shipments = []
        for shipment_row in shipment_rows:
            shipment_id = int(shipment_row[0])
            tracking_history = histories.get(shipment_id, [])
            carrier = ghn_states.get(shipment_id)
            carrier_status = carrier.TRANGTHAI_GHN if carrier else None
            manual = bool(carrier and selection["environment"] == "staging" and any(
                event["location"] == ghn_orders.MANUAL_LOCATION for event in tracking_history
            ))
            can_request = (carrier and selection["ready"] and not shipments
                           and row.TRANGTHAI in ("DANG_CHUAN_BI", "DANG_GIAO") and can_manage)
            steps = []
            if can_request and selection["environment"] == "staging":
                steps = _manual_steps(shipment_row[5], carrier_status, row.TRANGTHAI,
                                      row.TRANGTHAI_THANH_TOAN, bool(row.LY_DO))
            shipments.append({
                "id": shipment_id, "ghn_status": carrier_status,
                "manual": manual, "manual_steps": steps,
                "ghn_synced_at": as_vietnam_time(carrier.DONG_BO_LAN_CUOI) if carrier else None,
                "ghn_actions": ghn.allowed_actions(carrier_status) if can_request and not manual else [],
                "carrier_name": shipment_row[1],
                "tracking_code": shipment_row[2],
                "tracking_url": shipment_row[3],
                "shipping_fee": shipment_row[4],
                "status": shipment_row[5],
                "created_at": as_vietnam_time(shipment_row[6]),
                "delivered_at": as_vietnam_time(shipment_row[7]),
                "history": tracking_history,
            })
        latest = shipments[0] if shipments else None
        before_pickup = (row.TRANGTHAI in ("DANG_CHUAN_BI", "DANG_GIAO") and latest
                         and latest["status"] == "CHO_LAY_HANG" and ghn.can_cancel(latest["ghn_status"]))
        pending = bool(row.LY_DO and before_pickup)
        refused_at = None
        if can_manage and before_pickup and not pending:
            refused_at = as_vietnam_time(ghn_states[latest["id"]].TU_CHOI_HUY_LAN_CUOI)
        can_cancel = bool(can_manage and (
            (not latest and row.TRANGTHAI in ("CHO_XAC_NHAN", "DA_XAC_NHAN", "DANG_CHUAN_BI")
             and not (selection and selection["dispatched"]))
            or (before_pickup and not pending and selection["ready"])
            or (row.TRANGTHAI == "YEU_CAU_HOAN_TRA" and latest and latest["status"] == "DA_HOAN_VE")
        ))
        info = order_support.return_info(cursor, row.MADH, row.TRANGTHAI, latest, items,
                                         staff=True, can_manage=can_manage)
        return_settlement.add_to_order(cursor, row.MADH, info, history, staff=True, manager=can_manage)
        return {
            "header": {
                "order_code": row.MADH, "customer_code": row.MAKH, "created_at": as_vietnam_time(row.NGAYDAT),
                "status": row.TRANGTHAI, "payment_status": row.TRANGTHAI_THANH_TOAN,
                "receiver_name": row.TEN_NGUOI_NHAN, "receiver_phone": row.SDT_NGUOI_NHAN,
                "receiver_email": row.EMAIL_NGUOI_NHAN,
                "province_id": row.MATT, "ward_id": row.MAPX,
                "province": row.TENTT, "ward": row.TENPX, "address": row.DIA_CHI_GIAO_HANG,
                "note": row.GHICHU, "subtotal": row.TIEN_HANG, "discount": row.TIEN_GIAM,
                "voucher_code": row.MAKM,
                "cancellation_reason": row.LY_DO if (pending and can_manage) or row.TRANGTHAI == "DA_HUY" else None,
                "cancellation_pending": pending,
                "cancellation_requested_at": as_vietnam_time(row.CANCEL_REQUESTED_AT) if pending else None,
                "cancellation_refused_at": refused_at,
                "awaiting_restock": bool(row.TRANGTHAI == "DA_HUY" and latest and
                                         latest["status"] == "DA_HOAN_VE" and row.NGAY_NHAP_LAI is None),
                "shipping_fee": row.PHI_VAN_CHUYEN, "shipping_discount": row.GIAM_VAN_CHUYEN, "total": row.TONG_THANH_TOAN,
                "employee_code": row.MANV_XULY, "updated_at": as_vietnam_time(row.NGAYCAPNHAT),
            },
            "items": items, "payments": payments, "history": history,
            "shipments": shipments, "ghn": selection,
            "internal_shipping": any(event["from_status"] is None and event["source"] == "HE_THONG"
                                     and event["updated_by"] == internal_shipping.CREATOR for event in history),
            "returns": info,
            "permissions": {"can_manage": can_manage, "can_prepare": True, "can_cancel": can_cancel},
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể tải chi tiết đơn online %s", order_code)
        raise HTTPException(status_code=400, detail="Không thể tải chi tiết đơn hàng.") from exc
    finally:
        cursor.close()


@router.post("/{order_code}/returns")
def create_order_return(
    order_code: str, payload: order_support.ReturnRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9._-]{1,50}$"),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_online_orders(context)
    return order_support.create_return(context.db.get_connection(), order_code, payload, idempotency_key)


@router.post("/{order_code}/returns/inspect")
def inspect_order_return(
    order_code: str, payload: return_settlement.Inspection,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_online_orders(context)
    return return_settlement.inspect(context.db.get_connection(), order_code, payload)


@router.post("/{order_code}/returns/refund")
def refund_order_return(
    order_code: str, payload: return_settlement.Refund,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_online_orders(context)
    if not _can_manage_all(context):
        raise HTTPException(403, "Chỉ Quản lý hoặc Admin được xác nhận hoàn tiền.")
    return return_settlement.confirm_refund(context.db.get_connection(), order_code, payload)


@router.post("/{order_code}/returns/{request_id}/review")
def review_order_return(
    order_code: str, payload: order_support.Decision, request_id: int = Path(ge=1, le=2147483647),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_online_orders(context)
    if not _can_manage_all(context):
        raise HTTPException(403, "Chỉ Quản lý hoặc Admin được xét duyệt trả hàng.")
    return order_support.review_return(context.db.get_connection(), order_code, request_id, payload)


@router.post("/{order_code}/returns/{request_id}/self-shipment")
def record_self_shipment(order_code: str, payload: order_support.SelfShipment,
                         request_id: int = Path(ge=1, le=2147483647),
                         context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return order_support.record_handoff(context.db.get_connection(), order_code, request_id, payload)


@router.post("/{order_code}/returns/{request_id}/receipt")
def receive_return(order_code: str, payload: order_support.Receipt,
                   request_id: int = Path(ge=1, le=2147483647),
                   context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return order_support.record_handoff(context.db.get_connection(), order_code, request_id, payload)


@router.post("/{order_code}/returns/{request_id}/ghn/preview")
def preview_return_shipment(order_code: str, payload: ghn_returns.PickupOptions | None = None,
                            request_id: int = Path(ge=1, le=2147483647),
                            context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return ghn_returns.preview(context.db.get_connection(), order_code, request_id, payload)


@router.post("/{order_code}/returns/{request_id}/ghn", status_code=201)
def create_return_shipment(order_code: str, payload: ghn_returns.PickupConfirmation,
                           request_id: int = Path(ge=1, le=2147483647),
                           context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return ghn_returns.create(context.db.get_connection(), order_code, request_id, payload)


@router.post("/{order_code}/returns/{request_id}/internal/status")
def advance_internal_return(order_code: str, payload: ghn_returns.InternalStep,
                            request_id: int = Path(ge=1, le=2147483647),
                            context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return ghn_returns.advance_internal(context.db.get_connection(), order_code, request_id, payload)


@router.patch("/{order_code}/returns/{request_id}/ghn/staging-status")
def change_return_staging_status(order_code: str, payload: ghn_returns.StagingStep,
                                 request_id: int = Path(ge=1, le=2147483647),
                                 context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    if not _can_manage_all(context):
        raise HTTPException(403, "Chỉ Admin và Quản lý được chuyển trạng thái thủ công.")
    return ghn_returns.advance_staging(context.db.get_connection(), order_code, request_id, payload)


@router.post("/{order_code}/returns/{request_id}/ghn/recover")
def recover_return_shipment(order_code: str, request_id: int = Path(ge=1, le=2147483647),
                            context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return ghn_returns.recover(context.db.get_connection(), order_code, request_id)


@router.post("/{order_code}/returns/{request_id}/ghn/sync")
def sync_return_shipment(order_code: str, request_id: int = Path(ge=1, le=2147483647),
                         context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return ghn_returns.sync(context.db.get_connection(), ghn.require_config(), order_code, request_id)


@router.post("/{order_code}/cancel")
def cancel_online_order(order_code: str, payload: OrderCancellation,
                        context: AuthenticatedContext = Depends(get_authenticated_context)):
    username, _, _ = _require_online_orders(context)
    if not _can_manage_all(context):
        raise HTTPException(403, "Chỉ Quản lý hoặc Admin được hủy đơn online.")
    db = context.db.get_connection()
    with ghn_orders.transaction(db) as cursor:
        if not reservations.lock_stock(cursor):
            raise HTTPException(409, "Kho đang bận. Vui lòng thử lại.")
        ghn_orders.lock_order_before_shipment(cursor, order_code)
        cursor.execute("""
            SELECT D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN, V.MAVD, V.TRANGTHAI, Y.MADH,
                   CASE WHEN EXISTS (SELECT 1 FROM dbo.GIU_HANG_DON_HANG G
                       WHERE G.MADH = D.MADH AND G.TRANGTHAI = 'DA_XUAT') THEN 1 ELSE 0 END
            FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
            LEFT JOIN dbo.YEU_CAU_HUY_DON Y ON Y.MADH = D.MADH
            OUTER APPLY (SELECT TOP (1) MAVD, TRANGTHAI FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
                         WHERE MADH = D.MADH ORDER BY MAVD DESC) V
            WHERE D.MADH = ?;
        """, order_code)
        row = cursor.fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy đơn hàng.")
        status, payment, latest, shipment_status, requested, issued = row
        if latest != payload.shipment_id:
            raise HTTPException(409, "Vận đơn đã thay đổi. Hãy tải lại đơn trước khi hủy.")
        if payment in ("CHO_HOAN_TIEN", "DA_HOAN_TIEN", "COD_DA_THU"):
            raise HTTPException(409, "Giao dịch cần đối soát trước khi hủy.")
        returned = status == "YEU_CAU_HOAN_TRA" and shipment_status == "DA_HOAN_VE"
        if requested and not returned:
            raise HTTPException(409, "Đơn đã hủy hoặc đang chờ GHN xác nhận. Hãy tải lại chi tiết đơn.")
        if returned or (not latest and status in ("CHO_XAC_NHAN", "DA_XAC_NHAN", "DANG_CHUAN_BI")):
            if issued and not latest:
                raise HTTPException(409, "Đã xuất kho nhưng chưa xác định được vận đơn. Hãy kiểm tra GHN trước khi hủy.")
            if requested:
                cursor.execute("EXEC dbo.sp_BoYeuCauHuyDon ?;", order_code)
            cursor.execute("INSERT dbo.YEU_CAU_HUY_DON (MADH, MANV, LY_DO) VALUES (?, ?, ?);",
                           order_code, username, payload.reason)
            cursor.execute("EXEC dbo.sp_ChotHuyDonOnline ?;", order_code)
            return {"updated": True, "status": "DA_HUY"}
        if (not latest or shipment_status != "CHO_LAY_HANG"
                or status not in ("DANG_CHUAN_BI", "DANG_GIAO")):
            raise HTTPException(409, "Không thể hủy đơn ở trạng thái hiện tại.")
    # Only contact GHN after releasing the inventory and order locks.
    result = ghn_orders.sync(db, ghn.require_config(), order_code=order_code, shipment_id=latest,
                             action="cancel", cancellation=(username, payload.reason))
    with ghn_orders.transaction(db) as cursor:
        # A callback or the worker may have committed while the POST was in flight.
        cursor.execute("""
            SELECT D.TRANGTHAI, V.TRANGTHAI, G.TRANGTHAI_GHN
            FROM dbo.DON_HANG_ONLINE D JOIN dbo.VAN_DON V ON V.MADH = D.MADH
            JOIN dbo.GHN_VAN_DON G ON G.MAVD = V.MAVD
            WHERE D.MADH = ? AND V.MAVD = ?;
        """, order_code, latest)
        status, shipment_status, carrier_status = cursor.fetchone()
    result["status"] = status
    result["ghn_status"] = carrier_status
    result["pending_sync"] = (status in ("DANG_CHUAN_BI", "DANG_GIAO") and shipment_status == "CHO_LAY_HANG"
                              and ghn.can_cancel(carrier_status))
    if status == "DA_HUY":
        result["accepted"] = True
    return result


def _confirm_holds(cursor, order_code: str) -> None:
    cursor.execute("""
        SELECT COUNT_BIG(*), COUNT_BIG(G.MASP)
        FROM dbo.CHI_TIET_DON_HANG_ONLINE C
        JOIN dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK) ON D.MADH = C.MADH
        LEFT JOIN dbo.GIU_HANG_DON_HANG G WITH (UPDLOCK, HOLDLOCK)
          ON G.MADH = C.MADH AND G.MASP = C.MASP
         AND G.TRANGTHAI = 'DANG_GIU' AND (D.HAN_GIU IS NULL OR D.HAN_GIU > DATEADD(HOUR, 7, SYSUTCDATETIME()))
        WHERE C.MADH = ?;
    """, order_code)
    expected, covered = cursor.fetchone()
    if not expected or expected != covered:
        raise HTTPException(status_code=409, detail="Giữ hàng thiếu hoặc hết hạn. Cần kiểm tra và xử lý hủy đơn.")
    cursor.execute("""
        UPDATE dbo.DON_HANG_ONLINE SET HAN_GIU = NULL, NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
        WHERE MADH = ?;
    """, order_code)


def _dispatch_order(cursor, order_code: str) -> None:
    cursor.execute("""
        SELECT
            CT.MASP,
            CT.SOLUONG,
            CASE
                WHEN GH.MASP IS NOT NULL
                 AND GH.TRANGTHAI = 'DANG_GIU'
                 AND (D.HAN_GIU IS NULL OR D.HAN_GIU > DATEADD(HOUR, 7, SYSUTCDATETIME()))
                 AND SP.MASP IS NOT NULL
                THEN 1 ELSE 0
            END AS GIU_HANG_HOP_LE,
            SP.SLTON - COALESCE(H.GIU, 0) + CT.SOLUONG
        FROM dbo.CHI_TIET_DON_HANG_ONLINE CT WITH (UPDLOCK, HOLDLOCK)
        JOIN dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK) ON D.MADH = CT.MADH
        LEFT JOIN dbo.GIU_HANG_DON_HANG GH WITH (UPDLOCK, HOLDLOCK)
            ON GH.MADH = CT.MADH
           AND GH.MASP = CT.MASP
        LEFT JOIN dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)
            ON SP.MASP = CT.MASP
        LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = CT.MASP
        WHERE CT.MADH = ?
        ORDER BY CT.MASP;
    """, order_code)
    order_lines = cursor.fetchall()
    if not order_lines or any(int(line[2] or 0) != 1 for line in order_lines):
        raise HTTPException(
            status_code=409,
            detail="Một hoặc nhiều dòng giữ hàng bị thiếu, đã giải phóng hoặc đã hết hạn. Không thể xuất kho.",
        )

    insufficient = next(
        (
            line for line in order_lines
            if line[3] is None or int(line[3]) < int(line[1])
        ),
        None,
    )
    if insufficient is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Tồn kho sản phẩm {insufficient[0]} không đủ để xuất.",
        )

    cursor.execute("""
        UPDATE SP SET SLTON = SP.SLTON - CT.SOLUONG
        FROM dbo.SAN_PHAM SP
        JOIN dbo.CHI_TIET_DON_HANG_ONLINE CT ON CT.MASP = SP.MASP
        WHERE CT.MADH = ? AND SP.SLTON >= CT.SOLUONG;
    """, order_code)
    if cursor.rowcount != len(order_lines):
        raise HTTPException(status_code=409, detail="Tồn kho vừa thay đổi. Không thể xuất hàng.")

    cursor.execute("""
        UPDATE G SET TRANGTHAI = 'DA_XUAT', NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME()),
                     GIAVON_XUAT = SP.GIANHAP
        FROM dbo.GIU_HANG_DON_HANG G
        JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
        JOIN dbo.SAN_PHAM SP ON SP.MASP = G.MASP
        WHERE G.MADH = ? AND G.TRANGTHAI = 'DANG_GIU'
          AND (D.HAN_GIU IS NULL OR D.HAN_GIU > DATEADD(HOUR, 7, SYSUTCDATETIME()));
    """, order_code)
    if cursor.rowcount != len(order_lines):
        raise HTTPException(status_code=409, detail="Giữ hàng đã thay đổi. Đã hoàn tác xuất kho.")


def _require_dispatch(shipping, confirmed):
    if not shipping or not shipping["ready"]:
        raise HTTPException(409, "Cần chuẩn bị GHN đúng cửa hàng và môi trường trước khi xuất kho.")
    if shipping["environment"] == "production" and not confirmed:
        raise HTTPException(409, "Cần xác nhận gửi yêu cầu lấy hàng thật cho GHN.")


def _issue_after_commit(db, result, previous_id):
    """The inventory transition is final. Retry only shipment issuance with the same client code."""
    try:
        result["shipment"] = ghn_orders.create_shipment(db, result["order_code"], previous_id)
    except HTTPException as exc:
        result["shipment_error"] = exc.detail
    except Exception as exc:
        logger.error("Không thể lưu kết quả cấp vận đơn GHN (%s)", type(exc).__name__)
        result["shipment_error"] = "Chưa xác nhận được mã vận đơn trong hệ thống. Hãy tải lại đơn để kiểm tra."
    return result


@router.patch("/{order_code}/status")
def update_online_order_status(
    order_code: str,
    payload: OrderStatusWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    username, _, _ = _require_online_orders(context)
    db = context.db.get_connection()
    cursor = db.cursor()
    try:
        if not reservations.lock_stock(cursor):
            raise HTTPException(status_code=409, detail="Kho đang có giao dịch khác. Vui lòng thử lại.")
        cursor.execute("""
            SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN
            FROM dbo.DON_HANG_ONLINE WITH (UPDLOCK, HOLDLOCK)
            WHERE MADH = ?;
        """, order_code)
        order = cursor.fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
        current_status, payment_status = str(order[0]), str(order[1])
        if payload.status not in TRANSITIONS.get(current_status, set()):
            raise HTTPException(status_code=409, detail=f"Không thể chuyển đơn từ {current_status} sang {payload.status}.")
        issue = False
        shipping = ghn_orders.selection(cursor, order_code) if (
            current_status == "DANG_CHUAN_BI" or payload.status == "DANG_CHUAN_BI"
        ) else None
        if shipping and shipping["dispatched"]:
            raise HTTPException(409, "Đơn đã xuất kho. Hãy kiểm tra trạng thái GHN trong chi tiết đơn.")
        if payload.status == "DA_XAC_NHAN":
            if payment_status not in {"COD_CHO_THU", "THANH_CONG"}:
                raise HTTPException(status_code=409, detail="Đơn đang chờ thanh toán VNPay hoặc giao dịch không hợp lệ.")
            _confirm_holds(cursor, order_code)
        elif payload.status == "DANG_GIAO" or (payload.status == "DANG_CHUAN_BI" and shipping):
            if payment_status not in {"THANH_CONG", "COD_CHO_THU"}:
                raise HTTPException(
                    status_code=409,
                    detail="Thanh toán chưa hợp lệ hoặc chưa được xác nhận. Không thể xuất kho.",
                )

            if shipping:
                _require_dispatch(shipping, payload.confirm_ghn)
                issue = True
            else:
                internal_shipping.hand_over(cursor, order_code)
            _dispatch_order(cursor, order_code)
        _record_order_change(cursor, order_code, username, current_status, payload.status, payload.note)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Không thể cập nhật trạng thái đơn online %s", order_code)
        raise HTTPException(status_code=400, detail="Không thể cập nhật trạng thái đơn hàng.") from exc
    finally:
        cursor.close()
    result = {"updated": True, "order_code": order_code, "previous_status": current_status, "status": payload.status}
    if issue:
        return _issue_after_commit(db, result, 0)
    return result


@router.post("/{order_code}/ghn/prepare")
def prepare_legacy_ghn(order_code: str, context: AuthenticatedContext = Depends(get_authenticated_context),
                       connection=Depends(get_online_db)):
    _require_online_orders(context)
    if not _can_manage_all(context):
        raise HTTPException(403, "Chỉ quản lý hoặc Admin được chuyển đơn cũ sang GHN.")
    return ghn_orders.prepare_legacy(connection, order_code)


def _record_shipment_change(cursor, order_code, shipment_id, status, description, location):
    cursor.execute("""
        UPDATE dbo.VAN_DON
        SET TRANGTHAI = ?,
            NGAY_GIAO_THANH_CONG = CASE
                WHEN ? = 'GIAO_THANH_CONG' THEN DATEADD(HOUR, 7, SYSUTCDATETIME())
                ELSE NGAY_GIAO_THANH_CONG
            END
        WHERE MAVD = ? AND MADH = ?;
    """, status, status, shipment_id, order_code)
    if cursor.rowcount != 1:
        raise HTTPException(status_code=409, detail="Vận đơn vừa được cập nhật bởi giao dịch khác.")

    cursor.execute("""
        INSERT INTO dbo.LICH_SU_VAN_DON
            (MAVD, TRANGTHAI, MO_TA, DIEM_CAP_NHAT)
        VALUES (?, ?, ?, ?);
    """, shipment_id, status, description, location)


@router.patch("/{order_code}/shipments/{shipment_id}/status")
def update_online_shipment_status(
    order_code: str,
    shipment_id: int,
    payload: ShipmentStatusWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    username, _, _ = _require_online_orders(context)
    db = context.db.get_connection()
    cursor = db.cursor()
    try:
        ghn_orders.require_legacy_shipment(cursor, order_code)
        cursor.execute("""
            SELECT V.TRANGTHAI, D.TRANGTHAI
            FROM dbo.VAN_DON V WITH (UPDLOCK, HOLDLOCK)
            INNER JOIN dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
                ON D.MADH = V.MADH
            WHERE V.MAVD = ? AND V.MADH = ?;
        """, shipment_id, order_code)
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy vận đơn.")
        current_status, order_status = str(row[0]), str(row[1])
        if order_status in {"DA_HUY", "YEU_CAU_HOAN_TRA"}:
            raise HTTPException(status_code=409, detail="Không thể cập nhật vận đơn của đơn đã hủy hoặc yêu cầu hoàn trả.")
        if payload.status not in SHIPMENT_TRANSITIONS.get(current_status, set()):
            raise HTTPException(
                status_code=409,
                detail=f"Không thể chuyển vận đơn từ {current_status} sang {payload.status}.",
            )
        _record_shipment_change(cursor, order_code, shipment_id, payload.status, payload.description, payload.location)
        if payload.status == "GIAO_THANH_CONG":
            if order_status == "DANG_GIAO":
                _record_order_change(cursor, order_code, username, order_status, "DA_GIAO",
                                     f"Vận đơn {shipment_id} của {order_code} đã được đơn vị vận chuyển xác nhận giao thành công.")
                order_status = "DA_GIAO"
            elif order_status not in {"DA_GIAO", "DA_HOAN_TAT"}:
                raise HTTPException(409, "Trạng thái đơn hàng không còn phù hợp để xác nhận giao thành công.")
        elif payload.status == "DA_HOAN_VE":
            if order_status != "DANG_GIAO":
                raise HTTPException(409, "Đơn hàng không còn đang giao.")
            _record_order_change(cursor, order_code, username, order_status, "YEU_CAU_HOAN_TRA",
                                 f"Vận đơn {shipment_id} đã hoàn về. Chờ kiểm nhận hàng.")
            order_status = "YEU_CAU_HOAN_TRA"

        db.commit()
        return {
            "updated": True, "order_code": order_code, "shipment_id": shipment_id,
            "previous_status": current_status, "status": payload.status, "order_status": order_status,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Không thể cập nhật trạng thái vận đơn %s của đơn %s", shipment_id, order_code)
        raise HTTPException(status_code=400, detail="Không thể cập nhật trạng thái vận đơn.") from exc
    finally:
        cursor.close()


@router.post("/{order_code}/cod-collected")
def mark_cod_collected(
    order_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    username, role, is_admin = _require_online_orders(context)
    if not (is_admin or role.casefold() == "quản lý"):
        raise HTTPException(status_code=403, detail="Chỉ Quản lý hoặc Admin được xác nhận đã thu COD.")
    db = context.db.get_connection()
    cursor = db.cursor()
    try:
        cursor.execute("""
            SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN
            FROM dbo.DON_HANG_ONLINE WITH (UPDLOCK, HOLDLOCK)
            WHERE MADH = ?;
        """, order_code)
        order = cursor.fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
        if str(order[0]) not in {"DA_GIAO", "DA_HOAN_TAT"} or str(order[1]) != "COD_CHO_THU":
            raise HTTPException(status_code=409, detail="Chỉ xác nhận COD khi đơn đã giao và còn trạng thái chờ thu.")
        cursor.execute("""
            SELECT P.MATT, P.SOTIEN, T.TONG_THANH_TOAN
            FROM dbo.vw_GiaoDichShop P WITH (UPDLOCK, HOLDLOCK)
            JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = P.MADH
            WHERE P.MADH = ? AND P.PHUONG_THUC = 'COD' AND P.TRANGTHAI IN ('CHO_THANH_TOAN', 'THANH_CONG');
        """, order_code)
        payments = cursor.fetchall()
        if len(payments) != 1 or payments[0][1] != payments[0][2]:
            raise HTTPException(409, "Cần đúng một giao dịch COD chờ thu khớp tổng tiền đơn hàng. Vui lòng đối soát lại.")
        cursor.execute("""
            UPDATE dbo.vw_GiaoDichShop
            SET TRANGTHAI = 'THANH_CONG', NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
            WHERE MATT = ? AND TRANGTHAI = 'CHO_THANH_TOAN';
        """, payments[0][0])
        if cursor.rowcount != 1:
            raise HTTPException(409, "Giao dịch COD đã thay đổi. Hãy tải lại đơn.")
        cursor.execute("""
            UPDATE dbo.DON_HANG_ONLINE
            SET TRANGTHAI_THANH_TOAN = 'COD_DA_THU', MANV_XULY = ?,
                NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
            WHERE MADH = ? AND TRANGTHAI_THANH_TOAN = 'COD_CHO_THU';
        """, username, order_code)
        if cursor.rowcount != 1:
            raise HTTPException(409, "Trạng thái thu COD đã thay đổi. Hãy tải lại đơn.")
        db.commit()
        return {"updated": True, "order_code": order_code, "payment_status": "COD_DA_THU"}
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Không thể xác nhận COD cho %s", order_code)
        raise HTTPException(status_code=400, detail="Không thể xác nhận đã thu COD.") from exc
    finally:
        cursor.close()

class ReconciliationWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["restock", "confirm_refund"]
    reference: str = Field(min_length=3, max_length=150)


def _record_order_change(cursor, code, username, previous, status, note):
    cursor.execute("""
        UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI = ?, MANV_XULY = ?, NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
        WHERE MADH = ? AND TRANGTHAI = ?;
    """, status, username, code, previous)
    if cursor.rowcount != 1:
        raise HTTPException(status_code=409, detail="Trạng thái đơn đã thay đổi.")
    cursor.execute("""
        INSERT INTO dbo.LICH_SU_DON_HANG
            (MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU)
        VALUES (?, ?, ?, 'NHAN_VIEN', ?, ?);
    """, code, previous, status, username, note)


@router.post("/{order_code}/reconcile")
def reconcile_order(order_code: str, payload: ReconciliationWrite,
                    context: AuthenticatedContext = Depends(get_authenticated_context)):
    """Record a physical inspection or a refund already verified outside BookHub."""
    username, _, _ = _require_online_orders(context)
    if not _can_manage_all(context):
        raise HTTPException(status_code=403, detail="Chỉ quản lý hoặc Admin được đối soát đơn.")
    db = context.db.get_connection()
    cursor = db.cursor()
    try:
        if not reservations.lock_stock(cursor):
            raise HTTPException(status_code=409, detail="Kho đang bận. Vui lòng thử lại.")
        cursor.execute("""
            SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN, NGAY_NHAP_LAI FROM dbo.DON_HANG_ONLINE
            WITH (UPDLOCK, HOLDLOCK) WHERE MADH = ?;
        """, order_code)
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
        previous, payment, restocked_at = row
        if payload.action == "confirm_refund":
            if previous != "DA_HUY" or payment != "CHO_HOAN_TIEN":
                raise HTTPException(status_code=409, detail="Đơn không chờ hoàn tiền.")
            cursor.execute("""
                UPDATE dbo.vw_GiaoDichShop
                SET TRANGTHAI = 'DA_HOAN_TIEN', NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
                WHERE MADH = ? AND TRANGTHAI = 'CHO_HOAN_TIEN' AND PHUONG_THUC = 'VNPAY';
            """, order_code)
            if cursor.rowcount != 1:
                raise HTTPException(status_code=409, detail="Cần đối soát riêng các giao dịch của đơn.")
            cursor.execute("""
                UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI_THANH_TOAN = 'DA_HOAN_TIEN'
                WHERE MADH = ?;
            """, order_code)
            status, note = previous, "Đã kiểm tra chứng từ hoàn tiền"
        else:
            if previous != "DA_HUY" or restocked_at is not None:
                raise HTTPException(409, "Chỉ nhập lại hàng đã kiểm đủ của đơn đã hủy, mỗi đơn một lần.")
            cursor.execute("EXEC dbo.sp_NhapLaiDonOnline ?;", order_code)
            status, note = previous, "Đã kiểm đủ và nhập lại toàn bộ hàng"
        _record_order_change(cursor, order_code, username, previous, status, f"{note}. Mã đối soát {payload.reference}")
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Không thể đối soát đơn %s", order_code)
        raise HTTPException(status_code=409, detail="Không thể đối soát. Đã hoàn tác giao dịch.") from exc
    finally:
        cursor.close()
    return {"updated": True, "order_code": order_code, "status": status}


@router.post("/{order_code}/ghn/preview")
def preview_ghn_shipment(order_code: str, previous_shipment_id: int = Query(ge=0),
                         context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return ghn_orders.preview_shipment(context.db.get_connection(), order_code, previous_shipment_id)


@router.post("/{order_code}/ghn", status_code=201)
def create_ghn_shipment(order_code: str, previous_shipment_id: int = Query(ge=0),
                        context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return ghn_orders.create_shipment(context.db.get_connection(), order_code, previous_shipment_id)


@router.post("/{order_code}/ghn/recover")
def recover_ghn_shipment(order_code: str, context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return ghn_orders.recover_shipment(context.db.get_connection(), order_code)


@router.patch("/{order_code}/ghn/{shipment_id}/staging-status")
def change_staging_status(order_code: str, shipment_id: int, payload: ManualShipmentWrite,
                          context: AuthenticatedContext = Depends(get_authenticated_context)):
    username, _, _ = _require_online_orders(context)
    if not _can_manage_all(context):
        raise HTTPException(403, "Chỉ Admin và Quản lý được chuyển trạng thái thủ công.")
    config = ghn.require_config()
    if config.environment != "staging":
        raise HTTPException(403, "Chỉ được chuyển trạng thái thủ công trên staging.")

    with ghn_orders.transaction(context.db.get_connection()) as cursor:
        shipment = ghn_orders.current_shipment(cursor, config, order_code, shipment_id, for_update=True)
        payment, cancellation = ghn_orders.payment_and_cancellation(cursor, order_code)
        steps = _manual_steps(shipment.status, shipment.carrier_status, shipment.order_status,
                              payment, bool(cancellation))
        if payload.previous_status != shipment.status or payload.status not in steps:
            raise HTTPException(409, "Không thể chuyển sang bước này. Hãy kiểm tra lại trạng thái vận đơn.")

        note = "Chuyển thủ công · " + MANUAL_LABELS[payload.status]
        _record_shipment_change(cursor, order_code, shipment_id, payload.status, None, ghn_orders.MANUAL_LOCATION)
        target = {"GIAO_THANH_CONG": "DA_GIAO", "DA_HOAN_VE": "YEU_CAU_HOAN_TRA"}.get(payload.status, "DANG_GIAO")
        # Keep the actor in staff history even when only the shipment advances.
        _record_order_change(cursor, order_code, username, shipment.order_status, target, note)
    return {"updated": True, "status": payload.status, "order_status": target}


@router.post("/{order_code}/ghn/{shipment_id}/label")
def print_ghn_label(order_code: str, shipment_id: int, response: Response,
                    context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    response.headers["Cache-Control"] = "no-store"
    return {"url": ghn_orders.print_label(context.db.get_connection(), order_code, shipment_id)}


@router.post("/{order_code}/ghn/{shipment_id}/{action}")
def manage_ghn_shipment(order_code: str, shipment_id: int, action: Literal["sync", "return"],
                        context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    if action != "sync" and not _can_manage_all(context):
        raise HTTPException(403, "Chỉ quản lý hoặc Admin được gửi yêu cầu thay đổi vận đơn GHN.")
    return ghn_orders.sync(context.db.get_connection(), ghn.require_config(), order_code=order_code,
                           shipment_id=shipment_id, action=action)
