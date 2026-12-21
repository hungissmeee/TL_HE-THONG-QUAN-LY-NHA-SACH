"""Recover unfinished purchase receipts. Only /save records a stock movement."""
from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes import imports
from backend.routes.invoice_drafts import IDLE_SECONDS, MAX_DRAFTS, MAX_RECOVERIES, RECOVERY_SECONDS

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


def token():
    return secrets.token_urlsafe(24)


@dataclass
class Draft:
    username: str
    session: str
    contents: Contents | None = None
    handle: str = field(default_factory=token)
    version: int = 0
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    timer: asyncio.TimerHandle | None = None
    saving: bool = False
    saved: str | None = None

    def update(self, data: Update):
        if self.saving or self.saved:
            raise HTTPException(409, "Phiếu đang lưu hoặc đã được lưu.")
        if data.version > self.version:
            self.version = data.version
            self.contents = data.contents
            self.updated_at = datetime.now(timezone.utc)


class ImportDrafts:
    def __init__(self):
        self.active: dict[str, Draft] = {}
        self.parked: dict[str, Draft] = {}

    def touch(self, draft: Draft):
        if draft.timer:
            draft.timer.cancel()
        draft.timer = asyncio.get_running_loop().call_later(IDLE_SECONDS, self.park, draft)

    def open(self, context: AuthenticatedContext, contents: Contents | None = None):
        username = imports._identity(context)[0].casefold()
        if sum(d.username == username and not d.saved for d in self.active.values()) >= MAX_DRAFTS:
            raise HTTPException(429, "Hãy đóng bớt phiếu nhập đang mở.")
        draft = Draft(username, context.session_id, contents)
        self.active[draft.handle] = draft
        self.touch(draft)
        return draft.handle

    def park(self, draft: Draft):
        if draft.saving:
            self.touch(draft)
            return False
        if draft.timer:
            draft.timer.cancel()
        self.active.pop(draft.handle, None)
        if draft.saved or not draft.contents or not draft.contents.items:
            return False
        mine = [key for key, d in self.parked.items() if d.username == draft.username]
        if len(mine) >= MAX_RECOVERIES:
            self.discard(mine[0])
        recovery_id = token()
        draft.session = ""
        self.parked[recovery_id] = draft
        draft.timer = asyncio.get_running_loop().call_later(RECOVERY_SECONDS, self.discard, recovery_id)
        return True

    def discard(self, key: str):
        draft = self.parked.pop(key)
        if draft.timer:
            draft.timer.cancel()

    def get(self, key: str, context: AuthenticatedContext, *, parked=False):
        draft = (self.parked if parked else self.active).get(key)
        if (not draft or draft.username != imports._identity(context)[0].casefold()
                or (not parked and draft.session != context.session_id)):
            raise HTTPException(404, "Phiếu nhập đã đóng hoặc hết hạn. Hãy kiểm tra danh sách phiếu và bản nháp.")
        return draft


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
    return {"handle": drafts.open(context)}


@router.get("")
async def recoveries(context: Staff, drafts: Registry):
    username = imports._identity(context)[0].casefold()
    return {"items": [
        {"id": key, "updated_at": draft.updated_at, "product": draft.contents.product,
         "supplier": draft.contents.supplier_search, "quantity": sum(line.quantity for line in draft.contents.items)}
        for key, draft in drafts.parked.items() if draft.username == username
    ]}


@router.post("/{handle}/change")
async def change(handle: str, data: Update, context: Staff, drafts: Registry):
    draft = drafts.get(handle, context)
    draft.update(data)
    drafts.touch(draft)
    return {"version": draft.version}


@router.post("/{handle}/leave")
async def leave(handle: str, context: Staff, drafts: Registry, data: Update | None = None):
    draft = drafts.get(handle, context)
    # A large receipt may exceed the browser's keepalive quota on tab close.
    # In that case recover the last version already acknowledged by /change.
    if data:
        draft.update(data)
    elif draft.saving or draft.saved:
        raise HTTPException(409, "Phiếu đang lưu hoặc đã được lưu.")
    return {"parked": drafts.park(draft)}


@router.post("/{key}/resume")
async def resume(key: str, context: Staff, drafts: Registry):
    drafts.get(key, context, parked=True)
    lookups = await run_in_threadpool(imports.import_lookups, context)
    draft = drafts.get(key, context, parked=True)
    handle = drafts.open(context, draft.contents)
    drafts.discard(key)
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
        draft.contents = None
        return result
    finally:
        draft.saving = False
        drafts.touch(draft)
