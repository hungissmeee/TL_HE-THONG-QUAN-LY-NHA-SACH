"""Tests for internal-shipment gates in online order completion."""

import ast
import unittest
from pathlib import Path

from fastapi import HTTPException


SOURCE_PATH = Path(__file__).resolve().parents[1] / "backend" / "routes" / "online_orders.py"
SOURCE = SOURCE_PATH.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def _function_node(name: str) -> ast.FunctionDef:
    for node in TREE.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function not found: {name}")


def _load_standalone_function(name: str):
    node = _function_node(name)
    module = ast.Module(body=[node], type_ignores=[])
    namespace = {"HTTPException": HTTPException}
    exec(compile(module, str(SOURCE_PATH), "exec"), namespace)
    return namespace[name]


def _source_for(name: str) -> str:
    return ast.get_source_segment(SOURCE, _function_node(name)) or ""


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
        validate_manual_status = _load_standalone_function("_validate_manual_order_status")

        with self.assertRaises(HTTPException) as caught:
            validate_manual_status("DA_GIAO")

        self.assertEqual(caught.exception.status_code, 409)
        self.assertIn("vận đơn", caught.exception.detail.casefold())

    def test_other_manual_statuses_are_not_blocked_by_delivery_gate(self):
        validate_manual_status = _load_standalone_function("_validate_manual_order_status")

        for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO", "DA_HOAN_TAT"):
            with self.subTest(status=status):
                validate_manual_status(status)

    def test_order_completion_requires_successfully_delivered_internal_shipment(self):
        require_delivered_shipment = _load_standalone_function("_require_delivered_shipment")
        cursor = _ShipmentCursor()

        with self.assertRaises(HTTPException) as caught:
            require_delivered_shipment(cursor, "DH0001")

        self.assertEqual(caught.exception.status_code, 409)
        self.assertIn("giao thành công", caught.exception.detail)
        self.assertIn("dbo.VAN_DON", cursor.query)
        self.assertIn("TRANGTHAI = 'GIAO_THANH_CONG'", cursor.query)
        self.assertEqual(cursor.params, ("DH0001",))

    def test_order_can_be_completed_when_internal_shipment_is_delivered(self):
        require_delivered_shipment = _load_standalone_function("_require_delivered_shipment")
        cursor = _ShipmentCursor(shipment=(123,))

        require_delivered_shipment(cursor, "DH0001")

        self.assertEqual(cursor.params, ("DH0001",))

    def test_order_status_endpoint_uses_delivery_guards(self):
        source = _source_for("update_online_order_status")

        self.assertIn("_validate_manual_order_status(payload.status)", source)
        self.assertIn("_require_delivered_shipment(cursor, order_code)", source)

    def test_shipment_success_updates_parent_order_to_delivered(self):
        source = _source_for("update_online_shipment_status")

        self.assertIn('if payload.status == "GIAO_THANH_CONG":', source)
        self.assertIn("SET TRANGTHAI = 'DA_GIAO'", source)
        self.assertIn("WHERE MADH = ? AND TRANGTHAI = 'DANG_GIAO'", source)


if __name__ == "__main__":
    unittest.main()
