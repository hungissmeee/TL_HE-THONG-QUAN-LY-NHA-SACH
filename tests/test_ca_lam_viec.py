"""Unit tests for ca lam viec functionality and permissions."""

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

    def test_create_shift_uses_fixed_schedule_and_decimal_cash(self):
        shift_id = self.service.create_shift({
            "soca": 2, "ngaylam": "2026-11-28", "tmdauca": "500000"
        }, is_manager=True)
        self.assertEqual(shift_id, 12)
        self.assertEqual(self.repository.created["tgmo"], "12:00:00")
        self.assertEqual(self.repository.created["tgdong"], "17:00:00")
        self.assertEqual(self.repository.created["tmdauca"], Decimal("500000.00"))


    def test_create_shift_requires_manager(self):
        with self.assertRaises(PermissionError):
            self.service.create_shift({
                "soca": 1, "ngaylam": "2026-11-28", "tmdauca": "0"
            })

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

    def test_delete_shift_requires_manager(self):
        with self.assertRaises(PermissionError):
            self.service.delete_shift(12, is_manager=False)

    def test_delete_shift_delegates_for_manager(self):
        self.assertTrue(self.service.delete_shift("12", is_manager=True))
        self.assertEqual(self.repository.deleted, 12)

    def test_shift_id_must_be_positive_integer(self):
        for shift_id in (0, -1, "invalid"):
            with self.subTest(shift_id=shift_id):
                with self.assertRaises(ValueError):
                    self.service.register_current_shift(shift_id, "NV001")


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


class ShiftPermissionTests(unittest.TestCase):
    """Kế toán chỉ được ghi nhận thông tin cuối ca qua luồng được cấp quyền."""

    def test_accountant_cannot_directly_modify_shift_registration_rows(self):
        migration = (Path(__file__).resolve().parents[1] / "database" / "migrations" / "004_restrict_employee_write_permissions.sql").read_text(encoding="utf-8")
        self.assertIn("REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.LAMCA FROM rl_KeToan", migration)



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

class ShiftRoleAccessTests(unittest.TestCase):
    """Tất cả vai trò nhân viên đều có thể truy cập chức năng ca làm việc."""

    def test_shift_page_is_available_to_all_employee_roles(self):
        access = MainWindow.ROLE_PAGE_ACCESS
        for role in ("Quản lý", "Thu ngân", "Nhân viên kho", "Kế toán"):
            with self.subTest(role=role):
                self.assertIn("shifts", access[role])
