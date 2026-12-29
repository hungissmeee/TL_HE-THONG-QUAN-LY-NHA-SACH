"""Contract tests for employee and SQL Login management routes."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app import create_app, get_authenticated_context
from backend.routes import employees
from scripts.export_counter_upgrade import employee_upgrade_sql


def make_context(username="admin", role="Quản trị hệ thống", permissions=None):
    return SimpleNamespace(
        db=SimpleNamespace(username=username),
        principal={
            "user": {"username": username, "role": role},
            "permissions": permissions if permissions is not None else ["home", "employees"],
        },
    )


class FakeEmployeeService:
    def __init__(self):
        self.rows = [
            ("NV001", "Nguyễn Văn A", "Thu ngân", "0900000001"),
            ("NV002", "Trần Văn B", "Nhân viên kho", None),
        ]
        self.employee = self.rows[0]
        self.account = {
            "manv": "NV001",
            "tennv": "Nguyễn Văn A",
            "vaitro": "Thu ngân",
            "sdt": "0900000001",
            "account_exists": True,
            "account_enabled": True,
        }
        self.created = None
        self.updated_role = None
        self.status = None

    def list_employees(self, keyword=""):
        term = keyword.casefold()
        return [row for row in self.rows if not term or term in row[0].casefold() or term in row[1].casefold()]

    def preview_next_employee_code(self):
        return "NV003"

    def create_employee(self, data):
        self.created = data
        return "NV003"

    def get_employee(self, code):
        for row in self.rows:
            if row[0] == code:
                return row
        raise LookupError("Không tìm thấy nhân viên.")

    def get_employee_permissions(self, code):
        if code != self.account["manv"]:
            raise LookupError("Không tìm thấy nhân viên.")
        return self.account

    def update_employee_role(self, code, role):
        self.updated_role = (code, role)
        return True

    def set_account_enabled(self, code, enabled):
        self.status = (code, enabled)
        return True


class EmployeeRouteTests(unittest.TestCase):
    def test_employee_routes_are_registered(self):
        paths = create_app().openapi()["paths"]
        self.assertIn("/api/v1/employees", paths)
        self.assertIn("/api/v1/employees/next-code", paths)
        self.assertIn("/api/v1/employees/{employee_code}", paths)
        self.assertIn("/api/v1/employees/{employee_code}/profile", paths)
        self.assertIn("/api/v1/employees/{employee_code}/role", paths)
        self.assertIn("/api/v1/employees/{employee_code}/status", paths)

    def test_employee_upgrade_matches_fresh_install_procedure(self):
        script = Path(__file__).resolve().parents[1] / "BookHub-NhanVien.sql"
        self.assertEqual(script.read_text(encoding="utf-8-sig"), employee_upgrade_sql())

    def test_manager_can_read_profiles_without_sql_login_details(self):
        manager = make_context(username="QL001", role="Quản lý")
        with patch.object(employees, "_service", return_value=FakeEmployeeService()):
            listing = employees.list_employees("", manager)
            detail = employees.get_employee("NV002", manager)
        self.assertEqual(len(listing["items"]), 2)
        self.assertEqual(detail["item"]["tennv"], "Trần Văn B")
        self.assertIsNone(detail["account"])
        for result in (listing, detail):
            self.assertEqual(result["permissions"], {
                "can_manage_accounts": False, "can_create": False, "can_edit_profile": True,
            })

    def test_profile_requires_manager_or_admin_and_page_access(self):
        for context in (make_context("NV001", "Thu ngân"), make_context("QL001", "Quản lý", ["home"])):
            with self.subTest(context=context):
                for call in (
                    lambda: employees.list_employees("", context),
                    lambda: employees.get_employee("NV002", context),
                    lambda: employees.update_employee_profile(
                        "NV002", employees.EmployeeProfileWrite(name="Trần Hà"), context
                    ),
                ):
                    with self.assertRaises(HTTPException) as raised:
                        call()
                    self.assertEqual(raised.exception.status_code, 403)

    def test_partial_profile_update_preserves_omitted_values_and_allows_clearing_phone(self):
        app = create_app()
        app.dependency_overrides[get_authenticated_context] = lambda: make_context("QL001", "Quản lý")
        path = "/api/v1/employees/NV001/profile"
        with TestClient(app) as client, patch.object(employees.NhanVienRepository, "update_employee_profile") as update:
            update.return_value = ("NV001", "Trần An", "Thu ngân", "0900000001")
            response = client.patch(path, json={"name": "  Trần An  "})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["item"]["sdt"], "0900000001")
            update.assert_called_once_with("NV001", "Trần An", None, change_phone=False)
            for phone, expected in ((" 0912345678 ", "0912345678"), ("", None), (None, None)):
                update.return_value = ("NV001", "Trần An", "Thu ngân", expected)
                response = client.patch(path, json={"phone": phone})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["item"]["sdt"], expected)
                update.assert_called_with("NV001", None, expected, change_phone=True)
            update.side_effect = LookupError("Không tìm thấy nhân viên.")
            self.assertEqual(client.patch(path, json={"name": "Tên mới"}).status_code, 404)

    def test_profile_rejects_invalid_data_admin_target_and_account_fields(self):
        app = create_app()
        app.dependency_overrides[get_authenticated_context] = lambda: make_context("QL001", "Quản lý")
        with TestClient(app) as client, patch.object(employees.NhanVienRepository, "update_employee_profile") as update:
            for values in (
                {}, {"name": None}, {"name": "  "}, {"name": "A" * 101}, {"phone": "09a"},
                {"phone": "++"}, {"phone": "0" * 16}, {"name": "An", "role": "Quản lý"},
                {"phone": None, "enabled": False}, {"name": "An", "password": "new"},
            ):
                with self.subTest(values=values):
                    response = client.patch("/api/v1/employees/NV001/profile", json=values)
                    self.assertEqual(response.status_code, 422, response.text)
            response = client.patch("/api/v1/employees/AdMin/profile", json={"name": "An"})
            self.assertEqual(response.status_code, 403)
            update.assert_not_called()

    def test_manager_cannot_create_or_manage_sql_accounts(self):
        manager = make_context(username="NV001", role="Quản lý")
        service = FakeEmployeeService()
        payload = employees.EmployeeRoleWrite(role="Kế toán")
        with patch.object(employees, "_service", return_value=service):
            calls = [
                lambda: employees.next_employee_code(manager),
                lambda: employees.create_employee(
                    employees.EmployeeCreate(
                        name="Nhân viên mới", role="Thu ngân",
                        password="StrongPassword123!", confirm_password="StrongPassword123!",
                    ), manager
                ),
                lambda: employees.update_employee_role("NV001", payload, manager),
                lambda: employees.update_employee_account_status(
                    "NV001", employees.EmployeeStatusWrite(enabled=False), manager
                ),
            ]
            for call in calls:
                with self.subTest(call=call):
                    with self.assertRaises(HTTPException) as raised:
                        call()
                    self.assertEqual(raised.exception.status_code, 403)

    def test_admin_list_filters_and_maps_employee_rows(self):
        service = FakeEmployeeService()
        with patch.object(employees, "_service", return_value=service):
            result = employees.list_employees("nguyễn", make_context())
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0], {
            "manv": "NV001",
            "tennv": "Nguyễn Văn A",
            "vaitro": "Thu ngân",
            "sdt": "0900000001",
        })
        self.assertTrue(result["permissions"]["can_manage_accounts"])

    def test_next_code_is_admin_only(self):
        service = FakeEmployeeService()
        with patch.object(employees, "_service", return_value=service):
            self.assertEqual(employees.next_employee_code(make_context()), {"code": "NV003"})

    def test_create_employee_uses_service_and_never_returns_password(self):
        service = FakeEmployeeService()
        payload = employees.EmployeeCreate(
            name="Nguyễn Văn C",
            role="Thu ngân",
            phone="0900000003",
            password="StrongPassword123!",
            confirm_password="StrongPassword123!",
        )
        with patch.object(employees, "_service", return_value=service):
            result = employees.create_employee(payload, make_context())
        self.assertEqual(result, {"created": True, "manv": "NV003"})
        self.assertNotIn("password", result)
        self.assertEqual(service.created["name"], "Nguyễn Văn C")
        self.assertEqual(service.created["role"], "Thu ngân")

    def test_create_employee_rejects_password_confirmation_mismatch(self):
        service = FakeEmployeeService()
        payload = employees.EmployeeCreate(
            name="Nguyễn Văn C",
            role="Thu ngân",
            password="StrongPassword123!",
            confirm_password="DifferentPassword123!",
        )
        with patch.object(employees, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                employees.create_employee(payload, make_context())
        self.assertEqual(raised.exception.status_code, 422)
        self.assertIsNone(service.created)

    def test_create_employee_rejects_invalid_phone(self):
        service = FakeEmployeeService()
        payload = employees.EmployeeCreate(
            name="Nguyễn Văn C",
            role="Thu ngân",
            phone="phone-number",
            password="StrongPassword123!",
            confirm_password="StrongPassword123!",
        )
        with patch.object(employees, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                employees.create_employee(payload, make_context())
        self.assertEqual(raised.exception.status_code, 422)
        self.assertIsNone(service.created)

    def test_detail_returns_profile_and_sql_account_state(self):
        service = FakeEmployeeService()
        with patch.object(employees, "_service", return_value=service):
            result = employees.get_employee("NV001", make_context())
        self.assertEqual(result["item"]["manv"], "NV001")
        self.assertTrue(result["account"]["account_exists"])
        self.assertTrue(result["account"]["account_enabled"])
        self.assertTrue(result["permissions"]["can_manage_accounts"])

    def test_role_update_delegates_to_service(self):
        service = FakeEmployeeService()
        payload = employees.EmployeeRoleWrite(role="Kế toán")
        with patch.object(employees, "_service", return_value=service):
            result = employees.update_employee_role("NV001", payload, make_context())
        self.assertEqual(result, {"updated": True, "manv": "NV001", "vaitro": "Kế toán"})
        self.assertEqual(service.updated_role, ("NV001", "Kế toán"))

    def test_account_enable_disable_delegates_strict_boolean(self):
        service = FakeEmployeeService()
        payload = employees.EmployeeStatusWrite(enabled=False)
        with patch.object(employees, "_service", return_value=service):
            result = employees.update_employee_account_status("NV001", payload, make_context())
        self.assertEqual(result, {"updated": True, "manv": "NV001", "account_enabled": False})
        self.assertEqual(service.status, ("NV001", False))
        with self.assertRaises(ValidationError):
            employees.EmployeeStatusWrite.model_validate({"enabled": 0})

    def test_account_status_conflicts_when_not_changed(self):
        service = FakeEmployeeService()
        service.set_account_enabled = lambda code, enabled: False
        with patch.object(employees, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                employees.update_employee_account_status(
                    "NV001", employees.EmployeeStatusWrite(enabled=True), make_context()
                )
        self.assertEqual(raised.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
