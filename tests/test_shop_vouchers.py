"""Voucher arithmetic and input validation independent of the shipping provider."""

import unittest
from decimal import Decimal
from unittest.mock import Mock

from fastapi import HTTPException

from backend.shop_vouchers import apply_voucher
from core.khuyen_mai.service import KhuyenMaiService


class ShopVoucherTests(unittest.TestCase):
    def test_whole_order_rounding_is_stable_and_matches_the_total(self):
        cart = {code: (Decimal("10005"), 1) for code in ("C", "A", "B")}
        for scope in ("shop", "both"):
            cursor = Mock()
            cursor.fetchall.return_value = [("KM1", Decimal("10"), scope, None, None, None, 0)]
            discount = apply_voucher(cursor, "GIO10", cart)
            self.assertEqual(discount.total, 3002)
            self.assertEqual(discount.lines, {"A": 1001, "B": 1000, "C": 1001})
            self.assertEqual(discount, apply_voucher(cursor, "GIO10", dict(reversed(list(cart.items())))))

    def test_mixed_rules_only_apply_to_matching_products(self):
        cart = {"A": (Decimal("10001"), 3), "B": (Decimal("20000"), 2), "C": (Decimal("50000"), 1)}
        cursor = Mock()
        cursor.fetchall.return_value = [
            ("KM1", 0, "items", "A", "percent", Decimal("50"), 0),
            ("KM1", 0, "items", "B", "amount", Decimal("3000"), 0),
        ]
        discount = apply_voucher(cursor, "SACH", cart)
        self.assertEqual(discount.lines, {"A": 15002, "B": 6000})
        self.assertEqual(discount.total, 21002)
        cart["B"] = Decimal("3000"), 2
        with self.assertRaises(HTTPException):
            apply_voucher(cursor, "SACH", cart)

    def test_unavailable_or_ineligible_code_requires_an_explicit_change(self):
        cursor = Mock()
        lines = {"A": (Decimal("20000"), 1)}
        self.assertEqual(apply_voucher(cursor, None, lines).total, 0)
        cursor.execute.assert_not_called()
        for rules in ([], [("KM1", 0, "items", None, None, None, 0)], [("KM2", 5, "pos", None, None, None, 0)]):
            cursor.fetchall.return_value = rules
            with self.assertRaises(HTTPException) as exc:
                apply_voucher(cursor, "SACH", lines)
            self.assertEqual(exc.exception.status_code, 409)

    def test_inclusive_minimum_applies_to_all_merchandise_before_discount(self):
        cursor = Mock()
        for scope in ("items", "shop", "both"):
            cursor.fetchall.return_value = [("KM1", Decimal(10), scope, "A", "amount", Decimal(10000), 300000)]
            cart = {"A": (Decimal(125000), 2)}
            with self.assertRaises(HTTPException) as exc:
                apply_voucher(cursor, "SACH", cart)
            self.assertIn("Mua thêm 50.000 đ", exc.exception.detail)
            cart["B"] = Decimal(50000), 1
            self.assertEqual(apply_voucher(cursor, "SACH", cart).total, 20000 if scope == "items" else 30000)

    def test_invalid_or_duplicate_item_rules_are_rejected(self):
        rule = {"product_code": "SP1", "kind": "percent", "value": 20}
        for items in ([], [rule, dict(rule, product_code="sp1")], [dict(rule, value=100)],
                      [dict(rule, kind="amount", value="5.5")], [dict(rule, value=0)]):
            with self.assertRaises(ValueError):
                KhuyenMaiService.validate_items(items)
