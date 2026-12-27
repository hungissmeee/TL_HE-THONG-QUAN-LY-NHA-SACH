"""Danh sách khách và hóa đơn chỉ được hiển thị trong phiên quản lý."""
from pathlib import Path
import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient

from backend.app import AuthenticatedContext, create_app, get_authenticated_context
from backend.permissions import permissions_for
from scripts.export_counter_upgrade import customers_sql

URL = "/api/v1/customers"
PROFILE = ("KH01", "An", "0912345678", "an@example.test", "HOAT_DONG", False,
           2, 5, 1000000, None, 15, 3000000, 2026)


class CustomerAdminTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.enterContext(TestClient(self.app))
        self.db = Mock()
        self.cursor = self.db.get_connection.return_value.cursor.return_value
        self.staff = AuthenticatedContext("id", {}, self.db, {})

    def login(self, role, username="NV1"):
        self.staff.principal = {"user": {"username": username, "role": role},
                                "permissions": permissions_for(username, role)}
        self.app.dependency_overrides[get_authenticated_context] = lambda: self.staff

    def test_page_api_and_role_boundary(self):
        for status, role in [(401, None),(403,"Thu ngân"),(403,"Kế toán"),(403,"Nhân viên kho")]:
            if role:
                self.login(role)
                self.assertNotIn("customers",self.staff.principal["permissions"])
            self.assertEqual(self.client.post(URL+"/search", json={}).status_code, status)
            self.assertEqual(self.client.get(URL+"/KH01/purchases").status_code, status)
        self.staff.principal["permissions"].append("customers")
        self.assertEqual(self.client.post(URL+"/search",json={}).status_code,403)
        self.db.get_connection.assert_not_called()

    def test_search_and_filters(self):
        self.login("Quản lý")
        self.cursor.fetchall.return_value = [PROFILE+(27,)]
        result = self.client.post(URL+"/search",json={"keyword":"  An ","tier":2,"sort":"orders","offset":20})
        self.assertEqual(result.status_code,200,result.text)
        self.assertIn("no-store",result.headers["cache-control"])
        self.assertEqual(self.cursor.execute.call_args.args[1:],("An",2,"orders",20,20))
        self.assertEqual(result.json()["total"],27)
        self.assertEqual(result.json()["items"][0]["spend"],1000000)
        self.assertEqual(result.json()["items"][0]["year"],2026)
        for invalid in ({"tier":5},{"limit":51},{"sort":"bad"},{"offset":-1}):
            self.assertEqual(self.client.post(URL+"/search",json=invalid).status_code,422)

    def test_history_details_and_missing_customer(self):
        self.login("Quản trị hệ thống","admin")
        self.cursor.fetchone.return_value=PROFILE
        self.cursor.fetchall.return_value=[
            ("pos","HD01","2026-02-01","HOAN_MOT_PHAN","TIEN_MAT",300000,0,0,100000,
             None,200000,1,'[{"code":"SP01","name":"Bút","quantity":3,"price":100000}]')]
        path=URL+"/KH01/purchases"
        result=self.client.get(path+"?channel=pos&credited=true")
        self.assertEqual(result.status_code,200,result.text)
        self.assertIn("no-store",result.headers["cache-control"])
        self.assertEqual(self.cursor.execute.call_args.args[1:],("KH01","pos",True,0,10))
        self.assertEqual(result.json()["items"][0]["lines"][0]["name"],"Bút")
        self.assertEqual(result.json()["items"][0]["annual_credit"],200000)
        self.cursor.fetchone.return_value=None
        self.assertEqual(self.client.get(path).status_code,404)
        self.assertEqual(self.client.get(path+"?channel=other").status_code,422)
        self.assertEqual(self.client.get(URL+"/"+"a"*21+"/purchases").status_code,422)

    def test_customer_merge_uses_the_same_objects_as_a_fresh_install(self):
        from scripts.export_customer_merge import upgrade_sql
        root = Path(__file__).resolve().parents[1]
        self.assertEqual((root / "BookHub-GopKhachHang.sql").read_text(encoding="utf-8-sig"), upgrade_sql())
        for filename in ("script.sql", "sql_objects.sql"):
            sql = (root / "database" / filename).read_text(encoding="utf-8-sig")
            self.assertNotIn("MAKH_SHOP", sql)
            self.assertNotIn("SDT_QUAY", sql)

    def test_upgrade_matches_fresh_install(self):
        path=Path(__file__).resolve().parents[1]/"BookHub-KhachHang.sql"
        self.assertEqual(path.read_text(encoding="utf-8-sig"),customers_sql())
        self.assertNotIn("CREATE TABLE",customers_sql())
        self.assertNotIn("MATKHAU_HASH",customers_sql())
