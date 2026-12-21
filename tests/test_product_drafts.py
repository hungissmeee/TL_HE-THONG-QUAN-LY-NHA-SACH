"""Product drafts are private to the staff account and never write to the catalog until saved."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.session_store import SessionStore
from backend.settings import Settings
from tests.test_web_business_api import FakeProductService

URL = "/api/v1/product-drafts"
KEY = "1234abcd" * 4
IMAGE = {"key": KEY, "name": "bia.png", "alt": "Ảnh bìa"}
PNG = b"\x89PNG\r\n\x1a\nimage"
CONTENTS = {
    "fields": {"tensp": "Bút mực", "dvt": "", "giaban": "", "show_online": "on"},
    "description": "**Bút máy**\n- *Bản mới*", "type": "other", "brand": "TH1", "publisher": "",
    "authors": [], "genres": [], "bookCategories": [], "files": [], "pendingAssets": [], "assetPathInput": "",
    "removedImageIds": [], "primaryImageId": None, "primaryPendingKey": None, "primaryAssetKey": None,
}
PRODUCT = {"tensp": "Bút mực", "product_type": "other", "math": "TH1", "dvt": "Cây",
           "giaban": 29000, "description": CONTENTS["description"], "show_online": True}


class ProductDraftTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings.from_env()
        self.store = SessionStore(self.settings)
        self.app = create_app(self.settings, self.store)
        self.client = self.enterContext(TestClient(self.app))
        self.service = FakeProductService()
        self.enterContext(patch("backend.routes.products._service", return_value=self.service))
        self.enterContext(patch("backend.app.connect_as_sql_login"))
        self.enterContext(patch("backend.app.read_sql_principal", side_effect=lambda db, name: self.principal(name)))
        self.pc, self.phone, self.other = self.headers("NV01"), self.headers("NV01"), self.headers("NV02")

    def principal(self, name):
        return {"user": {"username": name, "role": "Nhân viên kho"}, "permissions": ["products"]}

    def headers(self, name):
        sid, csrf, _ = self.store.create(name, "test", self.principal(name))
        return {"cookie": f"{self.settings.session_cookie_name}={sid}; {self.settings.csrf_cookie_name}={csrf}",
                "X-CSRF-Token": csrf}

    def post(self, path="", body=None, headers=None, status=200):
        result = self.client.post(URL+path, headers=headers or self.pc, json=body)
        self.assertEqual(result.status_code, status, result.text)
        return result.json()

    def rows(self, headers=None):
        return self.client.get(URL, headers=headers or self.phone).json()["items"]

    def test_single_use_cross_device_resume_and_save_only_once(self):
        self.post(body={}, headers={"cookie": self.pc["cookie"]}, status=403)
        path = "/" + self.post(body={})["handle"]
        change = {"version": 2, "contents": CONTENTS}
        self.post(path+"/change", change, self.phone, 404)
        self.post(path+"/change", change)
        self.post(path+"/leave", {"version": 1, "contents": None})
        self.assertIsNone(self.service.saved)
        self.assertEqual(self.rows(self.other), [])
        [row] = self.rows()
        self.assertIn("Bút mực", row["product"])
        resume = "/" + row["id"] + "/resume"
        self.post(resume, headers=self.other, status=404)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: self.client.post(URL+resume, headers=self.phone), range(2)))
        self.assertEqual(sorted(r.status_code for r in results), [200, 404])
        restored = next(r.json() for r in results if r.status_code == 200)
        self.assertEqual(restored["contents"], CONTENTS)
        self.assertIsNone(restored["item"])
        self.assertEqual(self.rows(), [])
        link = "/" + restored["handle"]
        self.post(link+"/save", PRODUCT, self.pc, 404)
        self.post(link+"/save", {}, self.phone, 422)
        with patch.object(self.service, "save_product", wraps=self.service.save_product) as save:
            for _ in range(2):
                self.assertEqual(self.post(link+"/save", PRODUCT, self.phone)["product_code"], "SP002")
            save.assert_called_once()
        self.assertEqual(self.service.saved[0]["description"], CONTENTS["description"])
        self.post(link+"/leave", change, self.phone, 409)
        self.assertEqual(self.rows(), [])

    def test_edit_is_bound_to_code_and_checks_current_rights(self):
        path = "/" + self.post(body={"product_code": "SP001"})["handle"]
        self.post(path+"/leave", {"version": 1, "contents": CONTENTS})
        [row] = self.rows()
        self.assertIn("SP001", row["product"])
        resume = "/"+row["id"]+"/resume"
        self.service.permissions["can_edit"] = False
        self.assertEqual(self.rows(), [])
        self.post(resume, status=403)
        self.post(body={"product_code": "SP001"}, status=403)
        self.service.permissions["can_edit"] = True
        restored = self.post(resume)
        self.assertEqual(restored["item"]["masp"], "SP001")
        save = "/"+restored["handle"]+"/save"
        self.post(save, {**PRODUCT, "product_code": "SP003"}, status=422)
        self.post(save, PRODUCT)
        self.assertEqual(self.service.saved[1], "SP001")

    def test_private_image_lifetime_and_discard(self):
        path = "/" + self.post(body={})["handle"]
        contents = {**CONTENTS, "files": [IMAGE], "primaryPendingKey": KEY}
        self.post(path+"/change", {"version": 1, "contents": contents})
        file_path = URL+path+"/files/"+KEY
        for data, status in [(b"not an image", 422), (PNG, 200)]:
            result = self.client.post(file_path, files={"file": ("bia.png", data)}, headers=self.pc)
            self.assertEqual(result.status_code, status, result.text)
        self.assertEqual(self.client.get(file_path, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(file_path, headers=self.phone).status_code, 404)
        self.post(path+"/leave")
        self.assertEqual(self.client.get(file_path, headers=self.pc).status_code, 404)
        [row] = self.rows()
        restored = self.post("/"+row["id"]+"/resume", headers=self.phone)
        handle = restored["handle"]
        self.assertEqual(restored["uploaded"], [KEY])
        image = self.client.get(URL+"/"+handle+"/files/"+KEY, headers=self.phone)
        self.assertEqual(image.content, PNG)
        self.assertIn("no-store", image.headers["cache-control"])
        stream = self.app.state.product_drafts.active[handle].images[KEY]
        self.post("/"+handle+"/leave", headers=self.phone)
        [row] = self.rows()
        self.post("/"+row["id"]+"/discard", headers=self.other, status=404)
        self.post("/"+row["id"]+"/discard")
        self.assertTrue(stream.closed)
        self.assertEqual(self.rows(), [])
        self.assertIsNone(self.service.saved)

    def test_empty_and_idle_and_expiry(self):
        path = "/" + self.post(body={})["handle"]
        self.assertFalse(self.post(path+"/leave", {"version": 1, "contents": None})["parked"])
        handle = self.post(body={})["handle"]
        data = {"version": 1, "contents": {**CONTENTS, "description": "Đ"*50502}}
        self.post("/"+handle+"/change", data)
        drafts = self.app.state.product_drafts
        self.client.portal.call(drafts.park, drafts.active[handle])
        [row] = self.rows()
        restored = self.post("/"+row["id"]+"/resume")
        self.assertEqual(restored["contents"], data["contents"])
        with patch("backend.form_drafts.RECOVERY_SECONDS", 0):
            self.post("/"+restored["handle"]+"/leave")
        self.assertEqual(self.rows(), [])
