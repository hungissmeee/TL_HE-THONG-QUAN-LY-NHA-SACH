"""Số liệu vận hành tại trang Tổng quan của nhân viên."""

import calendar
import logging
from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from backend.online_time import VIETNAM_TIMEZONE, as_vietnam_time
from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page
from backend.routes.online_orders import OVERVIEW_ORDERS, _can_manage_all, _require_online_orders
from core.bao_cao.repository import BaoCaoRepository
from core.bao_cao.service import DEFAULT_COVERAGE_DAYS, DEFAULT_RESERVE, DEFAULT_SALES_DAYS

router = APIRouter(prefix="/api/v1/overview", tags=["overview"])
logger = logging.getLogger("bookstore.web.overview")
LOW_STOCK = 5


@router.get("/events")
def report_events(request: Request,
                  context: AuthenticatedContext = Depends(get_authenticated_context, scope="function")):
    # Only a sync signal is streamed. Close SQL before streaming and re-check
    # session and permissions on every subsequent data request.
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Kết nối không hợp lệ.")
    if "report_center" not in context.principal["permissions"]:
        require_page(context, "home")
        _require_online_orders(context)
    return StreamingResponse(
        request.app.state.report_events.stream(), media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store, no-transform", "X-Accel-Buffering": "no"},
    )


