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


@unittest.skipUnless(
    (Path(__file__).resolve().parents[1] / "data" / "book_products.tsv").is_file(),
    "Optional catalog fixture book_products.tsv is absent",
)
class OnlineBookProductCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog = ROOT / "data" / "book_products.tsv"
        with catalog.open(encoding="utf-8-sig", newline="") as file:
            cls.rows = list(csv.DictReader(file, delimiter="\t"))

    def test_catalog_has_379_volume_level_product_rows(self):
        self.assertEqual(len(self.rows), 379)
        self.assertEqual(sum(bool(row["ISBN"]) for row in self.rows), 313)
        self.assertEqual(sum(bool(row["BARCODE"]) for row in self.rows), 342)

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

    def test_product_seed_calls_existing_procedure_without_insert_exec(self):
        script = (ROOT / "database" / "seed_book_products.sql").read_text(encoding="utf-8")
        sql_objects = (ROOT / "database" / "sql_objects.sql").read_text(encoding="utf-8")
        self.assertNotRegex(script, r"INSERT\s+INTO[\s\S]{0,100}EXEC\s+dbo\.sp_LuuSanPham")
        self.assertIn("EXEC dbo.sp_LuuSanPham", script)
        self.assertNotIn("@MASP_TAO_RA", script)
        self.assertNotIn("@TRA_KET_QUA", script)
        self.assertNotIn("@MASP_TAO_RA", sql_objects)
        self.assertNotIn("@TRA_KET_QUA", sql_objects)
        self.assertIn("SELECT @Code AS MASP", sql_objects)

    def test_seed_refreshes_existing_identifiers_and_missing_authors(self):
        script = (ROOT / "database" / "seed_book_products.sql").read_text(encoding="utf-8")
        self.assertIn("UPDATE dbo.SACH", script)
        self.assertIn("UPDATE dbo.SAN_PHAM", script)
        self.assertIn("INSERT INTO dbo.THUOC_TG (MATG, MASP)", script)
        self.assertIn("ISBN seed khac ISBN dang co", script)
        self.assertIn("Barcode seed khac barcode dang co", script)

    def test_sql_import_preserves_user_order_and_publishes_seeded_books(self):
        script = (ROOT / "database" / "seed_book_products.sql").read_text(encoding="utf-8")
        self.assertIn("STT INT IDENTITY(1,1)", script)
        self.assertIn("FROM @BookSeed\n        ORDER BY STT", script)
        self.assertIn("@GIABAN = 0", script)
        self.assertIn("SET HIEN_THI_ONLINE = 1", script)
        self.assertNotIn("HIEN_THI_ONLINE = 0", script)

    def test_newly_researched_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Blue Box - Tập 1": "9786042245517",
            "Blue Box - Tập 12": "9786042250726",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 3": "9786042231480",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 17": "9786042236812",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 6": "9786042222402",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 15": "9786042286053",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_missing_author_fields_are_filled(self):
        products = {row["TENSP"]: row for row in self.rows}
        self.assertEqual(products["5 Giây Đếm Ngược, Phù Thủy Được Yêu"]["TAC_GIA"], "Sumiya Zeniko")
        self.assertEqual(products["Don't Like This"]["TAC_GIA"], "Kaori Tsurutani")


    def test_nha_co_5_nang_dau_volume_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected_isbns = {
            "Nhà có 5 nàng dâu - Tập 1": "9786042229227",
            "Nhà có 5 nàng dâu - Tập 2": "9786042229234",
            "Nhà có 5 nàng dâu - Tập 3": "9786042229241",
            "Nhà có 5 nàng dâu - Tập 4": "9786042229258",
            "Nhà có 5 nàng dâu - Tập 5": "9786042229265",
            "Nhà có 5 nàng dâu - Tập 6": "9786042229272",
            "Nhà có 5 nàng dâu - Tập 7": "9786042229289",
            "Nhà có 5 nàng dâu - Tập 8": "9786042237048",
            "Nhà có 5 nàng dâu - Tập 11": "9786042237079",
            "Nhà có 5 nàng dâu - Tập 12": "9786042237086",
            "Nhà có 5 nàng dâu - Tập 13": "9786042237093",
        }
        for title, isbn in expected_isbns.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_nha_co_5_nang_dau_volume_9_and_10_use_only_confirmed_ean13(self):
        products = {row["TENSP"]: row for row in self.rows}
        self.assertEqual(products["Nhà có 5 nàng dâu - Tập 9"]["ISBN"], "")
        self.assertEqual(products["Nhà có 5 nàng dâu - Tập 9"]["BARCODE"], "8935244868913")
        self.assertEqual(products["Nhà có 5 nàng dâu - Tập 9"]["BARCODE_LOAI"], "EAN13_NXB")
        self.assertEqual(products["Nhà có 5 nàng dâu - Tập 10"]["ISBN"], "")
        self.assertEqual(products["Nhà có 5 nàng dâu - Tập 10"]["BARCODE"], "8935244868920")
        self.assertEqual(products["Nhà có 5 nàng dâu - Tập 10"]["BARCODE_LOAI"], "EAN13_NXB")

 
    def test_cecilia_lawrence_volume_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Cecilia & Lawrence - Tập 1": "9786042386821",
            "Cecilia & Lawrence - Tập 2": "9786042386838",
            "Cecilia & Lawrence - Tập 3": "9786042386845",
            "Cecilia & Lawrence - Tập 4": "9786042386852",
            "Cecilia & Lawrence - Tập 5": "9786042340366",
            "Cecilia & Lawrence - Tập 6": "9786042340373",
            "Cecilia & Lawrence - Tập 7": "9786042340694",
            "Cecilia & Lawrence - Tập 8": "9786042340700",
            "Cecilia & Lawrence - Tập 9": "9786042284639",
            "Cecilia & Lawrence - Tập 10": "9786042284646",
            "Cecilia & Lawrence - Tập 11": "9786042391511",
            "Cecilia & Lawrence - Tập 12": "9786042391528",
            "Cecilia & Lawrence - Tập 13": "9786042244152",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_loves_in_sight_selected_volume_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Chàng đầu gấu và cô nàng khiếm thị - Tập 1": "9786042393621",
            "Chàng đầu gấu và cô nàng khiếm thị - Tập 3": "9786042393645",
            "Chàng đầu gấu và cô nàng khiếm thị - Tập 4": "9786042393652",
            "Chàng đầu gấu và cô nàng khiếm thị - Tập 5": "9786042393669",
            "Chàng đầu gấu và cô nàng khiếm thị - Tập 6": "9786042396387",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)


    def test_komi_additional_verified_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 6": "9786042236706",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 19": "9786042284004",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 20": "9786042279499",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 21": "9786042284028",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 23": "9786042284042",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 24": "9786042284059",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 26": "9786042396875",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 27": "9786042396882",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 28": "9786042396899",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 29": "9786042396905",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 30": "9786042396912",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 32": "9786042396936",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 33": "9786042396943",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 35": "9786042396967",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
        for number in (6, 19, 21, 23, 24, 26, 27, 28, 29, 30, 32, 33, 35):
            row = products[f"Komi - Nữ Thần Sợ Giao Tiếp - Tập {number}"]
            self.assertEqual(row["BARCODE"], row["ISBN"])
        self.assertEqual(products["Komi - Nữ Thần Sợ Giao Tiếp - Tập 20"]["BARCODE"], "8935244883992")

    def test_komi_separate_ean_codes_are_not_assigned_as_isbn(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 9": "8935244872422",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 22": "8935244890013",
        }
        for title, barcode in expected.items():
            self.assertEqual(products[title]["ISBN"], "")
            self.assertEqual(products[title]["BARCODE"], barcode)
            self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")


    def test_frieren_verified_volume_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Frieren Pháp sư tiễn táng - Tập 1": "9786042337441",
            "Frieren Pháp sư tiễn táng - Tập 2": "9786042338219",
            "Frieren Pháp sư tiễn táng - Tập 3": "9786042338226",
            "Frieren Pháp sư tiễn táng - Tập 4": "9786042338233",
            "Frieren Pháp sư tiễn táng - Tập 5": "9786042338240",
            "Frieren Pháp sư tiễn táng - Tập 6": "9786042338257",
            "Frieren Pháp sư tiễn táng - Tập 7": "9786042338264",
            "Frieren Pháp sư tiễn táng - Tập 9": "9786042338288",
            "Frieren Pháp sư tiễn táng - Tập 10": "9786042338295",
            "Frieren Pháp sư tiễn táng - Tập 11": "9786042378413",
            "Frieren Pháp sư tiễn táng - Tập 12": "9786042378420",
            "Frieren Pháp sư tiễn táng - Tập 13": "9786042412568",
            "Chàng Yugami không có bạn bè - Tập 2": "9786042420198",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)


    def test_mukoda_food_and_sui_volume_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 6": "9786042339919",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 8": "9786042339933",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 9": "9786042382762",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 10": "9786042382779",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 2": "9786042284097",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 3": "9786042284288",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 4": "9786042284295",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 5": "9786042284325",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 6": "9786042284394",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 7": "9786042284400",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Sui phiêu lưu ký - Tập 8": "9786042284585",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
        for title, isbn in expected.items():
            self.assertEqual(products[title]["BARCODE"], isbn)
        self.assertEqual(products["Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 3"]["BARCODE"], "8935244897975")
        self.assertEqual(products["Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 4"]["BARCODE"], "8935244897982")


    def test_yano_additional_verified_volume_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Những Ngày Thường Bất Ổn Của Yano - Tập 2": "9786042251945",
            "Những Ngày Thường Bất Ổn Của Yano - Tập 3": "9786042264181",
            "Những Ngày Thường Bất Ổn Của Yano - Tập 4": "9786042264198",
            "Những Ngày Thường Bất Ổn Của Yano - Tập 5": "9786042264204",
            "Những Ngày Thường Bất Ổn Của Yano - Tập 6": "9786042399395",
            "Những Ngày Thường Bất Ổn Của Yano - Tập 8": "9786042399418",
            "Những Ngày Thường Bất Ổn Của Yano - Tập 9": "9786042399616",
            "Những Ngày Thường Bất Ổn Của Yano - Tập 10": "9786042399623",
            "Những Ngày Thường Bất Ổn Của Yano - Tập 11": "9786042422178",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)


    def test_takagi_after_story_additional_official_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 16": "9786042384605",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 19": "9786042267175",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)


    def test_meo_sieu_dinh_additional_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 1": "9786042417945",
            "Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 4": "9786042417976",
            "Mèo siêu đỉnh hôm nay lại buồn thinh - Tập 7": "9786042418003",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_bocchi_codes_are_kept_as_publisher_ean_only(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Bocchi The Rock! - Tập 1": "8935352604601",
            "Bocchi The Rock! - Tập 2": "8935352604618",
            "Bocchi The Rock! - Tập 4": "8935352604632",
            "Bocchi The Rock! - Tập 5": "8935352604649",
            "Bocchi The Rock! - Tập 6": "8935352604656",
        }
        for title, barcode in expected.items():
            self.assertEqual(products[title]["ISBN"], "")
            self.assertEqual(products[title]["BARCODE"], barcode)
            self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")


    def test_dan_chi_hay_xau_ho_additional_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Đàn chị hay xấu hổ - Tập 1": "9786042242493",
            "Đàn chị hay xấu hổ - Tập 2": "9786042242530",
            "Đàn chị hay xấu hổ - Tập 3": "9786042242547",
            "Đàn chị hay xấu hổ - Tập 4": "9786042242646",
            "Đàn chị hay xấu hổ - Tập 5": "9786042243650",
            "Đàn chị hay xấu hổ - Tập 7": "9786042243674",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_hakumei_mikochi_volume_8_isbn_is_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        self.assertEqual(products["Hakumei và Mikochi - Tập 8"]["ISBN"], "9786320713028")
        self.assertEqual(products["Hakumei và Mikochi - Tập 8"]["BARCODE"], "9786320713028")


    def test_blue_box_new_volume_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Blue Box - Tập 13": "9786042412582",
            "Blue Box - Tập 14": "9786042398114",
            "Blue Box - Tập 17": "9786042420341",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_takagi_after_story_volume_21_isbn_is_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        title = "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 21"
        self.assertEqual(products[title]["ISBN"], "9786042267267")
        self.assertEqual(products[title]["BARCODE"], "9786042267267")


    def test_khi_trai_dep_hen_ho_volume_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Khi trai đẹp hẹn hò - Tập 1": "9786042340595",
            "Khi trai đẹp hẹn hò - Tập 2": "9786042380812",
            "Khi trai đẹp hẹn hò - Tập 3": "9786042380829",
            "Khi trai đẹp hẹn hò - Tập 4": "9786042380836",
            "Khi trai đẹp hẹn hò - Tập 5": "9786042383813",
            "Khi trai đẹp hẹn hò - Tập 6": "9786042383851",
            "Khi trai đẹp hẹn hò - Tập 7": "9786042383899",
            "Khi trai đẹp hẹn hò - Tập 8": "9786042252034",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_yukari_volume_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Yukari - Cô nàng mộng mơ - Tập 1": "9786042255943",
            "Yukari - Cô nàng mộng mơ - Tập 2": "9786042255950",
            "Yukari - Cô nàng mộng mơ - Tập 3": "9786042255967",
            "Yukari - Cô nàng mộng mơ - Tập 4": "9786042255974",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_nokotan_identifiers_keep_isbn_and_publisher_ean_separate(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected_isbns = {
            "Nai tơ ngơ ngác Nokotan - Tập 2": "9786042235181",
            "Nai tơ ngơ ngác Nokotan - Tập 3": "9786042235198",
            "Nai tơ ngơ ngác Nokotan - Tập 4": "9786042235204",
            "Nai tơ ngơ ngác Nokotan - Tập 5": "9786042235341",
        }
        for title, isbn in expected_isbns.items():
            self.assertEqual(products[title]["ISBN"], isbn)
        self.assertEqual(products["Nai tơ ngơ ngác Nokotan - Tập 1"]["BARCODE"], "8935352627488")
        self.assertEqual(products["Nai tơ ngơ ngác Nokotan - Tập 2"]["BARCODE"], "8935352627495")
        self.assertEqual(products["Nai tơ ngơ ngác Nokotan - Tập 1"]["BARCODE_LOAI"], "EAN13_NXB")
        self.assertEqual(products["Nai tơ ngơ ngác Nokotan - Tập 2"]["BARCODE_LOAI"], "EAN13_NXB")


    def test_em_den_cung_mua_volume_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Em đến cùng mưa - Tập 2": "9786042260428",
            "Em đến cùng mưa - Tập 3": "9786042260435",
            "Em đến cùng mưa - Tập 4": "9786042260442",
            "Em đến cùng mưa - Tập 5": "9786042260459",
            "Em đến cùng mưa - Tập 6": "9786042260466",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_hirayasumi_volume_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 1": "9786047731398",
            "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 2": "9786047731459",
            "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 3": "9786047731466",
            "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 4": "9786047731480",
            "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 6": "9786326042337",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)
        title = "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 5"
        self.assertEqual(products[title]["ISBN"], "")
        self.assertEqual(products[title]["BARCODE"], "8935325027994")
        self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")


    def test_loves_in_sight_additional_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Chàng đầu gấu và cô nàng khiếm thị - Tập 2": "9786042393638",
            "Chàng đầu gấu và cô nàng khiếm thị - Tập 7": "9786042396394",
            "Chàng đầu gấu và cô nàng khiếm thị - Tập 8": "9786042396400",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_um_ba_la_volumes_2_to_4_use_deposit_isbns(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 2": "9786044069104",
            "Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 3": "9786044078083",
            "Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 4": "9786044078090",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_hirayasumi_volume_8_isbn_is_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        title = "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 8"
        self.assertEqual(products[title]["ISBN"], "9786320211074")
        self.assertEqual(products[title]["BARCODE"], "9786320211074")


    def test_kyoko_volume_5_isbn_is_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        title = "Em gái cương thi - Kyoko - Tập 5"
        self.assertEqual(products[title]["ISBN"], "9786042268240")
        self.assertEqual(products[title]["BARCODE"], "9786042268240")

    def test_yugami_volumes_6_to_11_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Chàng Yugami không có bạn bè - Tập 6": "9786042420235",
            "Chàng Yugami không có bạn bè - Tập 7": "9786042420242",
            "Chàng Yugami không có bạn bè - Tập 8": "9786042420259",
            "Chàng Yugami không có bạn bè - Tập 9": "9786042420266",
            "Chàng Yugami không có bạn bè - Tập 10": "9786042420273",
            "Chàng Yugami không có bạn bè - Tập 11": "9786042420280",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_yurucamp_volume_15_isbn_is_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        title = "Dã ngoại thảnh thơi - Tập 15"
        self.assertEqual(products[title]["ISBN"], "9786042417815")
        self.assertEqual(products[title]["BARCODE"], "9786042417815")


    def test_blue_box_volumes_15_16_18_19_have_verified_isbns(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Blue Box - Tập 15": "9786042398121",
            "Blue Box - Tập 16": "9786042398138",
            "Blue Box - Tập 18": "9786042420358",
            "Blue Box - Tập 19": "9786042420365",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_nokotan_volume_6_has_verified_isbn(self):
        products = {row["TENSP"]: row for row in self.rows}
        title = "Nai tơ ngơ ngác Nokotan - Tập 6"
        self.assertEqual(products[title]["ISBN"], "9786042235358")
        self.assertEqual(products[title]["BARCODE"], "9786042235358")

    def test_komi_volumes_25_and_31_have_verified_isbns(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 25": "9786042284066",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 31": "9786042396929",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)

    def test_tenshi_manga_volume_5_has_verified_isbn(self):
        products = {row["TENSP"]: row for row in self.rows}
        title = "Thiên sứ nhà bên (Manga) - Tập 5"
        self.assertEqual(products[title]["ISBN"], "9786042399678")
        self.assertEqual(products[title]["BARCODE"], "9786042399678")

    def test_hoa_thom_kieu_hanh_publisher_eans_are_not_isbns(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Hoa thơm kiêu hãnh - Tập 4": "8934974210849",
            "Hoa thơm kiêu hãnh - Tập 8": "8934974211884",
            "Hoa thơm kiêu hãnh - Tập 9": "8934974212133",
        }
        for title, barcode in expected.items():
            self.assertEqual(products[title]["ISBN"], "")
            self.assertEqual(products[title]["BARCODE"], barcode)
            self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")

    def test_hirayasumi_volume_6_ambiguous_combo_code_is_not_assigned(self):
        products = {row["TENSP"]: row for row in self.rows}
        title = "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 6"
        self.assertEqual(products[title]["ISBN"], "")
        self.assertEqual(products[title]["BARCODE"], "")


    def test_sql_seed_contains_all_catalog_rows_with_matching_identifiers_and_authors(self):
        seed = (ROOT / "database" / "seed_book_products.sql").read_text(encoding="utf-8")
        def sql_escape(value):
            return (value or "").replace("'", "''")
        def sql_literal(value):
            return f"'{sql_escape(value)}'" if value else "NULL"
        for row in self.rows:
            expected = (
                f"(N'{sql_escape(row['TENSP'])}', "
                f"N'{sql_escape(row['TENNXB'])}', "
                f"N'{sql_escape(row['DVT'])}', "
                f"{sql_literal(row['ISBN'])}, "
                f"{sql_literal(row['BARCODE'])}, "
                f"N'{sql_escape(row['TAC_GIA'])}')"
            )
            self.assertIn(expected, seed, row["TENSP"])

    def test_hirayasumi_volumes_6_and_7_have_separate_isbn_and_ean(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 6": ("9786326042337", "8935325029448"),
            "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 7": ("9786326042344", "8935325031717"),
        }
        for title, (isbn, barcode) in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], barcode)
            self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")

    def test_um_ba_la_volume_8_and_10_have_publisher_eans_only(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 8": "8935250715874",
            "Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 10": "8935250718066",
        }
        for title, barcode in expected.items():
            self.assertEqual(products[title]["ISBN"], "")
            self.assertEqual(products[title]["BARCODE"], barcode)
            self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")


    def test_hoa_thom_kieu_hanh_volume_20_isbn_and_volume_7_ean(self):
        products = {row["TENSP"]: row for row in self.rows}
        self.assertEqual(products["Hoa thơm kiêu hãnh - Tập 20"]["ISBN"], "9786041276826")
        self.assertEqual(products["Hoa thơm kiêu hãnh - Tập 20"]["BARCODE"], "9786041276826")
        self.assertEqual(products["Hoa thơm kiêu hãnh - Tập 7"]["ISBN"], "")
        self.assertEqual(products["Hoa thơm kiêu hãnh - Tập 7"]["BARCODE"], "8934974211600")
        self.assertEqual(products["Hoa thơm kiêu hãnh - Tập 7"]["BARCODE_LOAI"], "EAN13_NXB")

    def test_co_ban_toi_tham_thich_volume_1_and_7_use_ean_only(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 1": "8935244875942",
            "Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 7": "8935244877908",
        }
        for title, barcode in expected.items():
            self.assertEqual(products[title]["ISBN"], "")
            self.assertEqual(products[title]["BARCODE"], barcode)
            self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")


    def test_kyoko_volume_3_has_publisher_ean_only(self):
        products = {row["TENSP"]: row for row in self.rows}
        title = "Em gái cương thi - Kyoko - Tập 3"
        self.assertEqual(products[title]["ISBN"], "")
        self.assertEqual(products[title]["BARCODE"], "8935244871562")
        self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")

    def test_five_seconds_witch_uses_publisher_ean_not_isbn(self):
        products = {row["TENSP"]: row for row in self.rows}
        title = "5 Giây Đếm Ngược, Phù Thủy Được Yêu"
        self.assertEqual(products[title]["ISBN"], "")
        self.assertEqual(products[title]["BARCODE"], "8935250717304")
        self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")

    def test_new_chudu_yurucamp_and_takagi_identifiers_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected_isbns = {
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 1": "9786042333184",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 2": "9786042333191",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 3": "9786042333207",
            "Dã ngoại thảnh thơi - Tập 14": "9786042417808",
            "Dã ngoại thảnh thơi - Tập 16": "9786042417822",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 7": "9786042222419",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 8": "9786042277402",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 17": "9786042384612",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 18": "9786042384629",
        }
        for title, isbn in expected_isbns.items():
            self.assertEqual(products[title]["ISBN"], isbn)
        for title in (
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 1",
            "Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 2",
            "Dã ngoại thảnh thơi - Tập 14",
            "Dã ngoại thảnh thơi - Tập 16",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 7",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 8",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 17",
            "Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 18",
        ):
            self.assertEqual(products[title]["BARCODE"], products[title]["ISBN"])
        self.assertEqual(products["Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 3"]["BARCODE"], "8935244897975")
        self.assertEqual(products["Chu du ẩm thực tại Dị giới với kĩ năng không tưởng - Tập 3"]["BARCODE_LOAI"], "EAN13_NXB")
        self.assertEqual(products["Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 13"]["ISBN"], "")
        self.assertEqual(products["Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 13"]["BARCODE"], "8935244887303")
        self.assertEqual(products["Nhất quỷ nhì ma, thứ ba (vẫn là) Takagi - Tập 13"]["BARCODE_LOAI"], "EAN13_NXB")

    def test_recently_added_ids_for_tanukoi_witch_hirayasumi_and_comics(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected_isbns = {
            "Tanukoi - Mùa xuân của Tanuki - Tập 1": "9786044472997",
            "Báo Cáo Hằng Ngày Về Đàn Chị Phù Thủy - Tập 2": "9786320008537",
            "Hirayasumi - Những Tháng Ngày Chơi Vơi - Tập 5": "9786326042320",
        }
        for title, isbn in expected_isbns.items():
            self.assertEqual(products[title]["ISBN"], isbn)
        expected_eans = {
            "Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 6": "8935250715843",
            "Em gái cương thi - Kyoko - Tập 4": "8935244871579",
            "Em gái cương thi - Kyoko - Tập 7": "8935244871609",
            "Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 4": "8935244875973",
            "Cô bạn tôi thầm thích lại quên mang kính rồi - Tập 6": "8935244877892",
            "Komi - Nữ Thần Sợ Giao Tiếp - Tập 15": "8935244876277",
        }
        for title, barcode in expected_eans.items():
            self.assertEqual(products[title]["ISBN"], "")
            self.assertEqual(products[title]["BARCODE"], barcode)
            self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")

    def test_um_ba_la_volume_5_has_publisher_ean_only(self):
        products = {row["TENSP"]: row for row in self.rows}
        title = "Úm Ba La Hô Biến Ra “Cô Bạn” Biết Yêu - Tập 5"
        self.assertEqual(products[title]["ISBN"], "")
        self.assertEqual(products[title]["BARCODE"], "8935250715836")
        self.assertEqual(products[title]["BARCODE_LOAI"], "EAN13_NXB")

    def test_co_meo_ban_ben_volume_3_and_4_isbns_are_present(self):
        products = {row["TENSP"]: row for row in self.rows}
        expected = {
            "Cô mèo bàn bên và Cậu bạn nai tơ - Tập 3": "9786320713684",
            "Cô mèo bàn bên và Cậu bạn nai tơ - Tập 4": "9786320713691",
        }
        for title, isbn in expected.items():
            self.assertEqual(products[title]["ISBN"], isbn)
            self.assertEqual(products[title]["BARCODE"], isbn)
            self.assertEqual(products[title]["BARCODE_LOAI"], "ISBN_EAN13")


if __name__ == "__main__":
    unittest.main()
