"""Recover unfinished purchase receipts. Only /save records a stock movement."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.form_drafts import FormDraft, FormDrafts, owner
from backend.routes import imports

router = APIRouter(prefix="/api/v1/import-drafts", tags=["imports"])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Line(Input):
    product_code: str = Field(min_length=1, max_length=20)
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


ImportDrafts = FormDrafts[FormDraft[Contents]]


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
    return {"handle": drafts.open(FormDraft(owner(context)), context.session_id)}


@router.get("")
async def recoveries(context: Staff, drafts: Registry):
    username = owner(context)
    return {"items": [
        {"id": key, "updated_at": draft.updated_at, "product": draft.contents.product,
         "supplier": draft.contents.supplier_search, "quantity": sum(line.quantity for line in draft.contents.items)}
        for key, draft in drafts.parked.items() if draft.username == username
    ]}


@router.post("/{handle}/change")
async def change(handle: str, data: Update, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    draft.update(data.version, data.contents if data.contents.items else None)
    drafts.touch(draft)
    return {"version": draft.version}


@router.post("/{handle}/leave")
async def leave(handle: str, context: Staff, drafts: Registry, data: Update | None = None):
    draft = drafts.get(handle, context)
    # A large receipt may exceed the browser's keepalive quota on tab close.
    # In that case recover the last version already acknowledged by /change.
    if data:
        draft.update(data.version, data.contents if data.contents.items else None)
    elif draft.saving or draft.saved:
        raise HTTPException(409, "Phiếu đang lưu hoặc đã được lưu.")
    return {"parked": drafts.park(draft)}


@router.post("/{key}/resume")
async def resume(key: str, context: Staff, drafts: Registry):
    drafts.get(key, context, parked=True)
    lookups = await run_in_threadpool(imports.import_lookups, context)
    draft = drafts.get(key, context, parked=True)
    handle = drafts.resume(key, context)
    return {"handle": handle, "contents": draft.contents, "lookups": lookups}


@router.post("/{key}/discard")
async def discard(key: str, context: Staff, drafts: Registry):
    drafts.get(key, context, parked=True)
    drafts.discard(key)
    return {"discarded": True}


@router.post("/{handle}/save")
async def save(handle: str, data: imports.ImportCreate, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    if draft.saved:
        return {"mapn": draft.saved, "created": True}
    if draft.saving:
        raise HTTPException(409, "Phiếu nhập đang được lưu.")
    draft.saving = True
    try:
        result = await run_in_threadpool(imports.create_import, data, context)
        draft.saved = result["mapn"]
        draft.release()
        return result
    finally:
        draft.saving = False
        drafts.touch(draft)
