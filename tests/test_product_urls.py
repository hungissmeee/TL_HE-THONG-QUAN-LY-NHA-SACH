import unittest

from backend.product_urls import build_product_url, product_code_from_url_key, product_name_slug


class ProductUrlTests(unittest.TestCase):
    def test_vietnamese_product_names_are_transliterated(self):
        self.assertEqual(product_name_slug("Đắc Nhân Tâm"), "dac-nhan-tam")
        self.assertEqual(product_name_slug("Bộ bút màu 24 món!"), "bo-but-mau-24-mon")

    def test_generated_url_uses_name_and_unique_product_code(self):
        self.assertEqual(build_product_url("SP002", "Bộ bút màu"), "/products/bo-but-mau-sp002")
        self.assertNotEqual(
            build_product_url("SP001", "Bộ bút màu"),
            build_product_url("SP002", "Bộ bút màu"),
        )

    def test_product_key_resolves_code_suffix_and_legacy_bare_code(self):
        self.assertEqual(product_code_from_url_key("bo-but-mau-sp002"), "SP002")
        self.assertEqual(product_code_from_url_key("SP002"), "SP002")
        self.assertIsNone(product_code_from_url_key("bo-but-mau"))

    def test_empty_or_punctuation_only_name_has_safe_fallback(self):
        self.assertEqual(product_name_slug("!!!"), "san-pham")


if __name__ == "__main__":
    unittest.main()
