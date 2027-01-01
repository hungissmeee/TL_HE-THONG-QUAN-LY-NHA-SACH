"""Giao dịch kho và gắn hội viên với hóa đơn tại quầy."""
import unittest
import uuid
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from backend.app import AuthenticatedContext, create_app, get_authenticated_context
from backend.permissions import permissions_for


class CounterAndStockTests(unittest.TestCase):
    def setUp(self):
        app = create_app()
        self.app = app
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

    def test_reason_required_only_for_other_and_cancellation(self):
        url = "/api/v1/stock-issues"
        self.c.fetchone.return_value = ("PX01",)
        for kind in ("HUY", "TRA_NCC", "NOI_BO", "TANG", "KHAC"):
            for extra in ({}, {"reason": None}, {"reason": "   "}, {"reason": "  Hỏng "}):
                data = dict(kind=kind, items=self.issue["items"], **extra)
                if kind == "TRA_NCC":
                    data["supplier_code"] = "N1"
                invalid = kind == "KHAC" and not (extra.get("reason") or "").strip()
                created = self.client.post(url, json=dict(data, request_id=self.issue["request_id"]))
                self.assertEqual(created.status_code, 422 if invalid else 201)
                if not invalid:
                    self.assertEqual(self.c.execute.call_args.args[3], (extra.get("reason") or "").strip() or None)
                changed = self.client.put(url+"/PX01", json=dict(data, version=1))
                self.assertEqual(changed.status_code, 422 if invalid else 200)
        for body in ({}, {"reason": " "}, {"reason": None}):
            self.assertEqual(self.client.post(url+"/PX01/cancel", json=body).status_code, 422)

    def test_update_permissions_validation_and_conflict(self):
        url = "/api/v1/stock-issues/PX01"
        header = {"kind": "TANG", "version": 1}
        self.as_role("Kế toán")
        self.assertEqual(self.client.put(url, json=header).status_code, 403)
        self.as_role("Nhân viên kho")
        for extra in ({"version": 0}, {"items": []}, {"items": self.issue["items"]*2}, {"kind": "TRA_NCC"}):
            self.assertEqual(self.client.put(url, json={**header, **extra}).status_code, 422)
        self.c.execute.assert_not_called()
        self.c.fetchone.return_value = ("PX01",)
        self.assertEqual(self.client.put(url, json=header).status_code, 200)
        self.assertIn("sp_SuaPhieuXuat", self.c.execute.call_args.args[0])
        self.assertIsNone(self.c.execute.call_args.args[-1])
        for code in ("51810", "51840", "51841"):
            self.c.execute.side_effect = RuntimeError(code)
            self.assertEqual(self.client.put(url, json=header).status_code, 409)

    def test_shared_issue_recovery_and_single_save(self):
        url = "/api/v1/issue-drafts"
        catalog = {"products": [{"masp": "SP01", "tensp": "Sách", "stock": 2}], "suppliers": []}
        self.enterContext(patch("backend.routes.stock_issues.lookups", return_value=catalog))
        self.as_role("Kế toán")
        self.assertEqual(self.client.post(url).status_code, 403)
        self.as_role("Nhân viên kho")
        result = self.client.post(url).json()
        handle = result["handle"]
        desk = url + "/" + handle
        draft = self.app.state.issue_drafts.handles[handle]
        draft.listeners[handle] = 1
        self.enterContext(patch.object(self.app.state.session_store, "is_active", return_value=True))
        self.staff.session_id = "phone"
        self.assertEqual(self.client.get(desk).status_code, 404)
        joined = self.client.post(url+"/join", json={}).json()
        self.assertTrue(joined["draft"]["paired"])
        phone = url + "/" + joined["handle"]
        add = {"action": "add", "code": "SP01"}
        self.assertEqual(self.client.post(phone+"/change", json=add).status_code, 200)
        self.assertFalse(self.client.post(phone+"/leave").json()["parked"])
        self.staff.session_id = "id"
        self.client.post(desk+"/change", json=add)
        self.assertEqual(self.client.post(desk+"/change", json=add).status_code, 422)
        stale = {"action": "quantity", "code": "SP01", "expected": 1, "quantity": 0}
        self.assertEqual(self.client.post(desk+"/change", json=stale).status_code, 409)
        self.assertTrue(self.client.post(desk+"/leave").json()["parked"])
        [row] = self.client.get(url).json()["items"]
        self.assertEqual((row["quantity"], row["product"]), (2, "Sách"))
        resumed = self.client.post(url+"/"+row["id"]+"/resume").json()
        path = url + "/" + resumed["handle"]
        self.assertEqual(resumed["draft"]["contents"]["request_id"], result["draft"]["contents"]["request_id"])
        header = resumed["draft"]["contents"]["header"]
        change = {"action": "header", "expected": header, "value": dict(header, kind="KHAC")}
        self.client.post(path+"/change", json=change)
        self.assertEqual(self.client.post(path+"/save", json={"version": 0}).status_code, 409)
        self.assertEqual(self.client.post(path+"/save", json={"version": 1}).status_code, 422)
        self.assertEqual(self.client.post(path+"/change", json=change).status_code, 409)
        change.update(expected=change["value"], value=header)
        version = self.client.post(path+"/change", json=change).json()["version"]
        self.c.execute.assert_not_called()
        self.c.fetchone.return_value = ("PX01",)
        for _ in range(2):
            self.assertEqual(self.client.post(path+"/save", json={"version": version}).json(), {"code": "PX01"})
        self.c.execute.assert_called_once()
        self.assertIsNone(self.c.execute.call_args.args[3])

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

    def test_stock_write_notifies_reports_only_after_success(self):
        url = "/api/v1/stock-issues"
        self.c.fetchone.return_value = ("PX01",)
        with patch.object(self.app.state.report_events, "publish") as publish:
            publish.side_effect = lambda: self.db.get_connection.return_value.commit.assert_called_once()
            self.c.execute.side_effect = RuntimeError("51807")
            self.assertEqual(self.client.post(url, json=self.issue).status_code, 409)
            publish.assert_not_called()
            self.c.execute.side_effect = None
            self.assertEqual(self.client.post(url, json=self.issue).status_code, 201)
            publish.assert_called_once_with()

    def test_reject_bad_lines_and_rollback(self):
        url = "/api/v1/stock-issues"
        for fields in ({"kind":"TRA_NCC"},{"supplier_code":"N1"},{"items":self.issue["items"]*2},
                       {"kind":"KHAC","reason":" "},{"items":[{"product_code":"SP01","quantity":0}]}):
            self.assertEqual(self.client.post(url,json={**self.issue,**fields}).status_code,422)
        self.c.execute.assert_not_called()
        self.c.execute.side_effect = RuntimeError("51807")
        self.assertEqual(self.client.post(url,json=self.issue).status_code,409)
        self.db.get_connection.return_value.rollback.assert_called_once()
        self.db.get_connection.return_value.commit.assert_not_called()

    def test_phone_suggestions_restrict_prefix_permission_and_include_names(self):
        url = "/api/v1/invoices/member/suggestions"
        self.as_role("Kế toán")
        self.assertEqual(self.client.post(url, json={"prefix": "09123"}).status_code, 403)
        self.as_role("Thu ngân")
        for value in ("0912", "0912%", "0912_", "an@example.test", "1"*15):
            self.assertEqual(self.client.post(url, json={"prefix": value}).status_code, 422)
        self.c.execute.assert_not_called()
        self.c.fetchall.return_value = [("0912300000","An"), ("0912312345","Bình")]
        response = self.client.post(url, json={"prefix": "09123"})
        self.assertEqual(response.json(), {"phones": ["0912300000", "0912312345"], "members": [
            {"phone":"0912300000","name":"An"}, {"phone":"0912312345","name":"Bình"}]})
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.c.execute.assert_called_once_with("EXEC dbo.sp_GoiYSoDienThoaiTaiQuay ?", "09123")
        self.c.close.assert_called_once()
        self.c.execute.side_effect = RuntimeError("database error")
        self.assertEqual(self.client.post(url, json={"prefix": "09123"}).status_code, 503)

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
