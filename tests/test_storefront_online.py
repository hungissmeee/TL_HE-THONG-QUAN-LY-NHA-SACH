"""Tests for storefront security helpers and payment signature construction."""

import os
import secrets
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from backend.routes import storefront
from backend.routes.storefront import (
    CustomerRegister,
    CustomerPasswordChange,
    CustomerEmailRequest,
    CustomerEmailVerification,
    CustomerPasswordReset,
    CustomerProfileWrite,
    AddressWrite,
    OrderCreate,
    get_online_db,
    require_store_mutation,
    complete_customer_order,
    _process_vnpay_ipn,
    get_store_product,
    list_store_genres,
    list_store_products,
    router as storefront_router,
    vnpay_ipn,
    vnpay_return,
)
from backend.online_security import (
    SESSION_ABSOLUTE_SECONDS,
    SESSION_IDLE_SECONDS,
    StoreSessionStore,
    hash_password,
    verify_password,
    hash_session_key,
)
from backend.vnpay import (
    VnpayConfigurationError, build_payment_url, configuration, sign, verify_response,
)


TEST_SIGNING_KEY = secrets.token_hex(32)


class StorefrontCartTests(unittest.TestCase):
    def test_login_merges_cart_in_constant_round_trips(self):
        cursor = Mock()
        cursor.fetchall.return_value = [(1,)]
        cursor.fetchone.return_value = (2,)
        storefront._merge_guest_cart(cursor, "guest", "KH01")
        calls = cursor.execute.call_args_list
        self.assertEqual(len(calls), 5)
        self.assertIn("CONVERT(BIGINT, A.SOLUONG)", calls[2].args[0])
        self.assertEqual(calls[2].args[1:], (2147483647, 2147483647, 2, 1))
        self.assertIn("NOT EXISTS", calls[3].args[0])
        self.assertEqual(calls[3].args[1:], (2, 1, 2))
        self.assertEqual(calls[4].args[1:], (1,))

    def test_reorder_merges_existing_items_and_adds_new_products_together(self):
        connection = Mock()
        cursor = connection.cursor.return_value
        cursor.fetchall.return_value = [("SP01", 2, 49), ("SP02", 60, None)]
        products = {code: (code, "Sách", 50000, 0, 60) for code in ("SP01", "SP02")}
        with (
            patch.object(storefront, "_ensure_cart", return_value=7),
            patch.object(storefront.storefront_catalog, "checkout_products", return_value=products),
            patch.object(storefront, "_commit_cart") as commit_cart,
        ):
            storefront.reorder_to_cart("DH01", session={"customer_code": "KH01"}, connection=connection)
        self.assertEqual(cursor.execute.call_args.args[1:], (7, "DH01", "KH01"))
        insert, update = cursor.executemany.call_args_list
        self.assertEqual(insert.args[1], [(7, "SP02", 60)])
        self.assertEqual(update.args[1], [(51, 7, "SP01")])
        commit_cart.assert_called_once_with(connection, cursor, 7, changed=True)

    def test_reorder_does_not_add_first_product_when_a_later_one_is_unavailable(self):
        for stock, current in ((None, None), (2, 1), (100, 99)):
            connection = Mock()
            cursor = connection.cursor.return_value
            cursor.fetchall.return_value = [("SP01", 1, None), ("SP02", 2, current)]
            products = {"SP01": ("SP01", "Sách", 50000, 0, 5)}
            if stock is not None:
                products["SP02"] = ("SP02", "Bút", 5000, 0, stock)
            with (
                self.subTest(stock=stock, current=current),
                patch.object(storefront, "_ensure_cart", return_value=7),
                patch.object(storefront.storefront_catalog, "checkout_products", return_value=products),
                self.assertRaises(HTTPException) as failure,
            ):
                storefront.reorder_to_cart("DH01", session={"customer_code": "KH01"}, connection=connection)
            self.assertEqual(failure.exception.status_code, 409)
            cursor.executemany.assert_not_called()
            connection.commit.assert_not_called()
            connection.rollback.assert_called_once_with()

    def test_cart_validates_product_code_and_quantity_before_writing(self):
        for code, quantity in (("  ", 1), ("SP01", True), ("SP01", 0), ("SP01", 2**31)):
            with self.subTest(code=code, quantity=quantity), self.assertRaises(ValueError):
                storefront.CartItemWrite(product_code=code, quantity=quantity)

    def test_failed_cart_read_rolls_back_the_entire_edit(self):
        item = storefront.CartItemWrite(product_code="SP01", quantity=2)
        for route, args in (
            (storefront.get_cart, ()),
            (storefront.add_cart_item, (item,)),
            (storefront.update_cart_item, ("SP01", item)),
            (storefront.remove_cart_item, ("SP01",)),
        ):
            connection = Mock()
            cursor = connection.cursor.return_value
            cursor.fetchone.return_value = None
            cursor.rowcount = 1
            with (
                self.subTest(route=route.__name__),
                patch.object(storefront, "_ensure_cart", return_value=7),
                patch.object(storefront.storefront_catalog, "available_stock", return_value=8),
                patch.object(storefront.storefront_catalog, "cart_payload", side_effect=RuntimeError("read failed")) as read,
                patch.object(storefront.logger, "exception"),
            ):
                with self.assertRaises((RuntimeError, HTTPException)):
                    route(*args, session={}, connection=connection)
                read.assert_called_once_with(cursor, 7)
                connection.commit.assert_not_called()
                connection.rollback.assert_called_once_with()
                cursor.close.assert_called_once_with()


class StorefrontSecurityTests(unittest.TestCase):
    def test_password_hash_is_salted_and_verified(self):
        first = hash_password("very-long-customer-password")
        second = hash_password("very-long-customer-password")
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("very-long-customer-password", first))
        self.assertFalse(verify_password("incorrect-password", first))

    def test_password_hash_rejects_unknown_algorithm(self):
        self.assertFalse(verify_password("password", "bcrypt$bad"))

    def test_store_sessions_use_one_week_idle_and_absolute_lifetime(self):
        one_week = 7 * 24 * 60 * 60
        self.assertEqual(SESSION_IDLE_SECONDS, one_week)
        self.assertEqual(SESSION_ABSOLUTE_SECONDS, one_week)
        store = StoreSessionStore()
        self.assertEqual(store.idle_seconds, one_week)
        self.assertEqual(store.absolute_seconds, one_week)
        _token, _csrf, record = store.create()
        self.assertAlmostEqual(record["expires_at"] - record["created_at"], one_week)

    def test_store_session_rotates_and_revokes_old_token(self):
        store = StoreSessionStore()
        old_token, old_csrf, _ = store.create()
        self.assertIsNotNone(store.load(old_token))
        new_token, new_csrf, record = store.rotate(old_token, "KH001")
        self.assertIsNone(store.load(old_token))
        self.assertNotEqual(old_token, new_token)
        self.assertNotEqual(old_csrf, new_csrf)
        self.assertEqual(record["customer_code"], "KH001")
        self.assertEqual(store.load(new_token)["customer_code"], "KH001")

    def test_session_key_is_not_raw_bearer_token(self):
        token = "sensitive-session-token"
        self.assertNotEqual(hash_session_key(token), token)
        self.assertEqual(len(hash_session_key(token)), 64)


class StorefrontRetryTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(storefront_router)
        self.store = app.state.store_sessions = StoreSessionStore()
        self.db = Mock()
        app.dependency_overrides[get_online_db] = lambda: self.db
        self.client = self.enterContext(TestClient(app))
        session = self.client.get("/api/v1/storefront/session")
        self.client.headers["X-CSRF-Token"] = session.json()["csrf_token"]

    def test_customer_can_log_in_immediately_after_repeated_failures(self):
        cursor = self.db.cursor.return_value
        cursor.fetchone.return_value = (
            "KH001", "An", "an@example.test", "0912345678",
            hash_password("correct-password"), "HOAT_DONG", True, True,
        )
        cursor.fetchall.return_value = []
        guest_token = self.client.cookies[storefront.SESSION_COOKIE]
        url = "/api/v1/storefront/auth/login"
        for _ in range(6):
            result = self.client.post(url, json={"email": "an@example.test", "password": "wrong"})
            self.assertEqual(result.status_code, 401, result.text)
            self.assertIsNone(self.store.load(guest_token)["customer_code"])

        result = self.client.post(url, json={"email": "an@example.test", "password": "correct-password"})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertTrue(result.json()["authenticated"])
        self.assertIsNone(self.store.load(guest_token))
        self.assertEqual(self.store.load(self.client.cookies[storefront.SESSION_COOKIE])["customer_code"], "KH001")

    def test_repeated_email_requests_still_reach_delivery(self):
        email = {"email": "an@example.test"}
        actions = (
            ("register", {**email, "full_name": "An", "phone": "0912345678", "password": "Passw0rd"}),
            ("verification/resend", email),
            ("password/forgot", email),
        )
        for action, payload in actions:
            with (self.subTest(action=action),
                  patch.object(storefront, "ensure_email_delivery_configured"),
                  patch.object(storefront, "_send_customer_action_email") as send):
                self.db.cursor.return_value.fetchone.return_value = (
                    ("KH001",) if action == "password/forgot" else ("resent",)
                )
                for _ in range(6):
                    result = self.client.post("/api/v1/storefront/auth/" + action, json=payload)
                    self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(send.call_count, 6)

    def test_repeated_guest_lookup_still_requires_matching_order_and_phone(self):
        cursor = self.db.cursor.return_value
        cursor.fetchone.return_value = None
        for _ in range(6):
            result = self.client.post(
                "/api/v1/storefront/orders/lookup",
                json={"order_code": "DH0001", "receiver_phone": "0912345678"},
            )
            self.assertEqual(result.status_code, 404, result.text)
            self.assertNotIn("retry-after", result.headers)
        self.assertEqual(cursor.execute.call_count, 6)
        self.assertEqual(cursor.execute.call_args.args[1:], ("DH0001", "0912345678"))


class _FakeGenreCursor:
    def __init__(self):
        self.query = ""
        self.queries = []
        self.closed = False

    def execute(self, query):
        self.query = query
        self.queries.append(query)
        return self

    def fetchall(self):
        if "THE_LOAI TL" in self.query:
            return [("TL001", "Manga", 24), ("TL002", "Fantasy", 0)]
        if "THUOC_DMS" in self.query:
            return [("categories", "D1", "Văn học"), ("publishers", "N1", "Kim Đồng"), ("brands", "H1", "Bút Việt")]
        return [("book", "Sách", 18), ("other", "Sản phẩm khác", 9)]

    def close(self):
        self.closed = True


class _FakeGenreConnection:
    def __init__(self):
        self.fake_cursor = _FakeGenreCursor()

    def cursor(self):
        return self.fake_cursor


QUOTE_FIELDS = {"cart_revision": "a" * 64, "ghn_quote": "mock-quote", "expected_total": 171800}


class StorefrontAccountAndOrderRouteTests(unittest.TestCase):
    def test_order_create_accepts_the_save_address_checkout_field(self):
        payload = OrderCreate(
            **QUOTE_FIELDS,
            receiver_name="Nguyễn An",
            receiver_phone="0912345678",
            receiver_email="an@example.test",
            province_id=17,
            ward_id=10101,
            address_detail="12 Nguyễn Văn Linh",
            payment_method="COD",
            save_address=True,
        )
        self.assertTrue(payload.save_address)
        self.assertFalse(OrderCreate(
            **QUOTE_FIELDS,
            receiver_name="Nguyễn An",
            receiver_phone="0912345678",
            province_id=17,
            ward_id=10101,
            address_detail="12 Nguyễn Văn Linh",
            payment_method="COD",
        ).save_address)

    def test_blank_optional_email_is_normalized_for_both_payment_methods(self):
        for method in ("COD", "VNPAY"):
            order = dict(receiver_name="Nguyễn An", receiver_phone="0912345678",
                         province_id=17, ward_id=10101, address_detail="12 Nguyễn Văn Linh",
                         payment_method=method)
            for value in (None, "", "   "):
                self.assertIsNone(OrderCreate(**QUOTE_FIELDS, **order, receiver_email=value).receiver_email)
            with self.assertRaises(ValueError):
                OrderCreate(**QUOTE_FIELDS, **order, receiver_email="invalid")

    def test_order_rejects_zero_province_id(self):
        with self.assertRaises(Exception):
            OrderCreate(
                **QUOTE_FIELDS,
                receiver_name="Nguyễn An",
                receiver_phone="0912345678",
                province_id=0,
                ward_id=10101,
                address_detail="12 Nguyễn Văn Linh",
                payment_method="COD",
            )

    def test_tracking_url_only_allows_absolute_http_or_https_destinations(self):
        from backend.routes.storefront import _safe_tracking_url

        self.assertEqual(
            _safe_tracking_url("https://tracking.example.test/order/1"),
            "https://tracking.example.test/order/1",
        )
        self.assertEqual(
            _safe_tracking_url("http://tracking.example.test/order/1"),
            "http://tracking.example.test/order/1",
        )
        for value in (
            "javascript:alert(1)",
            "//tracking.example.test/order/1",
            "https://user:secret@tracking.example.test/order/1",
            "not-a-url",
        ):
            with self.subTest(value=value):
                self.assertIsNone(_safe_tracking_url(value))

    def test_customer_order_history_api_has_bounded_pagination_and_customer_scope(self):
        import inspect
        from backend.routes.storefront import list_customer_orders

        source = inspect.getsource(list_customer_orders)
        self.assertIn("limit: int = Query(default=20, ge=1, le=50)", source)
        self.assertIn("offset: int = Query(default=0, ge=0, le=100000)", source)
        self.assertIn("EXEC dbo.sp_LichSuDonShop", source)
        from pathlib import Path
        objects = (Path(__file__).resolve().parents[1] / "database/script.sql").read_text(encoding="utf-8-sig")
        sql = objects.split("CREATE OR ALTER PROCEDURE dbo.sp_LichSuDonShop", 1)[1].split("\nGO", 1)[0]
        self.assertIn("WHERE D.MAKH=@MaKH", sql)
        self.assertIn("WHERE H.MAKH=@MaKH", sql)
        self.assertIn("OFFSET @BoQua ROWS FETCH NEXT @Lay ROWS ONLY", sql)
        self.assertIn('"total": total', source)
        self.assertIn("allowed_statuses", source)

    def test_shop_history_authenticates_and_ignores_other_customer_identifiers(self):
        app = FastAPI()
        app.include_router(storefront_router)
        session = {}
        db = Mock()
        app.dependency_overrides[storefront.get_store_session] = lambda: session
        app.dependency_overrides[get_online_db] = lambda: db
        with TestClient(app) as client:
            url = "/api/v1/storefront/orders"
            self.assertEqual(client.get(url + "?channel=pos").status_code, 401)
            session["customer_code"] = "KH1"
            self.assertEqual(client.get(url + "?channel=other").status_code, 422)
            db.cursor.assert_not_called()
            cursor = db.cursor.return_value
            cursor.__iter__ = Mock(return_value=iter([]))
            cursor.fetchone.return_value = (0,)
            result = client.get(url + "?channel=pos&customer_code=KH2&keyword=HD&status=DA_DOI")
            self.assertEqual(result.status_code, 200, result.text)
            self.assertIn("no-store", result.headers["cache-control"])
            self.assertEqual(cursor.execute.call_args.args[1:], ("KH1", "pos", "DA_DOI", "HD", 0, 20))

    def test_customer_address_and_order_endpoints_are_registered(self):
        registered = {
            (route.path, method)
            for route in storefront_router.routes
            for method in (route.methods or set())
        }
        expected = {
            ("/api/v1/storefront/shipping/ghn/provinces", "GET"),
            ("/api/v1/storefront/shipping/ghn/wards", "GET"),
            ("/api/v1/storefront/addresses", "GET"),
            ("/api/v1/storefront/addresses", "POST"),
            ("/api/v1/storefront/addresses/{address_id}", "PUT"),
            ("/api/v1/storefront/addresses/{address_id}", "DELETE"),
            ("/api/v1/storefront/addresses/{address_id}/default", "POST"),
            ("/api/v1/storefront/auth/profile", "PUT"),
            ("/api/v1/storefront/auth/password", "PUT"),
            ("/api/v1/storefront/auth/verification/resend", "POST"),
            ("/api/v1/storefront/auth/verify-email", "POST"),
            ("/api/v1/storefront/auth/password/forgot", "POST"),
            ("/api/v1/storefront/auth/password/reset", "POST"),
            ("/api/v1/storefront/orders", "GET"),
            ("/api/v1/storefront/orders/lookup", "POST"),
            ("/api/v1/storefront/orders/{order_code}", "GET"),
            ("/api/v1/storefront/orders/{order_code}/cancel", "POST"),
            ("/api/v1/storefront/orders/{order_code}/complete", "POST"),
            ("/api/v1/storefront/orders/{order_code}/reorder", "POST"),
        }
        self.assertTrue(expected.issubset(registered))




