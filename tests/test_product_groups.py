"""Permissions and validation of manual product groups."""
import json
import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from backend.app import create_app, get_authenticated_context
from backend.permissions import permissions_for

GROUPS = "/api/v1/products/groups"


class ProductGroupTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.enterContext(TestClient(self.app))
        self.staff = Mock(principal={"permissions": ["products", "product_groups"]})
        self.db = self.staff.db.get_connection.return_value
        self.cursor = self.db.cursor.return_value

    def authenticate(self, can_edit):
        self.app.dependency_overrides[get_authenticated_context] = lambda: self.staff
        self.cursor.fetchone.return_value = (True, can_edit, True, True)

    def test_group_page_is_limited_to_product_editors(self):
        for role in ("Quản lý", "Nhân viên kho"):
            self.assertIn("product_groups", permissions_for("NV01", role))
        self.assertIn("product_groups", permissions_for("admin", "Quản trị hệ thống"))
        for role in ("Thu ngân", "Kế toán"):
            self.assertNotIn("product_groups", permissions_for("NV01", role))

    def test_edit_permission_required_for_every_endpoint(self):
        operations = [
            ("GET", "/catalog"), ("POST", ""), ("PUT", "/1"), ("DELETE", "/1?revision=1"),
        ]
        for method, path in operations:
            self.assertEqual(self.client.request(method, GROUPS + path).status_code, 401)
        self.authenticate(False)
        for method, path in operations:
            self.assertEqual(self.client.request(method, GROUPS + path).status_code, 403)
        self.authenticate(True)
        self.staff.principal["permissions"] = ["products"]
        for method, path in operations:
            self.assertEqual(self.client.request(method, GROUPS + path).status_code, 403)
        self.db.commit.assert_not_called()

    def test_invalid_groups_and_unversioned_deletions_are_rejected(self):
        self.authenticate(True)
        for name, codes in [("  ", ["A"]), ("Bút", []), ("Bút", ["A", " a "]),
                            ("Bút", [" "]), ("Bút", ["1" * 21]), ("📚" * 76, ["A"])]:
            response = self.client.post(GROUPS, json={"name": name, "products": codes})
            self.assertEqual(response.status_code, 422)
        for path in ["/1", "/1?revision=0", "/2147483648?revision=1"]:
            self.assertEqual(self.client.delete(GROUPS + path).status_code, 422)
        self.db.commit.assert_not_called()

    def test_representative_must_be_a_member(self):
        self.authenticate(True)
        for path, method in [("", "POST"), ("/1", "PUT")]:
            response = self.client.request(method, GROUPS + path, json={
                "name": "Bút", "products": ["A", "B"], "representative_code": "C", "revision": 1,
            })
            self.assertEqual(response.status_code, 422)
        self.db.commit.assert_not_called()

    def test_representative_and_order_round_trip_separately(self):
        self.authenticate(True)

        def execute(sql, *params):
            self.cursor.rowcount = 2 if "INSERT dbo.THANH_VIEN_NHOM" in sql else 1

        self.cursor.execute.side_effect = execute
        payload = {"name": "Bút", "products": ["A", "B"], "representative_code": "B", "revision": 1}
        response = self.client.put(GROUPS + "/7", json=payload)
        self.assertEqual(response.status_code, 200)
        _, group_id, representative, products = self.cursor.execute.call_args.args
        self.assertEqual((group_id, representative, json.loads(products)), (7, "B", ["A", "B"]))
        self.cursor.fetchall.side_effect = [
            [(7, "Bút", 2, None)],
            [("A", "Đỏ", 7, True, 1000, False, False), ("B", "Xanh", 7, True, 1000, False, True)],
        ]
        items = self.client.get(GROUPS + "/catalog").json()["products"]
        self.assertEqual([(p["code"], p["representative"]) for p in items], [("A", False), ("B", True)])

    def test_revision_conflict_aborts_before_replacing_members(self):
        self.authenticate(True)
        self.cursor.rowcount = 0
        response = self.client.put(GROUPS + "/1", json={"name": "Bút", "products": ["A"], "revision": 1})
        self.assertEqual(response.status_code, 409)
        self.assertFalse(any("DELETE FROM" in call.args[0] for call in self.cursor.execute.call_args_list))
        self.db.rollback.assert_called_once()
