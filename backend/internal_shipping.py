"""Staging-only flat rate, shared by the Admin and Shop processes."""
from fastapi import HTTPException

from backend import ghn

DEFAULT_FEE = 30_000
MAX_FEE = 5_000_000
# Only the server writes this actor on the initial order event. The current
# rate never decides how to fulfil an order that was already placed.
CREATOR = "STOREFRONT_NOI_BO"

# Reserved partner-code namespace. Carrier requests always use BHR- instead.
RETURN_PREFIX = "NB-TRA-"
RETURN_STEPS = {
    "ready_to_pick": ("picked", "cancel"),
    "picked": ("delivering",),
    "delivering": ("delivered",),
}


def active_fee(cursor, environment):
    """Call after checking that the database and application environments match."""
    if environment != "staging":
        return None
    cursor.execute("""
        SELECT CONVERT(INT, value) FROM sys.extended_properties
        WHERE class = 0 AND name = N'BookHub.INTERNAL_SHIPPING_FEE';
    """)
    row = cursor.fetchone()
    return row[0] if row and 0 < row[0] <= MAX_FEE else None


def set_fee(cursor, fee):
    # Same database scope as BookHub.GHN_ENV. Zero disables the override.
    cursor.execute("""
        DECLARE @fee INT = ?;
        IF EXISTS (SELECT 1 FROM sys.extended_properties
                   WHERE class = 0 AND name = N'BookHub.INTERNAL_SHIPPING_FEE')
            EXEC sys.sp_updateextendedproperty @name=N'BookHub.INTERNAL_SHIPPING_FEE', @value=@fee;
        ELSE
            EXEC sys.sp_addextendedproperty @name=N'BookHub.INTERNAL_SHIPPING_FEE', @value=@fee;
    """, fee)


def hand_over(cursor, order_code):
    """Create the local tracking record in the same transaction as stock dispatch."""
    # Warehouse staff can read the order snapshot, not the customer's address book.
    config = ghn.configured()
    if not config or config.environment != "staging":
        raise HTTPException(409, "Chỉ bàn giao nội bộ trên môi trường thử nghiệm.")
    cursor.execute("""
        INSERT INTO dbo.VAN_DON (MADH, DON_VI_VAN_CHUYEN, MA_VAN_DON, PHI_VAN_CHUYEN, TRANGTHAI)
        OUTPUT INSERTED.MAVD
        SELECT D.MADH, N'BookHub nội bộ', 'NB-' + D.MADH,
               D.PHI_VAN_CHUYEN + D.GIAM_VAN_CHUYEN, 'DA_LAY_HANG'
        FROM dbo.DON_HANG_ONLINE D
        WHERE D.MADH = ? AND dbo.fn_MoiTruongGHN() = 'staging'
          AND EXISTS (SELECT 1 FROM dbo.LICH_SU_DON_HANG L
                      WHERE L.MADH = D.MADH AND L.TRANGTHAI_CU IS NULL
                        AND L.NGUON_CAP_NHAT = 'HE_THONG' AND L.NGUOI_CAP_NHAT = ?)
          AND NOT EXISTS (SELECT 1 FROM dbo.GHN_DON_HANG H WHERE H.MADH = D.MADH)
          AND NOT EXISTS (SELECT 1 FROM dbo.VAN_DON V WHERE V.MADH = D.MADH);
    """, order_code, CREATOR)
    shipment = cursor.fetchone()
    if not shipment:
        raise HTTPException(409, "Đơn chưa có thông tin giao nội bộ hoặc đã có vận đơn. Hãy kiểm tra lại.")
    cursor.execute("""
        INSERT INTO dbo.LICH_SU_VAN_DON (MAVD, TRANGTHAI, MO_TA)
        VALUES (?, 'DA_LAY_HANG', N'Đã bàn giao cho vận chuyển nội bộ.');
    """, shipment[0])
