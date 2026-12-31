"""API quản lý đổi trả; transaction và tồn kho do SQL Server Stored Procedure xử lý."""

import logging
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.online_time import as_vietnam_time, vietnam_fields
from backend.routes.common import require_page, service_error
from core.doi_tra.repository import ReturnRepository
from core.doi_tra.service import ReturnService

logger = logging.getLogger("bookstore.web.returns")
router = APIRouter(prefix="/api/v1/returns", tags=["returns"])

StrictFlag = Annotated[int, Field(strict=True, ge=0, le=1)]


class ReturnItemWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_code: str = Field(min_length=1, max_length=20)
    quantity: int = Field(strict=True, gt=0, le=999999)
    condition: StrictFlag
    action: StrictFlag


class ReturnSelectionWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_code: str = Field(min_length=1, max_length=20)
    items: list[ReturnItemWrite] = Field(min_length=1, max_length=500)


class ReturnCreate(ReturnSelectionWrite):
    reason: str = Field(min_length=1, max_length=255)
    confirmed_restore_codes: list[str] = Field(default_factory=list, max_length=500)


def _service(context: AuthenticatedContext) -> ReturnService:
    return ReturnService(ReturnRepository(context.db))


def _identity(context: AuthenticatedContext):
    user = context.principal.get("user") or {}
    username = str(user.get("username") or "").strip()
    role = str(user.get("role") or "").strip()
    return username, role, username.casefold() == "admin"


def _can_manage(context: AuthenticatedContext) -> bool:
    username, role, is_admin = _identity(context)
    return is_admin or role.casefold() in {"quản trị hệ thống", "quản lý"}


def _can_view(context: AuthenticatedContext) -> bool:
    username, role, is_admin = _identity(context)
    return is_admin or role.casefold() in {"quản trị hệ thống", "quản lý", "kế toán"}


def _require_view(context: AuthenticatedContext) -> None:
    require_page(context, "returns")
    if not _can_view(context):
        raise HTTPException(status_code=403, detail="Chỉ Quản lý, Kế toán hoặc Admin được xem lịch sử đổi trả.")


def _require_manager(context: AuthenticatedContext) -> tuple[str, bool]:
    require_page(context, "returns")
    if not _can_manage(context):
        raise HTTPException(status_code=403, detail="Chỉ Quản lý hoặc Admin được xử lý đổi trả.")
    username, _, is_admin = _identity(context)
    try:
        _service(context).ensure_manager(username, is_admin=is_admin)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return username, is_admin


def _selected_items(items: list[ReturnItemWrite]) -> list[dict]:
    selected = [item.model_dump() for item in items]
    seen = set()
    for item in selected:
        code = str(item["product_code"]).strip()
        if code in seen:
            raise ValueError(f"Sản phẩm {code} bị chọn nhiều lần.")
        seen.add(code)
        if item["action"] == 1 and item["condition"] != 0:
            raise ValueError(f"Sản phẩm {code}: chỉ được đổi hàng khi hàng trả đã hỏng.")
    return selected


def _return_row(row) -> dict:
    return {
        "mapdt": str(row[0]),
        "ngay": as_vietnam_time(row[1]),
        "mahd": str(row[2] or ""),
        "tennv": str(row[3] or ""),
        "reason": str(row[4] or ""),
        "quantity": int(row[5] or 0),
        "refund": Decimal(str(row[6] or 0)),
    }


