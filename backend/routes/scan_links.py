"""Relay scans between two staff logins. Only the form owner can save the document."""
from __future__ import annotations

import asyncio
import json
import secrets
from dataclasses import dataclass, field
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes import imports, products, stock_issues
from backend.routes.common import require_page

Scope = Literal["imports", "products", "stock_issues"]
Target = Literal["receipt", "barcode", "isbn", "issue"]
router = APIRouter(prefix="/api/v1/scan-links/{scope}", tags=["scanning"])
CLOSED = "Phiên quét đã đóng. Hãy ghép lại thiết bị."


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Start(Input):
    target: Target


class Join(Input):
    selection: str | None = Field(default=None, max_length=64)


class Scan(Input):
    code: str = Field(min_length=1, max_length=50)
    upc: bool = False


class Reply(Input):
    id: int
    error: bool
    text: str = Field(max_length=400)
    aliases: list[Annotated[str, Field(min_length=1, max_length=50)]] = Field(default_factory=list, max_length=4)


def staff(scope: Scope, context: AuthenticatedContext = Depends(get_authenticated_context, scope="function")):
    if scope == "imports":
        imports._require_create(context)
    elif scope == "stock_issues":
        stock_issues.authorize(context, "can_create")
    else:
        require_page(context, "products")
        permissions = products._service(context).get_permissions()
        if not (permissions.get("can_add") or permissions.get("can_edit")):
            raise HTTPException(403, "Tài khoản không có quyền thêm hoặc sửa sản phẩm.")
    return context


Staff = Annotated[AuthenticatedContext, Depends(staff, scope="function")]


def token():
    return secrets.token_urlsafe(24)


@dataclass
class Link:
    scope: Scope
    target: Target
    username: str
    owner: str
    slot: int
    host: str = field(default_factory=token)
    selection: str = field(default_factory=token)
    phone: str | None = None
    peer: str | None = None
    streams: dict[str, asyncio.Queue] = field(default_factory=dict)
    serial: int = 0
    pending: asyncio.Future | None = None
    expiry: asyncio.TimerHandle | None = None

    def send(self, handle: str, **message):
        if handle in self.streams:
            self.streams[handle].put_nowait(message)

    def waiting(self, context: AuthenticatedContext, selection: str | None):
        return (not self.phone and self.host in self.streams and self.owner != context.session_id
                and (selection is None or self.selection == selection))


class ScanLinks:
    def __init__(self):
        self.links: dict[str, Link] = {}

    def touch(self, link: Link):
        if link.expiry:
            link.expiry.cancel()
        link.expiry = asyncio.get_running_loop().call_later(1800, self.leave, link.host)

    def leave(self, handle: str):
        link = self.links.pop(handle, None)
        if not link:
            return
        link.send(handle, closed=True)
        if link.pending and not link.pending.done():
            link.pending.set_result({"error": True, "text": CLOSED})
        if handle == link.host:
            if link.expiry:
                link.expiry.cancel()
            if link.phone:
                self.links.pop(link.phone, None)
                link.send(link.phone, closed=True)
        else:
            link.phone = link.peer = None
            link.selection = token()
            link.send(link.host, paired=False)

    def active(self, scope: Scope, context: AuthenticatedContext):
        username = imports._identity(context)[0].casefold()
        return [link for key, link in self.links.items()
                if key == link.host and link.scope == scope and link.username == username]

    def get(self, handle: str, context: AuthenticatedContext, scope: Scope):
        link = self.links.get(handle)
        if (not link or link.scope != scope or link.username != imports._identity(context)[0].casefold()
                or context.session_id != (link.owner if handle == link.host else link.peer)):
            raise HTTPException(404, CLOSED)
        return link

    def drop_if_offline(self, handle: str):
        link = self.links.get(handle)
        if link and handle not in link.streams:
            self.leave(handle)

    async def events(self, link: Link, handle: str):
        if self.links.get(handle) is not link:
            yield 'data: {"closed": true}\n\n'
            return
        queue = asyncio.Queue()
        link.send(handle, closed=True)
        link.streams[handle] = queue
        queue.put_nowait({"paired": bool(link.phone)})
        try:
            while True:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=20)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield "data: " + json.dumps(message) + "\n\n"
                if message.get("closed"):
                    break
        finally:
            if link.streams.get(handle) is queue:
                del link.streams[handle]
                asyncio.get_running_loop().call_later(8, self.drop_if_offline, handle)


