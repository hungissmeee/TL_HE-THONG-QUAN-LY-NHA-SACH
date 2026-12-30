"""Service nghiệp vụ ca làm việc."""

from datetime import date, time
from decimal import Decimal, InvalidOperation

from core.ca_lam_viec.repository import CaLamViecRepository


class CaLamViecService:
    def __init__(self, repository):
        if not isinstance(repository, CaLamViecRepository):
            raise TypeError("repository phải là CaLamViecRepository.")
        self.repository = repository

    def get_employee_role(self, username):
        return self.repository.get_employee_role(username)

    def get_server_time(self):
        return self.repository.get_server_time()

    def list_employee_shifts(self, username, include_unclosed=False):
        return self.repository.list_employee_shifts(username, include_unclosed)

    def register_current_shift(self, shift_id, username):
        return self.repository.register_current_shift(
            self._validate_shift_id(shift_id), username
        )

    def record_closing_cash(self, shift_id, username, amount):
        shift_id = self._validate_shift_id(shift_id)
        username = str(username or "").strip()
        if not username or len(username) > 20:
            raise PermissionError("Tài khoản chốt ca không hợp lệ.")
        value = self.parse_cash(amount, "tiền cuối ca")
        return self.repository.record_closing_cash(shift_id, username, value)

    def next_shift_number(self, work_date):
        return self.repository.next_shift_number(work_date)

    def create_shift(self, data, is_manager=False):
        if not is_manager:
            raise PermissionError("Chỉ Quản lý/Admin mới được tạo ca làm việc.")
        data = dict(data or {})
        date_value = str(data.get("ngaylam") or "").strip()
        try:
            parsed_date = date.fromisoformat(date_value)
        except (TypeError, ValueError):
            raise ValueError("Ngày làm không hợp lệ.")
        try:
            start = time.fromisoformat(str(data.get("tgmo")))
            end = time.fromisoformat(str(data.get("tgdong")))
        except (TypeError, ValueError):
            raise ValueError("Giờ bắt đầu hoặc giờ kết thúc không hợp lệ.")
        if start.tzinfo is not None or end.tzinfo is not None:
            raise ValueError("Giờ ca không được chứa múi giờ.")
        if start == end:
            raise ValueError("Giờ bắt đầu và giờ kết thúc không được trùng nhau.")
        opening_cash = self.parse_cash(data.get("tmdauca"), "tiền đầu ca")
        return self.repository.create_shift({
            "ngaylam": parsed_date.isoformat(),
            "tgmo": start.isoformat(),
            "tgdong": end.isoformat(),
            "tmdauca": opening_cash,
        })

    def get_manager_summary(self):
        return self.repository.get_manager_summary()

    def list_current_shifts(self):
        return self.repository.list_current_shifts()

    def list_shift_history(
        self, period="all", start_date=None, end_date=None, keyword=""
    ):
        if period not in {
            "all", "today", "yesterday", "7days", "30days",
            "this_week", "this_month", "last_month", "this_year", "custom",
        }:
            raise ValueError("khoảng thời gian lịch sử ca không hợp lệ.")

        keyword = str(keyword or "").strip()
        if period == "custom":
            from datetime import date

            try:
                start = date.fromisoformat(str(start_date or "").strip())
                end = date.fromisoformat(str(end_date or "").strip())
            except (TypeError, ValueError):
                raise ValueError("Ngày bắt đầu và ngày kết thúc không hợp lệ.")

            if start > end:
                raise ValueError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")

            return self.repository.list_shift_history(
                "custom", start.isoformat(), end.isoformat(), keyword
            )

        return self.repository.list_shift_history(period, keyword=keyword)

    def get_shift_detail(self, shift_id):
        return self.repository.get_shift_detail(
            self._validate_shift_id(shift_id)
        )

    def get_shift_roster(self, shift_id):
        return self.repository.get_shift_roster(self._validate_shift_id(shift_id))

    def delete_shift(self, shift_id, is_manager=False):
        if not is_manager:
            raise PermissionError("Chỉ Quản lý/Admin mới được xóa ca làm việc.")
        return self.repository.delete_shift(self._validate_shift_id(shift_id))

    @staticmethod
    def _validate_shift_id(shift_id):
        try:
            value = int(shift_id)
        except (TypeError, ValueError):
            raise ValueError("Mã ca không hợp lệ.")
        if value <= 0:
            raise ValueError("Mã ca phải là số nguyên dương.")
        return value

    @staticmethod
    def parse_cash(value, field_name):
        if isinstance(value, Decimal):
            amount = value
        else:
            raw = str(value if value is not None else "").strip()
            raw = raw.replace(",", "").replace(" ", "")
            if not raw:
                raise ValueError(f"Vui lòng nhập {field_name}.")
            try:
                amount = Decimal(raw)
            except InvalidOperation:
                raise ValueError(f"{field_name} phải là số hợp lệ.")
        if not amount.is_finite() or amount < 0:
            raise ValueError(f"{field_name} phải là số không âm.")
        if amount > Decimal("9999999999999.99"):
            raise ValueError(f"{field_name} vượt quá giới hạn DECIMAL(15,2).")
        return amount.quantize(Decimal("0.01"))
