"""API quản lý chương trình khuyến mãi."""

import logging
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page, service_error
from core.khuyen_mai.repository import KhuyenMaiRepository
from core.khuyen_mai.service import KhuyenMaiService

logger = logging.getLogger("bookstore.web.promotions")
router = APIRouter(prefix="/api/v1/promotions", tags=["promotions"])


class PromotionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    discount_rate: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    start_at: datetime
    end_at: datetime


class PromotionRename(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)


class PromotionStatusWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    inactive: bool


def _service(context: AuthenticatedContext) -> KhuyenMaiService:
    return KhuyenMaiService(KhuyenMaiRepository(context.db))


def _can_manage(context: AuthenticatedContext) -> bool:
    user = context.principal.get("user") or {}
    username = str(user.get("username") or "").strip()
    role = str(user.get("role") or "").strip().casefold()
    return username.casefold() == "admin" or role in {"quản trị hệ thống", "quản lý"}


def _require_promotion_manager(context: AuthenticatedContext) -> None:
    require_page(context, "promotions")
    if not _can_manage(context):
        raise HTTPException(status_code=403, detail="Chỉ Admin/Quản lý được quản lý khuyến mãi.")


def _promotion(row) -> dict:
    is_deleted = bool(row[5])
    return {
        "makm": str(row[0]),
        "tenkm": str(row[1]),
        "tylegiam": row[2],
        "ngaybd": row[3],
        "ngaykt": row[4],
        "is_deleted": is_deleted,
        "trangthai": "Ngừng áp dụng" if is_deleted else str(row[6] or ""),
    }


@router.get("/permissions")
def promotion_permissions(
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "promotions")
    return {"can_manage": _can_manage(context)}


@router.get("/next-code")
def next_promotion_code(
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_promotion_manager(context)
    try:
        return {"code": _service(context).preview_next_code()}
    except Exception as exc:
        logger.exception("Không thể sinh mã khuyến mãi dự kiến")
        raise service_error(exc) from exc


@router.get("")
def list_promotions(
    keyword: str = Query(default="", max_length=200),
    show_inactive: bool = False,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "promotions")
    try:
        rows = _service(context).list_promotions(keyword, show_inactive)
        return {
            "items": [_promotion(row) for row in rows],
            "keyword": keyword.strip(),
            "show_inactive": show_inactive,
            "permissions": {"can_manage": _can_manage(context)},
        }
    except Exception as exc:
        logger.exception("Không thể tải danh sách khuyến mãi")
        raise service_error(exc) from exc


@router.get("/{promotion_code}")
def get_promotion(
    promotion_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "promotions")
    try:
        row = _service(context).get_promotion(promotion_code)
        return {
            "item": _promotion(row),
            "permissions": {"can_manage": _can_manage(context)},
        }
    except Exception as exc:
        logger.exception("Không thể tải khuyến mãi %s", promotion_code)
        raise service_error(exc) from exc


@router.post("", status_code=201)
def create_promotion(
    payload: PromotionCreate,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_promotion_manager(context)
    try:
        code = _service(context).create_promotion(payload.model_dump(), can_manage=True)
        return {"created": True, "makm": code}
    except Exception as exc:
        logger.exception("Không thể tạo khuyến mãi")
        raise service_error(exc) from exc


@router.patch("/{promotion_code}/name")
def rename_promotion(
    promotion_code: str,
    payload: PromotionRename,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_promotion_manager(context)
    try:
        service = _service(context)
        current = service.get_promotion(promotion_code)
        if bool(current[5]):
            raise HTTPException(status_code=409, detail="Khuyến mãi đã ngừng áp dụng; không thể đổi tên.")
        code = service.rename_promotion(promotion_code, payload.name, can_manage=True)
        return {"updated": True, "makm": code}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể đổi tên khuyến mãi %s", promotion_code)
        raise service_error(exc) from exc


@router.patch("/{promotion_code}/status")
def update_promotion_status(
    promotion_code: str,
    payload: PromotionStatusWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_promotion_manager(context)
    if not payload.inactive:
        raise HTTPException(status_code=422, detail="Không hỗ trợ kích hoạt lại khuyến mãi đã ngừng áp dụng.")
    try:
        service = _service(context)
        current = service.get_promotion(promotion_code)
        if bool(current[5]):
            raise HTTPException(status_code=409, detail="Khuyến mãi đã ngừng áp dụng.")
        code = service.soft_delete_promotion(promotion_code, can_manage=True)
        return {"updated": True, "makm": code, "is_deleted": True}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể ngừng khuyến mãi %s", promotion_code)
        raise service_error(exc) from exc
