"""API hóa đơn bán hàng; mọi kiểm tra cuối cùng và ghi tồn kho do SQL Server đảm nhiệm."""
import logging
import re
from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from backend import pos_payments, pos_qr
from backend.app import AuthenticatedContext, get_authenticated_context
from backend.online_time import vietnam_fields
from backend.routes.common import private_json, require_page, service_error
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


PaymentMethod = Literal["TIEN_MAT", "CHUYEN_KHOAN"]


class InvoiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[InvoiceItemWrite] = Field(min_length=1, max_length=500)
    customer_code: str | None = Field(default=None, min_length=1, max_length=20, pattern=r"^\S+$")
    promotion_code: Optional[str] = Field(default=None, max_length=32)
    expected_discount_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    payment_method: PaymentMethod = "TIEN_MAT"
    cash: Decimal | None = Field(default=None, ge=0, max_digits=15, decimal_places=2)
    transfer_confirmed: bool = Field(default=False, strict=True)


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
    record = {
        "mahd": row[0], "ngaylap": row[1], "manv": row[2], "tennv": row[3],
        "maca": row[4], "soca": row[5], "cash": row[6], "total": row[7],
        "status": int(row[8] or 0), "payment_method": row[9], "transaction_no": row[10],
    }
    return vietnam_fields(record, "ngaylap")


class MemberInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    contact: str = Field(min_length=1, max_length=254)
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    additional_contact: str | None = Field(default=None, max_length=254)


def resolve_member(payload: MemberInput, context: AuthenticatedContext):
    email = phone = None
    if payload.additional_contact and not payload.full_name:
        raise HTTPException(422, "Hãy tra bằng một số điện thoại hoặc một email.")
    for value in (payload.contact, payload.additional_contact):
        if not value:
            continue
        if "@" in value:
            if email or not value.isascii() or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
                raise HTTPException(422, "Email không hợp lệ hoặc đã nhập hai email.")
            email = value.lower()
        else:
            number = re.sub(r"[\s.()-]", "", value)
            if phone or len(number)>15 or not re.fullmatch(r"\+?[0-9]{9,15}", number):
                raise HTTPException(422, "Vui lòng nhập đúng số điện thoại hoặc email.")
            phone = "0"+number[3:] if number.startswith("+84") and len(number)==12 else number
    if payload.full_name and not email:
        raise HTTPException(422, "Vui lòng nhập email để tạo hồ sơ tại quầy.")
    try:
        return HoaDonRepository(context.db).counter_member(email, phone, payload.full_name)
    except Exception as exc:
        if "51832" in str(exc):
            raise HTTPException(422, "Cần email hợp lệ để tạo hồ sơ tại quầy.") from exc
        messages = {
            "51813": "Có nhiều hồ sơ phù hợp. Vui lòng tra riêng bằng email của khách.",
            "51814": "Khách đã có hồ sơ. Hãy tra lại bằng số điện thoại hoặc email.",
            "51815": "Hồ sơ đã bị khóa hoặc ngừng hoạt động.",
        }
        for code, message in messages.items():
            if code in str(exc):
                raise HTTPException(409, message) from exc
        raise HTTPException(500, "Chưa thể tra hoặc tạo hồ sơ. Hãy thử lại.") from exc


