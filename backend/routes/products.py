"""API sản phẩm; mọi quy tắc nghiệp vụ tiếp tục do core Service và SQL objects xử lý."""

from datetime import date
from decimal import Decimal
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page, service_error
from core.san_pham.repository import ProductHasStockError, SanPhamRepository
from core.san_pham.service import SanPhamService

logger = logging.getLogger("bookstore.web.products")
router = APIRouter(prefix="/api/v1/products", tags=["products"])


class ProductWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tensp: str = Field(min_length=1, max_length=150)
    dvt: str = Field(min_length=1, max_length=30)
    giaban: Decimal
    vat: Decimal = Decimal("0")
    barcode: str | None = Field(default=None, max_length=50)
    product_type: Literal["book", "other"]
    isbn: str | None = Field(default=None, max_length=20)
    namxb: int | None = Field(default=None, ge=0, le=9999)
    manxb: str | None = Field(default=None, max_length=20)
    authors: list[str] = Field(default_factory=list, max_length=100)
    genres: list[str] = Field(default_factory=list, max_length=100)
    ngaysx: date | None = None
    math: str | None = Field(default=None, max_length=20)


def _service(context: AuthenticatedContext) -> SanPhamService:
    return SanPhamService(SanPhamRepository(context.db))


def _json_product(product: dict | None) -> dict | None:
    if product is None:
        return None
    result = dict(product)
    for key in ("selected_author_codes", "selected_genre_codes"):
        if key in result:
            result[key] = sorted(result[key] or [])
    return result


@router.get("")
def list_products(
    keyword: str = Query(default="", max_length=200),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    try:
        return {"items": _service(context).list_products(keyword), "keyword": keyword.strip()}
    except Exception as exc:
        logger.exception("Không thể tải danh sách sản phẩm")
        raise service_error(exc) from exc


@router.get("/permissions")
def product_permissions(context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "products")
    try:
        return _service(context).get_permissions()
    except Exception as exc:
        logger.exception("Không thể đọc quyền sản phẩm")
        raise service_error(exc) from exc


@router.get("/next-code")
def next_product_code(context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "products")
    try:
        return {"code": _service(context).preview_next_product_code()}
    except Exception as exc:
        logger.exception("Không thể sinh mã sản phẩm dự kiến")
        raise service_error(exc) from exc


@router.get("/lookups")
def product_lookups(
    selected_publisher: str | None = None,
    selected_brand: str | None = None,
    selected_author_codes: list[str] = Query(default=[]),
    selected_genre_codes: list[str] = Query(default=[]),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    try:
        data = _service(context).get_lookup_data(
            selected_publisher=selected_publisher,
            selected_brand=selected_brand,
            selected_author_codes=selected_author_codes,
            selected_genre_codes=selected_genre_codes,
        )
        mappings = {
            "publishers": ("code", "name", "is_deleted"),
            "authors": ("code", "name", "is_deleted"),
            "genres": ("code", "name", "is_deleted"),
            "brands": ("code", "name", "is_deleted"),
        }
        result = {}
        for key, names in mappings.items():
            result[key] = [dict(zip(names, row)) for row in data.get(key, [])]
        return result
    except Exception as exc:
        logger.exception("Không thể tải dữ liệu tra cứu sản phẩm")
        raise service_error(exc) from exc


@router.get("/{product_code}/edit")
def get_product_for_edit(
    product_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    try:
        permissions = _service(context).get_permissions()
        if not permissions.get("can_edit"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền chỉnh sửa sản phẩm.")
        product = _service(context).get_product_for_edit(product_code)
        return {"item": _json_product(product), "permissions": permissions}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể tải sản phẩm để chỉnh sửa")
        raise service_error(exc) from exc


@router.get("/{product_code}")
def get_product_detail(
    product_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    try:
        product = _service(context).get_product_detail(product_code)
        if product is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm.")
        return {"item": product, "permissions": _service(context).get_permissions()}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể tải chi tiết sản phẩm")
        raise service_error(exc) from exc


@router.post("")
def create_product(
    payload: ProductWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    service = _service(context)
    try:
        permissions = service.get_permissions()
        if not permissions.get("can_add"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền thêm sản phẩm.")
        code = service.save_product(payload.model_dump(), product_code=None)
        return {"created": True, "product_code": code}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể thêm sản phẩm")
        raise service_error(exc) from exc


@router.put("/{product_code}")
def update_product(
    product_code: str,
    payload: ProductWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    service = _service(context)
    try:
        permissions = service.get_permissions()
        if not permissions.get("can_edit"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền chỉnh sửa sản phẩm.")
        code = service.save_product(payload.model_dump(), product_code=product_code)
        return {"updated": True, "product_code": code}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể cập nhật sản phẩm %s", product_code)
        raise service_error(exc) from exc


@router.delete("/{product_code}")
def delete_product(
    product_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    service = _service(context)
    try:
        permissions = service.get_permissions()
        if not permissions.get("can_delete"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền xóa sản phẩm.")
        name = service.soft_delete_product(product_code)
        return {"deleted": True, "product_code": product_code, "product_name": name}
    except ProductHasStockError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể xóa mềm sản phẩm %s", product_code)
        raise service_error(exc) from exc
