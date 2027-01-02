"""Gateway transport fixtures and authorization boundaries for POS only."""
import json
import os
import unittest
from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qsl, urlsplit

from fastapi import HTTPException

from backend import pos_payments, pos_qr, vnpay
from backend.online_time import vietnam_now


class HostedQrTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "BOOKSTORE_VNPAY_TMN_CODE": "TESTONLY",
            "BOOKSTORE_VNPAY_HASH_SECRET": "fixture-only",
            "BOOKSTORE_VNPAY_PAYMENT_URL": "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
            "BOOKSTORE_VNPAY_RETURN_URL": "https://example.test/return",
            "BOOKSTORE_VNPAY_IPN_URL": "https://example.test/ipn",
            "BOOKSTORE_ONLINE_SQL_USER": "fixture", "BOOKSTORE_ONLINE_SQL_PASSWORD": "fixture",
            "BOOKSTORE_GHN_ENV": "staging", "BOOKSTORE_POS_VNPAY_ENABLED": "1",
            "BOOKSTORE_POS_VNPAY_GENQR": "1", "BOOKSTORE_POS_VNPAY_SIMULATE": "0",
        }))
        self.ref = "POS" + "B"*20
        self.payment = dict(reference=self.ref, amount=Decimal("74000"), created_at=vietnam_now(),
                            expires_at=vietnam_now()+timedelta(minutes=10), status="CHO_THANH_TOAN")
        self.store = self.enterContext(patch.object(pos_qr, "_store"))
        self.store.side_effect = lambda ref, action, content=None: (
            {"state": "claimed"} if action == "claim" else
            {"state": "ready", "content": content} if content else {"state": "error"})
        self.gateway = self.enterContext(patch.object(pos_qr, "HTTPSConnection"))
        self.client = self.gateway.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.response.headers.get_content_type.return_value = "application/json"

    def generate(self, **changes):
        return pos_qr.generate({**self.payment, **changes}, "127.0.0.1")

    def test_server_calls_signed_get_and_only_returns_content(self):
        content = "TEST"*45
        self.response.read.return_value = json.dumps({"code": "00", "message": "OK", "qrcontent": content})
        self.assertEqual(self.generate(), {"state": "ready", "content": content})
        self.gateway.assert_called_once_with("sandbox.vnpayment.vn", None, timeout=6)
        method, target = self.client.request.call_args.args
        self.assertEqual((method, urlsplit(target).path), ("GET", "/paymentv2/vpcpay.html"))
        params = dict(parse_qsl(urlsplit(target).query))
        self.assertTrue(vnpay.verify_response(params, "fixture-only"))
        self.assertEqual(params["vnp_TxnRef"], self.ref)
        self.assertEqual(params["vnp_Amount"], "7400000")
        self.assertEqual(params["vnp_Command"], "genqr")

    def test_redirect_non_json_gateway_error_or_invalid_content_never_become_qr(self):
        for status, mime, data in [
            (302, "application/json", "{}"), (200, "text/html", "<html>PAY</html>"),
            (200, "application/json", "broken"), (200, "application/json", "[]"),
            (200, "application/json", json.dumps({"code": "01", "qrcontent": "Q"*170})),
            (200, "application/json", json.dumps({"code": "00", "qrcontent": "https://"+"q"*170})),
            (200, "application/json", json.dumps({"code": "00", "qrcontent": ""})),
        ]:
            with self.subTest(status=status, mime=mime, data=data):
                self.response.status = status
                self.response.headers.get_content_type.return_value = mime
                self.response.read.return_value = data.encode()
                self.assertEqual(self.generate()["state"], "error")
                self.store.assert_called_with(self.ref, "finish", None)

    def test_unanswered_request_is_not_released_for_duplicate_submission(self):
        self.client.getresponse.side_effect = TimeoutError()
        self.assertEqual(self.generate()["state"], "error")
        self.store.assert_called_with(self.ref, "finish", None)
        self.client.connect.side_effect = TimeoutError()
        self.assertEqual(self.generate()["state"], "retry")
        self.store.assert_called_with(self.ref, "unsent")
        self.client.request.assert_called_once()

    def test_no_gateway_for_closed_expired_cached_or_invalid_payment(self):
        for status in ("THANH_CONG", "DA_HUY", "HET_HAN", "CAN_DOI_SOAT", "THAT_BAI"):
            self.assertEqual(self.generate(status=status)["state"], "closed")
        self.assertEqual(self.generate(expires_at=vietnam_now())["state"], "closed")
        with self.assertRaises(ValueError):
            self.generate(amount=Decimal("1000.5"))
        self.store.assert_not_called()
        self.store.side_effect = None
        self.store.return_value = {"state": "pending"}
        self.assertEqual(self.generate()["state"], "pending")
        self.gateway.assert_not_called()

    def test_simulation_is_opt_in_staging_only_and_separate_from_gateway_refs(self):
        test_ref = "POST" + "C"*19
        self.assertEqual(pos_payments.mode(), "sandbox")
        for change in ({"BOOKSTORE_GHN_ENV": "production"}, {"BOOKSTORE_POS_VNPAY_GENQR": "1"},
                       {"BOOKSTORE_VNPAY_PAYMENT_URL": "https://live.example.test/paymentv2/vpcpay.html"},
                       {"BOOKSTORE_POS_VNPAY_ENABLED": "0"}):
            with patch.dict(os.environ, {"BOOKSTORE_POS_VNPAY_SIMULATE": "1",
                                         "BOOKSTORE_POS_VNPAY_GENQR": "0", **change}):
                self.assertEqual(pos_payments.mode(), "disabled")
                with self.assertRaises(HTTPException):
                    pos_payments.simulate(None, test_ref)
        with patch.dict(os.environ, {"BOOKSTORE_POS_VNPAY_SIMULATE": "1", "BOOKSTORE_POS_VNPAY_GENQR": "0"}):
            self.assertEqual(pos_payments.mode(), "simulation")
            self.assertEqual(pos_payments.display(self.payment)["mode"], "disabled")
            with self.assertRaises(HTTPException):
                pos_payments.simulate(None, self.ref)
            self.assertEqual(self.generate()["state"], "closed")
        self.gateway.assert_not_called()

    def test_pending_or_suspect_ipn_cannot_unlock_stock(self):
        connection = MagicMock()
        for status in ("01", "04", "07", "00"):
            code, _ = pos_payments.verified_ipn(connection, {
                "vnp_TxnRef": self.ref, "vnp_OrderInfo": vnpay.order_info(self.ref, self.ref),
                "vnp_Amount": "7400000", "vnp_ResponseCode": "07", "vnp_TransactionStatus": status,
            })
            self.assertEqual(code, "99")
        connection.cursor.assert_not_called()
