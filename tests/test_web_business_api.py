"""Contract tests for the product and catalog HTTP endpoints."""
import unittest
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from backend.routes import catalogs, products, suppliers
from backend.routes.common import require_page
from backend.routes.products import ProductWrite
from core.catalog_config import CATALOGS
from core.san_pham.repository import ProductHasStockError


def context(role="Quản lý", permissions=None):
    return SimpleNamespace(
        db=object(),
        principal={
            "user": {"username": "tester", "role": role},
            "permissions": permissions or ["home", "products", "authors", "genres", "publishers", "brands"],
        },
    )


class FakeProductService:
    def __init__(self, permissions=None):
        self.permissions = permissions or {
            "can_add": True, "can_edit": True,
            "can_delete": True, "can_edit_sale_price": False,
        }
        self.saved = None
        self.deleted = None

    def get_permissions(self):
        return self.permissions

    def list_products(self, keyword=""):
        return [{"masp": "SP001", "tensp": "Sách thử", "giaban": Decimal("12.50")}]

    def get_product_detail(self, code):
        return {"masp": code, "loai": "Sách", "authors": ["Tác giả A"], "genres": ["Văn học"]}

    def get_product_for_edit(self, code):
        return {"masp": code, "selected_author_codes": {"TG001"}, "selected_genre_codes": {"TL001"}}

    def get_lookup_data(self, **kwargs):
        return {"publishers": [("NXB001", "NXB", 0)], "authors": [("TG001", "TG", 0)], "genres": [("TL001", "TL", 0)], "brands": []}

    def preview_next_product_code(self):
        return "SP002"

    def save_product(self, payload, product_code=None):
        self.saved = (payload, product_code)
        return product_code or "SP002"

    def soft_delete_product(self, code):
        self.deleted = code
        return "Sách thử"


class FakeSupplierService:
    def __init__(self, supplier=None):
        self.supplier = supplier or ("NCC001", "Nhà cung cấp A", "0900000000", "Huế", "MST001", 0)
        self.saved = None
        self.status = None

    def list_suppliers(self, keyword="", show_inactive=False):
        rows = [self.supplier]
        return rows if show_inactive or not bool(self.supplier[5]) else []

    def get_supplier(self, code):
        return self.supplier if code == self.supplier[0] else None

    def preview_next_code(self):
        return "NCC002"

    def save_supplier(self, data, supplier_code=None):
        self.saved = (data, supplier_code)
        return supplier_code or "NCC002"

    def set_supplier_status(self, code, inactive):
        self.status = (code, inactive)
        return code == self.supplier[0] and bool(inactive) != bool(self.supplier[5])


class FakeCatalogService:
    def __init__(self):
        self.created = None
        self.updated = None
        self.deleted = None

    def list_records(self, keyword=""):
        return [{"MATG": "TG001", "TENTG": "Nguyễn Văn A"}]

    def can_soft_delete(self):
        return True

    def preview_next_code(self):
        return "TG002"

    def create_record(self, values):
        self.created = values
        return "TG002"

    def update_record(self, code, values):
        self.updated = (code, values)
        return True

    def soft_delete(self, code):
        self.deleted = code
        return True


