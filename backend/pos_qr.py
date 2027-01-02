"""Merchant Hosted QR for an authorized, already reserved POS payment."""
import json
import os
import re
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

from backend import vnpay
from backend.online_database import connect_online_database
from backend.online_time import as_vietnam_time, vietnam_now


def enabled() -> bool:
    return os.getenv("BOOKSTORE_POS_VNPAY_GENQR", "").strip() == "1"


def _store(reference: str, action: str, content: str | None = None) -> dict:
    # Only the service principal can publish a QR. Release the transaction
    # before contacting VNPAY so that cancellation and IPN remain independent.
    with closing(connect_online_database()) as connection:
        row = connection.execute("EXEC dbo.sp_QrVnpayQuay ?,?,?", reference, action, content).fetchone()
        connection.commit()
    if not row:
        return {"state": "closed"}
    return {"state": row[0], "content": row[1] if row[0] == "ready" else None}


def _read_content(response) -> str | None:
    if response.status != 200 or response.headers.get_content_type() != "application/json":
        return None
    raw = response.read(8193)
    if len(raw) > 8192:
        return None
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("code") != "00":
        return None
    content = data.get("qrcontent")
    if (isinstance(content, str) and re.fullmatch(r"[ -~]{160,200}", content) and content.strip()
            and not content.lstrip().lower().startswith(("http:", "https:", "data:", "javascript:"))):
        return content
    return None


def generate(payment: dict, client_ip: str) -> dict:
    if (not enabled() or payment["status"] != "CHO_THANH_TOAN"
            or as_vietnam_time(payment["expires_at"]).replace(microsecond=0) <= vietnam_now()):
        return {"state": "closed"}
    cfg = vnpay.configuration()
    endpoint = urlsplit(cfg["payment_url"])
    if endpoint.query or endpoint.fragment or endpoint.path != "/paymentv2/vpcpay.html":
        return {"state": "error"}
    query = vnpay.pos_qr_query(cfg, payment, client_ip)
    reference = payment["reference"]
    result = _store(reference, "claim")
    if result["state"] != "claimed":
        return result

    # No redirects or HTTP client logging of signed URLs. Only a failure
    # before sending any request permits retrying GenQR on this reference.
    with closing(HTTPSConnection(endpoint.hostname, endpoint.port, timeout=6)) as gateway:
        try:
            gateway.connect()
        except OSError:
            _store(reference, "unsent")
            return {"state": "retry"}
        try:
            gateway.request("GET", endpoint.path + "?" + query, headers={
                "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json",
            })
            content = _read_content(gateway.getresponse())
        except (OSError, HTTPException, ValueError, RecursionError):
            content = None
    return _store(reference, "finish", content)
