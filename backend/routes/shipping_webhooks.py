"""Signed, provider-neutral shipment status callbacks."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import time
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from starlette.concurrency import run_in_threadpool

logger = logging.getLogger("bookstore.web.shipping_webhooks")
router = APIRouter(prefix="/api/v1/webhooks/shipping", tags=["shipping-webhooks"])

MAX_WEBHOOK_BODY_BYTES = 16 * 1024
DEFAULT_TIMESTAMP_TOLERANCE_SECONDS = 300
PROVIDER_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
EVENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
SIGNATURE_PATTERN = re.compile(r"^sha256=([0-9a-fA-F]{64})$")


class ShippingWebhookPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tracking_code: str = Field(min_length=1, max_length=100)
    status: Literal[
        "DA_LAY_HANG",
        "DANG_LUU_KHO",
        "DANG_GIAO",
        "GIAO_THANH_CONG",
        "GIAO_THAT_BAI",
        "DA_HOAN_VE",
    ]
    description: str | None = Field(default=None, max_length=500)
    location: str | None = Field(default=None, max_length=255)

    @field_validator("tracking_code")
    @classmethod
    def normalize_tracking_code(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Mã vận đơn không được để trống.")
        return value

    @field_validator("description", "location")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


def _verify_signature(
    *,
    raw_body: bytes,
    timestamp: str | None,
    event_id: str | None,
    signature: str | None,
    secret: str,
    now: int | None = None,
) -> bool:
    if not timestamp or len(timestamp) > 12 or not timestamp.isascii() or not timestamp.isdigit():
        return False
    if not event_id or not EVENT_ID_PATTERN.fullmatch(event_id):
        return False
    if not signature:
        return False
    match = SIGNATURE_PATTERN.fullmatch(signature)
    if match is None:
        return False

    timestamp_value = int(timestamp)
    current_time = int(time.time()) if now is None else now
    if abs(current_time - timestamp_value) > DEFAULT_TIMESTAMP_TOLERANCE_SECONDS:
        return False

    signed_content = timestamp.encode("ascii") + b"." + event_id.encode("ascii") + b"." + raw_body
    expected = hmac.new(
        secret.encode("utf-8"),
        signed_content,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(match.group(1).casefold(), expected)


def _apply_webhook(
    connection_factory,
    *,
    provider_code: str,
    carrier_name: str,
    event_id: str,
    payload: ShippingWebhookPayload,
    payload_hash: str,
) -> dict:
    connection = None
    cursor = None
    try:
        connection = connection_factory()
        cursor = connection.cursor()
        cursor.execute(
            """
            EXEC dbo.sp_BookHub_ApDungWebhookVanDon
                ?, ?, ?, ?, ?, ?, ?, ?;
            """,
            provider_code,
            carrier_name,
            event_id,
            payload.tracking_code,
            payload.status,
            payload.description,
            payload.location,
            payload_hash,
        )
        row = cursor.fetchone()
        if row is None:
            raise RuntimeError("Stored procedure returned no result.")
        connection.commit()
        outcome = str(row[0])
        return {
            "accepted": outcome in {"UPDATED", "NO_CHANGE", "DUPLICATE"},
            "duplicate": outcome == "DUPLICATE",
            "applied": outcome == "UPDATED",
            "outcome": outcome,
            "order_code": row[1],
            "shipment_id": int(row[2]) if row[2] is not None else None,
            "previous_status": row[3],
            "status": row[4],
            "order_status": row[5],
        }
    except Exception:
        if connection is not None:
            try:
                connection.rollback()
            except Exception:
                logger.exception("Không thể rollback xử lý webhook vận đơn")
        raise
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                logger.exception("Không thể đóng cursor webhook vận đơn")
        if connection is not None:
            try:
                connection.close()
            except Exception:
                logger.exception("Không thể đóng kết nối webhook vận đơn")


@router.post("/{provider}")
async def receive_shipping_webhook(
    provider: str,
    request: Request,
    x_bookhub_timestamp: str | None = Header(default=None, alias="X-BookHub-Timestamp"),
    x_bookhub_event_id: str | None = Header(default=None, alias="X-BookHub-Event-Id"),
    x_bookhub_signature: str | None = Header(default=None, alias="X-BookHub-Signature"),
):
    configured_provider = os.getenv("BOOKSTORE_SHIPPING_WEBHOOK_PROVIDER", "").strip().casefold()
    carrier_name = os.getenv("BOOKSTORE_SHIPPING_WEBHOOK_CARRIER_NAME", "").strip()
    secret = os.getenv("BOOKSTORE_SHIPPING_WEBHOOK_SECRET", "")

    if (
        not configured_provider
        or not carrier_name
        or len(secret.encode("utf-8")) < 32
        or not PROVIDER_PATTERN.fullmatch(configured_provider)
    ):
        raise HTTPException(
            status_code=503,
            detail="Webhook vận chuyển chưa được cấu hình đầy đủ.",
        )
    if provider.casefold() != configured_provider:
        raise HTTPException(status_code=404, detail="Không tìm thấy webhook.")
    if len(carrier_name) > 100:
        raise HTTPException(status_code=503, detail="Tên đơn vị vận chuyển cấu hình không hợp lệ.")

    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_WEBHOOK_BODY_BYTES:
                raise HTTPException(status_code=413, detail="Dữ liệu webhook vượt quá giới hạn.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Content-Length không hợp lệ.") from exc

    raw_body = await request.body()
    if len(raw_body) > MAX_WEBHOOK_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Dữ liệu webhook vượt quá giới hạn.")

    if not _verify_signature(
        raw_body=raw_body,
        timestamp=x_bookhub_timestamp,
        event_id=x_bookhub_event_id,
        signature=x_bookhub_signature,
        secret=secret,
    ):
        raise HTTPException(status_code=401, detail="Chữ ký webhook không hợp lệ hoặc đã hết hạn.")

    try:
        payload = ShippingWebhookPayload.model_validate_json(raw_body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Nội dung webhook không đúng định dạng chuẩn.") from exc

    connection_factory = request.app.state.online_db_factory
    try:
        result = await run_in_threadpool(
            _apply_webhook,
            connection_factory,
            provider_code=configured_provider,
            carrier_name=carrier_name,
            event_id=x_bookhub_event_id,
            payload=payload,
            payload_hash=hashlib.sha256(raw_body).hexdigest(),
        )
    except Exception as exc:
        logger.exception(
            "Không thể xử lý webhook vận đơn provider=%s event_id=%s",
            configured_provider,
            x_bookhub_event_id,
        )
        raise HTTPException(
            status_code=503,
            detail="Không thể xử lý cập nhật vận đơn lúc này.",
        ) from exc

    outcome = result["outcome"]
    if outcome == "NOT_FOUND":
        raise HTTPException(status_code=404, detail="Không tìm thấy mã vận đơn tương ứng.")
    if outcome in {"INVALID_TRANSITION", "ORDER_STATE_CONFLICT", "AMBIGUOUS", "EVENT_ID_CONFLICT"}:
        raise HTTPException(status_code=409, detail="Sự kiện không phù hợp với trạng thái vận đơn hiện tại.")
    if outcome not in {"UPDATED", "NO_CHANGE", "DUPLICATE"}:
        raise HTTPException(status_code=503, detail="Không thể xác nhận kết quả webhook.")

    return result
