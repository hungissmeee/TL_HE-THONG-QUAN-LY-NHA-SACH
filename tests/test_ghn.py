"""Contract tests for GHN quotes, two-level addresses and callbacks. No external requests."""
import io
import os
import secrets
import unittest
from decimal import Decimal
from unittest.mock import Mock, patch

import httpx
import pyodbc
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend import check_ghn, ghn
from backend.routes import storefront
from backend.routes.storefront import OrderCreate, ShippingQuoteRequest, router


def ghn_settings():
    return {
        "BOOKSTORE_GHN_ENV": "staging", "BOOKSTORE_GHN_SHOP_ID": "12345",
        "BOOKSTORE_GHN_TOKEN": secrets.token_hex(24),
        "BOOKSTORE_GHN_WEBHOOK_SECRET": secrets.token_hex(32),
    }


class FakeGhn:
    """Model the public JSON contract, including idempotent create and omitted callbacks."""
    def __init__(self, prefix="GHN"):
        self.prefix = prefix
        self.orders = {}
        self.cod_amounts = {}
        self.calls = []
        self.status = "ready_to_pick"
        self.updated = "2026-12-15T10:00:00.000Z"
        self.lose_response = False

    def __call__(self, method, url, *, headers, params, json, **kwargs):
        assert url.startswith(ghn.GATEWAYS["staging"])
        assert headers["Token"] == os.environ["BOOKSTORE_GHN_TOKEN"]
        if url.endswith("/shop/all"):
            return httpx.Response(200, json={"code": 200, "data": {"shops": [
                {"_id": 12345, "status": 1, "district_id": 1452, "ward_code": "00123"},
            ]}})
        assert headers["ShopId"] == "12345"
        self.calls.append((method, url, params, json))
        if url.endswith("/province/all"):
            data = [{"name": "Đà Nẵng", "_id": 17, "status": 1}]
        elif url.endswith("/ward/all-by-province-id"):
            assert params["province_id"] == 17
            data = [{"name": "Phường Hải Châu", "_id": 10101, "parent_id": 17, "status": 1}]
        elif url.endswith("/available-services"):
            assert method == "POST" and headers["Content-Type"] == "application/json"
            assert json["shop_id"] == 12345 and json["from_district"] == 1452
            data = [{"service_type_id": 2, "service_id": 53320}]
        elif url.endswith("/fee"):
            assert json["to_ward_id_v2"] == 10101 and json["is_new_to_address"]
            assert json["to_address_v2"].endswith("Phường Hải Châu, Đà Nẵng")
            data = {"total": 21800}
        elif url.endswith("/create"):
            assert json["to_ward_name"] == "Phường Hải Châu" and json["is_new_to_address"]
            client = json["client_order_code"]
            code = self.orders.setdefault(client, self.prefix + str(len(self.orders) + 1))
            self.cod_amounts.setdefault(code, json["cod_amount"])
            if self.lose_response:
                self.lose_response = False
                raise httpx.ReadTimeout("Simulated lost response")
            data = {"order_code": code, "total_fee": 22500}
        elif url.endswith("/detail-by-client-code"):
            assert method == "GET"
            client = params["client_order_code"]
            code = self.orders[client]
            data = {"order_code": code, "client_order_code": client, "shop_id": 12345,
                    "cod_amount": self.cod_amounts[code], "status": self.status, "updated_date": self.updated}
        elif url.endswith("/soc"):
            assert method == "GET" and params["order_code"] in self.orders.values()
            data = {"order_code": params["order_code"], "detail": {"total": 22500}}
        elif url.endswith("/detail"):
            code = params["order_code"]
            client = next(k for k, v in self.orders.items() if v == code)
            data = {"order_code": code, "client_order_code": "" if self.status == "cancel" else client, "shop_id": 12345,
                    "status": self.status, "updated_date": self.updated}
        elif url.endswith("/cancel"):
            self.status = "cancel"
            data = [{"order_code": json["order_codes"][0], "result": True}]
        else:
            raise AssertionError(url)
        return httpx.Response(200, json={"code": 200, "data": data})


