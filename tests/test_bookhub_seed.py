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

    def test_optional_measurements_are_imported_as_integers_or_null(self):
        rows = bookhub_seed.read_catalog()
        rows[0].update(KHOI_LUONG_G="240", DAI_MM="190", RONG_MM="", CAO_MM="12")
        with patch.object(bookhub_seed, "read_catalog", return_value=rows):
            for generate in (bookhub_seed.catalog_sql, bookhub_seed.measurements_sql):
                self.assertIn(", 240, 190, NULL, 12)", generate())

    def test_measurements_only_does_not_regenerate_the_catalog_or_demo(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            args = ["bookhub_seed", directory, "--measurements-only"]
            with patch("sys.argv", args), patch("builtins.print"):
                bookhub_seed.main()
            path = output / "BoSungSoDo.sql"
            self.assertEqual(list(output.iterdir()), [path])
            self.assertEqual(path.read_text(encoding="utf-8-sig"), bookhub_seed.measurements_sql())

    def test_bundled_catalog_has_measurements_for_each_sale_unit(self):
        rows = bookhub_seed.read_catalog()
        for row in rows:
            with self.subTest(product=row["id"]):
                self.assertTrue(all(row[field] for field in bookhub_seed.MEASUREMENT_LIMITS))
                self.assertGreaterEqual(int(row["DAI_MM"]), int(row["RONG_MM"]))
        weights = {r["id"]: int(r["KHOI_LUONG_G"]) for r in rows}
        # Individual volumes, not the combined weight on the series page.
        self.assertEqual([weights[f"SP{i}"] for i in range(375, 379)], [135, 135, 135, 180])
        self.assertEqual(weights["SP471"], 9)  # One pen, not a box.

    def test_invalid_catalog_is_rejected_before_sql_generation(self):
        rows = bookhub_seed.read_catalog()
        with TemporaryDirectory() as directory, patch.object(bookhub_seed, "SEEDS", Path(directory)):
            for change, reason in (
                ({"id": rows[1]["id"]}, "Duplicate id"),
                ({"isbn": "9780000000000"}, "Invalid product on row 2"),
                ({"url": "http://example.org"}, "Invalid product on row 2"),
                ({"KHOI_LUONG_G": "20000"}, "Invalid KHOI_LUONG_G on row 2"),
                ({"DAI_MM": "-1"}, "Invalid DAI_MM on row 2"),
                ({"CAO_MM": "1.5"}, "Invalid CAO_MM on row 2"),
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
