"""Scheduled expiry of unpaid VNPay orders and stock reservations."""

from __future__ import annotations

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
    """Expire unpaid VNPay orders whose complete stock reservation is no longer valid."""
    if connection_factory is None:
        from backend.online_database import connect_online_database

        connection_factory = connect_online_database

    batch_size = min(500, max(1, int(batch_size)))
    connection = connection_factory()
    cursor = None
    try:
        cursor = connection.cursor()
        cursor.execute("""
            DECLARE @lock_result INT;
            EXEC @lock_result = sys.sp_getapplock
                @Resource = N'BookHubOnline:StockReservation',
                @LockMode = 'Exclusive',
                @LockOwner = 'Transaction',
                @LockTimeout = 10000;
            SELECT @lock_result;
        """)
        lock_row = cursor.fetchone()
        if lock_row is None or int(lock_row[0]) < 0:
            connection.rollback()
            raise RuntimeError("Không lấy được khóa xử lý giữ hàng online.")

        cursor.execute("""
            SELECT TOP (?)
                D.MADH, D.TRANGTHAI
            FROM dbo.DON_HANG_ONLINE AS D WITH (UPDLOCK, HOLDLOCK, ROWLOCK)
            WHERE D.TRANGTHAI IN ('CHO_XAC_NHAN', 'DA_XAC_NHAN', 'DANG_CHUAN_BI')
              AND D.TRANGTHAI_THANH_TOAN = 'CHO_THANH_TOAN'
              AND EXISTS (
                  SELECT 1
                  FROM dbo.GIAO_DICH_THANH_TOAN AS P WITH (UPDLOCK, HOLDLOCK)
                  WHERE P.MADH = D.MADH
                    AND P.PHUONG_THUC = 'VNPAY'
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
                          AND GH.SOLUONG_GIU = CT.SOLUONG
                          AND GH.TRANGTHAI = 'DANG_GIU'
                          AND GH.HAN_GIU > SYSUTCDATETIME()
                    )
              )
            ORDER BY D.NGAYDAT, D.MADH;
        """, batch_size)
        expired_orders = cursor.fetchall()

        for order_code, previous_status in expired_orders:
            cursor.execute("""
                UPDATE dbo.GIU_HANG_DON_HANG
                SET TRANGTHAI = CASE
                        WHEN HAN_GIU <= SYSUTCDATETIME() THEN 'HET_HAN'
                        ELSE 'DA_GIAI_PHONG'
                    END,
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = ? AND TRANGTHAI = 'DANG_GIU';
            """, order_code)
            cursor.execute("""
                UPDATE dbo.GIAO_DICH_THANH_TOAN
                SET TRANGTHAI = 'HET_HAN',
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = ?
                  AND PHUONG_THUC = 'VNPAY'
                  AND TRANGTHAI = 'CHO_THANH_TOAN';
            """, order_code)
            cursor.execute("""
                UPDATE dbo.DON_HANG_ONLINE
                SET TRANGTHAI = 'DA_HUY',
                    TRANGTHAI_THANH_TOAN = 'HET_HAN',
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = ?
                  AND TRANGTHAI = ?
                  AND TRANGTHAI_THANH_TOAN = 'CHO_THANH_TOAN';
            """, order_code, previous_status)
            cursor.execute("""
                INSERT INTO dbo.LICH_SU_DON_HANG
                    (MADH, TRANGTHAI_CU, TRANGTHAI_MOI,
                     NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU)
                VALUES (?, ?, 'DA_HUY', 'HE_THONG', N'BOOKHUB_EXPIRY',
                        N'Đơn VNPay hết hạn thanh toán; hệ thống tự động hủy đơn và giải phóng giữ hàng.');
            """, order_code, previous_status)

        connection.commit()
        return len(expired_orders)
    except Exception:
        connection.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()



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
        cursor.execute("""
            DECLARE @lock_result INT;
            EXEC @lock_result = sys.sp_getapplock
                @Resource = N'BookHubOnline:OrderCompletion',
                @LockMode = 'Exclusive',
                @LockOwner = 'Transaction',
                @LockTimeout = 10000;
            SELECT @lock_result;
        """)
        lock_row = cursor.fetchone()
        if lock_row is None or int(lock_row[0]) < 0:
            connection.rollback()
            raise RuntimeError("Không lấy được khóa hoàn tất đơn hàng online.")

        cursor.execute("""
            SELECT TOP (?)
                D.MADH
            FROM dbo.DON_HANG_ONLINE AS D WITH (UPDLOCK, HOLDLOCK, ROWLOCK)
            WHERE D.TRANGTHAI = 'DA_GIAO'
              AND EXISTS (
                  SELECT 1
                  FROM dbo.VAN_DON AS V WITH (UPDLOCK, HOLDLOCK)
                  WHERE V.MADH = D.MADH
                    AND V.TRANGTHAI = 'GIAO_THANH_CONG'
                    AND V.NGAY_GIAO_THANH_CONG IS NOT NULL
                    AND V.NGAY_GIAO_THANH_CONG <= DATEADD(hour, -24, SYSUTCDATETIME())
              )
            ORDER BY D.NGAYCAPNHAT, D.MADH;
        """, batch_size)
        delivered_orders = [str(row[0]) for row in cursor.fetchall()]

        completed_count = 0
        for order_code in delivered_orders:
            cursor.execute("""
                UPDATE dbo.DON_HANG_ONLINE
                SET TRANGTHAI = 'DA_HOAN_TAT',
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = ?
                  AND TRANGTHAI = 'DA_GIAO'
                  AND EXISTS (
                      SELECT 1
                      FROM dbo.VAN_DON AS V
                      WHERE V.MADH = dbo.DON_HANG_ONLINE.MADH
                        AND V.TRANGTHAI = 'GIAO_THANH_CONG'
                        AND V.NGAY_GIAO_THANH_CONG IS NOT NULL
                        AND V.NGAY_GIAO_THANH_CONG <= DATEADD(hour, -24, SYSUTCDATETIME())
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

    while not stop_event.is_set():
        try:
            expired_count = expire_unpaid_vnpay_orders(connection_factory, batch_size=batch_size)
            if expired_count:
                logger.info("Automatically expired %s unpaid VNPay order(s).", expired_count)
        except Exception:
            logger.exception("Scheduled VNPay order expiry sweep failed.")
        try:
            completed_count = complete_delivered_online_orders(
                connection_factory, batch_size=batch_size
            )
            if completed_count:
                logger.info("Automatically completed %s delivered online order(s).", completed_count)
        except Exception:
            logger.exception("Scheduled delivered-order completion sweep failed.")
        stop_event.wait(interval)
