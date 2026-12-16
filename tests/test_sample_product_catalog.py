import unittest
from pathlib import Path


@unittest.skipUnless(
    (Path(__file__).resolve().parents[1] / "data" / "sample_product_catalog.tsv").is_file(),
    "Optional catalog fixture sample_product_catalog.tsv is absent",
)
class SampleProductCatalogTests(unittest.TestCase):
    def test_manifest_contains_601_sequential_product_codes(self):
        manifest = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "sample_product_catalog.tsv"
        )
        rows = [
            line.split("\t", 1)
            for line in manifest.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]

        self.assertEqual(len(rows), 601)
        self.assertTrue(all(len(row) == 2 and row[1].strip() for row in rows))
        self.assertEqual(
            [row[0] for row in rows],
            [f"SP{number:03d}" for number in range(1, 602)],
        )


if __name__ == "__main__":
    unittest.main()