class PhonePrefix(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prefix: str = Field(pattern=r"^[0-9]{5,14}$")


@router.post("/member/suggestions")
def member_suggestions(payload: PhonePrefix, response: Response,
                       context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    response.headers["Cache-Control"] = "private, no-store"
    try:
        matches = HoaDonRepository(context.db).member_phone_suggestions(payload.prefix)
        return {"phones": [item["phone"] for item in matches], "members": matches}
    except Exception as exc:
        raise HTTPException(503, "Chưa tải được gợi ý. Hãy nhập đủ số điện thoại để tra.") from exc


@router.post("/member")
def counter_member(payload: MemberInput, response: Response,
                   context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    response.headers["Cache-Control"] = "private, no-store"
    return {"member": resolve_member(payload, context)}


class PaperVoucher(BaseModel):
    code: str = Field(pattern=r"^PHIEU-[A-Z0-9_-]{1,26}$")


@router.post("/paper-voucher")
def paper_voucher(payload: PaperVoucher, response: Response,
                  context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    response.headers["Cache-Control"] = "private, no-store"
    for code, name, rate, minimum in _service(context).list_active_promotions():
        if code == payload.code:
            return {"code": code, "name": name, "discount_rate": rate, "minimum_subtotal": minimum}
    raise HTTPException(404, "Phiếu không hợp lệ hoặc đã hết hạn tại quầy.")


@router.get("/lookups")
def get_invoice_lookups(context: AuthenticatedContext = Depends(get_authenticated_context)):
    return private_json(invoice_lookups(context))


def invoice_lookups(context: AuthenticatedContext):
    _require_create(context)
    try:
        service = _service(context)
        username, _, is_admin = _identity(context)
        employee_data = service.get_employee_and_active_shift(username, is_admin)
        promotions = [
            {"code": code, "name": name, "discount_rate": rate, "minimum_subtotal": minimum}
            for code, name, rate, minimum in service.list_active_promotions()
            if not code.startswith("PHIEU-")
        ]
        products = service.list_available_products()
        return {
            "employee": employee_data["employee"],
            "active_shift": employee_data["active_shift"],
            "promotions": promotions,
            "products": products,
            "can_create": True,
            "vnpay_mode": pos_payments.mode(),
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
        service = _service(context)
        rows = service.list_invoices(start_date, end_date, keyword)
        payments = service.open_payments() if _can_create(context) else []
        return {
            "items": [_json_row(row) for row in rows],
            "open_payments": [pos_payments.display(row) for row in payments],
            "permissions": {"can_create": _can_create(context), "can_cancel": _can_cancel(context)},
        }
    except Exception as exc:
        logger.exception("Không thể tải danh sách hóa đơn")
        raise service_error(exc) from exc


@router.get("/payments/vnpay/{reference}")
def invoice_payment(reference: str, response: Response,
                    context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    response.headers["Cache-Control"] = "private, no-store"
    payment = pos_payments.payment_state(context.db, reference)
    return pos_payments.display(payment)


@router.post("/payments/vnpay/{reference}/qr")
def invoice_qr(reference: str, request: Request, response: Response,
               context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    response.headers["Cache-Control"] = "private, no-store"
    payment = pos_payments.payment_state(context.db, reference)
    if pos_payments.display(payment)["mode"] not in ("live", "sandbox"):
        raise HTTPException(409, "Chưa bật QR tại quầy.")
    try:
        return pos_qr.generate(payment, request.client.host if request.client else "127.0.0.1")
    except Exception:
        # No upstream URL, signed query or SQL diagnostic in the client response.
        raise HTTPException(503, "Không tải được QR. Kiểm tra lại trạng thái giao dịch.") from None


@router.post("/payments/vnpay/{reference}/simulate")
def simulate_payment(reference: str, response: Response,
                     context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    response.headers["Cache-Control"] = "private, no-store"
    return pos_payments.simulate(context.db, reference)


@router.post("/payments/vnpay/{reference}/cancel")
def cancel_payment(reference: str, context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_create(context)
    return pos_payments.display(pos_payments.payment_state(context.db, reference, cancel=True))


@router.get("/{invoice_code}")
def get_invoice_detail(
    invoice_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "invoices")
    try:
        data = _service(context).get_invoice_detail(invoice_code)
        # pyodbc returns BIT as bool. Both detail and list expose 0/1 to the receipt.
        status = int(data["header"]["status"])
        return {
            "header": {**vietnam_fields(data["header"], "ngaylap"), "status": status},
            "items": data["items"],
            "permissions": {"can_cancel": _can_cancel(context) and status == 1},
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
        available = service.sale_terms(line.product_code.strip() for line in payload.items)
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

        method = payload.payment_method
        if method == "TIEN_MAT":
            if payload.cash is None or payload.transfer_confirmed:
                raise HTTPException(422, "Vui lòng nhập tiền mặt khách đưa.")
        elif payload.cash is not None:
            raise HTTPException(422, "Không nhập tiền mặt khi chuyển khoản.")
        elif (mode := pos_payments.mode()) == "disabled":
            raise HTTPException(409, "QR VNPAY chưa bật. Vui lòng chọn tiền mặt.")
        elif payload.transfer_confirmed:
            raise HTTPException(409, "Chỉ VNPAY mới có thể xác nhận thanh toán QR.")
        else:
            method = "VNPAY_TEST" if mode == "simulation" else "VNPAY"

        invoice_code = service.create_invoice({
            "employee": employee_data["employee"],
            "active_shift": employee_data["active_shift"],
            "customer_code": payload.customer_code,
            "cart": cart,
            "promotion_code": promotion_code,
            "discount_rate": discount_rate,
            "cash": payload.cash,
            "payment_method": method,
        }, is_admin=is_admin)
        if method in ("VNPAY", "VNPAY_TEST"):
            return {"created": False, "payment_ref": invoice_code["reference"]}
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
