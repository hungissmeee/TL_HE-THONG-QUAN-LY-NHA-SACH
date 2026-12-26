"""API quản lý chương trình khuyến mãi."""

import logging
from typing import Annotated, Literal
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


class VoucherItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    product_code: str = Field(min_length=1, max_length=20)
    kind: Literal["percent", "amount"]
    value: Decimal = Field(gt=0, max_digits=15, decimal_places=2)


class VoucherSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[VoucherItem] = Field(min_length=1, max_length=10000)


class PromotionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    discount_rate: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    start_at: datetime
    end_at: datetime
    scope: Literal["pos", "both", "shop", "items", "shipping", "flash", "direct"] = "pos"
    member_tiers: list[Annotated[int, Field(ge=1, le=4, strict=True)]] = Field(default_factory=list, max_length=4)
    minimum_tier: int = Field(default=0, ge=0, le=3, strict=True)
    minimum_subtotal: int = Field(default=0, ge=0, le=9_999_999_999_999, strict=True)
    max_discount: int = Field(default=0, ge=0, le=9_999_999_999_999, strict=True)
    usage_limit: int = Field(default=0, ge=0, le=2_147_483_647, strict=True)
    budget: int = Field(default=0, ge=0, le=9_999_999_999_999, strict=True)
    per_account_limit: int = Field(default=0, ge=0, le=2_147_483_647, strict=True)
    minimum_quantity: int = Field(default=0, ge=0, le=2_147_483_647, strict=True)
    is_public: bool = Field(default=False, strict=True)
    require_bundle: bool = Field(default=False, strict=True)
    voucher_code: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,32}$")
    items: list[VoucherItem] = Field(default_factory=list, max_length=10000)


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
    status = "Ngừng áp dụng" if is_deleted else str(row[6] or "")
    limit, budget, count, committed = row[11:15] if len(row) >= 15 else (0, 0, 0, 0)
    if status == "Đang áp dụng":
        if limit and count >= limit:
            status = "Hết lượt"
        elif budget and committed >= budget:
            status = "Hết ngân sách"
    return {
        "makm": str(row[0]),
        "used": bool(row[9]) if len(row) > 9 else False,
        "minimum_tier": row[19] if len(row) > 19 else 0,
        "member_tiers": [i for i in (1, 2, 3, 4) if len(row) > 20 and row[20] & (1 << (i-1))],
        "scope": row[7] if len(row) > 7 else "pos",
        "minimum_subtotal": row[8] if len(row) > 8 else 0,
        "max_discount": row[10] if len(row) > 10 else 0,
        "usage_limit": limit,
        "budget": budget,
        "usage_count": count,
        "discount_committed": int(committed),
        "per_account_limit": row[15] if len(row) > 15 else 0,
        "is_public": bool(row[16]) if len(row) > 16 else False,
        "minimum_quantity": row[17] if len(row) > 17 else 0,
        "require_bundle": bool(row[18]) if len(row) > 18 else False,
        "remaining_budget": max(0, budget - int(committed)) if budget else None,
        "overspend": max(0, int(committed) - budget) if budget else 0,
        "tenkm": str(row[1]),
        "tylegiam": row[2],
        "ngaybd": row[3],
        "ngaykt": row[4],
        "is_deleted": is_deleted,
        "trangthai": status,
    }


@router.get("/permissions")
def promotion_permissions(
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "promotions")
    return {"can_manage": _can_manage(context)}


@router.get("")
def list_promotions(
    keyword: str = Query(default="", max_length=200),
    show_inactive: bool = True,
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


@router.get("/voucher/products")
def voucher_products(context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_promotion_manager(context)
    return {"items": KhuyenMaiRepository(context.db).voucher_products()}


def _check_editable(row):
    if row[5]:
        raise HTTPException(409, "Khuyến mãi đã ngừng áp dụng.")
    if len(row) > 9 and row[9]:
        raise HTTPException(409, "Đã có chứng từ. Chỉ được đổi tên và điều chỉnh mặt hàng chưa dùng mã.")


def _edit_error(exc):
    # A sale may commit between the detail request and the write.
    if "52614" in str(exc):
        return HTTPException(409, "Mặt hàng đã gắn mã giảm giá tự động, ngừng bán hoặc mức giảm không hợp lệ. Hãy kiểm tra lại.")
    if "52604" in str(exc):
        return HTTPException(409, "Mã khuyến mãi đã được sử dụng. Hãy chọn mã khác.")
    if "52612" in str(exc):
        return HTTPException(422, "Bộ sách phải có ít nhất hai mặt hàng.")
    if "52610" in str(exc) or "52611" in str(exc):
        return HTTPException(409, "Đã có chứng từ mới. Mở lại khuyến mãi để xem các điều kiện và mặt hàng bị khóa.")
    return service_error(exc)


@router.put("/{promotion_code}")
def edit_promotion(promotion_code: str, payload: PromotionCreate,
                   context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_promotion_manager(context)
    try:
        service = _service(context)
        _check_editable(service.get_promotion(promotion_code))
        code = service.update_promotion(promotion_code, payload.model_dump(), can_manage=True)
        return {"updated": True, "makm": code}
    except HTTPException:
        raise
    except Exception as exc:
        raise _edit_error(exc) from exc


@router.patch("/{promotion_code}/items")
def update_voucher_items(promotion_code: str, payload: VoucherSelection,
                         context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_promotion_manager(context)
    try:
        _service(context).update_voucher_items(promotion_code, payload.model_dump()["items"])
        return {"updated": True}
    except Exception as exc:
        raise _edit_error(exc) from exc


@router.get("/{promotion_code}")
def get_promotion(
    promotion_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "promotions")
    try:
        row = _service(context).get_promotion(promotion_code)
        item = _promotion(row)
        if item["scope"] == "items" and _can_manage(context):
            item["items"] = KhuyenMaiRepository(context.db).voucher_items(promotion_code)
        if item["scope"] in ("flash", "direct") and _can_manage(context):
            item["items"] = KhuyenMaiRepository(context.db).product_offers(promotion_code)
        return {
            "item": item,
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
        raise _edit_error(exc) from exc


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
        if len(current) <= 7 or current[7] not in ("flash", "direct") or current[5]:
            _check_editable(current)
        code = service.soft_delete_promotion(promotion_code, can_manage=True)
        return {"updated": True, "makm": code, "is_deleted": True}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể ngừng khuyến mãi %s", promotion_code)
        raise _edit_error(exc) from exc
