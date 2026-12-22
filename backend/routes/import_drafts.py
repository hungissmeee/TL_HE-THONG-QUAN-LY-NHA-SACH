"""Two-device purchase receipts. Only /save records a stock movement."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.paired_drafts import Join, PairedDrafts, SharedDraft, event_stream, owner
from backend.routes import imports

router = APIRouter(prefix="/api/v1/import-drafts", tags=["imports"])
CONFLICT = "Máy kia đã thay đổi phiếu nhập. Hãy kiểm tra lại trước khi tiếp tục."


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Code = Annotated[str, Field(min_length=1, max_length=20)]


class Line(Input):
    product_code: Code
    quantity: int = Field(ge=1, le=999999)
    # Incomplete prices and VAT are valid while typing. ImportCreate validates on save.
    price: str = Field(max_length=40)
    vat: str = Field(max_length=40)


class Contents(Input):
    supplier_code: str = Field(max_length=20)
    supplier_search: str = Field(max_length=250)
    supplier_invoice: str = Field(max_length=50)
    import_type: Literal["Nhập mua", "Nhập bổ sung", "Nhập khác"]
    product: str = Field(max_length=200)
    items: list[Line] = Field(max_length=500)


class Update(Input):
    version: int = Field(gt=0)
    contents: Contents


class Add(Input):
    action: Literal["add"]
    code: Code


class Quantity(Input):
    action: Literal["quantity"]
    code: Code
    expected: int = Field(ge=1, le=999999)
    quantity: int = Field(ge=0, le=999999)
    expected_price: str | None = Field(default=None, max_length=40)
    expected_vat: str | None = Field(default=None, max_length=40)


class Cell(Input):
    action: Literal["price", "vat"]
    code: Code
    expected: str = Field(max_length=40)
    value: str = Field(max_length=40)


class Header(Input):
    action: Literal["supplier_invoice", "import_type"]
    expected: str = Field(max_length=50)
    value: str = Field(max_length=50)


class Supplier(Input):
    action: Literal["supplier"]
    expected_code: str = Field(max_length=20)
    expected_search: str = Field(max_length=250)
    code: str = Field(max_length=20)
    search: str = Field(max_length=250)


class Leave(Input):
    fields: list[Cell | Header | Supplier] = Field(default_factory=list, max_length=1003)


class Save(Input):
    version: int = Field(ge=0)


class Receipt(SharedDraft[Contents]):
    def snapshot(self):
        return {**self.state(), "contents": self.data.model_dump(), "mapn": self.saved}

    def product_name(self):
        return self.data.product

    def choice(self):
        return dict(selection=self.selection, slot=self.slot, opened_at=self.opened_at,
                    quantity=sum(line.quantity for line in self.data.items), product=self.product_name())

    def legacy_update(self, edit):
        # Older, single-screen clients sent the whole form. Never let one replace a shared receipt.
        self.editable()
        if self.connected_once:
            raise HTTPException(409, CONFLICT)
        if edit.version > self.version:
            self.version = edit.version
            self.data = edit.contents
            self.updated_at = datetime.now(timezone.utc)

    def change(self, edit):
        self.editable()
        data = self.data
        if isinstance(edit, Supplier):
            if (data.supplier_code, data.supplier_search) != (edit.expected_code, edit.expected_search):
                raise HTTPException(409, CONFLICT)
            if edit.code and not any(s["code"] == edit.code for s in self.lookups["suppliers"]):
                raise HTTPException(409, "Hãy chọn nhà cung cấp trong danh sách.")
            data.supplier_code, data.supplier_search = edit.code, edit.search
        elif isinstance(edit, Header):
            if getattr(data, edit.action) != edit.expected:
                raise HTTPException(409, CONFLICT)
            if edit.action == "import_type" and edit.value not in self.lookups["import_types"]:
                raise HTTPException(422, "Loại phiếu nhập không hợp lệ.")
            setattr(data, edit.action, edit.value)
        else:
            line = next((x for x in data.items if x.product_code == edit.code), None)
            if isinstance(edit, Add):
                if line:
                    if line.quantity >= 999999:
                        raise HTTPException(422, "Số lượng tối đa là 999.999.")
                    line.quantity += 1
                else:
                    product = next((p for p in self.lookups["products"] if p["masp"] == edit.code), None)
                    if not product or len(data.items) >= 500:
                        raise HTTPException(422, "Sản phẩm không hợp lệ hoặc phiếu đã đủ 500 mặt hàng.")
                    data.items.append(Line(product_code=edit.code, quantity=1,
                                           price=str(product.get("price") or 0), vat=str(product.get("vat") or 0)))
            elif not line or getattr(line, edit.action) != edit.expected:
                raise HTTPException(409, CONFLICT)
            elif isinstance(edit, Quantity):
                if edit.quantity:
                    line.quantity = edit.quantity
                elif (line.price, line.vat) != (edit.expected_price, edit.expected_vat):
                    # Removing a row discards both cells, so check those too.
                    raise HTTPException(409, CONFLICT)
                else:
                    data.items.remove(line)
            else:
                setattr(line, edit.action, edit.value)
            if isinstance(edit, (Add, Quantity)):
                first = data.items[0].product_code if data.items else ""
                data.product = next((p["tensp"] for p in self.lookups["products"] if p["masp"] == first), first)
        self.updated_at = datetime.now(timezone.utc)
        self.notify()


class ImportDrafts(PairedDrafts[Receipt]):
    expired = "Phiên nhập đã đóng hoặc hết hạn. Hãy kiểm tra danh sách phiếu nhập và bản nháp."
    missing = "Không tìm thấy phiếu nhập chờ ghép. Hãy chọn Lập phiếu nhập trên máy kia bằng cùng tài khoản nhân viên."


def staff(context: AuthenticatedContext = Depends(get_authenticated_context, scope="function")):
    imports._require_create(context)
    return context


def registry(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return request.app.state.import_drafts


Staff = Annotated[AuthenticatedContext, Depends(staff, scope="function")]
Registry = Annotated[ImportDrafts, Depends(registry)]


@router.post("")
async def start(context: Staff, drafts: Registry):
    lookups = await run_in_threadpool(imports.import_lookups, context)
    data = Contents(items=[], supplier_code="", supplier_search="", supplier_invoice="",
                    import_type=lookups["import_types"][0], product="")
    return drafts.attach(Receipt(owner(context), data, lookups, drafts.next_slot(owner(context))), context)


@router.get("")
async def recoveries(context: Staff, drafts: Registry):
    entries = drafts.recoverable(owner(context))
    return {"items": [
        {"id": d.recovery_id, "updated_at": d.updated_at, "product": d.data.product,
         "supplier": d.data.supplier_search, "quantity": sum(line.quantity for line in d.data.items)}
        for d in sorted(entries, key=lambda d: d.updated_at, reverse=True)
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
async def change(handle: str, data: Add | Quantity | Cell | Header | Supplier | Update,
                 context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    if isinstance(data, Update):
        draft.legacy_update(data)
    else:
        draft.change(data)
    drafts.touch(draft)
    return draft.snapshot()


@router.post("/{handle}/leave")
async def leave(handle: str, context: Staff, drafts: Registry, data: Leave | Update | None = None):
    draft = drafts.get(handle, context)
    if isinstance(data, Update):
        draft.legacy_update(data)
    elif data:
        for edit in data.fields:
            try:
                draft.change(edit)
            except HTTPException:
                # A departing tab must never overwrite an edit made by the other member.
                continue
    drafts.detach(draft, handle, reopen=True)
    return {"parked": not draft.members and bool(draft.data.items)}


@router.post("/{key}/resume")
async def resume(key: str, context: Staff, drafts: Registry):
    username = owner(context)
    drafts.find_recovery(username, key)
    lookups = await run_in_threadpool(imports.import_lookups, context)
    previous = drafts.find_recovery(username, key)
    data = previous.data
    draft = Receipt(username, data, lookups, drafts.next_slot(username, previous))
    if previous.selection is None and len(previous.members) < 2:
        draft.selection = None
    drafts.retire(previous)
    return {**drafts.attach(draft, context), "contents": data}


@router.post("/{key}/discard")
async def discard(key: str, context: Staff, drafts: Registry):
    drafts.retire(drafts.find_recovery(owner(context), key))
    return {"discarded": True}


@router.post("/{handle}/save")
async def save(handle: str, data: Save | imports.ImportCreate, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    if draft.saved:
        return {"mapn": draft.saved, "created": True}
    draft.editable()
    if isinstance(data, Save):
        if data.version != draft.version:
            raise HTTPException(409, CONFLICT)
        form = draft.data
        try:
            payload = imports.ImportCreate(supplier_code=form.supplier_code,
                                          supplier_invoice=form.supplier_invoice.strip() or None,
                                          import_type=form.import_type, items=[x.model_dump() for x in form.items])
        except ValidationError:
            raise HTTPException(422, "Hãy kiểm tra nhà cung cấp, số lượng, giá nhập và VAT.") from None
    elif draft.connected_once:
        raise HTTPException(409, CONFLICT)
    else:
        payload = data
    draft.saving = True
    draft.notify()
    try:
        result = await run_in_threadpool(imports.create_import, payload, context)
        draft.saved = result["mapn"]
        draft.selection = None
        draft.release()
        return result
    finally:
        draft.saving = False
        draft.notify()
        drafts.touch(draft)
