"""One shared POS draft per pair of authenticated browsers. One API event loop."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from backend import pos_payments
from backend.app import AuthenticatedContext, get_authenticated_context
from backend.online_time import vietnam_now
from backend.routes.common import private_json
from backend.routes.invoices import (
    InvoiceCreate, MemberInput, resolve_member, PaymentMethod, _identity, _require_create, create_invoice, invoice_lookups,
)

from backend.paired_drafts import Join, PairedDrafts, SharedDraft, event_stream

EXPIRED = "Phiên nhập hóa đơn đã đóng hoặc hết hạn. Hãy kiểm tra danh sách hóa đơn."
CONFLICT = "Máy kia đã thay đổi hóa đơn. Hãy kiểm tra lại trước khi tiếp tục."


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Code = Annotated[str, Field(min_length=1, max_length=20)]
Quantity = Annotated[int, Field(ge=1, le=999999)]


class Start(Input):
    items: dict[Code, Quantity] = Field(max_length=500)
    promotion: str = Field(max_length=32)
    cash: str = Field(max_length=40)
    payment_method: PaymentMethod = "TIEN_MAT"


class Add(Input):
    action: Literal["add"]
    code: Code


class SetQuantity(Input):
    action: Literal["quantity"]
    code: Code
    expected: Quantity
    quantity: int = Field(ge=0, le=999999)  # zero removes the line


class SetField(Input):
    action: Literal["cash", "promotion", "payment_method"]
    expected: str = Field(max_length=40)
    value: str = Field(max_length=40)


class Leave(Input):
    fields: list[SetField] = Field(default_factory=list, max_length=2)


class SelectMember(Input):
    expected: Code | None
    details: MemberInput | None


class Save(Input):
    version: int = Field(ge=0)
    invoice: InvoiceCreate


def _cash_amount(raw: str) -> Decimal | None:
    """Match the POS formats, including 10.000,50 and 10,000.50."""
    value = raw.strip()
    if re.fullmatch(r"[0-9]+([.,][0-9]{1,2})?", value):
        return Decimal(value.replace(",", "."))
    if re.fullmatch(r"[0-9]{1,3}(\.[0-9]{3})+(,[0-9]{1,2})?", value):
        return Decimal(value.replace(".", "").replace(",", "."))
    if re.fullmatch(r"[0-9]{1,3}(,[0-9]{3})+(\.[0-9]{1,2})?", value):
        return Decimal(value.replace(",", ""))
    if re.fullmatch(r"[0-9]{1,3}(\s[0-9]{3})+([.,][0-9]{1,2})?", value):
        return Decimal(re.sub(r"\s", "", value).replace(",", "."))
    return None


@dataclass
class Draft(SharedDraft[Start]):
    stock: dict[str, int] = field(default_factory=dict)
    payment_ref: str | None = None
    member: dict | None = None

    def editable(self):
        super().editable()
        if self.payment_ref:
            raise HTTPException(409, "Hóa đơn đang chờ VNPAY. Hãy kiểm tra giao dịch trước.")

    def release(self):
        super().release()
        self.stock = {}

    def snapshot(self):
        return {**self.data.model_dump(), **self.state(), "mahd": self.saved, "payment_ref": self.payment_ref, "member": self.member}

    def product_name(self):
        first = next(iter(self.data.items), None)
        return next((p.get("tensp") or first for p in self.lookups.get("products", ()) if p["masp"] == first), first)

    def choice(self):
        return {
            "selection": self.selection, "slot": self.slot, "opened_at": self.opened_at,
            "quantity": sum(self.data.items.values()),
            "product": self.product_name(),
        }

    def check_stock(self, code, quantity):
        if quantity > min(self.stock.get(code, 0), 999999):
            raise HTTPException(409, f"Sản phẩm {code} không đủ tồn kho.")

    def change(self, edit: Add | SetQuantity | SetField):
        self.editable()
        if isinstance(edit, SetField):
            if getattr(self.data, edit.action) != edit.expected:
                raise HTTPException(409, CONFLICT)
            if edit.action == "promotion" and len(edit.value) > 32:
                raise HTTPException(422, "Mã khuyến mãi quá dài.")
            if edit.action == "payment_method" and edit.value not in ("TIEN_MAT", "CHUYEN_KHOAN"):
                raise HTTPException(422, "Hình thức thanh toán không hợp lệ.")
            setattr(self.data, edit.action, edit.value)
        else:
            items = self.data.items
            current = items.get(edit.code, 0)
            if isinstance(edit, SetQuantity) and current != edit.expected:
                raise HTTPException(409, CONFLICT)
            quantity = current + 1 if isinstance(edit, Add) else edit.quantity
            self.check_stock(edit.code, quantity)
            if not current and len(items) >= 500:
                raise HTTPException(422, "Mỗi hóa đơn có tối đa 500 mặt hàng.")
            if quantity:
                items[edit.code] = quantity
            else:
                del items[edit.code]
        self.updated_at = vietnam_now()
        self.notify()


class InvoiceDrafts(PairedDrafts[Draft]):
    # Yêu cầu đã gửi được mở lại từ SQL, không cho nhân bản thành giỏ chưa thu tiền.
    def recoverable(self, username):
        return (d for d in super().recoverable(username) if not d.payment_ref)

    def expire(self, draft):
        if draft.payment_ref:
            self.retire(draft)
        else:
            super().expire(draft)

    expired = EXPIRED
    missing = "Không tìm thấy hóa đơn chờ ghép. Hãy chọn Tạo hóa đơn trên máy kia bằng cùng tài khoản nhân viên."


def staff(context: AuthenticatedContext = Depends(get_authenticated_context, scope="function")):
    _require_create(context)
    return context


def registry(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return request.app.state.invoice_drafts


Staff = Annotated[AuthenticatedContext, Depends(staff, scope="function")]
Registry = Annotated[InvoiceDrafts, Depends(registry)]
router = APIRouter(prefix="/api/v1/invoice-drafts", tags=["invoices"])


def open_cart(data: Start, context: AuthenticatedContext, drafts: InvoiceDrafts, lookups: dict,
              previous: Draft | None = None):
    username = _identity(context)[0].casefold()
    draft = Draft(username, data, lookups, drafts.next_slot(username, previous),
                  stock={p["masp"]: p["stock"] for p in lookups["products"]})
    for code, quantity in data.items.items():
        draft.check_stock(code, quantity)
    if previous:
        draft.member = previous.member
        if not previous.selection and len(previous.members) < 2:
            draft.selection = None
        drafts.retire(previous)
    return drafts.attach(draft, context)


@router.post("")
async def start(data: Start, context: Staff, drafts: Registry):
    result = open_cart(data, context, drafts, await run_in_threadpool(invoice_lookups, context))
    return await run_in_threadpool(private_json, result)


@router.get("")
async def recoveries(context: Staff, drafts: Registry):
    entries = drafts.recoverable(_identity(context)[0].casefold())
    return {"items": [
        {"id": d.recovery_id, "updated_at": d.updated_at, "quantity": sum(d.data.items.values()),
         "product": d.first_product or d.product_name()}
        for d in sorted(entries, key=lambda d: d.updated_at, reverse=True)
    ]}


@router.post("/{recovery_id}/resume")
async def resume(recovery_id: str, context: Staff, drafts: Registry):
    username = _identity(context)[0].casefold()
    drafts.find_recovery(username, recovery_id)
    lookups = await run_in_threadpool(invoice_lookups, context)
    # Consume exactly once, only after stock and shift checks have succeeded.
    previous = drafts.find_recovery(username, recovery_id)
    result = open_cart(previous.data, context, drafts, lookups, previous)
    return await run_in_threadpool(private_json, result)


@router.post("/{recovery_id}/discard")
async def discard(recovery_id: str, context: Staff, drafts: Registry):
    draft = drafts.find_recovery(_identity(context)[0].casefold(), recovery_id)
    drafts.retire(draft)
    return {"discarded": True}


@router.post("/join")
async def join(data: Join, request: Request, context: Staff, drafts: Registry):
    result = await drafts.join(data, request, context)
    return await run_in_threadpool(private_json, result)


@router.get("/{handle}")
async def read(handle: str, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    ref = draft.payment_ref
    if ref:
        payment = await run_in_threadpool(pos_payments.payment_state, context.db, ref)
        if draft.payment_ref == ref and payment["status"] not in ("CHO_THANH_TOAN", "CAN_DOI_SOAT"):
            draft.payment_ref = None
            if payment["mahd"]:
                draft.saved = payment["mahd"]
                draft.release()
            draft.notify()
    return draft.snapshot()


@router.post("/{handle}/allow")
async def allow(handle: str, context: Staff, drafts: Registry):
    return drafts.allow(handle, context)


@router.post("/{handle}/member")
async def select_member(handle: str, data: SelectMember, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    draft.editable()
    if data.expected != (draft.member or {}).get("code"):
        raise HTTPException(409, CONFLICT)
    # Không lưu thông tin liên hệ trong bản nháp, kể cả khi ghép hai máy.
    draft.saving = True
    draft.notify()
    try:
        member = await run_in_threadpool(resolve_member, data.details, context) if data.details else None
        if data.details is None or member:
            draft.member = member
            draft.updated_at = vietnam_now()
    finally:
        draft.saving = False
        drafts.touch(draft)
        draft.notify()
    return {"member": member, "draft": draft.snapshot()}


@router.post("/{handle}/change")
async def change(handle: str, data: Add | SetQuantity | SetField, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    draft.change(data)
    drafts.touch(draft)
    return draft.snapshot()


@router.post("/{handle}/leave")
async def leave(handle: str, context: Staff, drafts: Registry, data: Leave | None = None):
    draft = drafts.get(handle, context)
    if draft.payment_ref:
        # Khi đóng trang, chỉ bỏ kết nối. Không tự hủy giao dịch đã gửi tới cổng.
        draft.members.pop(handle)
        del drafts.handles[handle]
        if not draft.members:
            drafts.retire(draft)
        else:
            draft.notify()
        return {"left": True, "parked": False}
    # The tab may close during the input debounce. Do not overwrite a newer
    # value entered on the other terminal or prevent the browser from leaving.
    if data:
        for edit in data.fields:
            if (getattr(draft.data, edit.action) == edit.expected
                    and (edit.action != "promotion" or len(edit.value) <= 32)):
                draft.change(edit)
    drafts.detach(draft, handle, reopen=True)
    return {"left": True, "parked": not draft.members and bool(draft.data.items)}


@router.post("/{handle}/disconnect")
async def disconnect(handle: str, context: Staff, drafts: Registry):
    return drafts.disconnect(handle, context)


@router.post("/{handle}/save")
async def save(handle: str, data: Save, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    if draft.saved:
        return {"mahd": draft.saved}
    if draft.payment_ref:
        return {"created": False, "payment_ref": draft.payment_ref}
    draft.editable()
    invoice = data.invoice
    if (data.version != draft.version or len(invoice.items) != len(draft.data.items)
            or {line.product_code: line.quantity for line in invoice.items} != draft.data.items
            or (invoice.promotion_code or "") != draft.data.promotion
            or invoice.customer_code != (draft.member or {}).get("code")
            or invoice.payment_method != draft.data.payment_method
            or (invoice.payment_method == "TIEN_MAT" and invoice.cash != _cash_amount(draft.data.cash))):
        raise HTTPException(409, CONFLICT)
    # No await between checking the revision and locking it. The normal invoice
    # endpoint performs the same SQL identity, price, shift and stock checks.
    draft.saving = True
    draft.notify()
    try:
        result = await run_in_threadpool(create_invoice, invoice, context)
        draft.selection = None
        if result.get("payment_ref"):
            draft.payment_ref = result["payment_ref"]
        else:
            draft.saved = result["mahd"]
            draft.release()
        return result
    finally:
        draft.saving = False
        draft.notify()
        drafts.touch(draft)


@router.get("/{handle}/events")
async def events(handle: str, request: Request, context: Staff, drafts: Registry):
    return event_stream(handle, request, context, drafts)
