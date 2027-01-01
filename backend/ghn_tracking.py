"""Refresh open GHN shipments even when no browser is open or a webhook was missed."""
from __future__ import annotations

import logging
import os
from contextlib import closing

from backend import ghn, ghn_orders, ghn_returns
from backend.online_database import connect_online_database

logger = logging.getLogger("bookstore.ghn_tracking")


def pending_shipments(db, config, after, limit):
    # Page by ID, not by last carrier update. A stalled parcel must not starve newer ones.
    with ghn_orders.transaction(db) as cursor:
        cursor.execute(f"""
            SELECT TOP (?) V.MAVD, V.MA_VAN_DON
            FROM dbo.VAN_DON V
            JOIN dbo.GHN_VAN_DON G ON G.MAVD = V.MAVD
            JOIN dbo.GHN_DON_HANG H ON H.MADH = V.MADH
            JOIN dbo.DON_HANG_ONLINE D ON D.MADH = V.MADH
            WHERE V.MAVD > ? AND H.SHOP_ID = ? AND dbo.fn_MoiTruongGHN() = ?
              AND (? <> 'staging' OR NOT {ghn_orders.MANUAL_EVENT})
              AND D.TRANGTHAI IN ('DANG_CHUAN_BI', 'DANG_GIAO')
              AND V.TRANGTHAI NOT IN ('GIAO_THANH_CONG', 'DA_HOAN_VE')
              AND G.TRANGTHAI_GHN NOT IN ('exception', 'lost', 'damage', 'scrap')
              AND NOT EXISTS (SELECT 1 FROM dbo.VAN_DON N WHERE N.MADH = V.MADH AND N.MAVD > V.MAVD)
            ORDER BY V.MAVD;
        """, limit, after, config.shop_id, config.environment, config.environment, ghn_orders.MANUAL_LOCATION)
        return cursor.fetchall()


def pending_pickups(db, config, after, limit):
    with ghn_orders.transaction(db) as cursor:
        cursor.execute("""
            SELECT TOP (?) MAYC, MA_VAN_DON FROM dbo.GHN_TRA_HANG
            WHERE MAYC>? AND SHOP_ID=? AND dbo.fn_MoiTruongGHN()=? AND MA_VAN_DON IS NOT NULL
              AND MA_YEU_CAU LIKE ? AND MO_PHONG=0
              AND TRANGTHAI_GHN NOT IN ('delivered','returned','cancel','exception','lost','damage','scrap')
            ORDER BY MAYC;
        """, limit, after, config.shop_id, config.environment, ghn_returns.CARRIER_PREFIX + "%")
        return cursor.fetchall()


def _record_failure(failures, shipment_id):
    if failures is None:
        return
    count = failures.get(shipment_id, 0) + 1
    failures[shipment_id] = count
    if count == 3 or count % 30 == 0:
        ghn.logger.error("[GHN] Đồng bộ lỗi %d lần liên tiếp | MAVD=%d", count, shipment_id)


def refresh_batch(db, config, stop, after=0, limit=30, *, failures=None, pickups=False):
    pending, sync = (pending_pickups, ghn_returns.sync) if pickups else (pending_shipments, ghn_orders.sync)
    rows = pending(db, config, after, limit + 1)
    more = len(rows) > limit
    rows = rows[:limit]
    if failures:
        # Retire entries closed by a webhook between sweeps, including the final empty page.
        active = {row[0] for row in rows}
        for key in list(failures):
            if key > after and (not more or key <= rows[-1][0]) and key not in active:
                del failures[key]
    for shipment_id, code in rows:
        if stop.is_set():
            return after
        try:
            sync(db, config, tracking=code)
        except ghn.RejectedRequest as exc:
            _record_failure(failures, shipment_id)
            ghn.logger.warning("[GHN] Đồng bộ định kỳ | HTTP %s | %s", exc.http_status, exc.ghn_code or "-")
            if exc.http_status in (401, 403, 429) or exc.status_code == 503:
                return after
        except Exception as exc:
            _record_failure(failures, shipment_id)
            ghn.logger.warning("[GHN] Đồng bộ định kỳ | %s", type(exc).__name__)
        else:
            if failures is not None:
                failures.pop(shipment_id, None)
        after = shipment_id
    return after if more else 0


def run_tracking_worker(stop):
    config = ghn.configured()
    if not config or not os.getenv("BOOKSTORE_ONLINE_SQL_USER") or not os.getenv("BOOKSTORE_ONLINE_SQL_PASSWORD"):
        logger.warning("GHN tracking disabled: missing carrier or SQL configuration")
        return
    try:
        interval = max(15, int(os.getenv("BOOKSTORE_GHN_SYNC_INTERVAL_SECONDS", "60")))
    except ValueError:
        interval = 60
    after = pickup_after = 0
    failures, pickup_failures = {}, {}
    read_errors = 0
    started = False
    while not stop.is_set():
        try:
            with closing(connect_online_database()) as db:
                after = refresh_batch(db, config, stop, after, failures=failures)
                if not stop.is_set():
                    pickup_after = refresh_batch(db, config, stop, pickup_after, failures=pickup_failures, pickups=True)
                read_errors = 0
                if not started:
                    logger.info("GHN tracking first scan completed")
                    started = True
        except Exception as exc:
            read_errors += 1
            if read_errors == 3 or read_errors % 30 == 0:
                ghn.logger.error("[GHN] Không đọc được danh sách đồng bộ %d lần liên tiếp", read_errors)
            ghn.logger.warning("[GHN] Không đọc được danh sách cần đồng bộ | %s", type(exc).__name__)
        stop.wait(interval)
