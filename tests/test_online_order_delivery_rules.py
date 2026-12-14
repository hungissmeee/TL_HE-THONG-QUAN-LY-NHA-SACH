"""Tests for internal-shipment gates in online order completion."""

import inspect
import unittest

from fastapi import HTTPException

from backend.routes.online_orders import (
    _require_delivered_shipment,
    _validate_manual_order_status,
    update_online_order_status,
    update_online_shipment_status,
)


class _ShipmentCursor:
    def __init__(self, shipment=None):
        self.shipment = shipment
        self.query = None
        self.params = None

    def execute(self, query, *params):
        self.query = query
        self.params = params
        return self

    def fetchone(self):
        return self.shipment


class InternalDeliveryRulesTests(unittest.TestCase):
    def test_order_cannot_be_marked_delivered_manually(self):
        with self.assertRaises(HTTPException) as caught:
            _validate_manual_order_status("DA_GIAO")

        self.assertEqual(caught.exception.status_code, 409)
        self.assertIn("vận đơn", caught.exception.detail.casefold())

    def test_other_manual_statuses_are_not_blocked_by_delivery_gate(self):
        for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO", "DA_HOAN_TAT"):
            with self.subTest(status=status):
                _validate_manual_order_status(status)

    def test_order_completion_requires_successfully_delivered_internal_shipment(self):
        cursor = _ShipmentCursor()

        with self.assertRaises(HTTPException) as caught:
            _require_delivered_shipment(cursor, "DH0001")

        self.assertEqual(caught.exception.status_code, 409)
        self.assertIn("giao thành công", caught.exception.detail)
        self.assertIn("dbo.VAN_DON", cursor.query)
        self.assertIn("TRANGTHAI = 'GIAO_THANH_CONG'", cursor.query)
        self.assertEqual(cursor.params, ("DH0001",))

    def test_order_can_be_completed_when_internal_shipment_is_delivered(self):
        cursor = _ShipmentCursor(shipment=(123,))

        _require_delivered_shipment(cursor, "DH0001")

        self.assertEqual(cursor.params, ("DH0001",))

    def test_order_status_endpoint_uses_delivery_guards(self):
        source = inspect.getsource(update_online_order_status)

        self.assertIn("_validate_manual_order_status(payload.status)", source)
        self.assertIn("_require_delivered_shipment(cursor, order_code)", source)

    def test_shipment_success_updates_parent_order_to_delivered(self):
        source = inspect.getsource(update_online_shipment_status)

        self.assertIn("if payload.status == \"GIAO_THANH_CONG\":", source)
        self.assertIn("SET TRANGTHAI = 'DA_GIAO'", source)
        self.assertIn("WHERE MADH = ? AND TRANGTHAI = 'DANG_GIAO'", source)


if __name__ == "__main__":
    unittest.main()
