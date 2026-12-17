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

    def test_staff_can_request_pre_delivery_statuses_or_cancellation(self):
        for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO", "DA_HUY"):
            with self.subTest(status=status):
                self.assertEqual(OrderStatusWrite(status=status).status, status)
