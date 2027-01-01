"""HTTP tests for the reports API using mocked SQL identity and report services."""

import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock, call, patch
from zipfile import ZipFile

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.settings import Settings
from backend.online_time import VIETNAM_TIMEZONE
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
                "Chuyển khoản · VNPAY", "001234", 0, 200,
            ),
            (
                "HD000002", date(2026, 12, 1), 1, Decimal("100.00"),
                Decimal("0.00"), Decimal("0.00"), Decimal("0.00"),
                Decimal("0.00"), "NV001", "Ca 1", "Đã hủy", "Bán hàng",
                "Tiền mặt", None, 0, 0,
            ),
        ]

    def current_inventory_report(self, threshold, status, keyword):
        return [(1, "SP001", "Sách thử", "Cuốn", 3, Decimal("150.00"), Decimal("50"), Decimal("70"), "123", 1, 2, "Sắp hết")]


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

    def test_background_reads_recheck_permissions_without_extending_idle_session(self):
        path = "/api/v1/reports"
        headers = {"X-Report-Refresh": "1"}
        self.assertEqual(self.client.get(path, headers=headers).status_code, 401)
        with patch("backend.session_store.time.time", return_value=1000):
            self._authenticate(self.manager)
        with (patch("backend.app.connect_as_sql_login", return_value=self.db),
              patch("backend.app.read_sql_principal", side_effect=[self.manager, self.cashier]),
              patch("backend.session_store.time.time", return_value=2799)):
            self.assertEqual(self.client.get(path, headers=headers).status_code, 200)
            self.assertEqual(self.client.get(path, headers=headers).status_code, 403)
        with patch("backend.session_store.time.time", return_value=2800):
            self.assertEqual(self.client.get(path, headers=headers).status_code, 401)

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
        self.assertTrue(daily_sales["today_only"])
        self.assertCountEqual(report_keys, REPORTS.keys())
        self.assertFalse(sales_time["today_only"])
        self.assertTrue(sales_time["period"])
        self.assertTrue(inventory["no_date"])
        self.assertTrue(inventory["stock_filter"])

        denied = self._get_as(self.cashier, "/api/v1/reports")
        self.assertEqual(denied.status_code, 403)

    def test_http_page_reads_only_sql_page_and_keeps_totals(self):
        self.db.get_connection = Mock()
        cursor = self.db.get_connection.return_value.cursor.return_value
        rows = FakeReportService().current_inventory_report(5,"all","") * 301
        summary = (301, 301, 903, Decimal("45150.00"), 301, 602)
        cursor.nextset.return_value = True
        cursor.fetchmany.side_effect = [[summary], rows[300:]]
        response = self._get_as(self.manager, "/api/v1/reports/current_inventory?page=4&page_size=100")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["row_count"], data["page"], len(data["rows"])), (301, 4, 1))
        self.assertEqual(data["totals"]["4"], 903)
        self.assertEqual(cursor.execute.call_args.args[1], (5, "all", None, 4, 100))
        self.assertEqual(cursor.fetchmany.call_args_list, [call(2), call(101)])
        cursor.fetchall.assert_not_called()
        cursor.close.assert_called_once()

    def test_page_preserves_full_totals_and_clamps_after_shrink(self):
        rows = [(str(i), "SP", "Sách", "Cuốn", i, 1500, 15, 26, "x", 2, 98, "Đủ hàng")
                for i in range(65)]
        definition = REPORTS["current_inventory"]
        full = _payload("current_inventory", definition, rows, "day")
        page = _payload("current_inventory", definition, iter(rows), "day", 4, 30)
        self.assertEqual((page["row_count"], page["page"]), (65, 3))
        self.assertEqual(page["totals"], full["totals"])
        self.assertEqual(page["rows"], full["rows"][60:])

    def test_grouped_report_payload_preserves_column_groups(self):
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

    def test_calendar_quarter_table_and_export_match(self):
        with patch("backend.routes.reports.BaoCaoRepository", autospec=True) as repository:
            for key, spec in REPORTS.items():
                if not spec.get("period"):
                    continue
                method = getattr(repository.return_value, spec["method"])
                method.return_value = []
                for start, end in [("2026-10-01", "2026-12-31"), ("2027-01-01", "2027-03-31")]:
                    for suffix in ("", "/export.xlsx"):
                        method.reset_mock()
                        path = f"/api/v1/reports/{key}{suffix}?start_date={start}&end_date={end}&period=month"
                        response = self._get_as(self.manager, path)
                        self.assertEqual(response.status_code, 200)
                        method.assert_called_once_with(start, end, "month")

    def test_quarters_are_available_for_every_period_report_and_excel(self):
        with patch("backend.routes.reports.BaoCaoRepository", autospec=True) as repository:
            for key, spec in REPORTS.items():
                if not spec.get("period"):
                    continue
                query = "?start_date=2025-12-15&end_date=2026-01-07&period=quarter"
                path = "/api/v1/reports/" + key
                method = getattr(repository.return_value, spec["method"])
                method.return_value = [[day] + [0]*(len(spec["headers"])-1)
                                       for day in (date(2025,10,1), date(2026,1,1))]
                result = self._get_as(self.manager, path + query)
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(result.json()["headers"][0], "Quý")
                method.assert_called_once_with("2025-12-15", "2026-01-07", "quarter")
                book = self._get_as(self.manager, path + "/export.xlsx" + query)
                with ZipFile(BytesIO(book.content)) as archive:
                    styles = archive.read("xl/styles.xml").decode()
                    self.assertIn("Quý 4/", styles)
                    self.assertIn("Quý 1/", styles)

    def test_best_sellers_stock_and_delivered_order_count(self):
        query = "?start_date=2026-01-01&end_date=2026-03-31"
        with patch("backend.routes.reports.BaoCaoRepository", autospec=True) as repository:
            repo = repository.return_value
            repo.best_sellers_report.return_value = [("SP1","Sách","Cuốn",1,4,5,10,40,50,2,"Sắp hết")]
            response = self._get_as(self.manager, "/api/v1/reports/best_sellers" + query + "&threshold=2&status=low")
            repo.best_sellers_report.assert_called_once_with("2026-01-01", "2026-03-31", "", 2, "low")
            self.assertEqual(response.json()["headers"][-2:], ["Khả dụng", "Cảnh báo tồn kho"])
            self.assertEqual(response.json()["totals"]["5"], 5)
            repo.online_sales_report.return_value = [("DH1", date(2026,1,1), 4, 40, 0, 40, 0, 0, 0, None)]
            result = self._get_as(self.manager, "/api/v1/reports/online_sales" + query).json()
            self.assertIn("1 đơn giao thành công", result["caption"])
            self.assertIn("vận đơn mới nhất", result["note"])

    def test_daily_sales_report_maps_rows_and_preserves_cancelled_records(self):
        self._authenticate(self.manager)
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", return_value=self.manager
        ), patch("backend.routes.reports.BaoCaoService", return_value=FakeReportService()):
            response = self.client.get(
                "/api/v1/reports/daily_sales",
                params={"keyword": "HD"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["key"], "daily_sales")
        self.assertEqual(body["headers"][12:], ["Hình thức thanh toán", "Mã VNPAY", "Thu tiền mặt tại quầy", "Thu chuyển khoản tại quầy"])
        self.assertEqual(body["rows"][0][13], "001234")
        self.assertEqual((body["totals"]["14"], body["totals"]["15"]), (0, 200))
        self.assertEqual(len(body["rows"]), 2)
        self.assertEqual(body["rows"][0][3], 200.0)
        self.assertEqual(body["rows"][1][10], "Đã hủy")
        self.assertEqual(body["totals"]["3"], 200)
        self.assertEqual(body["totals"]["2"], 2)

    def test_closing_reports_only_accept_vietnam_today_for_table_and_workbook(self):
        today = datetime.now(VIETNAM_TIMEZONE).date()
        yesterday = today - timedelta(days=1)
        service = Mock()
        service.daily_sales_report.return_value = []
        service.closed_shift_report.return_value = [
            (1, today, 1, "08:00", "12:00", 1, 2, 3, 400, 0, 0, 0, 0, "Đã chốt", 150, 250),
        ]
        with patch("backend.routes.reports.BaoCaoService", return_value=service):
            for key in ("daily_sales", "shift"):
                path = "/api/v1/reports/" + key
                body = self._get_as(self.manager, path).json()
                self.assertEqual(body["start_date"], today.isoformat())
                self.assertEqual(body["end_date"], today.isoformat())
                if key == "shift":
                    self.assertEqual([row[0] for row in body["rows"]], [1])
                for suffix in ("", "/export.xlsx"):
                    for query in ("period=year", f"start_date={yesterday}&end_date={yesterday}",
                                  f"start_date={today}", f"start_date={yesterday}&end_date={today}"):
                        res = self._get_as(self.manager, path + suffix + "?" + query)
                        self.assertEqual(res.status_code, 422, res.text)
            service.daily_sales_report.assert_called_once_with(today.isoformat(), today.isoformat(), None, "")
            service.closed_shift_report.assert_called_once_with(today.isoformat(), today.isoformat())
            history = self._get_as(self.manager, f"/api/v1/reports/sales_detail?start_date={yesterday}&end_date={today}")
            self.assertEqual(history.status_code, 200)
            service.daily_sales_report.assert_called_with(yesterday.isoformat(), today.isoformat(), None, "")

    def test_every_report_and_download_require_report_center(self):
        for key in REPORTS:
            for suffix in ("", "/export.xlsx"):
                response = self._get_as(self.cashier, "/api/v1/reports/" + key + suffix)
                self.assertEqual(response.status_code, 403)

    def test_restock_includes_today_and_validates_both_exports_and_table(self):
        today = datetime.now(VIETNAM_TIMEZONE).date()
        service = Mock()
        service.restock_report.return_value = []
        with patch("backend.routes.reports.BaoCaoService", return_value=service):
            for suffix in ("", "/export.xlsx"):
                path = "/api/v1/reports/restock" + suffix
                self.assertEqual(self._get_as(self.manager, path).status_code, 200)
                service.restock_report.assert_called_with(today, 7, 14, 10, "")
                response = self._get_as(self.manager, path + "?history=7&coverage=21&reserve=0&keyword=BK")
                self.assertEqual(response.status_code, 200)
                service.restock_report.assert_called_with(today, 7, 21, 0, "BK")
                if not suffix:
                    self.assertIn(f"7 ngày bán đến {today:%d/%m/%Y}", response.json()["caption"])
                for query in ("history=0", "coverage=366", "reserve=-1"):
                    self.assertEqual(self._get_as(self.manager, path + "?" + query).status_code, 422)

    def test_aging_member_and_product_offer_filters_are_preserved_for_excel(self):
        service = Mock()
        cases = [
            ("aging", "years=2&keyword=BK", service.aging_report, (2, "BK"),
             ("BK", "Sách", 8, date(2023, 4, 2), 3, 5, 0, 5, 150000, None, "Đang hiển thị")),
            ("members", "tier=2&keyword=An", service.member_report, (2, "An"),
             ("KH1", "An", "Bạc", 1, 1000000, 100, 200, datetime(2026, 1, 1))),
            ("flash", "start_date=2026-01-01&end_date=2026-01-02&keyword=NEW",
             service.flash_report, ("2026-01-01", "2026-01-02", "NEW"),
             ("NEW", "BK", "Sách", 1, 100000, 20000, 8000, 72000, "Giảm trực tiếp")),
        ]
        with patch("backend.routes.reports.BaoCaoService", return_value=service):
            for key, query, method, args, row in cases:
                method.return_value = [row]
                for suffix in ("", "/export.xlsx"):
                    with self.subTest(report=key, export=bool(suffix)):
                        url = f"/api/v1/reports/{key}{suffix}?{query}"
                        response = self._get_as(self.manager, url)
                        self.assertEqual(response.status_code, 200)
                        method.assert_called_with(*args)
                        if suffix:
                            self.assertTrue(response.content.startswith(b"PK"))
                        else:
                            self.assertEqual(len(response.json()["headers"]), len(row))
                            if key == "flash":
                                self.assertEqual(response.json()["rows"][0][-1], "Giảm 20%")
            for query in ("members?tier=5", "aging?years=3", "flash?keyword=NEW"):
                self.assertEqual(self._get_as(self.manager, "/api/v1/reports/" + query).status_code, 422)

    def test_combined_sales_and_missing_cost_in_workbook(self):
        day = date(2027,1,1)
        sales = _payload("sales_time", REPORTS["sales_time"], [(day,2,300,10,290,100,190,100,0)], "day")
        self.assertEqual(sales["totals"][6],190)
        with ZipFile(_build_workbook("sales_time",sales)) as archive:
            self.assertIn("ngày giao thành công", archive.read("xl/sharedStrings.xml").decode())
            self.assertRegex(archive.read("xl/worksheets/sheet1.xml").decode(),r'<c r="G6"[^>]*><v>190</v>')
        revenue = _payload("revenue", REPORTS["revenue"], [(day,2,190,None,0,0,None,0,0)], "day")
        self.assertIsNone(revenue["totals"][3])
        self.assertIsNone(revenue["totals"][6])

    def test_partial_costs_do_not_create_false_profit_in_table_or_excel(self):
        data = _payload("actual_profit", REPORTS["actual_profit"], [
            (date(2026, 5, 1), "Shop", 150, 20, 0, 130, None, 0, None, None, 1),
            (date(2026, 5, 1), "Tại quầy", 100, 0, 0, 100, 60, 0, 40, 40, 0),
        ], "day")
        self.assertEqual(data["totals"][5], 230)
        self.assertIsNone(data["totals"][6])
        self.assertIsNone(data["totals"][8])
        with ZipFile(_build_workbook("actual_profit", data)) as archive:
            xml = archive.read("xl/worksheets/sheet1.xml").decode()
            self.assertRegex(xml, r'<c r="F6"[^>]*><v>230</v>')
            for cell in ("G6", "I6"):
                self.assertRegex(xml, rf'<c r="{cell}"[^>]*/>')

    def test_voucher_report_keeps_losses_and_suppresses_incomplete_cost_totals_in_excel(self):
        loss = ("BOOK", "Sách", "Mặt hàng", 2, 1, 1, 50, 100, 20, 80, 80, None, 20, 90, -10, -12.5, 0, 0)
        missing = ("SALE", "Tết", "Toàn đơn", 1, 1, 0, 100, 200, 20, 180, 180, None, 10, None, None, None, 1, 0)
        freight = ("SHIP", "Giao hàng", "Phí giao", 1, 1, 0, 100, 100, 0, 100, 100, None, 0, 90, 10, 10, 0, 25)
        totals = _payload("voucher", REPORTS["voucher"], [loss, freight], "day")["totals"]
        self.assertEqual((totals[8], totals[9], totals[14], totals[17]), (20, 180, 0, 25))
        data = _payload("voucher", REPORTS["voucher"], [loss], "day")
        self.assertEqual(data["totals"][14], -10)
        data = _payload("voucher", REPORTS["voucher"], [loss, missing], "day")
        self.assertEqual(data["totals"][9], 260)
        self.assertIsNone(data["totals"][13])
        self.assertIsNone(data["totals"][14])
        self.assertIn("Thiếu giá vốn cho 1 dòng", data["note"])
        with ZipFile(_build_workbook("voucher", data)) as archive:
            xml = archive.read("xl/worksheets/sheet1.xml").decode()
            self.assertRegex(xml, r'<c r="O5"[^>]*><v>-10</v>')
            self.assertRegex(xml, r'<c r="J7"[^>]*><v>260</v>')
            for cell in ("N6", "O6", "P6", "N7", "O7"):
                self.assertRegex(xml, rf'<c r="{cell}"[^>]*/>')

    def test_grouped_excel_uses_period_format_and_same_totals(self):
        data = _payload("channel_sales", REPORTS["channel_sales"], [
            (date(2026, 12, 1), "Shop", 1, 100, 10, 90, 0, 90, 15, 105, 0),
            (date(2026, 12, 1), "Tại quầy", 0, 0, 0, 0, 20, -20, 0, 0, 0),
        ], "month")
        self.assertEqual(data["totals"][7], 70)
        with ZipFile(_build_workbook("channel_sales", data)) as archive:
            self.assertIn("mm/yyyy", archive.read("xl/styles.xml").decode())
            self.assertIn("VẬN CHUYỂN", archive.read("xl/sharedStrings.xml").decode())
            self.assertRegex(archive.read("xl/worksheets/sheet1.xml").decode(), r'<c r="H7"[^>]*><v>70</v>')

    def test_report_rejects_missing_or_reversed_date_range(self):
        self._authenticate(self.manager)
        with patch("backend.app.connect_as_sql_login", return_value=self.db), patch(
            "backend.app.read_sql_principal", return_value=self.manager
        ), patch("backend.routes.reports.BaoCaoService", return_value=FakeReportService()):
            missing = self.client.get("/api/v1/reports/sales_detail")
            reversed_dates = self.client.get(
                "/api/v1/reports/sales_detail",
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
        for key in ("current_inventory", "restock"):
            note = _payload(key, REPORTS[key], [], "day")["note"]
            self.assertIn("đơn Shop", note)
            self.assertIn("VNPAY tại quầy", note)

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
                params={"keyword": "HD"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("spreadsheetml.sheet", response.headers.get("content-type", ""))
        self.assertTrue(response.content.startswith(b"PK"))
        with ZipFile(BytesIO(response.content)) as archive:
            self.assertIn("xl/worksheets/sheet1.xml", archive.namelist())
            strings = archive.read("xl/sharedStrings.xml").decode()
            for label in ("Giờ Việt Nam", "Thu tiền mặt", "Thu chuyển khoản", "Chuyển khoản · VNPAY", "001234"):
                self.assertIn(label, strings)
            self.assertRegex(archive.read("xl/worksheets/sheet1.xml").decode(), r'<c r="P6"[^>]*><v>200</v>')
            self.assertRegex(archive.read("xl/worksheets/sheet1.xml").decode(), r'<c r="D6"[^>]*><v>200</v>')


if __name__ == "__main__":
    unittest.main()
