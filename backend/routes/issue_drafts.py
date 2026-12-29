"""Bản nháp phiếu xuất dùng chung giữa hai thiết bị. Chỉ /save ghi sổ kho."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.paired_drafts import Join, PairedDrafts, SharedDraft, event_stream, owner
from backend.routes import stock_issues

router = APIRouter(prefix="/api/v1/issue-drafts", tags=["stock-issues"])
CONFLICT = "Máy kia đã thay đổi phiếu xuất. Hãy kiểm tra lại trước khi tiếp tục."


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Header(Input):
    kind: stock_issues.Kind = "HUY"
    reason: str = Field(default="", max_length=255)
    supplier_code: str = Field(default="", max_length=20)
    supplier_search: str = Field(default="", max_length=250)


class Contents(Input):
    request_id: UUID = Field(default_factory=uuid4)
    header: Header = Field(default_factory=Header)
    items: list[stock_issues.Line] = Field(default_factory=list, max_length=500)


class EditHeader(Input):
    action: Literal["header"]
    expected: Header
    value: Header


class Add(Input):
    action: Literal["add"]
    code: str = Field(min_length=1, max_length=20)


class Quantity(Input):
    action: Literal["quantity"]
    code: str = Field(min_length=1, max_length=20)
    expected: int = Field(ge=1, le=999999)
    quantity: int = Field(ge=0, le=999999)


class Save(Input):
    version: int = Field(ge=0)


class Draft(SharedDraft[Contents]):
    def snapshot(self):
        return {**self.state(), "contents": self.data.model_dump(), "code": self.saved}

    def product_name(self):
        if not self.data.items:
            return ""
        code = self.data.items[0].product_code
        return next((p["tensp"] for p in self.lookups["products"] if p["masp"] == code), code)

    def choice(self):
        return dict(selection=self.selection, slot=self.slot, opened_at=self.opened_at,
                    quantity=sum(line.quantity for line in self.data.items), product=self.product_name())

    def change(self, edit):
        self.editable()
        if isinstance(edit, EditHeader):
            if self.data.header != edit.expected:
                raise HTTPException(409, CONFLICT)
            supplier = edit.value.supplier_code
            if supplier and (edit.value.kind != "TRA_NCC" or
                             not any(s["code"] == supplier for s in self.lookups["suppliers"])):
                raise HTTPException(422, "Kiểm tra nhà cung cấp nhận hàng trả.")
            self.data.header = edit.value
        else:
            lines = self.data.items
            line = next((item for item in lines if item.product_code == edit.code), None)
            if isinstance(edit, Add):
                quantity = line.quantity + 1 if line else 1
            else:
                if not line or line.quantity != edit.expected:
                    raise HTTPException(409, CONFLICT)
                quantity = edit.quantity
            stock = next((p["stock"] for p in self.lookups["products"] if p["masp"] == edit.code), 0)
            if quantity > min(stock, 999999):
                raise HTTPException(422, "Số lượng xuất vượt quá tồn khả dụng.")
            if not line:
                if len(lines) >= 500:
                    raise HTTPException(422, "Mỗi phiếu có tối đa 500 mặt hàng.")
                lines.append(stock_issues.Line(product_code=edit.code, quantity=quantity))
            elif quantity:
                line.quantity = quantity
            else:
                lines.remove(line)
        self.updated_at = datetime.now(timezone.utc)
        self.notify()


class IssueDrafts(PairedDrafts[Draft]):
    expired = "Phiên xuất đã đóng hoặc hết hạn. Hãy kiểm tra danh sách phiếu xuất và bản nháp."
    missing = "Không tìm thấy phiếu xuất chờ ghép. Hãy tạo phiếu xuất trên máy kia bằng cùng tài khoản."


def staff(context: AuthenticatedContext = Depends(get_authenticated_context, scope="function")):
    stock_issues.authorize(context, "can_create")
    return context


def registry(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return request.app.state.issue_drafts


Staff = Annotated[AuthenticatedContext, Depends(staff, scope="function")]
Registry = Annotated[IssueDrafts, Depends(registry)]


@router.post("")
async def start(context: Staff, drafts: Registry):
    lookups = await run_in_threadpool(stock_issues.lookups, context)
    user = owner(context)
    return drafts.attach(Draft(user, Contents(), lookups, drafts.next_slot(user)), context)


@router.get("")
async def recoveries(context: Staff, drafts: Registry):
    return {"items": [
        {"id": d.recovery_id, "updated_at": d.updated_at, "product": d.first_product or d.product_name(),
         "supplier": d.data.header.supplier_search, "quantity": sum(line.quantity for line in d.data.items)}
        for d in drafts.recoverable(owner(context))
    ]}


@router.post("/join")
async def join(data: Join, request: Request, context: Staff, drafts: Registry):
    return await drafts.join(data, request, context)


@router.get("/{handle}")
async def read(handle: str, context: Staff, drafts: Registry):
    return drafts.get(handle, context).snapshot()


@router.get("/{handle}/events")
async def events(handle: str, request: Request, context: Staff, drafts: Registry):
    return event_stream(handle, request, context, drafts)


@router.post("/{handle}/allow")
async def allow(handle: str, context: Staff, drafts: Registry):
    return drafts.allow(handle, context)


@router.post("/{handle}/disconnect")
async def disconnect(handle: str, context: Staff, drafts: Registry):
    return drafts.disconnect(handle, context)


@router.post("/{handle}/change")
async def change(handle: str, data: Add | Quantity | EditHeader, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    draft.change(data)
    drafts.touch(draft)
    return draft.snapshot()


@router.post("/{handle}/leave")
async def leave(handle: str, context: Staff, drafts: Registry, data: EditHeader | None = None):
    draft = drafts.get(handle, context)
    if data and data.expected == draft.data.header:
        draft.change(data)
    drafts.detach(draft, handle, reopen=True)
    return {"parked": not draft.members and bool(draft.data.items)}


@router.post("/{key}/resume")
async def resume(key: str, context: Staff, drafts: Registry):
    user = owner(context)
    drafts.find_recovery(user, key)
    lookups = await run_in_threadpool(stock_issues.lookups, context)
    previous = drafts.find_recovery(user, key)
    draft = Draft(user, previous.data, lookups, drafts.next_slot(user, previous))
    if previous.selection is None and len(previous.members) < 2:
        draft.selection = None
    drafts.retire(previous)
    return drafts.attach(draft, context)


@router.post("/{key}/discard")
async def discard(key: str, context: Staff, drafts: Registry):
    drafts.retire(drafts.find_recovery(owner(context), key))
    return {"discarded": True}


@router.post("/{handle}/save")
async def save(handle: str, data: Save, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    if draft.saved:
        return {"code": draft.saved}
    draft.editable()
    if data.version != draft.version:
        raise HTTPException(409, CONFLICT)
    form = draft.data
    try:
        payload = stock_issues.Issue(request_id=form.request_id, kind=form.header.kind,
                                     supplier_code=form.header.supplier_code or None,
                                     reason=form.header.reason, items=form.items)
    except ValidationError:
        raise HTTPException(422, "Hãy kiểm tra loại xuất, lý do, nhà cung cấp và các mặt hàng.") from None
    draft.saving = True
    draft.notify()
    try:
        result = await run_in_threadpool(stock_issues.create, payload, context)
        draft.saved = result["code"]
        draft.selection = None
        draft.release()
        return result
    finally:
        draft.saving = False
        draft.notify()
        drafts.touch(draft)
