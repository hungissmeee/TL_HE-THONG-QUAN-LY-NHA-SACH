import csv
import unittest
from pathlib import Path


class OnlineBookProductCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "book_products.tsv"
        )
        with catalog.open(encoding="utf-8-sig", newline="") as file:
            cls.rows = list(csv.DictReader(file, delimiter="\t"))

    def test_catalog_contains_all_42_user_provided_books(self):
        self.assertEqual(len(self.rows), 42)

    def test_rows_have_a_title_publisher_and_unit(self):
        self.assertTrue(
            all(
                row["TENSP"].strip()
                and row["TENNXB"].strip()
                and row["DVT"].strip()
                for row in self.rows
            )
        )

    def test_titles_are_unique(self):
        titles = [row["TENSP"] for row in self.rows]
        self.assertEqual(len(titles), len(set(titles)))

    def test_publishers_are_normalized(self):
        self.assertEqual(
            {row["TENNXB"] for row in self.rows},
            {"Kim Đồng", "Trẻ", "Skybooks", "IPM", "AMAK"},
        )

    def test_combo_is_recorded_as_a_set(self):
        combo = next(
            row for row in self.rows
            if row["TENSP"] == "Combo Thư tình & Lãng mạn"
        )
        self.assertEqual(combo["DVT"], "bộ")


if __name__ == "__main__":
    unittest.main()
