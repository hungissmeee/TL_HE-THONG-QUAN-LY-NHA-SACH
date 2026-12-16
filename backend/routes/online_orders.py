"""API quản lý đơn hàng trực tuyến dành cho nhân viên."""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page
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


class ShipmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    carrier_name: str = Field(min_length=2, max_length=100)
    tracking_code: str | None = Field(default=None, max_length=100)
    tracking_url: str | None = Field(default=None, max_length=1000)
    shipping_fee: Decimal = Field(default=Decimal("0"), ge=0, max_digits=15, decimal_places=2)
    note: str | None = Field(default=None, max_length=500)

    @field_validator("carrier_name")
    @classmethod
    def validate_carrier_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Đơn vị vận chuyển phải có ít nhất 2 ký tự.")
        return value

    @field_validator("tracking_code", "note")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("tracking_url")
    @classmethod
    def validate_tracking_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        value = value.strip()
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError("Link tra cứu phải là URL HTTP hoặc HTTPS hợp lệ.")
        return value


class ShipmentDetailsWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    carrier_name: str | None = Field(default=None, min_length=2, max_length=100)
    tracking_code: str | None = Field(default=None, max_length=100)
    tracking_url: str | None = Field(default=None, max_length=1000)
    shipping_fee: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)

    @field_validator("carrier_name")
    @classmethod
    def validate_carrier_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Đơn vị vận chuyển phải có ít nhất 2 ký tự.")
        return value

    @field_validator("tracking_code")
    @classmethod
    def normalize_tracking_code(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("tracking_url")
    @classmethod
    def validate_tracking_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        value = value.strip()
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError("Link tra cứu phải là URL HTTP hoặc HTTPS hợp lệ.")
        return value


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


SHIPMENT_STATUSES = {
    "CHO_LAY_HANG", "DA_LAY_HANG", "DANG_LUU_KHO",
    "DANG_GIAO", "GIAO_THANH_CONG", "GIAO_THAT_BAI", "DA_HOAN_VE",
}
SHIPMENT_TRANSITIONS = {
    "CHO_LAY_HANG": {"DA_LAY_HANG", "GIAO_THAT_BAI"},
    "DA_LAY_HANG": {"DANG_LUU_KHO", "DANG_GIAO", "GIAO_THAT_BAI"},
    "DANG_LUU_KHO": {"DANG_GIAO", "GIAO_THAT_BAI"},
    "DANG_GIAO": {"GIAO_THANH_CONG", "GIAO_THAT_BAI"},
    "GIAO_THAT_BAI": {"DANG_GIAO", "DA_HOAN_VE"},
    "GIAO_THANH_CONG": set(),
    "DA_HOAN_VE": set(),
}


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
                   D.TINH_THANH, CAST(NULL AS NVARCHAR(100)) AS QUAN_HUYEN,
                   D.PHUONG_XA, D.DIA_CHI_GIAO_HANG, D.GHICHU,
                   T.TIEN_HANG, T.TIEN_GIAM, D.PHI_VAN_CHUYEN,
                   T.TONG_THANH_TOAN, D.MANV_XULY, D.NGAYCAPNHAT
            FROM dbo.DON_HANG_ONLINE D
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
            SELECT MATT, PHUONG_THUC, CONG_THANH_TOAN, MA_GIAO_DICH_NCC,
                   SOTIEN, TRANGTHAI, NGAYTAO, NGAYCAPNHAT
            FROM dbo.GIAO_DICH_THANH_TOAN
            WHERE MADH = ? ORDER BY MATT DESC;
        """, order_code)
        payments = [{
            "id": x[0], "method": x[1], "gateway": x[2], "gateway_transaction": x[3],
            "amount": x[4], "status": x[5], "created_at": x[6], "updated_at": x[7],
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
            shipments.append({
                "id": shipment_id, "ghn_status": ghn_states.get(shipment_id),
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
                "order_code": row[0], "customer_code": row[1], "created_at": row[2],
                "status": row[3], "payment_status": row[4],
                "receiver_name": row[5], "receiver_phone": row[6], "receiver_email": row[7],
                "province": row[8], "district": row[9], "ward": row[10],
                "address": row[11], "note": row[12], "subtotal": row[13],
                "discount": row[14], "shipping_fee": row[15], "total": row[16],
                "employee_code": row[17], "updated_at": row[18],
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


def _validate_manual_order_status(status: str) -> None:
    if status == "DA_GIAO":
        raise HTTPException(
            status_code=409,
            detail="Chỉ vận đơn được xác nhận giao thành công mới có thể chuyển đơn sang trạng thái đã giao.",
        )
    if status == "DA_HOAN_TAT":
        raise HTTPException(
            status_code=409,
            detail="Đơn chỉ được hoàn tất khi khách hàng xác nhận đã nhận hàng hoặc hệ thống tự động hoàn tất sau 24 giờ.",
        )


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
        LEFT JOIN dbo.GIU_HANG_DON_HANG G WITH (UPDLOCK, HOLDLOCK)
          ON G.MADH = C.MADH AND G.MASP = C.MASP AND G.SOLUONG_GIU = C.SOLUONG
         AND G.TRANGTHAI = 'DANG_GIU' AND (G.HAN_GIU IS NULL OR G.HAN_GIU > SYSUTCDATETIME())
        WHERE C.MADH = ?;
    """, order_code)
    expected, covered = cursor.fetchone()
    if not expected or expected != covered:
        raise HTTPException(status_code=409, detail="Giữ hàng thiếu hoặc hết hạn. Cần kiểm tra và xử lý hủy đơn.")
    cursor.execute("""
        UPDATE dbo.GIU_HANG_DON_HANG SET HAN_GIU = NULL, NGAYCAPNHAT = SYSUTCDATETIME()
        WHERE MADH = ? AND TRANGTHAI = 'DANG_GIU';
    """, order_code)


