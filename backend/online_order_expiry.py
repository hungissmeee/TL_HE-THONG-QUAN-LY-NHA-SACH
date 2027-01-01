"""Scheduled expiry of pending VNPay and unconfirmed COD orders and stock reservations."""

from __future__ import annotations

from backend import reservations

import logging
import os
import threading
from typing import Callable

logger = logging.getLogger("bookstore.online_order_expiry")


def expire_unpaid_vnpay_orders(
    connection_factory: Callable[[], object] | None = None,
    *,
    batch_size: int = 100,
) -> int:
    """Expire pending VNPay and unconfirmed COD orders whose complete stock reservation is no longer valid."""
    if connection_factory is None:
        from backend.online_database import connect_online_database

        connection_factory = connect_online_database

    batch_size = min(500, max(1, int(batch_size)))
    connection = connection_factory()
    cursor = None
    try:
        cursor = connection.cursor()
        if not reservations.lock_stock(cursor):
            connection.rollback()
            raise RuntimeError("Không lấy được khóa xử lý giữ hàng online.")

        cursor.execute("""
            SET NOCOUNT ON;
            DECLARE @due TABLE (MADH VARCHAR(24) PRIMARY KEY, OLD_STATUS VARCHAR(32));
            INSERT @due
            SELECT TOP (?)
                D.MADH, D.TRANGTHAI
            FROM dbo.DON_HANG_ONLINE AS D WITH (UPDLOCK, HOLDLOCK, ROWLOCK)
            WHERE D.TRANGTHAI IN ('CHO_XAC_NHAN', 'DA_XAC_NHAN', 'DANG_CHUAN_BI')
              AND (D.TRANGTHAI_THANH_TOAN = 'CHO_THANH_TOAN'
                   OR (D.TRANGTHAI_THANH_TOAN = 'COD_CHO_THU' AND D.TRANGTHAI = 'CHO_XAC_NHAN'))
              AND EXISTS (
                  SELECT 1
                  FROM dbo.vw_GiaoDichShop AS P WITH (UPDLOCK, HOLDLOCK)
                  WHERE P.MADH = D.MADH
                    AND ((P.PHUONG_THUC = 'VNPAY' AND D.TRANGTHAI_THANH_TOAN = 'CHO_THANH_TOAN')
                      OR (P.PHUONG_THUC = 'COD' AND D.TRANGTHAI_THANH_TOAN = 'COD_CHO_THU'))
                    AND P.TRANGTHAI = 'CHO_THANH_TOAN'
              )
              AND EXISTS (
                  SELECT 1
                  FROM dbo.CHI_TIET_DON_HANG_ONLINE AS CT
                  WHERE CT.MADH = D.MADH
                    AND NOT EXISTS (
                        SELECT 1
                        FROM dbo.GIU_HANG_DON_HANG AS GH WITH (UPDLOCK, HOLDLOCK)
                        WHERE GH.MADH = CT.MADH
                          AND GH.MASP = CT.MASP
                          AND GH.TRANGTHAI = 'DANG_GIU'
                          AND D.HAN_GIU > DATEADD(HOUR, 7, SYSUTCDATETIME())
                    )
              )
            ORDER BY D.NGAYDAT, D.MADH;

            DECLARE @expected INT = @@ROWCOUNT;
            IF @expected > 0
            BEGIN
                DECLARE @now DATETIME2 = DATEADD(HOUR, 7, SYSUTCDATETIME());
                UPDATE G
                SET TRANGTHAI = CASE WHEN D.HAN_GIU <= @now THEN 'HET_HAN'
                                     ELSE 'DA_GIAI_PHONG' END, NGAYCAPNHAT = @now
                FROM dbo.GIU_HANG_DON_HANG G
                JOIN @due B ON B.MADH = G.MADH
                JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
                WHERE G.TRANGTHAI = 'DANG_GIU';

                UPDATE P SET TRANGTHAI = 'HET_HAN', NGAYCAPNHAT = @now
                FROM dbo.vw_GiaoDichShop P JOIN @due B ON B.MADH = P.MADH
                WHERE P.PHUONG_THUC IN ('VNPAY', 'COD') AND P.TRANGTHAI = 'CHO_THANH_TOAN';

                UPDATE D SET TRANGTHAI = 'DA_HUY', TRANGTHAI_THANH_TOAN = 'HET_HAN',
                             NGAYCAPNHAT = @now
                FROM dbo.DON_HANG_ONLINE D JOIN @due B ON B.MADH = D.MADH
                WHERE D.TRANGTHAI = B.OLD_STATUS
                  AND D.TRANGTHAI_THANH_TOAN IN ('CHO_THANH_TOAN', 'COD_CHO_THU');
                IF @@ROWCOUNT <> @expected THROW 54099, N'Lô đơn hết hạn đã thay đổi.', 1;

                INSERT INTO dbo.LICH_SU_DON_HANG
                    (MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU)
                SELECT MADH, OLD_STATUS, 'DA_HUY', 'HE_THONG', N'BOOKHUB_EXPIRY',
                       N'Đơn hết hạn giữ hàng. Hệ thống tự động hủy đơn và giải phóng giữ hàng.'
                FROM @due;
            END;
            SELECT @expected;
        """, batch_size)
        expired = cursor.fetchone()[0]
        connection.commit()
        return expired
    except Exception:
        connection.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()



