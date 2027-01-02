"""Pairing, concurrent edits, stock checks and a single shared checkout."""
import asyncio
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.paired_drafts import revisions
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

    def listen(self, path):
        handle = path.rsplit("/", 1)[1]
        draft = self.app.state.invoice_drafts.handles[handle]
        stream = revisions(draft, handle)
        self.client.portal.call(anext, stream)
        self.addCleanup(self.client.portal.call, stream.aclose)
        return stream

    def start(self, cart=CART, listen=True):
        result = self.client.post(BASE, headers=self.pc, json=cart)
        self.assertEqual(result.status_code, 200, result.text)
        body = result.json()
        self.assertTrue(body["draft"]["accepting"])
        self.assertNotIn("code", body["draft"])
        path = BASE + "/" + body["handle"]
        if listen:
            self.listen(path)
        return path

    def join(self, headers=None, **body):
        return self.client.post(BASE + "/join", headers=headers or self.phone, json=body)

    def pair(self):
        pc = self.start()
        joined = self.join().json()
        self.assertTrue(joined["draft"]["paired"])
        self.assertFalse(joined["draft"]["accepting"])
        self.assertEqual(joined["draft"]["items"], CART["items"])
        return pc, BASE + "/" + joined["handle"], joined["draft"]["version"]

    def test_lookup_json_preserves_money_dates_unicode_and_private_headers(self):
        from datetime import date, datetime, time
        from decimal import Decimal
        from fastapi.encoders import jsonable_encoder

        product = self.service.list_available_products()[0]
        product.update(tensp='Sách "Tập 2" – Việt', manufactured_at=date(2026, 12, 31),
                       price=Decimal("50000.50"), vat=Decimal("8.00"), isbn=None)
        shift = {"maca": 10, "soca": 1, "day": datetime(2027, 1, 1), "start": time(7, 15)}
        employee = self.service.get_employee_and_active_shift("NV1")
        employee["active_shift"] = shift
        with patch.object(self.service, "list_available_products", return_value=[product]), patch.object(
            self.service, "get_employee_and_active_shift", return_value=employee
        ):
            lookups = self.client.get("/api/v1/invoices/lookups", headers=self.pc)
            opened = self.client.post(BASE, headers=self.pc, json=CART)
        for response in (lookups, opened):
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "private, no-store")
            self.assertEqual(response.headers["content-type"], "application/json")
        data = lookups.json()
        self.assertEqual(data["products"], jsonable_encoder([product]))
        self.assertEqual(data["active_shift"], jsonable_encoder(shift))
        self.assertEqual(data, opened.json()["lookups"])

    def test_member_sync_does_not_share_phone_or_allow_stale_customer_on_checkout(self):
        pc, phone, _ = self.pair()
        missing_email = {"expected": None, "details": {"contact": "0912345678", "full_name": "An"}}
        self.assertEqual(self.client.post(pc+"/member", headers=self.pc, json=missing_email).status_code, 422)
        member = {"code": "KH01", "name": "An", "tier": 1, "orders": 0, "spend": 0}
        with patch("backend.routes.invoice_drafts.resolve_member",return_value=member):
            select = self.client.post(pc+"/member", headers=self.pc,
                                      json={"expected":None,"details":{"contact":"0912345678"}})
        self.assertEqual(select.status_code,200,select.text)
        remote = self.client.get(phone,headers=self.phone)
        self.assertNotIn("0912345678", remote.text)
        self.assertEqual(remote.json()["member"], member)
        data = {"version":remote.json()["version"],"invoice":SALE}
        self.assertEqual(self.client.post(phone+"/save",headers=self.phone,json=data).status_code,409)
        data["invoice"] = {**SALE, "customer_code":"KH01"}
        self.assertEqual(self.client.post(phone+"/save",headers=self.phone,json=data).json()["mahd"], "HD002")
        self.assertEqual(self.service.created[0]["customer_code"],"KH01")

    def test_automatic_join_requires_two_logins_same_account_permission_and_csrf(self):
        post = self.client.post
        self.assertEqual(post(BASE, json=CART).status_code, 401)
        self.assertEqual(post(BASE, headers={"cookie": self.pc["cookie"]}, json=CART).status_code, 403)
        self.assertEqual(post(BASE, headers=self.headers("warehouse"), json=CART).status_code, 403)
        self.assertEqual(self.join().status_code, 404)
        pc = self.start()
        self.assertEqual(post(BASE+"/join", json={}).status_code, 401)
        self.assertEqual(self.join({"cookie": self.phone["cookie"]}).status_code, 403)
        self.assertEqual(self.join(self.headers("warehouse")).status_code, 403)
        self.assertEqual(self.join(self.pc).status_code, 404)
        self.assertEqual(self.join(self.headers("NV2")).status_code, 404)
        self.assertEqual(self.join(username="NV1").status_code, 422)
        self.assertEqual(self.join(code="123456").status_code, 422)
        self.assertEqual(self.join(self.headers("nv1")).status_code, 200)
        self.assertEqual(self.join().status_code, 404)
        self.assertEqual(post(pc+"/allow", headers=self.pc).status_code, 409)
        self.assertEqual(self.client.get(pc, headers=self.phone).status_code, 404)
        self.assertEqual(self.client.get(pc+"/events", headers={**self.pc, "sec-fetch-site": "cross-site"}).status_code, 403)

    def test_only_live_screens_with_valid_staff_logins_are_discoverable(self):
        pc = self.start(listen=False)
        self.assertEqual(self.join().status_code, 404)
        stream = self.listen(pc)
        self.client.portal.call(stream.aclose)
        self.assertEqual(self.join().status_code, 404)
        self.listen(pc)
        self.assertEqual(self.client.post("/api/v1/auth/logout", headers=self.pc).status_code, 200)
        self.assertEqual(self.join().status_code, 404)

    def test_multiple_drafts_require_selection_and_stale_choice_never_redirects(self):
        first = self.start()
        self.start({"items": {}, "cash": "", "promotion": ""})
        options = self.join().json()["choices"]
        self.assertEqual([o["slot"] for o in options], [1, 2])
        self.assertEqual(options[0]["product"], "Sách A")
        self.assertEqual(options[1]["quantity"], 0)
        self.assertNotIn("handle", options[0])
        self.assertNotIn("cash", options[0])
        selected = options[0]["selection"]
        self.assertEqual(self.join(self.headers("NV2"), selection=selected).status_code, 404)
        self.assertFalse(self.client.post(first+"/disconnect", headers=self.pc).json()["accepting"])
        self.assertEqual(self.join(selection=selected).status_code, 404)
        self.assertTrue(self.client.post(first+"/allow", headers=self.pc).json()["accepting"])
        self.assertEqual(self.join(selection=selected).status_code, 404)
        selected = options[1]["selection"]
        joined = self.join(selection=selected).json()
        self.assertEqual(joined["draft"]["items"], {})
        self.assertFalse(self.client.get(first, headers=self.pc).json()["paired"])
        self.assertEqual(self.join().json()["draft"]["items"], CART["items"])
        self.assertEqual(self.client.post(BASE+"/"+joined["handle"]+"/leave", headers=self.phone).status_code, 200)
        self.assertEqual(self.join(selection=selected).status_code, 404)
        self.assertEqual(self.join().json()["draft"]["items"], {})

    def test_only_one_of_two_phones_can_join(self):
        pc = self.start()
        second = self.headers("NV1")
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(self.join, [self.phone, second]))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 404])
        self.assertTrue(self.client.get(pc, headers=self.pc).json()["paired"])

    def test_saved_closed_and_expired_drafts_are_not_reused(self):
        pc = self.start()
        version = self.client.get(pc, headers=self.pc).json()["version"]
        result = self.client.post(pc+"/save", headers=self.pc, json={"version":version, "invoice":SALE})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(self.join().status_code, 404)
        pc = self.start()
        self.assertEqual(self.client.post(pc+"/leave", headers=self.pc).status_code, 200)
        self.assertEqual(self.join().status_code, 404)
        pc = self.start()
        drafts = self.app.state.invoice_drafts
        self.client.portal.call(drafts.expire, drafts.handles[pc.rsplit("/", 1)[1]])
        self.assertEqual(self.join().status_code, 404)

    def recoveries(self, headers=None):
        response = self.client.get(BASE, headers=headers or self.pc)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["items"]

    def test_restore_last_exit_with_current_prices_and_no_second_copy(self):
        pc, phone, _ = self.pair()
        self.listen(phone)
        self.assertFalse(self.client.post(pc+"/leave", headers=self.pc).json()["parked"])
        self.assertEqual(self.recoveries(), [])
        fields = [{"action":"cash","expected":"500","value":"600"},
                  {"action":"promotion","expected":"","value":"KM01"}]
        self.assertTrue(self.client.post(phone+"/leave", headers=self.phone, json={"fields":fields}).json()["parked"])
        [row] = self.recoveries()
        self.assertEqual((row["product"], row["quantity"]), ("Sách A", 1))
        self.assertNotIn("cash", row)
        path = BASE+"/"+row["id"]
        other = self.headers("NV2")
        self.assertEqual(self.recoveries(other), [])
        self.assertEqual(self.client.post(path+"/resume", headers=other).status_code, 404)
        self.assertEqual(self.client.post(path+"/discard", headers=other).status_code, 404)
        self.assertEqual(self.client.get(BASE, headers=self.headers("warehouse")).status_code, 403)
        self.assertEqual(self.client.post(path+"/resume", headers={"cookie":self.pc["cookie"]}).status_code, 403)
        products = self.service.list_available_products()
        with patch.object(self.service, "list_available_products", return_value=[]):
            self.assertEqual(self.client.post(path+"/resume", headers=self.pc).status_code, 409)
            self.assertEqual(self.recoveries(), [row])
        products[0]["price"] = 120
        with patch.object(self.service, "list_available_products", return_value=products):
            with ThreadPoolExecutor(2) as pool:
                results = list(pool.map(lambda h:self.client.post(path+"/resume", headers=h), [self.pc,self.phone]))
        self.assertEqual(sorted(r.status_code for r in results), [200,404])
        restored = next(r.json() for r in results if r.status_code==200)
        self.assertEqual(restored["lookups"]["products"][0]["price"], 120)
        self.assertEqual(restored["draft"]["items"], CART["items"])
        self.assertEqual(restored["draft"]["cash"], "600")
        self.assertEqual(restored["draft"]["promotion"], "KM01")
        self.assertTrue(restored["draft"]["accepting"])
        self.assertEqual(self.recoveries(), [])

    def test_empty_paid_discarded_and_expired_carts_cannot_be_restored(self):
        empty = self.start({"items": {}, "cash": "100", "promotion": ""})
        self.assertFalse(self.client.post(empty+"/leave", headers=self.pc).json()["parked"])
        pc = self.start()
        result = self.client.post(pc+"/save", headers=self.pc, json={"version":0, "invoice":SALE})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.recoveries(), [])
        for _ in range(2):
            self.client.post(self.start()+"/leave", headers=self.pc)
        first, second = self.recoveries()
        path = BASE+"/"+first["id"]
        self.assertEqual(self.client.post(path+"/discard", headers=self.phone).status_code, 200)
        self.assertEqual(self.client.post(path+"/resume", headers=self.pc).status_code, 404)
        self.assertEqual(self.recoveries(), [second])
        registry = self.app.state.invoice_drafts
        self.client.portal.call(registry.retire, registry.parked[second["id"]])
        self.assertEqual(self.recoveries(), [])

    def test_lost_tab_can_be_recovered_but_reconnected_tab_cannot_be_taken_over(self):
        pc = self.start(listen=False)
        stream = self.listen(pc)
        self.client.portal.call(stream.aclose)
        [row] = self.recoveries()
        path = BASE+"/"+row["id"]
        stream = self.listen(pc)
        self.assertEqual(self.client.post(path+"/resume", headers=self.phone).status_code, 404)
        self.assertEqual(self.client.post(path+"/discard", headers=self.phone).status_code, 404)
        self.client.portal.call(stream.aclose)
        self.assertEqual(self.client.post(path+"/resume", headers=self.phone).status_code, 200)
        self.assertEqual(self.client.get(pc, headers=self.pc).status_code, 404)
        self.assertEqual(self.recoveries(), [])

    def test_leaving_with_pending_typing_does_not_replace_newer_cash(self):
        pc, phone, _ = self.pair()
        change = {"action":"cash","expected":"500","value":"700"}
        self.client.post(pc+"/change", headers=self.pc, json=change)
        pending = {"fields":[{**change,"value":"600"}]}
        self.assertEqual(self.client.post(phone+"/leave", headers=self.phone, json=pending).status_code, 200)
        self.assertEqual(self.client.get(pc, headers=self.pc).json()["cash"], "700")

    def test_idle_paired_cart_reopens_for_pairing_and_only_recent_drafts_are_kept(self):
        pc, _, _ = self.pair()
        registry = self.app.state.invoice_drafts
        self.client.portal.call(registry.expire, registry.handles[pc.rsplit("/", 1)[1]])
        [row] = self.recoveries()
        opened = self.client.post(BASE+"/"+row["id"]+"/resume", headers=self.pc).json()
        self.assertTrue(opened["draft"]["accepting"])
        url = BASE+"/"+opened["handle"]
        self.client.post(url+"/disconnect", headers=self.pc)
        self.client.post(url+"/leave", headers=self.pc)
        [row] = self.recoveries()
        opened = self.client.post(BASE+"/"+row["id"]+"/resume", headers=self.pc).json()
        self.assertFalse(opened["draft"]["accepting"])
        self.client.post(BASE+"/"+opened["handle"]+"/leave", headers=self.pc)
        [old] = self.recoveries()
        with patch("backend.paired_drafts.MAX_RECOVERIES", 2):
            for _ in range(2):
                self.client.post(self.start()+"/leave", headers=self.pc)
        self.assertEqual(len(self.recoveries()), 2)
        self.assertNotIn(old, self.recoveries())
        with patch("backend.paired_drafts.RECOVERY_SECONDS", 0):
            self.client.post(self.start()+"/leave", headers=self.pc)
        self.assertEqual(len(self.recoveries()), 2)

    def test_shared_quantity_field_conflicts_and_leave_do_not_affect_other_drafts(self):
        pc, phone, _ = self.pair()
        separate = self.start()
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

    def test_voluntary_leave_keeps_the_same_cart_ready_to_pair_in_both_directions(self):
        pc, phone, _ = self.pair()
        edit = self.client.post(phone+"/change", headers=self.phone, json={"action": "add", "code": "SP001"})
        self.assertEqual(edit.status_code, 200)

        def leave_and_rejoin(leaving, login, staying, other):
            self.assertEqual(self.client.post(leaving+"/leave", headers=login).status_code, 200)
            self.assertEqual(self.client.get(leaving, headers=login).status_code, 404)
            remaining = self.client.get(staying, headers=other).json()
            self.assertFalse(remaining["paired"])
            self.assertTrue(remaining["accepting"])
            self.assertEqual(self.join(self.headers("NV2")).status_code, 404)
            joined = self.join(login).json()
            new_path = BASE + "/" + joined["handle"]
            self.assertNotEqual(new_path, leaving)
            self.assertTrue(joined["draft"]["paired"])
            self.assertFalse(joined["draft"]["accepting"])
            self.assertEqual(joined["draft"]["items"], {"SP001": 2})
            self.assertEqual(joined["draft"]["cash"], CART["cash"])
            self.assertEqual(self.join(self.headers("NV1")).status_code, 404)
            return new_path

        new_phone = leave_and_rejoin(phone, self.phone, pc, self.pc)
        self.listen(new_phone)
        leave_and_rejoin(pc, self.pc, new_phone, self.phone)

    def test_lost_browser_can_be_replaced_without_forking_the_cart(self):
        pc, phone, _ = self.pair()
        remaining = self.client.post(pc+"/disconnect", headers=self.pc).json()
        self.assertFalse(remaining["paired"])
        self.assertFalse(remaining["accepting"])
        self.assertEqual(self.client.get(phone, headers=self.phone).status_code, 404)
        self.assertEqual(self.join().status_code, 404)
        self.assertTrue(self.client.post(pc+"/allow", headers=self.pc).json()["accepting"])
        joined = self.join().json()
        self.assertEqual(joined["draft"]["items"], CART["items"])
        self.assertNotEqual(BASE + "/" + joined["handle"], phone)

    def test_qr_and_simulation_require_staff_csrf_and_the_matching_reference(self):
        from datetime import timedelta
        from backend.online_time import vietnam_now

        path = "/api/v1/invoices/payments/vnpay/"
        ref, test_ref = "POS" + "A"*20, "POST" + "B"*19
        state = {"reference": ref, "status": "CHO_THANH_TOAN", "amount": 50000,
                 "created_at": vietnam_now(), "expires_at": vietnam_now()+timedelta(minutes=10)}
        with patch("backend.pos_payments.payment_state", return_value=state), patch(
            "backend.pos_payments.mode", return_value="sandbox"
        ), patch("backend.pos_qr.generate", return_value={"state": "pending"}) as generate:
            for suffix in ("/qr", "/simulate"):
                url = path + ref + suffix
                self.assertEqual(self.client.post(url).status_code, 401)
                self.assertEqual(self.client.post(url, headers={"cookie": self.pc["cookie"]}).status_code, 403)
                self.assertEqual(self.client.post(url, headers=self.headers("warehouse")).status_code, 403)
            self.assertEqual(self.client.post(path+ref+"/simulate", headers=self.pc).status_code, 403)
            self.assertEqual(self.client.post(path+test_ref+"/simulate", headers=self.pc).status_code, 403)
            self.assertNotIn("payment_url", self.client.get(path+ref, headers=self.pc).json())
            generate.assert_not_called()
            result = self.client.post(path+ref+"/qr", headers=self.phone)
            self.assertEqual(result.json(), {"state": "pending"})
            self.assertIn("no-store", result.headers["cache-control"])
            generate.assert_called_once()
            state["reference"] = test_ref
            self.assertEqual(self.client.post(path+test_ref+"/qr", headers=self.pc).status_code, 409)
            generate.assert_called_once()

    def test_bank_transfer_stays_locked_on_both_devices_until_confirmed(self):
        pc, phone, version = self.pair()
        ref = "POS" + "A" * 20
        edit = {"action": "payment_method", "expected": "TIEN_MAT", "value": "CHUYEN_KHOAN"}
        post = self.client.post
        result = post(pc + "/change", headers=self.pc, json=edit)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(self.client.get(phone, headers=self.phone).json()["payment_method"], "CHUYEN_KHOAN")
        self.assertEqual(post(pc + "/change", headers=self.pc, json=edit).status_code, 409)
        checkout = {"version": result.json()["version"], "invoice": SALE}
        self.assertEqual(post(pc + "/save", headers=self.pc, json=checkout).status_code, 409)
        invoice = {**SALE, "payment_method": "CHUYEN_KHOAN", "cash": None}
        checkout["invoice"] = invoice
        with patch("backend.pos_payments.mode", return_value="sandbox"), patch.object(
            self.service, "create_invoice", return_value={"reference": ref}
        ) as create:
            invoice["transfer_confirmed"] = True
            self.assertEqual(post(pc + "/save", headers=self.pc, json=checkout).status_code, 409)
            invoice["transfer_confirmed"] = False
            checkout["version"] = self.client.get(pc, headers=self.pc).json()["version"]
            saved = post(pc + "/save", headers=self.pc, json=checkout)
            self.assertEqual(saved.json(), {"created": False, "payment_ref": ref})
            self.assertEqual(post(phone + "/save", headers=self.phone, json=checkout).json(), saved.json())
            create.assert_called_once()
            self.assertEqual(create.call_args.args[0]["payment_method"], "VNPAY")
        self.assertEqual(post(pc + "/change", headers=self.pc, json={"action":"add","code":"SP001"}).status_code, 409)
        state = {"status": "CHO_THANH_TOAN", "mahd": None}
        with patch("backend.pos_payments.payment_state", return_value=state):
            waiting = self.client.get(phone, headers=self.phone).json()
            self.assertIsNone(waiting["mahd"])
            self.assertEqual(waiting["payment_ref"], ref)
            state.update(status="THANH_CONG", mahd="HD023")
            self.assertEqual(self.client.get(pc, headers=self.pc).json()["mahd"], "HD023")
            self.assertEqual(self.client.get(phone, headers=self.phone).json()["mahd"], "HD023")
            self.assertEqual(self.recoveries(), [])

    def test_failed_gateway_checkout_unlocks_the_cart_but_cannot_bypass_ipn(self):
        cart = {**CART, "payment_method": "CHUYEN_KHOAN", "cash": ""}
        pc = self.start(cart)
        payload = {"version": 0, "invoice": {"payment_method":"CHUYEN_KHOAN", "items":SALE["items"]}}
        with patch("backend.pos_payments.mode", return_value="live"), patch.object(
            self.service, "create_invoice", return_value={"reference": "POS" + "A" * 20}
        ):
            self.assertFalse(self.client.post(pc + "/save", headers=self.pc, json=payload).json()["created"])
        with patch("backend.pos_payments.payment_state", return_value={"status":"THAT_BAI", "mahd":None}):
            snapshot = self.client.get(pc, headers=self.pc).json()
        self.assertIsNone(snapshot["payment_ref"])
        self.assertEqual(snapshot["items"], cart["items"])
        payload["version"] = snapshot["version"]
        with patch("backend.pos_payments.mode", return_value="disabled"):
            self.assertEqual(self.client.post(pc + "/save", headers=self.pc, json=payload).status_code, 409)
            payload["invoice"]["transfer_confirmed"] = True
            payload["version"] = self.client.get(pc, headers=self.pc).json()["version"]
            self.assertEqual(self.client.post(pc + "/save", headers=self.pc, json=payload).status_code, 409)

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
