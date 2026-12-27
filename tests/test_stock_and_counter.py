"""Giao dịch kho và gắn hội viên với hóa đơn tại quầy."""
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient

from backend.app import AuthenticatedContext, create_app, get_authenticated_context
from backend.permissions import permissions_for
from scripts.export_counter_upgrade import upgrade_sql


class CounterAndStockTests(unittest.TestCase):
    def setUp(self):
        app = create_app()
        self.client = self.enterContext(TestClient(app))
        self.db = Mock()
        self.c = self.db.get_connection.return_value.cursor.return_value
        self.staff = AuthenticatedContext("id", {}, self.db, {})
        app.dependency_overrides[get_authenticated_context] = lambda: self.staff
        self.as_role("Quản lý")
        self.issue = {"request_id": str(uuid.uuid4()), "reason": "Hỏng", "kind": "HUY",
                      "items": [{"product_code": "SP01", "quantity": 3}]}

    def as_role(self, role):
        self.staff.principal = {"user": {"username": "NV01", "role": role},
                                "permissions": permissions_for("NV01", role)}

    def test_upgrade_matches_install(self):
        self.assertEqual((Path(__file__).resolve().parents[1] / "BookHub-XuatKhoVaHoiVien.sql")
                         .read_text(encoding="utf-8-sig"), upgrade_sql())

    def test_create_cancel_and_roles(self):
        url = "/api/v1/stock-issues"
        self.c.fetchone.return_value = ("PX01",)
        self.as_role("Thu ngân")
        self.assertEqual(self.client.post(url, json=self.issue).status_code,403)
        self.as_role("Kế toán")
        self.assertEqual(self.client.post(url, json=self.issue).status_code,403)
        self.assertEqual(self.client.get(url+"/lookups").status_code,403)
        self.as_role("Nhân viên kho")
        self.assertEqual(self.client.post(url, json=self.issue).json(), {"code":"PX01"})
        self.assertIn("sp_TaoPhieuXuat", self.c.execute.call_args.args[0])
        self.assertEqual(self.client.post(url+"/PX01/cancel",json={"reason":"Nhầm"}).status_code,403)
        self.as_role("Quản lý")
        self.assertEqual(self.client.post(url+"/PX01/cancel",json={"reason":"Nhầm"}).status_code,200)
        self.assertIn("sp_HuyPhieuXuat", self.c.execute.call_args.args[0])

    def test_reject_bad_lines_and_rollback(self):
        url = "/api/v1/stock-issues"
        for fields in ({"kind":"TRA_NCC"},{"supplier_code":"N1"},{"items":self.issue["items"]*2},
                       {"reason":" "},{"items":[{"product_code":"SP01","quantity":0}]}):
            self.assertEqual(self.client.post(url,json={**self.issue,**fields}).status_code,422)
        self.c.execute.assert_not_called()
        self.c.execute.side_effect = RuntimeError("51807")
        self.assertEqual(self.client.post(url,json=self.issue).status_code,409)
        self.db.get_connection.return_value.rollback.assert_called_once()
        self.db.get_connection.return_value.commit.assert_not_called()

    def test_exact_member_lookup_and_explicit_creation(self):
        url = "/api/v1/invoices/member"
        self.as_role("Kế toán")
        self.assertEqual(self.client.post(url,json={"contact":"an@test.vn"}).status_code,403)
        self.as_role("Thu ngân")
        for value in ("an", "12345", "%", "0912345678o"):
            self.assertEqual(self.client.post(url,json={"contact":value}).status_code,422)
        self.c.fetchone.return_value = None
        self.assertEqual(self.client.post(url,json={"contact":"An@test.vn"}).json(), {"member":None})
        self.assertEqual(self.c.execute.call_args.args[1:],("an@test.vn",None,None))
        self.c.fetchone.return_value = ("KH01","An",1,0,0)
        result = self.client.post(url,json={"contact":"+84 912 345 678","additional_contact":"An@test.vn","full_name":"An"})
        self.assertEqual(result.json()["member"]["code"],"KH01")
        self.assertEqual(self.c.execute.call_args.args[1:],("an@test.vn","0912345678","An"))
        self.assertNotIn("an@test.vn",result.text)
        self.c.execute.side_effect = RuntimeError("51813")
        self.assertEqual(self.client.post(url,json={"contact":"0912345678"}).status_code,409)

    def test_counter_enrollment_requires_email_but_not_phone(self):
        url = "/api/v1/invoices/member"
        self.as_role("Thu ngân")
        for extra in (None, " ", "invalid@domain"):
            request = {"contact": "0912345678", "full_name": "An", "additional_contact": extra}
            self.assertEqual(self.client.post(url, json=request).status_code, 422)
        self.c.execute.assert_not_called()
        self.c.fetchone.return_value = None
        self.assertEqual(self.client.post(url, json={"contact": "0912345678"}).json(), {"member": None})
        self.assertEqual(self.c.execute.call_args.args[1:], (None, "0912345678", None))
        self.c.fetchone.return_value = ("KH01", "An", 1, 0, 0)
        for extra in (None, " "):
            request = {"contact": " An@test.vn ", "full_name": "An", "additional_contact": extra}
            self.assertEqual(self.client.post(url, json=request).json()["member"]["code"], "KH01")
            self.assertEqual(self.c.execute.call_args.args[1:], ("an@test.vn", None, "An"))
