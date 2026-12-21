"""Single-process, session-bound forms with account-bound recovery after leaving."""
from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Generic, TypeVar

from fastapi import HTTPException

from backend.app import AuthenticatedContext
from backend.routes.invoice_drafts import IDLE_SECONDS, MAX_DRAFTS, MAX_RECOVERIES, RECOVERY_SECONDS


def token():
    return secrets.token_urlsafe(24)


def owner(context: AuthenticatedContext):
    return context.principal["user"]["username"].strip().casefold()


T = TypeVar("T")


@dataclass
class FormDraft(Generic[T]):
    username: str
    session: str = ""
    contents: T | None = None
    handle: str = ""
    version: int = 0
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    timer: asyncio.TimerHandle | None = None
    saving: bool = False
    saved: str | None = None

    def ensure_open(self):
        if self.saving or self.saved:
            raise HTTPException(409, "Biểu mẫu đang lưu hoặc đã được lưu.")

    def update(self, version: int, contents: T | None):
        self.ensure_open()
        if version > self.version:
            self.version = version
            self.contents = contents
            self.updated_at = datetime.now(timezone.utc)

    def release(self):
        self.contents = None


D = TypeVar("D", bound=FormDraft)


class FormDrafts(Generic[D]):
    def __init__(self):
        self.active: dict[str, D] = {}
        self.parked: dict[str, D] = {}

    def touch(self, draft: D):
        if draft.timer:
            draft.timer.cancel()
        draft.timer = asyncio.get_running_loop().call_later(IDLE_SECONDS, self.park, draft)

    def open(self, draft: D, session: str):
        if sum(d.username == draft.username and not d.saved for d in self.active.values()) >= MAX_DRAFTS:
            raise HTTPException(429, "Hãy đóng bớt biểu mẫu đang mở.")
        draft.handle, draft.session, draft.version = token(), session, 0
        self.active[draft.handle] = draft
        self.touch(draft)
        return draft.handle

    def park(self, draft: D):
        if draft.saving:
            self.touch(draft)
            return False
        if draft.timer:
            draft.timer.cancel()
        self.active.pop(draft.handle, None)
        if draft.saved or draft.contents is None:
            draft.release()
            return False
        mine = [key for key, d in self.parked.items() if d.username == draft.username]
        if len(mine) >= MAX_RECOVERIES:
            self.discard(mine[0])
        key = token()
        draft.session = ""
        self.parked[key] = draft
        draft.timer = asyncio.get_running_loop().call_later(RECOVERY_SECONDS, self.discard, key)
        return True

    def discard(self, key: str):
        draft = self.parked.pop(key)
        if draft.timer:
            draft.timer.cancel()
        draft.release()

    def get(self, key: str, context: AuthenticatedContext, *, parked=False):
        draft = (self.parked if parked else self.active).get(key)
        if (not draft or draft.username != owner(context)
                or (not parked and draft.session != context.session_id)):
            raise HTTPException(404, "Biểu mẫu đã đóng hoặc hết hạn. Hãy kiểm tra danh sách bản nháp.")
        return draft

    def resume(self, key: str, context: AuthenticatedContext):
        # Rotate the handle and consume the recovery together, after all awaited checks.
        draft = self.get(key, context, parked=True)
        self.open(draft, context.session_id)
        del self.parked[key]
        return draft.handle