def _period_starts(today: date):
    return {
        "day": today,
        "month": today.replace(day=1),
        "quarter": today.replace(month=((today.month - 1) // 3) * 3 + 1, day=1),
    }


@router.get("/sales")
def sales_overview(context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "home")
    require_page(context, "report_center")
    now = datetime.now(VIETNAM_TIMEZONE)
    today = now.date()
    starts = _period_starts(today)
    daily_start = min(starts["month"], today - timedelta(days=6))
    first = min(today.replace(month=1, day=1), daily_start)
    try:
        # "Sau hoàn" already deducts discounts and refunds. Shipping and
        # COD settlement are separate columns, not additional sales.
        rows = BaoCaoRepository(context.db).channel_sales_report(first, today)
        days = {first + timedelta(days=i): {"counter": 0, "shop": 0, "orders": 0, "delivered": 0}
                for i in range((today - first).days + 1)}
        channels = {"Tại quầy": "counter", "Shop": "shop"}
        for row in rows:
            day = days[row[0]]
            day[channels[row[1]]] += row[7]
            day["orders"] += row[2]
            if row[1] == "Shop":
                # One per delivered order, zero for a refund event.
                day["delivered"] += row[2]
        totals = {}
        for key, start in starts.items():
            summary = {field: sum(value[field] for day, value in days.items() if day >= start)
                       for field in ("counter", "shop", "orders", "delivered")}
            totals[key] = {"start": start, **summary, "amount": summary["counter"] + summary["shop"]}
        monthly = {}
        for day, value in days.items():
            if day.year == today.year:
                month = day.isoformat()[:7]
                monthly[month] = monthly.get(month, 0) + value["counter"] + value["shop"]
        return {
            "updated_at": now, "today": today, "totals": totals,
            "daily": [{"date": day, "amount": value["counter"] + value["shop"]}
                      for day, value in days.items() if day >= daily_start],
            "monthly": [{"date": month, "amount": amount} for month, amount in monthly.items()
                        if month >= starts["quarter"].isoformat()[:7]],
            "year_months": [{"date": month, "amount": amount} for month, amount in monthly.items()],
        }
    except Exception as exc:
        logger.exception("Không thể tổng hợp doanh thu")
        raise HTTPException(503, "Không thể tải doanh thu. Hãy thử làm mới.") from exc


@router.get("/hourly-sales")
def hourly_sales(
    period: Literal["today", "yesterday"] = "today",
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "home")
    require_page(context, "report_center")
    now = datetime.now(VIETNAM_TIMEZONE)
    day = now.date() if period == "today" else now.date() - timedelta(days=1)
    try:
        # The daily ledger returns local Vietnamese timestamps for both channels.
        # Its net column includes refunds at the time they were issued, excluding shipping.
        rows = BaoCaoRepository(context.db).daily_sales_report(day, day)
        amounts = [0] * 24
        for row in rows:
            if row[10] == "Hợp lệ":
                amounts[row[1].hour] += row[7]
        if period == "today":
            amounts[now.hour + 1:] = [None] * (23 - now.hour)
        return {"date": day, "amounts": amounts}
    except Exception as exc:
        logger.exception("Không thể tổng hợp doanh thu theo giờ")
        raise HTTPException(503, "Không thể tải doanh thu theo giờ. Hãy thử làm mới.") from exc


RankingPeriod = Literal[
    "day", "month", "quarter", "q1", "q2", "q3", "q4", "yesterday", "last_7_days",
    "last_30_days", "this_week", "last_month", "last_quarter", "this_year", "all",
]


def _ranking_dates(period: RankingPeriod, today: date) -> tuple[date, date]:
    starts = _period_starts(today)
    if period in starts:
        return starts[period], today
    if period == "yesterday":
        yesterday = today - timedelta(days=1)
        return yesterday, yesterday
    if period in ("last_7_days", "last_30_days"):
        return today - timedelta(days=6 if period == "last_7_days" else 29), today
    if period == "this_week":
        return today - timedelta(days=today.weekday()), today
    if period == "last_month":
        end = starts["month"] - timedelta(days=1)
        return end.replace(day=1), end
    if period == "last_quarter":
        end = starts["quarter"] - timedelta(days=1)
        return end.replace(month=end.month - 2, day=1), end
    if period == "this_year":
        return today.replace(month=1, day=1), today
    if period == "all":
        return date(1753, 1, 1), today
    last_month = 3 * int(period[1])
    first = today.replace(month=last_month - 2, day=1)
    end = today.replace(month=last_month, day=calendar.monthrange(today.year, last_month)[1])
    return first, today if first <= today <= end else end


@router.get("/best-sellers")
def best_sellers_overview(
    period: RankingPeriod = "month",
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "home")
    require_page(context, "report_center")
    start, end = _ranking_dates(period, datetime.now(VIETNAM_TIMEZONE).date())
    can_group = "product_groups" in context.principal["permissions"]
    try:
        rows = BaoCaoRepository(context.db).overview_best_sellers(start, end, include_groups=can_group)
        ranked = {"product": [], "group": []}
        for kind, code, name, counter, shop, total, available in rows:
            ranked[kind].append({"code": code, "name": name, "counter": counter, "shop": shop,
                                 "total": total, "min_available" if kind == "group" else "available": available})
        return {"start": start, "end": end, "products": ranked["product"],
                "groups": ranked["group"] if can_group else None}
    except Exception as exc:
        logger.exception("Không thể tổng hợp hàng bán chạy")
        raise HTTPException(503, "Không thể tải hàng bán chạy. Hãy thử làm mới.") from exc


def _top_stock_sales(repo, items, start, through):
    # Rank once for the entire window, independently of forecast rate and pagination.
    candidates = (item for item in items if item["reorder"] > 0 and item["sold"] > 0)
    leaders = sorted(candidates, key=lambda item: (-item["sold"], item["code"]))[:5]
    codes = [item["code"] for item in leaders]
    # SQL returns the store's five leaders plus any additional risk leaders,
    # ordered by whole-period sales. Send overlapping series only once.
    series = {}
    for code, name, unit, total, hour, sold in repo.stock_sales_by_hour(start, through, codes):
        if code not in series:
            series[code] = {"code": code, "name": name, "unit": unit, "sold": total,
                            "risk": code in codes, "hours": []}
        series[code]["hours"].append((hour, sold))
    return list(series.values())


@router.get("/stock-alerts")
def stock_alerts(
    history: int = Query(default=DEFAULT_SALES_DAYS, ge=1, le=365),
    coverage: int = Query(default=DEFAULT_COVERAGE_DAYS, ge=1, le=365),
    reserve: int = Query(default=DEFAULT_RESERVE, ge=0, le=100000),
    age: int = Query(default=90, ge=1, le=3650),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "home")
    require_page(context, "report_center")
    # Anchor the chart, forecast and inventory age to one Vietnamese calendar day.
    now = datetime.now(VIETNAM_TIMEZONE)
    today = now.date()
    start = today - timedelta(days=history - 1)
    try:
        repo = BaoCaoRepository(context.db)
        rows = repo.stock_alerts(today, history, coverage, reserve, age)
        items = []
        for code, name, unit, stock, held, available, sold, needed, oldest, unknown, demand, window in rows:
            # A reserve shortfall alone does not imply that an item is selling fast.
            risk = demand > 0 and available * window < demand * coverage
            days_old = (today - oldest).days if oldest else None
            if not risk and not unknown and (days_old is None or days_old < age):
                continue
            items.append({
                "code": code, "name": name, "unit": unit, "on_hand": stock, "held": held,
                "available": max(0, available), "sold": sold,
                "days_left": max(0, available) * window / demand if demand > 0 else None,
                "forecast_sold": demand, "forecast_days": window,
                "reorder": needed if risk else 0, "oldest": oldest, "days_old": days_old,
                "unknown": unknown,
            })
    except Exception as exc:
        logger.exception("Không thể tính cảnh báo tồn kho")
        raise HTTPException(503, "Không thể tải cảnh báo tồn kho. Hãy thử làm mới.") from exc
    # Keep the reorder list usable if the chart query fails during a database upgrade.
    try:
        sales_series = _top_stock_sales(repo, items, start, today)
    except Exception:
        logger.exception("Không thể tổng hợp số lượng bán theo giờ")
        sales_series = None
    return {"start": start, "end": today, "end_hour": now.hour, "items": items, "sales_series": sales_series}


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
            "items": [{"order_code": code, "created_at": as_vietnam_time(created),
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
    threshold: int = Query(default=LOW_STOCK, ge=1, le=100000),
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
        """, threshold, group, offset, limit)
        rows = cursor.fetchall()
        return {
            "low": rows[0][0], "out": rows[0][1], "threshold": threshold,
            "items": [{"code": code, "name": name, "unit": unit,
                       "on_hand": stock, "available": max(0, available)}
                      for _, _, code, name, unit, stock, available in rows if code is not None],
        }
    except Exception as exc:
        logger.exception("Không thể tổng hợp tồn kho")
        raise HTTPException(503, "Không thể tổng hợp tồn kho.") from exc
    finally:
        cursor.close()
