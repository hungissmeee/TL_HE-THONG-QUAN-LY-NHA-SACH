"""Validate staff order updates through the same router used by the web app."""

import unittest
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app import get_authenticated_context
from backend.routes.online_orders import OrderStatusWrite, router


class OrderDeliveryRulesTests(unittest.TestCase):
    def test_staff_cannot_mark_order_delivered_or_completed_manually(self):
        context = Mock(principal={"user": {"username": "admin"}, "permissions": ["online_orders"]})
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_authenticated_context] = lambda: context
        with TestClient(app) as client:
            for status in ("DA_GIAO", "DA_HOAN_TAT"):
                with self.subTest(status=status):
                    response = client.patch("/api/v1/online-orders/DH01/status", json={"status": status})
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(response.json()["detail"][0]["loc"], ["body", "status"])
        context.db.get_connection.assert_not_called()

    def test_only_an_order_cancellation_accepts_a_public_reason(self):
        context = Mock(principal={"user": {"username": "admin"}, "permissions": ["online_orders"]})
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_authenticated_context] = lambda: context
        base = "/api/v1/online-orders/DH01"
        with TestClient(app) as client:
            for payload in ({}, {"reason": " "}, {"reason": "x" * 501}, {"reason": "📖" * 251},
                            {"reason": "x", "note": "private"}, {"reason": "x", "shipment_id": 0}):
                self.assertEqual(client.post(base + "/cancel", json=payload).status_code, 422)
            self.assertEqual(client.patch(base + "/status", json={"status": "DA_HUY"}).status_code, 422)
            for action in ("cancel", "redeliver"):
                self.assertEqual(client.post(base + "/ghn/1/" + action).status_code, 422)
            res = client.post(base + "/reconcile", json={"action": "redeliver", "reference": "abc"})
            self.assertEqual(res.status_code, 422)
            context.principal["user"] = {"username": "warehouse", "role": "Nhân viên kho"}
            self.assertEqual(client.post(base + "/cancel", json={"reason": "Hết hàng"}).status_code, 403)
        context.db.get_connection.assert_not_called()

    def test_staff_can_request_pre_delivery_statuses(self):
        for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO"):
            with self.subTest(status=status):
                self.assertEqual(OrderStatusWrite(status=status).status, status)
