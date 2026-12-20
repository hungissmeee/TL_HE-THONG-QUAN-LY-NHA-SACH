"""Unit tests for khuyen mai functionality."""

import unittest
from datetime import datetime
from decimal import Decimal

from core.khuyen_mai.repository import KhuyenMaiRepository
from core.khuyen_mai.service import KhuyenMaiService


class FakePromotionRepository(KhuyenMaiRepository):
    def __init__(self):
        self.created = None
        self.renamed = None
        self.deleted = None

    def create_promotion(self, data):
        self.created = data
        return data["voucher_code"]

    def rename_promotion(self, promotion_code, name):
        self.renamed = (promotion_code, name)
        return promotion_code

    def soft_delete_promotion(self, promotion_code):
        self.deleted = promotion_code
        return promotion_code


class PromotionServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakePromotionRepository()
        self.service = KhuyenMaiService(self.repository)

    def valid_data(self):
        return {
            "voucher_code": "quay-20",
            "name": "  Khuyến mãi cuối tuần  ",
            "discount_rate": "15.5",
            "start_at": datetime(2026, 11, 28, 7, 0),
            "end_at": datetime(2026, 12, 1, 22, 0),
        }

    def test_create_promotion_normalizes_fields(self):
        code = self.service.create_promotion(self.valid_data(), can_manage=True)
        self.assertEqual(code, "QUAY-20")
        self.assertEqual(self.repository.created["voucher_code"], "QUAY-20")
        self.assertEqual(self.repository.created["name"], "Khuyến mãi cuối tuần")
        self.assertEqual(self.repository.created["discount_rate"], Decimal("15.50"))
        self.assertEqual(self.repository.created["start_at"], datetime(2026, 11, 28, 7, 0))

    def test_one_manual_code_is_required_at_the_counter_and_online(self):
        for scope in ("pos", "shop", "both", "shipping"):
            for value in (None, "", "AB", "SACH 50", "A"*33):
                with self.subTest(scope=scope, value=value), self.assertRaises(ValueError):
                    self.service.create_promotion(dict(self.valid_data(), scope=scope, voucher_code=value), can_manage=True)
        for invalid in (dict(scope="pos", is_public=True), dict(scope="both", per_account_limit=1),
                        dict(scope="shop", require_bundle=True), dict(scope="items", items=[], require_bundle=True)):
            with self.assertRaises(ValueError):
                self.service.create_promotion(dict(self.valid_data(), **invalid), can_manage=True)

    def test_discount_cap_requires_shop_only_scope(self):
        for scope, voucher in (("pos", None), ("both", "CODE")):
            for field in ("max_discount", "usage_limit", "budget"):
                data = dict(self.valid_data(), scope=scope, voucher_code=voucher, **{field: 100})
                with self.assertRaisesRegex(ValueError, "riêng cho Shop"):
                    self.service.create_promotion(data, can_manage=True)
        self.service.create_promotion(dict(self.valid_data(), scope="shop", voucher_code="SAVE", max_discount=60000),
                                      can_manage=True)
        self.assertEqual(self.repository.created["max_discount"], 60000)

    def test_create_promotion_requires_name(self):
        data = self.valid_data()
        data["name"] = " "
        with self.assertRaisesRegex(ValueError, "không được để trống"):
            self.service.create_promotion(data, can_manage=True)

    def test_create_promotion_rejects_name_over_database_limit(self):
        data = self.valid_data()
        data["name"] = "x" * 101
        with self.assertRaisesRegex(ValueError, "100 ký tự"):
            self.service.create_promotion(data, can_manage=True)

    def test_create_promotion_rejects_invalid_discount(self):
        for rate in ("-0.01", "100.01", "NaN", "Infinity", "invalid"):
            data = self.valid_data()
            data["discount_rate"] = rate
            with self.subTest(rate=rate):
                with self.assertRaises(ValueError):
                    self.service.create_promotion(data, can_manage=True)

    def test_create_promotion_accepts_zero_and_one_hundred_percent(self):
        for rate in ("0", "100"):
            data = self.valid_data()
            data["discount_rate"] = rate
            self.service.create_promotion(data, can_manage=True)
            self.assertEqual(self.repository.created["discount_rate"], Decimal(rate).quantize(Decimal("0.01")))

    def test_create_promotion_rejects_end_before_start(self):
        data = self.valid_data()
        data["end_at"] = datetime(2026, 11, 28, 7, 0)
        with self.assertRaisesRegex(ValueError, "phải sau"):
            self.service.create_promotion(data, can_manage=True)

    def test_create_promotion_rejects_timezone_aware_datetime(self):
        data = self.valid_data()
        data["start_at"] = "2026-11-28T07:00:00+07:00"
        with self.assertRaisesRegex(ValueError, "không kèm timezone"):
            self.service.create_promotion(data, can_manage=True)

    def test_rename_promotion_only_delegates_name(self):
        self.assertEqual(
            self.service.rename_promotion(" KM000123 ", "  Đổi tên  ", can_manage=True),
            "KM000123",
        )
        self.assertEqual(self.repository.renamed, ("KM000123", "Đổi tên"))

    def test_soft_delete_promotion_normalizes_code(self):
        self.assertEqual(
            self.service.soft_delete_promotion(" KM001 ", can_manage=True),
            "KM001",
        )
        self.assertEqual(self.repository.deleted, "KM001")


