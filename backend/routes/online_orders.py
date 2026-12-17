"""API quản lý đơn hàng trực tuyến dành cho nhân viên."""

from __future__ import annotations

import logging
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page
from backend.routes.storefront import get_online_db
from backend import reservations, ghn, ghn_orders

logger = logging.getLogger("bookstore.web.online_orders")
router = APIRouter(prefix="/api/v1/online-orders", tags=["online-orders"])

ORDER_STATUSES = {
    "CHO_XAC_NHAN", "DA_XAC_NHAN", "DANG_CHUAN_BI",
    "DANG_GIAO", "DA_GIAO", "DA_HUY", "YEU_CAU_HOAN_TRA", "DA_HOAN_TAT",
}
TRANSITIONS = {
    "CHO_XAC_NHAN": {"DA_XAC_NHAN", "DA_HUY"},
    "DA_XAC_NHAN": {"DANG_CHUAN_BI", "DA_HUY"},
    "DANG_CHUAN_BI": {"DANG_GIAO", "DA_HUY"},
    "DANG_GIAO": set(),
    "DA_GIAO": set(),
    "YEU_CAU_HOAN_TRA": set(),
    "DA_HOAN_TAT": set(),
    "DA_HUY": set(),
}


class OrderStatusWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal[
        "DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO", "DA_HUY",
    ]
    note: str | None = Field(default=None, max_length=500)
    confirm_ghn: bool = Field(default=False, strict=True)


class ShipmentStatusWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal[
        "DA_LAY_HANG", "DANG_LUU_KHO", "DANG_GIAO",
        "GIAO_THANH_CONG", "GIAO_THAT_BAI", "DA_HOAN_VE",
    ]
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
    "GIAO_THAT_BAI": {"DANG_GIAO", "DA_HOAN_VE"},
    "GIAO_THANH_CONG": set(),
    "DA_HOAN_VE": set(),
}


class SimulationWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    previous_status: str = Field(min_length=1, max_length=30)
    status: str = Field(min_length=1, max_length=30)


SIMULATION_LABELS = {
    "DA_LAY_HANG": "Đã lấy hàng", "DANG_LUU_KHO": "Đang lưu kho", "DANG_GIAO": "Đang giao",
    "GIAO_THANH_CONG": "Giao thành công", "GIAO_THAT_BAI": "Giao thất bại", "DA_HOAN_VE": "Đã hoàn về",
}


def _simulation_steps(status, carrier_status, simulated):
    if simulated:
        return [step for step in SIMULATION_LABELS if step in SHIPMENT_TRANSITIONS.get(status, ())]
    if status == "CHO_LAY_HANG" and carrier_status in ("ready_to_pick", "picking", "money_collect_picking"):
        return ["DA_LAY_HANG"]
    return []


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
        "created_at": row[1],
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
    }


