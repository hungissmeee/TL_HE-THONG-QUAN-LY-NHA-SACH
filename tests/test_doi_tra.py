"""Unit tests for doi tra functionality."""

import json
import unittest
from decimal import Decimal

from core.doi_tra.repository import ReturnRepository
from core.doi_tra.service import ReturnService


class FakeReturnRepository(ReturnRepository):
    def __init__(self):
        self.created = None
        self.deleted = None

    def create_return(self, payload, username, is_admin=False):
        self.created = (payload, username)
        return {
            "return_code": "PDT000001",
            "invoice_code": payload["invoice_code"],
            "total_refund": Decimal("180.00"),
        }

    def delete_return(self, return_code, username, is_admin=False):
        self.deleted = return_code
        return True


class ReturnServiceTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeReturnRepository()
        self.service = ReturnService(self.repository)

    def valid_payload(self):
        return {
            "invoice_code": " HD000001 ",
            "reason": "Sản phẩm bị lỗi",
            "items": [
                {"product_code": "SP001", "quantity": 2, "condition": 1, "action": 0},
                {"product_code": "SP002", "quantity": 1, "condition": 0, "action": 1},
            ],
        }

    def test_return_payload_is_normalized_and_validated(self):
        result = self.service.create_return(self.valid_payload(), "NV001")
        payload, username = self.repository.created
        self.assertEqual(result["return_code"], "PDT000001")
        self.assertEqual(payload["invoice_code"], "HD000001")
        self.assertEqual(username, "NV001")
        self.assertEqual(len(payload["items"]), 2)

    def test_return_rejects_missing_invoice_or_reason(self):
        for key, value in (("invoice_code", ""), ("reason", "  ")):
            data = self.valid_payload()
            data[key] = value
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    self.service.create_return(data, "NV001")

    def test_return_rejects_empty_items(self):
        data = self.valid_payload()
        data["items"] = []
        with self.assertRaisesRegex(ValueError, "ít nhất một"):
            self.service.create_return(data, "NV001")

    def test_return_rejects_non_positive_quantity(self):
        data = self.valid_payload()
        data["items"][0]["quantity"] = 0
        with self.assertRaisesRegex(ValueError, "lớn hơn 0"):
            self.service.create_return(data, "NV001")

    def test_return_rejects_exchange_of_intact_goods(self):
        data = self.valid_payload()
        data["items"][0]["action"] = 1
        with self.assertRaisesRegex(ValueError, "hàng trả đã hỏng"):
            self.service.create_return(data, "NV001")

    def test_return_rejects_duplicate_product_lines(self):
        data = self.valid_payload()
        data["items"].append(dict(data["items"][0]))
        with self.assertRaisesRegex(ValueError, "nhiều lần"):
            self.service.create_return(data, "NV001")

    def test_return_delete_normalizes_code(self):
        self.assertTrue(self.service.delete_return(" PDT000001 ", "NV001"))
        self.assertEqual(self.repository.deleted, "PDT000001")

    def test_refund_is_difference_between_original_and_hypothetical_invoice(self):
        items = [{
            "product_code": "SP001",
            "purchased": 3,
            "processed": 0,
            "refunded": 0,
            "original_price": Decimal("5555.00"),
        }]
        first = self.service.calculate_invoice_refund(
            items,
            [{"product_code": "SP001", "quantity": 1, "condition": 1, "action": 0}],
            Decimal("10.00"),
        )
        self.assertEqual(first["before_total"], Decimal("14998.50"))
        self.assertEqual(first["after_total"], Decimal("9999.00"))
        self.assertEqual(first["total_refund"], Decimal("4999.50"))

        # Lần trả sau phải lấy hóa đơn còn lại làm số dư trước khi trả.
        items[0]["processed"] = 1
        items[0]["refunded"] = 1
        second = self.service.calculate_invoice_refund(
            items,
            [{"product_code": "SP001", "quantity": 1, "condition": 1, "action": 0}],
            Decimal("10.00"),
        )
        self.assertEqual(second["before_total"], Decimal("9999.00"))
        self.assertEqual(second["after_total"], Decimal("4999.50"))
        self.assertEqual(second["total_refund"], Decimal("4999.50"))

        # Trả sản phẩm cuối cùng: hoàn đúng phần còn lại.
        items[0]["processed"] = 2
        items[0]["refunded"] = 2
        last = self.service.calculate_invoice_refund(
            items,
            [{"product_code": "SP001", "quantity": 1, "condition": 1, "action": 0}],
            Decimal("10.00"),
        )
        self.assertEqual(last["before_total"], Decimal("4999.50"))
        self.assertEqual(last["after_total"], Decimal("0.00"))
        self.assertEqual(last["total_refund"], Decimal("4999.50"))
        self.assertEqual(
            first["total_refund"] + second["total_refund"] + last["total_refund"],
            Decimal("14998.50"),
        )

    def test_full_return_refunds_exact_original_discounted_total(self):
        result = self.service.calculate_invoice_refund(
            [
                {
                    "product_code": "SP001",
                    "purchased": 2,
                    "processed": 0,
                    "refunded": 0,
                    "original_price": Decimal("0.05"),
                },
                {
                    "product_code": "SP002",
                    "purchased": 1,
                    "processed": 0,
                    "refunded": 0,
                    "original_price": Decimal("5.555"),
                },
            ],
            [
                {"product_code": "SP001", "quantity": 2, "condition": 1, "action": 0},
                {"product_code": "SP002", "quantity": 1, "condition": 1, "action": 0},
            ],
            Decimal("10.00"),
        )
        self.assertEqual(result["after_total"], Decimal("0.00"))
        self.assertEqual(result["total_refund"], result["before_total"])

    def test_exchange_does_not_reduce_hypothetical_invoice_total(self):
        result = self.service.calculate_invoice_refund(
            [{
                "product_code": "SP001",
                "purchased": 2,
                "processed": 0,
                "refunded": 0,
                "original_price": Decimal("100.00"),
            }],
            [{"product_code": "SP001", "quantity": 1, "condition": 0, "action": 1}],
            Decimal("10.00"),
        )
        self.assertEqual(result["before_total"], Decimal("180.00"))
        self.assertEqual(result["after_total"], Decimal("180.00"))
        self.assertEqual(result["total_refund"], Decimal("0.00"))


