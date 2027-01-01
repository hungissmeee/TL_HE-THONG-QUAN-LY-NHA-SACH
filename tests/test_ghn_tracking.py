"""Server-side checks for automated GHN fulfillment, without a live shop."""
import os
import unittest
from dataclasses import replace
from threading import Event
from unittest.mock import Mock, patch

import httpx
from fastapi import HTTPException

from backend import ghn, ghn_orders, ghn_tracking
from backend import app as _app  # Initialize the FastAPI route registry first.
from backend.routes import online_orders
from tests.test_ghn import FakeGhn, ghn_settings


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

    def test_label_is_withheld_if_a_cancellation_starts_while_ghn_generates_it(self):
        current = ghn_orders.Shipment("DHCI", 1, "GHN1", "BH-DHCI-0", "CHO_LAY_HANG",
                                      "DANG_CHUAN_BI", "ready_to_pick")
        self.db.cursor.return_value.fetchone.side_effect = [None, ("DHCI",)]
        with (patch.object(ghn_orders, "current_shipment", return_value=current),
              patch.object(ghn, "label_url", return_value="unused") as label,
              self.assertRaises(HTTPException) as caught):
            ghn_orders.print_label(self.db, current.order_code, current.shipment_id)
        self.assertEqual(caught.exception.status_code, 409)
        label.assert_called_once_with(self.config, current.code)

    def test_service_error_does_not_undo_dispatch_or_repeat_creation(self):
        result = {"order_code": "DHCI", "status": "DANG_CHUAN_BI"}
        with patch.object(ghn_orders, "create_shipment", side_effect=HTTPException(502, "GHN timeout")) as issue:
            actual = online_orders._issue_after_commit(self.db, result, 0)
        self.assertEqual(actual["shipment_error"], "GHN timeout")
        issue.assert_called_once_with(self.db, "DHCI", 0)
        self.db.rollback.assert_not_called()

    def test_refresh_rotates_and_does_not_block_the_next_order_on_one_failed_lookup(self):
        with (patch.object(ghn_tracking, "pending_shipments", return_value=[(5, "A"), (6, "B"), (7, "C")]),
              patch.object(ghn_orders, "sync", side_effect=[ghn.InvalidResponse(), {"updated": True}]) as sync,
              self.assertLogs("bookstore.ghn")):
            after = ghn_tracking.refresh_batch(self.db, self.config, self.stop, after=4, limit=2)
        self.assertEqual(after, 6)
        self.assertEqual([c.kwargs["tracking"] for c in sync.call_args_list], ["A", "B"])
        with patch.object(ghn_tracking, "pending_shipments", return_value=[]):
            self.assertEqual(ghn_tracking.refresh_batch(self.db, self.config, self.stop, after=6), 0)

    def test_exact_page_wraps_without_waiting_for_an_empty_sweep(self):
        with (patch.object(ghn_tracking, "pending_shipments", return_value=[(1, "A"), (2, "B")]),
              patch.object(ghn_orders, "sync") as sync):
            self.assertEqual(ghn_tracking.refresh_batch(self.db, self.config, self.stop, limit=2), 0)
        self.assertEqual(sync.call_count, 2)

    def test_recover_missing_code_uses_only_carrier_reads_and_commits_actual_state(self):
        snapshot = ("BH-DHCI-0", {}, {}, 171800)
        data = dict(shop_id=self.config.shop_id, order_code="GHN1", client_order_code=snapshot[0],
                    status="picked", cod_amount=171800, updated_date="2026-12-15T10:00:00Z")
        fee = {"order_code": "GHN1", "detail": {"total": 22500}}
        cursor = self.db.cursor.return_value
        cursor.fetchone.side_effect = [(7,), (True,)]
        replies = [httpx.Response(200, json={"code": 200, "data": payload}) for payload in (data, fee)]
        with (patch.object(ghn_orders, "_dispatch_snapshot", return_value=snapshot) as check,
              patch("backend.ghn.httpx.request", side_effect=replies) as send):
            result = ghn_orders.recover_shipment(self.db, "DHCI")
        self.assertEqual(result["tracking_code"], "GHN1")
        self.assertEqual(result["shipping_fee"], 22500)
        self.assertEqual(check.call_count, 2)
        self.assertEqual([(c.args[0], c.args[1].split("/")[-1], c.kwargs["params"]) for c in send.call_args_list],
                         [("GET", "detail-by-client-code", {"client_order_code": snapshot[0]}),
                          ("GET", "soc", {"order_code": "GHN1"})])
        self.assertIn("sp_DongBoGHN", cursor.execute.call_args.args[0])
        self.assertEqual(cursor.execute.call_args.args[1:5], ("DHCI", 7, "GHN1", "picked"))

    def test_recovery_never_creates_or_attaches_an_unverified_shipment(self):
        snapshot = ("BH-DHCI-0", {}, {}, 171800)
        data = dict(shop_id=self.config.shop_id, order_code="GHN1", client_order_code=snapshot[0],
                    status="ready_to_pick", cod_amount=171800, updated_date="2026-12-15T10:00:00Z")
        fee = {"order_code": "GHN1", "detail": {"total": 22500}}
        for change, cost in (
            ({"shop_id": 2}, fee), ({"client_order_code": "OTHER"}, fee), ({"order_code": ""}, fee),
            ({"client_order_code": "", "status": "cancel"}, fee), ({"cod_amount": 0}, fee),
            ({"status": "unknown"}, fee), ({"updated_date": None}, fee), ({"is_partial_return": True}, fee),
            ({}, dict(fee, order_code="OTHER")), ({}, dict(fee, detail={})), ({}, dict(fee, detail={"total": -1})),
        ):
            replies = [httpx.Response(200, json={"code": 200, "data": payload})
                       for payload in ({**data, **change}, cost)]
            with (self.subTest(change=change, fee=cost),
                  patch.object(ghn_orders, "_dispatch_snapshot", return_value=snapshot),
                  patch("backend.ghn.httpx.request", side_effect=replies) as send):
                with self.assertRaises(HTTPException):
                    ghn_orders.recover_shipment(self.db, "DHCI")
                self.assertTrue(all(c.args[0] == "GET" for c in send.call_args_list))
                self.db.cursor.return_value.execute.assert_not_called()

    def test_recovery_rechecks_the_order_after_network_io_even_for_zero_fee(self):
        snapshot = ("BH-DHCI-0", {}, {}, 0)
        data = dict(shop_id=self.config.shop_id, order_code="GHN1", client_order_code=snapshot[0],
                    status="ready_to_pick", cod_amount=0, updated_date="2026-12-15T10:00:00Z")
        fee = {"order_code": "GHN1", "detail": {"main_service": 0}}
        with (patch.object(ghn_orders, "_dispatch_snapshot", side_effect=[snapshot, (*snapshot[:3], 171800)]),
              patch.object(ghn, "request", side_effect=[data, fee]) as request, self.assertRaises(HTTPException) as error):
            ghn_orders.recover_shipment(self.db, "DHCI")
        self.assertEqual(request.call_count, 2)
        self.assertEqual(error.exception.status_code, 409)
        self.db.cursor.return_value.execute.assert_not_called()
        self.db.rollback.assert_called_once()

    def test_rate_limit_pauses_the_batch_and_does_not_expose_messages(self):
        failure = ghn.RejectedRequest("/v2/shipping-order/detail", 429, {"message": "private"})
        with (patch.object(ghn_tracking, "pending_shipments", return_value=[(1, "A"), (2, "B")]),
              patch.object(ghn_orders, "sync", side_effect=failure) as sync,
              self.assertLogs("bookstore.ghn") as logs):
            self.assertEqual(ghn_tracking.refresh_batch(self.db, self.config, self.stop), 0)
        sync.assert_called_once()
        self.assertNotIn("private", str(logs.output))

    def test_repeated_sync_errors_are_per_shipment_reset_on_success_and_do_not_log_carrier_data(self):
        failures = {}
        problem = httpx.ReadTimeout("private-contact")
        with (patch.object(ghn_tracking, "pending_shipments", return_value=[(73, "private-code")]) as pending,
              patch.object(ghn_orders, "sync", side_effect=[problem, problem, None, problem, problem, problem, problem]),
              self.assertLogs("bookstore.ghn") as logs):
            for _ in range(7):
                ghn_tracking.refresh_batch(self.db, self.config, self.stop, failures=failures)
            self.assertEqual(failures, {73: 4})
            pending.return_value = []
            ghn_tracking.refresh_batch(self.db, self.config, self.stop, failures=failures)
            self.assertEqual(failures, {})
        errors = [record for record in logs.output if record.startswith("ERROR")]
        self.assertEqual(len(errors), 1)
        self.assertIn("MAVD=73", errors[0])
        self.assertNotIn("private", str(logs.output))

    def test_worker_uses_one_connection_per_batch_and_honors_shutdown(self):
        stop = Mock()
        stop.is_set.side_effect = [False, False, True]
        with (patch.dict(os.environ, BOOKSTORE_ONLINE_SQL_USER="test", BOOKSTORE_ONLINE_SQL_PASSWORD="test",
                         BOOKSTORE_GHN_SYNC_INTERVAL_SECONDS="1"),
              patch.object(ghn_tracking, "connect_online_database", return_value=self.db),
              patch.object(ghn_tracking, "refresh_batch", return_value=0) as refresh):
            ghn_tracking.run_tracking_worker(stop)
        stop.wait.assert_called_once_with(15)
        self.assertEqual(refresh.call_count, 2)
        refresh.assert_any_call(self.db, self.config, stop, 0, failures={})
        refresh.assert_any_call(self.db, self.config, stop, 0, failures={}, pickups=True)
        self.db.close.assert_called_once()

    def test_carrier_actions_require_an_exact_success_for_this_shipment(self):
        for action, endpoint in (("cancel", "cancel"), ("return", "return")):
            for data in ([], [{"order_code": "OTHER", "result": True}],
                         [{"order_code": "GHN1", "result": False}], [{"order_code": "GHN1", "result": 1}]):
                response = httpx.Response(200, json={"code": 200, "data": data})
                with patch("backend.ghn.httpx.request", return_value=response) as send, self.assertRaises(HTTPException):
                    ghn.switch_status(self.config, "GHN1", action)
                self.assertEqual(send.call_count, 1)
                self.assertEqual(send.call_args.args, ("POST", ghn.GATEWAYS["staging"] + "/v2/switch-status/" + endpoint))
                self.assertEqual(send.call_args.kwargs["json"]["order_codes"], ["GHN1"])

    def test_forbidden_actions_never_reach_the_carrier(self):
        current = ghn_orders.Shipment("DHCI", 1, "GHN1", "BH-DHCI-0", "DA_LAY_HANG",
                                      "DANG_GIAO", "picked")
        with (patch.object(ghn_orders, "current_shipment", return_value=current),
              patch("backend.ghn.httpx.request") as send):
            for action in ("cancel", "redeliver", "return", "delivered", "simulate"):
                with self.assertRaises(HTTPException):
                    ghn_orders.sync(self.db, self.config, order_code="DHCI", shipment_id=1, action=action)
            send.assert_not_called()
        self.assertEqual(ghn.allowed_actions("delivery_fail"), ["return"])
        self.assertEqual(ghn.allowed_actions("waiting_to_return"), ["return"])
        self.assertEqual(ghn.allowed_actions("return"), [])
        self.assertEqual(ghn.allowed_actions("ready_to_pick"), [])
        self.assertTrue(ghn.can_cancel("ready_to_pick"))

    def test_stale_status_is_synced_before_a_manager_can_act(self):
        current = ghn_orders.Shipment("DHCI", 1, "GHN1", "BH-DHCI-0", "CHO_LAY_HANG",
                                      "DANG_CHUAN_BI", "ready_to_pick")
        with (patch.object(ghn_orders, "current_shipment", return_value=current),
              patch.object(ghn, "detail", return_value={"status":"picked","updated_date":"2026-12-15T10:00:00Z"}),
              patch.object(ghn_orders, "_record_carrier_state") as record,
              patch.object(ghn, "switch_status") as switch, self.assertRaises(HTTPException) as caught):
            ghn_orders.sync(self.db, self.config, order_code="DHCI", shipment_id=1,
                                     action="cancel", cancellation=("admin", "Hết hàng"))
        self.assertEqual(caught.exception.status_code, 409)
        switch.assert_not_called()
        record.assert_called_once_with(self.db, self.config, current, "picked", "2026-12-15T10:00:00Z")

    def test_cancel_preflight_shares_locks_and_reservation_locks_order_before_shipment(self):
        cursor = Mock()
        cursor.fetchone.return_value = ("DHCI", 1, "GHN1", "BH-DHCI-0", "CHO_LAY_HANG",
                                        "DANG_CHUAN_BI", "ready_to_pick")
        ghn_orders.current_shipment(cursor, self.config, "DHCI", 1)
        self.assertNotIn("UPDLOCK", cursor.execute.call_args.args[0])
        cursor.reset_mock()
        ghn_orders.current_shipment(cursor, self.config, "DHCI", 1, for_update=True)
        order, shipment = cursor.execute.call_args_list
        self.assertIn("DON_HANG_ONLINE WITH (UPDLOCK", order.args[0])
        self.assertNotIn("VAN_DON", order.args[0])
        self.assertEqual(order.args[1], "DHCI")
        self.assertIn("VAN_DON V WITH (UPDLOCK", shipment.args[0])

    def test_cancel_records_confirmed_status_even_when_ghn_clears_client_code(self):
        current = ghn_orders.Shipment("DHCI", 1, "GHN1", "BH-DHCI-0", "CHO_LAY_HANG",
                                      "DANG_CHUAN_BI", "ready_to_pick")
        provider = FakeGhn()
        provider.orders[current.client_code] = current.code
        self.db.cursor.return_value.fetchone.side_effect = [("COD_CHO_THU", None), (True,)]
        with (patch.object(ghn_orders, "current_shipment", return_value=current),
              patch("backend.ghn.httpx.request", provider)):
            result = ghn_orders.sync(self.db, self.config, order_code="DHCI", shipment_id=1,
                                     action="cancel", cancellation=("admin", "Hết hàng"))
        self.assertEqual(result, {"accepted": True, "updated": True, "ghn_status": "cancel"})
        self.assertEqual([(method, url.rsplit("/", 1)[1]) for method, url, *_ in provider.calls],
                         [("GET", "detail"), ("POST", "cancel"), ("GET", "detail")])
        execute = self.db.cursor.return_value.execute
        self.assertEqual(execute.call_count, 3)
        self.assertEqual(execute.call_args_list[1].args[1:], ("DHCI", "admin", "Hết hàng"))
        self.assertEqual(execute.call_args.args[1:6], ("DHCI", 1, "GHN1", "cancel", provider.updated))

    def test_lost_cancel_response_recovers_from_detail_without_sending_again(self):
        current = ghn_orders.Shipment("DHCI", 1, "GHN1", "BH-DHCI-0", "CHO_LAY_HANG",
                                      "DANG_CHUAN_BI", "ready_to_pick")
        self.db.cursor.return_value.fetchone.side_effect = [("COD_CHO_THU", None), (True,)]
        states = [{"status": status, "updated_date": "2026-12-15T10:00:00Z"}
                  for status in ("ready_to_pick", "cancel")]
        with (patch.object(ghn_orders, "current_shipment", return_value=current),
              patch.object(ghn, "detail", side_effect=states),
              patch.object(ghn, "switch_status", side_effect=HTTPException(502, "timeout")) as switch):
            result = ghn_orders.sync(self.db, self.config, order_code="DHCI", shipment_id=1,
                                     action="cancel", cancellation=("admin", "Hết hàng"))
        self.assertEqual(result, {"accepted": True, "updated": True, "ghn_status": "cancel"})
        switch.assert_called_once_with(self.config, "GHN1", "cancel")
        self.assertIn("sp_DongBoGHN", self.db.cursor.return_value.execute.call_args.args[0])

    def test_uncertain_cancel_keeps_request_until_a_later_verified_detail(self):
        current = ghn_orders.Shipment("DHCI", 1, "GHN1", "BH-DHCI-0", "CHO_LAY_HANG",
                                      "DANG_CHUAN_BI", "ready_to_pick")
        for post, lookup in (("lost", "timeout"), ("lost", "stale"), ("ack", "timeout"),
                             ("ack", "stale"), ("malformed", "stale"), ("server", "timeout")):
            with self.subTest(post=post, lookup=lookup):
                provider = FakeGhn()
                provider.orders[current.client_code] = current.code
                db = Mock()
                cursor = db.cursor.return_value
                cursor.fetchone.side_effect = [("COD_CHO_THU", None)] + (
                    [(False,)] if lookup == "stale" else []) + [(True,)]

                def delayed(method, url, **kwargs):
                    if url.endswith("/detail") and provider.status == "cancel":
                        if lookup == "timeout":
                            raise httpx.ReadTimeout("lost recovery read")
                        with patch.object(provider, "status", "ready_to_pick"):
                            return provider(method, url, **kwargs)
                    response = provider(method, url, **kwargs)
                    if url.endswith("/cancel"):
                        if post == "lost":
                            raise httpx.RemoteProtocolError("lost after delivery")
                        if post == "server":
                            return httpx.Response(502, json={"code": 502})
                        if post == "malformed":
                            return httpx.Response(200, json={"code": 200, "data": []})
                    return response

                with (patch.object(ghn_orders, "current_shipment", return_value=current),
                      patch("backend.ghn.httpx.request", side_effect=delayed) as send):
                    result = ghn_orders.sync(db, self.config, order_code="DHCI", shipment_id=1,
                                             action="cancel", cancellation=("admin", "Hết hàng"))
                    self.assertIs(result["accepted"], True if post == "ack" else None)
                    self.assertTrue(result["pending_sync"])
                    self.assertFalse(result["updated"])
                    self.assertEqual([c.args[0] for c in send.call_args_list], ["GET", "POST", "GET"])
                    self.assertNotIn("sp_BoYeuCauHuyDon", str(cursor.execute.call_args_list))
                    send.side_effect = provider
                    synced = ghn_orders.sync(db, self.config, tracking=current.code)
                    self.assertEqual(synced, {"updated": True, "ghn_status": "cancel"})
                    self.assertEqual([c.args[0] for c in send.call_args_list], ["GET", "POST", "GET", "GET"])

    def test_only_an_explicit_refusal_releases_the_cancel_request(self):
        current = ghn_orders.Shipment("DHCI", 1, "GHN1", "BH-DHCI-0", "CHO_LAY_HANG",
                                      "DANG_CHUAN_BI", "ready_to_pick")
        for response in (httpx.Response(200, json={"code": 200, "data": [{"order_code": "GHN1", "result": False}]}),
                         httpx.Response(403, json={"code": 403, "code_message": "UNAUTHORIZED"})):
            provider = FakeGhn()
            provider.orders[current.client_code] = current.code
            self.db.cursor.return_value.fetchone.return_value = ("COD_CHO_THU", None)
            with (patch.object(ghn_orders, "current_shipment", return_value=current),
                  patch("backend.ghn.httpx.request", side_effect=lambda method, url, **kw:
                        response if method == "POST" else provider(method, url, **kw)) as send,
                  self.assertRaises(HTTPException)):
                ghn_orders.sync(self.db, self.config, order_code="DHCI", shipment_id=1,
                                action="cancel", cancellation=("admin", "Hết hàng"))
            self.assertEqual(send.call_count, 2)
            self.assertIn("sp_BoYeuCauHuyDon", self.db.cursor.return_value.execute.call_args.args[0])

    def test_accepted_request_does_not_fabricate_an_event_when_detail_is_unavailable(self):
        current = ghn_orders.Shipment("DHCI", 1, "GHN1", "BH-DHCI-0", "DANG_LUU_KHO",
                                      "DANG_GIAO", "storing")
        state = {"status":"storing","updated_date":"2026-12-15T10:00:00Z"}
        with (patch.object(ghn_orders, "current_shipment", return_value=current),
              patch.object(ghn, "detail", side_effect=[state, ghn.InvalidResponse()]),
              patch.object(ghn, "switch_status") as switch):
            response = ghn_orders.sync(self.db, self.config, order_code="DHCI", shipment_id=1, action="return")
        self.assertEqual(response, {"accepted":True, "updated":False, "pending_sync":True})
        switch.assert_called_once_with(self.config, "GHN1", "return")
        self.db.cursor.return_value.execute.assert_not_called()
