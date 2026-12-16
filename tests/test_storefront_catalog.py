"""Storefront SQL reads must agree on availability and preserve product identities."""

from decimal import Decimal
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException

from backend import storefront_catalog
from backend.product_urls import product_code_from_url_key


class StorefrontCatalogTests(unittest.TestCase):
    def test_cart_and_checkout_use_the_same_unexpired_reservations(self):
        cursor = Mock()
        cursor.fetchone.return_value = (-1,)
        self.assertEqual(storefront_catalog.available_stock(cursor, "SP001"), 0)
        stock_sql = cursor.execute.call_args.args[0]

        cursor.fetchall.return_value = [("SP001", "Sách", 12000, 0, 3)]
        products = storefront_catalog.checkout_products(cursor, ["SP001", "SP002"])
        checkout_sql, *codes = cursor.execute.call_args.args
        self.assertEqual(codes, ["SP001", "SP002"])
        self.assertEqual(products["SP001"][4], 3)
        self.assertIn("WITH (UPDLOCK, HOLDLOCK)", checkout_sql)
        self.assertIn("IN (?,?)", checkout_sql)
        for sql in (stock_sql, checkout_sql):
            self.assertIn("dbo.vw_SoLuongGiuOnline", sql)
            self.assertIn("SP.GIABAN > 0", sql)
            self.assertIn("SP.SLTON - COALESCE(H.GIU, 0)", sql)
            self.assertIn("SP.IS_DELETED = 0", sql)
            self.assertIn("SP.HIEN_THI_ONLINE = 1", sql)

    def test_cart_quote_and_order_use_the_configured_fee(self):
        cursor = Mock()
        cursor.fetchall.return_value = [("SP001", "Bút", 12500, 0, 2, None, 3) + (None,) * 10]
        with patch.dict("os.environ", BOOKSTORE_ONLINE_SHIPPING_FEE="17000"):
            cart = storefront_catalog.cart_payload(cursor, 12)
            self.assertEqual(cart["shipping_fee"], Decimal("17000"))
            self.assertEqual(cart["total"], Decimal("42000"))
        for bad in ("invalid", "Infinity", "-1", "0.005"):
            with patch.dict("os.environ", BOOKSTORE_ONLINE_SHIPPING_FEE=bad):
                with self.assertRaises(HTTPException) as caught:
                    storefront_catalog.shipping_fee()
                self.assertEqual(caught.exception.status_code, 503)

    def test_absent_product_differs_from_out_of_stock(self):
        cursor = Mock()
        cursor.fetchone.side_effect = [None, (0,)]
        self.assertIsNone(storefront_catalog.available_stock(cursor, "SP001"))
        self.assertEqual(storefront_catalog.available_stock(cursor, "SP002"), 0)

    def test_cart_links_round_trip_for_imported_products(self):
        cursor = Mock()
        cursor.fetchall.return_value = [
            ("CI-PROD", "Bút", Decimal("12500.50"), 0, 2, None, -2) + (None,) * 10
        ]
        cart = storefront_catalog.cart_payload(cursor, 12)
        self.assertEqual(cart["subtotal"], Decimal("25001.00"))
        self.assertEqual(cart["item_count"], 2)
        item = cart["items"][0]
        self.assertEqual(item["available_quantity"], 0)
        key = item["url"].rsplit("/", 1)[-1]
        code = product_code_from_url_key(key)
        self.assertEqual(code, "CI-PROD")
        cursor.fetchone.return_value = (
            code, "Bút", None, None, "Cây", Decimal("12500.50"), 0, -2,
            None, None, None, None, None, None, "Sản phẩm khác", None,
        )
        cursor.fetchall.return_value = []
        detail = storefront_catalog.get_product(cursor, code)
        self.assertEqual(detail["url"], item["url"])
        self.assertEqual(detail["stock_quantity"], 0)
