"""Contract tests for GHN district selection and three-level delivery in Huế."""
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
        if url.endswith("/master-data/province"):
            assert params is None
            data = [{"ProvinceName": "Huế", "ProvinceID": 1234},
                    {"ProvinceName": "Inactive", "ProvinceID": 999, "Status": 2}]
        elif url.endswith("/master-data/district"):
            assert params == {"province_id": 1234}
            data = [{"DistrictName": "Quận Thuận Hóa", "DistrictID": 311, "SupportType": 3},
                    {"DistrictName": "Pickup", "DistrictID": 312, "SupportType": 1},
                    {"DistrictName": "Wrong parent", "DistrictID": 313, "SupportType": 2, "ProvinceID": 4321}]
        elif url.endswith("/master-data/ward"):
            assert params == {"district_id": 311}
            data = [{"WardName": name, "WardCode": f"{code:04}", "DistrictID": 311, "SupportType": 2}
                    for code, name in [(321, "Phường Thuận Hóa"), (322, "Xã Quảng Điền"),
                                       (323, "Phường Kim Long"), *self.extra_wards]]
            data.extend([{"WardCode": "0324", "WardName": "Inactive", "SupportType": 3, "Status": 0},
                         {"WardCode": "0325", "WardName": "Wrong district", "DistrictID": 314, "SupportType": 3},
                         {"WardCode": "0327", "WardName": "Pickup", "SupportType": 1}])
        elif url.endswith("/shop/all"):
            self.pickup_lookups += 1
            data = {"shops": [{"_id": 12345, "status": 1, "district_id": 11, "ward_code": "055"}]}
        elif url.endswith("/available-services"):
            assert json["shop_id"] == 12345 and json["from_district"] == 11
            assert json["is_new_to_address"] is False and json["to_district"] == 311
            assert "to_ward_code" not in json and "to_ward_id_v2" not in json
            self.services.append(json)
            data = [{"service_type_id": 2}]
        elif url.endswith("/fee"):
            assert json["is_new_to_address"] is False
            assert json["to_district_id"] == 311 and "to_address_v2" not in json
            self.fees.append(json)
            if int(json["to_ward_code"]) in self.rejected_wards and self.reject:
                return httpx.Response(400, json={"code": 400, "code_message": "SEND_WARD_IS_INVALID"})
            data = {"total": 26000}
        elif url.endswith("/preview"):
            assert json["is_new_to_address"] is False and json["to_district_name"] == "Quận Thuận Hóa"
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
            for bad_id in ("0", "312", "313", "999", "invalid"):
                self.assertEqual(client.get(base + "wards?province_id=1234&district_id=" + bad_id).status_code, 422)
            for _ in range(2):
                self.assertEqual(client.get(base + "districts?province_id=1234").json()["districts"],
                                 [{"_id": 311, "name": "Quận Thuận Hóa"}])
                result = client.get(base + "wards?province_id=1234&district_id=311").json()
                self.assertEqual(result, {"province_id": 1234, "district_id": 311, "wards": [
                    {"_id": "0321", "name": "Phường Thuận Hóa"}, {"_id": "0322", "name": "Xã Quảng Điền"},
                    {"_id": "0323", "name": "Phường Kim Long"}]})
        self.assertEqual(len(self.provider.queries), 3)

    def test_empty_result_does_not_block_a_retry(self):
        with patch("backend.ghn.request", return_value=[]), self.assertRaises(ghn.InvalidResponse):
            ghn.regions(self.config)
        self.assertEqual(ghn.regions(self.config)[0]["_id"], 1234)

    def test_only_a_complete_three_level_address_is_accepted(self):
        fields_ok = dict(province_id=1234, district_id=311, ward_code="0321")
        for fields in ({}, {"province_id": 1234}, dict(fields_ok, ward_id=321),
                       dict(fields_ok, ward_code=321), dict(fields_ok, district_id=True),
                       dict(fields_ok, district_id=-1), dict(fields_ok, ward_code="abc:1"),
                       dict(fields_ok, district="fake"), dict(fields_ok, ward_code="")):
            with self.subTest(fields=fields), self.assertRaises(ValidationError):
                ShippingQuoteRequest(**self.details, **fields)
        for ward in ("0324", "0325", "0327", "321", "999"):
            payload = ShippingQuoteRequest(**self.details, province_id=1234, district_id=311, ward_code=ward)
            with self.assertRaises(HTTPException) as exc:
                ghn.quote(self.config, payload, self.cart, "session")
            self.assertEqual(exc.exception.status_code, 422)
        self.assertFalse(self.provider.fees)

    def test_book_and_quote_share_a_canonical_ghn_location_without_national_codes(self):
        cursor = Mock()
        cursor.fetchone.side_effect = [(1,), ("staging",), (9001,)] * 6
        payload = AddressWrite(full_name="BookHub CI", phone="0900000000", address_detail="16 Lê Lợi",
                               province_id=1234, district_id=311, ward_code="0321")
        with patch.object(ghn, "_match", side_effect=AssertionError("No name lookup")):
            location, street, ward_key = _address_to_save(cursor, payload)
        self.assertEqual(cursor.execute.call_args.args[1:],
                         ("staging", 1234, "0321", "Huế", "Phường Thuận Hóa", 311, "Quận Thuận Hóa"))
        self.assertEqual(ward_key, 9001)
        self.assertEqual(street, "16 Lê Lợi")
        self.assertEqual(location, ghn.Location(1234, 311, "0321", "Huế", "Quận Thuận Hóa", "Phường Thuận Hóa"))
        cursor.fetchall.assert_not_called()
        with self.assertRaises(HTTPException):
            _address_to_save(cursor, payload.model_copy(update={"ward_code": "0325"}))

    def test_only_store_the_street_that_was_quoted(self):
        cursor = Mock()
        cursor.fetchone.side_effect = [(1,), ("staging",), (9001,)] * 6
        address = AddressWrite(full_name="BookHub CI", phone="0900000000",
                               province_id=1234, district_id=311, ward_code="0321",
                               address_detail="16 Lê Lợi, căn 5, Phường Thuận Hóa, TP. Huế")
        location, street, ward_key = _address_to_save(cursor, address)
        self.assertEqual(street, "16 Lê Lợi, căn 5")
        self.assertEqual(location.street(address.address_detail), location.street(street))
        repeated = address.address_detail + ", Phường Thuận Hóa, Huế"
        self.assertEqual(location.street(repeated), location.street(street))
        cursor.fetchone.side_effect = [(1,), ("staging",)] * 3
        for invalid in ("Phường Thuận Hóa, Huế", "a," * 100, "\U0001F338" * 128):
            with self.subTest(invalid=invalid), self.assertRaises(HTTPException) as error:
                _address_to_save(cursor, address.model_copy(update={"address_detail": invalid}))
            self.assertEqual(error.exception.status_code, 422)

    def test_hue_probe_does_not_change_the_ward_when_ghn_rejects_it(self):
        self.provider.extra_wards = [(326, "Phường Vỹ Dạ")]
        self.provider.rejected_wards = {326}
        with patch.object(check_ghn, "problems", return_value=[]), patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertEqual(check_ghn.main(["--hue"]), 1)
            self.assertIn("SEND_WARD_IS_INVALID", output.getvalue())
            self.assertNotIn(self.config.token, output.getvalue())
            self.provider.reject = False
            self.assertEqual(check_ghn.main(["--hue"]), 0)
            self.assertIn("26000", output.getvalue())
            with patch.dict(os.environ, {"BOOKSTORE_GHN_ENV": "production"}):
                self.assertEqual(check_ghn.main(["--hue"]), 1)
        self.assertEqual([body["to_ward_code"] for body in self.provider.fees], ["0326"]*4)
        self.assertEqual(self.provider.pickup_lookups, 1)
        self.assertFalse(self.provider.shipments)

    def test_cod_and_prepaid_quotes_bind_selected_ids_and_use_ghn_names(self):
        self.provider.reject = False
        for method, cod in (("COD", [150000, 176000]), ("VNPAY", [0])):
            self.provider.fees.clear()
            payload = ShippingQuoteRequest(**dict(self.details, payment_method=method), province_id=1234, district_id=311, ward_code="0321")
            with patch.object(ghn, "_match", side_effect=AssertionError("No lookup by name")):
                offer = ghn.quote(self.config, payload, self.cart, "session")
            self.assertEqual(offer["total"], 176000)
            self.assertEqual([f["cod_value"] for f in self.provider.fees], cod)
            self.assertEqual(self.provider.fees[-1]["to_ward_code"], "0321")
            self.assertEqual(self.provider.fees[-1]["to_district_id"], 311)
            order = OrderCreate(**payload.model_dump(), receiver_name="BookHub CI", receiver_phone="0900000000",
                                expected_total=offer["total"], ghn_quote=offer["quote"])
            fee, location, _ = ghn.verify_quote(self.config, order, "session")
            self.assertEqual((fee, location), (26000, ghn.Location(1234, 311, "0321", "Huế", "Quận Thuận Hóa", "Phường Thuận Hóa")))
            for update in ({"province_id": 999}, {"district_id": 314}, {"ward_code": "0322"}, {"province_id": None},
                           {"ghn_quote": offer["quote"].replace("Thuận Hóa", "Kim Long")}):
                with self.assertRaises(HTTPException):
                    ghn.verify_quote(self.config, order.model_copy(update=update), "session")
        self.assertFalse(self.provider.shipments)

    def preview_request(self, method="COD"):
        self.provider.extra_wards = [(326, "Phường Vỹ Dạ")]
        self.provider.rejected_wards = {326}
        address = dict(self.details, province_id=1234, district_id=311, ward_code="0326", address_detail="20 Lâm Hoằng",
                       payment_method=method)
        with self.assertRaises(ghn.RejectedRequest) as exc:
            ghn.quote(self.config, ShippingQuoteRequest(**address), self.cart, "session")
        ticket = exc.exception.detail["preview_ticket"]
        self.assertFalse(self.provider.previews)
        return ShippingQuoteRequest(**address, preview=dict(
            ticket=ticket, receiver_name="BookHub CI", receiver_phone="0900000000",
        ))

    def test_three_level_preview_quotes_match_dispatch_and_never_create_shipments(self):
        for method, expected in (("COD", [150000, 176000]), ("VNPAY", [0])):
            self.provider.previews.clear()
            payload = self.preview_request(method)
            offer = ghn.quote(self.config, payload, self.cart, "session")
            self.assertEqual(offer["total"], 176000)
            self.assertNotIn(payload.preview.receiver_phone, offer["quote"])
            self.assertNotIn(payload.preview.receiver_name, offer["quote"])
            self.assertEqual([p["cod_amount"] for p in self.provider.previews], expected)
            for body in self.provider.previews:
                self.assertEqual(body["to_address"], "20 Lâm Hoằng, Phường Vỹ Dạ, Quận Thuận Hóa, Huế")
                self.assertEqual(body["to_ward_name"], "Phường Vỹ Dạ")
            order = OrderCreate(**payload.model_dump(), receiver_name="BookHub CI", receiver_phone="0900000000",
                                expected_total=offer["total"], ghn_quote=offer["quote"])
            self.assertEqual(ghn.verify_quote(self.config, order, "session")[1].ward_code, "0326")
            for update in ({"receiver_phone": "0900000001"}, {"receiver_name": "Other buyer"}, {"ward_code": "0321"}):
                with self.assertRaises(HTTPException) as exc:
                    ghn.verify_quote(self.config, order.model_copy(update=update), "session")
                self.assertEqual(exc.exception.status_code, 409)
            self.assertFalse(self.provider.shipments)

    def test_preview_ticket_cannot_change_route_cart_payment_or_session(self):
        payload = self.preview_request()
        for update, session in (({"ward_code": "0322"}, "session"), ({"address_detail": "Other"}, "session"),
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
        self.assertEqual(len(self.provider.previews), 1)
        self.assertEqual({p["to_address"] for p in self.provider.previews},
                         {"20 Lâm Hoằng, Phường Vỹ Dạ, Quận Thuận Hóa, Huế"})
        for data in ({"total_fee": 9999, "order_code": "not-empty"}, {"order_code": "", "total_fee": -1},
                     {"order_code": "", "total_fee": True}, {"total_fee": 0}):
            with patch("backend.ghn.request", return_value=data), self.assertRaises(ghn.InvalidResponse):
                ghn.quote(self.config, payload, self.cart, "session")
        self.assertFalse(self.provider.shipments)

    def test_three_level_diagnostics_do_not_dispatch_or_guess(self):
        self.provider.extra_wards = [(326, "Phường Vỹ Dạ"), (328, "Phường An Cựu"), (329, "Phường Thủy Xuân"),
                                     (330, "Phường Phú Hội"), (331, "Phường Phú Nhuận")]
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(check_ghn.main(["--hue-wards"]), 0)
            self.assertIn("district_id=311 | Phường Vỹ Dạ | ward_code=0326", out.getvalue())
            self.assertEqual(check_ghn.main(["--hue-routes"]), 0)
            self.assertFalse(self.provider.shipments)
            self.assertEqual(len({f["to_ward_code"] for f in self.provider.fees}), 6)
            with patch.dict(os.environ, BOOKSTORE_GHN_ENV="production"):
                self.assertEqual(check_ghn.main(["--hue-routes"]), 1)
        rows = list(check_ghn.hue_locations(self.config))
        with self.assertRaises(check_ghn.SetupError):
            check_ghn.hue_location(rows + rows, "Vỹ Dạ")

    def test_service_selection_uses_only_districts_and_refuses_heavy_only(self):
        self.provider.reject = False
        payload = ShippingQuoteRequest(**self.details, province_id=1234, district_id=311, ward_code="0321")
        with patch.object(ghn, "service_types", return_value={5}), self.assertRaises(HTTPException) as caught:
            ghn.quote(self.config, payload, self.cart, "session")
        self.assertEqual(caught.exception.status_code, 422)
        self.assertFalse(self.provider.fees)
        ghn.quote(self.config, payload, self.cart, "session")
        self.assertEqual(self.provider.services, [{"shop_id": 12345, "from_district": 11, "to_district": 311,
                                                  "is_new_to_address": False, "is_new_from_address": False}])

    def test_invalid_ward_codes_are_never_coerced_or_merged(self):
        ward = {"WardCode": "0123", "WardName": "Xã A", "SupportType": 3}
        for rows in ([ward, ward], [dict(ward, WardCode=123)], [dict(ward, WardCode="000")]):
            with patch.object(ghn, "request", return_value=rows), self.assertRaises(ghn.InvalidResponse):
                ghn._catalog(self.config, "ward", 311, 0)

    def test_address_record_returns_complete_location_with_opaque_code(self):
        from backend.routes.storefront import _address_record
        row = (1, "Buyer", "0900000000", "Huế", "Phường A", "Street", True, None,
               1234, 311, "0321", "Quận Thuận Hóa")
        address = _address_record(row)
        self.assertEqual((address["province_id"], address["district_id"], address["ward_code"]), (1234, 311, "0321"))
        self.assertEqual(address["district"], "Quận Thuận Hóa")
