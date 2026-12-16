"""Unit tests for ca lam viec functionality."""

import unittest
from tests._test_support import *


class FakeShiftRepository(CaLamViecRepository):
    def __init__(self):
        self.created = None
        self.registered = None
        self.closed = None
        self.deleted = None
        self.period = None
        self.date_range = None
        self.search_keyword = None

    def create_shift(self, values):
        self.created = values
        return 12

    def register_current_shift(self, shift_id, username):
        self.registered = (shift_id, username)
        return True

    def record_closing_cash(self, shift_id, username, amount):
        self.closed = (shift_id, username, amount)
        return True

    def list_shift_history(
        self, period="all", start_date=None, end_date=None, keyword=""
    ):
        self.period = period
        self.date_range = (start_date, end_date)
        self.search_keyword = keyword
        return []

    def delete_shift(self, shift_id):
        self.deleted = shift_id
        return True


class ShiftRepositoryProcedureTests(unittest.TestCase):
    """Kiểm tra SELECT/View và Stored Procedure đọc ca làm việc."""

    class CaptureRepository(CaLamViecRepository):
        def __init__(self):
            self.calls = []
            self.rows = []
            self.one_result = None

        def _fetch_one(self, sql, params=()):
            self.calls.append((sql, tuple(params)))
            return self.one_result

        def _fetch_all(self, sql, params=()):
            self.calls.append((sql, tuple(params)))
            return self.rows

    def setUp(self):
        self.repository = self.CaptureRepository()


    def test_employee_role_and_server_time_use_direct_select(self):
        self.repository.one_result = ("Quản lý",)
        self.assertEqual(self.repository.get_employee_role("NV01"), "Quản lý")
        self.assertIn("SELECT VAITRO FROM dbo.NHAN_VIEN", self.repository.calls[-1][0])
        self.assertEqual(self.repository.calls[-1][1], ("NV01",))

        server_time = object()
        self.repository.one_result = (server_time,)
        self.assertIs(self.repository.get_server_time(), server_time)
        self.assertIn("SELECT SYSDATETIME()", self.repository.calls[-1][0])
        self.assertEqual(self.repository.calls[-1][1], ())
    def test_employee_shift_list_passes_accountant_flag(self):
        self.repository.list_employee_shifts(" NV01 ", True)
        self.assertIn("FROM dbo.CA_LAM_VIEC C", self.repository.calls[-1][0])
        self.assertEqual(self.repository.calls[-1][1], ("NV01", 1))


    def test_manager_summary_maps_the_procedure_result(self):
        server_time = object()
        self.repository.one_result = (server_time, 2, 7, 3)
        self.assertEqual(
            self.repository.get_manager_summary(),
            {
                "server_time": server_time,
                "active_shifts": 2,
                "active_employees": 7,
                "today_shifts": 3,
            },
        )
        self.assertIn("ACTIVE_SHIFTS", self.repository.calls[-1][0])
        self.assertEqual(self.repository.calls[-1][1], ())
    def test_current_shifts_use_shared_shift_view(self):
        self.repository.list_current_shifts()
        self.assertIn("FROM dbo.vw_ThongTinCaLamViec", self.repository.calls[-1][0])
        self.assertIn("@Now >= C.StartAt AND @Now < C.EndAt", self.repository.calls[-1][0])
        self.assertEqual(self.repository.calls[-1][1], ())
    def test_custom_history_passes_validated_dates_and_keyword(self):
        self.repository.list_shift_history(
            "custom", "2026-11-01", "2026-11-30", " NV01 "
        )
        self.assertIn("FROM dbo.CA_LAM_VIEC C", self.repository.calls[-1][0])
        self.assertEqual(
            self.repository.calls[-1][1],
            ("custom", "2026-11-01", "2026-11-30", "NV01"),
        )

    def test_preset_history_keeps_four_parameters_and_empty_dates(self):
        self.repository.list_shift_history("this_month")
        sql, params = self.repository.calls[-1]
        self.assertIn("FROM dbo.CA_LAM_VIEC C", sql)
        self.assertEqual(params[0], "this_month")
        self.assertEqual(params[1], params[2])
        self.assertEqual(params[3], "")


    def test_shift_detail_maps_all_columns_and_missing_shift(self):
        self.repository.one_result = (
            12, 2, "2026-11-30", "12:00", "17:00", 4, 100, None, "Đã kết thúc"
        )
        detail = self.repository.get_shift_detail("12")
        self.assertEqual(
            detail,
            {
                "maca": 12, "soca": 2, "ngaylam": "2026-11-30",
                "tgmo": "12:00", "tgdong": "17:00",
                "so_nhan_vien": 4, "tien_dau_ca": 100,
                "tien_cuoi_ca": None, "trang_thai": "Đã kết thúc",
            },
        )
        self.assertIn("FROM dbo.vw_ThongTinCaLamViec", self.repository.calls[-1][0])
        self.assertEqual(self.repository.calls[-1][1], (12,))
        self.repository.one_result = None
        self.assertIsNone(self.repository.get_shift_detail(99))
        self.assertEqual(self.repository.calls[-1][1], (99,))

    def test_shift_roster_uses_direct_join(self):
        self.repository.get_shift_roster("12")
        sql, params = self.repository.calls[-1]
        self.assertIn("FROM dbo.LAMCA LC", sql)
        self.assertIn("INNER JOIN dbo.NHAN_VIEN NV", sql)
        self.assertEqual(params, (12,))
    def test_history_keyword_is_limited_to_sql_parameter_size(self):
        with self.assertRaisesRegex(ValueError, "200 ký tự"):
            self.repository.list_shift_history("all", keyword="x" * 201)


class ShiftServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeShiftRepository()
        self.service = CaLamViecService(self.repository)

    def test_create_shift_uses_fixed_schedule_and_decimal_cash(self):
        shift_id = self.service.create_shift({
            "soca": 2, "ngaylam": "2026-11-28", "tmdauca": "500000"
        }, is_manager=True)
        self.assertEqual(shift_id, 12)
        self.assertEqual(self.repository.created["tgmo"], "12:00:00")
        self.assertEqual(self.repository.created["tgdong"], "17:00:00")
        self.assertEqual(self.repository.created["tmdauca"], Decimal("500000.00"))

    def test_create_shift_accepts_custom_and_overnight_hours(self):
        self.service.create_shift({
            "soca": 1, "ngaylam": "2026-11-28", "tmdauca": "0",
            "tgmo": "21:30:00", "tgdong": "05:30:00",
        }, is_manager=True)
        self.assertEqual(self.repository.created["tgmo"], "21:30:00")
        self.assertEqual(self.repository.created["tgdong"], "05:30:00")

    def test_create_shift_rejects_partial_or_equal_custom_hours(self):
        for payload in (
            {"tgmo": "08:00:00"},
            {"tgmo": "08:00:00", "tgdong": "08:00:00"},
        ):
            with self.subTest(payload=payload):
                data = {"soca": 1, "ngaylam": "2026-11-28", "tmdauca": "0", **payload}
                with self.assertRaises(ValueError):
                    self.service.create_shift(data, is_manager=True)

    def test_create_shift_rejects_unknown_shift_number(self):
        with self.assertRaisesRegex(ValueError, "ca 1"):
            self.service.create_shift({
                "soca": 4, "ngaylam": "2026-11-28", "tmdauca": "0"
            }, is_manager=True)

    def test_create_shift_rejects_invalid_date(self):
        with self.assertRaisesRegex(ValueError, "Ngày làm"):
            self.service.create_shift({
                "soca": 1, "ngaylam": "not-a-date", "tmdauca": "0"
            }, is_manager=True)

    def test_cash_parser_accepts_zero_and_formats_decimal(self):
        self.assertEqual(
            self.service.parse_cash("0", "tiền đầu ca"), Decimal("0.00")
        )

    def test_cash_parser_rejects_negative_and_non_finite(self):
        for amount in ("-1", "NaN", "Infinity"):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    self.service.parse_cash(amount, "tiền cuối ca")

    def test_cash_parser_rejects_value_above_sql_decimal(self):
        with self.assertRaisesRegex(ValueError, "giới hạn"):
            self.service.parse_cash("10000000000000", "tiền đầu ca")

    def test_register_shift_normalizes_identifier(self):
        self.service.register_current_shift(" 12 ", "NV001")
        self.assertEqual(self.repository.registered, (12, "NV001"))

    def test_record_closing_cash_uses_decimal(self):
        self.service.record_closing_cash(12, "NV002", "1234.5")
        self.assertEqual(
            self.repository.closed, (12, "NV002", Decimal("1234.50"))
        )

    def test_history_rejects_unknown_period(self):
        with self.assertRaisesRegex(ValueError, "khoảng thời gian"):
            self.service.list_shift_history("forever")

    def test_history_passes_supported_periods(self):
        supported_periods = (
            "all", "today", "yesterday", "7days", "30days",
            "this_week", "this_month", "last_month", "this_year",
        )
        for period in supported_periods:
            with self.subTest(period=period):
                self.service.list_shift_history(period)
                self.assertEqual(self.repository.period, period)

    def test_history_custom_date_range_is_forwarded(self):
        self.service.list_shift_history(
            "custom", "2026-11-01", "2026-11-29", "NV001"
        )
        self.assertEqual(self.repository.period, "custom")
        self.assertEqual(
            self.repository.date_range, ("2026-11-01", "2026-11-29")
        )
        self.assertEqual(self.repository.search_keyword, "NV001")

    def test_history_keyword_is_trimmed_and_forwarded(self):
        self.service.list_shift_history("this_month", keyword="  manga  ")
        self.assertEqual(self.repository.period, "this_month")
        self.assertEqual(self.repository.search_keyword, "manga")

    def test_history_custom_date_range_rejects_missing_or_invalid_dates(self):
        for start, end in (
            (None, "2026-11-29"),
            ("invalid", "2026-11-29"),
            ("2026-11-01", ""),
        ):
            with self.subTest(start=start, end=end):
                with self.assertRaisesRegex(ValueError, "Ngày bắt đầu"):
                    self.service.list_shift_history("custom", start, end)

    def test_history_custom_date_range_rejects_reversed_dates(self):
        with self.assertRaisesRegex(ValueError, "không được lớn hơn"):
            self.service.list_shift_history("custom", "2026-11-30", "2026-11-29")

    def test_shift_id_must_be_positive_integer(self):
        for shift_id in (0, -1, "invalid"):
            with self.subTest(shift_id=shift_id):
                with self.assertRaises(ValueError):
                    self.service.register_current_shift(shift_id, "NV001")


