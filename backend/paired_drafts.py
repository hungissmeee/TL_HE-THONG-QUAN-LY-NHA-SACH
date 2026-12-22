"""Two authenticated devices can edit one versioned draft in the same API process."""
from __future__ import annotations

import asyncio
import secrets
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Generic, TypeVar

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext

MAX_DRAFTS = 5
IDLE_SECONDS = 30 * 60
RECOVERY_SECONDS = 24 * 60 * 60
MAX_RECOVERIES = 20


def owner(context):
    return context.principal["user"]["username"].strip().casefold()


class Join(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    selection: str | None = Field(default=None, min_length=1, max_length=64)


T = TypeVar("T")


def _new_selection() -> str:
    return secrets.token_urlsafe(16)


@dataclass
class SharedDraft(Generic[T]):
    username: str
    data: T
    lookups: dict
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
    saved: str | None = None
    changed: asyncio.Event = field(default_factory=asyncio.Event)
    expiry: asyncio.TimerHandle | None = None

    def notify(self):
        self.version += 1
        self.changed.set()
        self.changed = asyncio.Event()

    def state(self):
        return {
            "version": self.version, "saving": self.saving, "paired": len(self.members) == 2,
            "accepting": self.selection is not None, "slot": self.slot,
        }

    def editable(self):
        if self.saving or self.saved:
            raise HTTPException(409, "Chứng từ đang lưu hoặc đã được lưu.")

    def release(self):
        self.lookups = {}


D = TypeVar("D", bound=SharedDraft)


class PairedDrafts(Generic[D]):
    expired = "Phiên đã đóng hoặc hết hạn."
    missing = "Không tìm thấy phiên chờ ghép."

    def next_slot(self, username, previous=None):
        active = {d.slot for d in self.handles.values() if d.username == username and not d.saved and d is not previous}
        if len(active) >= MAX_DRAFTS:
            raise HTTPException(429, "Hãy đóng bớt phiên đang mở trước khi ghép máy.")
        return min(set(range(1, MAX_DRAFTS + 1)) - active)

    def __init__(self):
        self.handles: dict[str, D] = {}
        self.parked: dict[str, D] = {}

    def retire(self, draft: D):
        if draft.expiry:
            draft.expiry.cancel()
        self.parked.pop(draft.recovery_id, None)
        for handle in draft.members:
            del self.handles[handle]
        draft.members.clear()
        draft.notify()

    def expire(self, draft: D):
        if draft.saving:
            self.touch(draft)
            return
        if len(draft.members) == 2 and not draft.saved:
            draft.selection = _new_selection()
        self.retire(draft)
        if draft.saved or not draft.data.items:
            return
        # Keep only the cart and a short label, never the whole product catalogue.
        draft.first_product = draft.product_name()
        draft.release()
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
                    and not draft.saving and not draft.saved and draft.data.items
                    and handle == next(iter(draft.members))):
                yield draft

    def find_recovery(self, username: str, recovery_id: str):
        for draft in self.recoverable(username):
            if draft.recovery_id == recovery_id:
                return draft
        raise HTTPException(404, "Bản nháp đã được mở, đã xóa hoặc hết hạn. Hãy kiểm tra lại danh sách.")

    def touch(self, draft: D):
        if draft.expiry:
            draft.expiry.cancel()
        draft.expiry = asyncio.get_running_loop().call_later(IDLE_SECONDS, self.expire, draft)

    def get(self, handle: str, context: AuthenticatedContext):
        draft = self.handles.get(handle)
        if (not draft or draft.members.get(handle) != context.session_id
                or draft.username != owner(context)):
            raise HTTPException(404, self.expired)
        return draft

    def waiting(self, context: AuthenticatedContext, selection: str | None):
        username = owner(context)
        for handle, draft in self.handles.items():
            if (draft.username == username and len(draft.members) == 1
                    and draft.members[handle] != context.session_id and draft.listeners[handle]
                    and not draft.saving and not draft.saved and draft.selection
                    and (selection is None or selection == draft.selection)):
                yield draft, draft.members[handle]

    def attach(self, draft: D, context: AuthenticatedContext):
        handle = secrets.token_urlsafe(24)
        draft.members[handle] = context.session_id
        self.handles[handle] = draft
        if len(draft.members) == 2:
            draft.selection = None
            draft.notify()
        self.touch(draft)
        return {"handle": handle, "lookups": draft.lookups, "draft": draft.snapshot()}

    def detach(self, draft: D, handle: str, *, reopen: bool):
        draft.editable()
        del self.handles[handle]
        del draft.members[handle]
        if not draft.members:
            self.expire(draft)
            return
        # A voluntary exit frees the slot. Never reuse a choice from an earlier pairing.
        draft.selection = _new_selection() if reopen else None
        draft.notify()

    async def join(self, data, request, context):
        # An open stream may outlive a logout. Check the other login without refreshing it.
        peers = {sid for _, sid in self.waiting(context, data.selection)}
        active = {sid for sid in peers if await run_in_threadpool(request.app.state.session_store.is_active, sid)}
        # Recheck after the SQL calls. No await between finding a free slot and claiming it.
        candidates = [draft for draft, sid in self.waiting(context, data.selection) if sid in active]
        if not candidates:
            if data.selection is not None:
                raise HTTPException(404, "Phiên đã chọn không còn chờ ghép. Hãy kiểm tra lại trên máy kia.")
            raise HTTPException(404, self.missing)
        if len(candidates) > 1:
            return {"choices": [draft.choice() for draft in candidates]}
        return self.attach(candidates[0], context)

    def allow(self, handle, context):
        draft = self.get(handle, context)
        draft.editable()
        if len(draft.members) > 1:
            raise HTTPException(409, "Phiên đã có hai thiết bị.")
        draft.selection = _new_selection()
        draft.notify()
        self.touch(draft)
        return draft.snapshot()

    def disconnect(self, handle, context):
        draft = self.get(handle, context)
        draft.editable()
        if len(draft.members) == 1:
            draft.selection = None
            draft.notify()
        else:
            other = next(member for member in draft.members if member != handle)
            self.detach(draft, other, reopen=False)
        return draft.snapshot()


async def revisions(draft: SharedDraft, handle: str):
    # Only offer a register while its editor is actually connected.
    draft.connected_once = True
    draft.listeners[handle] += 1
    try:
        async for event in _revision_events(draft, handle):
            yield event
    finally:
        draft.listeners[handle] -= 1
        if not draft.listeners[handle]:
            del draft.listeners[handle]


async def _revision_events(draft: SharedDraft, handle: str):
    # No business data on the stream. A read checks the
    # session and permissions again, including after an EventSource reconnect.
    while True:
        changed = draft.changed
        yield f"retry: 1500\ndata: {draft.version}\n\n"
        if handle not in draft.members or draft.saved:
            return
        while not changed.is_set():
            try:
                await asyncio.wait_for(changed.wait(), timeout=20)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"


def event_stream(handle, request, context, drafts):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Kết nối không hợp lệ.")
    draft = drafts.get(handle, context)
    return StreamingResponse(
        revisions(draft, handle), media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store, no-transform", "X-Accel-Buffering": "no"},
    )