@router.get("")
def list_online_orders(
    status: str | None = Query(default=None, max_length=30),
    keyword: str = Query(default="", max_length=150),
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100000),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_online_orders(context)
    if status and status not in ORDER_STATUSES:
        raise HTTPException(status_code=422, detail="Trạng thái đơn hàng không hợp lệ.")
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="Ngày bắt đầu không được lớn hơn ngày kết thúc.")
    cursor = context.db.get_connection().cursor()
    try:
        cursor.execute("""
            SELECT
                D.MADH, D.NGAYDAT, D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN,
                T.TONG_THANH_TOAN, D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN,
                P.PHUONG_THUC, COUNT(CT.MASP), COALESCE(SUM(CT.SOLUONG), 0),
                V.DON_VI_VAN_CHUYEN, V.MA_VAN_DON, V.TRANGTHAI
            FROM dbo.DON_HANG_ONLINE D
            LEFT JOIN dbo.CHI_TIET_DON_HANG_ONLINE CT ON CT.MADH = D.MADH
            LEFT JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
            OUTER APPLY (
                SELECT TOP (1) GD.PHUONG_THUC
                FROM dbo.GIAO_DICH_THANH_TOAN GD
                WHERE GD.MADH = D.MADH
                ORDER BY GD.MATT DESC
            ) P
            OUTER APPLY (
                SELECT TOP (1) VD.DON_VI_VAN_CHUYEN, VD.MA_VAN_DON, VD.TRANGTHAI
                FROM dbo.VAN_DON VD
                WHERE VD.MADH = D.MADH
                ORDER BY VD.MAVD DESC
            ) V
            WHERE (? IS NULL OR D.TRANGTHAI = ?)
              AND (? = N'' OR D.MADH LIKE N'%' + ? + N'%'
                   OR D.TEN_NGUOI_NHAN LIKE N'%' + ? + N'%'
                   OR D.SDT_NGUOI_NHAN LIKE N'%' + ? + N'%')
              AND (? IS NULL OR D.NGAYDAT >= ?)
              AND (? IS NULL OR D.NGAYDAT < DATEADD(day, 1, ?))
            GROUP BY D.MADH, D.NGAYDAT, D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN,
                     T.TONG_THANH_TOAN, D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN, P.PHUONG_THUC,
                     V.DON_VI_VAN_CHUYEN, V.MA_VAN_DON, V.TRANGTHAI
            ORDER BY D.NGAYDAT DESC, D.MADH DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """, status, status, keyword.strip(), keyword.strip(), keyword.strip(), keyword.strip(),
            start_date, start_date, end_date, end_date, offset, limit)
        rows = [_order_summary(row) for row in cursor.fetchall()]
        cursor.execute("""
            SELECT COUNT_BIG(*)
            FROM dbo.DON_HANG_ONLINE D
            WHERE (? IS NULL OR D.TRANGTHAI = ?)
              AND (? = N'' OR D.MADH LIKE N'%' + ? + N'%'
                   OR D.TEN_NGUOI_NHAN LIKE N'%' + ? + N'%'
                   OR D.SDT_NGUOI_NHAN LIKE N'%' + ? + N'%')
              AND (? IS NULL OR D.NGAYDAT >= ?)
              AND (? IS NULL OR D.NGAYDAT < DATEADD(day, 1, ?));
        """, status, status, keyword.strip(), keyword.strip(), keyword.strip(), keyword.strip(),
            start_date, start_date, end_date, end_date)
        total_rows = int(cursor.fetchone()[0])
        return {
            "items": rows, "total": total_rows, "limit": limit, "offset": offset,
            "permissions": {
                "can_manage": _can_manage_all(context),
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


@router.get("/{order_code}")
def get_online_order(
    order_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_online_orders(context)
    cursor = context.db.get_connection().cursor()
    try:
        cursor.execute("""
            SELECT D.MADH, D.MAKH, D.NGAYDAT, D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN,
                   D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN, D.EMAIL_NGUOI_NHAN,
                   DG.PROVINCE_ID, DG.WARD_ID, DG.TINH_THANH, DG.PHUONG_XA,
                   D.DIA_CHI_GIAO_HANG, D.GHICHU,
                   T.TIEN_HANG, T.TIEN_GIAM, D.PHI_VAN_CHUYEN,
                   T.TONG_THANH_TOAN, D.MANV_XULY, D.NGAYCAPNHAT
            FROM dbo.DON_HANG_ONLINE D
            JOIN dbo.vw_DiaGioiDonHang DG ON DG.PB_PHUONG_ID = D.PB_PHUONG_ID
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
                SP.MO_TA_NGAN, SP.MO_TA_CHI_TIET, A.URL_ANH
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
            "short_description": x[15], "description": x[16], "image_url": x[17],
        } for x in cursor.fetchall()]
        cursor.execute("""
            SELECT MATT, PHUONG_THUC, MA_GIAO_DICH_NCC,
                   SOTIEN, TRANGTHAI, NGAYTAO, NGAYCAPNHAT
            FROM dbo.GIAO_DICH_THANH_TOAN
            WHERE MADH = ? ORDER BY MATT DESC;
        """, order_code)
        payments = [{
            "id": x[0], "method": x[1], "gateway": None if x[1] in ("COD", "BANK_TRANSFER") else x[1],
            "gateway_transaction": x[2], "amount": x[3], "status": x[4], "created_at": x[5], "updated_at": x[6],
        } for x in cursor.fetchall()]
        cursor.execute("""
            SELECT TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT,
                   NGUOI_CAP_NHAT, GHICHU, NGAYCAPNHAT
            FROM dbo.LICH_SU_DON_HANG
            WHERE MADH = ? ORDER BY NGAYCAPNHAT DESC, MALICH_SU DESC;
        """, order_code)
        history = [{
            "from_status": x[0], "to_status": x[1], "source": x[2],
            "updated_by": x[3], "note": x[4], "updated_at": x[5],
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
                SELECT G.MAVD, G.TRANGTHAI_GHN FROM dbo.GHN_VAN_DON G
                INNER JOIN dbo.VAN_DON V ON G.MAVD = V.MAVD WHERE V.MADH = ?;
            """, order_code)
            ghn_states = {r[0]: r[1] for r in cursor.fetchall()}
        shipments = []
        for shipment_row in shipment_rows:
            shipment_id = int(shipment_row[0])
            cursor.execute("""
                SELECT TRANGTHAI, MO_TA, DIEM_CAP_NHAT, NGAYCAPNHAT
                FROM dbo.LICH_SU_VAN_DON
                WHERE MAVD = ?
                ORDER BY NGAYCAPNHAT DESC, MALICH_VD DESC;
            """, shipment_id)
            tracking_history = [{
                "status": x[0], "description": x[1],
                "location": x[2], "updated_at": x[3],
            } for x in cursor.fetchall()]
            carrier_status = ghn_states.get(shipment_id)
            simulated = bool(carrier_status and any(
                event["location"] == ghn_orders.SIMULATION_LOCATION for event in tracking_history
            ))
            can_simulate = (selection and selection["ready"] and selection["environment"] == "staging"
                            and not shipments and row.TRANGTHAI in ("DANG_CHUAN_BI", "DANG_GIAO")
                            and _can_manage_all(context))
            shipments.append({
                "id": shipment_id, "ghn_status": carrier_status, "simulated": simulated,
                "simulation_steps": _simulation_steps(shipment_row[5], carrier_status, simulated) if can_simulate else [],
                "carrier_name": shipment_row[1],
                "tracking_code": shipment_row[2],
                "tracking_url": shipment_row[3],
                "shipping_fee": shipment_row[4],
                "status": shipment_row[5],
                "created_at": shipment_row[6],
                "delivered_at": shipment_row[7],
                "history": tracking_history,
            })
        return {
            "header": {
                "order_code": row.MADH, "customer_code": row.MAKH, "created_at": row.NGAYDAT,
                "status": row.TRANGTHAI, "payment_status": row.TRANGTHAI_THANH_TOAN,
                "receiver_name": row.TEN_NGUOI_NHAN, "receiver_phone": row.SDT_NGUOI_NHAN,
                "receiver_email": row.EMAIL_NGUOI_NHAN,
                "province_id": row.PROVINCE_ID, "ward_id": row.WARD_ID,
                "province": row.TINH_THANH, "ward": row.PHUONG_XA, "address": row.DIA_CHI_GIAO_HANG,
                "note": row.GHICHU, "subtotal": row.TIEN_HANG, "discount": row.TIEN_GIAM,
                "shipping_fee": row.PHI_VAN_CHUYEN, "total": row.TONG_THANH_TOAN,
                "employee_code": row.MANV_XULY, "updated_at": row.NGAYCAPNHAT,
            },
            "items": items, "payments": payments, "history": history,
            "shipments": shipments, "ghn": selection,
            "permissions": {"can_manage": _can_manage_all(context), "can_prepare": True},
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể tải chi tiết đơn online %s", order_code)
        raise HTTPException(status_code=400, detail="Không thể tải chi tiết đơn hàng.") from exc
    finally:
        cursor.close()


def _cancel_payment(cursor, order_code: str, payment_status: str) -> None:
    if payment_status in {"CHO_HOAN_TIEN", "DA_HOAN_TIEN", "COD_DA_THU"}:
        raise HTTPException(status_code=409, detail="Giao dịch cần đối soát trước khi hủy.")
    paid = payment_status == "THANH_CONG"
    target = "CHO_HOAN_TIEN" if paid else "THAT_BAI"
    cursor.execute("""
        UPDATE dbo.GIAO_DICH_THANH_TOAN
        SET TRANGTHAI = ?, NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MADH = ? AND TRANGTHAI = ?;
    """, target, order_code, "THANH_CONG" if paid else "CHO_THANH_TOAN")
    if paid and cursor.rowcount != 1:
        raise HTTPException(status_code=409, detail="Cần đối soát giao dịch đã thu trước khi hủy.")
    cursor.execute("""
        UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI_THANH_TOAN = ?, NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MADH = ? AND TRANGTHAI_THANH_TOAN = ?;
    """, target, order_code, payment_status)


def _confirm_holds(cursor, order_code: str) -> None:
    cursor.execute("""
        SELECT COUNT_BIG(*), COUNT_BIG(G.MASP)
        FROM dbo.CHI_TIET_DON_HANG_ONLINE C
        JOIN dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK) ON D.MADH = C.MADH
        LEFT JOIN dbo.GIU_HANG_DON_HANG G WITH (UPDLOCK, HOLDLOCK)
          ON G.MADH = C.MADH AND G.MASP = C.MASP
         AND G.TRANGTHAI = 'DANG_GIU' AND (D.HAN_GIU IS NULL OR D.HAN_GIU > SYSUTCDATETIME())
        WHERE C.MADH = ?;
    """, order_code)
    expected, covered = cursor.fetchone()
    if not expected or expected != covered:
        raise HTTPException(status_code=409, detail="Giữ hàng thiếu hoặc hết hạn. Cần kiểm tra và xử lý hủy đơn.")
    cursor.execute("""
        UPDATE dbo.DON_HANG_ONLINE SET HAN_GIU = NULL, NGAYCAPNHAT = SYSUTCDATETIME()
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
                 AND (D.HAN_GIU IS NULL OR D.HAN_GIU > SYSUTCDATETIME())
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
        UPDATE G SET TRANGTHAI = 'DA_XUAT', NGAYCAPNHAT = SYSUTCDATETIME(),
                     GIAVON_XUAT = SP.GIANHAP
        FROM dbo.GIU_HANG_DON_HANG G
        JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
        JOIN dbo.SAN_PHAM SP ON SP.MASP = G.MASP
        WHERE G.MADH = ? AND G.TRANGTHAI = 'DANG_GIU'
          AND (D.HAN_GIU IS NULL OR D.HAN_GIU > SYSUTCDATETIME());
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
    username, role, is_admin = _require_online_orders(context)
    manager = is_admin or role.casefold() == "quản lý"
    if payload.status == "DA_HUY" and not manager:
        raise HTTPException(status_code=403, detail="Chỉ Quản lý hoặc Admin được hủy đơn online.")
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
            raise HTTPException(409, "Đơn đã xuất kho. Hãy kiểm tra hoặc hủy vận đơn GHN trước khi kiểm nhận hàng.")
        if payload.status == "DA_HUY":
            _cancel_payment(cursor, order_code, payment_status)
            cursor.execute("""
                UPDATE dbo.GIU_HANG_DON_HANG
                SET TRANGTHAI = 'DA_GIAI_PHONG', NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = ? AND TRANGTHAI = 'DANG_GIU';
            """, order_code)
        elif payload.status == "DA_XAC_NHAN":
            if payment_status not in {"COD_CHO_THU", "THANH_CONG"}:
                raise HTTPException(status_code=409, detail="Đơn đang chờ thanh toán VNPay hoặc giao dịch không hợp lệ.")
            _confirm_holds(cursor, order_code)
        elif payload.status == "DANG_GIAO" or (payload.status == "DANG_CHUAN_BI" and shipping):
            if payment_status not in {"THANH_CONG", "COD_CHO_THU"}:
                raise HTTPException(
                    status_code=409,
                    detail="Thanh toán chưa hợp lệ hoặc chưa được xác nhận. Không thể xuất kho.",
                )

            _require_dispatch(shipping, payload.confirm_ghn)
            _dispatch_order(cursor, order_code)
            issue = True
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
                WHEN ? = 'GIAO_THANH_CONG' THEN SYSUTCDATETIME()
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
            UPDATE dbo.DON_HANG_ONLINE
            SET TRANGTHAI_THANH_TOAN = 'COD_DA_THU', MANV_XULY = ?,
                NGAYCAPNHAT = SYSUTCDATETIME()
            WHERE MADH = ? AND TRANGTHAI_THANH_TOAN = 'COD_CHO_THU';
        """, username, order_code)
        cursor.execute("""
            UPDATE dbo.GIAO_DICH_THANH_TOAN
            SET TRANGTHAI = 'THANH_CONG', NGAYCAPNHAT = SYSUTCDATETIME()
            WHERE MADH = ? AND PHUONG_THUC = 'COD' AND TRANGTHAI = 'CHO_THANH_TOAN';
        """, order_code)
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
    action: Literal["restock", "redeliver", "confirm_refund"]
    reference: str = Field(min_length=3, max_length=150)
    confirm_ghn: bool = Field(default=False, strict=True)


def _record_order_change(cursor, code, username, previous, status, note):
    cursor.execute("""
        UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI = ?, MANV_XULY = ?, NGAYCAPNHAT = SYSUTCDATETIME()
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
    previous_id = None
    db = context.db.get_connection()
    cursor = db.cursor()
    try:
        if not reservations.lock_stock(cursor):
            raise HTTPException(status_code=409, detail="Kho đang bận. Vui lòng thử lại.")
        cursor.execute("""
            SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN FROM dbo.DON_HANG_ONLINE
            WITH (UPDLOCK, HOLDLOCK) WHERE MADH = ?;
        """, order_code)
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
        previous, payment = row
        if payload.action == "confirm_refund":
            if previous != "DA_HUY" or payment != "CHO_HOAN_TIEN":
                raise HTTPException(status_code=409, detail="Đơn không chờ hoàn tiền.")
            cursor.execute("""
                UPDATE dbo.GIAO_DICH_THANH_TOAN
                SET TRANGTHAI = 'DA_HOAN_TIEN', NGAYCAPNHAT = SYSUTCDATETIME()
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
            if previous != "YEU_CAU_HOAN_TRA" or payment not in {"THANH_CONG", "COD_CHO_THU"}:
                raise HTTPException(status_code=409, detail="Đơn không chờ kiểm nhận hàng hoàn.")
            cursor.execute("""
                SELECT TOP (1) TRANGTHAI, MAVD FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
                WHERE MADH = ? ORDER BY MAVD DESC;
            """, order_code)
            shipment = cursor.fetchone()
            if not shipment or shipment[0] != "DA_HOAN_VE":
                raise HTTPException(status_code=409, detail="Vận đơn chưa hoàn về.")
            if payload.action == "restock":
                cursor.execute("EXEC dbo.sp_NhapLaiDonOnline ?;", order_code)
                _cancel_payment(cursor, order_code, payment)
                status, note = "DA_HUY", "Đã kiểm đủ và nhập lại toàn bộ hàng hoàn"
            else:
                shipping = ghn_orders.selection(cursor, order_code)
                if shipping:
                    _require_dispatch(shipping, payload.confirm_ghn)
                    previous_id = shipment[1]
                status, note = "DANG_GIAO", "Đã kiểm nhận để giao lại, không trừ kho lần nữa"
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
    result = {"updated": True, "order_code": order_code, "status": status}
    if previous_id is not None:
        return _issue_after_commit(db, result, previous_id)
    return result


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


@router.post("/{order_code}/ghn/{shipment_id}/label")
def print_ghn_label(order_code: str, shipment_id: int, response: Response,
                    context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    response.headers["Cache-Control"] = "no-store"
    return {"url": ghn_orders.print_label(context.db.get_connection(), order_code, shipment_id)}


@router.post("/{order_code}/ghn/{shipment_id}/simulate")
def simulate_ghn(order_code: str, shipment_id: int, payload: SimulationWrite,
                 context: AuthenticatedContext = Depends(get_authenticated_context)):
    username, _, _ = _require_online_orders(context)
    if not _can_manage_all(context):
        raise HTTPException(403, "Chỉ quản lý hoặc Admin được mô phỏng vận đơn.")
    config = ghn.require_config()
    if config.environment != "staging":
        raise HTTPException(403, "Chỉ mô phỏng vận đơn trên staging.")
    with ghn_orders.transaction(context.db.get_connection()) as cursor:
        shipment = ghn_orders.current_shipment(cursor, config, order_code, shipment_id)
        if (shipment.order_status not in ("DANG_CHUAN_BI", "DANG_GIAO") or shipment.status != payload.previous_status
                or payload.status not in _simulation_steps(shipment.status, shipment.carrier_status, shipment.simulated)):
            raise HTTPException(409, "Bước mô phỏng không hợp lệ. Hãy tải lại vận đơn.")
        note = "Mô phỏng GHN · " + SIMULATION_LABELS[payload.status]
        _record_shipment_change(cursor, order_code, shipment_id, payload.status, note, ghn_orders.SIMULATION_LOCATION)
        target = {"GIAO_THANH_CONG": "DA_GIAO", "DA_HOAN_VE": "YEU_CAU_HOAN_TRA"}.get(payload.status)
        if shipment.order_status == "DANG_CHUAN_BI":
            target = "DANG_GIAO"
        if target:
            _record_order_change(cursor, order_code, username, shipment.order_status, target, note)
    return {"updated": True, "simulated": True, "status": payload.status}


@router.post("/{order_code}/ghn/{shipment_id}/{action}")
def manage_ghn_shipment(order_code: str, shipment_id: int, action: Literal["sync", "cancel"],
                        context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    if action == "cancel" and not _can_manage_all(context):
        raise HTTPException(403, "Chỉ quản lý hoặc Admin được hủy vận đơn GHN.")
    return ghn_orders.sync(context.db.get_connection(), ghn.require_config(), order_code=order_code,
                           shipment_id=shipment_id, cancel=action == "cancel")
