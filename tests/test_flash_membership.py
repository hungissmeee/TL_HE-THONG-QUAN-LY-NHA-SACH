"""Flash Sale is a product price. A member voucher is a separate checkout discount."""
import unittest
from decimal import Decimal
from unittest.mock import Mock

from fastapi import HTTPException

from backend import storefront_catalog
from backend.routes.storefront import _voucher_lines, list_store_products
from backend.shop_vouchers import apply_voucher, public_vouchers
from core.khuyen_mai.repository import KhuyenMaiRepository
from core.khuyen_mai.service import KhuyenMaiService


class FlashMembershipTests(unittest.TestCase):
    def test_cart_revision_and_eligible_spend_use_discounted_price(self):
        cursor = Mock()
        line = ("A", "Sách", 80000, 5, 2, None, 3) + (None,) * 9
        cursor.fetchall.return_value = [line + ("KHO20", 100000, 20, "2030-01-01")]
        cart = storefront_catalog.cart_payload(cursor, 4)
        self.assertEqual(cart["subtotal"], 160000)
        self.assertEqual(cart["items"][0]["original_price"], 100000)
        self.assertEqual(cart["items"][0]["makm"], "KHO20")
        self.assertEqual(_voucher_lines(cart), {"A": (Decimal(80000), 2)})
        self.assertNotEqual(cart["revision"], storefront_catalog.cart_revision(4, [("A", 2, Decimal(100000))]))

    def test_member_voucher_requires_account_and_minimum_tier_at_quote_and_checkout(self):
        cursor = Mock()
        lines = {"A": (Decimal(80000), 2)}
        rule = ("VIP10", Decimal(10), "shop", None, None, None, 0, 0, None, None,
                0, 0, 0, False, 0, "Hội viên", "2030-01-01", None, 2)
        for customer, tier in [(None, 0), ("KH1", 1)]:
            cursor.fetchall.return_value = [rule + (tier,)]
            self.assertFalse(public_vouchers(cursor, lines, customer)[0]["eligible"])
            with self.assertRaises(HTTPException):
                apply_voucher(cursor, "VIP10", lines, customer)
        for tier in (2, 3):
            cursor.fetchall.return_value = [rule + (tier,)]
            self.assertEqual(public_vouchers(cursor, lines, "KH2")[0]["saving"], 16000)
            self.assertEqual(apply_voucher(cursor, "VIP10", lines, "KH2").total, 16000)
        cursor.fetchall.return_value = [("KHO20", Decimal(20), "flash")]
        with self.assertRaises(HTTPException):
            apply_voucher(cursor, "KHO20", lines, "KH2")

    def test_flash_rules_cannot_include_checkout_conditions_or_mixed_rates(self):
        repository = Mock(spec=KhuyenMaiRepository)
        service = KhuyenMaiService(repository)
        item = {"product_code": "A", "kind": "percent", "value": 20}
        sale = dict(scope="flash", voucher_code="KHO20", discount_rate=20, items=[item],
                    name="Giảm 20%", start_at="2026-01-01", end_at="2026-01-02")
        for change in (dict(minimum_subtotal=1), dict(is_public=True), dict(minimum_tier=1),
                       dict(items=[]), dict(items=[item,item]), dict(items=[dict(item,value=10)])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                service.create_promotion(dict(sale, **change), can_manage=True)
        repository.create_promotion.assert_not_called()
        with self.assertRaises(PermissionError):
            service.create_promotion(sale)
        service.create_promotion(sale, can_manage=True)
        repository.create_promotion.assert_called_once()
        service.create_promotion(dict(sale, scope="direct"), can_manage=True)
        self.assertEqual(repository.create_promotion.call_args.args[0]["scope"], "direct")

    def test_catalog_filters_are_bound_and_applied_before_pagination(self):
        cursor = Mock()
        cursor.fetchall.return_value = []
        storefront_catalog.list_products(cursor, keyword="", genre=None, product_type="book",
            sort="price_desc", offset=24, limit=12, min_price=30000, max_price=90000,
            in_stock=True, flash_only=True, author="Tô Hoài", publisher="Văn học", year=2024)
        sql, *args = cursor.execute.call_args.args
        self.assertNotIn("Tô Hoài", sql)
        self.assertEqual(args[-7:], [30000,90000,2024,"Văn học","Tô Hoài",24,12])
        self.assertLess(sql.index("F.PHAM_VI='flash'"), sql.index("OFFSET ?"))
        self.assertEqual(sql.count("?"), len(args))
        with self.assertRaises(HTTPException) as caught:
            list_store_products(min_price=10, max_price=1, connection=Mock())
        self.assertEqual(caught.exception.status_code, 422)
