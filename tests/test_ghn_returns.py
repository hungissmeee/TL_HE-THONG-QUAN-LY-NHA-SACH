"""Reverse parcels have their own addresses, COD, quote and carrier identity."""
import os
import time
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from fastapi import HTTPException

from backend import ghn, ghn_returns
from tests.test_ghn import ghn_settings


class ReturnPickupTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, ghn_settings()))
        self.db = Mock()
        self.warehouse = dict(_id=12345, status=1, district_id=1452, ward_code="21007", name="Kho sách",
                              phone="0901234567", address="7 Thành Thái, Phường 10, Quận 10, TP. Hồ Chí Minh, Vietnam")
        customer = SimpleNamespace(MADH="DH01", MA_VAN_DON=None, TEN_NGUOI_NHAN="Lê An",
                                   NOI_BO=0, MA_GIAO="GHN01", MA_YEU_CAU=None, BEN_TRA_PHI="seller",
                                   SDT_NGUOI_NHAN="0900000001", DIA_CHI_GIAO_HANG="5 Lê Lợi",
                                   TENPX="Phường Thuận Hóa", TINH="Thành phố Huế")
        self.customer = customer
        cursor = self.db.cursor.return_value
        cursor.fetchone.side_effect = [customer, (0,), customer, (0,), (1,), (1,)]
        cursor.fetchall.return_value = [("S", 2, Decimal(100000), Decimal(25000), 3, "Sách")]
        self.sent = []

        def carrier(method, url, **kwargs):
            if url.endswith(ghn.SHOP_LIST):
                self.assertEqual(method, "GET")
                data = {"shops": [dict(self.warehouse, _id=2, name="Other"), self.warehouse]}
            else:
                self.assertEqual(method, "POST")
                self.sent.append((url, kwargs["json"]))
                self.assertTrue(url.endswith((ghn.PREVIEW_PATH, ghn.CREATE_PATH)))
                data = dict(order_code="" if url.endswith(ghn.PREVIEW_PATH) else "REVERSE1", total_fee=21000)
            return httpx.Response(200, json={"code": 200, "data": data})

        self.enterContext(patch("backend.ghn.httpx.request", carrier))

    def preview(self):
        offer = ghn_returns.preview(self.db, "DH01", 7)
        return ghn_returns.PickupConfirmation(**{k: offer[k] for k in ("signature", "expires", "carrier_fee")},
                                              confirm_ghn=True)

    def test_preview_and_create_use_the_same_customer_to_shop_route(self):
        ticket = self.preview()
        self.assertEqual(len(self.sent), 1)
        result = ghn_returns.create(self.db, "DH01", 7, ticket)
        self.assertEqual(result, dict(tracking_code="REVERSE1", shipping_fee=21000, ghn_status="ready_to_pick"))
        (preview_url, preview), (create_url, body) = self.sent
        self.assertTrue(preview_url.endswith(ghn.PREVIEW_PATH))
        self.assertTrue(create_url.endswith(ghn.CREATE_PATH))
        self.assertEqual(body, preview)
        self.assertEqual(body["client_order_code"], "BHR-DH01-7")
        self.assertEqual(body["to_name"], "Kho sách")
        self.assertEqual(body["to_province_name"], "TP. Hồ Chí Minh")
        self.assertTrue(body["is_new_from_address"])
        self.assertFalse(body["is_new_to_address"])
        self.assertEqual(body["from_phone"], "0900000001")
        self.assertEqual(body["from_address"], "5 Lê Lợi, Phường Thuận Hóa, Thành phố Huế")
        self.assertEqual(body["return_address"], body["from_address"])
        self.assertEqual((body["cod_amount"], body["payment_type_id"]), (0, 2))
        self.assertEqual(body["insurance_value"], 183333)
        self.assertEqual(body["items"], [dict(code="S", quantity=2, name="Sách")])
        self.assertIn("sp_LuuVanDonTra", self.db.cursor.return_value.execute.call_args.args[0])

    def test_local_pickup_uses_original_fee_and_no_carrier_even_when_disabled(self):
        self.customer.NOI_BO = 1
        self.customer.MA_GIAO = "NB-DH01"
        self.customer.PHI_VAN_CHUYEN = Decimal("24000")
        with patch.object(ghn, "request", side_effect=AssertionError("unexpected GHN request")):
            offer = ghn_returns.preview(self.db, "DH01", 7)
            self.assertTrue(offer["internal_shipping"])
            self.assertEqual(offer["carrier_fee"], 24000)
            ticket = ghn_returns.PickupConfirmation(
                **{k: offer[k] for k in ("signature", "expires", "carrier_fee")}, confirm_internal=True)
            result = ghn_returns.create(self.db, "DH01", 7, ticket)
        self.assertEqual(result, dict(tracking_code="NB-TRA-DH01-7", shipping_fee=24000, ghn_status="ready_to_pick"))
        self.assertEqual(self.db.commit.call_count, 3)  # two reads, one transaction for reserve + save

    def test_buyer_pays_as_sender_and_no_cod_is_collected(self):
        offer = ghn_returns.preview(self.db, "DH01", 7, ghn_returns.PickupOptions(fee_payer="buyer"))
        ticket = ghn_returns.PickupConfirmation(
            **{k: offer[k] for k in ("signature", "expires", "carrier_fee", "fee_payer")}, confirm_ghn=True)
        ghn_returns.create(self.db, "DH01", 7, ticket)
        self.assertEqual(offer["fee_payer"], "buyer")
        self.assertEqual([body["payment_type_id"] for _, body in self.sent], [1, 1])
        self.assertEqual([body["cod_amount"] for _, body in self.sent], [0, 0])
        reserve = next(c for c in self.db.cursor.return_value.execute.call_args_list if "sp_DatLayHangTra" in c.args[0])
        self.assertEqual(reserve.args[-1], "buyer")

    def test_payer_cannot_change_after_preview_or_during_recovery(self):
        ticket = self.preview().model_copy(update={"fee_payer": "buyer"})
        with self.assertRaises(HTTPException) as error:
            ghn_returns.create(self.db, "DH01", 7, ticket)
        self.assertEqual(error.exception.status_code, 409)
        self.customer.MA_YEU_CAU = "BHR-DH01-7"
        self.db.cursor.return_value.fetchone.side_effect = [self.customer]
        with self.assertRaises(HTTPException) as error:
            ghn_returns.preview(self.db, "DH01", 7, ghn_returns.PickupOptions(fee_payer="buyer"))
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(len(self.sent), 1)

    def test_internal_buyer_quote_requires_the_same_payer(self):
        self.customer.NOI_BO = 1
        self.customer.MA_GIAO = "NB-DH01"
        self.customer.PHI_VAN_CHUYEN = Decimal("24000")
        offer = ghn_returns.preview(self.db, "DH01", 7, ghn_returns.PickupOptions(fee_payer="buyer"))
        ticket = ghn_returns.PickupConfirmation(
            **{k: offer[k] for k in ("signature", "expires", "carrier_fee", "fee_payer")}, confirm_internal=True)
        self.assertEqual(ghn_returns.create(self.db, "DH01", 7, ticket)["shipping_fee"], 24000)
        self.assertFalse(self.sent)

    def test_internal_shipment_cannot_fall_through_to_production(self):
        self.customer.NOI_BO = 1
        self.customer.MA_GIAO = "NB-DH01"
        with (patch.dict(os.environ, BOOKSTORE_GHN_ENV="production"),
              patch.object(ghn, "request", side_effect=AssertionError("unexpected GHN request")),
              self.assertRaises(HTTPException) as error):
            self.preview()
        self.assertEqual(error.exception.status_code, 409)

    def test_prior_carrier_reservation_on_internal_order_keeps_its_original_partner_code(self):
        self.customer.NOI_BO = 1
        self.customer.MA_GIAO = "NB-DH01"
        self.customer.MA_YEU_CAU = "BHR-DH01-7"
        self.preview()
        self.assertEqual(self.sent[0][1]["client_order_code"], "BHR-DH01-7")

    def test_warehouse_changed_after_preview_needs_new_confirmation(self):
        ticket = self.preview()
        self.warehouse.update(phone="0901234568")
        with self.assertRaises(HTTPException) as error:
            ghn_returns.create(self.db, "DH01", 7, ticket)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(len(self.sent), 1)

    def test_expired_quote_is_not_sent(self):
        ticket = self.preview()
        with patch.object(time, "time", return_value=ticket.expires), self.assertRaises(HTTPException):
            ghn_returns.create(self.db, "DH01", 7, ticket)
        self.assertEqual(len(self.sent), 1)

    def test_incomplete_shop_cannot_default_to_pickup_at_the_warehouse(self):
        self.warehouse.update(phone="")
        with self.assertRaises(HTTPException):
            self.preview()
        self.assertFalse(self.sent)

    def test_free_return_items_do_not_change_forward_parcel_policy(self):
        with self.assertRaises(HTTPException):
            ghn.parcel(1, Decimal(0))
        self.assertEqual(ghn.parcel(1, Decimal(0), allow_zero=True)["insurance_value"], 0)
