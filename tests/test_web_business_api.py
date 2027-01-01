"""Contract tests for the product and catalog HTTP endpoints."""
import unittest
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from backend.routes import catalogs, imports, invoices, products, suppliers
from backend.routes.common import require_page
from backend.routes.products import ProductWrite
from backend.routes.imports import ImportCreate, ImportDetailsWrite
from backend.routes.invoices import InvoiceCreate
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


class FakeInvoiceService:
    def __init__(self):
        self.created = None
        self.cancelled = None

    def get_employee_and_active_shift(self, username, is_admin=False):
        return {
            "employee": {"manv": None if is_admin else username, "tennv": "Admin" if is_admin else "Nhân viên A", "vaitro": "Quản lý"},
            "active_shift": None if is_admin else {"maca": 10, "soca": 1},
        }

    def list_active_promotions(self):
        return [("KM01", "Khuyến mãi 10%", Decimal("10"), 200)]

    def sale_terms(self, codes):
        requested = set(codes)
        return {item["masp"]: item for item in self.list_available_products() if item["masp"] in requested}

    def list_available_products(self):
        return [
            {"masp": "SP001", "tensp": "Sách A", "dvt": "Cuốn", "price": Decimal("100"), "stock": 4, "vat": Decimal("8"), "barcode": "123", "isbn": "978000"},
            {"masp": "SP002", "tensp": "Sách B", "dvt": "Cuốn", "price": Decimal("50"), "stock": 3, "vat": Decimal("0"), "barcode": None, "isbn": None},
        ]

    def open_payments(self):
        return []

    def list_invoices(self, start_date, end_date, keyword=""):
        return [("HD001", start_date, "NV001", "Nhân viên A", 10, 1, Decimal("300"), Decimal("225"), 1, "TIEN_MAT", None)]

    def get_invoice_detail(self, code):
        return {
            "header": {"mahd": code, "status": 1, "cash": Decimal("300"), "discount_rate": Decimal("10"), "makm": "KM01", "tenkm": "Khuyến mãi"},
            "items": [{"masp": "SP001", "tensp": "Sách A", "dvt": "Cuốn", "price": Decimal("100"), "quantity": 2, "vat": Decimal("8")}],
        }

    def create_invoice(self, payload, is_admin=False):
        self.created = (payload, is_admin)
        return "HD002"

    def cancel_invoice(self, code, username, role, is_admin=False):
        self.cancelled = (code, username, role, is_admin)
        return True


