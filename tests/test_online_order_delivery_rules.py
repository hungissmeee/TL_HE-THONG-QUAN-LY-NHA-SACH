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


class InternalDeliveryRulesTests(unittest.TestCase):
    def test_staff_cannot_mark_order_delivered_or_completed_manually(self):
        validate_manual_status = _load_standalone_function("_validate_manual_order_status")

        for status in ("DA_GIAO", "DA_HOAN_TAT"):
            with self.subTest(status=status):
                with self.assertRaises(HTTPException) as caught:
                    validate_manual_status(status)
                self.assertEqual(caught.exception.status_code, 409)

    def test_staff_can_update_pre_delivery_statuses(self):
        validate_manual_status = _load_standalone_function("_validate_manual_order_status")

        for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO", "DA_HUY"):
            with self.subTest(status=status):
                validate_manual_status(status)

    def test_order_status_endpoint_uses_manual_completion_guard(self):
        source = _source_for("update_online_order_status")

        self.assertIn("_validate_manual_order_status(payload.status)", source)
        self.assertNotIn("_require_delivered_shipment", source)

    def test_shipment_success_updates_parent_order_to_delivered(self):
        source = _source_for("update_online_shipment_status")

        self.assertIn('if payload.status == "GIAO_THANH_CONG":', source)
        self.assertIn("SET TRANGTHAI = 'DA_GIAO'", source)
        self.assertIn("WHERE MADH = ? AND TRANGTHAI = 'DANG_GIAO'", source)


if __name__ == "__main__":
    unittest.main()
