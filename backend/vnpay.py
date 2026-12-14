"""Tạo và xác minh URL thanh toán VNPay theo API 2.1.0 / HMAC-SHA512."""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from zoneinfo import ZoneInfo


VN_PAY_SANDBOX_URL = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"


class VnpayConfigurationError(RuntimeError):
    pass


def configuration() -> dict:
    tmn_code = os.getenv("BOOKSTORE_VNPAY_TMN_CODE", "").strip()
    secret = os.getenv("BOOKSTORE_VNPAY_HASH_SECRET", "").strip()
    if not tmn_code or not secret:
        raise VnpayConfigurationError(
            "Chưa cấu hình BOOKSTORE_VNPAY_TMN_CODE và BOOKSTORE_VNPAY_HASH_SECRET."
        )
    return {
        "tmn_code": tmn_code,
        "secret": secret,
        "payment_url": os.getenv("BOOKSTORE_VNPAY_PAYMENT_URL", VN_PAY_SANDBOX_URL).strip(),
        "return_url": os.getenv("BOOKSTORE_VNPAY_RETURN_URL", "").strip(),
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
    if not received:
        return False
    unsigned = {
        str(key): str(value)
        for key, value in params.items()
        if key not in {"vnp_SecureHash", "vnp_SecureHashType"}
    }
    expected = sign(unsigned, secret)
    return hmac.compare_digest(received, expected)


def build_payment_url(
    transaction_ref: int,
    amount: Decimal,
    order_code: str,
    client_ip: str,
    *,
    now: datetime | None = None,
) -> str:
    cfg = configuration()
    return_url = cfg["return_url"]
    if not return_url.startswith("https://"):
        raise VnpayConfigurationError("BOOKSTORE_VNPAY_RETURN_URL phải là URL HTTPS công khai.")

    try:
        amount_decimal = Decimal(amount)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Số tiền thanh toán không hợp lệ.") from exc
    if not amount_decimal.is_finite() or amount_decimal <= 0:
        raise ValueError("Số tiền thanh toán phải lớn hơn 0.")
    amount_minor = int((amount_decimal * 100).to_integral_value())
    if Decimal(amount_minor) != amount_decimal * 100:
        raise ValueError("VNPay chỉ nhận số tiền VND có tối đa hai chữ số thập phân.")

    timezone = ZoneInfo("Asia/Ho_Chi_Minh")
    local_now = now or datetime.now(timezone)
    if local_now.tzinfo is None:
        local_now = local_now.replace(tzinfo=timezone)
    local_now = local_now.astimezone(timezone)
    expires = local_now + timedelta(minutes=15)
    params = {
        "vnp_Version": "2.1.0",
        "vnp_Command": "pay",
        "vnp_TmnCode": cfg["tmn_code"],
        "vnp_Amount": str(amount_minor),
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": str(int(transaction_ref)),
        "vnp_OrderInfo": f"Thanh toan don hang {order_code}",
        "vnp_OrderType": "other",
        "vnp_Locale": "vn",
        "vnp_ReturnUrl": return_url,
        "vnp_IpAddr": (client_ip or "127.0.0.1")[:45],
        "vnp_CreateDate": local_now.strftime("%Y%m%d%H%M%S"),
        "vnp_ExpireDate": expires.strftime("%Y%m%d%H%M%S"),
    }
    query = _canonical_query(params)
    secure_hash = hmac.new(
        cfg["secret"].encode("utf-8"), query.encode("utf-8"), hashlib.sha512
    ).hexdigest()
    return f"{cfg['payment_url']}?{query}&vnp_SecureHash={secure_hash}"
