"""API nhà cung cấp; giữ quyền và trạng thái theo nghiệp vụ Desktop/SQL Server."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page, service_error
from core.nha_cung_cap.repository import NhaCungCapRepository
from core.nha_cung_cap.service import NhaCungCapService

logger = logging.getLogger("bookstore.web.suppliers")
router = APIRouter(prefix="/api/v1/suppliers", tags=["suppliers"])


class SupplierWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=15)
    address: str | None = Field(default=None, max_length=255)
    tax: str | None = Field(default=None, max_length=20)


class SupplierStatusWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    inactive: bool


def _service(context: AuthenticatedContext) -> NhaCungCapService:
    return NhaCungCapService(NhaCungCapRepository(context.db))


def _can_manage(context: AuthenticatedContext) -> bool:
    username = str(context.principal.get("user", {}).get("username") or "").strip()
    role = str(context.principal.get("user", {}).get("role") or "").strip().casefold()
    return username.casefold() == "admin" or role in {"quản trị hệ thống", "quản lý"}


def _require_supplier_manager(context: AuthenticatedContext) -> None:
    require_page(context, "suppliers")
    if not _can_manage(context):
        raise HTTPException(status_code=403, detail="Chỉ Quản lý/Admin được quản lý nhà cung cấp.")


def _supplier(row) -> dict:
    return {
        "mancc": row[0],
        "tenncc": row[1],
        "sdt": row[2],
        "diachi": row[3],
        "mst": row[4],
        "is_deleted": bool(row[5]),
    }


@router.get("/permissions")
def supplier_permissions(
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "suppliers")
    return {"can_manage": _can_manage(context)}


@router.get("/next-code")
def next_supplier_code(
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_supplier_manager(context)
    try:
        return {"code": _service(context).preview_next_code()}
    except Exception as exc:
        logger.exception("Không thể sinh mã nhà cung cấp dự kiến")
        raise service_error(exc) from exc


@router.get("")
def list_suppliers(
    keyword: str = Query(default="", max_length=200),
    show_inactive: bool = False,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "suppliers")
    try:
        rows = _service(context).list_suppliers(keyword, show_inactive)
        return {
            "items": [_supplier(row) for row in rows],
            "keyword": keyword.strip(),
            "show_inactive": show_inactive,
            "permissions": {"can_manage": _can_manage(context)},
        }
    except Exception as exc:
        logger.exception("Không thể tải danh sách nhà cung cấp")
        raise service_error(exc) from exc


@router.get("/{supplier_code}")
def get_supplier(
    supplier_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "suppliers")
    try:
        row = _service(context).get_supplier(supplier_code)
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhà cung cấp.")
        return {"item": _supplier(row), "permissions": {"can_manage": _can_manage(context)}}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể tải nhà cung cấp %s", supplier_code)
        raise service_error(exc) from exc


@router.post("", status_code=201)
def create_supplier(
    payload: SupplierWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_supplier_manager(context)
    try:
        code = _service(context).save_supplier(payload.model_dump(), supplier_code=None)
        return {"created": True, "supplier_code": code}
    except Exception as exc:
        logger.exception("Không thể thêm nhà cung cấp")
        raise service_error(exc) from exc


@router.put("/{supplier_code}")
def update_supplier(
    supplier_code: str,
    payload: SupplierWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_supplier_manager(context)
    try:
        service = _service(context)
        current = service.get_supplier(supplier_code)
        if current is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhà cung cấp.")
        if bool(current[5]):
            raise HTTPException(status_code=409, detail="Nhà cung cấp đã ngừng hoạt động; hãy kích hoạt lại trước khi chỉnh sửa.")
        code = service.save_supplier(payload.model_dump(), supplier_code=supplier_code)
        return {"updated": True, "supplier_code": code}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể cập nhật nhà cung cấp %s", supplier_code)
        raise service_error(exc) from exc


@router.patch("/{supplier_code}/status")
def update_supplier_status(
    supplier_code: str,
    payload: SupplierStatusWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_supplier_manager(context)
    try:
        service = _service(context)
        current = service.get_supplier(supplier_code)
        if current is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhà cung cấp.")
        if bool(current[5]) == payload.inactive:
            raise HTTPException(status_code=409, detail="Trạng thái nhà cung cấp không thay đổi.")
        changed = service.set_supplier_status(supplier_code, payload.inactive)
        if not changed:
            raise HTTPException(status_code=409, detail="Trạng thái đã được thay đổi bởi một thao tác khác. Vui lòng tải lại dữ liệu.")
        return {"updated": True, "mancc": supplier_code, "is_deleted": payload.inactive}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể thay đổi trạng thái nhà cung cấp %s", supplier_code)
        raise service_error(exc) from exc
