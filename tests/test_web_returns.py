"""Contract tests for the return-management HTTP routes."""

import unittest
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from backend.app import create_app
from backend.routes import returns


def make_context(role="Quản lý", permissions=None, username="manager01"):
    return SimpleNamespace(
        db=object(),
        principal={
            "user": {"username": username, "role": role},
            "permissions": permissions if permissions is not None else ["home", "returns"],
        },
    )


class FakeReturnService:
    def __init__(self, row=None, invoice=None, deleted_products=None):
        self.row = row or (
            "PDT000001", datetime(2026, 12, 1, 10, 30),
            "HD000001", "Nhân viên A", "Sách bị lỗi",
            2, Decimal("200.00"),
        )
        self.invoice = invoice or {
            "invoice_code": "HD000001",
            "invoice_date": datetime(2026, 12, 1, 9, 0),
            "discount_rate": Decimal("10.00"),
            "items": [{
                "product_code": "SP001", "product_name": "Sách A",
                "unit": "Cuốn", "purchased": 3, "processed": 0,
                "refunded": 0, "remaining": 3,
                "original_price": Decimal("100.00"),
            }],
        }
        self.deleted_products = deleted_products or []
        self.created = None
        self.deleted = None
        self.manager_checks = []
        self.list_args = None

    def ensure_manager(self, username, is_admin=False):
        self.manager_checks.append((username, is_admin))
        return "admin" if is_admin else username

    def list_returns(self, start_date, end_date, keyword=""):
        self.list_args = (start_date, end_date, keyword)
        return [self.row]

    def list_eligible_invoices(self):
        return [("HD000001", datetime(2026, 12, 1, 9, 0))]

    def get_invoice_items(self, invoice_code):
        if invoice_code != self.invoice["invoice_code"]:
            raise ValueError("Hóa đơn không còn đủ điều kiện đổi trả.")
        return self.invoice

    def get_deleted_products_to_restore(self, items):
        return self.deleted_products

    def calculate_invoice_refund(self, invoice_items, selected_items, discount_rate):
        self.calculation = (invoice_items, selected_items, discount_rate)
        return {
            "before_total": Decimal("270.00"),
            "after_total": Decimal("180.00"),
            "total_refund": Decimal("90.00"),
        }

    def create_return(self, payload, username, is_admin=False, confirmed_restore_codes=None):
        self.created = (payload, username, is_admin, confirmed_restore_codes)
        return {
            "return_code": "PDT000002",
            "invoice_code": payload["invoice_code"],
            "total_refund": Decimal("90.00"),
            "restored_products": list(confirmed_restore_codes or []),
        }

    def get_return_detail(self, code):
        if code != "PDT000001":
            raise LookupError("Không tìm thấy phiếu đổi trả.")
        return {
            "header": {"mapdt": code, "mahd": "HD000001", "refund": Decimal("200.00")},
            "items": [{"masp": "SP001", "quantity": 2, "condition": "Còn nguyên vẹn", "action": "Hoàn tiền"}],
        }

    def delete_return(self, code, username, is_admin=False):
        self.deleted = (code, username, is_admin)
        return True


