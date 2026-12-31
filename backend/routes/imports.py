"""API phiếu nhập kho dùng chung Service/Repository và Stored Procedure."""
import logging
from datetime import date
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from backend.app import AuthenticatedContext, get_authenticated_context
from backend.online_time import vietnam_fields
from backend.routes.common import require_page, service_error
from core.phieu_nhap.repository import PhieuNhapRepository
from core.phieu_nhap.service import PhieuNhapService

logger = logging.getLogger("bookstore.web.imports")
router = APIRouter(prefix="/api/v1/imports", tags=["imports"])

class ImportItemWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_code: str = Field(min_length=1, max_length=20)
    quantity: int = Field(strict=True, gt=0, le=999999)
    price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    vat: Decimal = Field(default=Decimal("0"), ge=0, le=100, max_digits=5, decimal_places=2)

class ImportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_code: str = Field(min_length=1, max_length=20)
    supplier_invoice: str | None = Field(default=None, max_length=50)
    import_type: Literal["Nhập mua", "Nhập bổ sung", "Nhập khác"]
    items: list[ImportItemWrite] = Field(min_length=1, max_length=500)

class ImportHeaderWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_code: str = Field(min_length=1, max_length=20)
    supplier_invoice: str | None = Field(default=None, max_length=50)

class ImportDetailsWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ImportItemWrite] = Field(min_length=1, max_length=500)

def _service(context: AuthenticatedContext) -> PhieuNhapService:
    return PhieuNhapService(PhieuNhapRepository(context.db))

def _identity(context: AuthenticatedContext):
    user = context.principal.get("user") or {}
    username = str(user.get("username") or "").strip()
    role = str(user.get("role") or "").strip()
    return username, role, username.casefold() == "admin"

def _can_create(context: AuthenticatedContext) -> bool:
    username, role, _ = _identity(context)
    return username.casefold() == "admin" or role.casefold() in {"quản trị hệ thống", "quản lý", "nhân viên kho"}

def _can_cancel(context: AuthenticatedContext) -> bool:
    username, role, _ = _identity(context)
    return username.casefold() == "admin" or role.casefold() in {"quản trị hệ thống", "quản lý"}

def _require_create(context: AuthenticatedContext) -> None:
    require_page(context, "imports")
    if not _can_create(context):
        raise HTTPException(status_code=403, detail="Tài khoản không có quyền lập phiếu nhập.")

def _require_cancel(context: AuthenticatedContext) -> None:
    require_page(context, "imports")
    if not _can_cancel(context):
        raise HTTPException(status_code=403, detail="Chỉ Quản lý/Admin được hủy phiếu nhập.")

def _json_row(row) -> dict:
    record = {"mapn": row[0], "ngaynhap": row[1], "manv": row[2], "tennv": row[3],
              "mancc": row[4], "tenncc": row[5], "loai": row[6], "shdncc": row[7],
              "total": row[8], "status": int(row[9] or 0)}
    return vietnam_fields(record, "ngaynhap")

def _detail_permissions(context: AuthenticatedContext, header: dict) -> dict:
    active = int(header.get("status") or 0) == 1
    can_edit_header = active and _can_create(context)
    history_safe = not bool(header.get("has_later_stock_movement")) and not bool(header.get("history_check_incomplete"))
    return {"can_edit_header": can_edit_header, "can_edit_details": can_edit_header and history_safe,
            "can_cancel": active and history_safe and _can_cancel(context),
            "has_later_stock_movement": bool(header.get("has_later_stock_movement")),
            "history_check_incomplete": bool(header.get("history_check_incomplete"))}

@router.get("/lookups")
def import_lookups(context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    try:
        service = _service(context)
        username, _, is_admin = _identity(context)
        return {"employee": service.get_employee(username, is_admin),
                "suppliers": [{"code": c, "name": n} for c, n in service.list_suppliers_for_import()],
                "products": service.list_products_for_import(),
                "import_types": ["Nhập mua", "Nhập bổ sung", "Nhập khác"]}
    except Exception as exc:
        logger.exception("Không thể tải dữ liệu lập phiếu nhập")
        raise service_error(exc) from exc

@router.get("")
def list_imports(start_date: date, end_date: date,
                 keyword: str = Query(default="", max_length=100),
                 context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "imports")
    try:
        rows = _service(context).list_imports(start_date, end_date, keyword)
        return {"items": [_json_row(row) for row in rows], "keyword": keyword.strip()}
    except Exception as exc:
        logger.exception("Không thể tải danh sách phiếu nhập")
        raise service_error(exc) from exc

@router.get("/{import_code}")
def get_import_detail(import_code: str, context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "imports")
    try:
        username, _, is_admin = _identity(context)
        data = _service(context).get_import_detail(import_code, username, is_admin)
        header = vietnam_fields(data["header"], "ngaynhap")
        items = []
        for item in data["items"]:
            row = dict(item)
            row["has_later_movement"] = bool(row.get("has_later_movement"))
            items.append(row)
        return {"header": header, "items": items, "permissions": _detail_permissions(context, header)}
    except Exception as exc:
        logger.exception("Không thể tải chi tiết phiếu nhập %s", import_code)
        raise service_error(exc) from exc

@router.post("", status_code=201)
def create_import(payload: ImportCreate, context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    try:
        username, _, is_admin = _identity(context)
        user = context.principal.get("user") or {}
        code = _service(context).create_import({
            "supplier_code": payload.supplier_code, "supplier_invoice": payload.supplier_invoice,
            "employee_code": user.get("employee_code") or (None if is_admin else username),
            "is_admin": is_admin, "import_type": payload.import_type,
            "items": [item.model_dump() for item in payload.items]})
        return {"created": True, "mapn": code}
    except Exception as exc:
        logger.exception("Không thể lập phiếu nhập")
        raise service_error(exc) from exc

@router.put("/{import_code}/header")
def update_import_header(import_code: str, payload: ImportHeaderWrite,
                         context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    try:
        username, role, is_admin = _identity(context)
        _service(context).update_import_header(import_code, payload.supplier_code, payload.supplier_invoice, username, role, is_admin)
        return {"updated": True, "mapn": import_code}
    except Exception as exc:
        logger.exception("Không thể sửa thông tin chung phiếu nhập %s", import_code)
        raise service_error(exc) from exc

@router.put("/{import_code}/details")
def update_import_details(import_code: str, payload: ImportDetailsWrite,
                           context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    try:
        username, role, is_admin = _identity(context)
        _service(context).update_import_details(import_code, [item.model_dump() for item in payload.items], username, role, is_admin)
        return {"updated": True, "mapn": import_code}
    except Exception as exc:
        logger.exception("Không thể sửa chi tiết phiếu nhập %s", import_code)
        raise service_error(exc) from exc

@router.post("/{import_code}/cancel")
def cancel_import(import_code: str, context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_cancel(context)
    try:
        username, role, is_admin = _identity(context)
        _service(context).cancel_import(import_code, username, role, is_admin)
        return {"cancelled": True, "mapn": import_code}
    except Exception as exc:
        logger.exception("Không thể hủy phiếu nhập %s", import_code)
        raise service_error(exc) from exc
