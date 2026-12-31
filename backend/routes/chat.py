"""Private customer support, shared by the storefront and authorized staff."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Annotated

from anyio import from_thread
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from fastapi.responses import StreamingResponse

from backend.online_time import as_vietnam_time
from backend.app import AuthenticatedContext, get_authenticated_context
from backend.ghn_orders import transaction
from backend.order_support import Message
from backend.routes.common import require_page
from backend.routes.storefront import (
    _require_customer_code, get_online_db, get_store_session, require_store_mutation,
)


class ChatEvents:
    """One event loop per API worker. Coalesce bursts without buffering message bodies."""

    def __init__(self):
        self.listeners: dict[str | None, set[asyncio.Event]] = defaultdict(set)

    def publish(self, customer: str):
        for audience in (customer, None):  # None is the staff inbox.
            for wake in self.listeners.get(audience, ()):
                wake.set()

    async def stream(self, customer: str | None):
        wake = asyncio.Event()
        self.listeners[customer].add(wake)
        try:
            # Subscribe before the initial sync so a concurrent commit cannot be lost.
            yield "retry: 1500\ndata: sync\n\n"
            while True:
                try:
                    await asyncio.wait_for(wake.wait(), timeout=20)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                else:
                    wake.clear()
                    yield "data: sync\n\n"
        finally:
            self.listeners[customer].remove(wake)
            if not self.listeners[customer]:
                del self.listeners[customer]


def _private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/api/v1", tags=["chat"], dependencies=[Depends(_private)])
Cursor = Annotated[int, Query(ge=0, le=2147483647)]
Customer = Annotated[str, Path(pattern=r"^[a-zA-Z0-9_-]{1,20}$")]


def _events(request, customer):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Kết nối không hợp lệ.")
    # Only a signal crosses this connection. Every read rechecks current SQL/session rights.
    return StreamingResponse(
        request.app.state.chat_events.stream(customer), media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/storefront/chat/events")
def customer_events(request: Request, session: dict = Depends(get_store_session)):
    return _events(request, _require_customer_code(session))


@router.get("/chat/events")
def staff_events(request: Request,
                 context: AuthenticatedContext = Depends(get_authenticated_context, scope="function")):
    # Release the staff SQL connection before starting the long-lived response.
    require_page(context, "chat")
    return _events(request, None)


@router.get("/chat/conversations")
def inbox(pending: bool = False, keyword: str = Query("", max_length=150),
          offset: int = Query(0, ge=0, le=2147483647), limit: int = Query(30, ge=1, le=100),
          context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "chat")
    # Search across all pages. The navigation badge always represents the entire inbox.
    matches = """
        (? = 0 OR CHO_TRA_LOI = 1)
        AND (? = N'' OR CHARINDEX(?, HOTEN COLLATE Vietnamese_CI_AI) > 0 OR CHARINDEX(?, MAKH) > 0)
    """
    keyword = keyword.strip()
    params = (int(pending), keyword, keyword, keyword)
    with transaction(context.db.get_connection()) as cursor:
        cursor.execute(f"""
            SELECT COUNT(CASE WHEN {matches} THEN 1 END), COALESCE(SUM(CHO_TRA_LOI), 0)
            FROM dbo.vw_HopThuHoTro;
        """, *params)
        total, waiting = cursor.fetchone()
        cursor.execute(f"""
            SELECT MAKH, HOTEN, TRICH_DOAN, NGAY_GUI, CHO_TRA_LOI, MANV, TENNV
            FROM dbo.vw_HopThuHoTro WHERE {matches}
            ORDER BY MATIN DESC OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """, *params, offset, limit)
        rows = cursor.fetchall()
    return {"total": total, "pending": waiting, "items": [
        {"customer_code": r.MAKH, "name": r.HOTEN, "preview": r.TRICH_DOAN,
         "sent_at": as_vietnam_time(r.NGAY_GUI), "pending": bool(r.CHO_TRA_LOI), **_employee(r)} for r in rows
    ]}


def _employee(row):
    if row.MANV is None:
        return {}
    return {"employee_code": row.MANV, "employee_name": row.TENNV}


def _messages(db, customer, before, after, *, staff=False):
    if before and after:
        raise HTTPException(422, "Chỉ chọn một mốc tin nhắn.")
    direction = "ASC" if after else "DESC"
    # The storefront SQL user can only read the anonymous view.
    source = ("MANV, TENNV FROM dbo.vw_TinNhanHoTroNoiBo" if staff
              else "NHAN_VIEN FROM dbo.vw_TinNhanHoTro")
    with transaction(db) as cursor:
        cursor.execute(f"""
            SELECT TOP (41) MATIN, NOI_DUNG, NGAY_GUI, {source}
            WHERE MAKH = ? AND MATIN > ? AND (? = 0 OR MATIN < ?)
            ORDER BY MATIN {direction};
        """, customer, after, before, before)
        rows = cursor.fetchall()
    batch = rows[:40]
    if not after:
        batch.reverse()
    items = []
    for row in batch:
        from_staff = row.MANV is not None if staff else row.NHAN_VIEN
        item = {"id": row.MATIN, "text": row.NOI_DUNG, "sent_at": as_vietnam_time(row.NGAY_GUI),
                "sender": "staff" if from_staff else "customer"}
        if staff:
            item.update(_employee(row))
        items.append(item)
    return {"customer_code": customer, "more": len(rows) > 40, "items": items}


def _send(request, db, customer, payload):
    with transaction(db) as cursor:
        cursor.execute("EXEC dbo.sp_GuiTinNhanHoTro ?, ?, ?;", customer, payload.client_id, payload.text)
        result, message_id, recipient = cursor.fetchone()
        if result == "missing":
            raise HTTPException(404, "Không tìm thấy cuộc trò chuyện.")
        if result == "conflict":
            raise HTTPException(409, "Mã tin nhắn đã được dùng.")
        if result not in ("sent", "replay"):
            raise HTTPException(503, "Chưa gửi được tin nhắn. Vui lòng liên hệ quản trị viên.")
    # Sync routes run in the thread pool. Notify on the event loop only after commit.
    if result == "sent":
        from_thread.run_sync(request.app.state.chat_events.publish, recipient)
    return {"id": message_id}


@router.get("/storefront/chat/messages")
def customer_messages(before: Cursor = 0, after: Cursor = 0,
                      session: dict = Depends(get_store_session), connection=Depends(get_online_db)):
    return _messages(connection, _require_customer_code(session), before, after)


@router.post("/storefront/chat/messages")
def customer_send(request: Request, payload: Message, session: dict = Depends(require_store_mutation),
                  connection=Depends(get_online_db)):
    customer = _require_customer_code(session)
    # An older tab must not submit its draft under a different signed-in account.
    if request.headers.get("X-Chat-Customer", customer) != customer:
        raise HTTPException(409, "Tài khoản đã thay đổi. Vui lòng tải lại trang.")
    return _send(request, connection, customer, payload)


@router.get("/chat/conversations/{customer}/messages")
def staff_messages(customer: Customer, before: Cursor = 0, after: Cursor = 0,
                   context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "chat")
    return _messages(context.db.get_connection(), customer, before, after, staff=True)


@router.post("/chat/conversations/{customer}/messages")
def staff_send(request: Request, customer: Customer, payload: Message,
               context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "chat")
    return _send(request, context.db.get_connection(), customer, payload)