class GhnTests(unittest.TestCase):
    def setUp(self):
        self.env = ghn_settings()
        self.enterContext(patch.dict(os.environ, self.env))
        self.provider = FakeGhn()
        self.enterContext(patch("backend.ghn.httpx.request", self.provider))
        self.config = ghn.require_config()
        self.cart = {"revision": "a"*64, "items": [1], "subtotal": Decimal(150000), "item_count": 1}
        self.payload = ShippingQuoteRequest(province_id=17, ward_id=10101,
            address_detail="10 Nguyễn Văn Linh", payment_method="COD", cart_revision=self.cart["revision"])

    def quote(self):
        return ghn.quote(self.config, self.payload, self.cart, "session")

    def test_concurrent_region_failures_are_shared_but_not_cached(self):
        from concurrent.futures import Future, ThreadPoolExecutor
        from threading import Event, Lock

        for status in (429, 503, "timeout"):
            with self.subTest(status=status):
                config = ghn.Config("staging", secrets.token_hex(16), 12345)
                waiting = Event()
                guard = Lock()
                followers = 0

                class ObservedFuture(Future):
                    def result(self, timeout=None):
                        nonlocal followers
                        with guard:
                            followers += 1
                            if followers == 7:
                                waiting.set()
                        return super().result(timeout=5)

                def fail(*args, **kwargs):
                    self.assertTrue(waiting.wait(5))
                    if status == "timeout":
                        raise httpx.ReadTimeout("offline")
                    return httpx.Response(status, json={"code": status})

                with patch.object(ghn, "Future", ObservedFuture), patch.object(
                    ghn.httpx, "request", side_effect=fail
                ) as provider, ThreadPoolExecutor(8) as pool:
                    jobs = [pool.submit(ghn.regions, config) for _ in range(8)]
                    errors = [job.exception(timeout=10) for job in jobs]
                    self.assertTrue(all(isinstance(e, HTTPException) for e in errors))
                    self.assertEqual(len({e.status_code for e in errors}), 1)
                    provider.assert_called_once()
                with patch.object(ghn, "request", return_value=[{"_id": 17, "name": "Lab", "status": 1}]) as retry:
                    self.assertEqual(ghn.regions(config), [{"_id": 17, "name": "Lab"}])
                    self.assertEqual(ghn.regions(config)[0]["_id"], 17)
                    retry.assert_called_once()

    def test_mixed_parcel_stacks_units_before_rounding_and_falls_back_per_field(self):
        lines = [(2, dict(weight_g=230, length_mm=142, width_mm=303, height_mm=11)),
                 (1, dict(weight_g=None, length_mm=235, width_mm=248, height_mm=5))]
        # Two books, one partially measured item and one item with no measurements.
        expected = dict(weight=1260, length=31, width=24, height=7,
                        insurance_value=150000, service_type_id=2)
        self.assertEqual(ghn.parcel(4, Decimal(150000), measured=lines), expected)
        self.assertEqual(ghn.parcel(4, Decimal(150000), measured=reversed(lines)), expected)
        offer = ghn.quote(self.config, self.payload, dict(self.cart, item_count=4), "session", measured=lines)
        self.assertEqual(ghn.verify_quote(self.config, self.checkout(offer), "session")[2], expected)
        for key, value in expected.items():
            self.assertEqual(self.provider.calls[-1][-1][key], value)

    def test_weight_and_dimension_limits_include_packaging(self):
        spec = dict(weight_g=19899, length_mm=2000, width_mm=1, height_mm=1980)
        package = ghn.parcel(1, Decimal(5000000), measured=[(1, spec)])
        self.assertEqual((package["weight"], package["height"], package["width"]), (19999, 200, 1))
        for change in (dict(weight_g=19900), dict(height_mm=1981), dict(length_mm=2001)):
            with self.subTest(change=change), self.assertRaises(HTTPException) as raised:
                ghn.quote(self.config, self.payload, self.cart, "session", measured=[(1, spec | change)])
            self.assertEqual(raised.exception.status_code, 422)
        self.assertFalse(self.provider.calls)

    def checkout(self, quote):
        return OrderCreate(**self.payload.model_dump(), shipping_method="GHN", expected_total=quote["total"],
                           receiver_name="BookHub CI", receiver_phone="0900000000", ghn_quote=quote["quote"])

    def test_cod_quote_includes_shipping_and_is_bound_to_cart_session_address_and_payment(self):
        offer = self.quote()
        self.assertEqual(offer["total"], 171800)
        self.assertEqual([c[0] for c in self.provider.calls], ["GET","GET","POST","POST","POST"])
        self.assertTrue(self.provider.calls[2][1].endswith("/available-services"))
        self.assertEqual(self.provider.calls[2][-1]["to_address_v2"], self.provider.calls[3][-1]["to_address_v2"])
        self.assertEqual(self.provider.calls[-1][-1]["cod_value"], offer["total"])
        order = self.checkout(offer)
        self.assertEqual(ghn.verify_quote(self.config, order, "session")[0], 21800)
        with self.assertRaises(HTTPException):
            ghn.verify_quote(self.config, order, "other-session")
        for field, value in (("address_detail", "Địa chỉ khác"), ("cart_revision", "b"*64),
                             ("payment_method", "VNPAY"), ("ward_id", 10102),
                             ("ghn_quote", offer["quote"].replace("21800", "500"))):
            with self.subTest(field=field), self.assertRaises(HTTPException):
                ghn.verify_quote(self.config, order.model_copy(update={field:value}), "session")
        self.assertNotIn("expires_at", offer)
        with patch("backend.ghn.time.time", return_value=4102444800):
            self.assertEqual(ghn.verify_quote(self.config, order, "session")[0], 21800)
        with patch.dict(os.environ, BOOKSTORE_GHN_SHOP_ID="54321"), self.assertRaises(HTTPException):
            ghn.verify_quote(ghn.require_config(), order, "session")

    def test_prepaid_order_does_not_collect_shipping_twice(self):
        self.payload.payment_method = "VNPAY"
        self.quote()
        self.assertEqual(self.provider.calls[-1][-1]["cod_value"], 0)
        ghn.create(self.config, "BH-CI", {"to_ward_name":"Phường Hải Châu"}, ghn.parcel(1, Decimal(150000)), 0)
        body = self.provider.calls[-1][-1]
        self.assertEqual(body["payment_type_id"], 1)
        self.assertEqual(body["cod_amount"], 0)
        self.assertNotIn("to_district_name", body)
        self.assertEqual(ghn.detail(self.config, "GHN1", "BH-CI")["status"], "ready_to_pick")
        self.assertEqual(self.provider.calls[-1][0], "GET")
        with self.assertRaises(HTTPException):
            ghn.detail(self.config, "GHN1", "BH-OTHER")

    def test_only_cancel_can_omit_client_code_and_must_match_tracking_and_shop(self):
        cancelled = {"order_code": "GHN1", "shop_id": self.config.shop_id, "status": "cancel"}
        for extra in ({}, {"client_order_code": None}, {"client_order_code": ""}, {"client_order_code": "BH-CI"}):
            with self.subTest(extra=extra), patch.object(ghn, "request", return_value={**cancelled, **extra}):
                self.assertEqual(ghn.detail(self.config, "GHN1", "BH-CI")["status"], "cancel")
        for change in ({"order_code": "OTHER"}, {"shop_id": 54321}, {"client_order_code": "BH-OTHER"},
                       {"client_order_code": False}, {"client_order_code": 0}, {"client_order_code": []},
                       {"status": "ready_to_pick", "client_order_code": ""}, {"status": "delivered"},
                       {"status": "returned", "client_order_code": None}):
            with (self.subTest(change=change), patch.object(ghn, "request", return_value={**cancelled, **change}),
                  self.assertRaises(ghn.InvalidResponse)):
                ghn.detail(self.config, "GHN1", "BH-CI")

    def test_disabled_if_incomplete_or_unknown_environment(self):
        for field in ("BOOKSTORE_GHN_SHOP_ID", "BOOKSTORE_GHN_TOKEN", "BOOKSTORE_GHN_ENV"):
            with patch.dict(os.environ, {field:""}):
                self.assertIsNone(ghn.configured())
                self.assertEqual(ghn.read_config()[1], [field])

    def test_local_check_uses_shop_database_and_does_not_call_the_carrier(self):
        with patch.object(check_ghn, "connect_online_database") as connect:
            db = connect.return_value
            cursor = db.cursor.return_value
            cursor.fetchone.side_effect = [(1, 2, 3, 4), (1,) * 9, (4,) * 7, ("staging",)]
            self.assertEqual(check_ghn.problems(), [])
            db.close.assert_called_once()
            cursor.close.assert_called_once()
            db.commit.assert_not_called()
            cursor.fetchone.side_effect = [(1, 2, 3, 4), (1,) * 9, (4,) * 7, ("production",)]
            self.assertIn("BOOKSTORE_GHN_ENV", check_ghn.problems()[0])
            cursor.fetchone.side_effect = [(1, 2, 3, 4), (1,) * 6 + (None,), (4,) * 7]
            self.assertIn("SAN_PHAM", check_ghn.problems()[0])
            cursor.fetchone.side_effect = [(1, 2, 3, 4), (1,) * 7 + (0,), (4,) * 7]
            self.assertIn("chat toàn hệ thống", check_ghn.problems()[0])
            cursor.fetchone.side_effect = [(1, 2, 3, 4), (1,) * 8 + (0,), (4,) * 7]
            self.assertIn("CK_DH_ONLINE_CHU_SO_HUU", check_ghn.problems()[0])
            cursor.fetchone.side_effect = [(1, 2, 3, 4), (1, 0, 1, None, None, 1, 1), (None,) * 7]
            self.assertIn("script.sql", check_ghn.problems()[0])
        self.assertFalse(self.provider.calls)

    def test_local_check_reports_both_blockers_without_printing_values(self):
        with (patch.dict(os.environ, {"BOOKSTORE_GHN_SHOP_ID": "invalid-shop"}),
              patch.object(check_ghn, "connect_online_database", side_effect=pyodbc.Error("private-data"))):
            errors = " ".join(check_ghn.problems())
        self.assertIn("BOOKSTORE_GHN_SHOP_ID", errors)
        self.assertIn("SQL Server", errors)
        for secret in ("invalid-shop", "private-data", self.config.token, self.config.webhook_secret):
            self.assertNotIn(secret, errors)
        self.assertFalse(self.provider.calls)

    def test_api_check_verifies_service_for_the_selected_shop_before_quoting_cod(self):
        def ok(data):
            return httpx.Response(200, json={"code": 200, "data": data})

        pages = [
            ok({"shops": [{"_id": 2, "client_id": 12345, "address": "private"}], "last_offset": 27}),
            ok({"shops": [{"_id": 12345, "status": 1, "district_id": 1452, "phone": "private"}]}),
            ok([{"name": "Hồ Chí Minh", "_id": 1000001, "status": 1}]),
            ok([{"name": "Phường Vũng Tàu", "_id": 1003646, "parent_id": 1000001, "status": 1}]),
            ok([{"service_id": 53320, "service_type_id": 2}]),
            ok({"total": 20900}), ok({"total": 20900}),
        ]
        with (patch.object(check_ghn, "problems", return_value=[]),
              patch("backend.ghn.httpx.request", side_effect=pages) as send,
              patch("sys.stdout", new_callable=io.StringIO) as output):
            self.assertEqual(check_ghn.main([]), 0)
            send.assert_not_called()
            self.assertEqual(check_ghn.main(["--api"]), 0)
        calls = send.call_args_list
        self.assertEqual([call.args[1].split("/")[-1] for call in calls],
                         ["all", "all", "all", "all-by-province-id", "available-services", "fee", "fee"])
        self.assertNotIn("ShopId", calls[0].kwargs["headers"])
        self.assertEqual(calls[1].kwargs["params"]["offset"], 27)
        self.assertEqual(calls[2].kwargs["headers"]["ShopId"], "12345")
        service_request = calls[4].kwargs["json"]
        self.assertEqual(service_request["from_district"], 1452)
        self.assertEqual(service_request["shop_id"], 12345)
        self.assertEqual(service_request["to_address_v2"], calls[-1].kwargs["json"]["to_address_v2"])
        self.assertEqual(service_request["to_address_v2"], "15 Thùy Vân, Phường Vũng Tàu, Hồ Chí Minh")
        self.assertNotIn("from_district", calls[-1].kwargs["json"])
        self.assertEqual(calls[-1].kwargs["json"]["service_type_id"], 2)
        self.assertNotIn("service_id", calls[-1].kwargs["json"])
        self.assertEqual(calls[-1].kwargs["json"]["to_ward_id_v2"], 1003646)
        self.assertEqual(calls[-1].kwargs["json"]["cod_value"], 170900)
        self.assertIn("20900", output.getvalue())
        for value in ("private", self.config.token, self.config.webhook_secret):
            self.assertNotIn(value, output.getvalue())

    def test_service_probe_does_not_hide_a_successful_fee(self):
        with (patch.object(check_ghn, "check_shop", return_value={"district_id": 1452}),
              patch("backend.ghn.destination", return_value=("City", "Ward", {})),
              patch("backend.ghn.request", return_value=[{"service_type_id": 5}]) as send,
              patch("backend.ghn.calculate_fee", return_value=20900),
              patch("sys.stdout", new_callable=io.StringIO) as output):
            self.assertTrue(check_ghn.check_api(self.config))
        self.assertIn("chưa liệt kê dịch vụ hàng nhẹ", output.getvalue())
        self.assertIn("20900", output.getvalue())
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], ghn.SERVICES_PATH)

    def test_shop_info_error_identifies_pickup_fields_without_showing_values(self):
        shop = {"_id": 12345, "name": "private", "phone": "private", "address": " ",
                "district_id": 1452, "ward_code": "0", "status": 1}
        replies = [
            httpx.Response(200, json={"code": 200, "data": {"shops": [shop]}}),
            httpx.Response(400, json={"code": 400, "code_message": "USER_ERR_COMMON"}),
            httpx.Response(400, json={"code": 400, "code_message": "SHOP_INFO_ERROR",
                                      "message": self.config.token, "code_message_value": "private"}),
        ]
        with (patch.object(check_ghn, "problems", return_value=[]),
              patch("backend.ghn.httpx.request", side_effect=replies) as send,
              patch("backend.ghn.destination", return_value=("City", "Ward", {})),
              patch("sys.stdout", new_callable=io.StringIO) as output):
            self.assertEqual(check_ghn.main(["--api"]), 1)
        self.assertEqual(send.call_count, 3)
        self.assertNotIn("from_ward_code", send.call_args.kwargs["json"])
        for part in ("address, ward_code", "HTTP 400 | code_message = SHOP_INFO_ERROR", "địa chỉ lấy hàng"):
            self.assertIn(part, output.getvalue())
        for value in ("private", self.config.token, "12345", "1452"):
            self.assertNotIn(value, output.getvalue())

    def test_machine_error_codes_are_local_and_free_form_details_stay_private(self):
        for reason in ("OTHER_GHN_CODE", "private " + self.config.token, None):
            response = httpx.Response(400, json={"code": 400, "code_message": reason,
                                                  "message": "private", "code_message_value": "private"})
            with (patch("backend.ghn.httpx.request", return_value=response),
                  self.assertRaises(ghn.RejectedRequest) as error):
                ghn.request(self.config, ghn.FEE_PATH, body={})
            self.assertEqual(error.exception.ghn_code, "OTHER_GHN_CODE" if reason == "OTHER_GHN_CODE" else None)
            self.assertNotIn("OTHER_GHN_CODE", error.exception.detail)
            self.assertNotIn("private", error.exception.detail)

    def test_staging_service_error_allows_a_quote_only_with_a_valid_ghn_fee(self):
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[storefront.get_online_db] = lambda: Mock()
        app.dependency_overrides[storefront.require_store_mutation] = lambda: {"session_id": "guest"}
        cart = dict(self.cart, items=[dict(product_code="BOOK", quantity=1, unit_price=150000)])
        location = ghn.Location(17, 10101, "Đà Nẵng", "Phường Hải Châu")
        error = httpx.Response(400, json={"code": 400, "code_message": "SERVER_ERR_COMMON",
                                         "message": "private " + self.config.token})
        ok = httpx.Response(200, json={"code": 200, "data": {"total": 21800}})
        invalid = httpx.Response(200, json={"code": 200, "data": {}})
        with (TestClient(app) as client,
              patch.object(storefront.ghn_orders, "installed", return_value=True),
              patch.object(storefront.ghn_orders, "require_location_storage"),
              patch.object(storefront.internal_shipping, "active_fee", return_value=None),
              patch.object(storefront.ghn_orders, "measured_items", return_value=[]),
              patch.object(storefront, "_ensure_cart", return_value=1),
              patch.object(storefront.storefront_catalog, "cart_payload", return_value=cart),
              patch.object(ghn, "selected_location", return_value=location),
              patch.object(ghn, "_pickup_codes", return_value={"from_district_id": 1452})):
            for replies, status in (([ok, ok], 200), ([error], 502), ([invalid], 502)):
                with (self.subTest(replies=replies),
                      self.assertLogs("bookstore.ghn", level="WARNING") as logs,
                      patch("backend.ghn.httpx.request", side_effect=[error, *replies]) as send):
                    result = client.post("/api/v1/storefront/shipping/ghn/quote", json=self.payload.model_dump())
                    self.assertEqual(result.status_code, status, result.text)
                    self.assertIn("SERVER_ERR_COMMON", logs.output[0])
                    self.assertIn("thử tính phí trực tiếp", logs.output[0])
                    for value in ("private", self.config.token, self.payload.address_detail):
                        self.assertNotIn(value, " ".join(logs.output))
                    lookup, *fees = send.call_args_list
                    self.assertTrue(lookup.args[1].endswith(ghn.SERVICES_PATH))
                    self.assertEqual(len(fees), len(replies))
                    for call in fees:
                        self.assertTrue(call.args[1].endswith(ghn.FEE_PATH))
                        body = call.kwargs["json"]
                        self.assertEqual(body["service_type_id"], 2)
                        self.assertEqual(body["to_address_v2"], lookup.kwargs["json"]["to_address_v2"])
                        self.assertEqual(body["to_ward_id_v2"], self.payload.ward_id)
                    if status == 200:
                        offer = result.json()
                        self.assertEqual([c.kwargs["json"]["cod_value"] for c in fees], [150000, 171800])
                        self.assertEqual((offer["shipping_fee"], offer["total"]), (21800, 171800))
                        session = storefront.hash_session_key("guest")
                        self.assertEqual(ghn.verify_quote(self.config, self.checkout(offer), session)[0], 21800)
                    else:
                        self.assertNotIn("quote", result.json())
                        self.assertNotIn("preview_ticket", result.text)
                    self.assertNotIn("private", result.text)

    def test_service_lookup_rejections_still_stop_before_fees(self):
        location = ghn.Location(17, 10101, "Đà Nẵng", "Phường Hải Châu")
        for env, status, code, reason in (
            ("production", 400, 400, "SERVER_ERR_COMMON"),
            ("staging", 500, 500, "SERVER_ERR_COMMON"),
            ("staging", 400, 429, "SERVER_ERR_COMMON"),
            ("staging", 400, 403, "SERVER_ERR_COMMON"),
            ("staging", 400, 400, "CLIENT_NOT_OWNER_OF_SHOP"),
            ("staging", 400, 400, "ROUTE_NOT_FOUND_SERVICE"),
            ("staging", 400, 400, "USER_ERR_COMMON"),
        ):
            config = ghn.Config(env, self.config.token, self.config.shop_id)
            response = httpx.Response(status, json={"code": code, "code_message": reason})
            with (self.subTest(env=env, status=status, code=code, reason=reason),
                  patch("backend.ghn.httpx.request", return_value=response) as send):
                with self.assertRaises(ghn.RejectedRequest):
                    ghn.choose_service(config, 1452, location, self.payload.address_detail, 2)
                send.assert_called_once()

    def test_web_quote_reports_provider_code_and_stale_settings_only_to_the_backend(self):
        saved = dict(self.env, BOOKSTORE_GHN_SHOP_ID="56789", BOOKSTORE_GHN_TOKEN="other-private-token")
        response = httpx.Response(400, json={"code": 400, "code_message": "TEST_GHN_REJECTION",
                                            "message": self.payload.address_detail, "code_message_value": "private"})
        with (patch("backend.ghn.selected_location", return_value=ghn.Location(17, 10101, "City", "Ward")),
              patch("backend.ghn._pickup_codes", return_value={"from_district_id": 1452}),
              patch("backend.ghn.service_types", return_value={2}),
              patch("backend.ghn.dotenv_values", return_value=saved),
              patch("backend.ghn.httpx.request", return_value=response) as send,
              self.assertLogs("bookstore.ghn", level="WARNING") as logs,
              self.assertRaises(ghn.RejectedRequest) as failure):
            self.quote()
        send.assert_called_once()
        self.assertEqual(send.call_args.kwargs["headers"]["ShopId"], str(self.config.shop_id))
        self.assertEqual(failure.exception.status_code, 502)
        message = logs.output[0]
        for text in ("TEST_GHN_REJECTION", "BOOKSTORE_GHN_SHOP_ID", "BOOKSTORE_GHN_TOKEN"):
            self.assertIn(text, message)
            self.assertNotIn(text, failure.exception.detail)
        self.assertIn("tính phí | HTTP 400", message)
        for value in ("private", self.config.token, str(self.config.shop_id), "56789",
                      self.payload.address_detail, self.config.webhook_secret):
            self.assertNotIn(value, message)

    def test_web_quote_identifies_lookup_errors_even_if_env_is_unreadable(self):
        response = httpx.Response(403, json={"code": 403, "code_message": "private data"})
        with (patch("backend.ghn.dotenv_values", side_effect=PermissionError("private")),
              patch("backend.ghn.httpx.request", return_value=response),
              self.assertLogs("bookstore.ghn", level="WARNING") as logs,
              self.assertRaises(ghn.RejectedRequest) as failure):
            self.quote()
        self.assertIn("tra tỉnh/thành | HTTP 403", logs.output[0])
        self.assertIn("không đọc được .env", logs.output[0])
        self.assertNotIn("private", logs.output[0])
        self.assertEqual(failure.exception.status_code, 502)

    def test_list_shops_needs_only_a_token_and_shows_active_shop_ids_locally(self):
        response = httpx.Response(200, json={"code": 200, "data": {"shops": [
            {"_id": 42, "client_id": 99999, "status": 1, "address": "private"},
            {"_id": 78, "status": 2}, {"_id": "43", "status": "1"},
        ]}})
        with (patch.dict(os.environ, {"BOOKSTORE_GHN_SHOP_ID": ""}),
              patch.object(check_ghn, "connect_online_database") as sql,
              patch("backend.ghn.httpx.request", return_value=response) as send,
              patch("sys.stdout", new_callable=io.StringIO) as output):
            self.assertIsNone(ghn.configured())
            self.assertEqual(check_ghn.main(["--shops"]), 0)
            self.assertIsNone(ghn.configured())
        sql.assert_not_called()
        send.assert_called_once()
        self.assertEqual(send.call_args.args, ("GET", ghn.GATEWAYS["staging"] + "/v2/shop/all"))
        self.assertNotIn("ShopId", send.call_args.kwargs["headers"])
        self.assertEqual([s for s in output.getvalue().splitlines() if s.startswith("BOOKSTORE_")],
                         ["BOOKSTORE_GHN_SHOP_ID=42", "BOOKSTORE_GHN_SHOP_ID=43"])
        for value in ("99999", "private", self.config.token):
            self.assertNotIn(value, output.getvalue())

    def test_empty_directory_does_not_invent_or_create_a_shop(self):
        response = httpx.Response(200, json={"code": 200, "data": {"shops": None}})
        with (patch("backend.ghn.httpx.request", return_value=response) as send,
              patch("sys.stdout", new_callable=io.StringIO) as output):
            self.assertEqual(check_ghn.main(["--shops"]), 1)
        self.assertIn("danh sách cửa hàng trống", output.getvalue())
        self.assertNotIn("BOOKSTORE_GHN_SHOP_ID=", output.getvalue())
        send.assert_called_once()

    def test_missing_shop_directory_does_not_hide_a_fee_rejection(self):
        for data in (None, [], {"shops": None}, {"shops": []}, {"unexpected": "private"}):
            replies = [
                httpx.Response(200, json={"code": 200, "data": data}),
                httpx.Response(400, json={"code": 400, "code_message": "CLIENT_NOT_OWNER_OF_SHOP"}),
            ]
            with (self.subTest(data=data), patch.object(check_ghn, "problems", return_value=[]),
                  patch("backend.ghn.httpx.request", side_effect=replies) as send,
                  patch("backend.ghn.destination", return_value=("City", "Ward", {})),
                  patch("sys.stdout", new_callable=io.StringIO) as output):
                self.assertEqual(check_ghn.main(["--api"]), 1)
            self.assertEqual(send.call_count, 2)
            self.assertTrue(send.call_args.args[1].endswith("/fee"))
            self.assertIn("CLIENT_NOT_OWNER_OF_SHOP", output.getvalue())
            self.assertNotIn("private", output.getvalue())

    def test_shop_check_accepts_a_direct_list_but_not_client_ids(self):
        shop = {"_id": "12345", "status": "1"}
        with patch("backend.ghn.httpx.request", return_value=httpx.Response(200, json={"code": 200, "data": [shop]})):
            check_ghn.check_shop(self.config)
        with (patch("backend.ghn.request", side_effect=[
                {"shops": [{"_id": 1, "client_id": 12345}], "last_offset": 10}, {"shops": None}]),
              self.assertRaisesRegex(check_ghn.SetupError, "mã khách hàng")):
            check_ghn.check_shop(self.config)

    def test_shop_check_rejects_wrong_or_inactive_shop_before_fee(self):
        for shop in ({"_id": 99, "client_id": 12345, "status": 1}, {"_id": 12345, "status": 2}):
            with (patch("backend.ghn.request", return_value={"shops": [shop]}) as send,
                  self.assertRaises(check_ghn.SetupError)):
                check_ghn.check_shop(self.config)
            send.assert_called_once()

    def test_ghn_rejections_identify_the_operation_without_leaking_raw_errors(self):
        for status, reason, expected, api_status in (
            (401, "private", "xác thực", 502),
            (400, "CLIENT_NOT_OWNER_OF_SHOP", "Shop ID", 502),
            (400, "SHOP_INFO_ERROR", "thông tin cửa hàng", 503),
            (400, "WARD_IS_INVALID", "phường/xã", 422),
            (400, "ROUTE_NOT_FOUND_SERVICE", "tuyến", 422),
            (400, "SERVICE_NOT_FOUND_CONFIG_FEE", "bảng giá", 503),
            (400, "USER_ERR_COMMON", "dữ liệu", 502),
            (429, "", "giới hạn", 503),
            (500, "SERVER_ERROR_COMMON", "Máy chủ", 502),
            (400, "private", "HTTP 400", 502),
        ):
            response = httpx.Response(status, json={"code": status, "code_message": reason,
                                                     "message": "private " + self.config.token})
            with (self.subTest(status=status, reason=reason),
                  patch("backend.ghn.httpx.request", return_value=response),
                  self.assertRaises(HTTPException) as error):
                ghn.request(self.config, "/v2/shipping-order/fee", body={})
            self.assertEqual(error.exception.status_code, api_status)
            self.assertIn("tính phí", error.exception.detail)
            self.assertIn(expected, error.exception.detail)
            self.assertNotIn("private", error.exception.detail)
            self.assertNotIn(self.config.token, error.exception.detail)

    def test_transient_fee_failure_retries_the_same_cod_only(self):
        ok = httpx.Response(200, json={"code": 200, "data": {"total": 21800}})
        for failure in (httpx.ReadTimeout, httpx.ConnectTimeout, httpx.RemoteProtocolError, httpx.ReadError):
            with (self.subTest(failure=failure), patch("backend.ghn.time.sleep"),
                  patch("backend.ghn.httpx.request", side_effect=[ok, failure("private"), ok]) as send,
                  self.assertLogs("bookstore.ghn", level="WARNING") as logs):
                total = ghn.calculate_fee(self.config, {"to_address_v2": "private"}, {}, 150000, "COD")
            self.assertEqual(total, 21800)
            self.assertEqual([call.kwargs["json"]["cod_value"] for call in send.call_args_list],
                             [150000, 171800, 171800])
            self.assertEqual(send.call_args.kwargs["timeout"].read, 20)
            self.assertIn(failure.__name__, logs.output[0])
            self.assertNotIn("private", logs.output[0])
            self.assertNotIn(self.config.token, logs.output[0])

    def test_one_retry_shared_between_cod_rounds_and_timeout_is_reported(self):
        ok = httpx.Response(200, json={"code": 200, "data": {"total": 21800}})
        replies = [httpx.ReadTimeout("private"), ok, httpx.ReadTimeout("private")]
        with (patch("backend.ghn.httpx.request", side_effect=replies) as send,
              patch("backend.ghn.time.sleep"), self.assertLogs("bookstore.ghn"),
              self.assertRaises(HTTPException) as error):
            ghn.calculate_fee(self.config, {}, {}, 150000, "COD")
        self.assertEqual(error.exception.status_code, 504)
        self.assertEqual(send.call_count, 3)
        self.assertNotIn("private", error.exception.detail)

    def test_fee_budget_limits_read_time_and_stops_after_deadline(self):
        budget = ghn.FeeBudget(deadline=45)
        with patch("backend.ghn.time.monotonic", return_value=42):
            self.assertEqual(budget.timeout().read, 3)
        with patch("backend.ghn.time.monotonic", return_value=45), self.assertRaises(HTTPException) as error:
            ghn.request(self.config, ghn.FEE_PATH, body={}, budget=budget)
        self.assertEqual(error.exception.status_code, 504)
        self.assertFalse(self.provider.calls)

    def test_create_after_provider_acceptance_is_reconciled_by_client_code(self):
        for status in (429, 503, None):
            with self.subTest(status=status):
                provider = FakeGhn()
                provider.lose_response = status is None
                body = {"client_order_code": "LAB-01", "cod_amount": 150000,
                        "to_ward_name": "Phường Hải Châu", "is_new_to_address": True}

                def accepted(method, url, **kwargs):
                    reply = provider(method, url, **kwargs)
                    if method == "POST":
                        return httpx.Response(status, json={"code": status})
                    return reply

                with patch("backend.ghn.httpx.request", side_effect=accepted):
                    with self.assertLogs("bookstore.ghn"), self.assertRaises(HTTPException):
                        ghn.create_body(self.config, body)
                    detail = ghn.detail_by_client_code(self.config, "LAB-01", 150000)
                self.assertEqual(detail["order_code"], provider.orders["LAB-01"])
                self.assertEqual([call[0] for call in provider.calls], ["POST", "GET"])

    def test_does_not_replay_mutations_or_provider_rejections(self):
        for path in ("/v2/shipping-order/create", "/v2/switch-status/cancel",
                     "/v2/switch-status/return"):
            with (self.subTest(path=path), patch("backend.ghn.httpx.request", side_effect=httpx.ReadTimeout("private")) as send,
                  self.assertLogs("bookstore.ghn"), self.assertRaises(HTTPException) as error):
                ghn.request(self.config, path, body={})
            send.assert_called_once()
            self.assertEqual(error.exception.status_code, 502)
        for status in (400, 401, 429, 502):
            rejected = httpx.Response(status, json={"code": status})
            with (self.subTest(status=status), patch("backend.ghn.httpx.request", return_value=rejected) as send,
                  self.assertRaises(HTTPException)):
                ghn.calculate_fee(self.config, {}, {}, 150000, "COD")
            send.assert_called_once()

    def test_catalog_strips_only_outer_whitespace_before_quoting(self):
        replies = [
            [{"_id": 17, "name": " Đà Nẵng ", "status": 1}],
            [{"_id": 10101, "name": "Phường Hải Châu  ", "parent_id": 17, "status": 1}],
        ]
        with patch("backend.ghn.request", side_effect=replies):
            location = ghn.selected_location(self.config, 17, 10101)
        self.assertEqual((location.province, location.ward), ("Đà Nẵng", "Phường Hải Châu"))
        self.assertEqual(location.route("10 Nguyễn Văn Linh")["to_address_v2"],
                         "10 Nguyễn Văn Linh, Phường Hải Châu, Đà Nẵng")

    def test_catalog_rejects_empty_or_unstorable_names(self):
        for name in ("   ", "A" * 99 + "\U00020000", "\ud800"):
            with self.subTest(name=name), patch("backend.ghn.request", return_value=[
                {"_id": 17, "name": name, "status": 1}
            ]):
                with self.assertRaises(ghn.InvalidResponse):
                    ghn.regions(self.config)

    def test_never_guess_ambiguous_or_inactive_wards(self):
        rows = [{"name": "Phường A", "_id": 1}, {"name": "Phường A", "_id": 2}]
        with self.assertRaises(HTTPException):
            ghn._match(rows, "Phường A")
        with self.assertRaises(HTTPException):
            ghn._match(rows, "Xã A")
        with patch("backend.ghn.request", return_value=[dict(rows[0], status=2, parent_id=17)]):
            with self.assertRaises(ghn.InvalidResponse):
                ghn._catalog(self.config, 17, 0)

    def test_send_ward_retries_same_parcel_with_actual_pickup_for_all_cod_rounds(self):
        route = {"is_new_to_address": True, "to_ward_id_v2": 10101, "to_address_v2": "private"}
        package = ghn.parcel(1, Decimal("150000"))
        def ok(data):
            return httpx.Response(200, json={"code": 200, "data": data})

        replies = [
            httpx.Response(400, json={"code": 400, "code_message": "SEND_WARD_IS_INVALID"}),
            ok({"shops": [{"_id": 131, "status": 1, "district_id": 9999, "ward_code": "123"}], "last_offset": 10}),
            ok({"shops": [{"_id": 12345, "status": 1, "district_id": 1452, "ward_code": "00123"}]}),
            ok({"total": 21800}), ok({"total": 21800}),
        ]
        with patch("backend.ghn.httpx.request", side_effect=replies) as send:
            self.assertEqual(ghn.calculate_fee(self.config, route, package, 150000, "COD"), 21800)
        calls = send.call_args_list
        self.assertEqual([c.args[0] for c in calls], ["POST", "GET", "GET", "POST", "POST"])
        self.assertNotIn("ShopId", calls[1].kwargs["headers"])
        self.assertEqual(calls[2].kwargs["params"]["offset"], 10)
        self.assertNotIn("from_district_id", route)
        self.assertEqual(calls[0].kwargs["json"], {**route, **package, "cod_value": 150000})
        for call, cod in zip(calls[3:], (150000, 171800)):
            self.assertEqual(call.kwargs["headers"]["ShopId"], "12345")
            self.assertEqual(call.kwargs["json"], {**route, **package, "cod_value": cod,
                             "is_new_from_address": False, "from_district_id": 1452, "from_ward_code": "00123"})

    def test_send_ward_repeated_rejection_stops_without_a_quote_or_further_retries(self):
        reject = httpx.Response(400, json={"code": 400, "code_message": "SEND_WARD_IS_INVALID"})
        shop = {"_id": 12345, "status": 1, "district_id": 1452, "ward_code": "00123"}
        for change, status in (({}, 422), ({"_id": 999}, 503), ({"status": 2}, 503),
                               ({"ward_code": ""}, 503), ({"district_id": 0}, 503)):
            directory = httpx.Response(200, json={"code": 200, "data": {"shops": [{**shop, **change}]}})
            with (self.subTest(change=change),
                  patch("backend.ghn.httpx.request", side_effect=[reject, directory, reject]) as send,
                  self.assertRaises(HTTPException) as failure):
                ghn.calculate_fee(self.config, {}, {}, 150000, "VNPAY")
            self.assertEqual(failure.exception.status_code, status)
            self.assertEqual(send.call_count, 2 if change else 3)
            if not change:
                self.assertIn("phường/xã", failure.exception.detail)
                self.assertEqual(send.call_args.kwargs["json"]["cod_value"], 0)

    def test_full_street_address_uses_each_ghn_region_only_once(self):
        expected = "10 Nguyễn Văn Linh, căn 3, Phường Hải Châu, Đà Nẵng"
        for ending in ("", ",  ", ", Phường Hải Châu", ", phường Hải Châu, TP. Đà Nẵng",
                       ", Phường Hải Châu, Thành phố Đà Nẵng", ", Đà Nẵng"):
            with self.subTest(ending=ending):
                self.payload.address_detail = "10 Nguyễn   Văn Linh, căn 3" + ending
                offer = self.quote()
                self.assertEqual(self.provider.calls[-1][-1]["to_address_v2"], expected)
                self.assertEqual(offer["total"], 171800)

    def test_only_remove_matching_region_components_and_require_street_detail(self):
        self.assertEqual(ghn.delivery_address("Thôn A, Xã Hải Châu", "Phường Hải Châu", "Đà Nẵng"),
                         "Thôn A, Xã Hải Châu, Phường Hải Châu, Đà Nẵng")
        for detail in (", ,", "Phường Hải Châu", "Phường Hải Châu, Đà Nẵng"):
            with self.subTest(detail=detail), self.assertRaises(HTTPException) as failure:
                self.payload.address_detail = detail
                self.quote()
            self.assertEqual(failure.exception.status_code, 422)
        self.assertFalse(any(call[1].endswith("/fee") for call in self.provider.calls))

    def test_stale_cart_and_oversized_parcels_do_not_call_provider(self):
        for update in ({"item_count": 80}, {"subtotal": Decimal(5_000_001)}, {"revision":"b"*64}):
            with patch.dict(self.cart, update), self.assertRaises(HTTPException):
                self.quote()
        self.assertFalse(self.provider.calls)

    def test_checkout_needs_ghn_for_both_payment_methods(self):
        for payment in ("COD", "VNPAY"):
            self.payload.payment_method = payment
            valid = self.checkout(self.quote()).model_dump()
            for field in ("ghn_quote", "cart_revision", "expected_total"):
                with self.subTest(payment=payment, missing=field), self.assertRaises(ValueError):
                    OrderCreate(**{k:v for k,v in valid.items() if k != field})

    def test_invalid_method_pair_is_rejected(self):
        order = self.checkout(self.quote())
        for update in ({"ghn_quote":None}, {"shipping_method":"UNKNOWN"}, {"expected_total":None}):
            with self.assertRaises(ValueError):
                OrderCreate(**{**order.model_dump(), **update})
        with self.assertRaises(HTTPException) as exc:
            ghn.verify_quote(self.config, order.model_copy(update={"shipping_method":"INTERNAL"}), "session")
        self.assertEqual(exc.exception.status_code, 422)

    def test_internal_quotes_are_bound_to_the_active_rate_and_method(self):
        for payment in ("COD", "VNPAY"):
            self.payload.payment_method = payment
            regular = self.checkout(self.quote())
            self.provider.calls.clear()
            with patch.object(ghn, "request", side_effect=AssertionError("Only cached regions expected")):
                offer = ghn.quote(self.config, self.payload, self.cart, "session", internal_fee=25000)
            self.assertEqual(offer["total"], 175000)
            order = self.checkout(offer).model_copy(update={"shipping_method":offer["shipping_method"]})
            self.assertEqual(ghn.verify_quote(self.config, order, "session", internal_fee=25000)[0], 25000)
            for checkout, rate in ((order, None), (order, 30000), (regular, 25000),
                                   (order.model_copy(update={"shipping_method":"GHN"}), 25000),
                                   (order.model_copy(update={"ward_id":99999}), 25000)):
                with self.assertRaises(HTTPException):
                    ghn.verify_quote(self.config, checkout, "session", internal_fee=rate)

    def test_provider_error_and_failed_cancellation_are_not_accepted(self):
        with patch("backend.ghn.request", return_value=[{"order_code":"ABC", "result":False}]):
            with self.assertRaises(HTTPException) as exc:
                ghn.switch_status(self.config, "ABC", "cancel")
            self.assertEqual(exc.exception.status_code, 409)
        for response in (httpx.Response(500, text="private"), httpx.Response(200, json={"code":400,"message":"private"}),
                         httpx.Response(200, json={"code":200,"data":None})):
            with patch("backend.ghn.httpx.request", return_value=response), self.assertRaises(HTTPException) as exc:
                ghn.detail(self.config, "A", "B")
            self.assertNotIn("private", exc.exception.detail)

    def test_callback_requires_configured_header_before_database_access(self):
        app = FastAPI()
        app.include_router(router)
        with TestClient(app) as client:
            result = client.post("/api/v1/storefront/shipping/ghn/webhook",
                                 json={"ShopID":12345, "OrderCode":"CI", "Status":"delivered"})
            self.assertEqual(result.status_code, 403)
            self.assertFalse(self.provider.calls)
