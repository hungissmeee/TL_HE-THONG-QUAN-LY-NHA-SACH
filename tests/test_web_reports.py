"""HTTP tests for the reports API using mocked SQL identity and report services."""

import unittest
from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock, patch
from zipfile import ZipFile

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.settings import Settings
from backend.session_store import SessionStore
from backend.routes.reports import REPORTS, _build_workbook, _payload
from core.bao_cao.service import BaoCaoService


class FakeDatabase:
    def __init__(self):
        self.close = Mock()


class FakeReportService:
    def daily_sales_report(self, start_date, end_date, employee_code=None, keyword=""):
        BaoCaoService.validate_dates(start_date, end_date)
        return [
            (
                "HD000001", date(2026, 12, 1), 2, Decimal("200.00"),
                Decimal("0.00"), Decimal("200.00"), Decimal("0.00"),
                Decimal("200.00"), "NV001", "Ca 1", "Hợp lệ", "Bán hàng",
            ),
            (
                "HD000002", date(2026, 12, 1), 1, Decimal("100.00"),
                Decimal("0.00"), Decimal("0.00"), Decimal("0.00"),
                Decimal("0.00"), "NV001", "Ca 1", "Đã hủy", "Bán hàng",
            ),
        ]

    def current_inventory_report(self, threshold, status, keyword):
        return [(1, "SP001", "Sách thử", "Cuốn", 3, Decimal("150.00"), Decimal("50"), Decimal("70"), "123", "Bình thường")]


class ReportsApiTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(
            session_cookie_name="bookstore_session",
            csrf_cookie_name="bookstore_csrf",
            session_idle_seconds=1800,
            session_absolute_seconds=28800,
            cookie_secure=False,
            allowed_origins=("http://localhost:5173",),
        )
        self.store = SessionStore(self.settings)
        self.app = create_app(self.settings, self.store)
        self.client = TestClient(self.app)
        self.db = FakeDatabase()
        self.manager = {
            "user": {"username": "QL001", "employee_code": "QL001", "employee_name": "Quản lý", "role": "Quản lý", "phone": None},
            "permissions": ["home", "report_center"],
        }
        self.cashier = {
            "user": {"username": "TN001", "employee_code": "TN001", "employee_name": "Thu ngân", "role": "Thu ngân", "phone": None},
            "permissions": ["home", "invoices", "products", "shifts"],
        }

    def _authenticate(self, principal):
        session_id, _, _ = self.store.create(principal["user"]["username"], "sql-secret", principal)
        self.client.cookies.set("bookstore_session", session_id)

    def _get_as(self, principal, path):
        self._authenticate(principal)
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", return_value=principal
        ):
            return self.client.get(path)

    def test_report_catalog_is_restricted_to_allowed_roles(self):
        response = self._get_as(self.manager, "/api/v1/reports")
        self.assertEqual(response.status_code, 200, response.text)
        groups = response.json()["groups"]
        report_keys = [item["key"] for group in groups for item in group["items"]]
        self.assertIn("daily_sales", report_keys)
        self.assertIn("current_inventory", report_keys)
        self.assertIn("stock_card", report_keys)
        daily_sales = next(item for group in groups for item in group["items"] if item["key"] == "daily_sales")
        sales_time = next(item for group in groups for item in group["items"] if item["key"] == "sales_time")
        inventory = next(item for group in groups for item in group["items"] if item["key"] == "current_inventory")
        self.assertTrue(daily_sales["search"])
        self.assertTrue(sales_time["period"])
        self.assertTrue(inventory["no_date"])
        self.assertTrue(inventory["stock_filter"])

        denied = self._get_as(self.cashier, "/api/v1/reports")
        self.assertEqual(denied.status_code, 403)

    def test_grouped_report_payload_preserves_desktop_column_groups(self):
        payload = _payload("stock_movement", REPORTS["stock_movement"], [], "day")
        self.assertEqual(
            payload["group_headers"],
            [
                {"start": 0, "end": 2, "label": "Thông tin hàng hóa"},
                {"start": 3, "end": 4, "label": "Tồn đầu kỳ"},
                {"start": 5, "end": 6, "label": "Nhập trong kỳ"},
                {"start": 7, "end": 8, "label": "Xuất trong kỳ"},
                {"start": 9, "end": 10, "label": "Tồn cuối kỳ"},
            ],
        )
        revenue = _payload("revenue", REPORTS["revenue"], [], "month")
        self.assertEqual(revenue["headers"][0], "Tháng")
        self.assertEqual(revenue["group_headers"][0]["label"], "BÁN HÀNG")

    def test_daily_sales_report_maps_rows_and_preserves_cancelled_records(self):
        self._authenticate(self.manager)
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", return_value=self.manager
        ), patch("backend.routes.reports.BaoCaoService", return_value=FakeReportService()):
            response = self.client.get(
                "/api/v1/reports/daily_sales",
                params={"start_date": "2026-12-01", "end_date": "2026-12-01", "keyword": "HD"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["key"], "daily_sales")
        self.assertEqual(len(body["headers"]), 12)
        self.assertEqual(len(body["rows"]), 2)
        self.assertEqual(body["rows"][0][3], 200.0)
        self.assertEqual(body["rows"][1][10], "Đã hủy")

    def test_report_rejects_missing_or_reversed_date_range(self):
        self._authenticate(self.manager)
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", return_value=self.manager
        ), patch("backend.routes.reports.BaoCaoService", return_value=FakeReportService()):
            missing = self.client.get("/api/v1/reports/daily_sales")
            reversed_dates = self.client.get(
                "/api/v1/reports/daily_sales",
                params={"start_date": "2026-12-02", "end_date": "2026-12-01"},
            )
        self.assertEqual(missing.status_code, 422)
        self.assertEqual(reversed_dates.status_code, 422)

    def test_current_inventory_report_does_not_require_date_range(self):
        self._authenticate(self.manager)
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", return_value=self.manager
        ), patch("backend.routes.reports.BaoCaoService", return_value=FakeReportService()):
            response = self.client.get(
                "/api/v1/reports/current_inventory",
                params={"threshold": 10, "status": "low", "keyword": "SP001"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["no_date"])
        self.assertEqual(response.json()["rows"][0][1], "SP001")

    def test_unknown_report_returns_404(self):
        response = self._get_as(self.manager, "/api/v1/reports/not-a-report")
        self.assertEqual(response.status_code, 404)

    def test_excel_export_writes_user_text_as_text_and_dates_as_dates(self):
        payload = {
            "title": "Báo cáo thử",
            "headers": ["Ngày", "Tên hàng"],
            "rows": [["2026-12-01T10:30:00", '=HYPERLINK("https://example.test","open")']],
            "money_cols": [],
            "number_cols": [],
            "date_cols": [0],
            "percent_cols": [],
            "sum_cols": [],
        }
        with ZipFile(_build_workbook("sample", payload)) as archive:
            worksheet = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
            shared_strings = archive.read("xl/sharedStrings.xml").decode("utf-8")
        self.assertNotIn("<f>", worksheet)
        self.assertIn("HYPERLINK", shared_strings)
        self.assertIn("A4", worksheet)
        self.assertIn("B4", worksheet)

    def test_excel_export_returns_valid_xlsx_zip(self):
        self._authenticate(self.manager)
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", return_value=self.manager
        ), patch("backend.routes.reports.BaoCaoService", return_value=FakeReportService()):
            response = self.client.get(
                "/api/v1/reports/daily_sales/export.xlsx",
                params={"start_date": "2026-12-01", "end_date": "2026-12-01"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("spreadsheetml.sheet", response.headers.get("content-type", ""))
        self.assertTrue(response.content.startswith(b"PK"))
        with ZipFile(BytesIO(response.content)) as archive:
            self.assertIn("xl/worksheets/sheet1.xml", archive.namelist())


if __name__ == "__main__":
    unittest.main()