@router.get("")
def list_returns(
    start_date: date,
    end_date: date,
    keyword: str = Query(default="", max_length=100),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_view(context)
    if start_date > end_date:
        raise HTTPException(status_code=422, detail="Ngày bắt đầu không được lớn hơn ngày kết thúc.")
    try:
        rows = _service(context).list_returns(start_date, end_date, keyword)
        return {
            "items": [_return_row(row) for row in rows],
            "permissions": {
                "can_create": _can_manage(context),
                "can_delete": _identity(context)[2],
            },
        }
    except Exception as exc:
        logger.exception("Không thể tải danh sách phiếu đổi trả")
        raise service_error(exc) from exc


@router.get("/eligible-invoices")
def eligible_invoices(
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    username, is_admin = _require_manager(context)
    try:
        rows = _service(context).list_eligible_invoices()
        return {
            "items": [{"mahd": code, "ngaylap": as_vietnam_time(invoice_date)} for code, invoice_date in rows],
        }
    except Exception as exc:
        logger.exception("Không thể tải hóa đơn đủ điều kiện đổi trả của %s", username)
        raise service_error(exc) from exc


@router.get("/invoice/{invoice_code}/items")
def invoice_return_items(
    invoice_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_manager(context)
    try:
        data = _service(context).get_invoice_items(invoice_code)
        return vietnam_fields(data, "invoice_date")
    except Exception as exc:
        logger.exception("Không thể tải dòng hàng của hóa đơn %s để đổi trả", invoice_code)
        raise service_error(exc) from exc


@router.post("/preview")
def preview_return(
    payload: ReturnSelectionWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_manager(context)
    try:
        service = _service(context)
        invoice = service.get_invoice_items(payload.invoice_code)
        selected = _selected_items(payload.items)
        calculation = service.calculate_invoice_refund(
            invoice["items"], selected, invoice["discount_rate"]
        )
        deleted_products = service.get_deleted_products_to_restore(selected)
        return {
            "invoice_code": payload.invoice_code,
            "before_total": calculation["before_total"],
            "after_total": calculation["after_total"],
            "total_refund": calculation["total_refund"],
            "deleted_products_to_restore": deleted_products,
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Không thể tính trước phiếu đổi trả cho hóa đơn %s", payload.invoice_code)
        raise service_error(exc) from exc


@router.post("", status_code=201)
def create_return(
    payload: ReturnCreate,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    username, is_admin = _require_manager(context)
    try:
        service = _service(context)
        invoice = service.get_invoice_items(payload.invoice_code)
        selected = _selected_items(payload.items)
        # Kiểm tra nghiệp vụ và tiền hoàn ở backend trước khi gọi stored procedure.
        service.calculate_invoice_refund(
            invoice["items"], selected, invoice["discount_rate"]
        )
        deleted_products = service.get_deleted_products_to_restore(selected)
        required_codes = {
            str(item["product_code"]) for item in deleted_products
        }
        confirmed_codes = {
            str(code).strip() for code in payload.confirmed_restore_codes if str(code).strip()
        }
        if not required_codes.issubset(confirmed_codes):
            names = ", ".join(
                f'{item["product_name"]} ({item["product_code"]})'
                for item in deleted_products
            )
            raise HTTPException(
                status_code=409,
                detail="Cần xác nhận khôi phục các sản phẩm đã ngừng kinh doanh trước khi hoàn hàng: " + names,
            )
        result = service.create_return(
            {
                "invoice_code": payload.invoice_code,
                "reason": payload.reason,
                "items": selected,
            },
            username,
            is_admin=is_admin,
            confirmed_restore_codes=sorted(required_codes),
        )
        return {
            "created": True,
            "mapdt": result["return_code"],
            "mahd": result["invoice_code"],
            "total_refund": result["total_refund"],
            "restored_products": result.get("restored_products") or [],
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Không thể lập phiếu đổi trả cho hóa đơn %s", payload.invoice_code)
        raise service_error(exc) from exc


@router.get("/{return_code}")
def get_return_detail(
    return_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_view(context)
    try:
        data = _service(context).get_return_detail(return_code)
        return {
            "header": vietnam_fields(data["header"], "ngay", "ngay_hd"),
            "items": data["items"],
            "permissions": {"can_delete": _identity(context)[2]},
        }
    except Exception as exc:
        logger.exception("Không thể tải chi tiết phiếu đổi trả %s", return_code)
        raise service_error(exc) from exc


@router.delete("/{return_code}")
def delete_return(
    return_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_view(context)
    username, _, is_admin = _identity(context)
    if not is_admin:
        raise HTTPException(status_code=403, detail="Chỉ Admin được xóa phiếu đổi trả.")
    try:
        _service(context).delete_return(return_code, username, is_admin=True)
        return {"deleted": True, "mapdt": return_code}
    except Exception as exc:
        logger.exception("Không thể xóa phiếu đổi trả %s", return_code)
        raise service_error(exc) from exc
