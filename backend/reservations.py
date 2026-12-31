"""Shared stock operations. The caller owns the SQL transaction."""

from datetime import datetime


def lock_stock(cursor) -> bool:
    cursor.execute("""
        DECLARE @lock_result INT;
        EXEC @lock_result = sys.sp_getapplock
            @Resource = N'BookHubOnline:StockReservation',
            @LockMode = 'Exclusive',
            @LockOwner = 'Transaction',
            @LockTimeout = 10000;
        SELECT @lock_result;
    """)
    row = cursor.fetchone()
    return row is not None and int(row[0]) >= 0


def payment_deadline(cursor, order_code: str) -> datetime | None:
    """Return the order deadline only when every line is fully reserved."""
    cursor.execute("""
        SELECT COUNT_BIG(*),
               COUNT_BIG(*) - COUNT_BIG(GH.MASP),
               D.HAN_GIU
        FROM dbo.CHI_TIET_DON_HANG_ONLINE CT
        JOIN dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK) ON D.MADH = CT.MADH
        LEFT JOIN dbo.GIU_HANG_DON_HANG GH WITH (UPDLOCK, HOLDLOCK)
            ON GH.MADH = CT.MADH AND GH.MASP = CT.MASP
           AND GH.TRANGTHAI = 'DANG_GIU'
        WHERE CT.MADH = ? AND D.HAN_GIU > DATEADD(HOUR, 7, SYSUTCDATETIME())
        GROUP BY D.HAN_GIU;
    """, order_code)
    row = cursor.fetchone()
    return row[2] if row and row[0] and not row[1] else None


def expire_holds(cursor, order_code: str | None = None) -> None:
    """Mark stale lines while holding the stock lock, optionally for one callback."""
    sql = """
        UPDATE G SET TRANGTHAI = 'HET_HAN', NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
        FROM dbo.GIU_HANG_DON_HANG G
        JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
        WHERE G.TRANGTHAI = 'DANG_GIU' AND D.HAN_GIU <= DATEADD(HOUR, 7, SYSUTCDATETIME())
    """
    if order_code is None:
        cursor.execute(sql)
    else:
        cursor.execute(sql + " AND G.MADH = ?", order_code)


def expire_order(cursor, order_code: str, previous_status: str) -> None:
    """Close an unpaid locked order together with its holds and payment."""
    cursor.execute("""
        UPDATE G
        SET TRANGTHAI = CASE WHEN D.HAN_GIU <= DATEADD(HOUR, 7, SYSUTCDATETIME()) THEN 'HET_HAN'
                             ELSE 'DA_GIAI_PHONG' END,
            NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
        FROM dbo.GIU_HANG_DON_HANG G
        JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
        WHERE G.MADH = ? AND G.TRANGTHAI = 'DANG_GIU';
    """, order_code)
    cursor.execute("""
        UPDATE dbo.vw_GiaoDichShop
        SET TRANGTHAI = 'HET_HAN',
            NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
        WHERE MADH = ?
          AND PHUONG_THUC IN ('VNPAY', 'COD')
          AND TRANGTHAI = 'CHO_THANH_TOAN';
    """, order_code)
    cursor.execute("""
        UPDATE dbo.DON_HANG_ONLINE
        SET TRANGTHAI = 'DA_HUY',
            TRANGTHAI_THANH_TOAN = 'HET_HAN',
            NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
        WHERE MADH = ?
          AND TRANGTHAI = ?
          AND TRANGTHAI_THANH_TOAN IN ('CHO_THANH_TOAN', 'COD_CHO_THU');
    """, order_code, previous_status)
    cursor.execute("""
        INSERT INTO dbo.LICH_SU_DON_HANG
            (MADH, TRANGTHAI_CU, TRANGTHAI_MOI,
             NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU)
        VALUES (?, ?, 'DA_HUY', 'HE_THONG', N'BOOKHUB_EXPIRY',
                N'Đơn hết hạn giữ hàng. Hệ thống tự động hủy đơn và giải phóng giữ hàng.');
    """, order_code, previous_status)