class _FakeCustomerProfileCursor:
    def __init__(self, row):
        self.row = row
        self.query = ""
        self.params = ()
        self.closed = False

    def execute(self, query, *params):
        self.query = query
        self.params = params
        return self

    def fetchone(self):
        return self.row

    def close(self):
        self.closed = True


class _FakeCustomerProfileConnection:
    def __init__(self, row):
        self.fake_cursor = _FakeCustomerProfileCursor(row)
        self.committed = False
        self.rolled_back = False
        self.cursor_calls = 0

    def cursor(self):
        self.cursor_calls += 1
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class StorefrontCustomerProfileTests(unittest.TestCase):
    def test_profile_model_normalizes_name_and_phone(self):
        payload = CustomerProfileWrite(full_name="  Nguyễn An  ", phone=" 0912345678 ")
        self.assertEqual(payload.full_name, "Nguyễn An")
        self.assertEqual(payload.phone, "0912345678")

    def test_profile_model_rejects_invalid_phone_and_blank_name(self):
        with self.assertRaises(ValueError):
            CustomerProfileWrite(full_name="  ", phone="0912345678")
        with self.assertRaises(ValueError):
            CustomerProfileWrite(full_name="Nguyễn An", phone="abc")

    def test_authenticated_customer_can_update_own_profile(self):
        connection = _FakeCustomerProfileConnection(
            ("KH001", "Nguyễn Bình", "an@example.test", "0987654321")
        )
        app = FastAPI()
        app.include_router(storefront_router)
        app.dependency_overrides[require_store_mutation] = lambda: {
            "session_id": "unit-test-session", "customer_code": "KH001",
        }
        app.dependency_overrides[get_online_db] = lambda: connection
        with TestClient(app) as client:
            response = client.put(
                "/api/v1/storefront/auth/profile",
                json={"full_name": "Nguyễn Bình", "phone": "0987654321"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["customer"], {
            "customer_code": "KH001", "full_name": "Nguyễn Bình",
            "email": "an@example.test", "phone": "0987654321",
        })
        self.assertIn("sp_CapNhatHoSoKhachHang", connection.fake_cursor.query)
        self.assertEqual(connection.fake_cursor.params, ("KH001", "Nguyễn Bình", "0987654321"))
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)
        self.assertTrue(connection.fake_cursor.closed)

    def test_guest_cannot_update_customer_profile_or_query_database(self):
        connection = _FakeCustomerProfileConnection(None)
        app = FastAPI()
        app.include_router(storefront_router)
        app.dependency_overrides[require_store_mutation] = lambda: {
            "session_id": "guest-session", "customer_code": None,
        }
        app.dependency_overrides[get_online_db] = lambda: connection
        with TestClient(app) as client:
            response = client.put(
                "/api/v1/storefront/auth/profile",
                json={"full_name": "Nguyễn Bình", "phone": "0987654321"},
            )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(connection.cursor_calls, 0)



class _FakeCustomerPasswordCursor:
    def __init__(self, password_hash):
        self.password_hash = password_hash
        self.queries = []
        self.params = []
        self.closed = False

    def execute(self, query, *params):
        self.queries.append(query)
        self.params.append(params)
        return self

    def fetchone(self):
        if len(self.queries) == 1:
            return (self.password_hash,)
        return None

    def close(self):
        self.closed = True


