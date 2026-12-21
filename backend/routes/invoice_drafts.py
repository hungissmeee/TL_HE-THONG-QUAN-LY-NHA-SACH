"""One shared POS draft per pair of authenticated browsers. One API event loop."""
from __future__ import annotations

import asyncio
import re
import secrets
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.invoices import (
    InvoiceCreate, _identity, _require_create, create_invoice, invoice_lookups,
)

MAX_DRAFTS = 5
IDLE_SECONDS = 30 * 60
RECOVERY_SECONDS = 24 * 60 * 60
MAX_RECOVERIES = 20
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
    selection: str | None = Field(default=None, min_length=1, max_length=64)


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


class Leave(Input):
    fields: list[SetField] = Field(default_factory=list, max_length=2)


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


def _new_selection() -> str:
    return secrets.token_urlsafe(16)


@dataclass
class Draft:
    username: str
    data: Start
    lookups: dict
    stock: dict[str, int]
    slot: int
    recovery_id: str = field(default_factory=_new_selection)
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    connected_once: bool = False
    first_product: str | None = None
    opened_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    members: dict[str, str] = field(default_factory=dict)  # browser handle -> employee session
    listeners: Counter[str] = field(default_factory=Counter)
    selection: str | None = field(default_factory=_new_selection)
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
        return {
            **self.data.model_dump(), "version": self.version, "mahd": self.mahd,
            "saving": self.saving, "paired": len(self.members) == 2,
            "accepting": self.selection is not None, "slot": self.slot,
        }

    def product_name(self):
        first = next(iter(self.data.items), None)
        return next((p.get("tensp") or first for p in self.lookups.get("products", ()) if p["masp"] == first), first)

    def choice(self):
        return {
            "selection": self.selection, "slot": self.slot, "opened_at": self.opened_at,
            "quantity": sum(self.data.items.values()),
            "product": self.product_name(),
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
        self.updated_at = datetime.now(timezone.utc)
        self.notify()


class InvoiceDrafts:
    def __init__(self):
        self.handles: dict[str, Draft] = {}
        self.parked: dict[str, Draft] = {}

    def retire(self, draft: Draft):
        if draft.expiry:
            draft.expiry.cancel()
        self.parked.pop(draft.recovery_id, None)
        for handle in draft.members:
            del self.handles[handle]
        draft.members.clear()
        draft.notify()

    def expire(self, draft: Draft):
        if draft.saving:
            self.touch(draft)
            return
        if len(draft.members) == 2 and not draft.mahd:
            draft.selection = _new_selection()
        self.retire(draft)
        if draft.mahd or not draft.data.items:
            return
        # Keep only the cart and a short label, never the whole product catalogue.
        draft.first_product = draft.product_name()
        draft.lookups = {}
        draft.stock = {}
        mine = [d for d in self.parked.values() if d.username == draft.username]
        if len(mine) >= MAX_RECOVERIES:
            self.retire(mine[0])
        self.parked[draft.recovery_id] = draft
        draft.expiry = asyncio.get_running_loop().call_later(RECOVERY_SECONDS, self.retire, draft)

    def recoverable(self, username: str):
        for draft in self.parked.values():
            if draft.username == username:
                yield draft
        # A crashed tab may never send /leave. Only offer takeover if all
        # streams are gone. Recheck this after loading prices on resume.
        for handle, draft in self.handles.items():
            if (draft.username == username and draft.connected_once and not any(draft.listeners[m] for m in draft.members)
                    and not draft.saving and not draft.mahd and draft.data.items
                    and handle == next(iter(draft.members))):
                yield draft

    def find_recovery(self, username: str, recovery_id: str):
        for draft in self.recoverable(username):
            if draft.recovery_id == recovery_id:
                return draft
        raise HTTPException(404, "Bản nháp đã được mở, đã xóa hoặc hết hạn. Hãy kiểm tra lại danh sách.")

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

    def waiting(self, context: AuthenticatedContext, selection: str | None):
        username = _identity(context)[0].casefold()
        for handle, draft in self.handles.items():
            if (draft.username == username and len(draft.members) == 1
                    and draft.members[handle] != context.session_id and draft.listeners[handle]
                    and not draft.saving and not draft.mahd and draft.selection
                    and (selection is None or selection == draft.selection)):
                yield draft, draft.members[handle]

    def attach(self, draft: Draft, context: AuthenticatedContext):
        handle = secrets.token_urlsafe(24)
        draft.members[handle] = context.session_id
        self.handles[handle] = draft
        if len(draft.members) == 2:
            draft.selection = None
            draft.notify()
        self.touch(draft)
        return {"handle": handle, "lookups": draft.lookups, "draft": draft.snapshot()}

    def detach(self, draft: Draft, handle: str, *, reopen: bool):
        draft.editable()
        del self.handles[handle]
        del draft.members[handle]
        if not draft.members:
            self.expire(draft)
            return
        # A voluntary exit frees the slot. Never reuse a choice from an earlier pairing.
        draft.selection = _new_selection() if reopen else None
        draft.notify()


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
    active = {d.slot for d in drafts.handles.values() if d.username == username and not d.mahd and d is not previous}
    if len(active) >= MAX_DRAFTS:
        raise HTTPException(429, "Hãy đóng bớt phiên nhập hóa đơn trước khi ghép máy.")
    slot = min(set(range(1, MAX_DRAFTS + 1)) - active)
    draft = Draft(username, data, lookups, {p["masp"]: p["stock"] for p in lookups["products"]}, slot)
    for code, quantity in data.items.items():
        draft.check_stock(code, quantity)
    if previous:
        if not previous.selection and len(previous.members) < 2:
            draft.selection = None
        drafts.retire(previous)
    return drafts.attach(draft, context)


@router.post("")
async def start(data: Start, context: Staff, drafts: Registry):
    return open_cart(data, context, drafts, await run_in_threadpool(invoice_lookups, context))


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
    return open_cart(previous.data, context, drafts, lookups, previous)


@router.post("/{recovery_id}/discard")
async def discard(recovery_id: str, context: Staff, drafts: Registry):
    draft = drafts.find_recovery(_identity(context)[0].casefold(), recovery_id)
    drafts.retire(draft)
    return {"discarded": True}


@router.post("/join")
async def join(data: Join, request: Request, context: Staff, drafts: Registry):
    # An open stream may outlive a logout. Check the other login without refreshing it.
    peers = {sid for _, sid in drafts.waiting(context, data.selection)}
    active = {sid for sid in peers if await run_in_threadpool(request.app.state.session_store.is_active, sid)}
    # Recheck after the SQL calls. No await between finding a free slot and claiming it.
    candidates = [draft for draft, sid in drafts.waiting(context, data.selection) if sid in active]
    if not candidates:
        if data.selection is not None:
            raise HTTPException(404, "Phiên đã chọn không còn chờ ghép. Hãy kiểm tra lại trên máy kia.")
        raise HTTPException(404, "Không tìm thấy hóa đơn chờ ghép. Hãy chọn Tạo hóa đơn trên máy kia bằng cùng tài khoản nhân viên.")
    if len(candidates) > 1:
        return {"choices": [draft.choice() for draft in candidates]}
    return drafts.attach(candidates[0], context)


@router.get("/{handle}")
async def read(handle: str, context: Staff, drafts: Registry):
    return drafts.get(handle, context).snapshot()


@router.post("/{handle}/allow")
async def allow(handle: str, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    draft.editable()
    if len(draft.members) > 1:
        raise HTTPException(409, "Phiên đã có hai thiết bị.")
    draft.selection = _new_selection()
    draft.notify()
    drafts.touch(draft)
    return draft.snapshot()


@router.post("/{handle}/change")
async def change(handle: str, data: Add | SetQuantity | SetField, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    draft.change(data)
    drafts.touch(draft)
    return draft.snapshot()


@router.post("/{handle}/leave")
async def leave(handle: str, context: Staff, drafts: Registry, data: Leave | None = None):
    draft = drafts.get(handle, context)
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
    draft = drafts.get(handle, context)
    draft.editable()
    if len(draft.members) == 1:
        draft.selection = None
        draft.notify()
    else:
        other = next(member for member in draft.members if member != handle)
        drafts.detach(draft, other, reopen=False)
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
    try:
        result = await run_in_threadpool(create_invoice, invoice, context)
        draft.mahd = result["mahd"]
        draft.selection = None
        draft.lookups.clear()
        draft.stock.clear()
        return result
    finally:
        draft.saving = False
        draft.notify()
        drafts.touch(draft)


async def revisions(draft: Draft, handle: str):
    # Only offer a register while its invoice screen is actually connected.
    draft.connected_once = True
    draft.listeners[handle] += 1
    try:
        async for event in _revision_events(draft, handle):
            yield event
    finally:
        draft.listeners[handle] -= 1
        if not draft.listeners[handle]:
            del draft.listeners[handle]


async def _revision_events(draft: Draft, handle: str):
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
