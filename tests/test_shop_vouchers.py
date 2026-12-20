"""Voucher arithmetic and input validation independent of the shipping provider."""

import unittest
from decimal import Decimal
from unittest.mock import Mock

from fastapi import HTTPException

from backend.shop_vouchers import apply_voucher, public_vouchers
from core.khuyen_mai.service import KhuyenMaiService


class ShopVoucherTests(unittest.TestCase):
    def test_public_voucher_shows_only_the_signed_in_accounts_allowance(self):
        cursor = Mock()
        cart = {"A": (Decimal("100000"), 1)}
        for customer, limit, used, expected in [(None, 10, 0, None), ("KH1", 0, 0, None),
                                                 ("KH1", 10, 3, 7), ("KH1", 10, 10, 0)]:
            with self.subTest(customer=customer, limit=limit, used=used):
                cursor.fetchall.return_value = [
                    ("SHIP", 100, "shipping", None, None, None, 0, 70000, 50, 999000,
                     limit, used, 0, False, 0, "Miễn phí giao", "2030-01-01T12:00:00", None)
                ]
                offer, = public_vouchers(cursor, cart, customer)
                self.assertEqual(offer["account_uses_left"], expected)
                self.assertEqual(offer["eligible"], bool(customer) and expected != 0)
                self.assertIsNone(offer["saving"])
                self.assertEqual(offer["line_discounts"], {})
                self.assertNotIn("remaining_budget", offer)

    def test_public_preview_matches_capped_checkout_lines_and_excludes_ineligible_items(self):
        cursor = Mock()
        cart = {"A": (Decimal(100000), 2), "B": (Decimal(40000), 1), "C": (Decimal(60000), 1)}
        cursor.fetchall.return_value = [
            ("BOOK", 0, "items", code, kind, Decimal(value), 300000, 30001, None, None,
             0, 0, 0, False, 2, "Tháng đọc sách", "2030-01-01T12:00:00", None)
            for code, kind, value in [("A", "percent", 20), ("B", "amount", 10000)]
        ]
        offer, = public_vouchers(cursor, cart, None)
        self.assertEqual(offer["line_discounts"], {"A": 24001, "B": 6000})
        self.assertEqual(offer["line_discounts"], apply_voucher(cursor, "BOOK", cart).lines)
        self.assertEqual(offer["saving"], sum(offer["line_discounts"].values()))
        del cart["C"]
        rejected, = public_vouchers(cursor, cart, None)
        self.assertFalse(rejected["eligible"])
        self.assertEqual(rejected["line_discounts"], {})

    def test_whole_order_rounding_is_stable_and_matches_the_total(self):
        cart = {code: (Decimal("10005"), 1) for code in ("C", "A", "B")}
        for scope in ("shop", "both"):
            cursor = Mock()
            cursor.fetchall.return_value = [("KM1", Decimal("10"), scope, None, None, None, 0, 0, None, None, 0, 0, 0, False, 0)]
            discount = apply_voucher(cursor, "GIO10", cart)
            self.assertEqual(discount.total, 3002)
            self.assertEqual(discount.lines, {"A": 1001, "B": 1000, "C": 1001})
            self.assertEqual(discount, apply_voucher(cursor, "GIO10", dict(reversed(list(cart.items())))))

    def test_mixed_rules_only_apply_to_matching_products(self):
        cart = {"A": (Decimal("10001"), 3), "B": (Decimal("20000"), 2), "C": (Decimal("50000"), 1)}
        cursor = Mock()
        cursor.fetchall.return_value = [
            ("KM1", 0, "items", "A", "percent", Decimal("50"), 0, 0, None, None, 0, 0, 0, False, 0),
            ("KM1", 0, "items", "B", "amount", Decimal("3000"), 0, 0, None, None, 0, 0, 0, False, 0),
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
        for rules in ([], [("KM1", 0, "items", None, None, None, 0, 0, None, None, 0, 0, 0, False, 0)], [("KM2", 5, "pos", None, None, None, 0, 0, None, None, 0, 0, 0, False, 0)]):
            cursor.fetchall.return_value = rules
            with self.assertRaises(HTTPException) as exc:
                apply_voucher(cursor, "SACH", lines)
            self.assertEqual(exc.exception.status_code, 409)

    def test_inclusive_minimum_applies_to_all_merchandise_before_discount(self):
        cursor = Mock()
        for scope in ("items", "shop", "both"):
            cursor.fetchall.return_value = [("KM1", Decimal(10), scope, "A", "amount", Decimal(10000), 300000, 0, None, None, 0, 0, 0, False, 0)]
            cart = {"A": (Decimal(125000), 2)}
            with self.assertRaises(HTTPException) as exc:
                apply_voucher(cursor, "SACH", cart)
            self.assertIn("Mua thêm 50.000 đ", exc.exception.detail)
            cart["B"] = Decimal(50000), 1
            self.assertEqual(apply_voucher(cursor, "SACH", cart).total, 20000 if scope == "items" else 30000)

    def test_cap_is_once_per_basket_and_only_applies_to_eligible_lines(self):
        cart = {"A": (Decimal(100000), 2), "B": (Decimal(40000), 1), "C": (Decimal(60000), 1)}
        cursor = Mock()
        rules = [
            ("KM", 0, "items", "A", "percent", Decimal(20), 300000, 30001, None, None, 0, 0, 0, False, 0),
            ("KM", 0, "items", "B", "amount", Decimal(10000), 300000, 30001, None, None, 0, 0, 0, False, 0),
        ]
        for order in (rules, rules[::-1]):
            cursor.fetchall.return_value = order
            discount = apply_voucher(cursor, "BOOK", cart)
            self.assertEqual(discount.max_discount, 30001)
            self.assertEqual(discount.total, 30001)
            self.assertEqual(discount.lines, {"A": 24001, "B": 6000})

    def test_whole_order_cap_handles_equal_remainders_and_preserves_smaller_discounts(self):
        cursor = Mock()
        cart = {code: (Decimal(100000), 1) for code in ("C", "B", "A")}
        for cap, expected in [(1, {"A": 1}), (2, {"A": 1, "B": 1}),
                              (45000, dict.fromkeys(cart, 15000)), (60000, dict.fromkeys(cart, 15000))]:
            cursor.fetchall.return_value = [("KM", Decimal(15), "shop", None, None, None, 300000, cap, None, None, 0, 0, 0, False, 0)]
            self.assertEqual(apply_voucher(cursor, "CART", cart).lines, expected)

    def test_limits_use_the_capped_amount_and_never_reduce_the_promised_discount(self):
        cursor = Mock()
        cart = {"A": (Decimal(100000), 1)}
        rule = ("KM", Decimal(15), "shop", None, None, None, 0, 10000)
        cursor.fetchall.return_value = [(*rule, 1, 10000, 0, 0, 0, False, 0)]
        self.assertEqual(apply_voucher(cursor, "SAVE", cart).total, 10000)
        cursor.fetchall.return_value = [(*rule, None, 1, 0, 0, 0, False, 0)]
        self.assertEqual(apply_voucher(cursor, "SAVE", cart).total, 10000)
        for units, budget in ((0, None), (1, -9999), (None, 0)):
            cursor.fetchall.return_value = [(*rule, units, budget, 0, 0, 0, False, 0)]
            with self.assertRaises(HTTPException) as error:
                apply_voucher(cursor, "SAVE", cart)
            self.assertEqual(error.exception.status_code, 409)

    def test_invalid_or_duplicate_item_rules_are_rejected(self):
        rule = {"product_code": "SP1", "kind": "percent", "value": 20}
        for items in ([], [rule, dict(rule, product_code="sp1")], [dict(rule, value=100)],
                      [dict(rule, kind="amount", value="5.5")], [dict(rule, value=0)]):
            with self.assertRaises(ValueError):
                KhuyenMaiService.validate_items(items)

    def test_quantity_counts_only_eligible_units_and_complete_sets(self):
        cart = {"A": (Decimal(100000), 5), "B": (Decimal(50000), 2), "X": (Decimal(12000), 8)}
        cursor = Mock()
        def rules(quantity, bundle):
            cursor.fetchall.return_value = [
                ("DU-BO", 0, "items", sku, "percent", Decimal(10), 0, 0, None, None, 0, 0, quantity, bundle, 2)
                for sku in ("A", "B")
            ]
        rules(4, True)
        self.assertEqual(apply_voucher(cursor, "DU-BO", cart).lines, {"A": 20000, "B": 10000})
        rules(5, True)
        with self.assertRaises(HTTPException):
            apply_voucher(cursor, "DU-BO", cart)
        rules(8, False)
        with self.assertRaises(HTTPException):
            apply_voucher(cursor, "DU-BO", cart)
        rules(7, False)
        self.assertEqual(apply_voucher(cursor, "DU-BO", cart).lines, {"A": 50000, "B": 10000})

    def test_cod_collects_net_shipping_and_vnpay_never_collects_on_delivery(self):
        from backend.ghn import _price_with_cod
        from backend.shop_vouchers import Discount
        campaign = Discount("SHIP", {}, 12000, Decimal(50))
        self.assertEqual(campaign.shipping_saving(20001), 10001)
        self.assertEqual(campaign.shipping_saving(40000), 12000)
        for payment, expected in (("COD", [100000, 110000]), ("VNPAY", [0])):
            amounts = []
            def fetch(cod):
                amounts.append(cod)
                return 20001
            self.assertEqual(_price_with_cod(fetch, 100000, payment, campaign.shipping_saving), 20001)
            self.assertEqual(amounts, expected)