class _FakeCustomerPasswordConnection:
    def __init__(self, password_hash):
        self.fake_cursor = _FakeCustomerPasswordCursor(password_hash)
        self.committed = False
        self.rolled_back = False
        self.cursor_calls = 0

    def cursor(self):
        self.cursor_calls += 1
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class StorefrontCustomerPasswordTests(unittest.TestCase):
    def test_password_change_model_requires_matching_confirmation(self):
        with self.assertRaises(ValueError):
            CustomerPasswordChange(
                current_password="OldPassword_123",
                new_password="NewPassword_123",
                confirm_password="DifferentPassword_123",
            )

    def test_registration_and_password_change_accept_eight_characters(self):
        registered = CustomerRegister(
            full_name="Nguyễn An",
            email="an@example.test",
            phone="0912345678",
            password="Passw0rd",
        )
        self.assertEqual(registered.password, "Passw0rd")
        changed = CustomerPasswordChange(
            current_password="OldPassword_123",
            new_password="Passw0rd",
            confirm_password="Passw0rd",
        )
        self.assertEqual(changed.new_password, "Passw0rd")

    def test_registration_and_password_change_reject_seven_characters(self):
        with self.assertRaises(ValueError):
            CustomerRegister(
                full_name="Nguyễn An",
                email="an@example.test",
                phone="0912345678",
                password="Pass123",
            )
        with self.assertRaises(ValueError):
            CustomerPasswordChange(
                current_password="OldPassword_123",
                new_password="Pass123",
                confirm_password="Pass123",
            )

    def test_authenticated_customer_can_change_password_and_revoke_other_sessions(self):
        connection = _FakeCustomerPasswordConnection("old-scrypt-hash")
        app = FastAPI()
        app.include_router(storefront_router)
        app.dependency_overrides[require_store_mutation] = lambda: {
            "session_id": "current-session", "customer_code": "KH001",
        }
        app.dependency_overrides[get_online_db] = lambda: connection

        with patch("backend.routes.storefront.verify_password", side_effect=[True, False]):
            with patch("backend.routes.storefront.hash_password", return_value="new-scrypt-hash"):
                with TestClient(app) as client:
                    response = client.put(
                        "/api/v1/storefront/auth/password",
                        json={
                            "current_password": "OldPassword_123",
                            "new_password": "NewPassword_123",
                            "confirm_password": "NewPassword_123",
                        },
                    )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"updated": True, "other_sessions_revoked": True})
        self.assertIn("sp_DoiMatKhauKhachHang", connection.fake_cursor.queries[1])
        self.assertEqual(
            connection.fake_cursor.params[1],
            ("KH001", "old-scrypt-hash", "new-scrypt-hash", hash_session_key("current-session")),
        )
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)
        self.assertTrue(connection.fake_cursor.closed)

    def test_wrong_current_password_does_not_call_password_update_procedure(self):
        connection = _FakeCustomerPasswordConnection("old-scrypt-hash")
        app = FastAPI()
        app.include_router(storefront_router)
        app.dependency_overrides[require_store_mutation] = lambda: {
            "session_id": "current-session", "customer_code": "KH001",
        }
        app.dependency_overrides[get_online_db] = lambda: connection

        with patch("backend.routes.storefront.verify_password", return_value=False):
            with TestClient(app) as client:
                response = client.put(
                    "/api/v1/storefront/auth/password",
                    json={
                        "current_password": "WrongPassword_123",
                        "new_password": "NewPassword_123",
                        "confirm_password": "NewPassword_123",
                    },
                )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(connection.fake_cursor.queries), 1)
        self.assertFalse(connection.committed)
        self.assertTrue(connection.rolled_back)

    def test_guest_cannot_change_password_or_query_database(self):
        connection = _FakeCustomerPasswordConnection("old-scrypt-hash")
        app = FastAPI()
        app.include_router(storefront_router)
        app.dependency_overrides[require_store_mutation] = lambda: {
            "session_id": "guest-session", "customer_code": None,
        }
        app.dependency_overrides[get_online_db] = lambda: connection

        with TestClient(app) as client:
            response = client.put(
                "/api/v1/storefront/auth/password",
                json={
                    "current_password": "OldPassword_123",
                    "new_password": "NewPassword_123",
                    "confirm_password": "NewPassword_123",
                },
            )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(connection.cursor_calls, 0)

class _FakeCustomerCompletionCursor:
    def __init__(self, rows):
        self.rows = list(rows)
        self.queries = []
        self.params = []
        self.rowcount = 1
        self.closed = False

    def execute(self, query, *params):
        self.queries.append(query)
        self.params.append(params)
        return self

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def close(self):
        self.closed = True


class _FakeCustomerCompletionConnection:
    def __init__(self, rows):
        self.fake_cursor = _FakeCustomerCompletionCursor(rows)
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class StorefrontCustomerOrderCompletionTests(unittest.TestCase):
    def test_customer_can_complete_order_after_internal_delivery(self):
        connection = _FakeCustomerCompletionConnection([(0,), ("DA_GIAO",), (123,)])

        result = complete_customer_order(
            "DH-DELIVERED",
            session={"customer_code": "KH001"},
            connection=connection,
        )

        self.assertEqual(result["status"], "DA_HOAN_TAT")
        self.assertFalse(result["already_completed"])
        self.assertTrue(connection.committed)
        self.assertFalse(connection.rolled_back)
        self.assertIn("BookHubOnline:OrderCompletion", connection.fake_cursor.queries[0])
        self.assertEqual(connection.fake_cursor.params[0], ("Shared",))
        statements = "\\n".join(connection.fake_cursor.queries)
        self.assertIn("WITH (UPDLOCK, HOLDLOCK)", statements)
        self.assertIn("TRANGTHAI = 'GIAO_THANH_CONG'", statements)
        self.assertIn("SET TRANGTHAI = 'DA_HOAN_TAT'", statements)
        self.assertIn("'KHACH_HANG'", statements)
        self.assertTrue(connection.fake_cursor.closed)

    def test_auto_completed_order_is_an_idempotent_customer_success(self):
        connection = _FakeCustomerCompletionConnection([(1,), ("DA_HOAN_TAT",)])

        result = complete_customer_order(
            "DH-ALREADY-COMPLETE",
            session={"customer_code": "KH001"},
            connection=connection,
        )

        self.assertTrue(result["completed"])
        self.assertTrue(result["already_completed"])
        self.assertEqual(len(connection.fake_cursor.queries), 2)
        self.assertTrue(connection.committed)

    def test_customer_completion_wait_timeout_leaves_the_order_untouched(self):
        connection = _FakeCustomerCompletionConnection([(-1,)])
        with self.assertRaises(HTTPException) as caught:
            complete_customer_order("DH-BUSY", session={"customer_code": "KH001"}, connection=connection)

        self.assertEqual(caught.exception.status_code, 409)
        self.assertTrue(connection.rolled_back)
        self.assertFalse(connection.committed)
        self.assertEqual(len(connection.fake_cursor.queries), 1)
        self.assertNotIn("DON_HANG_ONLINE", connection.fake_cursor.queries[0])

    def test_customer_cannot_complete_order_before_delivery(self):
        connection = _FakeCustomerCompletionConnection([(0,), ("DANG_GIAO",)])

        with self.assertRaises(HTTPException) as caught:
            complete_customer_order(
                "DH-NOT-DELIVERED",
                session={"customer_code": "KH001"},
                connection=connection,
            )

        self.assertEqual(caught.exception.status_code, 409)
        self.assertTrue(connection.rolled_back)
        self.assertEqual(len(connection.fake_cursor.queries), 2)

    def test_customer_cannot_complete_another_customers_order(self):
        connection = _FakeCustomerCompletionConnection([(0,), None])

        with self.assertRaises(HTTPException) as caught:
            complete_customer_order(
                "DH-OTHER-CUSTOMER",
                session={"customer_code": "KH001"},
                connection=connection,
            )

        self.assertEqual(caught.exception.status_code, 404)
        self.assertTrue(connection.rolled_back)


class _FakeProductCursor:
    def __init__(self):
        self.query = ""
        self.params = ()
        self.closed = False

    def execute(self, query, *params):
        self.query = query
        self.params = params
        return self

    def fetchall(self):
        if "other" in self.params:
            return [(
                "SP002", "Bộ bút màu", "Mô tả", 85000, 0, 12, None,
                None, None, "Hộp", "Sản phẩm khác", "Lạc Việt", "Việt Nam",
                None,
            )]
        return [(
            "SP001", "Sách", "Mô tả", 100000, 0, 3, None,
            "NXB", "Tác giả", "Cuốn", "Sách", None, None, None,
        )]

    def close(self):
        self.closed = True


class _FakeProductConnection:
    def __init__(self):
        self.fake_cursor = _FakeProductCursor()

    def cursor(self):
        return self.fake_cursor


class _FakeProductDetailCursor:
    def __init__(self):
        self.queries = []
        self.closed = False

    def execute(self, query, *params):
        self.queries.append(query)
        return self

    def fetchone(self):
        return (
            "SP002", "Bộ bút màu",
            "Mô tả chi tiết", "Hộp", 85000, 0, 12,
            None, None, None, None, "Lạc Việt", "Việt Nam", "Sản phẩm khác",
        )

    def fetchall(self):
        return []

    def close(self):
        self.closed = True


