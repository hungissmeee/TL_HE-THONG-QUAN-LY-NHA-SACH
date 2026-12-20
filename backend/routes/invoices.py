"""API hóa đơn bán hàng; mọi kiểm tra cuối cùng và ghi tồn kho do SQL Server đảm nhiệm."""
import logging
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page, service_error
from core.hoa_don.repository import HoaDonRepository
from core.hoa_don.service import HoaDonService

logger = logging.getLogger("bookstore.web.invoices")
router = APIRouter(prefix="/api/v1/invoices", tags=["invoices"])


class InvoiceItemWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_code: str = Field(min_length=1, max_length=20)
    quantity: int = Field(strict=True, gt=0, le=999999)
    expected_price: Decimal | None = Field(default=None, gt=0, max_digits=15, decimal_places=2)
    expected_vat: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)


class InvoiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[InvoiceItemWrite] = Field(min_length=1, max_length=500)
    promotion_code: Optional[str] = Field(default=None, max_length=20)
    expected_discount_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    cash: Decimal = Field(ge=0, max_digits=15, decimal_places=2)


def _service(context: AuthenticatedContext) -> HoaDonService:
    return HoaDonService(HoaDonRepository(context.db))


def _identity(context: AuthenticatedContext):
    user = context.principal.get("user") or {}
    username = str(user.get("username") or "").strip()
    role = str(user.get("role") or "").strip()
    is_admin = username.casefold() == "admin"
    return username, role, is_admin


def _can_create(context: AuthenticatedContext) -> bool:
    username, role, is_admin = _identity(context)
    return is_admin or role.casefold() in {"quản lý", "thu ngân"}


def _can_cancel(context: AuthenticatedContext) -> bool:
    username, role, is_admin = _identity(context)
    return is_admin or role.casefold() == "quản lý"


def _require_create(context: AuthenticatedContext) -> None:
    require_page(context, "invoices")
    if not _can_create(context):
        raise HTTPException(status_code=403, detail="Chỉ Quản lý, Thu ngân hoặc Admin được lập hóa đơn.")


def _json_row(row) -> dict:
    return {
        "mahd": row[0], "ngaylap": row[1], "manv": row[2], "tennv": row[3],
        "maca": row[4], "soca": row[5], "cash": row[6], "total": row[7],
        "status": int(row[8] or 0),
    }


@router.get("/lookups")
def invoice_lookups(context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    try:
        service = _service(context)
        username, _, is_admin = _identity(context)
        employee_data = service.get_employee_and_active_shift(username, is_admin)
        promotions = [
            {"code": code, "name": name, "discount_rate": rate, "minimum_subtotal": minimum}
            for code, name, rate, minimum in service.list_active_promotions()
        ]
        products = service.list_available_products()
        return {
            "employee": employee_data["employee"],
            "active_shift": employee_data["active_shift"],
            "promotions": promotions,
            "products": products,
            "can_create": True,
        }
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Không thể tải dữ liệu lập hóa đơn")
        raise service_error(exc) from exc


@router.get("")
def list_invoices(
    start_date: date,
    end_date: date,
    keyword: str = Query(default="", max_length=100),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "invoices")
    if start_date > end_date:
        raise HTTPException(status_code=422, detail="Ngày bắt đầu không được lớn hơn ngày kết thúc.")
    try:
        rows = _service(context).list_invoices(start_date, end_date, keyword)
        return {
            "items": [_json_row(row) for row in rows],
            "permissions": {"can_create": _can_create(context), "can_cancel": _can_cancel(context)},
        }
    except Exception as exc:
        logger.exception("Không thể tải danh sách hóa đơn")
        raise service_error(exc) from exc


@router.get("/{invoice_code}")
def get_invoice_detail(
    invoice_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "invoices")
    try:
        data = _service(context).get_invoice_detail(invoice_code)
        return {
            "header": data["header"],
            "items": data["items"],
            "permissions": {"can_cancel": _can_cancel(context) and int(data["header"].get("status") or 0) == 1},
        }
    except Exception as exc:
        logger.exception("Không thể tải chi tiết hóa đơn %s", invoice_code)
        raise service_error(exc) from exc


@router.post("", status_code=201)
def create_invoice(
    payload: InvoiceCreate,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_create(context)
    try:
        service = _service(context)
        username, _, is_admin = _identity(context)
        employee_data = service.get_employee_and_active_shift(username, is_admin)
        available = {str(item["masp"]): item for item in service.list_available_products()}
        cart = {}
        for line in payload.items:
            code = line.product_code.strip()
            if code in cart:
                raise HTTPException(status_code=422, detail=f"Sản phẩm {code} bị lặp trong giỏ hàng.")
            product = available.get(code)
            if product is None:
                raise HTTPException(status_code=409, detail=f"Sản phẩm {code} không còn kinh doanh hoặc đã hết hàng.")
            # Compare the cashier's preview but only use current database values for the sale.
            if ((line.expected_price is not None and line.expected_price != Decimal(str(product["price"])))
                    or (line.expected_vat is not None and line.expected_vat != Decimal(str(product["vat"])))):
                raise HTTPException(status_code=409, detail=(
                    f"Giá bán hoặc VAT của sản phẩm {code} đã thay đổi. Hãy mở lại biểu mẫu để kiểm tra."
                ))
            cart[code] = {
                "quantity": line.quantity,
                "price": product["price"],
                "vat": product["vat"],
                "stock": product["stock"],
            }

        promotion_code = str(payload.promotion_code or "").strip() or None
        discount_rate = Decimal("0")
        if promotion_code:
            promotion = next(
                (item for item in service.list_active_promotions() if str(item[0]) == promotion_code),
                None,
            )
            if promotion is None:
                raise HTTPException(status_code=409, detail="Khuyến mãi không còn hiệu lực. Hãy tải lại biểu mẫu.")
            subtotal = sum(Decimal(str(line["price"])) * line["quantity"] for line in cart.values())
            if subtotal < promotion[3]:
                minimum = f"{promotion[3]:,}".replace(",", ".")
                raise HTTPException(409, f"Khuyến mãi áp dụng cho hóa đơn từ {minimum} đ trước giảm.")
            discount_rate = Decimal(str(promotion[2]))

        if payload.expected_discount_rate is not None and payload.expected_discount_rate != discount_rate:
            raise HTTPException(status_code=409, detail="Mức giảm giá đã thay đổi. Hãy mở lại biểu mẫu để kiểm tra.")

        invoice_code = service.create_invoice({
            "employee": employee_data["employee"],
            "active_shift": employee_data["active_shift"],
            "cart": cart,
            "promotion_code": promotion_code,
            "discount_rate": discount_rate,
            "cash": payload.cash,
        }, is_admin=is_admin)
        return {"created": True, "mahd": invoice_code}
    except HTTPException:
        raise
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Không thể tạo hóa đơn")
        raise service_error(exc) from exc


@router.post("/{invoice_code}/cancel")
def cancel_invoice(
    invoice_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "invoices")
    if not _can_cancel(context):
        raise HTTPException(status_code=403, detail="Chỉ Quản lý hoặc Admin được hủy hóa đơn.")
    try:
        username, role, is_admin = _identity(context)
        _service(context).cancel_invoice(invoice_code, username, role, is_admin)
        return {"cancelled": True, "mahd": invoice_code}
    except Exception as exc:
        logger.exception("Không thể hủy hóa đơn %s", invoice_code)
        raise service_error(exc) from exc
