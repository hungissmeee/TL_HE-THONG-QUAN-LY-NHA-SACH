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


    def test_sql_seed_keeps_the_original_catalog_order(self):
        script = (
            Path(__file__).resolve().parents[1]
            / "database"
            / "seed_book_products.sql"
        ).read_text(encoding="utf-8")
        self.assertIn("STT INT IDENTITY(1,1)", script)
        self.assertIn("FROM @BookSeed\\n        ORDER BY STT", script)
        self.assertNotIn("FROM @BookSeed\\n        ORDER BY TENSP", script)

    def test_existing_601_product_catalog_is_not_replaced(self):
        legacy_catalog = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "sample_product_catalog.tsv"
        )
        lines = [
            line for line in legacy_catalog.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
        self.assertEqual(len(lines), 601)
        self.assertEqual(lines[0].split("\\t", 1)[0], "SP001")
        self.assertEqual(lines[-1].split("\\t", 1)[0], "SP601")

    def test_combo_is_recorded_as_a_set(self):
        combo = next(
            row for row in self.rows
            if row["TENSP"] == "Combo Thư tình & Lãng mạn"
        )
        self.assertEqual(combo["DVT"], "bộ")


if __name__ == "__main__":
    unittest.main()
