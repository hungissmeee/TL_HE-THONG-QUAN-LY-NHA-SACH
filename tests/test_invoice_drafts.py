"""Pairing, concurrent edits, stock checks and a single shared checkout."""
import asyncio
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.routes.invoice_drafts import revisions
from backend.session_store import SessionStore
from backend.settings import Settings
from tests.test_web_business_api import FakeInvoiceService

BASE = "/api/v1/invoice-drafts"
CART = {"items": {"SP001": 1}, "cash": "500", "promotion": ""}
SALE = {"items": [{"product_code": "SP001", "quantity": 1, "expected_price": 100, "expected_vat": 8}],
        "cash": "500.00", "promotion_code": None, "expected_discount_rate": 0}


class DraftTests(unittest.TestCase):
    def setUp(self):
        settings = Settings.from_env()
        self.store = SessionStore(settings)
        self.app = create_app(settings, self.store)
        self.client = self.enterContext(TestClient(self.app))
        self.service = FakeInvoiceService()
        self.enterContext(patch("backend.routes.invoices._service", return_value=self.service))
        self.enterContext(patch("backend.app.connect_as_sql_login"))
        self.enterContext(patch("backend.app.read_sql_principal", side_effect=lambda db, name: self.principal(name)))
        self.pc = self.headers("NV1")
        self.phone = self.headers("NV1")

    @staticmethod
    def principal(name):
        return {"user": {"username": name, "role": "Thu ngân" if name != "warehouse" else "Nhân viên kho"},
                "permissions": ["invoices"]}

    def headers(self, name):
        settings = self.app.state.settings
        sid, csrf, _ = self.store.create(name, "test", self.principal(name))
        return {"cookie": f"{settings.session_cookie_name}={sid}; {settings.csrf_cookie_name}={csrf}",
                "X-CSRF-Token": csrf}

    def start(self):
        result = self.client.post(BASE, headers=self.pc, json=CART)
        self.assertEqual(result.status_code, 200, result.text)
        body = result.json()
        return BASE + "/" + body["handle"], {"code": body["draft"]["code"]}

    def pair(self):
        pc, code = self.start()
        joined = self.client.post(BASE + "/join", headers=self.phone, json=code).json()
        self.assertTrue(joined["draft"]["paired"])
        self.assertEqual(joined["draft"]["items"], CART["items"])
        self.assertEqual(joined["draft"]["code"], "")
        return pc, BASE + "/" + joined["handle"], joined["draft"]["version"]

    def test_same_account_one_time_code_session_bound_and_expiry(self):
        post = self.client.post
        self.assertEqual(post(BASE, json=CART).status_code, 401)
        self.assertEqual(post(BASE, headers={"cookie": self.pc["cookie"]}, json=CART).status_code, 403)
        self.assertEqual(post(BASE, headers=self.headers("warehouse"), json=CART).status_code, 403)
        pc, code = self.start()
        self.assertRegex(code["code"], r"^[0-9]{6}$")
        self.assertEqual(post(BASE+"/join", headers=self.headers("NV2"), json=code).status_code, 404)
        self.assertEqual(self.client.get(pc, headers=self.phone).status_code, 404)
        with patch("backend.routes.invoice_drafts.monotonic", return_value=10**12):
            self.assertEqual(post(BASE+"/join", headers=self.phone, json=code).status_code, 404)
        fresh = post(pc+"/invite", headers=self.pc).json()
        self.assertNotEqual(code["code"], fresh["code"])
        self.assertEqual(post(BASE+"/join", headers=self.phone, json=code).status_code, 404)
        code = {"code": fresh["code"]}
        self.assertEqual(post(BASE+"/join", headers=self.phone, json=code).status_code, 200)
        self.assertEqual(post(BASE+"/join", headers=self.headers("NV1"), json=code).status_code, 404)
        self.assertEqual(post(pc+"/invite", headers=self.pc).status_code, 409)
        self.assertEqual(self.client.get(pc, headers=self.phone).status_code, 404)
        self.assertEqual(self.client.get(pc+"/events", headers={**self.pc, "sec-fetch-site": "cross-site"}).status_code, 403)

    def test_shared_quantity_field_conflicts_and_leave_do_not_affect_other_drafts(self):
        pc, phone, _ = self.pair()
        separate, _ = self.start()
        def edit(path, data):
            return self.client.post(path+"/change", headers=self.pc if path == pc else self.phone, json=data)
        add = {"action": "add", "code": "SP001"}
        self.assertEqual(edit(pc, add).json()["items"]["SP001"], 2)
        self.assertEqual(edit(phone, add).json()["items"]["SP001"], 3)
        delete = {"action": "quantity", "code": "SP001", "expected": 2, "quantity": 0}
        self.assertEqual(edit(pc, delete).status_code, 409)
        self.assertEqual(edit(phone, {**delete, "expected": 3, "quantity": 5}).status_code, 409)
        self.assertEqual(edit(pc, {**add, "code": "missing"}).status_code, 409)
        self.assertEqual(edit(phone, {**delete, "expected": 3}).json()["items"], {})
        for field, value in (("promotion", "KM01"), ("cash", "600")):
            change = {"action": field, "expected": CART[field], "value": value}
            self.assertEqual(edit(pc, change).status_code, 200)
            self.assertEqual(edit(phone, change).status_code, 409)
            self.assertEqual(self.client.get(phone, headers=self.phone).json()[field], value)
        self.assertEqual(self.client.get(separate, headers=self.pc).json()["items"], CART["items"])
        self.assertEqual(self.client.post(phone+"/leave", headers=self.phone).status_code, 200)
        self.assertEqual(self.client.get(phone, headers=self.phone).status_code, 404)
        self.assertFalse(self.client.get(pc, headers=self.pc).json()["paired"])

    def test_lost_browser_can_be_replaced_without_forking_the_cart(self):
        pc, phone, _ = self.pair()
        self.assertFalse(self.client.post(pc+"/disconnect", headers=self.pc).json()["paired"])
        self.assertEqual(self.client.get(phone, headers=self.phone).status_code, 404)
        new_code = self.client.post(pc+"/invite", headers=self.pc).json()["code"]
        joined = self.client.post(BASE+"/join", headers=self.phone, json={"code": new_code}).json()
        self.assertEqual(joined["draft"]["items"], CART["items"])
        self.assertNotEqual(BASE + "/" + joined["handle"], phone)

    def test_two_concurrent_checkouts_and_a_retry_create_one_sale(self):
        pc, phone, version = self.pair()
        data = {"version": version, "invoice": SALE}
        started, release = Event(), Event()

        def blocked(*args, **kwargs):
            started.set()
            self.assertTrue(release.wait(5))
            return "HD100"

        with patch.object(self.service, "create_invoice", side_effect=blocked) as create, ThreadPoolExecutor(1) as pool:
            result = pool.submit(self.client.post, phone+"/save", headers=self.phone, json=data)
            try:
                self.assertTrue(started.wait(5))
                self.assertTrue(self.client.get(pc, headers=self.pc).json()["saving"])
                self.assertEqual(self.client.post(pc+"/save", headers=self.pc, json=data).status_code, 409)
                add = {"action": "add", "code": "SP001"}
                self.assertEqual(self.client.post(pc+"/change", headers=self.pc, json=add).status_code, 409)
            finally:
                release.set()
            self.assertEqual(result.result().json()["mahd"], "HD100")
            self.assertEqual(self.client.post(pc+"/save", headers=self.pc, json=data).json()["mahd"], "HD100")
            self.assertEqual(self.client.get(pc, headers=self.pc).json()["mahd"], "HD100")
            create.assert_called_once()

    def test_stale_checkout_rejected_failed_checkout_unlocks_and_stream_has_only_revisions(self):
        pc, phone, version = self.pair()
        draft = self.app.state.invoice_drafts.handles[pc.split("/")[-1]]
        async def first_event():
            stream = revisions(draft, phone.split("/")[-1])
            try:
                return await anext(stream)
            finally:
                await stream.aclose()
        self.assertEqual(asyncio.run(first_event()), f"retry: 1500\ndata: {version}\n\n")
        def save(v, invoice):
            return self.client.post(phone+"/save", headers=self.phone, json={"version": v, "invoice": invoice})
        self.assertEqual(save(version-1, SALE).status_code, 409)
        self.assertEqual(save(version, {**SALE, "promotion_code": "KM01"}).status_code, 409)
        self.assertEqual(save(version, {**SALE, "cash": "600"}).status_code, 409)
        wrong_price = {**SALE, "items": [{**SALE["items"][0], "expected_price": 10}]}
        self.assertEqual(save(version, wrong_price).status_code, 409)
        self.assertIsNone(self.service.created)
        latest = self.client.get(pc, headers=self.pc).json()
        self.assertFalse(latest["saving"])
        self.assertEqual(save(latest["version"], SALE).json()["mahd"], "HD002")
