"""Tra cứu khách hàng và lịch sử mua hàng trong Admin."""
import json
import logging
from contextlib import contextmanager
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.online_time import vietnam_fields
from backend.routes.common import require_page
from core.sql_support import resolve_connection

router = APIRouter(prefix="/api/v1/customers", tags=["customers"])
logger = logging.getLogger(__name__)
PROFILE = ("code", "name", "phone", "email", "status", "from_counter", "tier", "orders",
           "spend", "last_purchase", "next_orders", "next_spend", "year")
PURCHASE = ("channel", "code", "created_at", "status", "payment", "total", "discount",
            "shipping", "refunded", "delivered_at", "annual_credit")


class CustomerSearch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    keyword: str = Field(default="", max_length=254)
    tier: int = Field(default=0, strict=True, ge=0, le=4)
    sort: Literal["recent", "name", "orders", "spend"] = "recent"
    offset: int = Field(default=0, strict=True, ge=0, le=100000000)
    limit: int = Field(default=20, strict=True, ge=1, le=50)


@contextmanager
def customer_cursor(context, response):
    require_page(context, "customers")
    user = context.principal.get("user") or {}
    if str(user.get("username", "")).casefold() != "admin" and user.get("role") != "Quản lý":
        raise HTTPException(403, "Chỉ Quản lý hoặc Admin được xem danh sách khách hàng.")
    response.headers["Cache-Control"] = "private, no-store"
    cursor = resolve_connection(context.db).cursor()
    try:
        yield cursor
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Lỗi đọc dữ liệu khách hàng")
        raise HTTPException(500, "Chưa thể tải dữ liệu khách hàng. Hãy thử lại.") from exc
    finally:
        cursor.close()


# Dùng thân yêu cầu để không ghi email và số điện thoại vào URL tìm kiếm.
@router.post("/search")
def search(payload: CustomerSearch, response: Response,
           context: AuthenticatedContext = Depends(get_authenticated_context)):
    with customer_cursor(context, response) as cursor:
        cursor.execute("EXEC dbo.sp_DanhSachKhachHang ?,?,?,?,?", payload.keyword, payload.tier,
                       payload.sort, payload.offset, payload.limit)
        rows = cursor.fetchall()
        return {"items": [vietnam_fields(dict(zip(PROFILE, row)), "last_purchase") for row in rows], "total": rows[0][-1] if rows else 0}


@router.get("/{code}/purchases")
def purchases(
    response: Response,
    code: str = Path(min_length=1, max_length=20),
    channel: Literal["all", "online", "pos"] = "all",
    credited: bool = False,
    offset: int = Query(default=0, ge=0, le=100000000),
    limit: int = Query(default=10, ge=1, le=50),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    with customer_cursor(context, response) as cursor:
        cursor.execute("EXEC dbo.sp_LichSuMuaHangKhach ?,?,?,?,?", code, channel, credited, offset, limit)
        row = cursor.fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy khách hàng.")
        profile = vietnam_fields(dict(zip(PROFILE, row)), "last_purchase")
        if not cursor.nextset():
            raise RuntimeError("Thiếu tập kết quả lịch sử mua hàng")
        rows = cursor.fetchall()
        return {
            "customer": profile, "total": rows[0][-2] if rows else 0,
            "items": [{**vietnam_fields(dict(zip(PURCHASE, item)), "created_at", "delivered_at"),
                       "lines": json.loads(item[-1])} for item in rows],
        }
