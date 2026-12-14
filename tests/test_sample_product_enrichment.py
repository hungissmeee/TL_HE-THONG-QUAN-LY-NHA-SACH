import unittest

from scripts.enrich_sample_product_catalog import (
    choose_google_book_match,
    clean_isbn,
    split_series_volume,
    valid_isbn,
    find_official_vietnamese_book,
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


if __name__ == "__main__":
    unittest.main()
