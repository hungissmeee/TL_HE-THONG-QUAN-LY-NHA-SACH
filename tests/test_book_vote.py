"""HTTP boundaries for staff management and customer voting."""

import unittest
from datetime import datetime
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

    def test_history_is_paged_read_only_and_uses_the_shop_session(self):
        self.login("KH1")
        cursor = self.db.cursor.return_value
        start, end = datetime(2026, 4, 2, 17), datetime(2026, 4, 4, 17)
        cursor.fetchall.return_value = [(i, "Mùa hè", start, end, 2, None) for i in range(15, 4, -1)]
        response = self.client.get(SHOP + "/history?before=16&manager=true")
        cursor.execute.assert_called_once_with("EXEC dbo.sp_LichSuBinhChonSach ?, ?", 16, False)
        self.assertIn("no-store", response.headers["cache-control"])
        self.assertTrue(response.json()["more"])
        self.assertEqual([g["id"] for g in response.json()["items"]], list(range(15, 5, -1)))
        self.assertEqual(self.client.get(SHOP + "/history?before=0").status_code, 422)
        cursor.fetchone.return_value = None
        self.assertEqual(self.client.get(SHOP + "/history/17?manager=true").status_code, 404)
        cursor.execute.assert_called_with("EXEC dbo.sp_XemBinhChonSach ?, ?, ?", "KH1", 17, False)
        self.assertEqual(self.client.post(SHOP + "/history/17", json=BALLOT).status_code, 405)
        self.assertEqual(self.client.get(STAFF + "/history").status_code, 401)

    def test_manager_catalog_paging(self):
        staff = Mock(principal={"permissions": permissions_for("admin", "Quản trị hệ thống")})
        self.app.dependency_overrides[get_authenticated_context] = lambda: staff
        cursor = staff.db.get_connection.return_value.cursor.return_value
        cursor.fetchall.return_value = [("SP31", "Sách", None, None, 31)]
        path = STAFF + "/books"
        self.assertTrue(self.client.get(path).json()["more"])
        self.assertEqual(cursor.execute.call_args.args[-2:], (0, 30))
        page = self.client.get(path + "?offset=30&limit=50").json()
        self.assertEqual(cursor.execute.call_args.args[-2:], (30, 50))
        self.assertEqual(page["total"], 31)
        self.assertFalse(page["more"])
        self.assertEqual(self.client.get(path + "?limit=101").status_code, 422)

    def test_manager_closure_actions_and_private_history(self):
        staff = Mock(principal={"permissions": permissions_for("admin", "Quản trị hệ thống")})
        self.app.dependency_overrides[get_authenticated_context] = lambda: staff
        cursor = staff.db.get_connection.return_value.cursor.return_value
        payload = {"game_id": 9, "round": 2}
        for action, cancel in (("cancel", True), ("close", False)):
            cursor.fetchone.return_value = ("ok",)
            self.assertEqual(self.client.post(STAFF + "/" + action, json=payload).status_code, 200)
            cursor.execute.assert_called_with("EXEC dbo.sp_DongBinhChonSach ?,?,?", 9, 2, cancel)
            cursor.fetchone.return_value = ("stale",)
            self.assertEqual(self.client.post(STAFF + "/" + action, json=payload).status_code, 409)
            self.assertEqual(self.client.post(SHOP + "/" + action, json=payload).status_code, 404)
        cursor.fetchall.return_value = [(9, "Mùa hè", datetime(2026, 4, 1), datetime(2026, 4, 2), 2, "DONG")]
        self.assertEqual(self.client.get(STAFF + "/history").json()["items"][0]["closure"], "closed")
        cursor.execute.assert_called_with("EXEC dbo.sp_LichSuBinhChonSach ?, ?", None, True)
        cursor.fetchone.return_value = None
        self.assertEqual(self.client.get(STAFF + "/history/9").status_code, 404)
        cursor.execute.assert_called_with("EXEC dbo.sp_XemBinhChonSach ?, ?, ?", None, 9, True)

    def test_managers_only_and_full_brackets_of_distinct_books(self):
        for role in ["Thu ngân", "Nhân viên kho", "Kế toán", "Quản lý", "Quản trị hệ thống"]:
            user = "admin" if role=="Quản trị hệ thống" else "NV1"
            staff = Mock(principal={"permissions": permissions_for(user,role)})
            self.app.dependency_overrides[get_authenticated_context] = lambda: staff
            data = {"title":"Sách hay", "books":["A","B"]}
            if role in ("Quản lý", "Quản trị hệ thống"):
                cursor = staff.db.get_connection.return_value.cursor.return_value
                for size in (0, 1, 3, 6, 10, 12, 14, 18):
                    with self.subTest(size=size):
                        books = [f"BC{i}" for i in range(size)]
                        response = self.client.post(STAFF, json={**data, "books": books})
                        self.assertEqual(response.status_code, 422)
                        if size >= 2:
                            self.assertIn("2, 4, 8, 16", response.json()["detail"])
                self.assertEqual(self.client.post(STAFF,json={**data,"books":["a"," A "]}).status_code, 422)
                cursor.execute.assert_not_called()
                cursor.fetchone.return_value = ("ok",)
                for size in (2, 4, 8, 16, 32, 64):
                    books = [f"BC{i}" for i in range(size)]
                    self.assertEqual(self.client.post(STAFF, json={**data, "books": books}).status_code, 201)
                self.assertIs(cursor.execute.call_args.args[-1], True)
                self.assertEqual(self.client.post(SHOP,json=BALLOT).status_code, 401)
            else:
                self.assertEqual(self.client.get(STAFF).status_code, 403)
                self.assertEqual(self.client.get(STAFF+"/books").status_code, 403)
                self.assertEqual(self.client.get(STAFF+"/history").status_code, 403)
                self.assertEqual(self.client.get(STAFF+"/history/1").status_code, 403)
                self.assertEqual(self.client.post(STAFF,json=data).status_code, 403)
                for action in ("next", "close", "cancel"):
                    self.assertEqual(self.client.post(STAFF+"/"+action,json={"game_id":9,"round":1}).status_code,403)
                staff.db.get_connection.assert_not_called()
