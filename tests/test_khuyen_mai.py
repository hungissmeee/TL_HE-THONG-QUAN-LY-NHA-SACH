"""Unit tests for khuyen mai functionality and permissions."""

import unittest
from tests._test_support import *


class FakePromotionRepository(KhuyenMaiRepository):
    def __init__(self):
        self.created = None
        self.renamed = None
        self.deleted = None

    def create_promotion(self, data):
        self.created = data
        return "KM000123"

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
            "name": "  Khuyến mãi cuối tuần  ",
            "discount_rate": "15.5",
            "start_at": datetime(2026, 11, 28, 7, 0),
            "end_at": datetime(2026, 12, 1, 22, 0),
        }

    def test_create_promotion_normalizes_fields(self):
        code = self.service.create_promotion(self.valid_data(), can_manage=True)
        self.assertEqual(code, "KM000123")
        self.assertEqual(self.repository.created["name"], "Khuyến mãi cuối tuần")
        self.assertEqual(self.repository.created["discount_rate"], Decimal("15.50"))
        self.assertEqual(self.repository.created["start_at"], datetime(2026, 11, 28, 7, 0))

    def test_create_promotion_requires_manager(self):
        with self.assertRaises(PermissionError):
            self.service.create_promotion(self.valid_data(), can_manage=False)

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

    def test_rename_promotion_requires_manager(self):
        with self.assertRaises(PermissionError):
            self.service.rename_promotion("KM001", "New", can_manage=False)

    def test_soft_delete_promotion_requires_manager(self):
        with self.assertRaises(PermissionError):
            self.service.soft_delete_promotion("KM001", can_manage=False)

    def test_soft_delete_promotion_normalizes_code(self):
        self.assertEqual(
            self.service.soft_delete_promotion(" KM001 ", can_manage=True),
            "KM001",
        )
        self.assertEqual(self.repository.deleted, "KM001")


if __name__ == "__main__":
    unittest.main()

class PromotionPermissionTests(unittest.TestCase):
    """Chỉ Admin/Quản lý được xem và quản lý chương trình khuyến mãi."""

    def test_promotion_view_and_manage_require_admin_or_manager(self):
        import inspect
        from ui.khuyen_mai.danh_sach import PromotionWindow

        source = inspect.getsource(PromotionWindow.__init__)
        self.assertIn(
            'self.is_admin or self.employee_role.casefold() == "quản lý"',
            source,
        )
        self.assertIn("self.can_manage = self.can_view", source)
