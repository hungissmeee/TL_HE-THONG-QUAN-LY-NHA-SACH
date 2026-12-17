"""Số liệu vận hành tại trang Tổng quan của nhân viên."""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page
from backend.routes.online_orders import _can_manage_all, _require_online_orders

router = APIRouter(prefix="/api/v1/overview", tags=["overview"])
logger = logging.getLogger("bookstore.web.overview")
LOW_STOCK = 5


def _order_alerts(cursor):
    """Return one actionable order per queue, counting orders rather than product lines."""
    cursor.execute("""
        WITH Alerts AS (
            SELECT LOAI, MADH, COUNT_BIG(*) OVER (PARTITION BY LOAI) AS total,
                   ROW_NUMBER() OVER (PARTITION BY LOAI ORDER BY CHO_TU, MADH) AS position
            FROM dbo.vw_ViecCanXuLyDonOnline
            WHERE LOAI <> 'cancel' OR CHO_TU <= DATEADD(minute, -15, SYSUTCDATETIME())
        )
        SELECT LOAI, total, MADH FROM Alerts WHERE position=1 ORDER BY LOAI;
    """)
    return [{"kind": kind, "count": count, "order_code": code} for kind, count, code in cursor.fetchall()]


@router.get("/orders")
def order_overview(context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "home")
    _require_online_orders(context)
    cursor = context.db.get_connection().cursor()
    try:
        cursor.execute("""
            SELECT TRANGTHAI, COUNT_BIG(*),
                   COUNT_BIG(CASE WHEN TRANGTHAI_THANH_TOAN='CHO_THANH_TOAN' THEN 1 END)
            FROM dbo.DON_HANG_ONLINE
            WHERE TRANGTHAI IN ('CHO_XAC_NHAN', 'DA_XAC_NHAN', 'DANG_GIAO')
            GROUP BY TRANGTHAI;
        """)
        rows = cursor.fetchall()
        result = {"counts": {status: count for status, count, _ in rows},
                  "unpaid": sum(n for status, _, n in rows if status == "CHO_XAC_NHAN")}
        if _can_manage_all(context):
            # The P1.1 view is optional for the status totals and the regular order list.
            cursor.execute("SELECT OBJECT_ID(N'dbo.vw_ViecCanXuLyDonOnline', N'V');")
            result["alerts"] = _order_alerts(cursor) if cursor.fetchone()[0] is not None else None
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
                ORDER BY AVAILABLE, TENSP, MASP OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
            )
            SELECT T.LOW_COUNT, T.OUT_COUNT, P.MASP, P.TENSP, P.DVT, P.SLTON, P.AVAILABLE
            FROM Totals T LEFT JOIN PageItems P ON 1=1
            ORDER BY P.AVAILABLE, P.TENSP, P.MASP;
        """, LOW_STOCK, group, offset, limit)
        rows = cursor.fetchall()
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