@desktop_only
class ShiftScheduleTests(unittest.TestCase):
    """Kiểm thử lịch ba ca cố định được thiết lập trong biểu mẫu."""

    def test_shift_form_returns_the_three_fixed_time_ranges(self):
        dialog = ShiftCreateDialog()
        self.addCleanup(dialog.close)

        expected = {
            0: ("07:00:00", "12:00:00"),
            1: ("12:00:00", "17:00:00"),
            2: ("17:00:00", "22:00:00"),
        }

        for index, times in expected.items():
            with self.subTest(shift=index + 1):
                dialog.shift_number.setCurrentIndex(index)
                values = dialog.get_values()
                self.assertEqual((values["tgmo"], values["tgdong"]), times)
                self.assertEqual(values["soca"], index + 1)


@desktop_only
class ShiftCashInputValidationTests(unittest.TestCase):
    """Kiểm thử các quy tắc chuyển đổi số và kiểm tra dữ liệu đầu vào."""

    def test_shift_opening_cash_accepts_zero(self):
        self.assertEqual(
            ShiftCreateDialog._parse_cash("0", "tiền đầu ca"),
            Decimal("0.00"),
        )

    def test_shift_opening_cash_rejects_invalid_and_negative_values(self):
        for invalid in ("", "abc", "-1", "Infinity"):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    ShiftCreateDialog._parse_cash(invalid, "tiền đầu ca")


if __name__ == "__main__":
    unittest.main()