class _FakeProductDetailConnection:
    def __init__(self):
        self.fake_cursor = _FakeProductDetailCursor()

    def cursor(self):
        return self.fake_cursor


class StorefrontCatalogRouteTests(unittest.TestCase):
    def test_product_list_reports_stock_after_active_reservations(self):
        connection = _FakeProductConnection()

        result = list_store_products(
            keyword="", genre=None, product_type=None, sort="newest", limit=24, offset=0,
            connection=connection,
        )

        self.assertEqual(result["items"][0]["stock_quantity"], 3)
        self.assertIn("SP.SLTON - COALESCE(H.GIU, 0)", connection.fake_cursor.query)
        self.assertNotIn("SP.SLUG", connection.fake_cursor.query)
        self.assertIn("dbo.vw_SoLuongGiuOnline", connection.fake_cursor.query)
        self.assertIn("SP.GIABAN > 0", connection.fake_cursor.query)
        self.assertTrue(connection.fake_cursor.closed)

    def test_product_list_returns_generic_fields_and_accepts_product_type_filter(self):
        connection = _FakeProductConnection()

        result = list_store_products(
            keyword="",
            genre=None,
            product_type="other",
            sort="newest",
            limit=24,
            offset=0,
            connection=connection,
        )

        item = result["items"][0]
        self.assertEqual(item["product_type"], "Sản phẩm khác")
        self.assertEqual(item["url"], "/products/bo-but-mau-sp002")
        self.assertEqual(item["unit"], "Hộp")
        self.assertEqual(item["brand"], "Lạc Việt")
        self.assertEqual(item["brand_origin"], "Việt Nam")
        self.assertIn("SPK.MASP", connection.fake_cursor.query)
        self.assertIn("TH.TENTH", connection.fake_cursor.query)
        self.assertNotIn("SP.BARCODE", connection.fake_cursor.query)
        self.assertNotIn("barcode", item)
        self.assertEqual(len(connection.fake_cursor.params), 14)
        self.assertEqual(connection.fake_cursor.query.count("?"), len(connection.fake_cursor.params))
        self.assertIn("'other' AND SPK.MASP IS NOT NULL", connection.fake_cursor.query)
        self.assertIn("other", connection.fake_cursor.params)
        self.assertTrue(connection.fake_cursor.closed)

    def test_product_detail_uses_only_columns_granted_to_storefront(self):
        connection = _FakeProductDetailConnection()

        result = get_store_product("bo-but-mau-sp002", connection=connection)

        self.assertEqual(result["item"]["product_type"], "Sản phẩm khác")
        self.assertEqual(result["item"]["url"], "/products/bo-but-mau-sp002")
        self.assertEqual(result["item"]["brand"], "Lạc Việt")
        self.assertEqual(result["item"]["brand_origin"], "Việt Nam")
        self.assertEqual(result["item"]["unit"], "Hộp")
        self.assertNotIn("barcode", result["item"])
        self.assertNotIn("BARCODE", connection.fake_cursor.queries[0])
        self.assertNotIn("GIANHAP", connection.fake_cursor.queries[0])
        self.assertNotIn("SLUG", connection.fake_cursor.queries[0])
        self.assertTrue(connection.fake_cursor.closed)

    def test_filter_codes_are_bound_before_paging_and_grouping(self):
        connection = _FakeProductConnection()
        list_store_products(keyword="", genre="TL", product_type=None, sort="newest", limit=24, offset=0,
                            category=" D1 ", publisher_code="N1", brand_code="H1", connection=connection)
        sql = connection.fake_cursor.query
        for clause in ("TD.MADMS=?", "S.MANXB = ?", "SPK.MATH = ?"):
            self.assertLess(sql.index(clause), sql.index("Cards AS"))
        self.assertEqual(connection.fake_cursor.params[-5:], ("D1", "N1", "H1", 0, 24))

    def test_discount_year_and_origin_select_matching_variants_before_paging(self):
        connection = _FakeProductConnection()
        list_store_products(keyword="", genre=None, product_type=None, sort="discount_desc", limit=12, offset=24,
                            min_discount=20, origin=" Nhật Bản ", connection=connection)
        sql = connection.fake_cursor.query
        for clause in ("F.TYLEGIAM >= ?", "TRIM(TH.XUATXU) = ?"):
            self.assertLess(sql.index(clause), sql.index("Cards AS"))
        self.assertIn("PARTITION BY DAI_DIEN ORDER BY TYLEGIAM DESC", sql)
        self.assertIn("ORDER BY C.TYLEGIAM DESC", sql)
        self.assertEqual(connection.fake_cursor.params[-4:], (20, "Nhật Bản", 24, 12))
        list_store_products(keyword="", genre=None, product_type="book", sort="name", limit=24, offset=0,
                            year_from=2022, connection=connection)
        self.assertIn("S.NAMXB >= ?", connection.fake_cursor.query)
        self.assertEqual(connection.fake_cursor.params[-3:], (2022, 0, 24))

    def test_public_genres_returns_product_counts_and_filters_hidden_products(self):
        connection = _FakeGenreConnection()

        result = list_store_genres(connection=connection)

        self.assertEqual(
            result,
            {
                "items": [
                    {"code": "TL001", "name": "Manga", "product_count": 24},
                    {"code": "TL002", "name": "Fantasy", "product_count": 0},
                ],
                "categories": [{"code":"D1", "name":"Văn học"}],
                "publishers": [{"code":"N1", "name":"Kim Đồng"}],
                "brands": [{"code":"H1", "name":"Bút Việt"}],
                "origins": [],
                "product_types": [
                    {"code": "book", "name": "Sách", "product_count": 18},
                    {"code": "other", "name": "Sản phẩm khác", "product_count": 9},
                ],
            },
        )
        combined_query = "\n".join(connection.fake_cursor.queries)
        self.assertIn("SP.HIEN_THI_ONLINE = 1", combined_query)
        self.assertIn("SP.IS_DELETED = 0", combined_query)
        self.assertIn("TL.IS_DELETED", combined_query)
        self.assertTrue(connection.fake_cursor.closed)


class VnpaySignatureTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ, {
            "BOOKSTORE_VNPAY_TMN_CODE": "DEMO1234",
            "BOOKSTORE_VNPAY_HASH_SECRET": TEST_SIGNING_KEY,
            "BOOKSTORE_VNPAY_PAYMENT_URL": "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html",
            "BOOKSTORE_VNPAY_RETURN_URL": "http://bookhub.example.test/api/v1/storefront/payments/vnpay/return",
            "BOOKSTORE_VNPAY_IPN_URL": "https://bookhub.example.test/api/v1/storefront/payments/vnpay/ipn",
        })
        environment.start()
        self.addCleanup(environment.stop)

    def test_valid_signed_response_is_verified(self):
        params = {
            "vnp_TmnCode": "DEMO1234",
            "vnp_TxnRef": "123",
            "vnp_Amount": "12500000",
            "vnp_ResponseCode": "00",
            "vnp_TransactionStatus": "00",
        }
        params["vnp_SecureHash"] = sign(params, TEST_SIGNING_KEY)
        self.assertTrue(verify_response(params, TEST_SIGNING_KEY))
        params["vnp_Amount"] = "12500001"
        self.assertFalse(verify_response(params, TEST_SIGNING_KEY))

    def test_default_payment_endpoint_matches_vnpay_test_registration(self):
        with patch.dict(os.environ, {"BOOKSTORE_VNPAY_PAYMENT_URL": ""}):
            self.assertEqual(
                configuration()["payment_url"],
                "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html",
            )

    def test_vnpay_retry_cannot_outlive_original_vietnam_reservation(self):
        now = datetime(2026, 1, 1, 8, 14, tzinfo=timezone.utc)
        url = build_payment_url(123, Decimal("125000"), "DH123", "127.0.0.1",
                                now=now, hold_until=datetime(2026, 1, 1, 15, 15))
        self.assertEqual(parse_qs(urlparse(url).query)["vnp_ExpireDate"], ["20260101151500"])
        with self.assertRaises(ValueError):
            build_payment_url(123, Decimal("125000"), "DH123", "127.0.0.1", now=now, hold_until=now)

    def test_payment_url_uses_vnpay_amount_minor_units_and_signature(self):
        url = build_payment_url(
            123, Decimal("125000"), "DH0001", "127.0.0.1",
            now=datetime(2026, 12, 14, 10, 0, 0),
        )
        query = {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}
        self.assertEqual(urlparse(url).netloc, "sandbox.vnpaytest.vn")
        self.assertEqual(query["vnp_Amount"], "12500000")
        self.assertEqual(query["vnp_TxnRef"], "123")
        self.assertEqual(query["vnp_Version"], "2.1.0")
        self.assertEqual(query["vnp_CreateDate"], "20261214100000")
        self.assertEqual(query["vnp_ExpireDate"], "20261214101500")
        self.assertTrue(verify_response(query, TEST_SIGNING_KEY))

    def test_counter_and_shop_use_the_same_vnpay_payment_options(self):
        from backend import pos_payments

        created = datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc)
        expires = datetime(2026, 12, 14, 3, 10, tzinfo=timezone.utc)
        ref = "POS" + "1A" * 10
        amount = Decimal("72000")
        shop = build_payment_url(123, amount, "DH0001", "127.0.0.1",
                                 now=created, hold_until=expires)
        payment = {"reference": ref, "amount": amount, "status": "CHO_THANH_TOAN",
                   "created_at": created, "expires_at": expires}
        with patch.object(pos_payments, "mode", return_value="sandbox"):
            counter = pos_payments.display(payment, "127.0.0.1")["payment_url"]

        self.assertEqual(urlparse(counter)[:3], urlparse(shop)[:3])
        requests = []
        for link, reference, info in ((shop, "123", "Thanh toan don hang DH0001"),
                                      (counter, ref, f"Thanh toan tai quay {ref}")):
            query = {k: v[0] for k, v in parse_qs(urlparse(link).query, keep_blank_values=True).items()}
            self.assertNotIn("vnp_BankCode", query)
            self.assertTrue(verify_response(query, TEST_SIGNING_KEY))
            self.assertEqual(query.pop("vnp_TxnRef"), reference)
            self.assertEqual(query.pop("vnp_OrderInfo"), info)
            query.pop("vnp_SecureHash")
            requests.append(query)
        self.assertEqual(requests[0], requests[1])

    def test_payment_url_converts_aware_utc_time_to_vietnam_utc_plus_7(self):
        url = build_payment_url(
            124, Decimal("1000"), "DH0002", "127.0.0.1",
            now=datetime(2026, 12, 14, 3, 0, 0, tzinfo=timezone.utc),
        )
        query = {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}
        self.assertEqual(query["vnp_CreateDate"], "20261214100000")
        self.assertEqual(query["vnp_ExpireDate"], "20261214101500")

    def test_vnpay_configuration_allows_http_browser_return_url(self):
        with patch.dict(os.environ, {
            "BOOKSTORE_VNPAY_RETURN_URL": "http://bookhub.example.test/api/v1/storefront/payments/vnpay/return",
        }):
            self.assertEqual(configuration()["return_url"].split(":", 1)[0], "http")

    def test_vnpay_configuration_rejects_invalid_return_url(self):
        with patch.dict(os.environ, {"BOOKSTORE_VNPAY_RETURN_URL": "ftp://example.test/return"}):
            with self.assertRaisesRegex(VnpayConfigurationError, "BOOKSTORE_VNPAY_RETURN_URL"):
                configuration()

    def test_vnpay_configuration_requires_ssl_ipn_url(self):
        with patch.dict(os.environ, {"BOOKSTORE_VNPAY_IPN_URL": "http://example.test/ipn"}):
            with self.assertRaisesRegex(VnpayConfigurationError, "BOOKSTORE_VNPAY_IPN_URL"):
                configuration()

    def test_vnpay_configuration_reports_missing_terminal_code(self):
        with patch.dict(os.environ, {"BOOKSTORE_VNPAY_TMN_CODE": ""}):
            with self.assertRaisesRegex(VnpayConfigurationError, "BOOKSTORE_VNPAY_TMN_CODE"):
                configuration()

    def test_vnpay_configuration_requires_https_payment_endpoint(self):
        with patch.dict(os.environ, {"BOOKSTORE_VNPAY_PAYMENT_URL": "http://example.test/pay"}):
            with self.assertRaisesRegex(VnpayConfigurationError, "BOOKSTORE_VNPAY_PAYMENT_URL"):
                configuration()


class VnpayReturnRouteTests(unittest.TestCase):
    def test_verified_return_redirects_to_http_storefront(self):
        request = Request({
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": "/api/v1/storefront/payments/vnpay/return",
            "raw_path": b"/api/v1/storefront/payments/vnpay/return",
            "query_string": (
                b"vnp_TmnCode=DEMO1234&vnp_TxnRef=123"
                b"&vnp_ResponseCode=00&vnp_TransactionStatus=00"
            ),
            "headers": [],
            "client": ("127.0.0.1", 12345),
            "server": ("bookhub.example.test", 443),
            "root_path": "",
        })

        with patch.dict(os.environ, {
            "BOOKSTORE_STOREFRONT_URL": "http://bookhub.example.test",
        }):
            with patch(
                "backend.routes.storefront.vnpay_configuration",
                return_value={"tmn_code": "DEMO1234", "secret": TEST_SIGNING_KEY},
            ), patch("backend.routes.storefront.verify_response", return_value=True):
                response = vnpay_return(request)

        self.assertEqual(response.status_code, 302)
        location = urlparse(response.headers["location"])
        self.assertEqual(location.scheme, "http")
        self.assertEqual(location.netloc, "bookhub.example.test")
        self.assertEqual(parse_qs(location.query)["payment"], ["success"])
        self.assertEqual(parse_qs(location.query)["transaction"], ["123"])



class _FakeVnpayCursor:
    def __init__(
        self,
        *,
        payment_status="CHO_THANH_TOAN",
        order_status="CHO_XAC_NHAN",
        order_payment_status="CHO_THANH_TOAN",
        hold_check=(1, 0, datetime(2030, 1, 1)),
    ):
        self.payment_status = payment_status
        self.order_status = order_status
        self.order_payment_status = order_payment_status
        self.hold_check = hold_check
        self.current_query = ""
        self.queries = []
        self.closed = False

    def execute(self, query, *params):
        self.current_query = query
        self.queries.append((query, params))
        return self

    def fetchone(self):
        query = self.current_query.casefold()
        if "select @lock_result" in query:
            return (0,)
        if "from dbo.vw_giaodichshop" in query:
            return (123, "DH123", Decimal("125000"), self.payment_status, "VNPAY")
        if "from dbo.don_hang_online" in query:
            return (self.order_status, self.order_payment_status)
        if "count_big(*)" in query:
            return self.hold_check
        raise AssertionError(f"Unexpected fetchone query: {self.current_query}")

    def close(self):
        self.closed = True


