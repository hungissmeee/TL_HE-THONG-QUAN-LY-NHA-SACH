"""Tests for the catalog used by fresh BookHub installations."""

import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import bookhub_seed


class BookHubSeedTests(unittest.TestCase):
    def test_catalog_prioritizes_comics_and_includes_other_products(self):
        rows = bookhub_seed.read_catalog()
        books = [row for row in rows if row["publisher"]]
        comics = [row for row in books if row["category"] == "Truyện tranh"]
        self.assertEqual(len(rows), 500)
        self.assertGreater(len(comics), len(rows) // 2)
        self.assertLess(len(comics), len(books))
        self.assertLess(len(books), len(rows))

    def test_invalid_catalog_is_rejected_before_sql_generation(self):
        rows = bookhub_seed.read_catalog()
        with TemporaryDirectory() as directory, patch.object(bookhub_seed, "SEEDS", Path(directory)):
            for change, reason in (
                ({"id": rows[1]["id"]}, "Duplicate id"),
                ({"isbn": "9780000000000"}, "Invalid product on row 2"),
                ({"url": "http://example.org"}, "Invalid product on row 2"),
            ):
                with self.subTest(change=change):
                    with (Path(directory) / "catalog.csv").open("w", encoding="utf-8", newline="") as f:
                        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                        writer.writeheader()
                        writer.writerow({**rows[0], **change})
                        writer.writerows(rows[1:])
                    with self.assertRaisesRegex(ValueError, reason):
                        bookhub_seed.read_catalog()

    def test_sql_preserves_unicode_escapes_quotes_and_distinguishes_null_from_zero(self):
        values = bookhub_seed.sql_values([("Tác giả O'Brien", "", None, 0)])
        self.assertEqual(values.strip(), "(N'Tác giả O''Brien', NULL, NULL, 0)")