def registry(request: Request) -> ScanLinks:
    return request.app.state.scan_links


Registry = Annotated[ScanLinks, Depends(registry)]


@router.post("/start")
async def start(scope: Scope, data: Start, context: Staff, links: Registry):
    if scope != {"receipt": "imports", "issue": "stock_issues"}.get(data.target, "products"):
        raise HTTPException(422, "Ô nhận mã không hợp lệ.")
    slots = {link.slot for link in links.active(scope, context)}
    if len(slots) >= 5:
        raise HTTPException(429, "Hãy đóng bớt phiên quét trước khi ghép thiết bị.")
    link = Link(scope, data.target, imports._identity(context)[0].casefold(),
                context.session_id, min(set(range(1, 6)) - slots))
    links.links[link.host] = link
    links.touch(link)
    asyncio.get_running_loop().call_later(10, links.drop_if_offline, link.host)
    return {"handle": link.host, "slot": link.slot, "target": link.target}


@router.post("/join")
async def join(scope: Scope, data: Join, context: Staff, links: Registry, request: Request):
    candidates = [link for link in links.active(scope, context) if link.waiting(context, data.selection)]
    store = request.app.state.session_store
    active = {sid for sid in {link.owner for link in candidates} if await run_in_threadpool(store.is_active, sid)}
    # Claim the slot only after checking that the screen is still waiting.
    choices = [link for link in candidates if link.owner in active and link.host in links.links
               and link.waiting(context, data.selection)]
    if not choices:
        raise HTTPException(404, "Không tìm thấy phiên quét đang chờ trên máy kia.")
    if len(choices) > 1:
        return {"choices": [{"selection": x.selection, "target": x.target, "slot": x.slot} for x in choices]}
    link = choices[0]
    link.phone, link.peer = token(), context.session_id
    links.links[link.phone] = link
    links.touch(link)
    link.send(link.host, paired=True)
    asyncio.get_running_loop().call_later(10, links.drop_if_offline, link.phone)
    return {"handle": link.phone, "target": link.target, "slot": link.slot}


@router.get("/{handle}/events")
async def events(scope: Scope, handle: str, context: Staff, links: Registry, request: Request):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Kết nối không hợp lệ.")
    link = links.get(handle, context, scope)
    return StreamingResponse(links.events(link, handle), media_type="text/event-stream",
                             headers={"Cache-Control": "private, no-store, no-transform", "X-Accel-Buffering": "no"})


@router.post("/{handle}/scan")
async def scan(scope: Scope, handle: str, data: Scan, context: Staff, links: Registry, request: Request):
    link = links.get(handle, context, scope)
    if handle != link.phone or not await run_in_threadpool(request.app.state.session_store.is_active, link.owner):
        raise HTTPException(404, CLOSED)
    links.get(handle, context, scope)
    if link.pending or link.host not in link.streams:
        raise HTTPException(409, "Máy nhận chưa sẵn sàng. Hãy thử lại.")
    if not data.code.strip() or not data.code.isprintable():
        raise HTTPException(422, "Mã quét không hợp lệ.")
    links.touch(link)
    link.serial += 1
    link.pending = asyncio.get_running_loop().create_future()
    link.send(link.host, id=link.serial, code=data.code.strip(), upc=data.upc)
    try:
        # The host resolves the code against its own current form. Never replay
        # a scan on reconnect, as it could count a physical unit twice.
        return await asyncio.wait_for(link.pending, timeout=8)
    except asyncio.TimeoutError:
        raise HTTPException(409, "Chưa nhận được xác nhận. Kiểm tra máy kia trước khi quét lại.")
    finally:
        link.pending = None


@router.post("/{handle}/reply")
async def reply(scope: Scope, handle: str, data: Reply, context: Staff, links: Registry):
    link = links.get(handle, context, scope)
    if handle != link.host or data.id != link.serial or not link.pending or link.pending.done():
        raise HTTPException(409, "Lượt quét đã kết thúc.")
    result = {"text": data.text, "error": data.error}
    if link.target in ("receipt", "issue") and not data.error and data.aliases:
        result["aliases"] = data.aliases
    link.pending.set_result(result)
    return {"received": True}


@router.post("/{handle}/leave")
async def leave(scope: Scope, handle: str, context: Staff, links: Registry):
    # Filling a product field closes the receiver before the phone exits.
    if handle in links.links:
        links.get(handle, context, scope)
        links.leave(handle)
    return {"left": True}
