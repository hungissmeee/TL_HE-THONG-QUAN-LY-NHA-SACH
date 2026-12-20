"""Offline tests for selecting and registering a GHN staging pickup point."""
import io
import os
import unittest
from unittest.mock import patch

import httpx

from backend import check_ghn, ghn, setup_ghn_shop
from tests.test_ghn import ghn_settings


def ok(data):
    return httpx.Response(200, json={"code": 200, "data": data})


class StagingShopTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ghn_settings()))
        self.output = self.enterContext(patch("sys.stdout", new_callable=io.StringIO))
        self.send = self.enterContext(patch("backend.ghn.httpx.request"))
        self.current = {"_id": 12345, "status": 1, "name": "BookHub", "phone": "0900000000",
                        "address": "", "district_id": 0, "ward_code": ""}
        self.complete = {**self.current, "_id": 4321, "address": "Kho thử nghiệm",
                         "district_id": 1452, "ward_code": "00123"}
        self.catalog = [
            ok({"shops": [self.current]}),
            ok([{"ProvinceName": "Thành phố A", "ProvinceID": 202}]),
            ok([{"DistrictName": "Huyện không lấy hàng", "DistrictID": 99, "SupportType": 2},
                {"DistrictName": "Quận B", "DistrictID": 1452, "SupportType": 3}]),
            ok([{"WardName": "Phường không lấy hàng", "WardCode": "123", "SupportType": 0},
                {"WardName": "Phường C", "WardCode": "00123", "SupportType": 1}]),
        ]
        self.inputs = ["1", "1", "1", "Số 7 đường D", "", "", "TAO"]

    def test_setup_registers_once_and_verifies_fee_for_new_id(self):
        self.send.side_effect = [*self.catalog, ok({"shop_id": 4321}),
            ok({"shops": [self.current, self.complete]}),
            ok([{"ProvinceName": "Hồ Chí Minh", "ProvinceID": 202}]),
            ok([{"DistrictName": "Quận 3", "DistrictID": 1444, "SupportType": 3}]),
            ok([{"WardName": "Phường Võ Thị Sáu", "WardCode": "90795", "SupportType": 2}]),
            ok([{"service_type_id": 2}]), ok({"total": 20000}), ok({"total": 20000})]
        with patch("builtins.input", side_effect=self.inputs):
            self.assertEqual(setup_ghn_shop.main(), 0)
        calls = self.send.call_args_list
        self.assertEqual([c.args[1].rsplit("/", 1)[1] for c in calls],
                         ["all", "province", "district", "ward", "register", "all", "province", "district", "ward", "available-services", "fee", "fee"])
        self.assertEqual(calls[2].kwargs["params"], {"province_id": 202})
        self.assertEqual(calls[3].kwargs["params"], {"district_id": 1452})
        register = calls[4]
        self.assertEqual(register.args, ("POST", ghn.GATEWAYS["staging"] + ghn.SHOP_REGISTER))
        self.assertEqual(register.kwargs["headers"]["ShopId"], "12345")
        self.assertEqual(register.kwargs["json"], {
            "district_id": 1452, "ward_code": "00123", "name": "BookHub", "phone": self.current["phone"],
            "address": "Số 7 đường D, Phường C, Quận B, Thành phố A",
        })
        self.assertEqual(calls[-1].kwargs["headers"]["ShopId"], "4321")
        self.assertEqual(calls[-1].kwargs["json"]["cod_value"], 170000)
        self.assertEqual(ghn.require_config().shop_id, 12345)
        output = self.output.getvalue()
        self.assertIn("BOOKSTORE_GHN_SHOP_ID=4321", output)
        self.assertIn("20000", output)
        for value in (ghn.require_config().token, self.current["phone"], "không lấy hàng"):
            self.assertNotIn(value, output)

    def test_choosing_existing_shop_never_registers(self):
        self.send.return_value = ok({"shops": [self.current, self.complete]})
        with (patch("builtins.input", return_value="4321"),
              patch.object(check_ghn, "check_api", return_value=True) as verify):
            self.assertEqual(setup_ghn_shop.main(), 0)
        self.send.assert_called_once()
        self.assertEqual(verify.call_args.args[0].shop_id, 4321)

    def test_cancel_or_invalid_consent_never_submits(self):
        for confirmation in ("", "Y", "tao"):
            self.send.side_effect = self.catalog
            with patch("builtins.input", side_effect=[*self.inputs[:-1], confirmation]):
                self.assertEqual(setup_ghn_shop.main(), 1)
        self.assertTrue(all(call.args[0] == "GET" for call in self.send.call_args_list))

    def test_production_and_inactive_shop_blocked_before_address_input(self):
        with patch.dict(os.environ, {"BOOKSTORE_GHN_ENV": "production"}):
            self.assertEqual(setup_ghn_shop.main(), 1)
        self.send.assert_not_called()
        self.send.return_value = ok({"shops": [dict(self.current, status=2)]})
        self.assertEqual(setup_ghn_shop.main(), 1)
        self.send.assert_called_once()

    def test_lost_or_invalid_register_response_never_replays_or_invents_id(self):
        for reply in (httpx.ReadTimeout("private"), ok({"shop_id": 0}), ok({"shop_id": "private"})):
            self.send.reset_mock()
            self.send.side_effect = [*self.catalog, reply]
            with patch("builtins.input", side_effect=self.inputs):
                self.assertEqual(setup_ghn_shop.main(), 1)
            self.assertEqual(self.send.call_count, 5)
            self.assertNotIn("BOOKSTORE_GHN_SHOP_ID=", self.output.getvalue())
            self.assertNotIn("private", self.output.getvalue())
            self.assertIn("--shops", self.output.getvalue())

    def test_diagnostics_do_not_register_when_address_is_absent(self):
        self.send.side_effect = [
            self.catalog[0],
            httpx.Response(400, json={"code": 400, "code_message": "SHOP_INFO_ERROR"}),
        ]
        with (patch.object(check_ghn, "problems", return_value=[]),
              patch("backend.ghn.selected_location", return_value=ghn.Location(202, 1444, "90795", "City", "Q", "Ward"))):
            self.assertEqual(check_ghn.main(["--api"]), 1)
        self.assertIn("address, district_id, ward_code", self.output.getvalue())
        self.assertIn("python -m backend.setup_ghn_shop", self.output.getvalue())
        self.assertIn("SHOP_INFO_ERROR", self.output.getvalue())
        self.assertEqual(self.send.call_count, 2)
        self.assertTrue(self.send.call_args.args[1].endswith("/fee"))