class PromotionRepositoryProcedureTests(unittest.TestCase):
    class CaptureCursor:
        def __init__(self, one_results=None, all_results=None):
            self.one_results = list(one_results or [])
            self.all_results = list(all_results or [])
            self.calls = []

        def execute(self, sql, *params):
            self.calls.append((sql, params))
            return self

        def fetchone(self):
            return self.one_results.pop(0) if self.one_results else None

        def fetchall(self):
            return self.all_results.pop(0) if self.all_results else []

        def close(self):
            pass

    class CaptureConnection:
        def __init__(self, cursor):
            self._cursor = cursor
            self.committed = False
            self.rolled_back = False

        def cursor(self):
            return self._cursor

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

    def repository(self, one_results=None, all_results=None):
        cursor = self.CaptureCursor(one_results, all_results)
        connection = self.CaptureConnection(cursor)
        return KhuyenMaiRepository(connection), cursor, connection


    def test_employee_role_uses_direct_select(self):
        repository, cursor, _ = self.repository(one_results=[("Quản lý",)])
        self.assertEqual(repository.get_employee_role("NV01"), "Quản lý")
        self.assertIn("SELECT VAITRO FROM dbo.NHAN_VIEN", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("NV01",))
    def test_manager_check_uses_authorization_procedure(self):
        cursor = self.CaptureCursor(one_results=[(1,)])
        KhuyenMaiRepository._require_manager(cursor)
        self.assertEqual(
            cursor.calls,
            [("EXEC dbo.sp_KiemTraQuyenQuanLy", ())],
        )

    def test_promotion_list_passes_keyword_and_deleted_filter(self):
        repository, cursor, _ = self.repository(
            one_results=[(1,)],
            all_results=[[
                ("KM001", "Khuyến mãi", Decimal("10.00"),
                 datetime(2026, 11, 1), datetime(2026, 11, 30), 0, "Đang áp dụng")
            ]]
        )
        rows = repository.list_promotions(" KM ", show_deleted=True)
        self.assertEqual(rows[0][0], "KM001")
        self.assertIn("FROM dbo.vw_DanhSachKhuyenMai", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("KM", 1))
        self.assertIn("EXEC dbo.sp_KiemTraQuyenQuanLy", cursor.calls[-2][0])


    def test_promotion_detail_uses_shared_view(self):
        row = (
            "KM001", "Khuyến mãi", Decimal("10.00"),
            datetime(2026, 11, 1), datetime(2026, 11, 30), 0, "Đang áp dụng"
        )
        repository, cursor, _ = self.repository(one_results=[row])
        self.assertEqual(repository.get_promotion("KM001"), row)
        self.assertIn("FROM dbo.vw_DanhSachKhuyenMai", cursor.calls[-1][0])
        self.assertEqual(cursor.calls[-1][1], ("KM001",))
if __name__ == "__main__":
    unittest.main()
