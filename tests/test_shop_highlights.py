"""Manual Shop selections are persisted by staff, not inferred from a timestamp."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from backend import shop_highlights as labels
from backend.app import create_app, get_authenticated_context

URL = "/api/v1/products/trending/selection"


class SelectionTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(labels, "DIRECTORY", folder))
        self.app = create_app()
        self.client = self.enterContext(TestClient(self.app))
        self.staff = Mock(principal={"user": {"role": "Quản lý", "username": "QL1"},
                                     "permissions": ["products", "returns"]})
        self.cursor = self.staff.db.get_connection.return_value.cursor.return_value
        self.cursor.fetchone.return_value = (True, True, True, True)

    def test_both_routes_require_an_authenticated_manager_with_product_rights(self):
        for method in ("GET", "PUT"):
            self.assertEqual(self.client.request(method, URL).status_code, 401)
        self.app.dependency_overrides[get_authenticated_context] = lambda: self.staff
        for role in ("Thu ngân", "Nhân viên kho", "Kế toán"):
            self.staff.principal["user"]["role"] = role
            self.assertEqual(self.client.get(URL).status_code, 403)
            self.assertEqual(self.client.put(URL, json={"revision": "", "codes": []}).status_code, 403)
        self.staff.principal["user"]["role"] = "Quản lý"
        self.cursor.fetchone.return_value = (True, False, True, False)
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.assertFalse((labels.DIRECTORY / "trending.json").exists())

    def test_manager_chooses_older_book_and_admin_can_remove_it(self):
        self.app.dependency_overrides[get_authenticated_context] = lambda: self.staff
        rows = [("P", "Bút", None, 2026, None, 1), ("B", "Sách", "B", 2019, None, 1)]
        self.cursor.fetchall.side_effect = [rows, [("B",)], rows]
        data = self.client.get(URL).json()
        self.assertEqual(data["codes"], [])
        self.assertEqual([x["book"] for x in data["items"]], [False, True])
        payload = {"revision": data["revision"], "codes": ["B"]}
        self.assertEqual(self.client.put(URL, json=payload).status_code, 200)
        self.assertEqual(self.client.put(URL, json=payload).status_code, 409)
        self.staff.principal["user"] = {"username": "admin", "role": "Quản trị hệ thống"}
        reopened = self.client.get(URL).json()
        self.assertEqual(reopened["codes"], ["B"])
        self.assertEqual(json.loads(labels.parameters()[0]), ["B"])
        deleted = self.client.put(URL, json={"revision": reopened["revision"], "codes": []})
        self.assertEqual(deleted.json()["codes"], [])
        self.assertEqual(json.loads(labels.parameters()[0]), [])

    def test_invalid_or_hidden_products_cannot_be_added_and_failed_save_keeps_selection(self):
        self.app.dependency_overrides[get_authenticated_context] = lambda: self.staff
        for codes in (["P", "P"], [" "], ["P" * 21]):
            self.assertEqual(self.client.put(URL, json={"revision": "", "codes": codes}).status_code, 422)
        self.cursor.fetchall.side_effect = [[], [("A",)], [("B",)]]
        self.assertEqual(self.client.put(URL, json={"revision": "", "codes": ["HIDDEN"]}).status_code, 409)
        current = self.client.put(URL, json={"revision": "", "codes": ["A"]}).json()
        with patch.object(labels.os, "replace", side_effect=OSError), self.assertLogs(labels.logger, "ERROR"):
            failed = self.client.put(URL, json={"revision": current["revision"], "codes": ["B"]})
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(labels.selection().codes, ["A"])

    def test_counter_sales_expire_even_if_staff_have_not_reopened_the_dashboard(self):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        recent, old = now - timedelta(days=2), now - timedelta(days=31)
        self.cursor.fetchall.side_effect = [[(old, "A", 99), (recent, "B", 2)], [(recent, "B", 3)],
                                            [(recent, "B", 4)]]
        labels.refresh_counter(self.staff)
        self.assertEqual(json.loads(labels.parameters()[1]), {"B": 5})
        self.staff.principal["permissions"] = ["invoices"]
        labels.refresh_counter(self.staff)
        self.assertEqual(json.loads(labels.parameters()[1]), {"B": 7})
        self.assertNotIn("CHI_TIET_DOI_TRA", self.cursor.execute.call_args.args[0])
