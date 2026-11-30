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


class ShiftServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeShiftRepository()
        self.service = CaLamViecService(self.repository)

    def test_create_shift_accepts_custom_hours_and_decimal_cash(self):
        shift_id = self.service.create_shift({
            "soca": 2, "ngaylam": "2026-11-28",
            "tgmo": "09:30", "tgdong": "18:15",
            "tmdauca": "500000"
        }, is_manager=True)
        self.assertEqual(shift_id, 12)
        self.assertEqual(self.repository.created["tgmo"], "09:30:00")
        self.assertEqual(self.repository.created["tgdong"], "18:15:00")
        self.assertEqual(self.repository.created["tmdauca"], Decimal("500000.00"))

    def test_create_shift_accepts_overnight_hours(self):
        self.service.create_shift({
            "soca": 1, "ngaylam": "2026-11-28",
            "tgmo": "22:00:00", "tgdong": "02:00:00",
            "tmdauca": "0"
        }, is_manager=True)
        self.assertEqual(self.repository.created["tgmo"], "22:00:00")
        self.assertEqual(self.repository.created["tgdong"], "02:00:00")

    def test_create_shift_rejects_unknown_shift_number(self):
        with self.assertRaisesRegex(ValueError, "1, 2 hoặc 3"):
            self.service.create_shift({
                "soca": 4, "ngaylam": "2026-11-28",
                "tgmo": "09:00", "tgdong": "17:00", "tmdauca": "0"
            }, is_manager=True)

    def test_create_shift_rejects_equal_or_invalid_times(self):
        cases = (
            ("09:00", "09:00"),
            ("invalid", "17:00"),
            ("09:00", ""),
            ("09:00:00+07:00", "17:00:00"),
        )
        for start, end in cases:
            with self.subTest(start=start, end=end):
                with self.assertRaises(ValueError):
                    self.service.create_shift({
                        "soca": 1, "ngaylam": "2026-11-28",
                        "tgmo": start, "tgdong": end, "tmdauca": "0"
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


class ShiftCustomTimeTests(unittest.TestCase):
    """Kiểm thử biểu mẫu cho phép tự chọn thời gian ca làm việc."""

    def test_shift_form_returns_user_selected_custom_times(self):
        from PySide6.QtCore import QTime

        dialog = ShiftCreateDialog()
        self.addCleanup(dialog.close)
        dialog.shift_number.setCurrentIndex(1)
        dialog.open_time.setTime(QTime(9, 30))
        dialog.close_time.setTime(QTime(18, 15))

        values = dialog.get_values()
        self.assertEqual((values["tgmo"], values["tgdong"]), ("09:30:00", "18:15:00"))
        self.assertEqual(values["soca"], 2)

    def test_shift_form_accepts_overnight_time_and_rejects_equal_times(self):
        from PySide6.QtCore import QTime

        dialog = ShiftCreateDialog()
        self.addCleanup(dialog.close)
        dialog.open_time.setTime(QTime(22, 0))
        dialog.close_time.setTime(QTime(2, 0))
        values = dialog.get_values()
        self.assertEqual((values["tgmo"], values["tgdong"]), ("22:00:00", "02:00:00"))

        dialog.close_time.setTime(QTime(22, 0))
        with self.assertRaisesRegex(ValueError, "không được giống nhau"):
            dialog.get_values()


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
