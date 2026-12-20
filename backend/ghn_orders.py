"""Persistence and fulfillment for orders explicitly quoted with GHN."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from typing import NamedTuple

from fastapi import HTTPException

from backend import ghn, internal_shipping
from core.san_pham.packing import read_packing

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


def location_storage_ready(cursor, environment=None):
    cursor.execute("""
        SELECT COL_LENGTH(N'dbo.DIA_CHI_KHACH_HANG', N'MAPX'),
               OBJECT_ID(N'dbo.vw_DiaChiKhachHang', N'V'),
               OBJECT_ID(N'dbo.sp_LuuDiaGioi', N'P'),
               OBJECT_ID(N'dbo.vw_DiaGioiDonHang', N'V'),
               OBJECT_ID(N'dbo.fn_MoiTruongGHN', N'FN'),
               COL_LENGTH(N'dbo.GHN_DON_HANG', N'CACH_GHI_TINH'),
               COL_LENGTH(N'dbo.DON_HANG_ONLINE', N'MAPX');
    """)
    if not all(x is not None for x in cursor.fetchone()):
        return False
    if environment is None:
        return True
    cursor.execute("SELECT dbo.fn_MoiTruongGHN();")
    return cursor.fetchone()[0] == environment


def require_location_storage(cursor, environment=None):
    if not location_storage_ready(cursor, environment):
        raise HTTPException(503, "Cần kiểm tra danh mục và môi trường GHN của nhà sách. Giỏ hàng vẫn được giữ.")


def selection(cursor, order_code):
    # Old orders can still be viewed before installing the shipping schema.
    if not installed(cursor):
        return None
    cursor.execute("""
        SELECT dbo.fn_MoiTruongGHN(), H.KHOI_LUONG, H.DAI, H.RONG, H.CAO, H.SHOP_ID,
               CASE WHEN EXISTS (SELECT 1 FROM dbo.GIU_HANG_DON_HANG G
                   WHERE G.MADH = H.MADH AND G.TRANGTHAI = 'DA_XUAT') THEN 1 ELSE 0 END
        FROM dbo.GHN_DON_HANG H
        WHERE H.MADH = ?;
    """, order_code)
    row = cursor.fetchone()
    if row:
        config = ghn.configured()
        return dict(environment=row[0], weight=row[1], length=row[2], width=row[3], height=row[4],
                    dispatched=bool(row[6]), ready=bool(config and row[0] == config.environment and row[5] == config.shop_id))
    return None


def require_legacy_shipment(cursor, order_code):
    if not installed(cursor):
        raise HTTPException(503, "Chưa cài đặt phần dữ liệu GHN.")
    cursor.execute("SELECT 1 FROM dbo.GHN_DON_HANG WHERE MADH = ?;", order_code)
    if cursor.fetchone():
        raise HTTPException(409, "Đơn GHN chỉ được tạo và cập nhật qua dịch vụ GHN.")


def save_selection(cursor, order_code, config, parcel, *, spelling="original"):
    # The "number" variant already stored the accepted street including its house-number prefix.
    city_style = "city" if spelling == "number" else spelling
    cursor.execute("""
        INSERT INTO dbo.GHN_DON_HANG
            (MADH, SHOP_ID, KHOI_LUONG, DAI, RONG, CAO, GIA_KHAI, CACH_GHI_TINH)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?);
    """, order_code, config.shop_id, parcel["weight"], parcel["length"],
        parcel["width"], parcel["height"], parcel["insurance_value"], city_style)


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


def measured_items(cursor, quantities, *, lock=False):
    specs = read_packing(cursor, quantities, lock=lock)
    return [(qty, specs[code]) for code, qty in quantities.items() if code in specs]


def _legacy_order(cursor, code, environment):
    if not installed(cursor):
        raise HTTPException(503, "Chưa cài đặt phần dữ liệu GHN.")
    cursor.execute("""
        SELECT DG.MATT, DG.MAPX, D.DIA_CHI_GIAO_HANG, D.TRANGTHAI_THANH_TOAN,
               T.TIEN_HANG - T.TIEN_GIAM, T.TONG_THANH_TOAN,
               DG.TENTT, DG.TENPX, dbo.fn_MoiTruongGHN()
        FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
        JOIN dbo.vw_DiaGioiDonHang DG ON DG.MAPX = D.MAPX
        JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
        WHERE D.MADH = ? AND D.TRANGTHAI IN ('DANG_CHUAN_BI', 'DANG_GIAO')
          AND D.TRANGTHAI_THANH_TOAN IN ('THANH_CONG', 'COD_CHO_THU')
          AND NOT EXISTS (SELECT 1 FROM dbo.GHN_DON_HANG G WHERE G.MADH = D.MADH)
          AND NOT EXISTS (SELECT 1 FROM dbo.LICH_SU_DON_HANG L WHERE L.MADH = D.MADH
                          AND L.TRANGTHAI_CU IS NULL AND L.NGUON_CAP_NHAT = 'HE_THONG'
                          AND L.NGUOI_CAP_NHAT = ?)
          AND NOT EXISTS (SELECT 1 FROM dbo.VAN_DON V WHERE V.MADH = D.MADH);
    """, code, internal_shipping.CREATOR)
    row = cursor.fetchone()
    if not row:
        raise HTTPException(409, "Chỉ chuyển đơn cũ đang chuẩn bị hoặc chờ tạo vận đơn sang GHN.")
    if row[8] != environment:
        raise HTTPException(409, "Địa chỉ trên đơn thuộc môi trường khác. Vui lòng kiểm tra cấu hình GHN.")
    cursor.execute("SELECT MASP, SOLUONG FROM dbo.CHI_TIET_DON_HANG_ONLINE WHERE MADH = ?;", code)
    quantities = dict(cursor.fetchall())
    package = ghn.parcel(sum(quantities.values()), row[4], measured=measured_items(cursor, quantities, lock=True))
    return (*row[:8], package)


def prepare_legacy(db, code):
    """Attach an unshipped legacy order without modifying its agreed price or dispatching it."""
    config = ghn.require_config()
    with transaction(db) as cursor:
        # Fulfillment reads only the order snapshot, never a customer address book.
        snapshot = _legacy_order(cursor, code, config.environment)
    province_id, ward_id, street, payment, subtotal, total, province, ward, package = snapshot
    location = ghn.selected_location(config, province_id, ward_id)
    if (location.province, location.ward) != (province, ward):
        raise HTTPException(409, "Địa chỉ trên đơn khác danh mục GHN hiện tại. Cần đối chiếu trước khi giao.")
    route = location.route(street)
    cod = total if payment == "COD_CHO_THU" else 0
    if int(cod) != cod or not 0 <= cod <= 50_000_000:
        raise HTTPException(409, "Cần đối soát số tiền thu hộ của đơn cũ.")
    # Check route availability with the original COD. The shop absorbs any difference.
    fee, _ = ghn.fee_for_cod(config, route, package, int(cod), ghn.FeeBudget())
    with transaction(db) as cursor:
        if _legacy_order(cursor, code, config.environment) != snapshot:
            raise HTTPException(409, "Đơn đã thay đổi. Hãy tải lại chi tiết.")
        save_selection(cursor, code, config, package)
    return {"prepared": True, "carrier_fee": fee}


def _dispatch_snapshot(cursor, config, order_code, previous_id, *, preview=False, recover=False):
    cursor.execute("""
        SELECT D.MADH, D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN, D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN,
               D.DIA_CHI_GIAO_HANG, T.TONG_THANH_TOAN,
               CASE H.CACH_GHI_TINH WHEN 'city' THEN N'Thành phố ' WHEN 'tp' THEN N'TP. ' ELSE N'' END
                   + DG.TENTT, DG.TENPX,
               H.KHOI_LUONG, H.DAI, H.RONG, H.CAO, H.GIA_KHAI
        FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
        JOIN dbo.vw_DiaGioiDonHang DG ON DG.MAPX = D.MAPX
        INNER JOIN dbo.GHN_DON_HANG H ON H.MADH = D.MADH
        INNER JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
        WHERE D.MADH = ? AND H.SHOP_ID = ? AND dbo.fn_MoiTruongGHN() = ?;
    """, order_code, config.shop_id, config.environment)
    row = cursor.fetchone()
    allowed = {"DANG_CHUAN_BI", "DANG_GIAO"}
    if preview:
        allowed.add("DA_XAC_NHAN")
    if not row or row[1] not in allowed or row[2] not in {"COD_CHO_THU", "THANH_CONG"}:
        if preview:
            raise HTTPException(409, "Chỉ xem trước đơn GHN đã xác nhận, đúng cửa hàng và đủ điều kiện thanh toán.")
        raise HTTPException(409, "Cần đơn GHN đã xuất kho, thanh toán hợp lệ và đúng cửa hàng, môi trường.")
    if recover or (not preview and row[1] == "DANG_CHUAN_BI"):
        # A pre-upgrade order can still be awaiting its first stock issue.
        cursor.execute("""
            SELECT COUNT_BIG(*), COUNT_BIG(G.MASP)
            FROM dbo.CHI_TIET_DON_HANG_ONLINE CT
            LEFT JOIN dbo.GIU_HANG_DON_HANG G ON G.MADH = CT.MADH AND G.MASP = CT.MASP AND G.TRANGTHAI = 'DA_XUAT'
            WHERE CT.MADH = ?;
        """, order_code)
        expected, issued = cursor.fetchone()
        if not expected or expected != issued:
            raise HTTPException(409, "Đơn chưa xuất đủ hàng để ghi nhận vận đơn.")
    cursor.execute("""
        SELECT TOP (1) MAVD FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK) WHERE MADH = ?;
    """, order_code)
    latest = cursor.fetchone()
    if latest or previous_id != 0:
        raise HTTPException(409, "Đơn đã có vận đơn. Nếu cần gửi hàng lần nữa, hãy tạo đơn hàng mới.")
    receiver = ghn.shipment_receiver(row[3], row[4], row[5], row[8], row[7])
    parcel = dict(weight=row[9], length=row[10], width=row[11], height=row[12],
                  insurance_value=row[13], service_type_id=2)
    cod = int(row[6]) if row[2] == "COD_CHO_THU" else 0
    return f"BH-{row[0]}-{previous_id}", receiver, parcel, cod


def preview_shipment(db, order_code, previous_id):
    config = ghn.require_config()
    with transaction(db) as cursor:
        snapshot = _dispatch_snapshot(cursor, config, order_code, previous_id, preview=True)
    return {"carrier_fee": ghn.preview_shipment(config, *snapshot)}


def create_shipment(db, order_code, previous_id):
    config = ghn.require_config()
    with transaction(db) as cursor:
        snapshot = _dispatch_snapshot(cursor, config, order_code, previous_id)
    # No SQL locks during network I/O. The same attempt always reuses GHN's client_order_code,
    # even if the HTTP response or the subsequent SQL commit is lost.
    code, fee = ghn.create(config, *snapshot)
    return _save_shipment(db, config, order_code, previous_id, snapshot, code, fee)


def recover_shipment(db, order_code):
    """Reattach the first shipment after a lost response or SQL rollback. Never issue a new one."""
    config = ghn.require_config()
    with transaction(db) as cursor:
        snapshot = _dispatch_snapshot(cursor, config, order_code, 0, recover=True)
    client_code, _, _, cod = snapshot
    data = ghn.detail_by_client_code(config, client_code, cod)
    state = _parse_carrier_state(data)
    code = data["order_code"]
    fee = ghn.order_fee(config, code)
    return _save_shipment(db, config, order_code, 0, snapshot, code, fee, state=state)


def _save_shipment(db, config, order_code, previous_id, snapshot, code, fee, *, state=None):
    with transaction(db) as cursor:
        if _dispatch_snapshot(cursor, config, order_code, previous_id, recover=state is not None) != snapshot:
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
        # A recovered parcel may have already left the warehouse. Apply the
        # verified status before exposing the shipment or enabling label printing.
        if state is not None:
            changed = _apply_carrier_state(cursor, order_code, shipment_id, code, *state)
            if not changed and state[0] != "ready_to_pick":
                raise HTTPException(409, "Chưa lưu được trạng thái GHN. Hãy kiểm tra lại mã vận đơn.")
        if state is None or state[0] == "ready_to_pick":
            cursor.execute("""
                INSERT INTO dbo.LICH_SU_VAN_DON (MAVD, TRANGTHAI, MO_TA)
                VALUES (?, 'CHO_LAY_HANG', N'GHN đã tiếp nhận vận đơn.');
            """, shipment_id)
    return {"shipment_id": shipment_id, "tracking_code": code, "shipping_fee": fee}


# Reserved location on GHN events. Only BookHub writes this field for GHN
# shipments. Keep it stable so a restart cannot resume carrier updates.
MANUAL_LOCATION = "BookHub · thủ công (staging)"
MANUAL_EVENT = """EXISTS (
    SELECT 1 FROM dbo.LICH_SU_VAN_DON L WHERE L.MAVD = V.MAVD AND L.DIEM_CAP_NHAT = ?
)"""


class Shipment(NamedTuple):
    order_code: str
    shipment_id: int
    code: str
    client_code: str
    status: str
    order_status: str
    carrier_status: str
    manual: bool = False


def lock_order_before_shipment(cursor, order_code):
    # SQL Server may start the join at VAN_DON. Take the order key first,
    # in the same order as sp_DongBoGHN, before any shipment update lock.
    cursor.execute("""
        SELECT TRANGTHAI FROM dbo.DON_HANG_ONLINE WITH (UPDLOCK, HOLDLOCK)
        WHERE MADH = ?;
    """, order_code).fetchone()


def current_shipment(cursor, config, order_code=None, shipment_id=None, tracking=None, *, for_update=False):
    """Reserve the order before a cancellation or manual transition. Reads share locks."""
    if for_update:
        lock_order_before_shipment(cursor, order_code)
    hints = "UPDLOCK, HOLDLOCK" if for_update else "HOLDLOCK"
    condition = "V.MA_VAN_DON = ?" if tracking else "V.MADH = ? AND V.MAVD = ?"
    params = (tracking,) if tracking else (order_code, shipment_id)
    cursor.execute(f"""
        SELECT V.MADH, V.MAVD, V.MA_VAN_DON, G.MA_YEU_CAU, V.TRANGTHAI, D.TRANGTHAI, G.TRANGTHAI_GHN,
               CAST(CASE WHEN ? = 'staging' AND {MANUAL_EVENT} THEN 1 ELSE 0 END AS BIT)
        FROM dbo.DON_HANG_ONLINE D WITH ({hints})
        JOIN dbo.GHN_DON_HANG H ON D.MADH = H.MADH
        JOIN dbo.VAN_DON V WITH ({hints}) ON V.MADH = D.MADH
        JOIN dbo.GHN_VAN_DON G ON G.MAVD = V.MAVD
        WHERE H.SHOP_ID = ? AND dbo.fn_MoiTruongGHN() = ? AND {condition}
          AND NOT EXISTS (SELECT 1 FROM dbo.VAN_DON N WHERE N.MADH = V.MADH AND N.MAVD > V.MAVD);
    """, config.environment, MANUAL_LOCATION, config.shop_id, config.environment, *params)
    row = cursor.fetchone()
    if not row and not tracking:
        raise HTTPException(404, "Không tìm thấy vận đơn GHN hiện hành của cửa hàng này.")
    return Shipment(*row) if row else None


def _printable_code(db, config, order_code, shipment_id):
    with transaction(db) as cursor:
        shipment = current_shipment(cursor, config, order_code, shipment_id)
        if shipment.order_status not in ("DANG_CHUAN_BI", "DANG_GIAO") or shipment.status != "CHO_LAY_HANG":
            raise HTTPException(409, "Chỉ in nhãn cho vận đơn đang chờ lấy hàng.")
        cursor.execute("SELECT MADH FROM dbo.YEU_CAU_HUY_DON WHERE MADH = ?;", order_code)
        if cursor.fetchone():
            raise HTTPException(409, "Đang chờ GHN xác nhận hủy đơn. Không thể in nhãn.")
    return shipment.code


def print_label(db, order_code, shipment_id):
    config = ghn.require_config()
    code = _printable_code(db, config, order_code, shipment_id)
    url = ghn.label_url(config, code)
    # Do not hand out a label if a cancellation started during the network call.
    if _printable_code(db, config, order_code, shipment_id) != code:
        raise HTTPException(409, "Mã vận đơn đã thay đổi. Hãy tải lại đơn trước khi in nhãn.")
    return url


def _carrier_state(config, shipment):
    return _parse_carrier_state(ghn.detail(config, shipment.code, shipment.client_code))


def _parse_carrier_state(data):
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
    return status, updated


def _apply_carrier_state(cursor, order_code, shipment_id, code, status, updated):
    cursor.execute("""
        EXEC dbo.sp_DongBoGHN ?, ?, ?, ?, ?, ?;
    """, order_code, shipment_id, code, status, updated, "GHN · " + MESSAGES[status])
    return bool(cursor.fetchone()[0])


def _record_carrier_state(db, config, shipment, status, updated):
    with transaction(db) as cursor:
        # The carrier read ran outside the transaction. Serialize with manual
        # updates until the procedure has applied (or rejected) the response.
        if config.environment == "staging":
            current = current_shipment(cursor, config, shipment.order_code, shipment.shipment_id, for_update=True)
            if current.manual:
                return {"updated": False}
        changed = _apply_carrier_state(cursor, shipment.order_code, shipment.shipment_id, shipment.code, status, updated)
    return {"updated": changed, "ghn_status": status}


def payment_and_cancellation(cursor, order_code):
    cursor.execute("""
        SELECT D.TRANGTHAI_THANH_TOAN, Y.MADH
        FROM dbo.DON_HANG_ONLINE D
        LEFT JOIN dbo.YEU_CAU_HUY_DON Y ON Y.MADH = D.MADH WHERE D.MADH = ?;
    """, order_code)
    return cursor.fetchone()


def _request_order_cancel(db, config, shipment, username, reason) -> bool | None:
    # Serialize competing managers and preserve the reason for callbacks or a delayed read.
    # The network call runs outside the SQL transaction.
    with transaction(db) as cursor:
        current = current_shipment(cursor, config, shipment.order_code, shipment.shipment_id, for_update=True)
        if current != shipment:
            raise HTTPException(409, "Vận đơn vừa thay đổi. Hãy kiểm tra lại trước khi hủy đơn.")
        payment, pending = payment_and_cancellation(cursor, shipment.order_code)
        if pending:
            raise HTTPException(409, "Đã ghi nhận yêu cầu hủy đơn. Hãy đồng bộ GHN để xem kết quả.")
        if payment not in ("THANH_CONG", "COD_CHO_THU"):
            raise HTTPException(409, "Cần đối soát thanh toán trước khi hủy đơn.")
        cursor.execute("INSERT dbo.YEU_CAU_HUY_DON (MADH, MANV, LY_DO) VALUES (?, ?, ?);",
                       shipment.order_code, username, reason)
    try:
        ghn.switch_status(config, shipment.code, "cancel")
    except HTTPException as exc:
        if isinstance(exc, ghn.SwitchRefused) or (isinstance(exc, ghn.RejectedRequest) and exc.client_rejection):
            with transaction(db) as cursor:
                cursor.execute("EXEC dbo.sp_BoYeuCauHuyDon ?, ?;", shipment.order_code, shipment.shipment_id)
            raise
        # No acknowledgement. Keep the durable intent even if the next GET fails
        # or still reports the pre-pickup state. Only reads may be retried.
        return None
    return True


def sync(db, config, *, order_code=None, shipment_id=None, tracking=None, action="sync", cancellation=None):
    with transaction(db) as cursor:
        shipment = current_shipment(cursor, config, order_code, shipment_id, tracking)
    if shipment and shipment.manual:
        if tracking:
            return {"updated": False}
        raise HTTPException(409, "Vận đơn đang được xử lý thủ công trên staging. Đã dừng đồng bộ GHN.")
    if (not shipment or shipment.status in {"GIAO_THANH_CONG", "DA_HOAN_VE"}
            or shipment.order_status not in {"DANG_CHUAN_BI", "DANG_GIAO"}):
        if action != "sync":
            raise HTTPException(409, "Vận đơn không còn được phép thay đổi.")
        return {"updated": False}
    if action == "cancel":
        if not cancellation or shipment.status != "CHO_LAY_HANG" or not ghn.can_cancel(shipment.carrier_status):
            raise HTTPException(409, "Chỉ hủy đơn trước khi GHN lấy hàng. Hãy đồng bộ lại vận đơn.")
    elif action != "sync" and action not in ghn.allowed_actions(shipment.carrier_status):
        raise HTTPException(409, "Trạng thái vận đơn chưa cho phép yêu cầu này. Hãy đồng bộ lại.")

    # Never trust a webhook payload or act on a stale admin view. Read the actual
    # shop, order and status before issuing any non-idempotent request.
    status, updated = _carrier_state(config, shipment)
    if action == "sync":
        return _record_carrier_state(db, config, shipment, status, updated)
    if status != shipment.carrier_status:
        _record_carrier_state(db, config, shipment, status, updated)
        raise HTTPException(409, "GHN đã đổi trạng thái. Chưa gửi yêu cầu. Hãy kiểm tra lại vận đơn.")
    if action == "cancel":
        accepted = _request_order_cancel(db, config, shipment, *cancellation)
    else:
        ghn.switch_status(config, shipment.code, action)
        accepted = True
    try:
        status, updated = _carrier_state(config, shipment)
    except HTTPException:
        return {"accepted": accepted, "updated": False, "pending_sync": True}
    result = _record_carrier_state(db, config, shipment, status, updated)
    if action == "cancel":
        if status == "cancel" and result["updated"]:
            accepted = True
        else:
            result["pending_sync"] = True
    return {"accepted": accepted, **result}