class _FakeVnpayConnection:
    def __init__(self, **kwargs):
        self.fake_cursor = _FakeVnpayCursor(**kwargs)
        self.commit_count = 0
        self.rollback_count = 0

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        self.commit_count += 1

    def rollback(self):
        self.rollback_count += 1


class VnpayIpnProcessingTests(unittest.TestCase):
    def setUp(self):
        self.config_patch = patch(
            "backend.routes.storefront.vnpay_configuration",
            return_value={"tmn_code": "DEMO1234", "secret": TEST_SIGNING_KEY},
        )
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)
        self.signature_patch = patch(
            "backend.routes.storefront.verify_response",
            return_value=True,
        )
        self.signature_patch.start()
        self.addCleanup(self.signature_patch.stop)

    @staticmethod
    def valid_params():
        return {
            "vnp_TmnCode": "DEMO1234",
            "vnp_TxnRef": "123",
            "vnp_Amount": "12500000",
            "vnp_OrderInfo": "Thanh toan don hang DH123",
            "vnp_ResponseCode": "00",
            "vnp_TransactionStatus": "00",
            "vnp_TransactionNo": "VNP999999",
            "vnp_SecureHash": "test-signature",
        }

    def test_invalid_signature_is_rejected_before_database_access(self):
        connection = _FakeVnpayConnection()
        with patch("backend.routes.storefront.verify_response", return_value=False):
            result = _process_vnpay_ipn(connection, self.valid_params())

        self.assertEqual(result, ("97", "Invalid signature"))
        self.assertEqual(connection.commit_count, 0)
        self.assertEqual(connection.rollback_count, 0)
        self.assertEqual(connection.fake_cursor.queries, [])

    def test_terminal_code_mismatch_is_rejected_before_database_access(self):
        connection = _FakeVnpayConnection()
        params = self.valid_params()
        params["vnp_TmnCode"] = "WRONG001"

        result = _process_vnpay_ipn(connection, params)

        self.assertEqual(result, ("97", "Invalid terminal code"))
        self.assertEqual(connection.fake_cursor.queries, [])

    def test_amount_mismatch_is_rejected_and_rolled_back(self):
        connection = _FakeVnpayConnection()
        params = self.valid_params()
        params["vnp_Amount"] = "12500001"

        result = _process_vnpay_ipn(connection, params)

        self.assertEqual(result, ("04", "Invalid amount"))
        self.assertEqual(connection.commit_count, 0)
        self.assertEqual(connection.rollback_count, 1)
        self.assertTrue(connection.fake_cursor.closed)

    def test_order_information_mismatch_is_rejected(self):
        connection = _FakeVnpayConnection()
        params = self.valid_params()
        params["vnp_OrderInfo"] = "Wrong order"

        result = _process_vnpay_ipn(connection, params)

        self.assertEqual(result, ("01", "Order information mismatch"))
        self.assertEqual(connection.rollback_count, 1)
        self.assertEqual(connection.commit_count, 0)

    def test_late_capture_on_cancelled_payment_requires_a_single_refund(self):
        connection = _FakeVnpayConnection(
            order_status="DA_HUY", order_payment_status="THAT_BAI", payment_status="THAT_BAI",
        )
        self.assertEqual(_process_vnpay_ipn(connection, self.valid_params())[0], "00")
        sql = " ".join(query for query, _ in connection.fake_cursor.queries)
        self.assertIn("SET TRANGTHAI = 'CHO_HOAN_TIEN'", sql)
        self.assertIn("SET TRANGTHAI_THANH_TOAN = 'CHO_HOAN_TIEN'", sql)
        self.assertIn("LICH_SU_DON_HANG", sql)
        self.assertNotIn("SET HAN_GIU = NULL", sql)
        self.assertEqual(connection.commit_count, 1)
        for state in ("CHO_HOAN_TIEN", "DA_HOAN_TIEN"):
            repeated = _FakeVnpayConnection(payment_status=state)
            self.assertEqual(_process_vnpay_ipn(repeated, self.valid_params())[0], "02")
            self.assertEqual(repeated.commit_count, 0)

    def test_successful_ipn_commits_payment_and_keeps_order_for_fulfilment(self):
        connection = _FakeVnpayConnection()

        result = _process_vnpay_ipn(connection, self.valid_params())

        self.assertEqual(result, ("00", "Confirm Success"))
        self.assertEqual(connection.commit_count, 1)
        self.assertEqual(connection.rollback_count, 0)
        sql = "\\n".join(query for query, _ in connection.fake_cursor.queries)
        self.assertIn("SET TRANGTHAI = 'THANH_CONG'", sql)
        self.assertRegex(sql, r"UPDATE dbo\.DON_HANG_ONLINE\s+SET HAN_GIU = NULL, TRANGTHAI_THANH_TOAN = 'THANH_CONG'")
        self.assertTrue(connection.fake_cursor.closed)

    def test_duplicate_success_callback_is_acknowledged_without_second_update(self):
        connection = _FakeVnpayConnection(payment_status="THANH_CONG")

        result = _process_vnpay_ipn(connection, self.valid_params())

        self.assertEqual(result, ("02", "Order already confirmed"))
        self.assertEqual(connection.commit_count, 0)
        self.assertEqual(connection.rollback_count, 1)
        self.assertEqual(len(connection.fake_cursor.queries), 2)

    def test_success_after_invalid_reservation_is_marked_for_refund_review(self):
        connection = _FakeVnpayConnection(hold_check=(1, 1))

        result = _process_vnpay_ipn(connection, self.valid_params())

        self.assertEqual(result, ("00", "Payment received; refund review required"))
        self.assertEqual(connection.commit_count, 1)
        sql = "\\n".join(query for query, _ in connection.fake_cursor.queries)
        self.assertIn("SET TRANGTHAI = 'CHO_HOAN_TIEN'", sql)
        self.assertIn("N'VNPAY'", sql)

    def test_failed_payment_does_not_claim_a_shared_placeholder_reference(self):
        for reference in ("0", "", " 0 "):
            with self.subTest(reference=reference):
                connection = _FakeVnpayConnection()
                params = dict(self.valid_params(), vnp_ResponseCode="24", vnp_TransactionStatus="02",
                              vnp_TransactionNo=reference)
                self.assertEqual(_process_vnpay_ipn(connection, params)[0], "00")
                updates = [args for sql, args in connection.fake_cursor.queries
                           if "UPDATE dbo.vw_GiaoDichShop" in sql]
                self.assertEqual(updates, [(None, 123)])

    def test_success_without_gateway_number_does_not_mark_order_as_paid(self):
        for number in (None, "", "0", " 000 "):
            with self.subTest(number=number):
                connection = _FakeVnpayConnection()
                params = self.valid_params()
                if number is None:
                    del params["vnp_TransactionNo"]
                else:
                    params["vnp_TransactionNo"] = number
                self.assertEqual(_process_vnpay_ipn(connection, params)[0], "99")
                self.assertEqual(connection.commit_count, 0)
                self.assertEqual(connection.rollback_count, 1)
                self.assertFalse(any("UPDATE dbo." in sql for sql, _ in connection.fake_cursor.queries))

    def test_overlong_gateway_reference_is_not_silently_truncated(self):
        connection = _FakeVnpayConnection()
        params = dict(self.valid_params(), vnp_TransactionNo="1" * 151)
        self.assertEqual(_process_vnpay_ipn(connection, params)[0], "99")
        self.assertEqual(connection.commit_count, 0)
        self.assertEqual(connection.rollback_count, 1)
        self.assertFalse(any("UPDATE dbo." in sql for sql, _ in connection.fake_cursor.queries))

    def test_failed_payment_releases_reserved_stock_and_cancels_order(self):
        connection = _FakeVnpayConnection()
        params = self.valid_params()
        params["vnp_ResponseCode"] = "24"
        params["vnp_TransactionStatus"] = "02"

        result = _process_vnpay_ipn(connection, params)

        self.assertEqual(result, ("00", "Confirm Success"))
        self.assertEqual(connection.commit_count, 1)
        sql = "\\n".join(query for query, _ in connection.fake_cursor.queries)
        self.assertIn("SET TRANGTHAI = 'THAT_BAI'", sql)
        self.assertIn("SET TRANGTHAI = 'DA_GIAI_PHONG'", sql)
        self.assertIn("TRANGTHAI = 'DA_HUY'", sql)


