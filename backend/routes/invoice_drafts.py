"""One shared POS draft per pair of authenticated browsers. One API event loop."""
from __future__ import annotations

import asyncio
import re
import secrets
from dataclasses import dataclass, field
from decimal import Decimal
from time import monotonic
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.invoices import (
    InvoiceCreate, _identity, _require_create, create_invoice, invoice_lookups,
)

INVITE_SECONDS = 120
IDLE_SECONDS = 30 * 60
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


class Join(Input):
    code: str = Field(pattern=r"^[0-9]{6}$")


class Add(Input):
    action: Literal["add"]
    code: Code


class SetQuantity(Input):
    action: Literal["quantity"]
    code: Code
    expected: Quantity
    quantity: int = Field(ge=0, le=999999)  # zero removes the line


class SetField(Input):
    action: Literal["cash", "promotion"]
    expected: str = Field(max_length=40)
    value: str = Field(max_length=40)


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
class Draft:
    username: str
    data: Start
    lookups: dict
    stock: dict[str, int]
    members: dict[str, str] = field(default_factory=dict)  # browser handle -> employee session
    code: str = ""
    invite_until: float = 0
    version: int = 0
    saving: bool = False
    mahd: str | None = None
    changed: asyncio.Event = field(default_factory=asyncio.Event)
    expiry: asyncio.TimerHandle | None = None

    def notify(self):
        self.version += 1
        self.changed.set()
        self.changed = asyncio.Event()

    def snapshot(self):
        remaining = max(0, int(self.invite_until - monotonic() + 0.999))
        return {
            **self.data.model_dump(), "version": self.version, "mahd": self.mahd,
            "saving": self.saving, "paired": len(self.members) == 2,
            "code": self.code if remaining else "", "remaining": remaining,
        }

    def editable(self):
        if self.saving or self.mahd:
            raise HTTPException(409, "Hóa đơn đang lưu hoặc đã được lưu.")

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
        self.notify()


class InvoiceDrafts:
    def __init__(self):
        self.handles: dict[str, Draft] = {}

    def expire(self, draft: Draft):
        if draft.saving:
            self.touch(draft)
            return
        for handle in draft.members:
            del self.handles[handle]
        draft.members.clear()
        draft.notify()

    def touch(self, draft: Draft):
        if draft.expiry:
            draft.expiry.cancel()
        draft.expiry = asyncio.get_running_loop().call_later(IDLE_SECONDS, self.expire, draft)

    def get(self, handle: str, context: AuthenticatedContext):
        draft = self.handles.get(handle)
        if (not draft or draft.members.get(handle) != context.session_id
                or draft.username != _identity(context)[0].casefold()):
            raise HTTPException(404, EXPIRED)
        return draft

    def invite(self, draft: Draft):
        draft.editable()
        if len(draft.members) > 1:
            raise HTTPException(409, "Phiên đã có hai thiết bị.")
        codes = {d.code for d in self.handles.values()}
        while True:
            code = f"{secrets.randbelow(1000000):06d}"
            if code not in codes:
                break
        draft.code = code
        draft.invite_until = monotonic() + INVITE_SECONDS
        self.touch(draft)
        draft.notify()

    def attach(self, draft: Draft, context: AuthenticatedContext):
        handle = secrets.token_urlsafe(24)
        draft.members[handle] = context.session_id
        self.handles[handle] = draft
        if len(draft.members) == 2:
            draft.code = ""
            draft.invite_until = 0
            draft.notify()
        self.touch(draft)
        return {"handle": handle, "lookups": draft.lookups, "draft": draft.snapshot()}

    def detach(self, draft: Draft, handle: str):
        draft.editable()
        del self.handles[handle]
        del draft.members[handle]
        draft.notify()
        if not draft.members and draft.expiry:
            draft.expiry.cancel()


def staff(context: AuthenticatedContext = Depends(get_authenticated_context, scope="function")):
    _require_create(context)
    return context


