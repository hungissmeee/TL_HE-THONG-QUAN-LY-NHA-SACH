"""Tests for the catalog used by fresh BookHub installations."""

import csv
import io
from contextlib import redirect_stdout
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
            self.assertIn(", 240, 190, NULL, 12)", bookhub_seed.catalog_sql())

    def test_fresh_install_outputs_catalog_and_optional_demo(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            args = ["bookhub_seed", directory]
            with patch("sys.argv", args):
                bookhub_seed.main()
            catalog = output / "01_BookHub_DanhMuc_CaiMoi.sql"
            self.assertEqual(list(output.iterdir()), [catalog])
            self.assertEqual(catalog.read_text(encoding="utf-8-sig"), bookhub_seed.catalog_sql())
            with (
                patch("sys.argv", args + ["--demo"]),
                patch.object(bookhub_seed, "getpass", return_value="demo"),
                patch.object(bookhub_seed, "demo_sql", return_value="-- sample") as render,
            ):
                bookhub_seed.main()
            render.assert_called_once_with("demo")
            demo = output / "02_BookHub_ThuNghiem_CaiMoi.sql"
            self.assertEqual(demo.read_text(encoding="utf-8-sig"), "-- sample")

    def test_ghn_only_exports_district_and_text_code_without_changing_customer_files(self):
        from backend import ghn
        from fastapi import HTTPException

        config = ghn.Config("staging", "private-token", 456)
        responses = [
            [{"_id": 202, "name": "Hồ Chí Minh"}],
            [{"_id": 1444, "name": "Quận 3"}],
            HTTPException(429), [{"_id": "00123", "name": "Phường O'Neil"}],
        ]
        with TemporaryDirectory() as directory, patch("scripts.bookhub_seed.time.sleep"), (
            patch.object(ghn, "require_config", return_value=config)
        ):
            output = Path(directory)
            demo = output / "02_BookHub_ThuNghiem_CaiMoi.sql"
            demo.write_text("unchanged", encoding="utf-8")
            with patch.object(ghn, "regions", side_effect=responses) as read, (
                patch("sys.argv", ["bookhub_seed", directory, "--ghn-only"])
            ):
                bookhub_seed.main()
            self.assertEqual([call.args[1:] for call in read.call_args_list], [(), (202,), (202, 1444), (202, 1444)])
            target = output / "00_BookHub_DiaGioi_GHN.sql"
            sql = target.read_text(encoding="utf-8-sig")
            self.assertIn("1444, N'Quận 3', N'00123', N'Phường O''Neil'", sql)
            self.assertNotIn(config.token, sql)
            self.assertEqual(demo.read_text(encoding="utf-8"), "unchanged")
            self.assertEqual(len(list(output.iterdir())), 2)
            with patch.object(ghn, "regions", side_effect=HTTPException(403)), self.assertRaises(HTTPException):
                bookhub_seed.export_locations(output)
            self.assertEqual(target.read_text(encoding="utf-8-sig"), sql)

    def _mock_ghn_export(self, payloads):
        import httpx
        from backend import ghn

        output = Path(self.enterContext(TemporaryDirectory()))
        config = ghn.Config("staging", "test-private-token", 456)
        self.addCleanup(ghn._catalog.cache_clear)
        ghn._catalog.cache_clear()
        self.enterContext(patch.object(ghn, "require_config", return_value=config))
        self.enterContext(patch("scripts.bookhub_seed.time.sleep"))
        replies = [httpx.Response(200, json={"code": 200, **item}) for item in payloads]
        http = self.enterContext(patch("backend.ghn.httpx.request", side_effect=replies))
        log = self.enterContext(redirect_stdout(io.StringIO()))
        return output, http, log

    def test_ghn_export_continues_after_empty_province_and_district(self):
        output, http, log = self._mock_ghn_export([
            {"data": [{"ProvinceID": 888, "ProvinceName": "Hà Nội 02"},
                      {"ProvinceID": 202, "ProvinceName": "Hồ Chí Minh"}]},
            {"data": None}, {"data": None},
            {"data": [{"DistrictID": i, "DistrictName": f"Quận {i}", "SupportType": 3}
                      for i in (11, 12, 13)]},
            {"data": []},
            {"data": [{"WardCode": "123", "WardName": "Chỉ lấy hàng", "SupportType": 1}]},
            {"data": [{"WardCode": "00123", "WardName": "Phường A", "SupportType": 3}]},
        ])
        with patch("sys.argv", ["bookhub_seed", str(output), "--ghn-only"]):
            bookhub_seed.main()
        sql = (output / "00_BookHub_DiaGioi_GHN.sql").read_text(encoding="utf-8-sig")
        self.assertIn("N'00123', N'Phường A'", sql)
        self.assertNotIn("Hà Nội 02", sql)
        self.assertNotIn("Chỉ lấy hàng", sql)
        self.assertIn("province_id=888 | NULL_DATA", log.getvalue())
        self.assertIn("district_id=11 | EMPTY_CATALOG", log.getvalue())
        self.assertIn("district_id=12 | NO_DELIVERY", log.getvalue())
        self.assertTrue(all(call.args[0] == "GET" for call in http.call_args_list))
        self.assertEqual(http.call_count, 7)

    def test_ghn_export_retries_null_ward_before_skipping(self):
        output, _, log = self._mock_ghn_export([
            {"data": [{"ProvinceID": 201, "ProvinceName": "Hà Nội"}]},
            {"data": [{"DistrictID": 11, "DistrictName": "Quận A", "SupportType": 3}]},
            {"data": None},
            {"data": [{"WardCode": "001", "WardName": "Phường A", "SupportType": 3}]},
        ])
        bookhub_seed.export_locations(output)
        self.assertIn("N'001'", (output / "00_BookHub_DiaGioi_GHN.sql").read_text(encoding="utf-8-sig"))
        self.assertNotIn("Bỏ qua", log.getvalue())

    def test_ghn_bad_child_json_never_replaces_the_complete_sql(self):
        from fastapi import HTTPException

        output, _, log = self._mock_ghn_export([
            {"data": [{"ProvinceID": 201, "ProvinceName": "Hà Nội"}]},
            {"data": [{"DistrictID": i, "DistrictName": f"Quận {i}", "SupportType": 3} for i in (11, 12)]},
            *[{"data": {"private": "do-not-log"}}] * 3,
            {"data": [{"WardCode": "001", "WardName": "Phường A", "SupportType": 3}]},
        ])
        target = output / "00_BookHub_DiaGioi_GHN.sql"
        target.write_bytes(b"unchanged")
        with self.assertRaises(HTTPException) as error:
            bookhub_seed.export_locations(output)
        self.assertIn(".partial.sql", error.exception.detail)
        self.assertEqual(target.read_bytes(), b"unchanged")
        partial = target.with_suffix(".partial.sql").read_text(encoding="utf-8-sig")
        self.assertIn("N'001'", partial)
        self.assertIn("district_id=11 | INVALID_DATA_TYPE", partial)
        for value in ("test-private-token", "do-not-log"):
            self.assertNotIn(value, log.getvalue() + partial + error.exception.detail)

    def test_ghn_no_usable_rows_keeps_previous_export(self):
        from fastapi import HTTPException

        for responses in ([{"data": None}] * 3,
                          [{"data": [{"ProvinceID": 201, "ProvinceName": "Hà Nội"}]}, {"data": []}],
                          [{"data": [{"ProvinceID": 201, "ProvinceName": "Hà Nội"}]}, {"code": 401}]):
            with self.subTest(responses=responses):
                output, _, _ = self._mock_ghn_export(responses)
                target = output / "00_BookHub_DiaGioi_GHN.sql"
                target.write_bytes(b"unchanged")
                with self.assertRaises(HTTPException):
                    bookhub_seed.export_locations(output)
                self.assertEqual(target.read_bytes(), b"unchanged")
                self.assertEqual(list(output.iterdir()), [target])

    def test_location_export_batches_at_sql_server_row_limit(self):
        rows = [(1, "Tỉnh", 2, "Huyện", str(i + 1), "Phường") for i in range(1001)]
        sql = bookhub_seed.locations_sql("staging", rows)
        self.assertEqual(sql.count("INSERT @areas VALUES"), 2)
        self.assertIn("N'1001', N'Phường'", sql)
        self.assertIn("EXEC dbo.sp_LuuDiaGioi", sql)
        with self.assertRaises(ValueError):
            bookhub_seed.locations_sql("staging", [])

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
