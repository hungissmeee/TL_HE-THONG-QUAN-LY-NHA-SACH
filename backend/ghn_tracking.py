"""Refresh open GHN shipments even when no browser is open or a webhook was missed."""
from __future__ import annotations

import os
from contextlib import closing

from backend import ghn, ghn_orders
from backend.online_database import connect_online_database


def pending_shipments(db, config, after, limit):
    # Page by ID, not by last carrier update. A stalled parcel must not starve newer ones.
    with ghn_orders.transaction(db) as cursor:
        cursor.execute("""
            SELECT TOP (?) V.MAVD, V.MA_VAN_DON
            FROM dbo.VAN_DON V
            JOIN dbo.GHN_VAN_DON G ON G.MAVD = V.MAVD
            JOIN dbo.GHN_DON_HANG H ON H.MADH = V.MADH
            JOIN dbo.DON_HANG_ONLINE D ON D.MADH = V.MADH
            JOIN dbo.vw_DiaGioiDonHang DG ON DG.PB_PHUONG_ID = D.PB_PHUONG_ID
            WHERE V.MAVD > ? AND H.SHOP_ID = ? AND DG.MOI_TRUONG = ?
              AND D.TRANGTHAI IN ('DANG_CHUAN_BI', 'DANG_GIAO')
              AND V.TRANGTHAI NOT IN ('GIAO_THANH_CONG', 'DA_HOAN_VE')
              AND G.TRANGTHAI_GHN NOT IN ('exception', 'lost', 'damage', 'scrap')
              AND NOT EXISTS (SELECT 1 FROM dbo.VAN_DON N WHERE N.MADH = V.MADH AND N.MAVD > V.MAVD)
              AND NOT EXISTS (SELECT 1 FROM dbo.LICH_SU_VAN_DON L
                              WHERE L.MAVD = V.MAVD AND L.DIEM_CAP_NHAT = ?)
            ORDER BY V.MAVD;
        """, limit, after, config.shop_id, config.environment, ghn_orders.SIMULATION_LOCATION)
        return cursor.fetchall()


def refresh_batch(db, config, stop, after=0, limit=30):
    rows = pending_shipments(db, config, after, limit)
    for shipment_id, code in rows:
        if stop.is_set():
            return after
        try:
            ghn_orders.sync(db, config, tracking=code)
        except ghn.RejectedRequest as exc:
            ghn.logger.warning("[GHN] Đồng bộ định kỳ | HTTP %s | %s", exc.http_status, exc.ghn_code or "-")
            if exc.http_status in (401, 403, 429) or exc.status_code == 503:
                return after
        except Exception as exc:
            ghn.logger.warning("[GHN] Đồng bộ định kỳ | %s", type(exc).__name__)
        after = shipment_id
    return after if len(rows) == limit else 0


def run_tracking_worker(stop):
    config = ghn.configured()
    if not config or not os.getenv("BOOKSTORE_ONLINE_SQL_USER") or not os.getenv("BOOKSTORE_ONLINE_SQL_PASSWORD"):
        return
    try:
        interval = max(15, int(os.getenv("BOOKSTORE_GHN_SYNC_INTERVAL_SECONDS", "60")))
    except ValueError:
        interval = 60
    after = 0
    while not stop.is_set():
        try:
            with closing(connect_online_database()) as db:
                after = refresh_batch(db, config, stop, after)
        except Exception as exc:
            ghn.logger.warning("[GHN] Không đọc được danh sách cần đồng bộ | %s", type(exc).__name__)
        stop.wait(interval)
