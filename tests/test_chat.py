"""Access checks and delivery semantics of the chat notification stream."""

import asyncio
import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from backend.app import create_app, get_authenticated_context
from backend.online_security import StoreSessionStore
from backend.routes.chat import ChatEvents
from backend.routes.storefront import CSRF_COOKIE, SESSION_COOKIE


class ChatEventsTests(unittest.IsolatedAsyncioTestCase):
    async def test_deliver_only_to_the_customer_tabs_and_staff_and_release_listeners(self):
        events = ChatEvents()
        tabs = [events.stream(key) for key in ("KH1", "KH1", None, "KH2")]
        for tab in tabs:
            self.addAsyncCleanup(tab.aclose)
            self.assertIn("data: sync", await anext(tab))
        other = asyncio.create_task(anext(tabs[-1]))
        events.publish("KH1")
        results = await asyncio.wait_for(asyncio.gather(*(anext(tab) for tab in tabs[:3])), 1)
        self.assertEqual(results, ["data: sync\n\n"] * 3)
        self.assertFalse(other.done())
        events.publish("KH2")
        self.assertEqual(await asyncio.wait_for(other, 1), "data: sync\n\n")
        for tab in tabs:
            await tab.aclose()
        self.assertFalse(events.listeners)


class ChatAccessTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.state.store_sessions = StoreSessionStore()
        self.app.state.online_db_factory = Mock()
        self.client = self.enterContext(TestClient(self.app))

    def test_guests_and_staff_without_support_rights_cannot_subscribe_or_read(self):
        guest, _, _ = self.app.state.store_sessions.create()
        self.client.cookies.set(SESSION_COOKIE, guest)
        for path in ("events", "messages"):
            self.assertEqual(self.client.get("/api/v1/storefront/chat/" + path).status_code, 401)
        staff = Mock(principal={"user": {"username": "NV1", "role": "Thu ngân"},
                                "permissions": ["home", "online_orders"]})
        self.app.dependency_overrides[get_authenticated_context] = lambda: staff
        for path in ("events", "conversations", "conversations/KH1/messages"):
            self.assertEqual(self.client.get("/api/v1/chat/" + path).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/chat/conversations/KH1/messages",
                         json={"text": "Chào", "client_id": "a" * 32}).status_code, 403)
        staff.db.get_connection.assert_not_called()

    def test_publish_only_committed_messages_under_the_current_account(self):
        session, csrf, _ = self.app.state.store_sessions.create("KH1")
        self.client.cookies.set(SESSION_COOKIE, session)
        self.client.cookies.set(CSRF_COOKIE, csrf)
        url = "/api/v1/storefront/chat/"
        self.assertEqual(self.client.get(url + "events", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
        headers = {"X-CSRF-Token": csrf}
        data = {"text": "Còn sách không?", "client_id": "a" * 32}
        db = self.app.state.online_db_factory.return_value
        db.cursor.return_value.fetchone.return_value = ("sent", 7, "KH1")
        publish = self.app.state.chat_events.publish = Mock()

        def post():
            return self.client.post(url + "messages", json=data, headers=headers)

        headers["X-Chat-Customer"] = "KH2"
        self.assertEqual(post().status_code, 409)
        db.cursor.assert_not_called()
        headers["X-Chat-Customer"] = "KH1"
        db.commit.side_effect = RuntimeError("commit failed")
        with self.assertRaisesRegex(RuntimeError, "commit failed"):
            post()
        db.rollback.assert_called_once()
        publish.assert_not_called()
        db.commit.side_effect = None
        self.assertEqual(post().json(), {"id": 7})
        db.cursor.return_value.fetchone.return_value = ("replay", 7, "KH1")
        self.assertEqual(post().json(), {"id": 7})
        publish.assert_called_once_with("KH1")
