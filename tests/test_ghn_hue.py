"""Contract tests for GHN v3 selection and two-level delivery in Huế."""
import io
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
            data.extend([{"_id": 324, "name": "Inactive", "parent_id": 1234, "status": 0},
                         {"_id": 325, "name": "Other province", "parent_id": 4321, "status": 1}])
        elif url.endswith("/shop/all"):
            data = {"shops": [{"_id": 12345, "status": 1, "district_id": 11, "ward_code": "055"}]}
        elif url.endswith("/fee"):
            assert json["is_new_to_address"] is True
            assert "to_district_id" not in json and "to_ward_code" not in json
            self.fees.append(json)
            if json["to_ward_id_v2"] == 321 and self.reject:
                return httpx.Response(400, json={"code": 400, "code_message": "SEND_WARD_IS_INVALID"})
            data = {"total": 26000}
        elif url.endswith("/create"):
            self.shipments.append(json)
            data = {"total_fee": 26000, "order_code": "MOCK-HUE-1"}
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
        pair = dict(ghn_province_id=1234, ghn_ward_id=321)
        for fields in ({}, {"ghn_province_id": 1234}, dict(pair, ghn_ward_id=True),
                       dict(pair, ghn_ward_id="321"), dict(pair, ghn_ward_id=-1),
                       dict(pair, province_code="46", commune_code="19789"), dict(pair, ghn_area="123:001")):
            with self.subTest(fields=fields), self.assertRaises(ValidationError):
                ShippingQuoteRequest(**self.details, **fields)
        for ward in (324, 325, 999):
            payload = ShippingQuoteRequest(**self.details, ghn_province_id=1234, ghn_ward_id=ward)
            with self.assertRaises(HTTPException) as exc:
                ghn.quote(self.config, payload, self.cart, "session")
            self.assertEqual(exc.exception.status_code, 422)
        self.assertFalse(self.provider.fees)

    def test_book_and_quote_share_a_canonical_ghn_location_without_national_codes(self):
        cursor = Mock()
        cursor.fetchone.return_value = (4, 4, 4, 4)
        payload = AddressWrite(full_name="BookHub CI", phone="0900000000", address_detail="16 Lê Lợi",
                               ghn_province_id=1234, ghn_ward_id=321)
        with patch.object(ghn, "_match", side_effect=AssertionError("No name lookup")):
            env, location, street = _address_to_save(cursor, payload)
        self.assertEqual(env, "staging")
        self.assertEqual(street, "16 Lê Lợi")
        self.assertEqual(location, ghn.Location(1234, 321, "Huế", "Phường Thuận Hóa"))
        cursor.fetchall.assert_not_called()
        with self.assertRaises(HTTPException):
            _address_to_save(cursor, payload.model_copy(update={"ghn_ward_id": 325}))

    def test_only_store_the_street_that_was_quoted(self):
        cursor = Mock()
        cursor.fetchone.return_value = (4, 4, 4, 4)
        address = AddressWrite(full_name="BookHub CI", phone="0900000000",
                               ghn_province_id=1234, ghn_ward_id=321,
                               address_detail="16 Lê Lợi, căn 5, Phường Thuận Hóa, TP. Huế")
        _, location, street = _address_to_save(cursor, address)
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
        self.assertEqual([body["to_ward_id_v2"] for body in self.provider.fees], [321]*4)
        self.assertFalse(self.provider.shipments)

    def test_cod_and_prepaid_quotes_bind_selected_ids_and_use_ghn_names(self):
        self.provider.reject = False
        for method, cod in (("COD", [150000, 176000]), ("VNPAY", [0])):
            self.provider.fees.clear()
            payload = ShippingQuoteRequest(**dict(self.details, payment_method=method), ghn_province_id=1234, ghn_ward_id=321)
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
            for update in ({"ghn_province_id": 999}, {"ghn_ward_id": 322}, {"ghn_province_id": None},
                           {"ghn_quote": offer["quote"].replace("Thuận Hóa", "Kim Long")}):
                with self.assertRaises(HTTPException):
                    ghn.verify_quote(self.config, order.model_copy(update=update), "session")
        self.assertFalse(self.provider.shipments)
