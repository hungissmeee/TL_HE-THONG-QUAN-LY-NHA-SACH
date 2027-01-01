"""Sales widgets share the reporting permissions and Vietnam calendar."""

import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app import get_authenticated_context
from backend.online_time import VIETNAM_TIMEZONE
from backend.permissions import permissions_for
from backend.routes.overview import router


class SalesOverviewTests(unittest.TestCase):
    def setUp(self):
        self.context = Mock()
        self.login("Quản lý")
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_authenticated_context] = lambda: self.context
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.repo = self.enterContext(patch("backend.routes.overview.BaoCaoRepository")).return_value
        self.clock = self.enterContext(patch("backend.routes.overview.datetime"))
        self.clock.now.return_value = datetime(2026, 5, 2, 9, 30, tzinfo=VIETNAM_TIMEZONE)

    def login(self, role):
        self.context.principal = {"user": {"username": "NV1", "role": role},
                                  "permissions": permissions_for("NV1", role)}

    def test_net_sales_share_one_query_and_do_not_count_shipping_or_double_count_returns(self):
        self.repo.channel_sales_report.return_value = [
            (date(2026, 4, 30), "Tại quầy", 2, 300, 0, 300, 0, 300),
            (date(2026, 5, 1), "Shop", 1, 200, 10, 190, 0, Decimal("190.25"), 30, 220, 0),
            (date(2026, 5, 2), "Shop", 1, 40, 0, 40, 0, 40, 12, 52, 0),
            (date(2026, 5, 2), "Tại quầy", 0, 0, 0, 0, 100, -100),
        ]
        response = self.client.get("/api/v1/overview/sales")
        self.assertEqual(response.status_code, 200, response.text)
        self.repo.channel_sales_report.assert_called_once_with(date(2026, 1, 1), date(2026, 5, 2))
        result = response.json()
        self.assertEqual(result["totals"]["day"],
                         {"start": "2026-05-02", "orders": 1, "delivered": 1, "counter": -100, "shop": 40, "amount": -60})
        self.assertEqual(result["totals"]["month"]["amount"], 130.25)
        self.assertEqual(result["totals"]["quarter"]["amount"], 430.25)
        self.assertEqual(result["totals"]["quarter"]["orders"], 4)
        self.assertEqual(result["totals"]["quarter"]["delivered"], 2)
        self.assertEqual(result["monthly"], [{"date": "2026-04", "amount": 300},
                                             {"date": "2026-05", "amount": 130.25}])
        self.assertEqual([point["amount"] for point in result["daily"]], [0, 0, 0, 0, 300, 190.25, -60])

    def test_first_day_of_quarter_does_not_include_prior_days_from_trend(self):
        self.clock.now.return_value = datetime(2026, 12, 31, 17, tzinfo=timezone.utc).astimezone(VIETNAM_TIMEZONE)
        self.repo.channel_sales_report.return_value = [(date(2026, 12, 31), "Shop", 2, 0, 0, 0, 0, 90)]
        result = self.client.get("/api/v1/overview/sales").json()
        self.clock.now.assert_called_once_with(VIETNAM_TIMEZONE)
        self.assertEqual(result["today"], "2027-01-01")
        self.assertEqual(result["daily"][-2]["amount"], 90)
        self.assertEqual(result["monthly"], [{"date": "2027-01", "amount": 0}])
        for summary in result["totals"].values():
            self.assertEqual(summary["amount"], 0)
            self.assertEqual(summary["start"], "2027-01-01")

    def test_hourly_sales_use_net_counter_and_shop_amounts_with_local_refund_times(self):
        def entry(hour, minute, amount, source, status="Hợp lệ"):
            return ("CT", datetime(2026, 5, 2, hour, minute), 1, 100, 0, 0, 0, amount, source, "—", status)

        self.repo.daily_sales_report.return_value = [
            entry(0, 0, 50, "NV01"), entry(8, 59, 125, "Shop"),
            entry(9, 0, 200, "NV01"), entry(9, 10, Decimal("190.25"), "Shop"),
            entry(9, 11, 400, "NV01", "Đã hủy"), entry(9, 20, -40, "Shop"),
            entry(7, 10, -100, "NV01"),
        ]
        path = "/api/v1/overview/hourly-sales"
        response = self.client.get(path, params={"period": "today"})
        self.assertEqual(response.status_code, 200, response.text)
        self.repo.daily_sales_report.assert_called_once_with(date(2026, 5, 2), date(2026, 5, 2))
        self.assertEqual(response.json(), {"date": "2026-05-02",
                         "amounts": [50, 0, 0, 0, 0, 0, 0, -100, 125, 350.25] + [None] * 14})
        self.assertEqual(self.client.get(path + "?period=month").status_code, 422)

    def test_hourly_sales_cover_midnight_in_vietnam_and_all_of_yesterday(self):
        self.clock.now.return_value = datetime(2026, 12, 31, 17, tzinfo=timezone.utc).astimezone(VIETNAM_TIMEZONE)
        self.repo.daily_sales_report.return_value = [
            ("CT", datetime(2026, 12, 31, 23, 59), 1, 10, 0, 0, 0, 10, "Shop", "—", "Hợp lệ"),
        ]
        path = "/api/v1/overview/hourly-sales"
        result = self.client.get(path + "?period=yesterday").json()
        self.clock.now.assert_called_once_with(VIETNAM_TIMEZONE)
        self.repo.daily_sales_report.assert_called_once_with(date(2026, 12, 31), date(2026, 12, 31))
        self.assertEqual(result, {"date": "2026-12-31", "amounts": [0] * 23 + [10]})
        self.repo.daily_sales_report.return_value = []
        self.assertEqual(self.client.get(path).json(), {"date": "2027-01-01", "amounts": [0] + [None] * 23})

    def test_calendar_quarters(self):
        self.repo.overview_best_sellers.return_value = []
        for year, quarter, first, last in [(2026, "q4", "10-01", "12-31"), (2027, "q1", "01-01", "03-31")]:
            self.clock.now.return_value = datetime(year, 1, 1)
            data = self.client.get("/api/v1/overview/best-sellers?period=" + quarter).json()
            self.assertEqual((data["start"], data["end"]), (f"{year}-{first}", f"{year}-{last}"))

    def test_ranking_uses_the_selected_period_and_respects_group_permissions(self):
        path = "/api/v1/overview/best-sellers"
        self.repo.overview_best_sellers.return_value = [
            ("group", "7", "Bút", 5, 2, 7, 0), ("product", "SP1", "Bút bi", 3, 1, 4, 3)]
        for period, first in [("day", date(2026, 5, 2)), ("month", date(2026, 5, 1)), ("quarter", date(2026, 4, 1))]:
            data = self.client.get(path, params={"period": period}).json()
            self.repo.overview_best_sellers.assert_called_with(first, date(2026, 5, 2), include_groups=True)
            self.assertEqual(data["groups"][0]["total"], 7)
            self.assertEqual(data["products"][0]["code"], "SP1")
            self.assertEqual(data["products"][0]["available"], 3)
            self.assertEqual(data["groups"][0]["min_available"], 0)
        self.login("Kế toán")
        self.assertIsNone(self.client.get(path).json()["groups"])
        self.repo.overview_best_sellers.assert_called_with(date(2026, 5, 1), date(2026, 5, 2), include_groups=False)
        self.assertEqual(self.client.get(path + "?period=year").status_code, 422)

    def test_ranking_presets_cross_calendar_year_and_exclude_custom_dates(self):
        self.clock.now.return_value = datetime(2027, 1, 1, 8, tzinfo=VIETNAM_TIMEZONE)
        self.repo.overview_best_sellers.return_value = []
        path = "/api/v1/overview/best-sellers"
        for period, start, end in [
            ("yesterday", "2026-12-31", "2026-12-31"),
            ("last_7_days", "2026-12-26", "2027-01-01"),
            ("last_30_days", "2026-12-03", "2027-01-01"),
            ("this_week", "2026-12-28", "2027-01-01"),
            ("last_month", "2026-12-01", "2026-12-31"),
            ("last_quarter", "2026-10-01", "2026-12-31"),
            ("this_year", "2027-01-01", "2027-01-01"),
            ("all", "1753-01-01", "2027-01-01"),
        ]:
            with self.subTest(period=period):
                response = self.client.get(path, params={"period": period})
                self.assertEqual(response.status_code, 200, response.text)
                self.repo.overview_best_sellers.assert_called_with(
                    date.fromisoformat(start), date.fromisoformat(end), include_groups=True)
        self.assertEqual(self.client.get(path, params={"period": "custom"}).status_code, 422)

    def test_sales_endpoints_check_permissions_before_querying(self):
        for role in ["Nhân viên kho", "Thu ngân", "Unknown"]:
            self.login(role)
            for path in ("sales", "hourly-sales", "best-sellers"):
                self.assertEqual(self.client.get("/api/v1/overview/" + path).status_code, 403)
        self.assertEqual(self.repo.mock_calls, [])
        for threshold in ("0", "-1", "100001", "1.5"):
            self.assertEqual(self.client.get("/api/v1/overview/stock?threshold=" + threshold).status_code, 422)

    def test_database_failures_are_not_reported_as_no_sales(self):
        self.repo.daily_sales_report.side_effect = RuntimeError("sql")
        self.repo.channel_sales_report.side_effect = self.repo.overview_best_sellers.side_effect = RuntimeError("sql")
        with self.assertLogs("bookstore.web.overview", level="ERROR"):
            for path in ("sales", "hourly-sales", "best-sellers"):
                result = self.client.get("/api/v1/overview/" + path)
                self.assertEqual(result.status_code, 503)
                self.assertNotIn("sql", result.text)

    def test_chart_ranks_all_at_risk_products_by_period_net_sales(self):
        self.login("Kế toán")
        self.repo.stock_alerts.return_value = [
            (code, code, "Cuốn", 1, 0, 1, sold, 10, None, 0, demand, 3)
            for code, sold, demand in [("Z", 2, 100), ("B", 5, 5), ("A", 5, 3), ("C", 6, 3),
                                       ("D", 8, 1), ("E", 7, 2), ("F", -2, 1)]
        ] + [("OLD", "Tồn lâu", "Cuốn", 500, 0, 500, 90, 0, date(2025, 1, 1), 0, 90, 30)]
        self.repo.stock_sales_by_hour.return_value = [
            ("OLD", "Tồn lâu", "Cuốn", 90, 1, 90),
            # F had negative net sales in the forecast window but entered the top five today.
            ("F", "F", "Cuốn", 12, 705, 12),
            ("D", "D", "Cuốn", 8, 24, 8), ("E", "E", "Cuốn", 7, 50, 7),
            ("C", "C", "Cuốn", 6, 25, 6), ("A", "A", "Cuốn", 5, 0, 6),
            ("A", "A", "Cuốn", 5, 705, -1), ("B", "B", "Cuốn", 5, 12, 5),
        ]
        result = self.client.get("/api/v1/overview/stock-alerts?history=30").json()
        self.repo.stock_sales_by_hour.assert_called_once_with(
            date(2026,4,3), date(2026,5,2), ["A", "B", "C", "D", "E", "F", "Z"])
        series = result["sales_series"]
        self.assertEqual([item["code"] for item in series if item["risk"]], ["F", "D", "E", "C", "A"])
        self.assertEqual([item["code"] for item in series[:5]], ["OLD", "F", "D", "E", "C"])
        self.assertEqual(series[-1]["hours"], [[0, 6], [705, -1]])
        self.assertEqual(series[-1]["sold"], 5)
        self.assertEqual(len([item for item in result["items"] if item["reorder"]]), 7)

    def test_stock_chart_includes_today_and_forecast_keeps_complete_days_at_vietnam_midnight(self):
        self.clock.now.return_value = datetime(2026, 12, 31, 17, tzinfo=timezone.utc).astimezone(VIETNAM_TIMEZONE)
        today = date(2027, 1, 1)
        self.repo.stock_alerts.return_value = []
        for history in (1, 7, 14, 30, 60, 90, 180, 365):
            with self.subTest(history=history):
                start = today - timedelta(days=history - 1)
                hour = (history - 1) * 24
                self.repo.stock_sales_by_hour.return_value = [("SP1", "Sách", "Cuốn", 3, hour, 3)]
                result = self.client.get("/api/v1/overview/stock-alerts", params={"history": history}).json()
                self.clock.now.assert_called_with(VIETNAM_TIMEZONE)
                self.repo.stock_alerts.assert_called_with(date(2026, 12, 31), history, 14, 10, 90)
                self.repo.stock_sales_by_hour.assert_called_with(start, today, [])
                self.assertEqual((result["start"], result["end"], result["end_hour"]),
                                 (start.isoformat(), "2027-01-01", 0))
                self.assertEqual(result["sales_series"][0]["hours"], [[hour, 3]])
                self.assertEqual(result["forecast_start"], (start - timedelta(days=1)).isoformat())
                self.assertEqual(result["forecast_end"], "2026-12-31")

    def test_store_sales_available_without_risks_and_chart_failure_preserves_alerts(self):
        path = "/api/v1/overview/stock-alerts"
        self.repo.stock_alerts.return_value = []
        self.repo.stock_sales_by_hour.return_value = [("B", "Vở", "Cuốn", 3, 1, 3)]
        series = self.client.get(path).json()["sales_series"]
        self.assertEqual(series[0]["code"], "B")
        self.assertFalse(series[0]["risk"])
        self.repo.stock_alerts.return_value = [("A", "Bút", "Cây", 0, 0, 0, 5, 10, None, 0, 5, 7)]
        self.repo.stock_sales_by_hour.side_effect = RuntimeError("sql")
        with self.assertLogs("bookstore.web.overview", level="ERROR"):
            result = self.client.get(path).json()
        self.assertIsNone(result["sales_series"])
        self.assertEqual(result["items"][0]["reorder"], 10)

    def test_stock_alerts_use_completed_days_and_skip_reserve_only_shortages(self):
        rows = [
            ("P1","Sách","Cuốn",8,2,6,7,18,date(2026,4,30),0),
            ("P2","Bút","Cây",0,0,0,7,24,None,0),
            ("P3","Lô cũ","Cây",5,0,5,0,5,date(2026,2,1),1),
            ("P4","Chưa rõ","Cây",1,0,1,-3,9,None,1),
            ("P5","Dự phòng","Cây",14,0,14,7,10,date(2026,4,30),0),
            ("P6","Không bán","Cây",0,0,0,0,10,None,0),
        ]
        self.repo.stock_alerts.return_value = [(*row, row[6], 7) for row in rows] + [
            ("HOT","Mới","Cuốn",12,2,10,9,42,None,0,9,3),
        ]
        path = "/api/v1/overview/stock-alerts"
        result = self.client.get(path).json()
        self.repo.stock_alerts.assert_called_once_with(date(2026,5,1),7,14,10,90)
        self.assertEqual((result["forecast_start"], result["forecast_end"]), ("2026-04-25", "2026-05-01"))
        self.assertEqual((result["start"], result["end"], result["end_hour"]), ("2026-04-26", "2026-05-02", 9))
        rows = {row["code"]: row for row in result["items"]}
        self.assertEqual(set(rows), {"P1","P2","P3","P4","HOT"})
        self.assertAlmostEqual(rows["HOT"]["days_left"], 10 / 3)
        self.assertEqual(rows["HOT"]["reorder"], 42)
        self.assertEqual((rows["P1"]["days_left"],rows["P1"]["reorder"]),(6,18))
        self.assertEqual(rows["P2"]["days_left"],0)
        self.assertEqual(rows["P3"]["days_old"],90)
        self.assertIsNone(rows["P4"]["days_old"])
        self.assertIsNone(rows["P4"]["days_left"])
        self.assertEqual(rows["P4"]["reorder"],0)
        self.client.get(path, params={"history":7,"coverage":21,"reserve":0,"age":180})
        self.repo.stock_alerts.assert_called_with(date(2026,5,1),7,21,0,180)
        for params in [{"history":0},{"coverage":-1},{"reserve":-1},{"age":0}]:
            self.assertEqual(self.client.get(path,params=params).status_code,422)
        self.login("Thu ngân")
        self.assertEqual(self.client.get(path).status_code,403)