class VnpayIpnRouteTests(unittest.TestCase):
    def test_ipn_acknowledgement_logs_diagnostics_without_query_secrets(self):
        request = Request({
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": "/api/v1/storefront/payments/vnpay/ipn",
            "raw_path": b"/api/v1/storefront/payments/vnpay/ipn",
            "query_string": (
                b"vnp_TxnRef=123&vnp_ResponseCode=00"
                b"&vnp_TransactionStatus=00&vnp_SecureHash=do-not-log-this"
            ),
            "headers": [],
            "client": ("127.0.0.1", 12345),
            "server": ("bookhub.example.test", 443),
            "root_path": "",
        })

        with patch(
            "backend.routes.storefront._process_vnpay_ipn",
            return_value=("97", "Invalid signature"),
        ):
            with self.assertLogs("bookstore.web.storefront", level="WARNING") as captured:
                response = vnpay_ipn(request, connection=object())

        self.assertEqual(response, {
            "RspCode": "97", "Message": "Invalid signature"
        })
        log_output = "\n".join(captured.output)
        self.assertIn("transaction_ref=invalid", log_output)
        self.assertNotIn("transaction_ref=123", log_output)
        self.assertIn("result_code=97", log_output)
        self.assertNotIn("do-not-log-this", log_output)
        self.assertNotIn("vnp_SecureHash", log_output)
        with (patch("backend.routes.storefront._process_vnpay_ipn", return_value=("00", "OK")),
              self.assertLogs("bookstore.web.storefront", level="INFO") as accepted):
            vnpay_ipn(request, connection=object())
        self.assertIn("transaction_ref=123", str(accepted.output))

class StorefrontInputNormalizationTests(unittest.TestCase):
    def test_registration_rejects_blank_name_and_trims_phone(self):
        with self.assertRaises(ValueError):
            CustomerRegister(
                full_name="   ",
                email="an@example.test",
                phone="0912345678",
                password="Passw0rd",
            )

        payload = CustomerRegister(
            full_name="  Nguyễn An  ",
            email="an@example.test",
            phone=" 0912345678 ",
            password="Passw0rd",
        )
        self.assertEqual(payload.full_name, "Nguyễn An")
        self.assertEqual(payload.phone, "0912345678")

    def test_order_rejects_blank_receiver_and_address_and_trims_phone(self):
        base = {
            **QUOTE_FIELDS,
            "receiver_name": "Nguyễn An",
            "receiver_phone": "0912345678",
            "province_id": 17,
            "ward_id": 10101,
            "address_detail": "12 Nguyễn Văn Linh",
            "payment_method": "COD",
        }
        with self.assertRaises(ValueError):
            OrderCreate(**{**base, "receiver_name": "   "})
        with self.assertRaises(ValueError):
            OrderCreate(**{**base, "address_detail": "   "})

        payload = OrderCreate(**{
            **base,
            "receiver_name": "  Nguyễn An  ",
            "receiver_phone": " 0912345678 ",
            "address_detail": "  12 Nguyễn Văn Linh  ",
        })
        self.assertEqual(payload.receiver_name, "Nguyễn An")
        self.assertEqual(payload.receiver_phone, "0912345678")
        self.assertEqual(payload.address_detail, "12 Nguyễn Văn Linh")

    def test_address_rejects_blank_values_and_normalizes_input(self):
        base = {
            "full_name": "Nguyễn An",
            "phone": "0912345678",
            "province_id": 17,
            "ward_id": 10101,
            "address_detail": "12 Nguyễn Văn Linh",
        }
        for field in ("full_name", "address_detail"):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    AddressWrite(**{**base, field: "   "})

        payload = AddressWrite(**{
            **base,
            "full_name": "  Nguyễn An  ",
            "phone": " 0912345678 ",
            "address_detail": "  12 Nguyễn Văn Linh  ",
        })
        self.assertEqual(payload.full_name, "Nguyễn An")
        self.assertEqual(payload.phone, "0912345678")
        self.assertEqual(payload.address_detail, "12 Nguyễn Văn Linh")
        self.assertNotIn("note", payload.model_dump())
        with self.assertRaises(ValueError):
            AddressWrite(**base, note="Giao giờ hành chính")

    def test_saved_address_exposes_only_ids_for_the_current_ghn_environment(self):
        row = (5, "Nguyễn An", "0912345678", "Đà Nẵng", "Phường Hải Châu",
               "12 Nguyễn Văn Linh", 1, "staging", 17, 10101)
        current = storefront._address_record(row, "staging")
        self.assertNotIn("note", current)
        self.assertTrue(current["is_default"])
        self.assertEqual((current["province_id"], current["ward_id"]), (17, 10101))
        other = storefront._address_record(row, "production")
        self.assertTrue(other["requires_update"])
        self.assertIsNone(other["province_id"])
        self.assertIsNone(other["ward_id"])


if __name__ == "__main__":
    unittest.main()


class CustomerAccountRecoveryModelTests(unittest.TestCase):
    def test_customer_email_request_accepts_valid_email(self):
        request = CustomerEmailRequest(email="an@example.test")
        self.assertEqual(request.email, "an@example.test")

    def test_customer_verification_token_requires_opaque_token_length(self):
        with self.assertRaises(ValueError):
            CustomerEmailVerification(token="short-token")

    def test_customer_password_reset_requires_eight_characters_and_confirmation(self):
        with self.assertRaises(ValueError):
            CustomerPasswordReset(token="a" * 43, new_password="Pass123", confirm_password="Pass123")
        with self.assertRaises(ValueError):
            CustomerPasswordReset(token="a" * 43, new_password="Password8", confirm_password="Different8")
        payload = CustomerPasswordReset(
            token="a" * 43, new_password="Passw0rd", confirm_password="Passw0rd"
        )
        self.assertEqual(payload.new_password, "Passw0rd")

    def test_customer_auth_tokens_are_sha256_digests(self):
        from backend.routes.storefront import _token_digest
        token = "opaque-one-time-token"
        digest = _token_digest(token)
        self.assertNotEqual(digest, token)
        self.assertEqual(len(digest), 64)
