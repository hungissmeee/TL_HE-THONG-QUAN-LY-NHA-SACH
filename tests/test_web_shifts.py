"""Contract tests for employee shift scheduling and manager endpoints."""

import unittest
from datetime import date, datetime, time
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from backend.app import create_app
from backend.routes import shifts


def make_context(username="NV001", role="Thu ngân", permissions=None):
    return SimpleNamespace(
        db=SimpleNamespace(username=username),
        principal={
            "user": {"username": username, "role": role},
            "permissions": permissions if permissions is not None else ["home", "shifts"],
        },
    )


class FakeShiftService:
    def __init__(self):
        self.my_args = None
        self.registered = None
        self.closing = None
        self.created = None
        self.deleted = None
        self.history_args = None

    def get_server_time(self):
        return datetime(2026, 12, 1, 9, 30)

    def list_employee_shifts(self, username, is_accountant=False):
        self.my_args = (username, is_accountant)
        return [(
            10, 1, date(2026, 12, 1), time(7, 0), time(12, 0),
            3, 1, None, 0,
        )]

    def register_current_shift(self, shift_id, username):
        self.registered = (shift_id, username)
        return True

    def record_closing_cash(self, shift_id, username, amount):
        self.closing = (shift_id, username, amount)
        return True

    def get_manager_summary(self):
        return {
            "server_time": datetime(2026, 12, 1, 9, 30),
            "active_shifts": 1,
            "active_employees": 3,
            "today_shifts": 3,
        }

    def list_current_shifts(self):
        return [(
            10, date(2026, 12, 1), 1, time(7, 0), time(12, 0), 3, None, 1,
        )]

    def list_shift_history(self, period="all", start_date=None, end_date=None, keyword=""):
        self.history_args = (period, start_date, end_date, keyword)
        return [(
            10, date(2026, 12, 1), 1, time(7, 0), time(12, 0),
            3, Decimal("500000"), None, "Đang diễn ra",
        )]

    def create_shift(self, data, is_manager=False):
        self.created = (data, is_manager)
        return {"maca": 10, "soca": 6}

    def get_shift_detail(self, shift_id):
        if shift_id != 10:
            return None
        return {
            "maca": 10, "soca": 1, "ngaylam": date(2026, 12, 1),
            "tgmo": time(7, 0), "tgdong": time(12, 0),
            "so_nhan_vien": 3, "tien_dau_ca": Decimal("500000"),
            "tien_cuoi_ca": None, "trang_thai": "Đang diễn ra",
            "is_registered": True,
        }

    def get_shift_roster(self, shift_id):
        return [("NV001", "Nhân viên A", "Thu ngân", "0900000000")]

    def delete_shift(self, shift_id, is_manager=False):
        self.deleted = (shift_id, is_manager)
        return True


