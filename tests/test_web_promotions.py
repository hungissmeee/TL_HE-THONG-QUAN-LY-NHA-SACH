"""Contract tests for the promotion management HTTP routes."""

import unittest
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from backend.app import create_app
from backend.routes import promotions


def make_context(role="Quản lý", permissions=None, username="tester"):
    return SimpleNamespace(
        db=object(),
        principal={
            "user": {"username": username, "role": role},
            "permissions": permissions if permissions is not None else ["home", "promotions"],
        },
    )


class FakePromotionService:
    def __init__(self, row=None):
        self.row = row or (
            "KM000001", "Khuyến mãi tháng 12", Decimal("15.50"),
            datetime(2026, 12, 1, 8, 0), datetime(2026, 12, 31, 23, 59),
            0, "Đang áp dụng",
        )
        self.created = None
        self.renamed = None
        self.deactivated = None
        self.list_args = None

    def list_promotions(self, keyword="", show_deleted=False):
        self.list_args = (keyword, show_deleted)
        return [self.row]

    def get_promotion(self, code):
        return self.row if code == self.row[0] else None

    def create_promotion(self, data, can_manage=False):
        self.created = (data, can_manage)
        return "KM000002"

    def rename_promotion(self, code, name, can_manage=False):
        self.renamed = (code, name, can_manage)
        return code

    def soft_delete_promotion(self, code, can_manage=False):
        self.deactivated = (code, can_manage)
        return code


