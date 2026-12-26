"""Số liệu vận hành tại trang Tổng quan của nhân viên."""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.online_time import as_utc
from backend.shop_highlights import refresh_counter
from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page
from backend.routes.online_orders import OVERVIEW_ORDERS, _can_manage_all, _require_online_orders

router = APIRouter(prefix="/api/v1/overview", tags=["overview"])
logger = logging.getLogger("bookstore.web.overview")
LOW_STOCK = 5


@router.get("/orders")
def order_overview(
    group: Literal["confirm", "ongoing"] | None = None,
    offset: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=5, ge=1, le=50),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "home")
    _require_online_orders(context)
    cursor = context.db.get_connection().cursor()
    try:
        cursor.execute(f"""
            SELECT COALESCE(Z.TRANGTHAI, D.TRANGTHAI), COUNT_BIG(*),
                   COUNT_BIG(CASE WHEN D.TRANGTHAI_THANH_TOAN='CHO_THANH_TOAN' THEN 1 END)
            FROM dbo.DON_HANG_ONLINE D
            LEFT JOIN dbo.vw_TrangThaiTraOnline Z ON Z.MADH=D.MADH
            WHERE {OVERVIEW_ORDERS}
            GROUP BY COALESCE(Z.TRANGTHAI, D.TRANGTHAI);
        """)
        rows = cursor.fetchall()
        counts = {status: count for status, count, _ in rows}
        unpaid = sum(n for status, _, n in rows if status == "CHO_XAC_NHAN")
        result = {"counts": counts, "unpaid": unpaid}
        if not _can_manage_all(context):
            return result

        # A pending VNPay payment cannot yet be confirmed by staff.
        pending = counts.get("CHO_XAC_NHAN", 0)
        confirm = pending - unpaid
        ongoing = sum(counts.values()) - pending
        selected = group or ("ongoing" if ongoing and not confirm else "confirm")
        condition = ("D.TRANGTHAI = 'CHO_XAC_NHAN' AND D.TRANGTHAI_THANH_TOAN IN ('COD_CHO_THU', 'THANH_CONG')"
                     if selected == "confirm" else "D.TRANGTHAI <> 'CHO_XAC_NHAN'")
        cursor.execute(f"""
            SELECT D.MADH, D.NGAYDAT, COALESCE(Z.TRANGTHAI, D.TRANGTHAI)
            FROM dbo.DON_HANG_ONLINE D
            LEFT JOIN dbo.vw_TrangThaiTraOnline Z ON Z.MADH=D.MADH
            WHERE {OVERVIEW_ORDERS} AND {condition}
            ORDER BY D.NGAYDAT DESC, D.MADH DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """, offset, limit)
        result["work"] = {
            "group": selected, "confirm": confirm, "ongoing": ongoing,
            "items": [{"order_code": code, "created_at": as_utc(created),
                       "status": status} for code, created, status in cursor.fetchall()],
        }
        return result
    except Exception as exc:
        logger.exception("Không thể tổng hợp đơn hàng online")
        raise HTTPException(503, "Không thể tổng hợp đơn hàng online.") from exc
    finally:
        cursor.close()


@router.get("/stock")
def stock_overview(
    group: Literal["low", "out"] = "low",
    offset: int = Query(default=0, ge=0, le=1000000),
    limit: int = Query(default=5, ge=1, le=50),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "home")
    require_page(context, "products")
    _require_online_orders(context)
    cursor = context.db.get_connection().cursor()
    try:
        cursor.execute("""
            WITH Stock AS (
                SELECT SP.MASP, SP.TENSP, SP.DVT, SP.SLTON,
                       SP.SLTON - COALESCE(H.GIU, 0) AS AVAILABLE
                FROM dbo.SAN_PHAM SP
                LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = SP.MASP
                WHERE SP.IS_DELETED = 0 AND SP.SLTON - COALESCE(H.GIU, 0) <= ?
            ), Totals AS (
                SELECT COUNT_BIG(CASE WHEN AVAILABLE > 0 THEN 1 END) AS LOW_COUNT,
                       COUNT_BIG(CASE WHEN AVAILABLE <= 0 THEN 1 END) AS OUT_COUNT FROM Stock
            ), PageItems AS (
                SELECT * FROM Stock
                WHERE CASE WHEN AVAILABLE > 0 THEN 'low' ELSE 'out' END = ?
                ORDER BY AVAILABLE, dbo.fn_KhoaSapXepTuNhien(TENSP) COLLATE Vietnamese_CI_AS, MASP OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            )
            SELECT T.LOW_COUNT, T.OUT_COUNT, P.MASP, P.TENSP, P.DVT, P.SLTON, P.AVAILABLE
            FROM Totals T LEFT JOIN PageItems P ON 1=1
            ORDER BY P.AVAILABLE, dbo.fn_KhoaSapXepTuNhien(P.TENSP) COLLATE Vietnamese_CI_AS, P.MASP;
        """, LOW_STOCK, group, offset, limit)
        rows = cursor.fetchall()
        if offset == 0 and group == "low":
            refresh_counter(context)
        return {
            "low": rows[0][0], "out": rows[0][1], "threshold": LOW_STOCK,
            "items": [{"code": code, "name": name, "unit": unit,
                       "on_hand": stock, "available": max(0, available)}
                      for _, _, code, name, unit, stock, available in rows if code is not None],
        }
    except Exception as exc:
        logger.exception("Không thể tổng hợp tồn kho")
        raise HTTPException(503, "Không thể tổng hợp tồn kho.") from exc
    finally:
        cursor.close()
