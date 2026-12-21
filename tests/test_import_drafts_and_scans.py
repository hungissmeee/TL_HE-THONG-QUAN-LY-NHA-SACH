"""Purchase receipt recovery and scoped phone-to-form scanning."""
import asyncio
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.session_store import SessionStore
from backend.settings import Settings
from tests.test_web_business_api import FakeImportService, FakeProductService

DRAFTS = "/api/v1/import-drafts"
IMPORTS = "/api/v1/scan-links/imports"
PRODUCTS = "/api/v1/scan-links/products"
PURCHASE = {"supplier_code": "NCC001", "supplier_invoice": "INV-09", "import_type": "Nhập bổ sung",
            "items": [{"product_code": "SP001", "quantity": 3, "price": "14500.25", "vat": "5"}]}
CONTENTS = {**PURCHASE, "supplier_search": "Nhà cung cấp A (NCC001)", "product": "Sách A"}


class ImportAndScanTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings.from_env()
        self.store = SessionStore(self.settings)
        self.app = create_app(self.settings, self.store)
        self.client = self.enterContext(TestClient(self.app))
        self.imports = FakeImportService()
        self.products = FakeProductService()
        self.enterContext(patch("backend.routes.imports._service", return_value=self.imports))
        self.enterContext(patch("backend.routes.products._service", return_value=self.products))
        self.enterContext(patch("backend.app.connect_as_sql_login"))
        self.enterContext(patch("backend.app.read_sql_principal", side_effect=lambda db, name: self.principal(name)))
        self.pc, self.phone, self.other = self.headers("NV01"), self.headers("NV01"), self.headers("NV02")
        self.cashier = self.headers("cashier")

    def principal(self, name):
        return {"user": {"username": name, "role": "Thu ngân" if name == "cashier" else "Nhân viên kho"},
                "permissions": ["imports", "products"]}

    def headers(self, name):
        sid, csrf, _ = self.store.create(name, "test", self.principal(name))
        return {"cookie": f"{self.settings.session_cookie_name}={sid}; {self.settings.csrf_cookie_name}={csrf}",
                "X-CSRF-Token": csrf}

    def post(self, path, body=None, headers=None, status=200):
        result = self.client.post(path, headers=headers or self.pc, json=body if body is not None else {})
        self.assertEqual(result.status_code, status, result.text)
        return result.json()

    def rows(self, headers=None):
        return self.client.get(DRAFTS, headers=headers or self.phone).json()["items"]

    def test_receipt_ownership_latest_version_and_single_use_on_another_device(self):
        self.post(DRAFTS, headers=self.cashier, status=403)
        self.post(DRAFTS, headers={"cookie": self.pc["cookie"]}, status=403)
        link = DRAFTS + "/" + self.post(DRAFTS)["handle"]
        update = {"version": 2, "contents": CONTENTS}
        self.post(link+"/change", update, self.phone, 404)
        self.post(link+"/change", update)
        self.assertEqual(self.rows(), [])
        self.assertIsNone(self.imports.created)
        stale = {"version": 1, "contents": {**CONTENTS, "items": []}}
        self.assertTrue(self.post(link+"/leave", stale)["parked"])
        self.post(link+"/change", update, status=404)
        [row] = self.rows()
        self.assertEqual((row["product"], row["quantity"]), ("Sách A", 3))
        self.assertEqual(self.rows(self.other), [])
        path = DRAFTS + "/" + row["id"]
        self.post(path+"/resume", headers=self.other, status=404)
        self.post(path+"/discard", headers=self.other, status=404)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: self.client.post(path+"/resume", headers=self.phone), range(2)))
        self.assertEqual(sorted(r.status_code for r in results), [200, 404])
        resumed = next(r.json() for r in results if r.status_code == 200)
        self.assertEqual(resumed["contents"], CONTENTS)
        self.assertEqual(self.rows(), [])
        self.assertIsNone(self.imports.created)
        save = DRAFTS + "/" + resumed["handle"] + "/save"
        self.post(save, PURCHASE, self.pc, 404)
        self.post(save, {**PURCHASE, "items": []}, self.phone, 422)
        with patch.object(self.imports, "create_import", wraps=self.imports.create_import) as create:
            for _ in range(2):
                self.assertEqual(self.post(save, PURCHASE, self.phone)["mapn"], "PN002")
            create.assert_called_once()
        self.assertEqual(self.imports.created["supplier_invoice"], "INV-09")
        self.assertEqual(self.rows(), [])

    def test_receipt_empty_discard_idle_and_expiry(self):
        path = DRAFTS + "/" + self.post(DRAFTS)["handle"]
        self.assertFalse(self.post(path+"/leave", {"version": 1, "contents": {**CONTENTS, "items": []}})["parked"])
        self.assertEqual(self.rows(), [])
        with patch("backend.form_drafts.MAX_RECOVERIES", 1):
            for _ in range(2):
                handle = self.post(DRAFTS)["handle"]
                self.post(DRAFTS+"/"+handle+"/change", {"version": 1, "contents": CONTENTS})
                drafts = self.app.state.import_drafts
                self.client.portal.call(drafts.park, drafts.active[handle])
        [row] = self.rows()
        self.post(DRAFTS+"/"+row["id"]+"/discard")
        with patch("backend.form_drafts.RECOVERY_SECONDS", 0):
            path = DRAFTS + "/" + self.post(DRAFTS)["handle"]
            self.post(path+"/leave", {"version": 1, "contents": CONTENTS})
        self.assertEqual(self.rows(), [])
        self.assertIsNone(self.imports.created)

    def test_close_large_receipt_keeps_last_synced_version_without_final_payload(self):
        path = DRAFTS + "/" + self.post(DRAFTS)["handle"]
        items = [dict(PURCHASE["items"][0], product_code=f"SP{i:04d}") for i in range(500)]
        contents = {**CONTENTS, "items": items}
        self.post(path+"/change", {"version": 1, "contents": contents})
        self.assertTrue(self.client.post(path+"/leave", headers=self.pc).json()["parked"])
        [row] = self.rows()
        restored = self.post(DRAFTS+"/"+row["id"]+"/resume", headers=self.phone)
        self.assertEqual(restored["contents"], contents)

    def listen(self, handle):
        links = self.app.state.scan_links
        stream = links.events(links.links[handle], handle)
        self.client.portal.call(anext, stream)
        self.addCleanup(self.client.portal.call, stream.aclose)
        return stream

    def test_scan_separation_ack_and_rejoin(self):
        self.post(IMPORTS+"/start", {"target": "receipt"}, self.cashier, 403)
        self.post(IMPORTS+"/start", {"target": "isbn"}, status=422)
        host = self.post(IMPORTS+"/start", {"target": "receipt"})["handle"]
        self.post(IMPORTS+"/join", headers=self.phone, status=404)
        stream = self.listen(host)
        self.post(IMPORTS+"/join", status=404)
        self.post(IMPORTS+"/join", headers=self.other, status=404)
        self.post(PRODUCTS+"/join", headers=self.phone, status=404)
        self.post(IMPORTS+"/join", headers={"cookie": self.phone["cookie"]}, status=403)
        peer = self.post(IMPORTS+"/join", headers=self.phone)["handle"]
        self.assertIn('"paired": true', self.client.portal.call(anext, stream))
        self.post(IMPORTS+"/join", headers=self.phone, status=404)
        data = {"code": "001234567890", "upc": True}
        self.post(IMPORTS+"/"+host+"/scan", data, status=404)
        self.post(IMPORTS+"/"+peer+"/scan", data, self.other, 404)
        self.post(PRODUCTS+"/"+peer+"/scan", data, self.phone, 404)
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.post, IMPORTS+"/"+peer+"/scan", data, self.phone)
            event = self.client.portal.call(asyncio.wait_for, anext(stream), 3)
            payload = json.loads(event.removeprefix("data: "))
            self.assertEqual(payload["code"], data["code"])
            self.assertTrue(payload["upc"])
            self.post(IMPORTS+"/"+peer+"/scan", data, self.phone, 409)
            reply = {"id": payload["id"], "text": "SP001", "error": False}
            self.post(IMPORTS+"/"+peer+"/reply", reply, self.phone, 409)
            self.post(IMPORTS+"/"+host+"/reply", reply)
            self.assertEqual(future.result(), {"text": "SP001", "error": False})
            self.post(IMPORTS+"/"+host+"/reply", reply, status=409)
        self.post(IMPORTS+"/"+peer+"/leave", headers=self.phone)
        new_peer = self.post(IMPORTS+"/join", headers=self.phone)["handle"]
        self.assertNotEqual(new_peer, peer)
        self.post(IMPORTS+"/"+host+"/leave")
        self.post(IMPORTS+"/"+new_peer+"/scan", data, self.phone, 404)
        self.assertTrue(self.post(IMPORTS+"/"+new_peer+"/leave", headers=self.phone)["left"])
        self.assertIsNone(self.imports.created)

    def test_receipt_only_relays_matching_labels_after_a_successful_scan(self):
        host = self.post(IMPORTS+"/start", {"target": "receipt"})["handle"]
        stream = self.listen(host)
        phone = self.post(IMPORTS+"/join", headers=self.phone)["handle"]
        self.client.portal.call(anext, stream)  # paired
        aliases = ["sp01", "0012345678905", "978-0-306-40615-7", "9780306406157"]
        with ThreadPoolExecutor(1) as pool:
            for error in (False, True):
                future = pool.submit(self.post, IMPORTS+"/"+phone+"/scan", {"code": aliases[-1]}, self.phone)
                event = self.client.portal.call(asyncio.wait_for, anext(stream), 3)
                scan_id = json.loads(event.removeprefix("data: "))["id"]
                response = {"id": scan_id, "text": "SP01", "error": error}
                self.post(IMPORTS+"/"+host+"/reply", {**response, "aliases": aliases + ["extra"]}, status=422)
                self.post(IMPORTS+"/"+host+"/reply", {**response, "aliases": aliases})
                result = future.result()
                self.assertEqual(result.get("aliases"), None if error else aliases)

    def test_product_destinations_are_explicit_and_require_write_permission(self):
        for target in ("isbn", "barcode"):
            host = self.post(PRODUCTS+"/start", {"target": target})["handle"]
            self.listen(host)
        choices = self.post(PRODUCTS+"/join", headers=self.phone)["choices"]
        self.assertEqual({x["target"] for x in choices}, {"isbn","barcode"})
        picked = self.post(PRODUCTS+"/join", {"selection": choices[1]["selection"]}, self.phone)
        self.assertEqual(picked["target"], choices[1]["target"])
        self.products.permissions = {"can_edit": False, "can_add": False}
        self.post(PRODUCTS+"/"+picked["handle"]+"/scan", {"code": "9780306406157"}, self.phone, 403)
        self.post(PRODUCTS+"/start", {"target": "isbn"}, status=403)
        self.assertIsNone(self.products.saved)