class ReturnRouteTests(unittest.TestCase):
    def test_return_routes_are_registered(self):
        paths = create_app().openapi()["paths"]
        self.assertIn("/api/v1/returns", paths)
        self.assertIn("/api/v1/returns/preview", paths)
        self.assertIn("/api/v1/returns/eligible-invoices", paths)
        self.assertIn("/api/v1/returns/{return_code}", paths)

    def test_list_returns_maps_rows_and_permissions_for_manager(self):
        service = FakeReturnService()
        with patch.object(returns, "_service", return_value=service):
            result = returns.list_returns(
                date(2026, 12, 1), date(2026, 12, 1), "Sách", make_context()
            )
        self.assertEqual(result["items"][0]["mapdt"], "PDT000001")
        self.assertEqual(result["items"][0]["quantity"], 2)
        self.assertTrue(result["permissions"]["can_create"])
        self.assertFalse(result["permissions"]["can_delete"])
        self.assertEqual(service.list_args, (date(2026, 12, 1), date(2026, 12, 1), "Sách"))

    def test_accountant_can_view_but_cannot_create_or_delete(self):
        service = FakeReturnService()
        accountant = make_context("Kế toán")
        with patch.object(returns, "_service", return_value=service):
            listed = returns.list_returns(date(2026, 12, 1), date(2026, 12, 1), "", accountant)
            detail = returns.get_return_detail("PDT000001", accountant)
        self.assertFalse(listed["permissions"]["can_create"])
        self.assertFalse(listed["permissions"]["can_delete"])
        self.assertFalse(detail["permissions"]["can_delete"])

    def test_list_rejects_user_without_returns_permission(self):
        with self.assertRaises(HTTPException) as raised:
            returns.list_returns(date(2026, 12, 1), date(2026, 12, 1), "", make_context("Thu ngân", ["home"]))
        self.assertEqual(raised.exception.status_code, 403)

    def test_invalid_date_range_is_rejected(self):
        with self.assertRaises(HTTPException) as raised:
            returns.list_returns(date(2026, 12, 2), date(2026, 12, 1), "", make_context())
        self.assertEqual(raised.exception.status_code, 422)

    def test_eligible_invoices_and_invoice_items_are_manager_only(self):
        service = FakeReturnService()
        with patch.object(returns, "_service", return_value=service):
            invoices = returns.eligible_invoices(make_context())
            items = returns.invoice_return_items("HD000001", make_context())
        self.assertEqual(invoices["items"][0]["mahd"], "HD000001")
        self.assertEqual(items["items"][0]["remaining"], 3)
        self.assertEqual(len(service.manager_checks), 2)

        with self.assertRaises(HTTPException) as raised:
            returns.eligible_invoices(make_context("Kế toán"))
        self.assertEqual(raised.exception.status_code, 403)

    def test_preview_returns_exact_server_calculation_and_soft_deleted_products(self):
        deleted = [{"product_code": "SP001", "product_name": "Sách A"}]
        service = FakeReturnService(deleted_products=deleted)
        payload = returns.ReturnSelectionWrite(
            invoice_code="HD000001",
            items=[{"product_code": "SP001", "quantity": 1, "condition": 1, "action": 0}],
        )
        with patch.object(returns, "_service", return_value=service):
            result = returns.preview_return(payload, make_context())
        self.assertEqual(result["total_refund"], Decimal("90.00"))
        self.assertEqual(result["deleted_products_to_restore"], deleted)

    def test_create_return_passes_only_confirmed_restore_codes_to_service(self):
        deleted = [{"product_code": "SP001", "product_name": "Sách A"}]
        service = FakeReturnService(deleted_products=deleted)
        payload = returns.ReturnCreate(
            invoice_code="HD000001",
            reason="Sách bị lỗi",
            items=[{"product_code": "SP001", "quantity": 1, "condition": 1, "action": 0}],
            confirmed_restore_codes=["SP001"],
        )
        with patch.object(returns, "_service", return_value=service):
            result = returns.create_return(payload, make_context())
        self.assertEqual(result["mapdt"], "PDT000002")
        self.assertEqual(service.created[1:], ("manager01", False, ["SP001"]))

    def test_create_return_requires_restore_confirmation(self):
        deleted = [{"product_code": "SP001", "product_name": "Sách A"}]
        service = FakeReturnService(deleted_products=deleted)
        payload = returns.ReturnCreate(
            invoice_code="HD000001",
            reason="Hoàn hàng",
            items=[{"product_code": "SP001", "quantity": 1, "condition": 1, "action": 0}],
        )
        with patch.object(returns, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                returns.create_return(payload, make_context())
        self.assertEqual(raised.exception.status_code, 409)
        self.assertIsNone(service.created)

    def test_exchange_requires_damaged_condition_and_strict_flags(self):
        with self.assertRaises(ValidationError):
            returns.ReturnItemWrite(
                product_code="SP001", quantity=1, condition=True, action=1
            )
        service = FakeReturnService()
        payload = returns.ReturnCreate(
            invoice_code="HD000001",
            reason="Đổi sản phẩm",
            items=[{"product_code": "SP001", "quantity": 1, "condition": 1, "action": 1}],
        )
        with patch.object(returns, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                returns.create_return(payload, make_context())
        self.assertEqual(raised.exception.status_code, 422)
        self.assertIsNone(service.created)

    def test_delete_is_admin_only(self):
        service = FakeReturnService()
        with patch.object(returns, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                returns.delete_return("PDT000001", make_context())
        self.assertEqual(raised.exception.status_code, 403)
        self.assertIsNone(service.deleted)

        admin = make_context("Quản trị hệ thống", ["returns"], username="admin")
        with patch.object(returns, "_service", return_value=service):
            result = returns.delete_return("PDT000001", admin)
        self.assertEqual(result, {"deleted": True, "mapdt": "PDT000001"})
        self.assertEqual(service.deleted, ("PDT000001", "admin", True))


if __name__ == "__main__":
    unittest.main()
