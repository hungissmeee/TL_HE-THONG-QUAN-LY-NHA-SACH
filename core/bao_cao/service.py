"""Service xác thực tham số cho trung tâm báo cáo POS."""

from datetime import date

from core.bao_cao.repository import BaoCaoRepository


DEFAULT_SALES_DAYS = 7
DEFAULT_COVERAGE_DAYS = 14
DEFAULT_RESERVE = 10
PERIODS = {"day", "month", "quarter", "year"}


class BaoCaoService:
    """Facade chỉ cho phép gọi các báo cáo đã định nghĩa."""

    def __init__(self, repository):
        if not isinstance(repository, BaoCaoRepository):
            raise TypeError("repository phải là BaoCaoRepository.")
        self.repository = repository

    @staticmethod
    def validate_dates(start_date, end_date):
        try:
            start = date.fromisoformat(str(start_date))
            end = date.fromisoformat(str(end_date))
        except (TypeError, ValueError):
            raise ValueError("Khoảng ngày báo cáo không hợp lệ.")
        if start > end:
            raise ValueError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")
        return start.isoformat(), end.isoformat()

    @staticmethod
    def _keyword(value):
        value = str(value or "").strip()
        if len(value) > 100:
            raise ValueError("Từ khóa tìm kiếm không được vượt quá 100 ký tự.")
        return value

    def employees(self):
        return self.repository.employees()

    def daily_sales_report(self, start_date, end_date, employee_code=None, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.daily_sales_report(
            start, end, str(employee_code or "").strip() or None,
            self._keyword(keyword),
        )

    def sales_by_period_report(self, start_date, end_date, period="day"):
        start, end = self.validate_dates(start_date, end_date)
        if period not in PERIODS:
            raise ValueError("Kiểu tổng hợp thời gian không hợp lệ.")
        return self.repository.sales_by_period_report(start, end, period)

    def counter_vnpay_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.counter_vnpay_report(start, end, self._keyword(keyword))

    def cash_flow_report(self, start_date, end_date, period="day"):
        start, end = self.validate_dates(start_date, end_date)
        if period not in PERIODS:
            raise ValueError("Kiểu tổng hợp thời gian không hợp lệ.")
        return self.repository.cash_flow_report(start, end, period)

    def revenue_report(self, start_date, end_date, period="day"):
        start, end = self.validate_dates(start_date, end_date)
        if period not in PERIODS:
            raise ValueError("Kiểu tổng hợp thời gian không hợp lệ.")
        return self.repository.revenue_report(start, end, period)

    def revenue_by_shift_report(self, start_date, end_date):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.revenue_by_shift_report(start, end)

    def sales_by_employee_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.sales_by_employee_report(start, end, self._keyword(keyword))

    def sales_by_product_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.sales_by_product_report(start, end, self._keyword(keyword))

    def promotion_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.promotion_report(start, end, self._keyword(keyword))

    def return_detail_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.return_detail_report(start, end, self._keyword(keyword))

    def import_detail_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.import_detail_report(start, end, self._keyword(keyword))

    def import_product_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.import_product_report(
            start, end, self._keyword(keyword)
        )

    def import_supplier_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.import_supplier_report(start, end, self._keyword(keyword))

    def aging_report(self, years, keyword=""):
        if years not in (0, 1, 2):
            raise ValueError("Ngưỡng tuổi tồn không hợp lệ.")
        return self.repository.aging_report(years, self._keyword(keyword))

    def member_report(self, tier, keyword=""):
        if tier not in (0, 1, 2, 3, 4):
            raise ValueError("Hạng hội viên không hợp lệ.")
        return self.repository.member_report(tier, self._keyword(keyword))

    def flash_report(self, start, end, keyword=""):
        return self.repository.flash_report(*self.validate_dates(start, end), self._keyword(keyword))

    @staticmethod
    def _stock_threshold(threshold, status):
        try:
            threshold = int(threshold)
        except (TypeError, ValueError):
            raise ValueError("Ngưỡng sắp hết hàng phải là số nguyên.")
        if threshold < 1 or threshold > 100000:
            raise ValueError("Ngưỡng sắp hết hàng phải từ 1 đến 100000.")
        if status not in {"all", "low", "out"}:
            raise ValueError("Tình trạng tồn kho không hợp lệ.")
        return threshold

    def current_inventory_report(self, threshold=5, status="all", keyword=""):
        return self.repository.current_inventory_report(
            self._stock_threshold(threshold, status), status, self._keyword(keyword)
        )

    def stock_movement_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.stock_movement_report(start, end, self._keyword(keyword))

    def stock_card_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.stock_card_report(start, end, self._keyword(keyword))

    def shift_report(self, start_date, end_date):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.shift_report(start, end)

    def closed_shift_report(self, start_date, end_date):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.closed_shift_report(start, end)

    def channel_sales_report(self, start_date, end_date, period="day"):
        start, end = self.validate_dates(start_date, end_date)
        if period not in PERIODS:
            raise ValueError("Kiểu tổng hợp thời gian không hợp lệ.")
        return self.repository.channel_sales_report(start, end, period)

    def online_sales_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.online_sales_report(start, end, self._keyword(keyword))

    def best_sellers_report(self, start_date, end_date, keyword="", threshold=5, status="all"):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.best_sellers_report(
            start, end, self._keyword(keyword), self._stock_threshold(threshold, status), status
        )

    def online_cancellations_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.online_cancellations_report(start, end, self._keyword(keyword))

    def online_returns_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.online_returns_report(start, end, self._keyword(keyword))

    def restock_report(self, through, history, coverage, reserve, keyword=""):
        if not (1 <= history <= 365 and 1 <= coverage <= 365 and 0 <= reserve <= 100000):
            raise ValueError("Số ngày hoặc mức dự phòng không hợp lệ.")
        return self.repository.restock_report(through, history, coverage, reserve, self._keyword(keyword))

    def actual_profit_report(self, start_date, end_date, period="day"):
        start, end = self.validate_dates(start_date, end_date)
        if period not in PERIODS:
            raise ValueError("Kiểu tổng hợp thời gian không hợp lệ.")
        return self.repository.actual_profit_report(start, end, period)

    def voucher_report(self, start_date, end_date, keyword=""):
        start, end = self.validate_dates(start_date, end_date)
        return self.repository.voucher_report(start, end, self._keyword(keyword))
