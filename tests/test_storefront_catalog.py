"""Storefront SQL reads must agree on availability and preserve product identities."""

from decimal import Decimal
import unittest
from unittest.mock import Mock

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

    def test_product_summary_uses_current_labels_and_preserves_editorial_copy(self):
        cursor = Mock()
        def read(description, publisher):
            cursor.fetchone.return_value = (
                "SP001", "Sách", description, None, "Cuốn", 10000, 0, 3,
                None, 2026, publisher, None, None, None, "book", "Truyện tranh",
            )
            cursor.fetchall.side_effect = [[], [("A",), ("B",)], [("Phiêu lưu",)]]
            return storefront_catalog.get_product(cursor, "SP001")["short_description"]

        self.assertEqual(read(None, "NXB A"), "Truyện tranh · Phiêu lưu · A, B · NXB A")
        self.assertEqual(read(" ", "NXB B"), "Truyện tranh · Phiêu lưu · A, B · NXB B")
        self.assertEqual(read("Giới thiệu riêng", "NXB B"), "Giới thiệu riêng")

    def test_unquoted_cart_only_has_subtotal(self):
        cursor = Mock()
        cursor.fetchall.return_value = [("SP001", "Bút", 12500, 0, 2, None, 3) + (None,) * 10]
        cart = storefront_catalog.cart_payload(cursor, 12)
        self.assertEqual(cart["subtotal"], Decimal("25000"))
        self.assertIsNone(cart["shipping_fee"])
        self.assertIsNone(cart["total"])

    def test_revision_tracks_basket_content_even_when_total_stays_the_same(self):
        lines = [("SP1", 2, Decimal("10000")), ("SP2", 1, Decimal("15000.00"))]
        revision = storefront_catalog.cart_revision(5, lines)
        self.assertEqual(revision, storefront_catalog.cart_revision(5, reversed(lines)))
        for cart_id, changed in (
            (6, lines),
            (5, [("SP3", 2, Decimal("10000")), lines[1]]),
            (5, [("SP1", 1, Decimal("20000")), lines[1]]),
            (5, [("SP1", 2, Decimal("9500")), lines[1]]),
        ):
            with self.subTest(cart_id=cart_id, lines=changed):
                self.assertNotEqual(revision, storefront_catalog.cart_revision(cart_id, changed))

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