def _dispatch_order(cursor, order_code: str) -> None:
    cursor.execute("""
        SELECT
            CT.MASP,
            CT.SOLUONG,
            GH.SOLUONG_GIU,
            GH.TRANGTHAI,
            CASE
                WHEN GH.MASP IS NOT NULL
                 AND GH.TRANGTHAI = 'DANG_GIU'
                 AND (GH.HAN_GIU IS NULL OR GH.HAN_GIU > SYSUTCDATETIME())
                 AND GH.SOLUONG_GIU = CT.SOLUONG
                 AND SP.MASP IS NOT NULL
                THEN 1 ELSE 0
            END AS GIU_HANG_HOP_LE,
            SP.SLTON - COALESCE(H.GIU, 0) + GH.SOLUONG_GIU
        FROM dbo.CHI_TIET_DON_HANG_ONLINE CT WITH (UPDLOCK, HOLDLOCK)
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
    if not order_lines or any(int(line[4] or 0) != 1 for line in order_lines):
        raise HTTPException(
            status_code=409,
            detail="Một hoặc nhiều dòng giữ hàng bị thiếu, sai số lượng hoặc đã hết hạn. Không thể xuất kho.",
        )

    insufficient = next(
        (
            line for line in order_lines
            if line[5] is None or int(line[5]) < int(line[1])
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
        JOIN dbo.SAN_PHAM SP ON SP.MASP = G.MASP
        WHERE G.MADH = ? AND G.TRANGTHAI = 'DANG_GIU'
          AND (G.HAN_GIU IS NULL OR G.HAN_GIU > SYSUTCDATETIME());
    """, order_code)
    if cursor.rowcount != len(order_lines):
        raise HTTPException(status_code=409, detail="Giữ hàng đã thay đổi. Đã hoàn tác xuất kho.")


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
        _validate_manual_order_status(payload.status)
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
        elif payload.status == "DANG_GIAO":
            if payment_status not in {"THANH_CONG", "COD_CHO_THU", "COD_DA_THU"}:
                raise HTTPException(
                    status_code=409,
                    detail="Thanh toán chưa hợp lệ hoặc chưa được xác nhận. Không thể xuất kho.",
                )

            _dispatch_order(cursor, order_code)
        _record_order_change(cursor, order_code, username, current_status, payload.status, payload.note)
        db.commit()
        return {"updated": True, "order_code": order_code, "previous_status": current_status, "status": payload.status}
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Không thể cập nhật trạng thái đơn online %s", order_code)
        raise HTTPException(status_code=400, detail="Không thể cập nhật trạng thái đơn hàng.") from exc
    finally:
        cursor.close()


