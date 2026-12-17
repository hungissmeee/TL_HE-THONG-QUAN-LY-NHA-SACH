"""Regression coverage for the GHN staging route to Thuận Hóa in Huế."""
import io
import os
import re
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from backend import check_ghn, ghn, ghn_hue
from backend.routes.storefront import OrderCreate, ShippingQuoteRequest
from tests.test_ghn import ghn_settings


class HueGhn:
    """The two-level fee fails, one district is disabled, and another serves the same ward."""
    def __init__(self):
        self.fees = []
        self.shipments = []
        self.wards = [
            {"WardName": "Phường Vĩnh Ninh", "WardCode": "001", "SupportType": 3},
            {"WardName": "Phường Phú Hội", "WardCode": "002", "SupportType": 2},
            {"WardName": "Phường Phước Vĩnh", "WardCode": "003", "SupportType": 1},
            {"WardName": "Phường Phú Nhuận", "WardCode": "004", "SupportType": 0},
            {"WardName": "Phường Trường An", "WardCode": "005", "SupportType": 3, "Status": 2},
            {"WardName": "Phường Thuận Hòa", "WardCode": "006", "SupportType": 3},
        ]

    def __call__(self, method, url, *, params, json, **kwargs):
        if url.endswith("/province/all"):
            data = [{"name": "Huế", "_id": 1234, "status": 1}]
        elif url.endswith("/ward/all-by-province-id"):
            data = [{"name": name, "_id": code, "parent_id": 1234, "status": 1} for code, name in (
                (321, "Phường Thuận Hóa"), (322, "Xã Quảng Điền"), (323, "Phường Kim Long"))]
        elif url.endswith("/shop/all"):
            data = {"shops": [{"_id": 12345, "status": 1, "district_id": 11, "ward_code": "055"}]}
        elif url.endswith("/province"):
            data = [{"ProvinceName": "Thừa Thiên Huế", "ProvinceID": 10}]
        elif url.endswith("/district"):
            assert params == {"province_id": 10}
            data = [{"DistrictName": "Quận Thuận Hóa", "DistrictID": 111, "SupportType": 0},
                    {"DistrictName": "Thành phố Huế", "DistrictID": 123, "SupportType": 3}]
        elif url.endswith("/ward"):
            assert params == {"district_id": 123}
            data = self.wards
        elif url.endswith("/fee"):
            self.fees.append(json)
            if json["is_new_to_address"] and json["to_ward_id_v2"] in (322, 323):
                assert "to_district_id" not in json and "to_ward_code" not in json
                return httpx.Response(200, json={"code": 200, "data": {"total": 26000}})
            if json["is_new_to_address"]:
                assert json["to_ward_id_v2"] == 321
                return httpx.Response(400, json={"code": 400, "code_message": "SEND_WARD_IS_INVALID"})
            assert json["to_district_id"] == 123 and json["to_ward_code"] == "001"
            assert "to_ward_id_v2" not in json and "to_address_v2" not in json
            data = {"total": 20900}
        elif url.endswith("/create"):
            self.shipments.append(json)
            data = {"total_fee": 20900, "order_code": "MOCK-HUE-1"}
        else:
            raise AssertionError(url)
        return httpx.Response(200, json={"code": 200, "data": data})


class HueTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ghn_settings()))
        self.config = ghn.require_config()
        self.provider = HueGhn()
        self.enterContext(patch("backend.ghn.httpx.request", self.provider))

    def test_mapping_covers_each_current_commune_in_the_shop_schema(self):
        sql = (Path(__file__).parents[1] / "database/script.sql").read_text(encoding="utf-8-sig")
        catalog = re.sub(r"'\s*\+\s*N'", "", sql)
        names = re.findall(r'"province_code":"46","name":"([^"]+)"', catalog)
        self.assertEqual(len(names), 40)
        self.assertCountEqual(names, ghn_hue.FORMER_AREAS.keys())

    def test_hue_probe_is_staging_only_and_does_not_create_shipments(self):
        with patch.object(check_ghn, "problems", return_value=[]), patch("sys.stdout", new_callable=io.StringIO) as output:
            self.assertEqual(check_ghn.main(["--hue"]), 0)
            self.assertIn("20900", output.getvalue())
            self.assertNotIn(self.config.token, output.getvalue())
            with patch.dict(os.environ, {"BOOKSTORE_GHN_ENV": "production"}):
                self.assertEqual(check_ghn.main(["--hue"]), 1)
        self.assertEqual(len(self.provider.fees), 2)
        self.assertFalse(self.provider.shipments)

    def test_only_supported_members_of_the_new_ward_are_offered(self):
        options = ghn_hue.delivery_areas(self.config, "Thành phố Huế", "Phường Thuận Hóa")
        self.assertEqual({o.key for o in options}, {"123:001", "123:002"})
        self.assertEqual(ghn_hue.delivery_areas(self.config, "Đà Nẵng", "Phường Thuận Hóa"), [])
        for ward, key in (("Phường Phú Xuân", "123:001"), ("Phường Thuận Hóa", "111:001"),
                          ("Phường Thuận Hóa", "123:006"), ("Phường Thuận Hóa", "123:003")):
            with self.subTest(ward=ward, key=key), self.assertRaises(HTTPException):
                ghn_hue.resolve(self.config, "Huế", ward, key)
        self.assertFalse(self.provider.fees)

    def test_ambiguous_codes_or_names_never_select_a_route(self):
        self.provider.wards.extend([
            {"WardName": "Phường Vĩnh Ninh", "WardCode": "007", "SupportType": 3},
            {"WardName": "Phường Phú Nhuận", "WardCode": "002", "SupportType": 2},
        ])
        self.assertFalse(ghn_hue.delivery_areas(self.config, "Huế", "Phường Thuận Hóa"))

    def test_cod_and_prepaid_quotes_use_live_codes_and_bind_the_confirmed_area(self):
        cart = dict(items=[1], item_count=1, revision="a"*64, subtotal=Decimal(150000))
        area = ghn_hue.resolve(self.config, "Huế", "Phường Thuận Hóa", "123:001")
        for method, cod in (("COD", [150000, 170900]), ("VNPAY", [0])):
            self.provider.fees.clear()
            payload = ShippingQuoteRequest(province_code="46", commune_code="19789", address_detail="16 Lê Lợi",
                                           payment_method=method, cart_revision=cart["revision"], ghn_area=area.key)
            offer = ghn.quote(self.config, payload, cart, "session", "Huế", "Phường Thuận Hóa", area=area)
            self.assertEqual(offer["total"], 170900)
            self.assertEqual([f["cod_value"] for f in self.provider.fees], cod)
            order = OrderCreate(**payload.model_dump(), receiver_name="BookHub CI", receiver_phone="0900000000",
                                expected_total=offer["total"], ghn_quote=offer["quote"])
            fee, city, ward, _, district = ghn.verify_quote(self.config, order, "session")
            self.assertEqual((fee, city, district, ward), (20900, "Thừa Thiên Huế", "Thành phố Huế", "Phường Vĩnh Ninh"))
            for update in ({"ghn_area": "123:002"}, {"ghn_area": None}, {"commune_code": "19753"},
                           {"ghn_quote": offer["quote"].replace("Thành phố Huế", "Quận Thuận Hóa")}):
                with self.assertRaises(HTTPException):
                    ghn.verify_quote(self.config, order.model_copy(update=update), "session")
        self.assertFalse(self.provider.shipments)
