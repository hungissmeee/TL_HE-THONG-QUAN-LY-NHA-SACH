"""HTTP boundaries for staff management and customer voting."""

import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from backend.app import create_app, get_authenticated_context
from backend.online_security import StoreSessionStore
from backend.permissions import permissions_for
from backend.routes.storefront import CSRF_COOKIE, SESSION_COOKIE

STAFF = "/api/v1/book-vote"
SHOP = "/api/v1/storefront/book-vote"
BALLOT = {"game_id": 9, "round": 1, "slot": 2, "book": "SP101"}


class BookVoteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.state.store_sessions = StoreSessionStore()
        self.app.state.online_db_factory = Mock()
        self.db = self.app.state.online_db_factory.return_value
        self.client = self.enterContext(TestClient(self.app))

    def login(self, customer=None):
        token, csrf, _ = self.app.state.store_sessions.create(customer)
        self.client.cookies.set(SESSION_COOKIE, token)
        self.client.cookies.set(CSRF_COOKIE, csrf)
        return {"X-CSRF-Token": csrf}

    def test_guests_can_read_only_and_staff_sessions_cannot_cast_ballots(self):
        self.assertEqual(self.client.post(SHOP, json=BALLOT).status_code, 401)
        headers = self.login()
        self.db.cursor.return_value.fetchone.side_effect = [("idle",), None]
        response = self.client.get(SHOP)
        self.assertEqual(response.json(), {"game": None})
        self.assertIn("no-store", response.headers["cache-control"])
        self.assertEqual(self.client.post(SHOP, headers=headers, json=BALLOT).status_code, 401)
        self.assertEqual(self.client.post(STAFF + "/next", headers=headers,
                                        json={"game_id":9, "round":1}).status_code, 401)

    def test_shop_uses_customer_session_and_csrf_and_rejects_another_choice(self):
        headers = self.login("KH1")
        post = self.client.post
        self.assertEqual(post(SHOP, json=BALLOT).status_code, 403)
        self.assertEqual(post(SHOP, json={**BALLOT, "customer_code":"KH2"}, headers=headers).status_code, 422)
        cursor = self.db.cursor.return_value
        cursor.execute.assert_not_called()
        cursor.fetchone.side_effect = [("ok",), ("voted",), ("stale",)]
        self.assertEqual(post(SHOP, json=BALLOT, headers=headers).status_code, 200)
        cursor.execute.assert_called_once_with("EXEC dbo.sp_BinhChonSach ?,?,?,?,?", 9, 1, 2, "KH1", "SP101")
        for code in ("SP102", "SP103"):
            self.assertEqual(post(SHOP, json={**BALLOT, "book":code}, headers=headers).status_code, 409)

    def test_managers_only_and_even_distinct_books(self):
        for role in ["Thu ngân", "Nhân viên kho", "Kế toán", "Quản lý", "Quản trị hệ thống"]:
            user = "admin" if role=="Quản trị hệ thống" else "NV1"
            staff = Mock(principal={"permissions": permissions_for(user,role)})
            self.app.dependency_overrides[get_authenticated_context] = lambda: staff
            data = {"title":"Sách hay", "books":["A","B"]}
            if role in ("Quản lý", "Quản trị hệ thống"):
                for books in [[], ["A"], ["A","B","C"], ["a"," A "]]:
                    self.assertEqual(self.client.post(STAFF,json={**data,"books":books}).status_code, 422)
                cursor = staff.db.get_connection.return_value.cursor.return_value
                cursor.fetchone.return_value = ("ok",)
                self.assertEqual(self.client.post(STAFF,json=data).status_code, 201)
                self.assertIs(cursor.execute.call_args.args[-1], True)
                self.assertEqual(self.client.post(SHOP,json=BALLOT).status_code, 401)
            else:
                self.assertEqual(self.client.get(STAFF).status_code, 403)
                self.assertEqual(self.client.get(STAFF+"/books").status_code, 403)
                self.assertEqual(self.client.post(STAFF,json=data).status_code, 403)
                self.assertEqual(self.client.post(STAFF+"/next",json={"game_id":9,"round":1}).status_code,403)
                staff.db.get_connection.assert_not_called()