def lock_order_completion(cursor, *, sweep: bool) -> bool:
    """Coordinate the multi-order sweep with customer requests before locking any rows.

    Customers can complete different orders concurrently. The worker scans both
    tables in a single query, which can otherwise lock them in a different order.
    """
    cursor.execute("""
        DECLARE @lock_result INT;
        EXEC @lock_result = sys.sp_getapplock
            @Resource = N'BookHubOnline:OrderCompletion',
            @LockMode = ?,
            @LockOwner = 'Transaction',
            @LockTimeout = 10000;
        SELECT @lock_result;
    """, "Exclusive" if sweep else "Shared")
    row = cursor.fetchone()
    return row is not None and int(row[0]) >= 0


def complete_delivered_online_orders(
    connection_factory: Callable[[], object] | None = None,
    *,
    batch_size: int = 100,
) -> int:
    """Automatically complete orders 24 hours after an internal shipment is delivered."""
    if connection_factory is None:
        from backend.online_database import connect_online_database

        connection_factory = connect_online_database

    batch_size = min(500, max(1, int(batch_size)))
    connection = connection_factory()
    cursor = None
    try:
        cursor = connection.cursor()
        if not lock_order_completion(cursor, sweep=True):
            raise RuntimeError("Không lấy được khóa hoàn tất đơn hàng online.")

        cursor.execute("""
            SELECT TOP (?)
                D.MADH
            FROM dbo.DON_HANG_ONLINE AS D WITH (UPDLOCK, HOLDLOCK, ROWLOCK)
            WHERE D.TRANGTHAI = 'DA_GIAO'
              AND NOT EXISTS (SELECT 1 FROM dbo.vw_TrangThaiTraOnline Z WHERE Z.MADH=D.MADH)
              AND EXISTS (
                  SELECT 1
                  FROM dbo.VAN_DON AS V WITH (UPDLOCK, HOLDLOCK)
                  WHERE V.MADH = D.MADH
                    AND V.TRANGTHAI = 'GIAO_THANH_CONG'
                    AND V.NGAY_GIAO_THANH_CONG IS NOT NULL
                    AND V.NGAY_GIAO_THANH_CONG <= DATEADD(hour, -24, DATEADD(HOUR, 7, SYSUTCDATETIME()))
              )
            ORDER BY D.NGAYCAPNHAT, D.MADH;
        """, batch_size)
        delivered_orders = [str(row[0]) for row in cursor.fetchall()]

        completed_count = 0
        for order_code in delivered_orders:
            cursor.execute("""
                UPDATE dbo.DON_HANG_ONLINE
                SET TRANGTHAI = 'DA_HOAN_TAT',
                    NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
                WHERE MADH = ?
                  AND TRANGTHAI = 'DA_GIAO'
                  AND NOT EXISTS (SELECT 1 FROM dbo.vw_TrangThaiTraOnline Z WHERE Z.MADH=dbo.DON_HANG_ONLINE.MADH)
                  AND EXISTS (
                      SELECT 1
                      FROM dbo.VAN_DON AS V
                      WHERE V.MADH = dbo.DON_HANG_ONLINE.MADH
                        AND V.TRANGTHAI = 'GIAO_THANH_CONG'
                        AND V.NGAY_GIAO_THANH_CONG IS NOT NULL
                        AND V.NGAY_GIAO_THANH_CONG <= DATEADD(hour, -24, DATEADD(HOUR, 7, SYSUTCDATETIME()))
                  );
            """, order_code)
            if cursor.rowcount == 1:
                cursor.execute("""
                    INSERT INTO dbo.LICH_SU_DON_HANG
                        (MADH, TRANGTHAI_CU, TRANGTHAI_MOI,
                         NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU)
                    VALUES (?, 'DA_GIAO', 'DA_HOAN_TAT', 'HE_THONG',
                            N'BOOKHUB_AUTO_COMPLETE',
                            N'Hệ thống tự động hoàn tất đơn sau 24 giờ kể từ khi giao thành công.');
                """, order_code)
                completed_count += 1

        connection.commit()
        return completed_count
    except Exception:
        connection.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def run_online_order_expiry_worker(
    stop_event: threading.Event,
    *,
    connection_factory: Callable[[], object] | None = None,
) -> None:
    """Run the expiry sweep periodically until the backend process is stopping."""
    if not os.getenv("BOOKSTORE_ONLINE_SQL_USER", "").strip() or not os.getenv("BOOKSTORE_ONLINE_SQL_PASSWORD", ""):
        logger.warning("Online order expiry worker is disabled because the storefront SQL service login is not configured.")
        return

    try:
        interval = max(10, int(os.getenv("BOOKSTORE_ONLINE_EXPIRY_INTERVAL_SECONDS", "60")))
        batch_size = min(500, max(1, int(os.getenv("BOOKSTORE_ONLINE_EXPIRY_BATCH_SIZE", "100"))))
    except ValueError:
        logger.exception("Invalid online order expiry worker configuration.")
        return

    started = False
    while not stop_event.is_set():
        expired_ok = False
        try:
            expired_count = expire_unpaid_vnpay_orders(connection_factory, batch_size=batch_size)
            expired_ok = True
            if expired_count:
                logger.info("Automatically expired %s pending order(s).", expired_count)
        except Exception:
            logger.exception("Scheduled online order expiry sweep failed.")
        try:
            completed_count = complete_delivered_online_orders(
                connection_factory, batch_size=batch_size
            )
            if expired_ok and not started:
                logger.info("Order expiry and completion first scan completed")
                started = True
            if completed_count:
                logger.info("Automatically completed %s delivered online order(s).", completed_count)
        except Exception:
            logger.exception("Scheduled delivered-order completion sweep failed.")
        stop_event.wait(interval)
