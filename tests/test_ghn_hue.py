"""Contract tests for GHN v3 selection and two-level delivery in Huế."""
import io
import json
import os
import unittest
from decimal import Decimal
from unittest.mock import Mock, patch

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend import check_ghn, ghn
from backend.routes.storefront import AddressWrite, OrderCreate, ShippingQuoteRequest, _address_to_save, router
from tests.test_ghn import ghn_settings


class HueGhn:
    """Simulate a rejected urban route and working routes in the same city."""
    def __init__(self):
        self.fees = []
        self.shipments = []
        self.queries = []
        self.reject = True
        self.rejected_wards = {321}
        self.extra_wards = []
        self.previews = []
        self.reject_preview = False
        self.accept_fee_text = None
        self.accept_preview_text = None
        self.pickup_lookups = 0
        self.services = []

    def __call__(self, method, url, *, params, json, headers, **kwargs):
        if "/master-data/" in url:
            assert method == "GET" and headers["ShopId"] == "12345"
            assert headers["Token"] == os.environ["BOOKSTORE_GHN_TOKEN"]
            self.queries.append(params)
        if url.endswith("/v3/master-data/province/all"):
            assert params == {"offset": 0, "limit": 200}
            data = [{"name": "Huế", "_id": 1234, "status": 1, "extension_names": ["TP. Huế"]},
                    {"name": "Inactive", "_id": 999, "status": 2}]
        elif url.endswith("/v3/master-data/ward/all-by-province-id"):
            assert params == {"province_id": 1234, "offset": 0, "limit": 200}
            data = [{"name": name, "_id": code, "parent_id": 1234, "status": 1} for code, name in (
                (321, "Phường Thuận Hóa"), (322, "Xã Quảng Điền"), (323, "Phường Kim Long"))]
            data.extend({"name": name, "_id": code, "parent_id": 1234, "status": 1}
                        for code, name in self.extra_wards)
            data.extend([{"_id": 324, "name": "Inactive", "parent_id": 1234, "status": 0},
                         {"_id": 325, "name": "Other province", "parent_id": 4321, "status": 1}])
        elif url.endswith("/shop/all"):
            self.pickup_lookups += 1
            data = {"shops": [{"_id": 12345, "status": 1, "district_id": 11, "ward_code": "055"}]}
        elif url.endswith("/available-services"):
            assert json["shop_id"] == 12345 and json["from_district"] == 11
            assert json["is_new_to_address"] is True and "to_district" not in json
            self.services.append(json)
            if json["to_ward_id_v2"] in self.rejected_wards:
                return httpx.Response(400, json={"code": 400, "code_message": "WARD_IS_INVALID"})
            data = [{"service_type_id": 2}]
        elif url.endswith("/fee"):
            assert json["is_new_to_address"] is True
            assert "to_district_id" not in json and "to_ward_code" not in json
            self.fees.append(json)
            if (json["to_ward_id_v2"] in self.rejected_wards and self.reject
                    and json["to_address_v2"] != self.accept_fee_text):
                return httpx.Response(400, json={"code": 400, "code_message": "SEND_WARD_IS_INVALID"})
            data = {"total": 26000}
        elif url.endswith("/preview"):
            assert json["is_new_to_address"] is True and "to_district_name" not in json
            assert "client_order_code" not in json
            self.previews.append(json)
            if self.reject_preview and json["to_address"] != self.accept_preview_text:
                return httpx.Response(400, json={"code": 400, "code_message": "RECEIVE_WARD_IS_INVALID",
                                                 "message": json["to_phone"]})
            data = {"total_fee": 26000, "order_code": ""}
        elif url.endswith("/create"):
            self.shipments.append(json)
            data = {"total_fee": 26000, "order_code": f"MOCK-HUE-{len(self.shipments)}"}
        else:
            raise AssertionError(url)
        return httpx.Response(200, json={"code": 200, "data": data})


class HueTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ghn_settings()))
        self.config = ghn.require_config()
        self.provider = HueGhn()
        self.enterContext(patch("backend.ghn.httpx.request", self.provider))
        self.cart = dict(items=[1], item_count=1, revision="a"*64, subtotal=Decimal(150000))
        self.details = dict(address_detail="16 Lê Lợi", payment_method="COD", cart_revision=self.cart["revision"])

    def test_active_catalog_is_scoped_to_the_parent_and_cached(self):
        app = FastAPI()
        app.include_router(router)
        base = "/api/v1/storefront/shipping/ghn/"
        with TestClient(app) as client:
            self.assertEqual(client.get(base + "provinces").json(), {"provinces": [{"_id": 1234, "name": "Huế"}]})
            for bad_id in ("0", "999", "4321", "invalid"):
                self.assertEqual(client.get(base + "wards?province_id=" + bad_id).status_code, 422)
            for _ in range(2):
                result = client.get(base + "wards?province_id=1234").json()
                self.assertEqual(result, {"province_id": 1234, "wards": [
                    {"_id": 321, "name": "Phường Thuận Hóa"}, {"_id": 322, "name": "Xã Quảng Điền"},
                    {"_id": 323, "name": "Phường Kim Long"}]})
        self.assertEqual(len(self.provider.queries), 2)

    def test_empty_result_does_not_block_a_retry(self):
        with patch("backend.ghn.request", return_value=[]), self.assertRaises(ghn.InvalidResponse):
            ghn.regions(self.config)
        self.assertEqual(ghn.regions(self.config)[0]["_id"], 1234)

    def test_only_one_complete_id_pair_can_be_used(self):
        pair = dict(province_id=1234, ward_id=321)
        for fields in ({}, {"province_id": 1234}, dict(pair, ward_id=True),
                       dict(pair, ward_id="321"), dict(pair, ward_id=-1),
                       dict(pair, province_code="46", commune_code="19789"), dict(pair, ghn_area="123:001")):
            with self.subTest(fields=fields), self.assertRaises(ValidationError):
                ShippingQuoteRequest(**self.details, **fields)
        for ward in (324, 325, 999):
            payload = ShippingQuoteRequest(**self.details, province_id=1234, ward_id=ward)
            with self.assertRaises(HTTPException) as exc:
                ghn.quote(self.config, payload, self.cart, "session")
            self.assertEqual(exc.exception.status_code, 422)
        self.assertFalse(self.provider.fees)

    def test_book_and_quote_share_a_canonical_ghn_location_without_national_codes(self):
        cursor = Mock()
        cursor.fetchone.return_value = ("staging",)
        payload = AddressWrite(full_name="BookHub CI", phone="0900000000", address_detail="16 Lê Lợi",
                               province_id=1234, ward_id=321)
        with patch.object(ghn, "_match", side_effect=AssertionError("No name lookup")):
            location, street = _address_to_save(cursor, payload)
        cursor.execute.assert_called_with("EXEC dbo.sp_LuuDiaGioi ?, ?, ?, ?, ?;", "staging",
                                          1234, 321, "Huế", "Phường Thuận Hóa")
        self.assertEqual(street, "16 Lê Lợi")
        self.assertEqual(location, ghn.Location(1234, 321, "Huế", "Phường Thuận Hóa"))
        cursor.fetchall.assert_not_called()
        with self.assertRaises(HTTPException):
            _address_to_save(cursor, payload.model_copy(update={"ward_id": 325}))

    def test_only_store_the_street_that_was_quoted(self):
        cursor = Mock()
        cursor.fetchone.return_value = ("staging",)
        address = AddressWrite(full_name="BookHub CI", phone="0900000000",
                               province_id=1234, ward_id=321,
                               address_detail="16 Lê Lợi, căn 5, Phường Thuận Hóa, TP. Huế")
        location, street = _address_to_save(cursor, address)
        self.assertEqual(street, "16 Lê Lợi, căn 5")
        self.assertEqual(location.route(address.address_detail), location.route(street))
        repeated = address.address_detail + ", Phường Thuận Hóa, Huế"
        self.assertEqual(location.route(repeated), location.route(street))
        for invalid in ("Phường Thuận Hóa, Huế", "a," * 100, "\U0001F338" * 128):
            with self.subTest(invalid=invalid), self.assertRaises(HTTPException) as error:
                _address_to_save(cursor, address.model_copy(update={"address_detail": invalid}))
            self.assertEqual(error.exception.status_code, 422)

    def test_hue_probe_does_not_change_the_ward_when_ghn_rejects_it(self):
        with patch.object(check_ghn, "problems", return_value=[]), patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertEqual(check_ghn.main(["--hue"]), 1)
            self.assertIn("SEND_WARD_IS_INVALID", output.getvalue())
            self.assertNotIn(self.config.token, output.getvalue())
            self.provider.reject = False
            self.assertEqual(check_ghn.main(["--hue"]), 0)
            self.assertIn("26000", output.getvalue())
            with patch.dict(os.environ, {"BOOKSTORE_GHN_ENV": "production"}):
                self.assertEqual(check_ghn.main(["--hue"]), 1)
        self.assertEqual([body["to_ward_id_v2"] for body in self.provider.fees], [321]*7)
        self.assertEqual(self.provider.pickup_lookups, 1)
        self.assertFalse(self.provider.shipments)

    def test_cod_and_prepaid_quotes_bind_selected_ids_and_use_ghn_names(self):
        self.provider.reject = False
        for method, cod in (("COD", [150000, 176000]), ("VNPAY", [0])):
            self.provider.fees.clear()
            payload = ShippingQuoteRequest(**dict(self.details, payment_method=method), province_id=1234, ward_id=321)
            with patch.object(ghn, "_match", side_effect=AssertionError("No lookup by name")):
                offer = ghn.quote(self.config, payload, self.cart, "session")
            self.assertEqual(offer["total"], 176000)
            self.assertEqual([f["cod_value"] for f in self.provider.fees], cod)
            self.assertEqual(self.provider.fees[-1]["to_ward_id_v2"], 321)
            self.assertEqual(self.provider.fees[-1]["to_address_v2"], "16 Lê Lợi, Phường Thuận Hóa, Huế")
            order = OrderCreate(**payload.model_dump(), receiver_name="BookHub CI", receiver_phone="0900000000",
                                expected_total=offer["total"], ghn_quote=offer["quote"])
            fee, location, _ = ghn.verify_quote(self.config, order, "session")
            self.assertEqual((fee, location), (26000, ghn.Location(1234, 321, "Huế", "Phường Thuận Hóa")))
            for update in ({"province_id": 999}, {"ward_id": 322}, {"province_id": None},
                           {"ghn_quote": offer["quote"].replace("Thuận Hóa", "Kim Long")}):
                with self.assertRaises(HTTPException):
                    ghn.verify_quote(self.config, order.model_copy(update=update), "session")
        self.assertFalse(self.provider.shipments)

    def preview_request(self, method="COD"):
        self.provider.extra_wards = [(326, "Phường Vỹ Dạ")]
        self.provider.rejected_wards = {326}
        address = dict(self.details, province_id=1234, ward_id=326, address_detail="20 Lâm Hoằng",
                       payment_method=method)
        with self.assertRaises(ghn.RejectedRequest) as exc:
            ghn.quote(self.config, ShippingQuoteRequest(**address), self.cart, "session")
        ticket = exc.exception.detail["preview_ticket"]
        self.assertFalse(self.provider.previews)
        return ShippingQuoteRequest(**address, preview=dict(
            ticket=ticket, receiver_name="BookHub CI", receiver_phone="0900000000",
        ))

    def test_two_level_preview_quotes_match_dispatch_and_never_create_shipments(self):
        for method, expected in (("COD", [150000, 176000]), ("VNPAY", [0])):
            self.provider.previews.clear()
            payload = self.preview_request(method)
            offer = ghn.quote(self.config, payload, self.cart, "session")
            self.assertEqual(offer["total"], 176000)
            self.assertNotIn(payload.preview.receiver_phone, offer["quote"])
            self.assertNotIn(payload.preview.receiver_name, offer["quote"])
            self.assertEqual([p["cod_amount"] for p in self.provider.previews], expected)
            for body in self.provider.previews:
                self.assertEqual(body["to_address"], "20 Lâm Hoằng, Phường Vỹ Dạ, Huế")
                self.assertEqual(body["to_ward_name"], "Phường Vỹ Dạ")
            order = OrderCreate(**payload.model_dump(), receiver_name="BookHub CI", receiver_phone="0900000000",
                                expected_total=offer["total"], ghn_quote=offer["quote"])
            self.assertEqual(ghn.verify_quote(self.config, order, "session")[1].ward_id, 326)
            for update in ({"receiver_phone": "0900000001"}, {"receiver_name": "Other buyer"}, {"ward_id": 321}):
                with self.assertRaises(HTTPException) as exc:
                    ghn.verify_quote(self.config, order.model_copy(update=update), "session")
                self.assertEqual(exc.exception.status_code, 409)
            self.assertFalse(self.provider.shipments)

    def test_preview_ticket_cannot_change_route_cart_payment_or_session(self):
        payload = self.preview_request()
        for update, session in (({"ward_id": 322}, "session"), ({"address_detail": "Other"}, "session"),
                                ({"payment_method": "VNPAY"}, "session"), ({}, "another")):
            with self.assertRaises(HTTPException) as exc:
                ghn.quote(self.config, payload.model_copy(update=update), self.cart, session)
            self.assertEqual(exc.exception.status_code, 409)
        with patch("backend.ghn.time.time", return_value=int(payload.preview.ticket.split(".")[0])):
            with self.assertRaises(HTTPException) as exc:
                ghn.quote(self.config, payload, self.cart, "session")
            self.assertEqual(exc.exception.status_code, 409)
        self.assertFalse(self.provider.previews)
        self.assertFalse(self.provider.shipments)

    def test_no_price_when_both_apis_reject_or_preview_is_malformed(self):
        payload = self.preview_request()
        self.provider.reject_preview = True
        with self.assertRaises(ghn.RejectedRequest) as exc:
            ghn.quote(self.config, payload, self.cart, "session")
        self.assertEqual(exc.exception.status_code, 422)
        self.assertIsInstance(exc.exception.detail, str)
        self.assertNotIn("0900000000", exc.exception.detail)
        self.assertEqual(len(self.provider.previews), 4)
        self.assertEqual({p["to_address"] for p in self.provider.previews},
                         {f["to_address_v2"] for f in self.provider.fees})
        for data in ({"total_fee": 9999, "order_code": "not-empty"}, {"order_code": "", "total_fee": -1},
                     {"order_code": "", "total_fee": True}, {"total_fee": 0}):
            with patch("backend.ghn.request", return_value=data), self.assertRaises(ghn.InvalidResponse):
                ghn.quote(self.config, payload, self.cart, "session")
        self.assertFalse(self.provider.shipments)

    def test_full_ward_listing_paginates_and_keeps_inactive_rows_separate(self):
        pages = [
            [{"_id": 1234, "status": 1, "name": "Huế"}],
            [{"_id": i, "name": f"Phường {i}", "parent_id": 1234, "status": 1, "internal": "private"}
             for i in range(1, 201)],
            [{"_id": 201, "name": "Phường cũ", "status": 2, "parent_id": 1234},
             {"_id": 202, "name": "Khác tỉnh", "status": 1, "parent_id": 5555}],
        ]
        with (patch.object(ghn, "request", side_effect=pages) as request,
              patch.object(check_ghn, "problems", side_effect=AssertionError("no SQL")),
              patch("sys.stdout", new_callable=io.StringIO) as output):
            self.assertEqual(check_ghn.main(["--hue-wards"]), 0)
        self.assertEqual([c.kwargs["query"]["offset"] for c in request.call_args_list], [0, 0, 200])
        for call in request.call_args_list[1:]:
            self.assertEqual(call.args[1], "/v3/master-data/ward/all-by-province-id")
            self.assertEqual(call.kwargs["query"]["province_id"], 1234)
        lines = output.getvalue().splitlines()
        self.assertEqual(len(lines), 204)
        self.assertEqual(json.loads(lines[-3])["status"], 2)
        self.assertIn("thuộc Huế 200 | Còn lại 2", lines[-1])
        self.assertNotIn("private", output.getvalue())
        self.assertNotIn(self.config.token, output.getvalue())

    def test_hue_retries_same_house_and_ward_then_keeps_winning_spelling_for_cod(self):
        self.provider.accept_fee_text = "Số 16 Lê Lợi, Phường Thuận Hóa, Thành phố Huế"
        payload = ShippingQuoteRequest(**self.details, province_id=1234, ward_id=321)
        offer = ghn.quote(self.config, payload, self.cart, "session")
        self.assertEqual(offer["total"], 176000)
        self.assertNotIn("Lê Lợi", offer["quote"])
        self.assertEqual(self.provider.pickup_lookups, 1)
        self.assertEqual([f["cod_value"] for f in self.provider.fees], [150000]*5 + [176000])
        self.assertEqual({f["to_ward_id_v2"] for f in self.provider.fees}, {321})
        self.assertEqual([f["to_address_v2"] for f in self.provider.fees], [
            "16 Lê Lợi, Phường Thuận Hóa, Huế", "16 Lê Lợi, Phường Thuận Hóa, Huế",
            "16 Lê Lợi, Phường Thuận Hóa, Thành phố Huế", "16 Lê Lợi, Phường Thuận Hóa, TP. Huế",
            self.provider.accept_fee_text, self.provider.accept_fee_text,
        ])
        order = OrderCreate(**payload.model_dump(), receiver_name="BookHub CI", receiver_phone="0900000000",
                            expected_total=offer["total"], ghn_quote=offer["quote"])
        _, location, _ = ghn.verify_quote(self.config, order, "session")
        self.assertEqual(location.province, "Huế")
        detail, city = location.order_parts(order.address_detail)
        receiver = ghn.shipment_receiver(order.receiver_name, order.receiver_phone, detail, location.ward, city)
        self.assertEqual(receiver["to_address"], self.provider.accept_fee_text)
        self.assertEqual(receiver["to_province_name"], "Huế")
        bad = order.model_copy(update={"ghn_quote": offer["quote"].replace("number", "city")})
        with self.assertRaises(HTTPException):
            ghn.verify_quote(self.config, bad, "session")
        self.assertFalse(self.provider.previews)
        self.assertFalse(self.provider.shipments)

    def test_no_spelling_retries_for_provider_failures_or_other_cities(self):
        location = ghn.Location(1, 2, "Huế", "Phường An Cựu")
        for status, code in [(429, "SEND_WARD_IS_INVALID"), (400, "SHOP_INFO_ERROR"),
                             (502, "WARD_IS_INVALID"), (400, "ROUTE_NOT_FOUND_SERVICE")]:
            with self.subTest(code=code), patch.object(ghn, "request", side_effect=ghn.RejectedRequest(
                    ghn.FEE_PATH, status, {"code_message": code})) as send:
                with self.assertRaises(ghn.RejectedRequest):
                    ghn.price_destination(self.config, location, "20 Trần Phú", {}, 150000, "VNPAY")
                send.assert_called_once()
        for province, ward in (("Huế", "Xã Quảng Điền"), ("Đà Nẵng", "Phường Hải Châu")):
            original = ghn.Location(1, 2, province, ward)
            self.assertEqual(list(original.spellings("20 Lê Lợi")), [original])
        for street in ("Kiệt 3, tổ 5", "Chung cư A", "Thôn 1", "2 " + "A"*253):
            self.assertEqual(len(list(location.spellings(street))), 3)
        house = "Số 20/3A Lâm Hoằng, tầng 2"
        numbered = list(location.spellings(house))[-1]
        self.assertEqual(numbered.order_parts(house), ("20/3A Lâm Hoằng, tầng 2", "Thành phố Huế"))

    def test_hue_diagnostics_preserve_ghn_spelling_and_refuse_ambiguous_ids(self):
        self.provider.extra_wards = [(327, "Phường Thuỷ Xuân"), (328, "Phường Thuận Hoá")]

        def lookup(name):
            return ghn.named_location(self.config, "Huế", "Phường " + name,
                                      ward_spellings=check_ghn.HUE_SPELLINGS[name])

        self.assertEqual(lookup("Thủy Xuân"), ghn.Location(1234, 327, "Huế", "Phường Thuỷ Xuân"))
        with self.assertRaises(HTTPException):
            lookup("Thuận Hóa")
        self.assertFalse(self.provider.fees)

    def test_web_service_lookup_matches_the_documented_http_request_and_honors_tp(self):
        self.provider.extra_wards = [(1003790, "Phường Vỹ Dạ")]
        services = []

        def intercept(request):
            self.assertEqual(request.method, "POST")
            self.assertEqual(str(request.url),
                             "https://dev-online-gateway.ghn.vn/shiip/public-api/v2/shipping-order/available-services")
            self.assertEqual(request.headers["Token"], self.config.token)
            self.assertEqual(request.headers["ShopId"], str(self.config.shop_id))
            self.assertEqual(request.headers["Content-Type"], "application/json")
            data = json.loads(request.content)
            services.append(data)
            self.assertFalse(self.provider.fees)
            response = None if len(services) == 1 else [{"service_id": 53320, "service_type_id": 2}]
            return httpx.Response(200, json={"code": 200, "data": response})

        def provider(method, url, **kwargs):
            if url.endswith("/available-services"):
                return client.request(method, url, **kwargs)
            return self.provider(method, url, **kwargs)

        payload = ShippingQuoteRequest(**dict(self.details, address_detail="20 Lâm Hoằng"),
                                       province_id=1234, ward_id=1003790)
        with httpx.Client(transport=httpx.MockTransport(intercept)) as client, patch("backend.ghn.httpx.request", provider):
            offer = ghn.quote(self.config, payload, self.cart, "session")
        self.assertEqual(services, [
            {"shop_id": 12345, "from_district": 11, "is_new_to_address": True,
             "to_ward_id_v2": 1003790, "to_address_v2": "20 Lâm Hoằng, Phường Vỹ Dạ, " + city}
            for city in ("Huế", "TP. Huế")
        ])
        self.assertEqual(offer["total"], 176000)
        self.assertEqual(len(self.provider.fees), 2)
        self.assertEqual(self.provider.pickup_lookups, 1)
        for fee in self.provider.fees:
            self.assertEqual(fee["to_address_v2"], services[1]["to_address_v2"])
            self.assertEqual(fee["service_type_id"], 2)
            self.assertNotIn("service_id", fee)
        self.assertFalse(self.provider.shipments)

    def test_a_heavy_only_service_list_cannot_produce_a_light_order(self):
        payload = ShippingQuoteRequest(**self.details, province_id=1234, ward_id=321)
        with patch.object(ghn, "service_types", return_value={5}), self.assertRaises(HTTPException) as failure:
            ghn.quote(self.config, payload, self.cart, "session")
        self.assertEqual(failure.exception.status_code, 422)
        self.assertIn("hàng nhẹ", failure.exception.detail)
        self.assertFalse(self.provider.fees)
        self.assertFalse(self.provider.previews)

    def test_staging_lookup_failure_does_not_override_a_previous_service_list(self):
        location = ghn.Location(1234, 323, "Huế", "Phường Kim Long")
        street = "20 Kim Long"
        error = ghn.RejectedRequest(ghn.SERVICES_PATH, 400, {"code_message": "SERVER_ERROR_COMMON"})
        with patch.object(ghn, "service_types", side_effect=[set(), error]):
            choice = ghn.choose_service(self.config, 11, location, street, 2)
        self.assertEqual(choice.checks, {"services": "NOT_LISTED", "services_tp": "SERVER_ERROR_COMMON"})
        with self.assertRaises(HTTPException) as failure:
            ghn.price_destination(self.config, location, street, {"service_type_id": 2}, 150000, "COD", choice=choice)
        self.assertEqual(failure.exception.status_code, 422)
        self.assertFalse(self.provider.fees)
        self.assertFalse(self.provider.previews)

    def test_invalid_service_responses_do_not_hide_any_of_the_six_ward_quotes(self):
        self.provider.extra_wards = [(326, "Phường Vỹ Dạ"), (327, "Phường Thủy Xuân"), (328, "Phường An Cựu"),
                                     (329, "Phường Thuận An"), (330, "Phường Phong Điền")]
        cases = {
            "NULL_DATA": httpx.Response(200, json={"code": 200, "data": None}),
            "MISSING_DATA": httpx.Response(200, json={"code": 200}),
            "EMPTY_BODY": httpx.Response(200, content=b""),
            "INVALID_DATA_TYPE": httpx.Response(200, json={"code": 200, "data": {"private": 1}}),
            "INVALID_ROW": httpx.Response(200, json={"code": 200, "data": [None]}),
            "INVALID_SERVICE_TYPE": httpx.Response(200, json={"code": 200, "data": [{}]}),
        }
        responses = iter(cases.values())

        def provider(method, url, **kwargs):
            if url.endswith("/available-services"):
                if kwargs["json"]["to_address_v2"].endswith("TP. Huế"):
                    return cases["NULL_DATA"]
                return next(responses)
            return self.provider(method, url, **kwargs)

        with patch("backend.ghn.httpx.request", provider), patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertEqual(check_ghn.main(["--hue-routes"]), 0)
        text = output.getvalue()
        for diagnostic in cases:
            self.assertIn("services=" + diagnostic + " | ", text)
        self.assertIn("services=NULL_DATA | services_tp=NULL_DATA | fee=SEND_WARD_IS_INVALID", text)
        self.assertEqual(text.count("ward_id="), 6)
        self.assertEqual(text.count("fee=26000"), 5)
        self.assertIn("fee=SEND_WARD_IS_INVALID | preview=26000", text)
        self.assertNotIn("private", text)
        self.assertFalse(self.provider.shipments)

    def test_hue_service_throttling_stops_without_extra_fee_calls(self):
        def provider(method, url, **kwargs):
            if url.endswith("/available-services"):
                return httpx.Response(429, json={"code": 429})
            return self.provider(method, url, **kwargs)

        with patch("backend.ghn.httpx.request", provider), patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertEqual(check_ghn.main(["--hue-routes"]), 1)
        self.assertIn("services=429", output.getvalue())
        self.assertFalse(self.provider.fees)
        self.assertFalse(self.provider.previews)

    def test_hue_route_comparison_uses_distinct_two_level_addresses_on_staging_only(self):
        self.provider.extra_wards = [(326, "Phường Vỹ Dạ"), (327, "Phường Thủy Xuân"), (328, "Phường An Cựu"),
                                     (329, "Phường Thuận An"), (330, "Phường Phong Điền")]
        self.provider.rejected_wards = {326, 327, 328}
        with patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertEqual(check_ghn.main(["--hue-routes"]), 0)
            message = output.getvalue()
            self.assertEqual(message.count("services=OK | fee=26000"), 3)
            self.assertEqual(message.count("services=WARD_IS_INVALID | services_tp=WARD_IS_INVALID"
                                           " | fee=SEND_WARD_IS_INVALID"), 3)
            self.assertEqual(len(self.provider.services), 9)
            for body in self.provider.services:
                self.assertIn(body["to_address_v2"], [f["to_address_v2"] for f in self.provider.fees
                                                      if f["to_ward_id_v2"] == body["to_ward_id_v2"]])
            self.assertEqual(message.count("preview=26000"), 3)
            for ward, street in check_ghn.HUE_ROUTES:
                self.assertIn("Phường " + ward, message)
                self.assertNotIn(street, message)
            self.assertNotIn(self.config.token, message)
            self.assertNotIn("0987654321", message)
            self.assertEqual(len({f["to_ward_id_v2"] for f in self.provider.fees}), 6)
            self.assertEqual(len({f["to_address_v2"] for f in self.provider.fees}), 15)
            self.assertEqual({x["to_ward_name"] for x in self.provider.previews},
                             {"Phường Vỹ Dạ", "Phường Thủy Xuân", "Phường An Cựu"})
            self.provider.reject_preview = True
            self.assertEqual(check_ghn.main(["--hue-routes"]), 1)
            self.assertIn("preview=RECEIVE_WARD_IS_INVALID", output.getvalue())
            count = len(self.provider.fees)
            with patch.dict(os.environ, {"BOOKSTORE_GHN_ENV": "production"}):
                self.assertEqual(check_ghn.main(["--hue-routes"]), 1)
            self.assertEqual(len(self.provider.fees), count)
        self.assertFalse(self.provider.shipments)