class BusinessRouteContractTests(unittest.TestCase):
    def supplier_context(self, role="Quản lý", permissions=None):
        return context(
            role=role,
            permissions=permissions or ["home", "suppliers"],
        )

    def test_supplier_list_returns_status_and_role_permissions(self):
        service = FakeSupplierService()
        with patch.object(suppliers, "_service", return_value=service):
            result = suppliers.list_suppliers("NCC", True, self.supplier_context("Nhân viên kho"))
        self.assertEqual(result["items"][0]["mancc"], "NCC001")
        self.assertTrue(result["items"][0]["is_deleted"] is False)
        self.assertFalse(result["permissions"]["can_manage"])

    def test_supplier_list_rejects_user_without_page_permission(self):
        with self.assertRaises(HTTPException) as raised:
            suppliers.list_suppliers("", False, self.supplier_context("Thu ngân", ["home"]))
        self.assertEqual(raised.exception.status_code, 403)

    def test_supplier_create_is_manager_only_and_uses_shared_service(self):
        service = FakeSupplierService()
        payload = suppliers.SupplierWrite(name=" Nhà cung cấp mới ", phone="0900", address="Huế", tax="MST")
        with patch.object(suppliers, "_service", return_value=service):
            result = suppliers.create_supplier(payload, self.supplier_context())
        self.assertEqual(result, {"created": True, "supplier_code": "NCC002"})
        self.assertEqual(service.saved[1], None)
        self.assertEqual(service.saved[0]["name"], " Nhà cung cấp mới ")

    def test_supplier_create_rejects_warehouse_user(self):
        service = FakeSupplierService()
        payload = suppliers.SupplierWrite(name="Nhà cung cấp mới")
        with patch.object(suppliers, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                suppliers.create_supplier(payload, self.supplier_context("Nhân viên kho"))
        self.assertEqual(raised.exception.status_code, 403)
        self.assertIsNone(service.saved)

    def test_supplier_update_rejects_inactive_supplier(self):
        inactive = ("NCC001", "NCC", None, None, None, 1)
        service = FakeSupplierService(inactive)
        payload = suppliers.SupplierWrite(name="Tên mới")
        with patch.object(suppliers, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                suppliers.update_supplier("NCC001", payload, self.supplier_context())
        self.assertEqual(raised.exception.status_code, 409)
        self.assertIsNone(service.saved)

    def test_supplier_status_change_requires_manager(self):
        service = FakeSupplierService()
        payload = suppliers.SupplierStatusWrite(inactive=True)
        with patch.object(suppliers, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                suppliers.update_supplier_status("NCC001", payload, self.supplier_context("Kế toán"))
        self.assertEqual(raised.exception.status_code, 403)
        self.assertIsNone(service.status)

    def test_supplier_status_change_preserves_history_via_service(self):
        service = FakeSupplierService()
        payload = suppliers.SupplierStatusWrite(inactive=True)
        with patch.object(suppliers, "_service", return_value=service):
            result = suppliers.update_supplier_status("NCC001", payload, self.supplier_context())
        self.assertEqual(result, {"updated": True, "mancc": "NCC001", "is_deleted": True})
        self.assertEqual(service.status, ("NCC001", True))

    def test_page_permission_is_required(self):
        with self.assertRaises(HTTPException) as raised:
            require_page(context(permissions=["home"]), "products")
        self.assertEqual(raised.exception.status_code, 403)

    def test_product_payload_preserves_decimal_and_book_fields(self):
        payload = ProductWrite(
            tensp=" Sách kiểm thử ", dvt="Quyển", giaban="12500.50", vat="8",
            product_type="book", manxb="NXB001", authors=["TG001"],
            genres=["TL001"], namxb=2025,
        )
        self.assertEqual(payload.giaban, Decimal("12500.50"))
        self.assertEqual(payload.authors, ["TG001"])
        self.assertEqual(payload.namxb, 2025)

    def test_product_list_calls_shared_service(self):
        service = FakeProductService()
        with patch.object(products, "_service", return_value=service):
            result = products.list_products("Sách", context())
        self.assertEqual(result["items"][0]["masp"], "SP001")
        self.assertEqual(result["keyword"], "Sách")

    def test_create_product_delegates_business_validation_to_service(self):
        service = FakeProductService()
        payload = ProductWrite(
            tensp="Sách thử", dvt="Quyển", giaban="100", vat="8",
            product_type="book", manxb="NXB001",
        )
        with patch.object(products, "_service", return_value=service):
            result = products.create_product(payload, context())
        self.assertEqual(result, {"created": True, "product_code": "SP002"})
        self.assertIsNone(service.saved[1])

    def test_warehouse_cannot_change_sale_price_permission(self):
        service = FakeProductService({
            "can_add": True, "can_edit": True,
            "can_delete": False, "can_edit_sale_price": False,
        })
        with patch.object(products, "_service", return_value=service):
            result = products.product_permissions(context(role="Nhân viên kho"))
        self.assertFalse(result["can_edit_sale_price"])

    def test_product_soft_delete_returns_conflict_when_stock_remains(self):
        service = FakeProductService()
        service.soft_delete_product = lambda _code: (_ for _ in ()).throw(ProductHasStockError("SP001", 4))
        with patch.object(products, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                products.delete_product("SP001", context())
        self.assertEqual(raised.exception.status_code, 409)

    def test_lookup_rows_are_serialized_without_losing_deleted_flags(self):
        service = FakeProductService()
        with patch.object(products, "_service", return_value=service):
            result = products.product_lookups(context=context())
        self.assertEqual(result["authors"][0], {"code": "TG001", "name": "TG", "is_deleted": 0})

    def test_catalog_configuration_maps_all_four_types(self):
        expected = {
            "authors": ("MATG", "TENTG"),
            "genres": ("MATL", "TENTL"),
            "publishers": ("MANXB", "TENNXB", "DIACHI"),
            "brands": ("MATH", "TENTH", "XUATXU"),
        }
        for catalog_type, columns in expected.items():
            with self.subTest(catalog_type=catalog_type):
                item = dict(zip(columns, [f"{catalog_type}-code", "Tên", "Thông tin"][:len(columns)]))
                result = catalogs._record(catalog_type, item)
                self.assertEqual(result["code"], item[columns[0]])
                self.assertEqual(result["name"], item[columns[1]])
                self.assertEqual(result["extra"], item.get(columns[2]) if len(columns) > 2 else None)

    def test_catalog_create_uses_database_generated_code_and_optional_extra(self):
        service = FakeCatalogService()
        with patch.object(catalogs, "_service", return_value=service):
            result = catalogs.create_catalog_record("publishers", catalogs.CatalogWrite(name="NXB thử", extra="Huế"), context())
        self.assertEqual(result, {"created": True, "code": "TG002"})
        self.assertEqual(service.created, [None, "NXB thử", "Huế"])

    def test_catalog_update_preserves_code_and_extra(self):
        service = FakeCatalogService()
        with patch.object(catalogs, "_service", return_value=service):
            result = catalogs.update_catalog_record("brands", "TH001", catalogs.CatalogWrite(name="Brand", extra="VN"), context())
        self.assertTrue(result["updated"])
        self.assertEqual(service.updated, ("TH001", ["Brand", "VN"]))

    def test_catalog_delete_requires_sql_delete_permission(self):
        service = FakeCatalogService()
        with patch.object(catalogs, "_service", return_value=service):
            result = catalogs.delete_catalog_record("authors", "TG001", context())
        self.assertTrue(result["deleted"])
        self.assertEqual(service.deleted, "TG001")


if __name__ == "__main__":
    unittest.main()
