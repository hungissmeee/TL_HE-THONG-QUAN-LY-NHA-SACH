import csv
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def valid_ean13(value):
    if not re.fullmatch(r"\d{13}", value or ""):
        return False
    checksum = sum(
        int(digit) * (1 if index % 2 == 0 else 3)
        for index, digit in enumerate(value)
    )
    return checksum % 10 == 0


class OnlineBookProductCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog = ROOT / "data" / "book_products.tsv"
        with catalog.open(encoding="utf-8-sig", newline="") as file:
            cls.rows = list(csv.DictReader(file, delimiter="\t"))

    def test_catalog_has_379_volume_level_product_rows(self):
        self.assertEqual(len(self.rows), 379)
        self.assertEqual(sum(bool(row["ISBN"]) for row in self.rows), 126)
        self.assertEqual(sum(bool(row["BARCODE"]) for row in self.rows), 126)

    def test_each_row_has_required_product_identity(self):
        self.assertTrue(all(
            row["TENSP"].strip()
            and row["TENNXB"].strip()
            and row["DVT"].strip()
            and row["NGUON_URL"].startswith("https://")
            for row in self.rows
        ))
        self.assertTrue(all(len(row["TENSP"]) <= 150 for row in self.rows))

    def test_publishers_are_normalized(self):
        self.assertEqual(
            {row["TENNXB"] for row in self.rows},
            {"Kim Đồng", "Trẻ", "Skybooks", "IPM", "AMAK"},
        )

    def test_product_titles_are_unique(self):
        titles = [row["TENSP"] for row in self.rows]
        self.assertEqual(len(titles), len(set(titles)))

    def test_every_filled_isbn_and_barcode_has_valid_ean13_checksum(self):
        for row in self.rows:
            if row["ISBN"]:
                self.assertTrue(valid_ean13(row["ISBN"]), row["TENSP"])
            if row["BARCODE"]:
                self.assertTrue(valid_ean13(row["BARCODE"]), row["TENSP"])

    def test_filled_identifiers_are_unique(self):
        isbns = [row["ISBN"] for row in self.rows if row["ISBN"]]
        barcodes = [row["BARCODE"] for row in self.rows if row["BARCODE"]]
        self.assertEqual(len(isbns), len(set(isbns)))
        self.assertEqual(len(barcodes), len(set(barcodes)))

    def test_latest_verified_volume_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 11": "9786042412599",
            "Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 12": "9786042235136",
            "Thiên sứ nhà bên (Light Novel) - Tập 10": "9786042251761",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 37": "9786042396981",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)
    def test_recently_researched_volume_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Dã ngoại thảnh thơi - Tập 3": "9786042232869",
            "Dã ngoại thảnh thơi - Tập 11": "9786042283694",
            "Dã ngoại thảnh thơi - Tập 12": "9786042283700",
            "Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 3": "9786042275521",
            "Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 5": "9786042276221",
            "Em gái cương thi - Kyoko - Tập 1": "9786042268202",
            "Em gái cương thi - Kyoko - Tập 2": "9786042268219",
            "Em gái cương thi - Kyoko - Tập 6": "9786042268257",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 1": "9786042284080",
            "Thiên sứ nhà bên (Manga) - Tập 1": "9786042340519",
            "Thiên sứ nhà bên (Manga) - Tập 3": "9786042381031",
            "Thiên sứ nhà bên (Manga) - Tập 4": "9786042243612",
            "Thiên sứ nhà bên (Manga) - Tập 6": "9786042399661",
            "Thiên sứ nhà bên (Light Novel) - Tập 1": "9786042232982",
            "Thiên sứ nhà bên (Light Novel) - Tập 2": "9786042238618",
            "Thiên sứ nhà bên (Light Novel) - Tập 3": "9786042268943",
            "Thiên sứ nhà bên (Light Novel) - Tập 4": "9786042273411",
            "Thiên sứ nhà bên (Light Novel) - Tập 5": "9786042277051",
            "Thiên sứ nhà bên (Light Novel) - Tập 6": "9786042320221",
            "Thiên sứ nhà bên (Light Novel) - Tập 7": "9786042329002",
            "Thiên sứ nhà bên (Light Novel) - Tập 8": "9786042335638",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)
    def test_takagi_after_story_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 2": "9786042193689",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 4": "9786042193702",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 10": "9786042275484",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 11": "9786042275491",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)
    def test_more_publisher_verified_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Hội những người thích ở nhà": "9786042242462",
            "Don't Like This": "9786044071664",
            "Những Ngày Thường Bất Ổn Của Yano - Tập 12": "9786042422185",
            "Chàng Yugami không có bạn bè - Tập 13": "9786042420303",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)
    def test_barcode_source_type_is_consistent(self):
        for row in self.rows:
            if row["BARCODE_LOAI"] == "ISBN_EAN13":
                self.assertEqual(row["BARCODE"], row["ISBN"])
            elif row["BARCODE_LOAI"] == "EAN13_NXB":
                self.assertTrue(row["BARCODE"].startswith("893"))
            else:
                self.assertEqual(row["BARCODE"], "")

    def test_thu_tinh_lang_man_is_a_single_two_book_bundle(self):
        matches = [
            row for row in self.rows
            if "Thư Tình & Lãng Mạn" in row["TENSP"]
        ]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["DVT"], "bộ")

    def test_tien_su_nha_ben_formats_are_separate(self):
        names = [row["TENSP"] for row in self.rows]
        self.assertTrue(any("(Light Novel)" in name for name in names))
        self.assertTrue(any("(Manga)" in name for name in names))

    def test_legacy_601_product_manifest_is_preserved(self):
        legacy = ROOT / "data" / "sample_product_catalog.tsv"
        lines = [
            line for line in legacy.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
        self.assertEqual(len(lines), 601)
        self.assertEqual(lines[0].split("\t", 1)[0], "SP001")
        self.assertEqual(lines[-1].split("\t", 1)[0], "SP601")

    def test_product_seed_avoids_insert_exec_and_uses_output_parameter(self):
        script = (ROOT / "database" / "seed_book_products.sql").read_text(encoding="utf-8")
        sql_objects = (ROOT / "database" / "sql_objects.sql").read_text(encoding="utf-8")
        self.assertNotRegex(script, r"INSERT\\s+INTO\\s+@CreatedProducts\\s*\\([^)]*\\)\\s*EXEC\\s+dbo\\.sp_LuuSanPham")
        self.assertIn("@MASP_TAO_RA = @GeneratedProductCode OUTPUT", script)
        self.assertIn("@TRA_KET_QUA = 0", script)
        self.assertIn("@MASP_TAO_RA VARCHAR(20) = NULL OUTPUT", sql_objects)
        self.assertIn("IF @TRA_KET_QUA = 1", sql_objects)
    def test_sql_import_preserves_user_order_and_does_not_publish_unpriced_books(self):
        script = (ROOT / "database" / "seed_book_products.sql").read_text(encoding="utf-8")
        self.assertIn("STT INT IDENTITY(1,1)", script)
        self.assertIn("FROM @BookSeed\n        ORDER BY STT", script)
        self.assertIn("@GIABAN = 0", script)
        self.assertIn("HIEN_THI_ONLINE = 0", script)


if __name__ == "__main__":
    unittest.main()
