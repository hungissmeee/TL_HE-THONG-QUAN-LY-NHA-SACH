"""Persistence and fulfillment for orders explicitly quoted with GHN."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime

from fastapi import HTTPException

from backend import ghn

MESSAGES = {
    "ready_to_pick": "Chờ lấy hàng", "picking": "Đang đến lấy hàng",
    "money_collect_picking": "Đang thu tiền khi lấy hàng", "picked": "Đã lấy hàng",
    "storing": "Đang lưu kho", "sorting": "Đang phân loại", "transporting": "Đang trung chuyển",
    "delivering": "Đang giao hàng", "money_collect_delivering": "Đang thu tiền khi giao",
    "delivered": "Giao hàng thành công", "delivery_fail": "Giao không thành công",
    "waiting_to_return": "Đang chờ hoàn hàng", "return": "Đã yêu cầu hoàn hàng",
    "return_transporting": "Đang trung chuyển hàng hoàn", "return_sorting": "Đang phân loại hàng hoàn",
    "returning": "Đang hoàn hàng", "return_fail": "Hoàn hàng không thành công",
    "returned": "Đã hoàn hàng, chờ nhà sách kiểm nhận",
    "cancel": "Đã hủy vận đơn trước khi lấy hàng, chờ nhà sách kiểm nhận",
    "exception": "Có sự cố, cần liên hệ GHN", "lost": "Thất lạc, cần đối soát",
    "damage": "Hư hỏng, cần đối soát", "scrap": "Đã tiêu hủy, cần đối soát",
}


def installed(cursor):
    cursor.execute("""
        SELECT OBJECT_ID(N'dbo.GHN_DON_HANG', N'U'), OBJECT_ID(N'dbo.GHN_VAN_DON', N'U'),
               OBJECT_ID(N'dbo.sp_DongBoGHN', N'P');
    """)
    return all(x is not None for x in cursor.fetchone())


def selection(cursor, order_code):
    # Old orders can still be viewed before installing the shipping schema.
    if not installed(cursor):
        return None
    cursor.execute("""
        SELECT MOI_TRUONG, KHOI_LUONG, DAI, RONG, CAO, SHOP_ID
        FROM dbo.GHN_DON_HANG WHERE MADH = ?;
    """, order_code)
    row = cursor.fetchone()
    if row:
        config = ghn.configured()
        return dict(environment=row[0], weight=row[1], length=row[2], width=row[3], height=row[4],
                    ready=bool(config and row[0] == config.environment and row[5] == config.shop_id))
    return None


def require_legacy_shipment(cursor, order_code):
    if not installed(cursor):
        raise HTTPException(503, "Chưa cài đặt phần dữ liệu GHN.")
    cursor.execute("SELECT 1 FROM dbo.GHN_DON_HANG WHERE MADH = ?;", order_code)
    if cursor.fetchone():
        raise HTTPException(409, "Đơn GHN chỉ được tạo và cập nhật qua dịch vụ GHN.")


def supports_district(cursor):
    cursor.execute("SELECT COL_LENGTH(N'dbo.GHN_DON_HANG', N'TEN_HUYEN');")
    return cursor.fetchone()[0] is not None


def save_selection(cursor, order_code, config, province, ward, parcel, district=None):
    values = (order_code, config.environment, config.shop_id, province, ward, parcel["weight"],
              parcel["length"], parcel["width"], parcel["height"], parcel["insurance_value"])
    if district:
        cursor.execute("""
            INSERT INTO dbo.GHN_DON_HANG
                (MADH, MOI_TRUONG, SHOP_ID, TEN_TINH, TEN_XA, KHOI_LUONG, DAI, RONG, CAO, GIA_KHAI, TEN_HUYEN)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, *values, district)
    else:
        # Keep ordinary checkouts available during a rolling schema upgrade.
        cursor.execute("""
            INSERT INTO dbo.GHN_DON_HANG
                (MADH, MOI_TRUONG, SHOP_ID, TEN_TINH, TEN_XA, KHOI_LUONG, DAI, RONG, CAO, GIA_KHAI)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, *values)


@contextmanager
def transaction(db):
    cursor = db.cursor()
    try:
        yield cursor
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()


def _legacy_order(cursor, code):
    if not installed(cursor):
        raise HTTPException(503, "Chưa cài đặt phần dữ liệu GHN.")
    cursor.execute("""
        SELECT D.TINH_THANH, D.PHUONG_XA, D.DIA_CHI_GIAO_HANG, D.TRANGTHAI_THANH_TOAN,
               T.TIEN_HANG - T.TIEN_GIAM, T.TONG_THANH_TOAN,
               (SELECT SUM(CT.SOLUONG) FROM dbo.CHI_TIET_DON_HANG_ONLINE CT WHERE CT.MADH = D.MADH)
        FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
        JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
        WHERE D.MADH = ? AND D.TRANGTHAI IN ('DANG_CHUAN_BI', 'DANG_GIAO')
          AND D.TRANGTHAI_THANH_TOAN IN ('THANH_CONG', 'COD_CHO_THU')
          AND NOT EXISTS (SELECT 1 FROM dbo.GHN_DON_HANG G WHERE G.MADH = D.MADH)
          AND NOT EXISTS (SELECT 1 FROM dbo.VAN_DON V WHERE V.MADH = D.MADH AND V.TRANGTHAI <> 'DA_HOAN_VE');
    """, code)
    row = cursor.fetchone()
    if not row or not row[6]:
        raise HTTPException(409, "Chỉ chuyển đơn cũ đang chuẩn bị hoặc chờ tạo vận đơn sang GHN.")
    return tuple(row)


def prepare_legacy(db, code):
    """Attach an unshipped legacy order without modifying its agreed price or dispatching it."""
    config = ghn.require_config()
    if config.environment == "production" and code.strip().upper().startswith("DHBH"):
        raise HTTPException(409, "Đơn dữ liệu mẫu chỉ được dùng với GHN thử nghiệm.")
    with transaction(db) as cursor:
        snapshot = _legacy_order(cursor, code)
    city, commune, street, payment, subtotal, total, quantity = snapshot
    package = ghn.parcel(quantity, subtotal)
    province, ward, route = ghn.destination(config, city, commune, street)
    cod = total if payment == "COD_CHO_THU" else 0
    if int(cod) != cod or not 0 <= cod <= 50_000_000:
        raise HTTPException(409, "Cần đối soát số tiền thu hộ của đơn cũ.")
    # Check route availability with the original COD. The shop absorbs any difference.
    fee, _ = ghn.fee_for_cod(config, route, package, int(cod), ghn.FeeBudget())
    with transaction(db) as cursor:
        if _legacy_order(cursor, code) != snapshot:
            raise HTTPException(409, "Đơn đã thay đổi. Hãy tải lại chi tiết.")
        save_selection(cursor, code, config, province, ward, package)
    return {"prepared": True, "carrier_fee": fee}


def _dispatch_snapshot(cursor, config, order_code, previous_id):
    district_column = "H.TEN_HUYEN" if supports_district(cursor) else "NULL"
    cursor.execute(f"""
        SELECT D.MADH, D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN, D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN,
               D.DIA_CHI_GIAO_HANG, T.TONG_THANH_TOAN, H.TEN_TINH, H.TEN_XA,
               H.KHOI_LUONG, H.DAI, H.RONG, H.CAO, H.GIA_KHAI,
               {district_column}, D.PHUONG_XA, D.TINH_THANH
        FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN dbo.GHN_DON_HANG H ON H.MADH = D.MADH
        INNER JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
        WHERE D.MADH = ? AND H.SHOP_ID = ? AND H.MOI_TRUONG = ?;
    """, order_code, config.shop_id, config.environment)
    row = cursor.fetchone()
    if not row or row[1] != "DANG_GIAO" or row[2] not in {"COD_CHO_THU", "THANH_CONG"}:
        raise HTTPException(409, "Cần đơn GHN đã xuất kho, thanh toán hợp lệ và đúng cửa hàng, môi trường.")
    cursor.execute("""
        SELECT TOP (1) MAVD, TRANGTHAI FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
        WHERE MADH = ? ORDER BY MAVD DESC;
    """, order_code)
    latest = cursor.fetchone()
    if (latest and latest[1] != "DA_HOAN_VE") or (latest[0] if latest else 0) != previous_id:
        raise HTTPException(409, "Vận đơn đã thay đổi. Hãy tải lại đơn trước khi tạo vận đơn.")
    district = row[14]
    street = ghn.street_detail(row[5], row[15], row[16]) if district else row[5]
    receiver = dict(to_name=row[3], to_phone=row[4], to_province_name=row[7], to_ward_name=row[8],
                    to_address=ghn.delivery_address(street, row[8], row[7], district))
    if district:
        receiver["to_district_name"] = district
    parcel = dict(weight=row[9], length=row[10], width=row[11], height=row[12],
                  insurance_value=row[13], service_type_id=2)
    cod = int(row[6]) if row[2] == "COD_CHO_THU" else 0
    return f"BH-{row[0]}-{previous_id}", receiver, parcel, cod


def create_shipment(db, order_code, previous_id):
    config = ghn.require_config()
    with transaction(db) as cursor:
        snapshot = _dispatch_snapshot(cursor, config, order_code, previous_id)
    # No SQL locks during network I/O. The same attempt always reuses GHN's client_order_code,
    # even if the HTTP response or the subsequent SQL commit is lost.
    code, fee = ghn.create(config, *snapshot)
    with transaction(db) as cursor:
        if _dispatch_snapshot(cursor, config, order_code, previous_id) != snapshot:
            raise HTTPException(409, "Thông tin đơn đã đổi. Vui lòng đối soát với GHN.")
        url = "https://donhang.ghn.vn/" if config.environment == "production" else None
        cursor.execute("""
            INSERT INTO dbo.VAN_DON
                (MADH, DON_VI_VAN_CHUYEN, MA_VAN_DON, URL_TRA_CUU, PHI_VAN_CHUYEN, TRANGTHAI)
            OUTPUT INSERTED.MAVD
            VALUES (?, N'GHN', ?, ?, ?, 'CHO_LAY_HANG');
        """, order_code, code, url, fee)
        shipment_id = cursor.fetchone()[0]
        cursor.execute("""
            INSERT INTO dbo.GHN_VAN_DON (MAVD, MA_YEU_CAU, TRANGTHAI_GHN)
            VALUES (?, ?, 'ready_to_pick');
        """, shipment_id, snapshot[0])
        cursor.execute("""
            INSERT INTO dbo.LICH_SU_VAN_DON (MAVD, TRANGTHAI, MO_TA)
            VALUES (?, 'CHO_LAY_HANG', N'GHN đã tiếp nhận vận đơn.');
        """, shipment_id)
    return {"shipment_id": shipment_id, "tracking_code": code, "shipping_fee": fee}


def sync(db, config, *, order_code=None, shipment_id=None, tracking=None, cancel=False):
    with transaction(db) as cursor:
        condition = "V.MA_VAN_DON = ?" if tracking else "V.MADH = ? AND V.MAVD = ?"
        params = (tracking,) if tracking else (order_code, shipment_id)
        cursor.execute(f"""
            SELECT V.MADH, V.MAVD, V.MA_VAN_DON, G.MA_YEU_CAU, V.TRANGTHAI
            FROM dbo.GHN_VAN_DON G
            INNER JOIN dbo.VAN_DON V ON V.MAVD = G.MAVD
            INNER JOIN dbo.GHN_DON_HANG H ON V.MADH = H.MADH
            WHERE H.SHOP_ID = ? AND H.MOI_TRUONG = ? AND {condition};
        """, config.shop_id, config.environment, *params)
        row = cursor.fetchone()
    if not row:
        if tracking:
            return {"updated": False}
        raise HTTPException(404, "Không tìm thấy vận đơn GHN của cửa hàng này.")
    order_code, shipment_id, code, client_code, current = row
    if current in {"GIAO_THANH_CONG", "DA_HOAN_VE"}:
        if cancel:
            raise HTTPException(409, "Vận đơn đã kết thúc.")
        return {"updated": False}
    if cancel:
        if current != "CHO_LAY_HANG":
            raise HTTPException(409, "Không thể hủy sau khi GHN đã lấy hàng.")
        ghn.cancel(config, code)
    # A webhook is only a hint. Fetch authoritative data even for a cancellation.
    data = ghn.detail(config, code, client_code)
    status, updated = data.get("status"), data.get("updated_date")
    if not isinstance(status, str) or status not in MESSAGES or not isinstance(updated, str):
        raise ghn.InvalidResponse()
    try:
        if datetime.fromisoformat(updated.replace("Z", "+00:00")).tzinfo is None:
            raise ValueError
    except ValueError:
        raise ghn.InvalidResponse() from None
    if data.get("is_partial_return") or data.get("partial_return_code"):
        raise HTTPException(409, "Đơn hoàn một phần cần đối soát trực tiếp với GHN.")
    with transaction(db) as cursor:
        cursor.execute("""
            EXEC dbo.sp_DongBoGHN ?, ?, ?, ?, ?, ?;
        """, order_code, shipment_id, code, status, updated, "GHN · " + MESSAGES[status])
        changed = bool(cursor.fetchone()[0])
    return {"updated": changed, "ghn_status": status}