class ShiftRouteTests(unittest.TestCase):
    def test_shift_routes_are_registered(self):
        paths = create_app().openapi()["paths"]
        self.assertIn("/api/v1/shifts/my", paths)
        self.assertIn("/api/v1/shifts/{shift_id}/register", paths)
        self.assertIn("/api/v1/shifts/{shift_id}/closing-cash", paths)
        self.assertIn("/api/v1/shifts/manager/summary", paths)
        self.assertIn("/api/v1/shifts/manager/history", paths)
        self.assertIn("/api/v1/shifts/manager/{shift_id}/roster", paths)

    def test_cashier_sees_only_current_shifts_and_can_register(self):
        service = FakeShiftService()
        with patch.object(shifts, "_service", return_value=service):
            result = shifts.list_my_shifts(make_context())
        self.assertFalse(result["accountant_view"])
        self.assertTrue(result["permissions"]["can_register"])
        self.assertFalse(result["permissions"]["can_record_closing_cash"])
        self.assertEqual(service.my_args, ("NV001", False))
        self.assertEqual(result["items"][0]["maca"], 10)

        with patch.object(shifts, "_service", return_value=service):
            registered = shifts.register_shift(10, make_context())
        self.assertEqual(registered, {"registered": True, "maca": 10})
        self.assertEqual(service.registered, (10, "NV001"))

    def test_accountant_can_see_ended_unclosed_shifts_and_record_closing_cash(self):
        service = FakeShiftService()
        accountant = make_context("NV002", "Kế toán")
        with patch.object(shifts, "_service", return_value=service):
            result = shifts.list_my_shifts(accountant)
        self.assertTrue(result["accountant_view"])
        self.assertTrue(result["permissions"]["can_record_closing_cash"])
        self.assertEqual(service.my_args, ("NV002", True))

        payload = shifts.ClosingCashWrite(closing_cash=Decimal("123456.50"))
        with patch.object(shifts, "_service", return_value=service):
            recorded = shifts.record_closing_cash(10, payload, accountant)
        self.assertEqual(recorded["closing_cash"], Decimal("123456.50"))
        self.assertEqual(service.closing, (10, "NV002", Decimal("123456.50")))

    def test_manager_can_register_only_as_the_signed_in_employee(self):
        service = FakeShiftService()
        manager = make_context("NV003", "Quản lý")
        with patch.object(shifts, "_service", return_value=service):
            result = shifts.manager_summary(manager)
            self.assertTrue(shifts.list_my_shifts(manager)["permissions"]["can_register"])
            self.assertTrue(shifts.register_shift(10, manager)["registered"])
        self.assertEqual(service.registered, (10, "NV003"))
        self.assertEqual(result["active_shifts"], 1)

    def test_admin_unknown_role_and_missing_permission_cannot_register(self):
        admin = make_context("admin", "Quản trị hệ thống")
        for context in (admin, make_context("NV004", "Khác"), make_context("NV003", "Quản lý", ["home"])):
            with self.subTest(user=context.principal["user"]["username"]):
                with self.assertRaises(HTTPException) as raised:
                    shifts.list_my_shifts(context)
                self.assertEqual(raised.exception.status_code, 403)
                with self.assertRaises(HTTPException) as raised:
                    shifts.register_shift(10, context)
                self.assertEqual(raised.exception.status_code, 403)

    def test_sql_conflicts_do_not_expose_driver_errors(self):
        manager = make_context("NV003", "Quản lý")
        payload = shifts.ShiftCreate(start_time=time(8), end_time=time(12),
                                     work_date=date(2026, 12, 2), opening_cash=Decimal("0"))
        with patch.object(shifts, "_service") as service:
            service.return_value.create_shift.side_effect = RuntimeError("ODBC (52205)")
            with self.assertRaises(HTTPException) as raised:
                shifts.create_shift(payload, manager)
            self.assertEqual(raised.exception.status_code, 409)
            self.assertIn("trùng", raised.exception.detail)
            for code in (52004, 52005, 52006, 52007):
                service.return_value.register_current_shift.side_effect = RuntimeError(f"ODBC ({code})")
                with self.assertRaises(HTTPException) as raised:
                    shifts.register_shift(10, manager)
                self.assertEqual(raised.exception.status_code, 409)
                self.assertNotIn("ODBC", raised.exception.detail)

    def test_only_accountant_or_admin_can_record_closing_cash(self):
        service = FakeShiftService()
        payload = shifts.ClosingCashWrite(closing_cash=Decimal("10"))
        with patch.object(shifts, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                shifts.record_closing_cash(10, payload, make_context("NV003", "Quản lý"))
        self.assertEqual(raised.exception.status_code, 403)
        self.assertIsNone(service.closing)

        admin = make_context("admin", "Quản trị hệ thống")
        with patch.object(shifts, "_service", return_value=service):
            result = shifts.record_closing_cash(10, payload, admin)
        self.assertTrue(result["recorded"])
        self.assertEqual(service.closing[1], "admin")

    def test_manager_current_history_detail_and_roster(self):
        service = FakeShiftService()
        manager = make_context("NV003", "Quản lý")
        with patch.object(shifts, "_service", return_value=service):
            current = shifts.manager_current_shifts(manager)
            history = shifts.manager_shift_history(
                "custom", date(2026, 12, 1), date(2026, 12, 1), "NV001", manager
            )
            detail = shifts.get_shift_detail(10, manager)
            roster = shifts.get_shift_roster(10, manager)
        self.assertEqual(current["items"][0]["soca"], 1)
        self.assertIs(current["items"][0]["is_registered"], True)
        self.assertIs(detail["item"]["is_registered"], True)
        self.assertEqual(history["items"][0]["trang_thai"], "Đang diễn ra")
        self.assertEqual(service.history_args, ("custom", "2026-12-01", "2026-12-01", "NV001"))
        self.assertEqual(detail["item"]["maca"], 10)
        self.assertEqual(roster["items"][0]["manv"], "NV001")

    def test_manager_receives_server_assigned_shift_number(self):
        service = FakeShiftService()
        manager = make_context("NV003", "Quản lý")
        payload = shifts.ShiftCreate(
            start_time=time(12), end_time=time(17),
            work_date=date(2026, 12, 2),
            opening_cash=Decimal("500000.00"),
        )
        with patch.object(shifts, "_service", return_value=service):
            result = shifts.create_shift(payload, manager)
        self.assertEqual(result, {"created": True, "maca": 10, "soca": 6})
        self.assertTrue(service.created[1])
        self.assertNotIn("soca", service.created[0])
        self.assertEqual(service.created[0]["ngaylam"], "2026-12-02")
        self.assertEqual(service.created[0]["tmdauca"], Decimal("500000.00"))

        with self.assertRaises(ValidationError):
            shifts.ShiftCreate(
                shift_number=4, start_time=time(12), end_time=time(17),
                work_date=date(2026, 12, 2),
                opening_cash=Decimal("0"),
            )

    def test_manager_can_create_shift_with_custom_and_overnight_times(self):
        service = FakeShiftService()
        manager = make_context("NV003", "Quản lý")
        payload = shifts.ShiftCreate(
            work_date=date(2026, 12, 2),
            opening_cash=Decimal("0"),
            start_time=time(21, 30),
            end_time=time(5, 30),
        )
        with patch.object(shifts, "_service", return_value=service):
            result = shifts.create_shift(payload, manager)
        self.assertEqual(result, {"created": True, "maca": 10, "soca": 6})
        self.assertEqual(service.created[0]["tgmo"], "21:30:00")
        self.assertEqual(service.created[0]["tgdong"], "05:30:00")

    def test_only_manager_can_delete_and_service_rechecks_sql_conditions(self):
        service = FakeShiftService()
        manager = make_context("NV003", "Quản lý")
        with patch.object(shifts, "_service", return_value=service):
            result = shifts.delete_shift(10, manager)
        self.assertEqual(result, {"deleted": True, "maca": 10})
        self.assertEqual(service.deleted, (10, True))

        with patch.object(shifts, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                shifts.delete_shift(10, make_context("NV001", "Thu ngân"))
        self.assertEqual(raised.exception.status_code, 403)

    def test_user_without_shift_page_access_is_rejected(self):
        context = make_context("NV001", "Thu ngân", ["home"])
        with self.assertRaises(HTTPException) as raised:
            shifts.list_my_shifts(context)
        self.assertEqual(raised.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