@router.post("/{order_code}/shipments", status_code=201)
def create_online_shipment(
    order_code: str,
    payload: ShipmentCreate,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    username, _, _ = _require_online_orders(context)
    db = context.db.get_connection()
    cursor = db.cursor()
    try:
        ghn_orders.require_manual(cursor, order_code)
        cursor.execute("""
            SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN
            FROM dbo.DON_HANG_ONLINE WITH (UPDLOCK, HOLDLOCK)
            WHERE MADH = ?;
        """, order_code)
        order = cursor.fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
        if str(order[0]) != "DANG_GIAO":
            raise HTTPException(
                status_code=409,
                detail="Chỉ tạo vận đơn khi đơn hàng đã được xuất kho và chuyển sang trạng thái đang giao.",
            )
        if str(order[1]) not in {"THANH_CONG", "COD_CHO_THU", "COD_DA_THU"}:
            raise HTTPException(status_code=409, detail="Thanh toán của đơn chưa hợp lệ để tạo vận đơn.")

        cursor.execute("""
            SELECT TOP (1) MAVD
            FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
            WHERE MADH = ?
              AND TRANGTHAI NOT IN ('GIAO_THANH_CONG', 'DA_HOAN_VE')
            ORDER BY MAVD DESC;
        """, order_code)
        if cursor.fetchone() is not None:
            raise HTTPException(status_code=409, detail="Đơn hàng đã có vận đơn đang xử lý.")

        if payload.tracking_code:
            cursor.execute("""
                SELECT TOP (1) MAVD
                FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
                WHERE DON_VI_VAN_CHUYEN = ? AND MA_VAN_DON = ?;
            """, payload.carrier_name, payload.tracking_code)
            if cursor.fetchone() is not None:
                raise HTTPException(status_code=409, detail="Mã vận đơn này đã được sử dụng.")

        cursor.execute("""
            INSERT INTO dbo.VAN_DON
                (MADH, DON_VI_VAN_CHUYEN, MA_VAN_DON, URL_TRA_CUU,
                 PHI_VAN_CHUYEN, TRANGTHAI)
            OUTPUT INSERTED.MAVD
            VALUES (?, ?, ?, ?, ?, 'CHO_LAY_HANG');
        """, order_code, payload.carrier_name, payload.tracking_code,
            payload.tracking_url, payload.shipping_fee)
        inserted = cursor.fetchone()
        if inserted is None:
            raise RuntimeError("Không thể lấy mã vận đơn vừa tạo.")
        shipment_id = int(inserted[0])
        cursor.execute("""
            INSERT INTO dbo.LICH_SU_VAN_DON
                (MAVD, TRANGTHAI, MO_TA, DIEM_CAP_NHAT)
            VALUES (?, 'CHO_LAY_HANG', ?, NULL);
        """, shipment_id, payload.note or "Đã tạo vận đơn.")
        db.commit()
        return {
            "created": True,
            "order_code": order_code,
            "shipment_id": shipment_id,
            "status": "CHO_LAY_HANG",
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Không thể tạo vận đơn cho đơn %s", order_code)
        raise HTTPException(status_code=400, detail="Không thể tạo vận đơn.") from exc
    finally:
        cursor.close()


@router.patch("/{order_code}/shipments/{shipment_id}")
def update_online_shipment_details(
    order_code: str,
    shipment_id: int,
    payload: ShipmentDetailsWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_online_orders(context)
    fields = payload.model_fields_set
    if not fields:
        raise HTTPException(status_code=422, detail="Cần cung cấp ít nhất một trường cần cập nhật.")
    if "carrier_name" in fields and payload.carrier_name is None:
        raise HTTPException(status_code=422, detail="Đơn vị vận chuyển không được để trống.")
    if "shipping_fee" in fields and payload.shipping_fee is None:
        raise HTTPException(status_code=422, detail="Phí vận chuyển không được để trống.")

    column_map = {
        "carrier_name": "DON_VI_VAN_CHUYEN",
        "tracking_code": "MA_VAN_DON",
        "tracking_url": "URL_TRA_CUU",
        "shipping_fee": "PHI_VAN_CHUYEN",
    }
    values = {
        "carrier_name": payload.carrier_name,
        "tracking_code": payload.tracking_code,
        "tracking_url": payload.tracking_url,
        "shipping_fee": payload.shipping_fee,
    }
    db = context.db.get_connection()
    cursor = db.cursor()
    try:
        ghn_orders.require_manual(cursor, order_code)
        cursor.execute("""
            SELECT TRANGTHAI
            FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
            WHERE MAVD = ? AND MADH = ?;
        """, shipment_id, order_code)
        shipment = cursor.fetchone()
        if shipment is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy vận đơn.")
        if str(shipment[0]) in {"GIAO_THANH_CONG", "DA_HOAN_VE"}:
            raise HTTPException(status_code=409, detail="Không thể sửa thông tin vận đơn đã kết thúc.")

        if "tracking_code" in fields and payload.tracking_code:
            carrier_name = payload.carrier_name
            if carrier_name is None:
                cursor.execute("""
                    SELECT DON_VI_VAN_CHUYEN
                    FROM dbo.VAN_DON
                    WHERE MAVD = ? AND MADH = ?;
                """, shipment_id, order_code)
                carrier_name = cursor.fetchone()[0]
            cursor.execute("""
                SELECT TOP (1) MAVD
                FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
                WHERE DON_VI_VAN_CHUYEN = ?
                  AND MA_VAN_DON = ?
                  AND MAVD <> ?;
            """, carrier_name, payload.tracking_code, shipment_id)
            if cursor.fetchone() is not None:
                raise HTTPException(status_code=409, detail="Mã vận đơn này đã được sử dụng.")

        assignments = []
        parameters = []
        for field_name in ("carrier_name", "tracking_code", "tracking_url", "shipping_fee"):
            if field_name in fields:
                assignments.append(f"{column_map[field_name]} = ?")
                parameters.append(values[field_name])
        parameters.extend((shipment_id, order_code))
        cursor.execute(
            "UPDATE dbo.VAN_DON SET " + ", ".join(assignments)
            + " WHERE MAVD = ? AND MADH = ?;",
            *parameters,
        )
        db.commit()
        return {"updated": True, "shipment_id": shipment_id}
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Không thể sửa vận đơn %s của đơn %s", shipment_id, order_code)
        raise HTTPException(status_code=400, detail="Không thể cập nhật thông tin vận đơn.") from exc
    finally:
        cursor.close()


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
        ghn_orders.require_manual(cursor, order_code)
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
        cursor.execute("""
            UPDATE dbo.VAN_DON
            SET TRANGTHAI = ?,
                NGAY_GIAO_THANH_CONG = CASE
                    WHEN ? = 'GIAO_THANH_CONG' THEN SYSUTCDATETIME()
                    ELSE NGAY_GIAO_THANH_CONG
                END
            WHERE MAVD = ? AND MADH = ?;
        """, payload.status, payload.status, shipment_id, order_code)
        if cursor.rowcount != 1:
            raise HTTPException(status_code=409, detail="Vận đơn vừa được cập nhật bởi giao dịch khác.")

        cursor.execute("""
            INSERT INTO dbo.LICH_SU_VAN_DON
                (MAVD, TRANGTHAI, MO_TA, DIEM_CAP_NHAT)
            VALUES (?, ?, ?, ?);
        """, shipment_id, payload.status, payload.description, payload.location)

        if payload.status == "GIAO_THANH_CONG":
            if order_status == "DANG_GIAO":
                cursor.execute("""
                    UPDATE dbo.DON_HANG_ONLINE
                    SET TRANGTHAI = 'DA_GIAO', MANV_XULY = ?,
                        NGAYCAPNHAT = SYSUTCDATETIME()
                    WHERE MADH = ? AND TRANGTHAI = 'DANG_GIAO';
                """, username, order_code)
                if cursor.rowcount != 1:
                    raise HTTPException(status_code=409, detail="Trạng thái đơn hàng vừa thay đổi. Vui lòng tải lại.")
                order_note = (
                    f"Vận đơn {shipment_id} của {order_code} đã được đơn vị vận chuyển xác nhận giao thành công."
                )
                cursor.execute("""
                    INSERT INTO dbo.LICH_SU_DON_HANG
                        (MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT,
                         NGUOI_CAP_NHAT, GHICHU)
                    VALUES (?, 'DANG_GIAO', 'DA_GIAO', 'NHAN_VIEN', ?, ?);
                """, order_code, username, order_note)
            elif order_status not in {"DA_GIAO", "DA_HOAN_TAT"}:
                raise HTTPException(
                    status_code=409,
                    detail="Trạng thái đơn hàng không còn phù hợp để xác nhận giao thành công.",
                )

        elif payload.status == "DA_HOAN_VE":
            if order_status != "DANG_GIAO":
                raise HTTPException(status_code=409, detail="Đơn hàng không còn đang giao.")
            _record_order_change(cursor, order_code, username, order_status, "YEU_CAU_HOAN_TRA",
                                 f"Vận đơn {shipment_id} đã hoàn về. Chờ kiểm nhận hàng.")
            order_status = "YEU_CAU_HOAN_TRA"

        db.commit()
        return {
            "updated": True,
            "order_code": order_code,
            "shipment_id": shipment_id,
            "previous_status": current_status,
            "status": payload.status,
            "order_status": "DA_GIAO" if payload.status == "GIAO_THANH_CONG" and order_status == "DANG_GIAO" else order_status,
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
                SELECT TOP (1) TRANGTHAI FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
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
                status, note = "DANG_GIAO", "Đã kiểm nhận để giao lại, không trừ kho lần nữa"
        _record_order_change(cursor, order_code, username, previous, status, f"{note}. Mã đối soát {payload.reference}")
        db.commit()
        return {"updated": True, "order_code": order_code, "status": status}
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Không thể đối soát đơn %s", order_code)
        raise HTTPException(status_code=409, detail="Không thể đối soát. Đã hoàn tác giao dịch.") from exc
    finally:
        cursor.close()


@router.post("/{order_code}/ghn", status_code=201)
def create_ghn_shipment(order_code: str, previous_shipment_id: int = Query(ge=0),
                        context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    return ghn_orders.create_shipment(context.db.get_connection(), order_code, previous_shipment_id)


@router.post("/{order_code}/ghn/{shipment_id}/{action}")
def manage_ghn_shipment(order_code: str, shipment_id: int, action: Literal["sync", "cancel"],
                        context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_online_orders(context)
    if action == "cancel" and not _can_manage_all(context):
        raise HTTPException(403, "Chỉ quản lý hoặc Admin được hủy vận đơn GHN.")
    return ghn_orders.sync(context.db.get_connection(), ghn.require_config(), order_code=order_code,
                           shipment_id=shipment_id, cancel=action == "cancel")
