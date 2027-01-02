"""Thanh toán VNPAY cho quầy, dùng cùng terminal và IPN với Shop."""
import logging
import os
import re
from contextlib import closing
from decimal import Decimal
from urllib.parse import urlsplit

from fastapi import HTTPException
from fastapi.responses import HTMLResponse

from backend import pos_qr, vnpay
from backend.online_database import connect_online_database
from backend.online_time import as_vietnam_time, vietnam_now
from core.hoa_don.repository import HoaDonRepository

logger = logging.getLogger("bookstore.web.pos_payments")


TEST_REFERENCE = re.compile(r"POST[A-F0-9]{19}")


def mode() -> str:
    if os.getenv("BOOKSTORE_POS_VNPAY_ENABLED", "1").strip().lower() in {"0", "false", "off"}:
        return "disabled"
    if not os.getenv("BOOKSTORE_ONLINE_SQL_USER", "").strip() or not os.getenv("BOOKSTORE_ONLINE_SQL_PASSWORD"):
        return "disabled"
    if os.getenv("BOOKSTORE_POS_VNPAY_SIMULATE", "").strip() == "1":
        endpoint = os.getenv("BOOKSTORE_VNPAY_PAYMENT_URL", "").strip()
        if (not pos_qr.enabled() and os.getenv("BOOKSTORE_GHN_ENV") == "staging"
                and endpoint in ("", vnpay.VN_PAY_SANDBOX_URL, "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html")):
            return "simulation"
        return "disabled"
    if not pos_qr.enabled():
        return "disabled"
    try:
        cfg = vnpay.configuration()
    except vnpay.VnpayConfigurationError:
        return "disabled"
    host = urlsplit(cfg["payment_url"]).hostname or ""
    return "sandbox" if "sandbox" in host or "vnpaytest" in host else "live"


def payment_state(db, reference: str, *, cancel=False) -> dict:
    if not (vnpay.POS_REFERENCE.fullmatch(reference) or TEST_REFERENCE.fullmatch(reference)):
        raise HTTPException(404, "Mã giao dịch VNPAY tại quầy không hợp lệ.")
    rows = HoaDonRepository(db).payments(reference, cancel=cancel)
    if not rows:
        raise HTTPException(404, "Không tìm thấy giao dịch VNPAY tại quầy.")
    return rows[0]


def display(payment: dict) -> dict:
    current = mode()
    if (current == "simulation") != bool(TEST_REFERENCE.fullmatch(payment["reference"])):
        current = "disabled"
    return {**payment, "server_now": vietnam_now(), "created_at": as_vietnam_time(payment["created_at"]),
            "expires_at": as_vietnam_time(payment["expires_at"]), "mode": current}


def simulate(db, reference: str) -> dict:
    if mode() != "simulation" or not TEST_REFERENCE.fullmatch(reference):
        raise HTTPException(403, "Chỉ được xác nhận giao dịch mô phỏng trên staging.")
    payment = payment_state(db, reference)
    if payment["status"] == "CHO_THANH_TOAN":
        # The SQL procedure rechecks the environment and reservation under the
        # same lock as IPN. Neither amount nor transaction ID comes from staff.
        with closing(connect_online_database()) as connection:
            result = connection.execute("EXEC dbo.sp_IpnVnpayQuay ?,?,1,?",
                                        reference, payment["amount"], "TEST-" + reference).fetchval()
            connection.commit()
        payment = payment_state(db, reference)
        if result not in ("00", "02") and payment["status"] == "CHO_THANH_TOAN":
            raise HTTPException(409, "Không thể xác nhận giao dịch thử.")
    return display(payment)


def verified_ipn(connection, params: dict[str, str]) -> tuple[str, str]:
    """Chỉ gọi sau khi endpoint dùng chung đã kiểm tra chữ ký và terminal."""
    ref = params["vnp_TxnRef"]
    if params.get("vnp_OrderInfo") != vnpay.order_info(ref, ref):
        return "01", "Order information mismatch"
    amount = params.get("vnp_Amount", "")
    if not re.fullmatch(r"[0-9]{1,12}", amount):
        return "04", "Invalid amount"
    response, status = params.get("vnp_ResponseCode", ""), params.get("vnp_TransactionStatus", "")
    if not all(re.fullmatch(r"[0-9]{2}", code) for code in (response, status)):
        return "99", "Invalid payment status"
    success = response == status == "00"
    if not success and (status not in {"02", "11"} or response in {"00", "07"}):
        # An incomplete, reversed or suspicious payment must not unlock the
        # cart for another charge. Keep waiting for a definitive signed IPN.
        return "99", "Payment requires verification"
    transaction = params.get("vnp_TransactionNo", "") if success else None
    if success and (not re.fullmatch(r"[0-9]{1,32}", transaction) or not int(transaction)):
        return "99", "Invalid gateway transaction number"

    cursor = connection.cursor()
    try:
        cursor.execute("EXEC dbo.sp_IpnVnpayQuay @Ref=?, @SoTien=?, @ThanhCong=?, @MaGD=?;",
                       ref, Decimal(amount) / 100, success, transaction)
        code = cursor.fetchone()[0]
        connection.commit()
        messages = {"00": "Confirm Success", "01": "Order not found",
                    "02": "Order already confirmed", "04": "Invalid amount"}
        return code, messages.get(code, "Unknown error")
    except Exception:
        connection.rollback()
        logger.exception("Không thể ghi nhận IPN VNPAY tại quầy")
        return "99", "Unknown error"
    finally:
        cursor.close()


def browser_return(valid: bool, response: str, status: str) -> HTMLResponse:
    # Return chỉ hướng dẫn thu ngân. Chỉ IPN được ghi nhận thanh toán.
    auto_close = ""
    if not valid:
        message = "Không xác minh được kết quả. Hãy kiểm tra trạng thái giao dịch trong BookHub."
    elif response == status == "00":
        auto_close = "<script>setTimeout(() => window.close(), 2500)</script>"
        message = "VNPAY báo thành công. Quay về BookHub và chờ hóa đơn trước khi giao hàng."
    else:
        message = "Giao dịch chưa hoàn tất. Hãy kiểm tra giao dịch trong BookHub trước khi thu tiền lại."
    return HTMLResponse(f"""<!doctype html><html lang="vi"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <title>Thanh toán tại quầy</title><main style="max-width:30rem;margin:12vh auto;padding:1rem;
        font:1.1rem/1.6 system-ui;color:#153c35"><b>NHÀ SÁCH LẠC VIỆT</b>
        <h1>Thanh toán tại quầy</h1><p>{message}</p><p>Bạn có thể đóng trang này.</p></main>{auto_close}</html>""",
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