class FakeImportService:
    def __init__(self):
        self.created = None
        self.updated_header = None
        self.updated_details = None
        self.cancelled = None

    def get_employee(self, username, is_admin=False):
        return {"manv": None if is_admin else username, "tennv": "Admin" if is_admin else "Nhân viên A", "vaitro": "Quản lý"}

    def list_suppliers_for_import(self):
        return [("NCC001", "Nhà cung cấp A")]

    def list_products_for_import(self):
        return [{"masp": "SP001", "tensp": "Sách A", "dvt": "Cuốn", "price": Decimal("100"), "stock": 2, "vat": Decimal("8")}]

    def list_imports(self, start_date, end_date, keyword=""):
        return [("PN001", start_date, "NV001", "Nhân viên A", "NCC001", "NCC A", "Nhập mua", "HD01", Decimal("200"), 1)]

    def get_import_detail(self, code, username=None, is_admin=False):
        return {"header": {"mapn": code, "status": 1, "has_later_stock_movement": False}, "items": [{"masp": "SP001", "quantity": 2, "price": Decimal("100"), "vat": Decimal("8"), "has_later_movement": False}]}

    def create_import(self, payload):
        self.created = payload
        return "PN002"

    def update_import_header(self, *args):
        self.updated_header = args
        return True

    def update_import_details(self, *args):
        self.updated_details = args
        return True

    def cancel_import(self, *args):
        self.cancelled = args
        return True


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

    def import_context(self, role="Quản lý", permissions=None, username="tester"):
        return SimpleNamespace(db=object(), principal={
            "user": {"username": username, "employee_code": "NV001", "role": role},
            "permissions": permissions or ["home", "imports"],
        })

    def test_import_list_requires_import_page_permission(self):
        with self.assertRaises(HTTPException) as raised:
            imports.list_imports(date(2026, 12, 1), date(2026, 12, 1), "", self.import_context("Thu ngân", ["home"]))
        self.assertEqual(raised.exception.status_code, 403)

    def test_import_list_maps_rows(self):
        service = FakeImportService()
        with patch.object(imports, "_service", return_value=service):
            result = imports.list_imports(date(2026, 12, 1), date(2026, 12, 1), "PN", self.import_context())
        self.assertEqual(result["items"][0]["mapn"], "PN001")
        self.assertEqual(result["items"][0]["status"], 1)

    def test_import_create_uses_logged_in_employee(self):
        service = FakeImportService()
        payload = ImportCreate(supplier_code="NCC001", import_type="Nhập mua", items=[{"product_code": "SP001", "quantity": 2, "price": "100", "vat": "8"}])
        with patch.object(imports, "_service", return_value=service):
            result = imports.create_import(payload, self.import_context("Nhân viên kho"))
        self.assertEqual(result, {"created": True, "mapn": "PN002"})
        self.assertEqual(service.created["employee_code"], "NV001")

    def test_import_create_rejects_cashier(self):
        payload = ImportCreate(supplier_code="NCC001", import_type="Nhập mua", items=[{"product_code": "SP001", "quantity": 1, "price": "10"}])
        with patch.object(imports, "_service", return_value=FakeImportService()):
            with self.assertRaises(HTTPException) as raised:
                imports.create_import(payload, self.import_context("Thu ngân"))
        self.assertEqual(raised.exception.status_code, 403)

    def test_import_detail_disables_edit_details_and_cancel_after_later_stock_movement(self):
        service = FakeImportService()
        service.get_import_detail = lambda code, username=None, is_admin=False: {
            "header": {"mapn": code, "status": 1, "has_later_stock_movement": True},
            "items": [{"masp": "SP001", "has_later_movement": True}],
        }
        with patch.object(imports, "_service", return_value=service):
            result = imports.get_import_detail("PN001", self.import_context())
        self.assertTrue(result["permissions"]["can_edit_header"])
        self.assertFalse(result["permissions"]["can_edit_details"])
        self.assertFalse(result["permissions"]["can_cancel"])

    def test_import_header_and_details_updates_delegate_to_service(self):
        service = FakeImportService()
        header = imports.ImportHeaderWrite(supplier_code="NCC001", supplier_invoice="HD02")
        details = ImportDetailsWrite(items=[{"product_code": "SP001", "quantity": 3, "price": "100", "vat": "8"}])
        with patch.object(imports, "_service", return_value=service):
            self.assertTrue(imports.update_import_header("PN001", header, self.import_context())["updated"])
            self.assertTrue(imports.update_import_details("PN001", details, self.import_context())["updated"])
        self.assertEqual(service.updated_header[0], "PN001")
        self.assertEqual(service.updated_details[0], "PN001")

    def test_import_cancel_is_manager_only(self):
        with patch.object(imports, "_service", return_value=FakeImportService()):
            with self.assertRaises(HTTPException) as raised:
                imports.cancel_import("PN001", self.import_context("Nhân viên kho"))
        self.assertEqual(raised.exception.status_code, 403)

    def invoice_context(self, role="Thu ngân", permissions=None, username="tester"):
        return SimpleNamespace(db=object(), principal={
            "user": {"username": username, "role": role},
            "permissions": permissions or ["home", "invoices"],
        })

    def test_invoice_list_maps_rows_and_permissions(self):
        service = FakeInvoiceService()
        with patch.object(invoices, "_service", return_value=service):
            result = invoices.list_invoices(date(2026, 12, 1), date(2026, 12, 1), "", self.invoice_context())
        self.assertEqual(result["items"][0]["mahd"], "HD001")
        self.assertTrue(result["permissions"]["can_create"])
        self.assertFalse(result["permissions"]["can_cancel"])

    def test_invoice_list_requires_page_permission(self):
        with self.assertRaises(HTTPException) as raised:
            invoices.list_invoices(date(2026, 12, 1), date(2026, 12, 1), "", self.invoice_context("Nhân viên kho", ["home"]))
        self.assertEqual(raised.exception.status_code, 403)

    def test_invoice_lookups_returns_shift_products_and_promotions(self):
        service = FakeInvoiceService()
        with patch.object(invoices, "_service", return_value=service):
            result = invoices.invoice_lookups(self.invoice_context())
        self.assertEqual(result["employee"]["manv"], "tester")
        self.assertEqual(result["active_shift"]["maca"], 10)
        self.assertEqual(result["products"][0]["masp"], "SP001")
        self.assertEqual(result["promotions"][0]["discount_rate"], Decimal("10"))
        self.assertEqual(result["promotions"][0]["minimum_subtotal"], 200)

    def test_paper_code_is_not_listed_and_works_without_membership(self):
        service = FakeInvoiceService()
        service.list_active_promotions = lambda: [("PHIEU-ABC", "Phiếu giấy", Decimal("10"), 200)]
        with patch.object(invoices, "_service", return_value=service):
            ctx = self.invoice_context()
            self.assertEqual(invoices.invoice_lookups(ctx)["promotions"], [])
            result = invoices.paper_voucher(invoices.PaperVoucher(code="PHIEU-ABC"), invoices.Response(), ctx)
            self.assertEqual(result["discount_rate"], Decimal("10"))
            with self.assertRaises(HTTPException) as missing:
                invoices.paper_voucher(invoices.PaperVoucher(code="PHIEU-OTHER"), invoices.Response(), ctx)
            self.assertEqual(missing.exception.status_code, 404)
            invoices.create_invoice(InvoiceCreate(cash="250", promotion_code="PHIEU-ABC",
                                    items=[{"product_code":"SP001","quantity":2}]), ctx)
            self.assertIsNone(service.created[0]["customer_code"])

    def test_invoice_rejects_below_minimum_even_if_customer_pays_more(self):
        service = FakeInvoiceService()
        payload = InvoiceCreate(cash="250", promotion_code="KM01", items=[{"product_code": "SP001", "quantity": 1}])
        with patch.object(invoices, "_service", return_value=service), self.assertRaises(HTTPException) as raised:
            invoices.create_invoice(payload, self.invoice_context())
        self.assertEqual(raised.exception.status_code, 409)
        self.assertIn("200 đ", raised.exception.detail)
        self.assertIsNone(service.created)

    def test_invoice_create_uses_server_prices_vat_shift_and_promotion(self):
        service = FakeInvoiceService()
        payload = InvoiceCreate(cash="250", promotion_code="KM01", items=[{"product_code": "SP001", "quantity": 2}])
        with patch.object(invoices, "_service", return_value=service):
            result = invoices.create_invoice(payload, self.invoice_context())
        self.assertEqual(result, {"created": True, "mahd": "HD002"})
        created, is_admin = service.created
        self.assertEqual(created["cart"]["SP001"]["price"], Decimal("100"))
        self.assertEqual(created["cart"]["SP001"]["vat"], Decimal("8"))
        self.assertEqual(created["active_shift"]["maca"], 10)
        self.assertEqual(created["discount_rate"], Decimal("10"))
        self.assertFalse(is_admin)

    def test_invoice_rejects_changed_price_vat_or_discount_before_writing(self):
        service = FakeInvoiceService()
        with patch.object(invoices, "_service", return_value=service):
            for price, vat, rate in (("95", "8", "10"), ("100", "5", "10"), ("100", "8", "15")):
                payload = InvoiceCreate(
                    cash="250", promotion_code="KM01", expected_discount_rate=rate,
                    items=[{"product_code": "SP001", "quantity": 2, "expected_price": price, "expected_vat": vat}],
                )
                with self.subTest(price=price, vat=vat, rate=rate), self.assertRaises(HTTPException) as raised:
                    invoices.create_invoice(payload, self.invoice_context())
                self.assertEqual(raised.exception.status_code, 409)
                self.assertIsNone(service.created)

    def test_import_and_invoice_quantities_require_json_integers(self):
        for invalid in (True, 1.5, "1"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                invoices.InvoiceItemWrite(product_code="SP001", quantity=invalid)
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                imports.ImportItemWrite(product_code="SP001", quantity=invalid, price="100")

    def test_invoice_create_rejects_employee_without_active_shift(self):
        service = FakeInvoiceService()
        service.get_employee_and_active_shift = lambda username, is_admin=False: (_ for _ in ()).throw(PermissionError("Chưa có ca"))
        payload = InvoiceCreate(cash="250", items=[{"product_code": "SP001", "quantity": 1}])
        with patch.object(invoices, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                invoices.create_invoice(payload, self.invoice_context())
        self.assertEqual(raised.exception.status_code, 403)
        self.assertIsNone(service.created)

    def test_invoice_create_rejects_invalid_promotion_and_duplicate_products(self):
        service = FakeInvoiceService()
        bad_promotion = InvoiceCreate(cash="250", promotion_code="KM404", items=[{"product_code": "SP001", "quantity": 1}])
        with patch.object(invoices, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                invoices.create_invoice(bad_promotion, self.invoice_context())
        self.assertEqual(raised.exception.status_code, 409)
        duplicated = InvoiceCreate(cash="500", items=[{"product_code": "SP001", "quantity": 1}, {"product_code": "SP001", "quantity": 1}])
        with patch.object(invoices, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                invoices.create_invoice(duplicated, self.invoice_context())
        self.assertEqual(raised.exception.status_code, 422)

    def test_invoice_create_rejects_product_unavailable(self):
        service = FakeInvoiceService()
        payload = InvoiceCreate(cash="500", items=[{"product_code": "SP999", "quantity": 1}])
        with patch.object(invoices, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                invoices.create_invoice(payload, self.invoice_context())
        self.assertEqual(raised.exception.status_code, 409)

    def test_invoice_cancel_is_manager_or_admin_only(self):
        service = FakeInvoiceService()
        with patch.object(invoices, "_service", return_value=service):
            with self.assertRaises(HTTPException) as raised:
                invoices.cancel_invoice("HD001", self.invoice_context("Thu ngân"))
        self.assertEqual(raised.exception.status_code, 403)
        with patch.object(invoices, "_service", return_value=service):
            result = invoices.cancel_invoice("HD001", self.invoice_context("Quản lý"))
        self.assertEqual(result, {"cancelled": True, "mahd": "HD001"})
        self.assertEqual(service.cancelled[:3], ("HD001", "tester", "Quản lý"))

    def test_invoice_detail_exposes_cancel_only_for_manager(self):
        service = FakeInvoiceService()
        with patch.object(invoices, "_service", return_value=service):
            manager = invoices.get_invoice_detail("HD001", self.invoice_context("Quản lý"))
            cashier = invoices.get_invoice_detail("HD001", self.invoice_context("Thu ngân"))
        self.assertTrue(manager["permissions"]["can_cancel"])
        self.assertFalse(cashier["permissions"]["can_cancel"])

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

    def test_packing_accepts_unknown_fields_as_null_and_rejects_invalid_measurements(self):
        product = dict(tensp="Sách", dvt="Cuốn", giaban=12000, product_type="book")
        self.assertNotIn("packing", products._product_payload(ProductWrite(**product)))
        packing = dict(weight_g=172, length_mm=None, width_mm=None, height_mm=12)
        payload = ProductWrite(**product, packing=packing)
        self.assertEqual(products._product_payload(payload)["packing"], packing)
        for change in ({"weight_g": 0}, {"length_mm": 2001}, {"height_mm": 0.5},
                       {"weight_g": True}, {"width_mm": -1}, {"weight": 200}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                ProductWrite(**product, packing=packing | change)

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
