"""Only managers may override automatic product labels."""
from pathlib import Path
import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from backend.app import create_app, get_authenticated_context
from scripts.export_shop_labels_upgrade import ranking_upgrade_sql, upgrade_sql

URL = "/api/v1/products/shop-labels"
CHANGE = {"code": "A", "group_id": None, "revision": None, "trending": True, "popular": None}


class LabelTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.enterContext(TestClient(self.app))
        self.staff = Mock(principal={"user": {"role": "Quản lý", "username": "QL1"}, "permissions": ["products"]})
        self.db = self.staff.db.get_connection.return_value
        self.cursor = self.db.cursor.return_value
        self.cursor.fetchone.return_value = (True, True, True, True)

    def authenticate(self):
        self.app.dependency_overrides[get_authenticated_context] = lambda: self.staff

    def put(self, *changes):
        return self.client.put(URL, json={"changes": list(changes)})

    def test_both_routes_require_an_authenticated_manager_with_product_rights(self):
        for method in ("GET", "PUT"):
            self.assertEqual(self.client.request(method, URL).status_code, 401)
        self.authenticate()
        for role in ("Thu ngân", "Nhân viên kho", "Kế toán"):
            self.staff.principal["user"]["role"] = role
            self.assertEqual(self.client.get(URL).status_code, 403)
            self.assertEqual(self.put(CHANGE).status_code, 403)
        self.staff.principal["user"]["role"] = "Quản lý"
        self.cursor.fetchone.return_value = (True, False, True, False)
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.db.commit.assert_not_called()

    def test_overrides_require_a_unique_target_and_explicit_nullable_booleans(self):
        self.authenticate()
        for diff in ({"group_id": 3}, {"code": None}, {"code": " "}, {"code": "P"*21},
                     {"trending": 1}, {"popular": "false"}, {"revision": "x"}, {"sold": 90}):
            self.assertEqual(self.put({**CHANGE, **diff}).status_code, 422)
        self.assertEqual(self.put(CHANGE, CHANGE).status_code, 422)
        self.assertEqual(self.put().status_code, 422)
        self.db.commit.assert_not_called()

    def test_stale_or_hidden_items_rollback_the_entire_batch(self):
        self.authenticate()
        self.cursor.fetchall.side_effect = [[], [], [(2, None, 5, b"12345678")], [("A", None), (None, 5)]]
        self.assertEqual(self.put(CHANGE).status_code, 409)
        self.assertEqual(self.put(CHANGE, {**CHANGE, "code": None, "group_id": 5}).status_code, 409)
        self.assertEqual(self.db.rollback.call_count, 2)
        self.db.commit.assert_not_called()

    def test_admin_can_restore_automatic_labels_even_for_a_hidden_product(self):
        self.authenticate()
        self.staff.principal["user"] = {"username": "admin", "role": "Quản trị hệ thống"}
        self.cursor.fetchall.side_effect = [
            [("A", None, "Bút", None, None, None, None, None, None, None, True, False, b"12345678")],
            [(1, "A", None, b"12345678")], [],
        ]
        item, = self.client.get(URL).json()["items"]
        self.assertEqual((item["rank"], item["trending"], item["popular"]), (None, True, False))
        result = self.put({**CHANGE, "revision": item["revision"], "trending": None})
        self.assertEqual(result.json(), {"updated": 1})
        self.assertIn("DELETE FROM dbo.NHAN_SAN_PHAM_SHOP", self.cursor.execute.call_args.args[0])
        self.db.commit.assert_called_once()

    def test_upgrade_matches_fresh_install_and_does_not_remove_data(self):
        script = Path(__file__).resolve().parents[1] / "BookHub-NhanVaHoiVien.sql"
        self.assertEqual(script.read_text(encoding="utf-8-sig"), upgrade_sql())
        self.assertNotIn("DROP ", upgrade_sql())

    def test_ranking_upgrade_only_replaces_the_view_and_grants_rank_access(self):
        script = Path(__file__).resolve().parents[1] / "BookHub-SapXepNhan.sql"
        upgrade = ranking_upgrade_sql()
        self.assertEqual(script.read_text(encoding="utf-8-sig"), upgrade)
        self.assertIn("CREATE OR ALTER VIEW dbo.vw_NhanShop", upgrade)
        self.assertNotRegex(upgrade, r"(?i)\b(?:DROP|DELETE|UPDATE|INSERT|ALTER TABLE)\b")
