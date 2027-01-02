"""Ký PAY 2.1.0, Merchant Hosted QR 2.1.1 và xác minh IPN VNPAY."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode, urlsplit

from backend.online_time import as_vietnam_time, vietnam_now

VN_PAY_SANDBOX_URL = "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html"


POS_REFERENCE = re.compile(r"POS[A-F0-9]{20}")


def order_info(reference: int | str, order_code: str) -> str:
    if POS_REFERENCE.fullmatch(str(reference)):
        return f"Thanh toan tai quay {reference}"
    return f"Thanh toan don hang {order_code}"


class VnpayConfigurationError(RuntimeError):
    pass


def _require_http_or_https_url(variable: str, value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme.casefold() not in {"http", "https"} or not parsed.hostname:
        raise VnpayConfigurationError(
            f"{variable} phải là URL HTTP/HTTPS công khai có hostname hợp lệ."
        )
    if parsed.username or parsed.password:
        raise VnpayConfigurationError(f"{variable} không được chứa thông tin đăng nhập trong URL.")
    return value


def _require_https_url(variable: str, value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme.casefold() != "https" or not parsed.hostname:
        raise VnpayConfigurationError(
            f"{variable} phải là URL HTTPS có hostname và chứng chỉ SSL hợp lệ."
        )
    if parsed.username or parsed.password:
        raise VnpayConfigurationError(f"{variable} không được chứa thông tin đăng nhập trong URL.")
    return value


def configuration() -> dict:
    tmn_code = os.getenv("BOOKSTORE_VNPAY_TMN_CODE", "").strip()
    secret = os.getenv("BOOKSTORE_VNPAY_HASH_SECRET", "").strip()
    if not tmn_code:
        raise VnpayConfigurationError("Thiếu BOOKSTORE_VNPAY_TMN_CODE trong file .env.")
    if not secret:
        raise VnpayConfigurationError("Thiếu BOOKSTORE_VNPAY_HASH_SECRET trong file .env.")

    payment_url = os.getenv("BOOKSTORE_VNPAY_PAYMENT_URL", "").strip() or VN_PAY_SANDBOX_URL
    return_url = os.getenv("BOOKSTORE_VNPAY_RETURN_URL", "").strip()
    ipn_url = os.getenv("BOOKSTORE_VNPAY_IPN_URL", "").strip()
    _require_https_url("BOOKSTORE_VNPAY_PAYMENT_URL", payment_url)
    # Return URL is a browser redirect/display endpoint. VNPay's PAY guide
    # explicitly requires SSL for IPN, not for the browser Return URL.
    _require_http_or_https_url("BOOKSTORE_VNPAY_RETURN_URL", return_url)
    _require_https_url("BOOKSTORE_VNPAY_IPN_URL", ipn_url)

    return {
        "tmn_code": tmn_code,
        "secret": secret,
        "payment_url": payment_url,
        "return_url": return_url,
        "ipn_url": ipn_url,
    }


def _canonical_query(params: dict[str, str]) -> str:
    return urlencode(sorted(params.items()))


def sign(params: dict[str, str], secret: str) -> str:
    query = _canonical_query(params)
    return hmac.new(
        secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha512
    ).hexdigest()


def verify_response(params: dict[str, str], secret: str) -> bool:
    received = str(params.get("vnp_SecureHash") or "").lower()
    if not re.fullmatch(r"[a-f0-9]{128}", received):
        return False
    unsigned = {
        str(key): str(value)
        for key, value in params.items()
        if key not in {"vnp_SecureHash", "vnp_SecureHashType"}
    }
    expected = sign(unsigned, secret)
    return hmac.compare_digest(received, expected)


def _payment_params(
    cfg: dict,
    transaction_ref: int | str,
    amount: Decimal,
    order_code: str,
    client_ip: str,
    *,
    now: datetime | None = None,
    hold_until: datetime | None = None,
) -> dict[str, str]:
    return_url = cfg["return_url"]

    try:
        amount_decimal = Decimal(amount)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Số tiền thanh toán không hợp lệ.") from exc
    if not amount_decimal.is_finite() or amount_decimal <= 0:
        raise ValueError("Số tiền thanh toán phải lớn hơn 0.")
    amount_minor = int((amount_decimal * 100).to_integral_value())
    if Decimal(amount_minor) != amount_decimal * 100:
        raise ValueError("VNPay chỉ nhận số tiền VND có tối đa hai chữ số thập phân.")

    local_now = as_vietnam_time(now) if now is not None else vietnam_now()
    expires = local_now + timedelta(minutes=15)
    if hold_until is not None:
        expires = min(expires, as_vietnam_time(hold_until))
        if expires.replace(microsecond=0) <= local_now:
            raise ValueError("Liên kết thanh toán đã hết hạn giữ hàng.")
    reference = str(transaction_ref) if POS_REFERENCE.fullmatch(str(transaction_ref)) else str(int(transaction_ref))
    params = {
        "vnp_Version": "2.1.0",
        "vnp_Command": "pay",
        "vnp_TmnCode": cfg["tmn_code"],
        "vnp_Amount": str(amount_minor),
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": reference,
        "vnp_OrderInfo": order_info(reference, order_code),
        "vnp_OrderType": "other",
        "vnp_Locale": "vn",
        "vnp_ReturnUrl": return_url,
        "vnp_IpAddr": (client_ip or "127.0.0.1")[:45],
        "vnp_CreateDate": local_now.strftime("%Y%m%d%H%M%S"),
        "vnp_ExpireDate": expires.strftime("%Y%m%d%H%M%S"),
    }
    return params


def signed_query(params: dict[str, str], secret: str) -> str:
    return f"{_canonical_query(params)}&vnp_SecureHash={sign(params, secret)}"


def build_payment_url(
    transaction_ref: int,
    amount: Decimal,
    order_code: str,
    client_ip: str,
    *,
    now: datetime | None = None,
    hold_until: datetime | None = None,
) -> str:
    cfg = configuration()
    params = _payment_params(cfg, int(transaction_ref), amount, order_code, client_ip,
                             now=now, hold_until=hold_until)
    return f"{cfg['payment_url']}?{signed_query(params, cfg['secret'])}"


def pos_qr_query(cfg: dict, payment: dict, client_ip: str) -> str:
    """Merchant Hosted QR 2.1.1. Only sign an existing counter reservation."""
    ref = payment["reference"]
    if not POS_REFERENCE.fullmatch(ref):
        raise ValueError("Mã giao dịch tại quầy không hợp lệ.")
    params = _payment_params(cfg, ref, payment["amount"], ref, client_ip,
                             now=payment["created_at"], hold_until=payment["expires_at"])
    if len(params["vnp_Amount"]) > 12 or not params["vnp_Amount"].endswith("00"):
        raise ValueError("Số tiền VNPAY tại quầy không hợp lệ.")
    params.update(vnp_Command="genqr", vnp_Version="2.1.1")
    return signed_query(params, cfg["secret"])
