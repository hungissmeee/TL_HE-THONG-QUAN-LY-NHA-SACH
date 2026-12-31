"""Vietnam business clock across SQL, API, Excel and local process boundaries."""
import logging
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import Mock

from backend.online_database import require_vietnam_clock
from backend.online_time import as_vietnam_time, order_date_bounds, vietnam_fields, vietnam_now
from backend.operational_logging import SafeFormatter
from scripts.export_timezone_update import UTC_COLUMNS, build_update


class VietnamTimeTests(unittest.TestCase):
    def test_sql_wall_time_and_offset_inputs_identify_one_instant(self):
        local = datetime(2027, 1, 1, 0, 15)
        event = as_vietnam_time(local)
        self.assertEqual(event.isoformat(), "2027-01-01T00:15:00+07:00")
        self.assertEqual(event, as_vietnam_time("2026-12-31T17:15:00Z"))
        self.assertEqual(event, as_vietnam_time("2027-01-01T02:15:00+09:00"))
        self.assertEqual(event, as_vietnam_time(event))
        self.assertIsNone(as_vietnam_time(None))
        self.assertEqual(vietnam_now().utcoffset(), timedelta(hours=7))
        self.assertEqual(vietnam_fields({"day": local.date(), "at": local}, "at", "day"),
                         {"day": local.date(), "at": event})

    def test_inclusive_local_bounds_do_not_overflow(self):
        self.assertEqual(order_date_bounds(None, None), (None, None))
        self.assertEqual(order_date_bounds(date.min, date.max), (datetime.min, None))
        self.assertEqual(order_date_bounds(date(2028, 2, 29), date(2028, 2, 29)),
                         (datetime(2028, 2, 29), datetime(2028, 3, 1)))

    def test_log_clock_uses_vietnam_date(self):
        record = logging.makeLogRecord({"msg": "test"})
        record.created = datetime(2026, 12, 31, 17, tzinfo=timezone.utc).timestamp()
        self.assertEqual(SafeFormatter("%(asctime)s").format(record), "2027-01-01T00:00:00.000+07:00")

    def test_worker_rejects_unmigrated_database(self):
        connection = Mock()
        cursor = connection.cursor.return_value
        for value in (None, "+00:00"):
            cursor.fetchval.return_value = value
            with self.assertRaisesRegex(RuntimeError, "ChuyenGioVietNam.sql"):
                require_vietnam_clock(connection)
        cursor.fetchval.return_value = "+07:00"
        require_vietnam_clock(connection)
        self.assertEqual(cursor.close.call_count, 3)

    def test_upgrade_scopes_data_changes_to_legacy_events(self):
        sql = build_update()
        self.assertNotRegex(sql, r"(?im)^\s*(USE |GO\s*$|CREATE DATABASE)")
        self.assertIn("sys.sp_getapplock", sql)
        self.assertIn("ROLLBACK TRANSACTION", sql)
        for table in ("PHIEU_XUAT", "PHIEU_NHAP", "HOA_DON", "PHIEU_DOI_TRA", "CA_LAM_VIEC", "CHUONG_TRINH_KM"):
            self.assertNotIn(table, UTC_COLUMNS)
        for columns in UTC_COLUMNS.values():
            for column in columns:
                self.assertIn(f"{column}=DATEADD(HOUR, 7, {column})", sql)
        self.assertEqual(sql.count("CAP_NHAT_GHN=SWITCHOFFSET(CAP_NHAT_GHN, '+07:00')"), 2)