class ReturnRepositoryProcedureTests(unittest.TestCase):
    class CaptureRepository(ReturnRepository):
        def __init__(self):
            self.calls = []
            self.one_results = []
            self.all_results = []

        def _fetch_one(self, sql, params=()):
            self.calls.append((sql, tuple(params)))
            return self.one_results.pop(0) if self.one_results else None

        def _fetch_all(self, sql, params=()):
            self.calls.append((sql, tuple(params)))
            return self.all_results.pop(0) if self.all_results else []

    class CaptureCursor:
        def __init__(self, row):
            self.row = row
            self.calls = []

        def execute(self, sql, *params):
            self.calls.append((sql, params))
            return self

        def fetchone(self):
            return self.row

        def close(self):
            pass

    class CaptureConnection:
        def __init__(self, cursor):
            self._cursor = cursor

        def cursor(self):
            return self._cursor

    def setUp(self):
        self.repository = self.CaptureRepository()

    def test_manager_authorization_uses_procedure(self):
        cursor = self.CaptureCursor((1,))
        repository = ReturnRepository(self.CaptureConnection(cursor))
        self.assertEqual(repository.ensure_manager("NV01"), "NV01")
        self.assertEqual(
            cursor.calls,
            [("EXEC dbo.sp_KiemTraQuyenQuanLyDoiTra ?", ("NV01",))],
        )


    def test_employee_role_and_eligible_invoices_use_direct_select(self):
        self.repository.one_results = [("Quản lý",)]
        self.assertEqual(self.repository.get_employee_role("NV01"), "Quản lý")
        self.assertIn("SELECT VAITRO FROM dbo.NHAN_VIEN", self.repository.calls[-1][0])
        self.assertEqual(self.repository.calls[-1][1], ("NV01",))
        self.repository.all_results = [[("HD000001", "2026-11-30")]]
        self.assertEqual(
            self.repository.list_eligible_invoices(),
            [("HD000001", "2026-11-30")],
        )
        sql, params = self.repository.calls[-1]
        self.assertIn("FROM dbo.HOA_DON", sql)
        self.assertIn("DATEADD(HOUR, 7, SYSUTCDATETIME())", sql)
        self.assertIn("TRANGTHAI", sql)
        self.assertEqual(params, ())

    def test_invoice_items_map_processed_and_refunded_quantities(self):
        self.repository.one_results = [("2026-11-30", Decimal("10.00"))]
        self.repository.all_results = [[
            ("SP001", "Sách", "Cuốn", 3, 1, 1, Decimal("100.00"))
        ]]
        result = self.repository.get_invoice_items("HD000001")
        self.assertEqual(result["invoice_code"], "HD000001")
        self.assertEqual(result["discount_rate"], Decimal("10.00"))
        self.assertEqual(
            result["items"],
            [{
                "product_code": "SP001", "product_name": "Sách", "unit": "Cuốn",
                "purchased": 3, "processed": 1, "refunded": 1,
                "remaining": 2, "original_price": Decimal("100.00"),
                "isbn": None, "publication_year": None, "publisher": None,
                "authors": None, "genres": None, "manufactured_at": None,
                "brand": None, "brand_origin": None, "image_url": None,
            }],
        )
        self.assertEqual(len(self.repository.calls), 2)
        self.assertIn("FROM dbo.HOA_DON HD", self.repository.calls[0][0])
        self.assertIn("LEFT JOIN dbo.CHUONG_TRINH_KM", self.repository.calls[0][0])
        self.assertEqual(self.repository.calls[0][1], ("HD000001",))
        self.assertIn("FROM dbo.CHI_TIET_HOA_DON CT", self.repository.calls[1][0])
        self.assertEqual(self.repository.calls[1][1], ("HD000001",))
    def test_invoice_items_reject_missing_or_ineligible_invoice(self):
        with self.assertRaisesRegex(ValueError, "không còn đủ điều kiện"):
            self.repository.get_invoice_items("HD404")


    def test_return_list_and_detail_use_direct_select(self):
        self.repository.all_results = [[
            ("PDT000001", "2026-11-30", "HD000001", "Nhân viên",
             "Hàng lỗi", 2, Decimal("180.00"))
        ]]
        rows = self.repository.list_returns("2026-11-01", "2026-11-30", "PDT")
        self.assertEqual(rows[0][0], "PDT000001")
        self.assertIn("FROM dbo.PHIEU_DOI_TRA PDT", self.repository.calls[-1][0])
        self.assertEqual(
            self.repository.calls[-1][1],
            ("2026-11-01", "2026-11-30", "PDT"),
        )
        self.repository.one_results = [(
            "PDT000001", "2026-11-30", "Hàng lỗi", Decimal("180.00"),
            "HD000001", "NV01", "Nhân viên", "2026-11-30"
        )]
        self.repository.all_results = [[("SP001", "Sách", 2, 1, 0)]]
        detail = self.repository.get_return_detail("PDT000001")
        self.assertEqual(detail["header"]["mapdt"], "PDT000001")
        self.assertEqual(detail["items"][0]["condition"], "Còn nguyên vẹn")
        self.assertEqual(detail["items"][0]["action"], "Hoàn tiền")
        self.assertIn("FROM dbo.PHIEU_DOI_TRA PDT", self.repository.calls[-2][0])
        self.assertEqual(self.repository.calls[-2][1], ("PDT000001",))
        self.assertIn("FROM dbo.vw_ChiTietDoiTra", self.repository.calls[-1][0])
        self.assertEqual(self.repository.calls[-1][1], ("PDT000001",))

    def test_deleted_products_to_restore_pass_json_array_to_select(self):
        self.repository.all_results = [[("SP001", "Sách cũ")]]
        result = self.repository.get_deleted_products_to_restore([
            {"product_code": "SP001", "condition": 1, "action": 0},
            {"product_code": "SP002", "condition": 0, "action": 0},
        ])
        self.assertEqual(result, [{"product_code": "SP001", "product_name": "Sách cũ"}])
        sql, params = self.repository.calls[-1]
        self.assertIn("OPENJSON(@MaSanPhamJson)", sql)
        self.assertIn("FROM dbo.SAN_PHAM SP", sql)
        self.assertEqual(json.loads(params[0]), ["SP001"])
    def test_deleted_products_query_is_skipped_when_no_stock_is_restored(self):
        result = self.repository.get_deleted_products_to_restore([
            {"product_code": "SP001", "condition": 0, "action": 0},
            {"product_code": "SP002", "condition": 0, "action": 1},
        ])
        self.assertEqual(result, [])
        self.assertEqual(self.repository.calls, [])


    def test_only_intact_refund_lines_require_stock_in_and_restore_check(self):
        items = [
            {"product_code": "SP003", "condition": 1, "action": 0},
            {"product_code": "SP002", "condition": 0, "action": 0},
            {"product_code": "SP004", "condition": 0, "action": 1},
            {"product_code": "SP001", "condition": 1, "action": 0},
            {"product_code": "SP003", "condition": 1, "action": 0},
        ]
        self.assertEqual(
            ReturnRepository.get_stock_in_product_codes(items),
            ["SP001", "SP003"],
        )


if __name__ == "__main__":
    unittest.main()