def registry(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return request.app.state.invoice_drafts


Staff = Annotated[AuthenticatedContext, Depends(staff, scope="function")]
Registry = Annotated[InvoiceDrafts, Depends(registry)]
router = APIRouter(prefix="/api/v1/invoice-drafts", tags=["invoices"])


@router.post("")
async def start(data: Start, context: Staff, drafts: Registry):
    username = _identity(context)[0].casefold()
    lookups = await run_in_threadpool(invoice_lookups, context)
    active = {id(d) for d in drafts.handles.values() if d.username == username and not d.mahd}
    if len(active) >= 5:
        raise HTTPException(429, "Hãy đóng bớt phiên nhập hóa đơn trước khi ghép máy.")
    draft = Draft(username, data, lookups, {p["masp"]: p["stock"] for p in lookups["products"]})
    for code, quantity in data.items.items():
        draft.check_stock(code, quantity)
    drafts.invite(draft)
    return drafts.attach(draft, context)


@router.post("/join")
async def join(data: Join, context: Staff, drafts: Registry):
    username = _identity(context)[0].casefold()
    for draft in drafts.handles.values():
        if draft.username == username and draft.code == data.code and monotonic() < draft.invite_until:
            draft.editable()
            return drafts.attach(draft, context)
    raise HTTPException(404, "Mã không đúng hoặc đã hết hạn. Hãy kiểm tra mã và tài khoản nhân viên.")


@router.get("/{handle}")
async def read(handle: str, context: Staff, drafts: Registry):
    return drafts.get(handle, context).snapshot()


@router.post("/{handle}/invite")
async def invite(handle: str, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    drafts.invite(draft)
    return draft.snapshot()


@router.post("/{handle}/change")
async def change(handle: str, data: Add | SetQuantity | SetField, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    draft.change(data)
    drafts.touch(draft)
    return draft.snapshot()


@router.post("/{handle}/leave")
async def leave(handle: str, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    drafts.detach(draft, handle)
    return {"left": True}


@router.post("/{handle}/disconnect")
async def disconnect(handle: str, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    for other in set(draft.members) - {handle}:
        drafts.detach(draft, other)
    return draft.snapshot()


@router.post("/{handle}/save")
async def save(handle: str, data: Save, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    if draft.mahd:
        return {"mahd": draft.mahd}
    draft.editable()
    invoice = data.invoice
    if (data.version != draft.version or len(invoice.items) != len(draft.data.items)
            or {line.product_code: line.quantity for line in invoice.items} != draft.data.items
            or (invoice.promotion_code or "") != draft.data.promotion
            or invoice.cash != _cash_amount(draft.data.cash)):
        raise HTTPException(409, CONFLICT)
    # No await between checking the revision and locking it. The normal invoice
    # endpoint performs the same SQL identity, price, shift and stock checks.
    draft.saving = True
    draft.notify()
    draft.code = ""
    draft.invite_until = 0
    try:
        result = await run_in_threadpool(create_invoice, invoice, context)
        draft.mahd = result["mahd"]
        draft.lookups.clear()
        draft.stock.clear()
        return result
    finally:
        draft.saving = False
        draft.notify()
        drafts.touch(draft)


async def revisions(draft: Draft, handle: str):
    # No customer, cart or cash information on the stream. A read checks the
    # session and permissions again, including after an EventSource reconnect.
    while True:
        changed = draft.changed
        yield f"retry: 1500\ndata: {draft.version}\n\n"
        if handle not in draft.members or draft.mahd:
            return
        while not changed.is_set():
            try:
                await asyncio.wait_for(changed.wait(), timeout=20)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"


@router.get("/{handle}/events")
async def events(handle: str, request: Request, context: Staff, drafts: Registry):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Kết nối không hợp lệ.")
    draft = drafts.get(handle, context)
    return StreamingResponse(
        revisions(draft, handle), media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store, no-transform", "X-Accel-Buffering": "no"},
    )
