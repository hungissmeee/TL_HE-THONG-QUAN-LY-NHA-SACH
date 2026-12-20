"""Offline checks for the five-district repair. No customer SQL or credentials required."""

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from backend import ghn
from scripts import ghn_recheck as repair
from scripts.bookhub_seed import locations_sql


class GHNRecheckTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / repair.FILENAME
        self.config = ghn.Config("staging", "private-test-token", 123)
        self.log = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(repair.time, "sleep"))
        self.rows = [(pid, name, pid + 1000, "Huyện cũ", f"0{pid}", "Xã A'B")
                     for pid, (name, _) in repair.TARGETS.items()]
        self.warnings = ("-- Danh mục trống /master-data/ward | province_id=262 | district_id=92 | NULL_DATA\n"
                         "-- Danh mục trống /master-data/ward | province_id=262 | district_id=93 | NULL_DATA\n")
        self.original = (self.warnings + locations_sql("staging", self.rows)).replace("\n", "\r\n").encode("utf-8-sig")
        self.path.write_bytes(self.original)
        self.districts = {
            269: [{"DistrictID": 81, "DistrictName": "H. Bat Xat", "SupportType": 3}],
            265: [{"DistrictID": 82, "DistrictName": "Huyện Mường Chà", "SupportType": 2},
                  {"DistrictID": 83, "DistrictName": "Huyện Tủa Chùa", "SupportType": 3, "Status": 0}],
            268: [{"DistrictID": 91, "DistrictName": "Huyện Văn Giang", "SupportType": 1}],
            262: [{"DistrictID": 92, "DistrictName": "Huyện Vân Canh", "SupportType": 3},
                  {"DistrictID": 93, "DistrictName": "Huyện Vân Canh 02", "SupportType": 3}],
        }
        self.wards = {i: [{"WardCode": f"00{i}", "WardName": "Xã T'ân", "SupportType": 2},
                          {"WardCode": "123", "WardName": "Chỉ lấy hàng", "SupportType": 1}]
                      for i in (81, 82, 83, 91, 92)}
        self.http = self.enterContext(patch.object(ghn.httpx, "request", side_effect=self.respond))

    def respond(self, method, url, *, params, **kwargs):
        self.assertEqual(method, "GET")
        base = ghn.GATEWAYS["staging"] + "/master-data/"
        if url == base + "district":
            data = self.districts[params["province_id"]]
        else:
            self.assertEqual(url, base + "ward")
            data = self.wards[params["district_id"]]
        if isinstance(data, httpx.Response):
            return data
        return httpx.Response(200, json={"code": 200, "data": data})

    def test_merge_filters_backup_escaping_and_repeat(self):
        repair.recheck(self.path.parent, self.config)
        self.assertEqual(self.http.call_count, 7)
        updated = self.path.read_bytes()
        self.assertTrue(updated.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", updated.replace(b"\r\n", b""))
        warnings, rows = repair.read_export(updated, "staging")
        self.assertEqual(list(warnings.values()), [(262, 93)])
        self.assertEqual(rows[:4], self.rows)
        self.assertEqual([r[2] for r in rows[4:]], [81, 82, 92])
        self.assertEqual(rows[-1][4:], ("0092", "Xã T'ân"))
        self.assertIn("7 phường/xã", updated.decode())
        repair.recheck(self.path, self.config)
        self.assertEqual(self.path.read_bytes(), updated)
        backups = list(self.path.parent.glob("*.bak"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), self.original)
        self.assertIn("SupportType=1", self.log.getvalue())
        self.assertNotIn(self.config.token, self.log.getvalue() + updated.decode())

    def test_dry_run_and_empty_catalog_never_write(self):
        repair.recheck(self.path, self.config, dry_run=True)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.districts[269] *= 2
        self.districts[265] = []
        self.wards[92] = None
        repair.recheck(self.path, self.config)
        self.assertIn("NULL_DATA", self.log.getvalue())
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_null_ward_does_not_hide_another_district(self):
        self.wards[81] = None
        repair.recheck(self.path, self.config)
        _, rows = repair.read_export(self.path.read_bytes(), "staging")
        self.assertEqual([r[2] for r in rows[4:]], [82, 92])
        self.assertEqual(self.http.call_count, 9)

    def test_refuses_wrong_environment_and_modified_sql_before_network(self):
        for content in (self.original.replace(b"staging", b"production"), self.original[:-100],
                        self.original.replace(b"@areas VALUES", b"@areas VALUES -- change")):
            self.path.write_bytes(content)
            with self.assertRaises(ValueError):
                repair.recheck(self.path, self.config)
            self.assertEqual(self.path.read_bytes(), content)
        self.http.assert_not_called()

    def test_invalid_parent_code_response_or_auth_stops_entire_write(self):
        for data in ([dict(self.wards[92][0], DistrictID=91)], [dict(self.wards[92][0], WardCode="00")],
                     self.wards[92] * 2, {"bad": "private-data"},
                     httpx.Response(401, json={"code": 401, "message": "private-data"})):
            self.wards[92] = data
            with self.assertRaises(ValueError) as exc:
                repair.recheck(self.path, self.config)
            self.assertNotIn("private-data", str(exc.exception) + self.log.getvalue())
            self.assertEqual(self.path.read_bytes(), self.original)
            self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_conflicting_ward_keeps_previous_export(self):
        repair.recheck(self.path, self.config)
        previous = self.path.read_bytes()
        self.wards[81][0]["WardName"] = "Xã khác"
        with self.assertRaisesRegex(ValueError, "mâu thuẫn"):
            repair.recheck(self.path, self.config)
        self.assertEqual(self.path.read_bytes(), previous)

    def test_never_overwrites_concurrent_edit(self):
        self.path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "thay đổi"):
            repair.save(self.path, self.original, b"replacement")
        self.assertEqual(self.path.read_bytes(), b"changed")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
