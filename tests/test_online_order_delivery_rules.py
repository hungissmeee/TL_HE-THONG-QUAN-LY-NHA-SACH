"""Validate staff order updates through the same router used by the web app."""

import unittest
from datetime import datetime
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app import get_authenticated_context
from backend.routes.online_orders import OrderStatusWrite, ghn, ghn_orders, reservations, router
from backend.routes.overview import router as overview_router


class OrderDeliveryRulesTests(unittest.TestCase):
    def test_history_groups_all_shipments_in_one_authorized_order_read(self):
        from backend.routes.online_orders import _shipment_histories

        cursor = Mock()
        when = datetime(2026, 12, 31, 23, 59)
        cursor.fetchall.return_value = [
            (8, "DA_LAY_HANG", "mới", "A", when),
            (8, "CHO_LAY_HANG", "cũ", "B", when),
            (3, "DA_HUY", "hủy", None, when),
        ]
        history = _shipment_histories(cursor, "DH01")
        cursor.execute.assert_called_once()
        self.assertEqual(cursor.execute.call_args.args[1:], ("DH01",))
        self.assertIn("WHERE V.MADH = ?", cursor.execute.call_args.args[0])
        self.assertIn("L.NGAYCAPNHAT DESC, L.MALICH_VD DESC", cursor.execute.call_args.args[0])
        self.assertEqual([e["description"] for e in history[8]], ["mới", "cũ"])
        self.assertEqual([e["description"] for e in history[3]], ["hủy"])

    def test_admin_can_diagnose_internal_shipping_without_enabling_it(self):
        context = Mock(principal={"user": {"username": "admin"}, "permissions": ["online_orders"]})
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_authenticated_context] = lambda: context
        path = "/api/v1/online-orders/settings/internal-shipping"
        cursor = context.db.get_connection.return_value.cursor.return_value
        cursor.fetchone.return_value = ("production",)
        with (TestClient(app) as client, patch.object(ghn, "read_config") as config,
              patch.object(ghn_orders, "installed", return_value=True),
              patch.object(ghn_orders, "location_storage_ready", return_value=True),
              patch.object(reservations, "lock_stock") as lock):
            for settings, hint in (
                ((None, ["BOOKSTORE_GHN_SHOP_ID"]), "BOOKSTORE_GHN_SHOP_ID"),
                ((Mock(environment="production"), []), "production"),
                ((Mock(environment="staging"), []), "Cơ sở dữ liệu"),
            ):
                config.return_value = settings
                result = client.get(path).json()
                self.assertFalse(result["available"])
                self.assertIn(hint, result["reason"])
                update = client.put(path, json={"enabled": True, "fee": 30000})
                self.assertEqual(update.status_code, 403)
                self.assertEqual(update.json()["detail"], result["reason"])
            lock.assert_not_called()

    def test_order_filter_uses_vietnam_midnight_for_both_page_and_count(self):
        ctx = Mock(principal={"user": {"username": "admin"}, "permissions": ["online_orders"]})
        cursor = ctx.db.get_connection.return_value.cursor.return_value
        cursor.fetchall.return_value = [
            ("DH01", datetime(2027, 1, 1, 0, 15), "Nguyen", "0912345678", 10000, "CHO_XAC_NHAN",
             "COD_CHO_THU", "COD", 1, 1, None, None, None, None, None, 1)
        ]
        cursor.fetchone.return_value = (1,)
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_authenticated_context] = lambda: ctx
        with TestClient(app) as client:
            response = client.get("/api/v1/online-orders?start_date=2027-01-01&end_date=2027-01-01")
        self.assertEqual(response.status_code, 200)
        created = response.json()["items"][0]["created_at"]
        self.assertEqual(created, "2027-01-01T00:15:00+07:00")
        lower, upper = datetime(2027, 1, 1), datetime(2027, 1, 2)
        self.assertEqual(cursor.execute.call_count, 1)
        self.assertEqual(response.json()["total"], 1)
        self.assertIn("COUNT_BIG(*) OVER ()", cursor.execute.call_args.args[0])
        for call in cursor.execute.call_args_list:
            self.assertEqual(call.args[7:11], (lower, lower, upper, upper))
            self.assertIn("D.NGAYDAT >= ?", call.args[0])
            self.assertIn("D.NGAYDAT < ?", call.args[0])

    def test_order_queues_require_management_and_a_supported_filter(self):
        context = Mock(principal={"user": {"username": "warehouse", "role": "Nhân viên kho"},
                                  "permissions": ["online_orders"]})
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_authenticated_context] = lambda: context
        with TestClient(app) as client:
            for queue in ("cancel", "restock", "refund", "cod", "missing", "returns"):
                self.assertEqual(client.get("/api/v1/online-orders", params={"queue": queue}).status_code, 403)
            context.principal["user"] = {"username": "admin"}
            self.assertEqual(client.get("/api/v1/online-orders?queue=other").status_code, 422)
        context.db.get_connection.assert_not_called()

    def test_overview_requires_module_permissions_before_reading_data(self):
        ctx = Mock(principal={"user": {"username": "NV1", "role": "Thu ngân"},
                              "permissions": ["home", "products"]})
        app = FastAPI()
        app.include_router(overview_router)
        app.dependency_overrides[get_authenticated_context] = lambda: ctx
        with TestClient(app) as client:
            for endpoint in ("orders", "stock"):
                self.assertEqual(client.get("/api/v1/overview/" + endpoint).status_code, 403)
            ctx.principal = {"user": {"username": "admin"}, "permissions": ["home", "online_orders"]}
            self.assertEqual(client.get("/api/v1/overview/stock").status_code, 403)
            self.assertEqual(client.get("/api/v1/overview/stock?group=bad").status_code, 422)
        ctx.db.get_connection.assert_not_called()

    def test_overview_lists_only_open_work_without_loading_historical_queues(self):
        ctx = Mock(principal={"user": {"username": "admin"}, "permissions": ["home", "online_orders"]})
        cursor = ctx.db.get_connection.return_value.cursor.return_value
        placed = datetime(2026, 12, 1, 10, 30)
        counts = [("CHO_XAC_NHAN", 8, 2), ("DA_GIAO", 1, 0)]
        cursor.fetchall.side_effect = [[], counts, [("DH01", placed, "CHO_XAC_NHAN")],
                                      counts, [("DH02", placed, "DA_GIAO")], counts]
        cursor.fetchone.side_effect = [(0,)]
        app = FastAPI()
        app.include_router(router)
        app.include_router(overview_router)
        app.dependency_overrides[get_authenticated_context] = lambda: ctx
        with TestClient(app) as client:
            response = client.get("/api/v1/online-orders")
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("alerts", response.json())
            self.assertNotIn("vw_ViecCanXuLyDonOnline", str(cursor.execute.call_args_list))
            path = "/api/v1/overview/orders"
            result = client.get(path).json()
            self.assertNotIn("alerts", result)
            self.assertEqual(result["counts"], {"CHO_XAC_NHAN": 8, "DA_GIAO": 1})
            self.assertEqual(result["unpaid"], 2)
            created = result["work"]["items"][0].pop("created_at")
            self.assertEqual(created, "2026-12-01T10:30:00+07:00")
            self.assertEqual(result["work"], {
                "group": "confirm", "confirm": 6, "ongoing": 1,
                "items": [{"order_code": "DH01", "status": "CHO_XAC_NHAN"}],
            })
            delivery = client.get(path, params={"group": "ongoing", "limit": 1}).json()["work"]
            self.assertEqual(delivery["items"][0]["status"], "DA_GIAO")
            for query in ("group=refund", "limit=51", "offset=-1"):
                self.assertEqual(client.get(path + "?" + query).status_code, 422)
            ctx.principal["user"] = {"username": "warehouse", "role": "Nhân viên kho"}
            self.assertNotIn("work", client.get(path).json())
            self.assertNotIn("vw_ViecCanXuLyDonOnline", str(cursor.execute.call_args_list))

    def test_cod_requires_one_matching_transaction_and_both_updates(self):
        context = Mock(principal={"user": {"username": "admin"}, "permissions": ["online_orders"]})
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_authenticated_context] = lambda: context
        payment = (123, 171800, 171800)
        with TestClient(app) as client:
            for rows, affected, expected in (
                ([], 0, 409), ([payment, payment], 2, 409), ([(123, 1, 171800)], 1, 409),
                ([payment], 0, 409), ([payment], 1, 200),
            ):
                with self.subTest(rows=rows, affected=affected):
                    db = context.db.get_connection.return_value = Mock()
                    cursor = db.cursor.return_value
                    cursor.fetchone.return_value = ("DA_HOAN_TAT", "COD_CHO_THU")
                    cursor.fetchall.return_value = rows
                    cursor.rowcount = affected
                    response = client.post("/api/v1/online-orders/DH01/cod-collected")
                    self.assertEqual(response.status_code, expected, response.text)
                    if expected == 409:
                        db.commit.assert_not_called()
                        db.rollback.assert_called_once()
                    else:
                        db.commit.assert_called_once()
                        self.assertEqual(response.json()["payment_status"], "COD_DA_THU")

    def test_cancel_reports_the_committed_order_if_a_callback_wins_the_race(self):
        context = Mock(principal={"user": {"username": "admin"}, "permissions": ["online_orders"]})
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_authenticated_context] = lambda: context
        cursor = context.db.get_connection.return_value.cursor.return_value
        before = ("DANG_CHUAN_BI", "COD_CHO_THU", 1, "CHO_LAY_HANG", None, 1)
        with (TestClient(app) as client, patch.object(reservations, "lock_stock", return_value=True),
              patch.object(ghn, "require_config"), patch.object(ghn_orders, "sync") as sync):
            for status, shipment, carrier, accepted, pending in (
                ("DANG_CHUAN_BI", "CHO_LAY_HANG", "ready_to_pick", None, True),
                ("DA_HUY", "DA_HOAN_VE", "cancel", True, False),
                ("DANG_GIAO", "DA_LAY_HANG", "picked", None, False),
            ):
                cursor.fetchone.side_effect = [before, (status, shipment, carrier)]
                sync.return_value = {"accepted": None, "updated": False, "pending_sync": True}
                response = client.post("/api/v1/online-orders/DH01/cancel",
                                       json={"reason": "Hết hàng", "shipment_id": 1})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json(), {"accepted": accepted, "updated": False,
                                                   "pending_sync": pending, "status": status, "ghn_status": carrier})

    def test_staff_cannot_mark_order_delivered_or_completed_manually(self):
        context = Mock(principal={"user": {"username": "admin"}, "permissions": ["online_orders"]})
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_authenticated_context] = lambda: context
        with TestClient(app) as client:
            for status in ("DA_GIAO", "DA_HOAN_TAT"):
                with self.subTest(status=status):
                    response = client.patch("/api/v1/online-orders/DH01/status", json={"status": status})
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(response.json()["detail"][0]["loc"], ["body", "status"])
        context.db.get_connection.assert_not_called()

    def test_only_an_order_cancellation_accepts_a_public_reason(self):
        context = Mock(principal={"user": {"username": "admin"}, "permissions": ["online_orders"]})
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_authenticated_context] = lambda: context
        base = "/api/v1/online-orders/DH01"
        with TestClient(app) as client:
            for payload in ({}, {"reason": " "}, {"reason": "x" * 501}, {"reason": "📖" * 251},
                            {"reason": "x", "note": "private"}, {"reason": "x", "shipment_id": 0}):
                self.assertEqual(client.post(base + "/cancel", json=payload).status_code, 422)
            self.assertEqual(client.patch(base + "/status", json={"status": "DA_HUY"}).status_code, 422)
            for action in ("cancel", "redeliver"):
                self.assertEqual(client.post(base + "/ghn/1/" + action).status_code, 422)
            res = client.post(base + "/reconcile", json={"action": "redeliver", "reference": "abc"})
            self.assertEqual(res.status_code, 422)
            context.principal["user"] = {"username": "warehouse", "role": "Nhân viên kho"}
            self.assertEqual(client.post(base + "/cancel", json={"reason": "Hết hàng"}).status_code, 403)
        context.db.get_connection.assert_not_called()

    def test_staff_can_request_pre_delivery_statuses(self):
        for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO"):
            with self.subTest(status=status):
                self.assertEqual(OrderStatusWrite(status=status).status, status)