class PromotionRouteTests(unittest.TestCase):
    def test_promotion_routes_are_registered_in_fastapi(self):
        schema = create_app().openapi()
        self.assertIn("/api/v1/promotions", schema["paths"])
        self.assertIn("/api/v1/promotions/{promotion_code}/name", schema["paths"])
        self.assertIn("/api/v1/promotions/{promotion_code}/status", schema["paths"])

    def test_list_maps_status_and_permissions(self):
        service = FakePromotionService()
        with patch.object(promotions, "_service", return_value=service):
            result = promotions.list_promotions("tháng 12", True, make_context())
        self.assertEqual(result["items"][0]["makm"], "KM000001")
        self.assertEqual(result["items"][0]["tylegiam"], Decimal("15.50"))
        self.assertEqual(result["items"][0]["trangthai"], "Đang áp dụng")
        self.assertTrue(result["permissions"]["can_manage"])
        self.assertEqual(service.list_args, ("tháng 12", True))

    def test_list_requires_page_permission(self):
        with self.assertRaises(HTTPException) as raised:
            promotions.list_promotions("", False, make_context("Kế toán", ["home"]))
        self.assertEqual(raised.exception.status_code, 403)

    def test_history_is_manager_only(self):
        with self.assertRaises(HTTPException) as denied:
            promotions.promotion_history("TEST", None, make_context("Kế toán"))
        self.assertEqual(denied.exception.status_code, 403)

    def test_create_uses_fixed_rate_and_date_payload(self):
        service = FakePromotionService()
        payload = promotions.PromotionCreate(
            voucher_code="KM000002",
            name="  Khuyến mãi mới  ",
            discount_rate=Decimal("20.25"),
            start_at=datetime(2026, 12, 2, 8, 0),
            end_at=datetime(2026, 12, 30, 22, 0),
        )
        with patch.object(promotions, "_service", return_value=service):
            result = promotions.create_promotion(payload, make_context())
        self.assertEqual(result, {"created": True, "makm": "KM000002"})
        self.assertTrue(service.created[1])
        self.assertEqual(service.created[0]["discount_rate"], Decimal("20.25"))

    def test_create_rejects_non_manager(self):
        payload = promotions.PromotionCreate(
            voucher_code="KM000002",
            name="Khuyến mãi mới", discount_rate=10,
            start_at=datetime(2026, 12, 2), end_at=datetime(2026, 12, 3),
        )
        with self.assertRaises(HTTPException) as raised:
            promotions.create_promotion(payload, make_context("Kế toán"))
        self.assertEqual(raised.exception.status_code, 403)

    def test_used_program_allows_name_only_on_header(self):
        service = FakePromotionService()
        service.row += ("both", 300000, True)
        code = service.row[0]
        payload = promotions.PromotionCreate(
            voucher_code="KM000002",
            name="Tên khác", discount_rate=5, start_at=datetime(2026, 1, 1), end_at=datetime(2026, 2, 1),
        )
        with patch.object(promotions, "_service", return_value=service):
            self.assertTrue(promotions.get_promotion(code, make_context())["item"]["used"])
            with self.assertRaises(HTTPException) as blocked:
                promotions.edit_promotion(code, payload, make_context())
            self.assertEqual(blocked.exception.status_code, 409)
            with self.assertRaises(HTTPException) as blocked:
                promotions.update_promotion_status(code, promotions.PromotionStatusWrite(inactive=True), make_context())
            self.assertEqual(blocked.exception.status_code, 409)
            promotions.rename_promotion(code, promotions.PromotionRename(name="Tên mới"), make_context())
            self.assertEqual(service.renamed, (code, "Tên mới", True))

    def test_minimum_must_be_nonnegative_whole_dong(self):
        for invalid in (-1, 10.5, True, 10**13):
            with self.assertRaises(ValidationError):
                promotions.PromotionCreate(name="Sách", voucher_code="SAVE", discount_rate=10, minimum_subtotal=invalid,
                                           start_at=datetime(2026, 1, 1), end_at=datetime(2026, 2, 1))

    def test_max_discount_is_strict_and_returned_on_listing_and_detail(self):
        for invalid in (-1, 10.5, True, 10**13):
            with self.assertRaises(ValidationError):
                promotions.PromotionCreate(name="Sách", voucher_code="SAVE", discount_rate=10, max_discount=invalid,
                                           start_at=datetime(2026, 1, 1), end_at=datetime(2026, 2, 1))
        service = FakePromotionService()
        service.row += ("shop", 300000, True, 60000, 100, 3000000, 2, Decimal("105000.00"))
        with patch.object(promotions, "_service", return_value=service):
            self.assertEqual(promotions.list_promotions("", False, make_context())["items"][0]["max_discount"], 60000)
            item = promotions.get_promotion(service.row[0], make_context())["item"]
            self.assertEqual((item["max_discount"], item["usage_limit"], item["budget"]), (60000, 100, 3000000))
            self.assertEqual((item["usage_count"], item["discount_committed"]), (2, 105000))

    def test_exhausted_codes_are_visible_to_managers_but_not_marked_active(self):
        base = FakePromotionService().row + ("shop", 0, True, 60000)
        self.assertEqual(promotions._promotion(base + (1, 0, 1, 25000))["trangthai"], "Hết lượt")
        self.assertEqual(promotions._promotion(base + (0, 25000, 1, 25000))["trangthai"], "Hết ngân sách")
        self.assertEqual(promotions._promotion(base + (1, 25000, 0, 0))["trangthai"], "Đang áp dụng")
        last = promotions._promotion(base + (0, 1, 1, 25000))
        self.assertEqual((last["trangthai"], last["remaining_budget"], last["overspend"]), ("Hết ngân sách", 0, 24999))

    def test_limit_and_budget_reject_invalid_amounts(self):
        for field, upper in (("usage_limit", 2**31), ("budget", 10**13),
                             ("per_account_limit", 2**31), ("minimum_quantity", 2**31)):
            for value in (-1, 1.5, True, upper):
                with self.assertRaises(ValidationError):
                    promotions.PromotionCreate(name="Sách", discount_rate=10, scope="shop", voucher_code="SAVE",
                                               start_at=datetime(2026, 1, 1), end_at=datetime(2026, 2, 1),
                                               **{field: value})

    def test_get_maps_inactive_promotion_status(self):
        row = (
            "KM000001", "Khuyến mãi cũ", Decimal("10.00"),
            datetime(2026, 1, 1), datetime(2026, 1, 31), 1, "Đã xóa",
        )
        service = FakePromotionService(row)
        with patch.object(promotions, "_service", return_value=service):
            result = promotions.get_promotion("KM000001", make_context())
        self.assertTrue(result["item"]["is_deleted"])
        self.assertEqual(result["item"]["trangthai"], "Ngừng áp dụng")

    def test_rename_delegates_only_the_name(self):
        service = FakePromotionService()
        payload = promotions.PromotionRename(name="Tên đã đổi")
        with patch.object(promotions, "_service", return_value=service):
            result = promotions.rename_promotion("KM000001", payload, make_context())
        self.assertEqual(result, {"updated": True, "makm": "KM000001"})
        self.assertEqual(service.renamed, ("KM000001", "Tên đã đổi", True))

    def test_rename_rejects_inactive_promotion(self):
        row = (
            "KM000001", "Đã ngừng", Decimal("10.00"),
            datetime(2026, 1, 1), datetime(2026, 1, 31), 1, "Đã xóa",
        )
        service = FakePromotionService(row)
        payload = promotions.PromotionRename(name="Tên mới")
        with patch.object(promotions, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                promotions.rename_promotion("KM000001", payload, make_context())
        self.assertEqual(raised.exception.status_code, 409)
        self.assertIsNone(service.renamed)

    def test_rename_schema_does_not_allow_discount_rate_changes(self):
        with self.assertRaises(ValidationError):
            promotions.PromotionRename.model_validate({
                "name": "Tên mới",
                "discount_rate": 50,
            })

    def test_deactivate_uses_soft_delete(self):
        service = FakePromotionService()
        payload = promotions.PromotionStatusWrite(inactive=True)
        with patch.object(promotions, "_service", return_value=service):
            result = promotions.update_promotion_status("KM000001", payload, make_context())
        self.assertEqual(result, {"updated": True, "makm": "KM000001", "is_deleted": True})
        self.assertEqual(service.deactivated, ("KM000001", True))

    def test_reactivate_is_not_supported(self):
        payload = promotions.PromotionStatusWrite(inactive=False)
        with self.assertRaises(HTTPException) as raised:
            promotions.update_promotion_status("KM000001", payload, make_context())
        self.assertEqual(raised.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
