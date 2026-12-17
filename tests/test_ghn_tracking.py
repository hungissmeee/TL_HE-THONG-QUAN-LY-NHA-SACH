"""Server-side checks for automated GHN fulfillment, without a live shop."""
import os
import unittest
from dataclasses import replace
from threading import Event
from unittest.mock import Mock, patch

from fastapi import HTTPException

from backend import ghn, ghn_orders, ghn_tracking
from backend.routes import online_orders
from tests.test_ghn import ghn_settings


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ghn_settings()))
        self.config = ghn.require_config()
        self.stop = Event()
        self.db = Mock()

    def test_print_only_uses_generated_token_for_one_label(self):
        for environment, host in (("production", "online-gateway.ghn.vn"), ("staging", "dev-online-gateway.ghn.vn")):
            config = replace(self.config, environment=environment)
            with patch.object(ghn, "request", return_value={"token": "test-print-token"}) as request:
                self.assertEqual(ghn.label_url(config, "GHN1"), f"https://{host}/a5/public-api/printA5?token=test-print-token")
                request.assert_called_once_with(config, "/v2/a5/gen-token", body={"order_codes": ["GHN1"]})
        for token in (None, self.config.token, "abc&other=true", "https://example.org"):
            with patch.object(ghn, "request", return_value={"token": token}), self.assertRaises(ghn.InvalidResponse):
                ghn.label_url(self.config, "GHN1")

    def test_production_requires_explicit_confirmation_before_stock_issue(self):
        shipping = {"ready": True, "environment": "production"}
        with self.assertRaises(HTTPException):
            online_orders._require_dispatch(shipping, False)
        online_orders._require_dispatch(shipping, True)
        with self.assertRaises(HTTPException):
            online_orders._require_dispatch(dict(shipping, ready=False), True)

    def test_service_error_does_not_undo_dispatch_or_repeat_creation(self):
        result = {"order_code": "DHCI", "status": "DANG_CHUAN_BI"}
        with patch.object(ghn_orders, "create_shipment", side_effect=HTTPException(502, "GHN timeout")) as issue:
            actual = online_orders._issue_after_commit(self.db, result, 0)
        self.assertEqual(actual["shipment_error"], "GHN timeout")
        issue.assert_called_once_with(self.db, "DHCI", 0)
        self.db.rollback.assert_not_called()

    def test_refresh_rotates_and_does_not_block_the_next_order_on_one_failed_lookup(self):
        with (patch.object(ghn_tracking, "pending_shipments", return_value=[(5, "A"), (6, "B")]),
              patch.object(ghn_orders, "sync", side_effect=[ghn.InvalidResponse(), {"updated": True}]) as sync,
              self.assertLogs("bookstore.ghn")):
            after = ghn_tracking.refresh_batch(self.db, self.config, self.stop, after=4, limit=2)
        self.assertEqual(after, 6)
        self.assertEqual([c.kwargs["tracking"] for c in sync.call_args_list], ["A", "B"])
        with patch.object(ghn_tracking, "pending_shipments", return_value=[]):
            self.assertEqual(ghn_tracking.refresh_batch(self.db, self.config, self.stop, after=6), 0)

    def test_rate_limit_pauses_the_batch_and_does_not_expose_messages(self):
        failure = ghn.RejectedRequest("/v2/shipping-order/detail", 429, {"message": "private"})
        with (patch.object(ghn_tracking, "pending_shipments", return_value=[(1, "A"), (2, "B")]),
              patch.object(ghn_orders, "sync", side_effect=failure) as sync,
              self.assertLogs("bookstore.ghn") as logs):
            self.assertEqual(ghn_tracking.refresh_batch(self.db, self.config, self.stop), 0)
        sync.assert_called_once()
        self.assertNotIn("private", str(logs.output))

    def test_worker_uses_one_connection_per_batch_and_honors_shutdown(self):
        stop = Mock()
        stop.is_set.side_effect = [False, True]
        with (patch.dict(os.environ, BOOKSTORE_ONLINE_SQL_USER="test", BOOKSTORE_ONLINE_SQL_PASSWORD="test",
                         BOOKSTORE_GHN_SYNC_INTERVAL_SECONDS="1"),
              patch.object(ghn_tracking, "connect_online_database", return_value=self.db),
              patch.object(ghn_tracking, "refresh_batch", return_value=0) as refresh):
            ghn_tracking.run_tracking_worker(stop)
        stop.wait.assert_called_once_with(15)
        refresh.assert_called_once_with(self.db, self.config, stop, 0)
        self.db.close.assert_called_once()

    def test_simulation_blocks_an_inflight_callback_before_writing(self):
        current = ghn_orders.Shipment("DHCI", 1, "GHN1", "BH-DHCI-0", "CHO_LAY_HANG",
                                     "DANG_CHUAN_BI", "ready_to_pick", False)
        with (patch.object(ghn_orders, "current_shipment", side_effect=[current, current._replace(simulated=True)]),
              patch.object(ghn, "detail", return_value={"status": "picked", "updated_date": "2026-12-15T10:00:00Z"})):
            self.assertEqual(ghn_orders.sync(self.db, self.config, tracking="GHN1"), {"updated": False})
        self.db.cursor.return_value.execute.assert_not_called()
