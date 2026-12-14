import unittest

from scripts.enrich_sample_product_catalog import (
    choose_google_book_match,
    clean_isbn,
    split_series_volume,
    valid_isbn,
    find_official_vietnamese_book,
    image_candidate_matches,
    requires_edition_confirmation,
    MetadataLookup,
)


class SampleCatalogEnrichmentTests(unittest.TestCase):
    def test_isbn_13_checksum_validation(self):
        self.assertTrue(valid_isbn("978-604-2-04299-4"))
        self.assertFalse(valid_isbn("9786040000000"))

    def test_isbn_10_checksum_validation(self):
        self.assertTrue(valid_isbn("0306406152"))
        self.assertFalse(valid_isbn("0306406153"))

    def test_clean_isbn_removes_separators(self):
        self.assertEqual(clean_isbn("978-604-2-04299-4"), "9786042042994")

    def test_split_series_and_volume(self):
        self.assertEqual(
            split_series_volume("One Piece - Tập 01"),
            ("One Piece", 1),
        )
        self.assertEqual(
            split_series_volume("Detective Conan, Vol. 3"),
            ("Detective Conan", 3),
        )
        self.assertEqual(split_series_volume("Mắt biếc"), ("Mắt biếc", None))

    def test_exact_vietnamese_volume_match_returns_isbn_and_cover(self):
        items = [{
            "id": "volume-1",
            "volumeInfo": {
                "title": "One Piece - Tập 1",
                "language": "vi",
                "publisher": "NXB Kim Đồng",
                "publishedDate": "2025",
                "industryIdentifiers": [
                    {"type": "ISBN_13", "identifier": "9786042042994"}
                ],
                "imageLinks": {"thumbnail": "http://books.example/one-piece-1.jpg"},
            },
        }]
        match = choose_google_book_match(
            "One Piece - Tập 1",
            items,
            "NXB Kim Đồng",
        )
        self.assertIsNotNone(match)
        self.assertEqual(match.isbn, "9786042042994")
        self.assertEqual(match.image_url, "https://books.example/one-piece-1.jpg")

    def test_different_volume_is_rejected(self):
        items = [{
            "volumeInfo": {
                "title": "One Piece - Tập 2",
                "language": "vi",
                "industryIdentifiers": [
                    {"type": "ISBN_13", "identifier": "9786042042994"}
                ],
            },
        }]
        self.assertIsNone(choose_google_book_match("One Piece - Tập 1", items))

    def test_non_vietnamese_edition_is_rejected(self):
        items = [{
            "volumeInfo": {
                "title": "One Piece, Vol. 1",
                "language": "en",
                "industryIdentifiers": [
                    {"type": "ISBN_13", "identifier": "9786042042994"}
                ],
            },
        }]
        self.assertIsNone(choose_google_book_match("One Piece - Tập 1", items))


    def test_sample_manifest_has_all_601_product_codes(self):
        from pathlib import Path
        manifest = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "sample_product_catalog.tsv"
        )
        rows = [
            line for line in manifest.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
        self.assertEqual(len(rows), 601)
        self.assertTrue(rows[0].startswith("SP001\t"))
        self.assertTrue(rows[-1].startswith("SP601\t"))

    def test_stationery_variants_share_a_base_image_query(self):
        from scripts.enrich_sample_product_catalog import canonical_image_query
        self.assertEqual(
            canonical_image_query("Bút bi Thiên Long TL-027 - mực xanh 0.5mm"),
            "Bút bi Thiên Long TL-027",
        )



    def test_split_series_volume_accepts_subtitle_after_volume(self):
        self.assertEqual(
            split_series_volume(
                "One Piece Tập 1: Romance dawn - Bình minh của cuộc phiêu lưu"
            ),
            ("One Piece", 1),
        )

    def test_official_vietnamese_isbn_override_for_one_piece_volumes(self):
        expected = {
            1: "9786042403900",
            2: "9786042323543",
            3: "9786042323550",
        }
        for volume, isbn in expected.items():
            with self.subTest(volume=volume):
                match = find_official_vietnamese_book(
                    f"One Piece - Tập {volume}",
                    "NXB Kim Đồng",
                )
                self.assertIsNotNone(match)
                self.assertEqual(match.isbn, isbn)
                self.assertTrue(valid_isbn(match.isbn))
                self.assertIn("Cục Xuất bản", match.source)

    def test_official_isbn_override_requires_matching_publisher(self):
        self.assertIsNone(
            find_official_vietnamese_book(
                "One Piece - Tập 1",
                "NXB Trẻ",
            )
        )

    def test_google_books_accepts_missing_language_when_publisher_matches(self):
        items = [{
            "volumeInfo": {
                "title": "One Piece Tập 1: Romance dawn",
                "publisher": "NXB Kim Đồng",
                "industryIdentifiers": [
                    {"type": "ISBN_13", "identifier": "9786042042994"}
                ],
            },
        }]
        match = choose_google_book_match(
            "One Piece - Tập 1",
            items,
            "NXB Kim Đồng",
        )
        self.assertIsNotNone(match)


    def test_generic_doraemon_and_conan_volumes_require_edition(self):
        self.assertTrue(requires_edition_confirmation("Doraemon - Tập 1"))
        self.assertTrue(
            requires_edition_confirmation("Thám tử lừng danh Conan - Tập 2")
        )
        self.assertFalse(requires_edition_confirmation("One Piece - Tập 2"))

    def test_image_search_rejects_ambiguous_book_covers_and_wrong_volumes(self):
        self.assertFalse(
            image_candidate_matches(
                "Doraemon - Tập 1",
                "Doraemon hoạt hình màu - Tập 1",
                True,
            )
        )
        self.assertTrue(
            image_candidate_matches(
                "One Piece - Tập 1",
                "One Piece Tập 1: Romance Dawn",
                True,
            )
        )
        self.assertFalse(
            image_candidate_matches(
                "One Piece - Tập 1",
                "One Piece Tập 2",
                True,
            )
        )

    def test_stationery_image_search_requires_model_code_match(self):
        self.assertTrue(
            image_candidate_matches(
                "Bút bi Thiên Long TL-027 - mực xanh 0.5mm",
                "Bút bi Thiên Long TL027 màu xanh",
                False,
            )
        )
        self.assertFalse(
            image_candidate_matches(
                "Bút bi Thiên Long TL-027 - mực xanh 0.5mm",
                "Bút bi Thiên Long TL021 màu xanh",
                False,
            )
        )

    def test_google_books_cover_lookup_requires_exact_isbn(self):
        lookup = MetadataLookup(delay=0)
        lookup._google_search = lambda query, restrict_vietnamese=False: [{
            "volumeInfo": {
                "title": "One Piece Tập 1",
                "industryIdentifiers": [
                    {"type": "ISBN_13", "identifier": "9786042403900"}
                ],
                "imageLinks": {
                    "thumbnail": "https://books.example/one-piece-1.jpg"
                },
            }
        }]
        import scripts.enrich_sample_product_catalog as enrichment
        old_check = enrichment._request_image_is_available
        enrichment._request_image_is_available = lambda url: True
        try:
            match = lookup.find_cover_by_isbn("9786042403900")
        finally:
            enrichment._request_image_is_available = old_check
        self.assertIsNotNone(match)
        self.assertEqual(match.url, "https://books.example/one-piece-1.jpg")
        self.assertIn("Google Books", match.source)



if __name__ == "__main__":
    unittest.main()
