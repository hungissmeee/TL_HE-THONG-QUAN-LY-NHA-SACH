"""The staging switch probe may query the catalog and preview, never submit a pickup."""
import io
import os
import unittest
from decimal import Decimal
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from backend import ghn, ghn_staging
from tests.test_ghn import ghn_settings


def ok(data):
    return httpx.Response(200, json={"code": 200, "data": data})


class StagingDispatch(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ghn_settings()))
        self.config = ghn.require_config()
        self.console = self.enterContext(patch("sys.stdout", new_callable=io.StringIO))
        self.send = self.enterContext(patch("backend.ghn.httpx.request"))
        self.connect = self.enterContext(patch("backend.ghn_staging.connect_online_database"))
        self.db = self.connect.return_value
        self.db.cursor.return_value.fetchone.side_effect = [
            ("DHCI", "DANG_GIAO", "COD_CHO_THU", "Private recipient", "0900000000",
             "Private street", Decimal(171800), "City", "Ward", 450, 28, 22, 4, 150000, "District"), None]
        self.shop = dict(_id=56789, client_id=101, name="B", address="Private pickup", phone="Private phone",
                         ward_code="005", district_id=9, status=1)
        self.source = dict(self.shop, _id=self.config.shop_id, district_id=123, name="Đà Nẵng")
        self.catalog = [
            ok({"shops": [self.source, self.shop, dict(self.shop, _id=5, client_id=777),
                           dict(self.shop, _id=6, status=2), dict(self.shop, _id=7, district_id=10)]}),
            ok([{"ProvinceName": "Thành phố Đà Nẵng", "ProvinceID": 8}]),
            ok([{"DistrictID": 9, "SupportType": 3}, {"DistrictID": 10, "SupportType": 2}])]
        self.args = ["DHCI", "--city", "Đà Nẵng"]

    def test_existing_shop_uses_candidate_header_only_for_preview(self):
        self.send.side_effect = [*self.catalog, ok({"total_fee": 22500, "order_code": ""})]
        with patch("builtins.input", return_value="1"):
            self.assertEqual(ghn_staging.main(self.args), 0)
        self.assertEqual(self.send.call_count, 4)
        post = self.send.call_args
        self.assertEqual(post.args, ("POST", ghn.GATEWAYS["staging"] + ghn.PREVIEW_PATH))
        self.assertEqual(post.kwargs["headers"]["ShopId"], str(self.shop["_id"]))
        self.assertEqual(post.kwargs["json"]["client_order_code"], "BH-DHCI-0")
        self.assertEqual(post.kwargs["json"]["cod_amount"], 171800)
        self.assertEqual(post.kwargs["json"]["to_address"], "Private street, Ward, District, City")
        self.assertEqual(self.config, ghn.require_config())
        self.db.commit.assert_not_called()
        self.db.close.assert_called_once()
        self.assertNotIn("Private", self.console.getvalue())
        self.assertIn("preview=22500", self.console.getvalue())
        self.assertNotIn("2. ", self.console.getvalue())

    def test_explain_filtered_shops_and_compare_numeric_ids_from_both_catalogs(self):
        replies = [
            ok({"shops": [self.source, dict(self.shop, client_id="101", district_id="9"),
                           dict(self.shop, _id=2, client_id=None), dict(self.shop, _id=3, phone="")]}),
            self.catalog[1], ok([{"DistrictID": 9, "ProvinceID": "8", "SupportType": "3"}])]
        self.send.side_effect = replies
        options = ghn_staging.existing_shops(self.config, "Đà Nẵng")
        self.assertEqual(list(options), [self.shop["_id"]])
        output = self.console.getvalue()
        self.assertIn("không xác minh được chủ tài khoản", output)
        self.assertIn("thiếu phone", output)
        self.assertIn("ngoài danh mục", output)
        self.assertNotIn("Private", output)
        self.connect.assert_not_called()

    def test_no_registration_or_dispatch_on_cancel_wrong_city_or_production(self):
        with patch.dict(os.environ, BOOKSTORE_GHN_ENV="production"):
            self.assertEqual(ghn_staging.main(self.args), 1)
        self.send.assert_not_called()
        self.send.side_effect = [*self.catalog[:2], ok([])]
        self.assertEqual(ghn_staging.main(self.args), 1)
        self.connect.assert_not_called()
        self.send.side_effect = self.catalog
        with patch("builtins.input", return_value=""):
            self.assertEqual(ghn_staging.main(self.args), 1)
        self.assertTrue(all(call.args[0] == "GET" for call in self.send.call_args_list))

    def test_rejected_warehouse_has_actionable_error_without_leaking_or_replaying(self):
        receiver = ghn.shipment_receiver("Private recipient", "0900000000", "Private street", "Ward", "District", "City")
        for call in (ghn.preview_shipment, ghn.create):
            for reason, status in (("Lỗi hệ thống - không lấy được thông tin kho", 503), ("khác", 502)):
                self.send.reset_mock()
                self.send.return_value = httpx.Response(400, json={
                    "code": 400, "code_message": "SERVER_ERR_COMMON", "message": reason + " Private phone"})
                with self.assertLogs("bookstore.ghn") as logs, self.assertRaises(HTTPException) as caught:
                    call(self.config, "BH-DHCI-0", receiver, ghn.parcel(1, Decimal(150000)), 171800)
                self.assertEqual(caught.exception.status_code, status)
                if status == 503:
                    self.assertIn("thông tin kho", caught.exception.detail)
                self.assertIn("SERVER_ERR_COMMON", logs.output[0])
                self.assertNotIn("Private", logs.output[0] + caught.exception.detail)
                self.send.assert_called_once()
