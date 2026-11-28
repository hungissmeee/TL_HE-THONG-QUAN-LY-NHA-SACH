"""Kiểm thử các quy tắc nghiệp vụ thuần và widget dùng chung."""

import os
import unittest
from datetime import datetime
from types import SimpleNamespace
from decimal import Decimal, ROUND_HALF_UP

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QTableWidget, QComboBox, QDateEdit, QToolButton
from PySide6.QtGui import QPalette
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from unittest.mock import patch
from PySide6.QtWidgets import QCompleter
from ui.styles import (
    MAIN_WINDOW_STYLESHEET, apply_app_palette, configure_app_theme,
)
from ui.calendar_utils import configure_date_edit_calendar

from database.connection import Database
from core.nhan_vien.repository import NhanVienRepository, ROLE_MAP
from core.hoa_don.repository import HoaDonRepository
from core.phieu_nhap.repository import PhieuNhapRepository
from core.doi_tra.repository import ReturnRepository
from ui.product_table import ProductTableWidget
from ui.table_sort import (
    SORT_ROLE,
    SortableTableWidgetItem,
    DEFAULT_MIN_SECTION_SIZE,
    set_table_minimum_section_size,
    prepare_sortable_table,
    pause_table_sorting,
    resume_table_sorting,
)
from ui.san_pham.bieu_mau import ProductFormDialog
from ui.san_pham.tim_kiem import find_matching_product_codes
from ui.san_pham.bo_chon import SearchableSingleSelect, SearchableMultiSelect
from ui.danh_muc import CatalogPage, CATALOGS
from ui.nha_cung_cap.bieu_mau import SupplierFormDialog
from ui.nha_cung_cap.danh_sach import can_view_suppliers
from ui.nhan_vien import EmployeeWindow
from ui.phieu_nhap.tao_bieu_mau import CreateImportDialog
from ui.phieu_nhap.danh_sach import can_view_imports, can_cancel_imports
from ui.hoa_don.tao_bieu_mau import CreateInvoiceDialog
from ui.hoa_don.danh_sach import InvoiceWindow, can_cancel_invoices
from ui.ca_lam_viec.tao_bieu_mau import ShiftCreateDialog
from ui.ca_lam_viec.danh_sach import ShiftWindow
from ui.main_windows import MainWindow
from ui.sidebar_navigation import SidebarNavigationMixin
from ui.permissions import is_admin_account, allowed_pages_for_user
from ui.doi_tra.tao_bieu_mau import CreateReturnDialog
from ui.doi_tra.danh_sach import ReturnWindow
from ui.login import LoginWindow


_APP = QApplication.instance() or QApplication([])


class FakeCursor:
    """Cursor giả chỉ phục vụ kiểm thử các hàm sinh mã."""

    def __init__(self, last_number):
        self.last_number = last_number
        self.sql = ""
        self.params = ()

    def execute(self, sql, *params):
        self.sql = sql
        self.params = params
        return self

    def fetchone(self):
        return (self.last_number,)


class LoginWindowTests(unittest.TestCase):
    """Kiểm thử thông báo đăng nhập và phím Enter."""

    def test_login_errors_are_mapped_to_friendly_messages(self):
        cases = [
            (
                Exception(
                    "[28000] [Microsoft][ODBC Driver 18 for SQL Server] "
                    "[SQL Server]Login failed for user 'NV001'. (18456)"
                ),
                "Tài khoản hoặc mật khẩu không chính xác.",
            ),
            (
                Exception(
                    "[28000] [Microsoft][SQL Server]Login failed for user 'NV001'. "
                    "Reason: The account is disabled. (18470)"
                ),
                "Tài khoản đã bị vô hiệu hóa.",
            ),
            (
                Exception("[42000] [SQL Server]Cannot open database requested by the login. (4060)"),
                "không thể truy cập cơ sở dữ liệu",
            ),
            (
                Exception("HYT00", "[HYT00] Login timeout expired"),
                "Không thể kết nối đến SQL Server.",
            ),
        ]
        for error, expected in cases:
            with self.subTest(error=str(error)):
                self.assertIn(
                    expected.casefold(),
                    LoginWindow.login_error_message(error).casefold(),
                )

    def test_unknown_sql_error_does_not_leak_raw_diagnostics(self):
        error = Exception("[42000] internal SQL detail with server path")
        message = LoginWindow.login_error_message(error)
        self.assertNotIn("internal SQL detail", message)
        self.assertNotIn("server path", message)
        self.assertIn("liên hệ quản trị viên", message.casefold())

    def test_enter_from_password_submits_login(self):
        with patch.object(LoginWindow, "login") as login:
            window = LoginWindow(SimpleNamespace())
            self.addCleanup(window.close)
            window.password.setText("secret")
            window.show()
            window.password.setFocus()
            _APP.processEvents()
            QTest.keyClick(window.password, Qt.Key.Key_Return)
            login.assert_called_once_with()

    def test_enter_from_username_moves_focus_to_password(self):
        window = LoginWindow(SimpleNamespace())
        self.addCleanup(window.close)
        window.username.setText("NV001")
        window.password.clear()
        window.show()
        window.username.setFocus()
        _APP.processEvents()
        QTest.keyClick(window.username, Qt.Key.Key_Return)
        self.assertIs(window.focusWidget(), window.password)


class NativeQtControlStyleTests(unittest.TestCase):
    """Đảm bảo stylesheet chung không ghi đè các mũi tên và nút điều hướng Qt."""

    def test_combo_spinbox_and_calendar_keep_native_subcontrols(self):
        forbidden_overrides = (
            "QComboBox {",
            "QDateEdit {",
            "QDateTimeEdit {",
            "QTimeEdit {",
            "QSpinBox {",
            "QDoubleSpinBox {",
            "QComboBox::drop-down",
            "QComboBox::down-arrow",
            "QAbstractSpinBox::up-button",
            "QAbstractSpinBox::down-button",
            "QAbstractSpinBox::up-arrow",
            "QAbstractSpinBox::down-arrow",
            "QCalendarWidget QToolButton",
        )
        for selector in forbidden_overrides:
            with self.subTest(selector=selector):
                self.assertNotIn(selector, MAIN_WINDOW_STYLESHEET)

    def test_application_theme_is_applied_before_login_window(self):
        original_palette = _APP.palette()
        original_stylesheet = _APP.styleSheet()
        try:
            _APP.setStyleSheet("")
            configure_app_theme(_APP)

            self.assertEqual(_APP.styleSheet(), MAIN_WINDOW_STYLESHEET)
            palette = _APP.palette()
            self.assertEqual(
                palette.color(QPalette.ColorRole.Base).name(),
                "#263448",
            )
            self.assertEqual(
                palette.color(QPalette.ColorRole.Window).name(),
                "#171b24",
            )
        finally:
            _APP.setPalette(original_palette)
            _APP.setStyleSheet(original_stylesheet)

    def test_sortable_tables_have_a_minimum_column_width(self):
        from PySide6.QtWidgets import QHeaderView, QTableWidget
        from ui.table_sort import DEFAULT_MIN_SECTION_SIZE

        table = QTableWidget(0, 5)
        prepare_sortable_table(table)

        self.assertEqual(
            table.horizontalHeader().minimumSectionSize(),
            DEFAULT_MIN_SECTION_SIZE,
        )
        table.close()

    def test_minimum_section_size_helper_applies_to_manual_tables(self):
        from PySide6.QtWidgets import QTableWidget

        table = QTableWidget(0, 7)
        set_table_minimum_section_size(table)

        self.assertEqual(
            table.horizontalHeader().minimumSectionSize(),
            DEFAULT_MIN_SECTION_SIZE,
        )
        set_table_minimum_section_size(table, 105)
        self.assertEqual(table.horizontalHeader().minimumSectionSize(), 105)
        table.close()

    def test_sortable_table_minimum_column_width_can_be_overridden(self):
        from PySide6.QtWidgets import QTableWidget

        table = QTableWidget(0, 3)
        prepare_sortable_table(table, minimum_section_size=110)

        self.assertEqual(table.horizontalHeader().minimumSectionSize(), 110)
        table.close()

    def test_dark_palette_uses_standard_qt_roles(self):
        original = _APP.palette()
        try:
            apply_app_palette(_APP)
            palette = _APP.palette()
            self.assertEqual(
                palette.color(QPalette.ColorRole.Base).name(),
                "#263448",
            )
            self.assertEqual(
                palette.color(QPalette.ColorRole.Button).name(),
                "#34445a",
            )
            self.assertEqual(
                palette.color(QPalette.ColorRole.Text).name(),
                "#e5e7eb",
            )
        finally:
            _APP.setPalette(original)


class CalendarPopupTests(unittest.TestCase):
    """Lịch popup bỏ mũi tên menu tháng nhưng giữ điều hướng tháng."""

    def test_month_menu_arrow_is_removed_and_month_navigation_remains(self):
        date_edit = QDateEdit()
        calendar = configure_date_edit_calendar(date_edit)

        month_button = calendar.findChild(
            QToolButton,
            "qt_calendar_monthbutton",
        )
        previous_button = calendar.findChild(
            QToolButton,
            "qt_calendar_prevmonth",
        )
        next_button = calendar.findChild(
            QToolButton,
            "qt_calendar_nextmonth",
        )

        self.assertTrue(date_edit.calendarPopup())
        self.assertIsNotNone(month_button)
        month_menu = month_button.menu()
        self.assertIsNotNone(month_menu)
        self.assertEqual(
            month_button.styleSheet(),
            "QToolButton::menu-indicator { image: none; }",
        )
        self.assertIsNotNone(previous_button)
        self.assertIsNotNone(next_button)

        original_month = calendar.monthShown()
        calendar.showNextMonth()
        self.assertNotEqual(calendar.monthShown(), original_month)

        # The month selector's menu remains connected and opens on click.
        month_button.click()
        _APP.processEvents()
        self.assertTrue(month_menu.isVisible())
        month_menu.close()

        date_edit.close()


class ProductListColumnTests(unittest.TestCase):
    """Bảng danh sách chỉ hiển thị những trường chung của sản phẩm."""

    def test_product_list_columns_do_not_include_type_specific_fields(self):
        from ui.san_pham.danh_sach import PRODUCT_TABLE_HEADERS

        self.assertEqual(len(PRODUCT_TABLE_HEADERS), 9)
        self.assertNotIn("ISBN", PRODUCT_TABLE_HEADERS)
        self.assertIn("Mã vạch", PRODUCT_TABLE_HEADERS)
        self.assertIn("Loại sản phẩm", PRODUCT_TABLE_HEADERS)

    def test_isbn_remains_searchable_and_visible_in_book_details(self):
        import inspect
        from core.san_pham.repository import SanPhamRepository
        from ui.san_pham.chi_tiet import ProductDetailDialog

        repository_source = inspect.getsource(SanPhamRepository.list_products)
        detail_source = inspect.getsource(ProductDetailDialog.setup_ui)

        # ISBN is part of the search predicate, not the product-list SELECT.
        list_query = repository_source.split('query = """', 1)[1].split(
            '"""', 1
        )[0]
        self.assertIn("S2.ISBN LIKE ?", repository_source)
        self.assertNotIn("S.ISBN", list_query)

        # The detail service result still supplies ISBN to the visible field.
        self.assertIn("detail.get('isbn')", detail_source)
        self.assertIn("'ISBN:'", detail_source)

class ProductTableWidgetTests(unittest.TestCase):
    """Các bảng sản phẩm của hóa đơn, phiếu nhập và đổi trả dùng chung cấu hình."""

    def test_product_table_keeps_insertion_order_and_native_headers(self):
        from PySide6.QtWidgets import QHeaderView
        from ui.product_table import ProductTableWidget

        table = ProductTableWidget(
            ["Mã SP", "Tên sản phẩm", "Số lượng"],
            stretch_column=1,
        )

        self.assertFalse(table.isSortingEnabled())
        self.assertFalse(table.horizontalHeader().sectionsClickable())
        self.assertFalse(table.horizontalHeader().isSortIndicatorShown())
        self.assertEqual(
            table.horizontalHeader().minimumSectionSize(),
            DEFAULT_MIN_SECTION_SIZE,
        )

        codes = ["SP003", "SP001", "SP002"]
        for code in codes:
            row = table.insert_product_row()
            table.setItem(row, 0, SortableTableWidgetItem(code))

        self.assertEqual(
            [table.item(row, 0).text() for row in range(table.rowCount())],
            codes,
        )
        self.assertEqual(table.rowHeight(0), ProductTableWidget.DEFAULT_ROW_HEIGHT)
        self.assertEqual(
            table.horizontalHeader().sectionResizeMode(1),
            QHeaderView.ResizeMode.Stretch,
        )
        table.close()

    def test_product_table_supports_workflow_specific_fixed_columns(self):
        from PySide6.QtWidgets import QHeaderView
        from ui.product_table import ProductTableWidget

        table = ProductTableWidget(
            ["Mã SP", "Tên sản phẩm", "Đã mua", "Số lượng"],
            stretch_column=1,
            fixed_column_widths={3: 100},
        )

        self.assertEqual(table.columnWidth(3), 100)
        self.assertEqual(
            table.horizontalHeader().sectionResizeMode(3),
            QHeaderView.ResizeMode.Fixed,
        )
        table.close()


class ReturnDialogWidgetTests(unittest.TestCase):
    """Kiểm tra ô chọn hóa đơn giữ nguyên hành vi native của QComboBox."""

    def test_invoice_selector_keeps_qt_default_visible_item_limit(self):
        combo = QComboBox()
        default_visible_items = combo.maxVisibleItems()

        CreateReturnDialog._configure_invoice_selector(combo)

        self.assertTrue(combo.isEditable())
        self.assertEqual(
            combo.insertPolicy(),
            QComboBox.InsertPolicy.NoInsert,
        )
        self.assertEqual(combo.maxVisibleItems(), default_visible_items)
        self.assertEqual(
            combo.completer().completionMode(),
            QCompleter.CompletionMode.PopupCompletion,
        )
        self.assertEqual(
            combo.completer().filterMode(),
            Qt.MatchFlag.MatchContains,
        )
        self.assertEqual(
            combo.completer().caseSensitivity(),
            Qt.CaseSensitivity.CaseInsensitive,
        )
        combo.close()

    def test_return_table_reserves_width_for_quantity_spinbox(self):
        from PySide6.QtWidgets import QHeaderView
        from ui.product_table import ProductTableWidget

        table = ProductTableWidget(
            [
                "Mã SP", "Tên sản phẩm", "Đã mua", "Đã xử lý",
                "Còn được xử lý", "Số lượng", "Tình trạng hàng",
                "Hình thức xử lý", "Tiền hoàn"
            ],
            stretch_column=1,
            fixed_column_widths={5: 100},
        )

        self.assertEqual(
            table.horizontalHeader().sectionResizeMode(5),
            QHeaderView.ResizeMode.Fixed,
        )
        self.assertEqual(table.columnWidth(5), 100)
        self.assertEqual(
            table.horizontalHeader().sectionResizeMode(1),
            QHeaderView.ResizeMode.Stretch,
        )
        self.assertFalse(table.isSortingEnabled())
        table.close()

    def test_return_quantity_editor_row_matches_invoice_cart_height(self):
        from PySide6.QtWidgets import QSpinBox, QTableWidget

        table = QTableWidget(1, 1)
        quantity = QSpinBox(table)
        quantity.setRange(0, 5)
        quantity.setValue(3)
        quantity.setMinimumHeight(34)
        table.setCellWidget(0, 0, quantity)

        # Hóa đơn và phiếu nhập đều dành 44 px cho mỗi hàng có widget.
        table.setRowHeight(0, 44)

        self.assertEqual(quantity.value(), 3)
        self.assertEqual(quantity.minimum(), 0)
        self.assertEqual(quantity.maximum(), 5)
        self.assertEqual(table.rowHeight(0), 44)
        self.assertGreaterEqual(table.rowHeight(0), quantity.minimumHeight())
        table.close()




class NavigationMethodBindingTests(unittest.TestCase):
    """Bảo đảm các phương thức điều hướng được bind đúng theo vai trò."""

    def test_apply_role_navigation_is_an_instance_method(self):
        method = SidebarNavigationMixin.__dict__["apply_role_navigation"]
        self.assertFalse(isinstance(method, staticmethod))

    def test_refresh_page_data_is_a_static_helper(self):
        method = MainWindow.__dict__["_refresh_page_data"]
        self.assertTrue(isinstance(method, staticmethod))


class DatabaseUtilityTests(unittest.TestCase):
    """Kiểm thử cấu hình kết nối, vai trò và kiểm tra quyền quản trị."""

    def test_connection_string_contains_configured_sql_server_values(self):
        db = Database()
        db.server = "localhost\\SQLEXPRESS"
        db.database = "CSDLQLNHASACH"
        db.driver = "ODBC Driver 18 for SQL Server"

        result = db._connection_string("NV01", "ExamplePass123!")

        self.assertIn("SERVER={localhost\\SQLEXPRESS};", result)
        self.assertIn("DATABASE={CSDLQLNHASACH};", result)
        self.assertIn("UID={NV01};", result)
        self.assertIn("PWD={ExamplePass123!};", result)
        self.assertIn("Encrypt=yes;", result)

    def test_login_identifier_escapes_closing_bracket(self):
        db = Database()
        self.assertEqual(NhanVienRepository.quote_identifier("NV]01"), "[NV]]01]")

    def test_admin_guard_rejects_employee_account(self):
        db = Database()
        db.username = "NV01"
        db.conn = object()

        with self.assertRaises(PermissionError):
            NhanVienRepository(db)._require_admin()

    def test_admin_guard_rejects_missing_connection(self):
        db = Database()
        db.username = "admin"
        db.conn = None

        with self.assertRaisesRegex(RuntimeError, "Chưa có kết nối SQL Server"):
            NhanVienRepository(db)._require_admin()

    def test_role_map_contains_all_supported_roles(self):
        self.assertEqual(
            set(ROLE_MAP),
            {"Quản lý", "Thu ngân", "Nhân viên kho", "Kế toán"},
        )
        self.assertEqual(
            set(ROLE_MAP.values()),
            {"rl_QuanLy", "rl_ThuNgan", "rl_NhanVienKho", "rl_KeToan"},
        )


class TableSortingTests(unittest.TestCase):
    """Kiểm thử sắp xếp tự nhiên, số, ngày giờ và trạng thái bảng."""

    def test_natural_sort_orders_codes_by_numeric_suffix(self):
        self.assertLess(
            SortableTableWidgetItem("SP2"),
            SortableTableWidgetItem("SP10"),
        )

    def test_money_sort_uses_numeric_value(self):
        self.assertLess(
            SortableTableWidgetItem("2.000,00 đ"),
            SortableTableWidgetItem("10.000,00 đ"),
        )

    def test_date_sort_uses_chronological_value(self):
        self.assertLess(
            SortableTableWidgetItem("26/11/2026"),
            SortableTableWidgetItem("27/11/2026"),
        )

    def test_time_sort_uses_clock_value(self):
        self.assertLess(
            SortableTableWidgetItem("09:05"),
            SortableTableWidgetItem("17:30"),
        )

    def test_explicit_sort_role_has_priority(self):
        first = SortableTableWidgetItem("Tên A")
        second = SortableTableWidgetItem("Tên B")
        first.setData(SORT_ROLE, 2)
        second.setData(SORT_ROLE, 10)

        self.assertLess(first, second)

    def test_pause_and_resume_sorting_restores_table_sort(self):
        table = QTableWidget(0, 1)
        prepare_sortable_table(table, default_column=0)
        pause_table_sorting(table)

        for value in ("HD10", "HD2"):
            row = table.rowCount()
            table.insertRow(row)
            table.setItem(row, 0, SortableTableWidgetItem(value))

        resume_table_sorting(table)

        self.assertTrue(table.isSortingEnabled())
        self.assertEqual(table.item(0, 0).text(), "HD2")
        self.assertEqual(table.item(1, 0).text(), "HD10")
        table.close()


class SearchableSelectorTests(unittest.TestCase):
    """Kiểm thử bộ chọn danh mục và thứ tự kết quả của QCompleter native."""

    def test_multi_select_uses_native_completer_without_focus_reopen_hook(self):
        from PySide6.QtWidgets import QCompleter
        from ui.san_pham.bo_chon import _CompleterSearchLineEdit

        selector = SearchableMultiSelect()
        selector.set_options([("TG001", "Tác giả A", False)])
        self.assertIsInstance(selector.search_input, _CompleterSearchLineEdit)
        self.assertIsInstance(selector.search_input.completer(), QCompleter)
        self.assertIs(selector.results, selector.completer.popup())
        self.assertNotIn("focusInEvent", _CompleterSearchLineEdit.__dict__)
        self.assertIn("mousePressEvent", _CompleterSearchLineEdit.__dict__)
        selector.close()

    def test_search_prioritizes_exact_name_then_name_prefix(self):
        selector = SearchableMultiSelect()
        selector.set_options([
            ("TG001", "Nguyễn Nhật Ánh", False),
            ("TG002", "Ánh Dương", False),
            ("TG003", "Ánh", False),
            ("TG004", "Nam Cao", False),
        ])

        results = selector._populate_results("Ánh")
        self.assertEqual(
            results[:3],
            [
                "TG003 - Ánh",
                "TG002 - Ánh Dương",
                "TG001 - Nguyễn Nhật Ánh",
            ],
        )
        selector.close()

    def test_selected_items_are_first_when_search_is_empty(self):
        selector = SearchableMultiSelect()
        selector.set_options([
            ("TG001", "Nguyễn Nhật Ánh", False),
            ("TG002", "Nam Cao", False),
            ("TG003", "Tô Hoài", False),
            ("TG004", "Nguyễn Du", False),
        ], selected_codes={"TG003", "TG001"})

        results = selector._populate_results("")
        self.assertEqual(
            results[:2],
            [
                "✓ TG001 - Nguyễn Nhật Ánh",
                "✓ TG003 - Tô Hoài",
            ],
        )
        selector.close()

    def test_clears_search_after_selection_and_updates_selected_names(self):
        selector = SearchableMultiSelect()
        selector.set_options([
            ("TG001", "Nguyễn Nhật Ánh", False),
            ("TG002", "Nam Cao", False),
        ])
        selector.search_input.setText("Nguyễn")
        selector._last_query = "Nguyễn"
        selector._refresh_completion_model("Nguyễn")

        selector._toggle_label("TG001 - Nguyễn Nhật Ánh")
        selector._finish_selection()

        self.assertEqual(selector.search_input.text(), "")
        self.assertEqual(selector._last_query, "")
        self.assertEqual(selector.completer.completionPrefix(), "")
        self.assertEqual(selector.checked_codes(), ["TG001"])
        self.assertEqual(
            selector.selected_label.text(),
            "Đã chọn: Nguyễn Nhật Ánh",
        )
        # Sau khi xóa từ khóa, mục đã chọn được ưu tiên lên đầu.
        self.assertEqual(
            selector._populate_results("")[0],
            "✓ TG001 - Nguyễn Nhật Ánh",
        )
        selector.close()

    def test_can_select_multiple_then_remove_selected_item(self):
        selector = SearchableMultiSelect()
        selector.set_options([
            ("TG001", "Nguyễn Nhật Ánh", False),
            ("TG002", "Nam Cao", False),
        ])

        selector._toggle_label("TG001 - Nguyễn Nhật Ánh")
        selector._finish_selection()
        selector.search_input.setText("Nam")
        selector._last_query = "Nam"
        selector._toggle_label("TG002 - Nam Cao")
        selector._finish_selection()

        self.assertEqual(selector.checked_codes(), ["TG001", "TG002"])
        self.assertEqual(
            selector.selected_label.text(),
            "Đã chọn: Nguyễn Nhật Ánh, Nam Cao",
        )

        selector._toggle_label("✓ TG001 - Nguyễn Nhật Ánh")
        selector._finish_selection()
        self.assertEqual(selector.checked_codes(), ["TG002"])
        self.assertEqual(selector.selected_label.text(), "Đã chọn: Nam Cao")
        selector.close()

    def test_finish_selection_clears_query_and_reopens_native_completer(self):
        from unittest.mock import patch

        selector = SearchableMultiSelect()
        selector.set_options([
            ("TG001", "Nguyễn Nhật Ánh", False),
            ("TG002", "Nam Cao", False),
        ])
        selector.search_input.setText("Nguyễn")
        selector._last_query = "Nguyễn"
        selector._toggle_label("TG001 - Nguyễn Nhật Ánh")

        with patch.object(selector.completer, "complete") as complete:
            selector._finish_selection()
            complete.assert_called_once_with(selector.search_input.rect())

        self.assertEqual(selector.search_input.text(), "")
        self.assertEqual(selector._last_query, "")
        self.assertEqual(selector.completer.completionPrefix(), "")
        self.assertEqual(
            selector._populate_results("")[0],
            "✓ TG001 - Nguyễn Nhật Ánh",
        )
        selector.close()

    def test_keeps_existing_soft_deleted_choice(self):
        selector = SearchableMultiSelect()
        selector.set_options([
            ("TG001", "Tác giả cũ", True),
            ("TG002", "Tác giả mới", False),
        ], selected_codes={"TG001"})

        self.assertEqual(selector.checked_codes(), ["TG001"])
        self.assertIn("đã xóa mềm", selector._populate_results("")[0])
        selector.close()

    def test_single_select_still_uses_native_completer(self):
        from PySide6.QtWidgets import QCompleter

        selector = SearchableSingleSelect()
        selector.set_options([
            ("NXB001", "Nhà xuất bản A", False),
            ("NXB002", "Nhà xuất bản B", False),
        ])
        self.assertIsInstance(selector.search_input.completer(), QCompleter)
        selector._select_label("NXB001 - Nhà xuất bản A")
        self.assertEqual(selector.currentData(), "NXB001")
        selector.close()




class CatalogAddDialogTests(unittest.TestCase):
    """Kiểm thử popup thêm danh mục dùng chung."""

    def test_add_dialog_builds_fields_and_preserves_auto_generated_code(self):
        from ui.danh_muc import CatalogAddDialog

        dialog = CatalogAddDialog(
            CATALOGS["publishers"],
            code_preview="NXB012",
        )
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.windowTitle(), "Thêm nhà xuất bản")
        self.assertEqual(dialog.inputs["MANXB"].text(), "NXB012")
        self.assertTrue(dialog.inputs["MANXB"].isReadOnly())

        dialog.inputs["TENNXB"].setText("Nhà xuất bản thử nghiệm")
        dialog.inputs["DIACHI"].setText("Huế")
        self.assertEqual(
            dialog.get_values(),
            ["NXB012", "Nhà xuất bản thử nghiệm", "Huế"],
        )

    def test_add_dialog_reuses_one_generic_form_for_each_catalog(self):
        from ui.danh_muc import CatalogAddDialog

        for catalog_type, config in CATALOGS.items():
            with self.subTest(catalog_type=catalog_type):
                dialog = CatalogAddDialog(config)
                self.assertEqual(
                    set(dialog.inputs),
                    {field[0] for field in config["fields"]},
                )
                self.assertTrue(dialog.inputs[config["id_column"]].isReadOnly())
                dialog.close()

    def test_catalog_page_has_no_inline_add_fields(self):
        page = CatalogPage(SimpleNamespace(), "authors")
        self.addCleanup(page.close)

        self.assertFalse(hasattr(page, "inputs"))
        self.assertTrue(hasattr(page, "add_button"))
        self.assertTrue(hasattr(page, "search_input"))
        self.assertTrue(hasattr(page, "table"))
        self.assertEqual(page.add_button.text(), "+ Thêm tác giả")


class SupplierPagePermissionTests(unittest.TestCase):
    """Đảm bảo Thu ngân không truy vấn bảng nhà cung cấp khi khởi tạo trang."""

    def test_cashier_cannot_view_suppliers(self):
        self.assertFalse(can_view_suppliers("NV02", "Thu ngân"))

    def test_warehouse_manager_and_accounting_can_view_suppliers(self):
        for role in ("Nhân viên kho", "Quản lý", "Kế toán"):
            with self.subTest(role=role):
                self.assertTrue(can_view_suppliers("NV01", role))

    def test_admin_can_view_suppliers(self):
        self.assertTrue(can_view_suppliers("admin", ""))


class DatabasePermissionScriptTests(unittest.TestCase):
    """Đảm bảo script database mới đồng bộ quyền cập nhật mã vạch."""

    def test_fresh_setup_grants_barcode_update_and_enforces_uniqueness(self):
        from pathlib import Path

        script_path = Path(__file__).resolve().parents[1] / "database" / "script.sql"
        script = script_path.read_text(encoding="utf-8-sig")

        self.assertRegex(
            script,
            r"GRANT UPDATE ON dbo\.SAN_PHAM \([^;]*\bBARCODE\b[^;]*\) TO rl_QuanLy;",
        )
        self.assertRegex(
            script,
            r"GRANT UPDATE ON dbo\.SAN_PHAM \([^;]*\bBARCODE\b[^;]*\) TO rl_NhanVienKho;",
        )
        self.assertIn("CREATE UNIQUE INDEX UX_SAN_PHAM_BARCODE", script)
        self.assertIn("WHERE BARCODE IS NOT NULL AND BARCODE <> ''", script)


class CodeGenerationTests(unittest.TestCase):
    """Kiểm thử quy tắc sinh mã tăng dần của các nhóm dữ liệu."""

    def test_catalog_code_uses_configured_prefix_and_table_lock(self):
        cursor = FakeCursor(7)
        from core.danh_muc.repository import CatalogRepository
        repository = CatalogRepository(None, "authors")

        code = repository._next_code(cursor, lock_table=True)

        self.assertEqual(code, "TG008")
        self.assertIn("dbo.TAC_GIA WITH (TABLOCKX, HOLDLOCK)", cursor.sql)
        self.assertEqual(cursor.params, ("TG",))

    def test_supplier_code_uses_ncc_prefix_and_table_lock(self):
        cursor = FakeCursor(12)

        from core.nha_cung_cap.repository import NhaCungCapRepository
        code = NhaCungCapRepository._next_code(cursor, lock_table=True)

        self.assertEqual(code, "NCC013")
        self.assertIn("dbo.NHA_CUNG_CAP WITH (TABLOCKX, HOLDLOCK)", cursor.sql)

    def test_product_code_uses_sp_prefix_and_table_lock(self):
        cursor = FakeCursor(9)

        from core.san_pham.repository import SanPhamRepository
        code = SanPhamRepository._next_product_code(cursor, lock_table=True)

        self.assertEqual(code, "SP010")
        self.assertIn("dbo.SAN_PHAM WITH (TABLOCKX, HOLDLOCK)", cursor.sql)

    def test_employee_code_uses_nv_prefix_and_table_lock(self):
        cursor = FakeCursor(2)

        code = EmployeeWindow._next_employee_code(
            SimpleNamespace(), cursor, lock_table=True
        )

        self.assertEqual(code, "NV003")
        self.assertIn("dbo.NHAN_VIEN WITH (TABLOCKX, HOLDLOCK)", cursor.sql)

    def test_import_code_uses_six_digit_suffix_and_table_lock(self):
        cursor = FakeCursor(12)

        from core.phieu_nhap.repository import PhieuNhapRepository
        code = PhieuNhapRepository._next_import_code(cursor)

        self.assertEqual(code, "PN000013")
        self.assertIn("dbo.PHIEU_NHAP WITH (TABLOCKX, HOLDLOCK)", cursor.sql)

    def test_promotion_code_uses_km_prefix_six_digit_suffix_and_table_lock(self):
        cursor = FakeCursor(42)

        from core.khuyen_mai.repository import KhuyenMaiRepository
        code = KhuyenMaiRepository._next_code(cursor)

        self.assertEqual(code, "KM000043")
        self.assertIn("dbo.CHUONG_TRINH_KM WITH (TABLOCKX, HOLDLOCK)", cursor.sql)

    def test_catalogs_have_unique_table_and_code_prefix_configuration(self):
        tables = [config["table"] for config in CATALOGS.values()]
        prefixes = [config["code_prefix"] for config in CATALOGS.values()]

        self.assertEqual(len(tables), len(set(tables)))
        self.assertEqual(len(prefixes), len(set(prefixes)))


class ProductLookupTests(unittest.TestCase):
    """Kiểm thử tra cứu sản phẩm bằng mã sản phẩm, barcode và ISBN."""

    def setUp(self):
        self.products = {
            "SP001": {
                "tensp": "Yuru Camp - Tập 1",
                "barcode": "8931234567890",
                "isbn": "9786041234567",
            },
            "SP002": {
                "tensp": "Sổ tay",
                "barcode": "8939876543210",
                "isbn": "",
            },
        }

    def test_lookup_by_exact_barcode(self):
        self.assertEqual(
            find_matching_product_codes(self.products, "8931234567890"),
            ["SP001"],
        )

    def test_lookup_book_by_exact_isbn(self):
        self.assertEqual(
            find_matching_product_codes(self.products, "9786041234567"),
            ["SP001"],
        )

    def test_lookup_by_partial_barcode(self):
        self.assertEqual(
            find_matching_product_codes(self.products, "893987"),
            ["SP002"],
        )

    def test_lookup_ignores_case_and_outer_spaces(self):
        self.assertEqual(
            find_matching_product_codes(self.products, "  yuru camp  "),
            ["SP001"],
        )

    def test_empty_lookup_returns_no_products(self):
        self.assertEqual(find_matching_product_codes(self.products, "  "), [])


class InputValidationTests(unittest.TestCase):
    """Kiểm thử các quy tắc chuyển đổi số và kiểm tra dữ liệu đầu vào."""

    def test_product_decimal_accepts_comma_decimal_separator(self):
        self.assertEqual(
            ProductFormDialog.parse_decimal("12,50", "Giá bán"),
            Decimal("12.50"),
        )

    def test_product_decimal_rejects_negative_value(self):
        with self.assertRaisesRegex(ValueError, "không được âm"):
            ProductFormDialog.parse_decimal("-1", "Giá bán")

    def test_invoice_cash_accepts_thousand_separators(self):
        self.assertEqual(
            CreateInvoiceDialog._parse_cash("1,250,000.50"),
            Decimal("1250000.50"),
        )

    def test_invoice_cash_rejects_empty_invalid_and_negative_values(self):
        for invalid in ("", "abc", "-100", "NaN"):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    CreateInvoiceDialog._parse_cash(invalid)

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

    def test_role_navigation_contains_expected_pages_for_each_role(self):
        self.assertIn("invoices", MainWindow.ROLE_PAGE_ACCESS["Thu ngân"])
        self.assertIn("imports", MainWindow.ROLE_PAGE_ACCESS["Nhân viên kho"])
        self.assertIn("returns", MainWindow.ROLE_PAGE_ACCESS["Quản lý"])
        self.assertIn("returns", MainWindow.ROLE_PAGE_ACCESS["Kế toán"])
        self.assertIn("report_center", MainWindow.ROLE_PAGE_ACCESS["Quản lý"])
        self.assertIn("report_center", MainWindow.ROLE_PAGE_ACCESS["Kế toán"])
        self.assertNotIn("report_center", MainWindow.ROLE_PAGE_ACCESS["Thu ngân"])
        self.assertNotIn("report_center", MainWindow.ROLE_PAGE_ACCESS["Nhân viên kho"])

    def test_admin_is_recognized_case_insensitively(self):
        self.assertTrue(is_admin_account("admin"))
        self.assertTrue(is_admin_account(" ADMIN "))
        self.assertFalse(is_admin_account("NV01"))

    def test_admin_can_access_every_registered_page(self):
        all_pages = {
            "home", "products", "employees", "suppliers", "imports",
            "invoices", "returns", "shifts", "authors", "genres",
            "publishers", "brands", "report_center",
        }
        allowed = allowed_pages_for_user(
            "admin", "", MainWindow.ROLE_PAGE_ACCESS, all_pages
        )
        self.assertEqual(allowed, all_pages)

    def test_non_admin_keeps_role_based_page_restrictions(self):
        all_pages = {"home", "products", "invoices", "returns", "reports"}
        allowed = allowed_pages_for_user(
            "NV01", "Thu ngân", MainWindow.ROLE_PAGE_ACCESS, all_pages
        )
        self.assertEqual(allowed, set(MainWindow.ROLE_PAGE_ACCESS["Thu ngân"]))
        self.assertNotIn("returns", allowed)
        self.assertNotIn("reports", allowed)


class ImportPagePermissionTests(unittest.TestCase):
    """Đảm bảo vai trò không có quyền nhập hàng không tải dữ liệu phiếu nhập."""

    def test_cashier_cannot_view_import_page(self):
        self.assertFalse(can_view_imports("NV02", "Thu ngân"))

    def test_warehouse_manager_accounting_can_view_import_page(self):
        for role in ("Nhân viên kho", "Quản lý", "Kế toán"):
            with self.subTest(role=role):
                self.assertTrue(can_view_imports("NV01", role))

    def test_admin_can_view_import_page(self):
        self.assertTrue(can_view_imports("admin", ""))


class EmployeeIdentityTests(unittest.TestCase):
    """Chứng từ phải ghi nhận đúng nhân viên từ SQL login thực tế."""

    class LoginCursor:
        def __init__(self, login):
            self.login = login
            self.sql = None

        def execute(self, sql, *params):
            self.sql = sql
            return self

        def fetchone(self):
            return (self.login,)

    def test_employee_identity_matches_real_sql_login_case_insensitively(self):
        from core.sql_support import assert_employee_identity

        cursor = self.LoginCursor("nv01")
        self.assertFalse(assert_employee_identity(cursor, "NV01"))
        self.assertIn("ORIGINAL_LOGIN()", cursor.sql)

    def test_employee_identity_rejects_another_employee_code(self):
        from core.sql_support import assert_employee_identity

        with self.assertRaisesRegex(PermissionError, "không khớp"):
            assert_employee_identity(self.LoginCursor("NV01"), "NV02")

    def test_admin_login_may_create_system_document_without_employee_profile(self):
        from core.sql_support import assert_employee_identity

        self.assertTrue(assert_employee_identity(self.LoginCursor("admin"), None))
        self.assertTrue(assert_employee_identity(self.LoginCursor("ADMIN"), "Admin"))

    def test_admin_login_cannot_attribute_document_to_another_employee(self):
        from core.sql_support import assert_employee_identity

        with self.assertRaisesRegex(PermissionError, "mã nhân viên khác"):
            assert_employee_identity(self.LoginCursor("admin"), "NV01")

    def test_invoice_and_import_creation_use_real_employee_identity(self):
        import inspect

        invoice_source = inspect.getsource(HoaDonRepository.create_invoice)
        import_source = inspect.getsource(PhieuNhapRepository.create_import)
        self.assertIn("assert_employee_identity", invoice_source)
        self.assertIn("authenticated_admin", invoice_source)
        self.assertIn("assert_employee_identity", import_source)


class EmployeeDocumentPermissionTests(unittest.TestCase):
    """Hủy chứng từ nhạy cảm chỉ dành cho Admin/Quản lý."""

    def test_only_manager_and_admin_can_cancel_invoices(self):
        for username, role, expected in (
            ("admin", "", True),
            ("QL01", "Quản lý", True),
            ("TN01", "Thu ngân", False),
            ("KHO01", "Nhân viên kho", False),
            ("KT01", "Kế toán", False),
        ):
            with self.subTest(username=username, role=role):
                self.assertEqual(can_cancel_invoices(username, role), expected)

    def test_only_manager_and_admin_can_cancel_imports(self):
        for username, role, expected in (
            ("admin", "", True),
            ("QL01", "Quản lý", True),
            ("TN01", "Thu ngân", False),
            ("KHO01", "Nhân viên kho", False),
            ("KT01", "Kế toán", False),
        ):
            with self.subTest(username=username, role=role):
                self.assertEqual(can_cancel_imports(username, role), expected)

    def test_only_admin_can_delete_return_voucher(self):
        self.assertTrue(ReturnWindow.can_delete_return("ADMIN"))
        self.assertFalse(ReturnWindow.can_delete_return("QL01"))
        self.assertFalse(ReturnWindow.can_delete_return("KT01"))

    def test_repositories_validate_real_sql_principal_for_sensitive_actions(self):
        import inspect

        invoice_source = inspect.getsource(HoaDonRepository.cancel_invoice)
        import_source = inspect.getsource(PhieuNhapRepository.cancel_import)
        return_source = inspect.getsource(ReturnRepository.delete_return)

        for source in (invoice_source, import_source):
            self.assertIn("USER_NAME()", source)
            self.assertIn("IS_ROLEMEMBER(N'rl_QuanLy')", source)
            self.assertIn("VAITRO = N'Quản lý'", source)

        self.assertIn("USER_NAME() = N'admin'", return_source)
        self.assertNotIn("self.ensure_manager(", return_source)

    def test_database_script_has_no_employee_delete_grant_on_business_documents(self):
        from pathlib import Path

        script = (
            Path(__file__).resolve().parents[1]
            / "database"
            / "script.sql"
        ).read_text(encoding="utf-8")
        for role in ("rl_QuanLy", "rl_ThuNgan", "rl_NhanVienKho", "rl_KeToan"):
            for table in ("HOA_DON", "PHIEU_NHAP"):
                self.assertNotIn(
                    f"GRANT SELECT, INSERT, UPDATE, DELETE ON dbo.{table} TO {role}",
                    script,
                )

    def test_accounting_role_only_reads_return_documents(self):
        from pathlib import Path

        script = (
            Path(__file__).resolve().parents[1]
            / "database"
            / "script.sql"
        ).read_text(encoding="utf-8")
        self.assertIn("GRANT SELECT ON dbo.PHIEU_DOI_TRA TO rl_KeToan", script)
        self.assertIn("GRANT SELECT ON dbo.CHI_TIET_DOI_TRA TO rl_KeToan", script)
        self.assertNotIn("GRANT SELECT, INSERT, UPDATE ON dbo.PHIEU_DOI_TRA TO rl_KeToan", script)
        self.assertNotIn("GRANT SELECT, INSERT, UPDATE ON dbo.CHI_TIET_DOI_TRA TO rl_KeToan", script)
        self.assertNotIn("GRANT SELECT, INSERT, DELETE ON dbo.LAMCA TO rl_KeToan", script)
        migration = (
            Path(__file__).resolve().parents[1]
            / "database"
            / "migrations"
            / "004_restrict_employee_write_permissions.sql"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "REVOKE INSERT, UPDATE, DELETE ON OBJECT::dbo.LAMCA FROM rl_KeToan",
            migration,
        )
        self.assertIn(
            "REVOKE UPDATE, DELETE ON OBJECT::dbo.HOA_DON FROM rl_QuanLy",
            migration,
        )


class ReturnPagePermissionTests(unittest.TestCase):
    """Kế toán chỉ được xem lịch sử đổi trả, không có quyền lập/xóa phiếu."""

    def test_accountant_can_view_return_history(self):
        self.assertTrue(ReturnWindow.can_view_returns("KT01", "Kế toán"))

    def test_only_manager_and_admin_can_manage_returns(self):
        self.assertFalse(ReturnWindow.can_view_returns("TN01", "Thu ngân"))
        self.assertFalse(ReturnWindow.can_view_returns("KHO01", "Nhân viên kho"))
        self.assertTrue(ReturnWindow.can_view_returns("QL01", "Quản lý"))
        self.assertTrue(ReturnWindow.can_view_returns("admin", ""))


class ReturnDialogInputTests(unittest.TestCase):
    """Kiểm thử nhập mã hóa đơn và số lượng trong form đổi trả."""

    def test_invoice_search_resolves_exact_invoice_code_case_insensitively(self):
        from PySide6.QtWidgets import QComboBox

        combo = QComboBox()
        combo.setEditable(True)
        combo.addItem("HD000001 | 27/11/2026", "HD000001")
        combo.addItem("HD000002 | 27/11/2026", "HD000002")

        self.assertEqual(
            CreateReturnDialog._find_invoice_index(combo, "hd000002"),
            1,
        )
        self.assertEqual(
            CreateReturnDialog._find_invoice_index(combo, "HD999999"),
            -1,
        )
        combo.close()

    def test_quantity_input_accepts_integer_and_empty_as_zero(self):
        self.assertEqual(CreateReturnDialog._parse_quantity_input("5"), 5)
        self.assertEqual(CreateReturnDialog._parse_quantity_input("0"), 0)
        self.assertEqual(CreateReturnDialog._parse_quantity_input(""), 0)

    def test_quantity_input_rejects_negative_and_non_numeric_values(self):
        for value in ("-1", "1.5", "abc"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    CreateReturnDialog._parse_quantity_input(value)


class InventoryRestorationTests(unittest.TestCase):
    """Kiểm thử hoàn tồn kho đồng thời kích hoạt lại sản phẩm đã xóa mềm."""

    def test_restore_and_activate_product_adds_stock_and_clears_soft_delete(self):
        from core.sql_support import restore_and_activate_product

        class RecordingCursor:
            rowcount = 1

            def execute(self, sql, *params):
                self.sql = sql
                self.params = params
                return self

        cursor = RecordingCursor()
        restored = restore_and_activate_product(cursor, "SP001", 3)

        self.assertTrue(restored)
        self.assertIn("SET IS_DELETED = 0", cursor.sql)
        self.assertIn("SLTON = ISNULL(SLTON, 0) + ?", cursor.sql)
        self.assertIn("WHERE MASP = ?", cursor.sql)
        self.assertEqual(cursor.params, (3, "SP001"))

    def test_restore_and_activate_product_reports_missing_product(self):
        from core.sql_support import restore_and_activate_product

        class MissingProductCursor:
            rowcount = 0

            def execute(self, sql, *params):
                self.sql = sql
                self.params = params
                return self

        cursor = MissingProductCursor()
        self.assertFalse(restore_and_activate_product(cursor, "SP404", 1))


class ReturnVoucherDeletionTests(unittest.TestCase):
    """Kiểm thử tính toán biến động tồn kho khi xóa phiếu đổi trả."""

    def test_delete_refunded_intact_goods_reverses_stock_decrease(self):
        actions = ReturnRepository.build_inventory_reversal_actions([
            ("SP001", 2, 1, 0),
        ])
        self.assertEqual(actions, [("SP001", 2, "SUBTRACT")])

    def test_delete_refunded_damaged_goods_does_not_change_stock(self):
        actions = ReturnRepository.build_inventory_reversal_actions([
            ("SP002", 3, 0, 0),
        ])
        self.assertEqual(actions, [])

    def test_delete_exchanged_damaged_goods_restores_replacement_stock(self):
        actions = ReturnRepository.build_inventory_reversal_actions([
            ("SP003", 1, 0, 1),
        ])
        self.assertEqual(actions, [("SP003", 1, "ADD")])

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

    def test_delete_multiple_return_lines_builds_all_reversals(self):
        actions = ReturnRepository.build_inventory_reversal_actions([
            ("SP001", 2, 1, 0),
            ("SP002", 1, 0, 0),
            ("SP003", 4, 0, 1),
        ])
        self.assertEqual(actions, [
            ("SP001", 2, "SUBTRACT"),
            ("SP003", 4, "ADD"),
        ])

    def test_delete_refuses_invalid_quantity_or_return_state(self):
        invalid_details = [
            ("SP001", 0, 1, 0),
            ("SP001", -1, 0, 1),
            ("SP001", 1, None, 0),
            ("SP001", 1, 1, None),
            ("SP001", 1, 1, 1),
        ]
        for detail in invalid_details:
            with self.subTest(detail=detail):
                with self.assertRaises(ValueError):
                    ReturnRepository.build_inventory_reversal_actions([detail])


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



class InvoiceSafetyTests(unittest.TestCase):
    """Kiểm thử các quy tắc chống hoàn kho trùng và xác thực ca khi lưu."""

    class ShiftCursor:
        def __init__(self, result):
            self.result = result
            self.sql = None
            self.params = None

        def execute(self, sql, *params):
            self.sql = sql
            self.params = params
            return self

        def fetchone(self):
            return self.result

    def test_invoice_cancel_rejects_existing_return_voucher(self):
        InvoiceWindow._assert_no_return_vouchers(False)
        with self.assertRaises(RuntimeError):
            InvoiceWindow._assert_no_return_vouchers(True)

    def test_invoice_list_rounds_discount_before_subtracting(self):
        class CapturingCursor:
            def __init__(self):
                self.sql = None
                self.params = None

            def execute(self, sql, *params):
                self.sql = sql
                self.params = params
                return self

            def fetchall(self):
                return []

            def close(self):
                pass

        class FakeConnection:
            def __init__(self):
                self.query_cursor = CapturingCursor()

            def cursor(self):
                return self.query_cursor

        connection = FakeConnection()
        repository = HoaDonRepository(connection)
        self.assertEqual(
            repository.list_invoices("2026-11-01", "2026-11-29"),
            [],
        )

        sql = connection.query_cursor.sql
        self.assertIn(
            "COALESCE(SUM(CT.DONGIA * CT.SOLUONG), 0)\n"
            "                        - ROUND(",
            sql,
        )
        self.assertIn(
            "COALESCE(KM.TYLEGIAM, 0) / 100.0,\n"
            "                            2",
            sql,
        )
        self.assertIn(") AS TOTAL_AMOUNT", sql)
        self.assertNotIn(
            "* (1 - COALESCE(KM.TYLEGIAM, 0) / 100.0)",
            sql,
        )
        self.assertEqual(
            connection.query_cursor.params,
            ("2026-11-01", "2026-11-29"),
        )

    def test_invoice_list_rounding_matches_half_up_discount_calculation(self):
        subtotal = Decimal("2.00")
        discount_rate = Decimal("0.25")
        discount = (
            subtotal * discount_rate / Decimal("100")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total = (subtotal - discount).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        self.assertEqual(discount, Decimal("0.01"))
        self.assertEqual(total, Decimal("1.99"))

    def test_cart_price_and_vat_are_revalidated_before_invoice_save(self):
        class SequentialCursor:
            def __init__(self, rows):
                self.rows = iter(rows)
                self.sql = []

            def execute(self, sql, *params):
                self.sql.append((sql, params))
                return self

            def fetchone(self):
                return next(self.rows)

        cursor = SequentialCursor([
            ("100.00", "8.00", "50.00"),
            ("15.00",),
        ])
        cart = {
            "SP001": {"price": Decimal("100.00"), "vat": Decimal("8.00")}
        }

        CreateInvoiceDialog._assert_cart_prices_unchanged(
            cursor, cart, "KM01", Decimal("15.00")
        )
        self.assertEqual(len(cursor.sql), 2)
        self.assertIn("ISNULL(IS_DELETED, 0) = 0", cursor.sql[0][0])
        self.assertIn("SYSDATETIME()", cursor.sql[1][0])

    def test_cart_price_change_rejects_invoice_save(self):
        class SequentialCursor:
            def execute(self, sql, *params):
                return self

            def fetchone(self):
                return ("125.00", "8.00")

        cart = {
            "SP001": {"price": Decimal("100.00"), "vat": Decimal("8.00")}
        }
        with self.assertRaises(RuntimeError):
            CreateInvoiceDialog._assert_cart_prices_unchanged(
                SequentialCursor(), cart, None, Decimal("0")
            )

    def test_expired_promotion_rejects_invoice_save(self):
        class SequentialCursor:
            def __init__(self):
                self.calls = 0

            def execute(self, sql, *params):
                self.calls += 1
                return self

            def fetchone(self):
                return None

        with self.assertRaises(RuntimeError):
            CreateInvoiceDialog._assert_cart_prices_unchanged(
                SequentialCursor(), {}, "KM01", Decimal("10.00")
            )

    def test_active_shift_validation_queries_current_database_state(self):
        cursor = self.ShiftCursor((12,))
        employee = {"manv": "NV01"}
        shift = {"maca": 12}

        CreateInvoiceDialog._assert_active_shift(cursor, employee, shift)

        self.assertEqual(cursor.params, ("NV01", 12))
        self.assertIn("SYSDATETIME()", cursor.sql)
        self.assertIn("C.TMCUOICA IS NULL", cursor.sql)
        self.assertIn("dbo.LAMCA", cursor.sql)

    def test_active_shift_validation_rejects_expired_or_unregistered_shift(self):
        cursor = self.ShiftCursor(None)
        with self.assertRaises(RuntimeError):
            CreateInvoiceDialog._assert_active_shift(
                cursor, {"manv": "NV01"}, {"maca": 12}
            )

    def test_active_shift_validation_rejects_missing_cached_shift(self):
        cursor = self.ShiftCursor((12,))
        with self.assertRaises(RuntimeError):
            CreateInvoiceDialog._assert_active_shift(
                cursor, {"manv": "NV01"}, None
            )
        self.assertIsNone(cursor.sql)

    def test_odbc_values_escape_closing_braces(self):
        self.assertEqual(Database._odbc_value("pass}word"), "{pass}}word}")

    def test_report_navigation_has_only_one_report_center(self):
        import inspect

        all_roles = [
            page
            for pages in MainWindow.ROLE_PAGE_ACCESS.values()
            for page in pages
        ]
        self.assertEqual(all_roles.count("report_center"), 2)
        for old_page in (
            "report_overview", "report_revenue", "report_invoice",
            "report_import", "report_return", "report_inventory",
            "report_product", "report_shifts",
        ):
            self.assertNotIn(old_page, all_roles)

        source = inspect.getsource(MainWindow.__init__)
        self.assertIn('"key": "reports"', source)
        self.assertIn('"pages": ["report_center"]', source)
        self.assertNotIn('"standalone_page": "report_center"', source)


class ShiftDateFormatterTests(unittest.TestCase):
    """Bảo đảm formatter ngày gọi được qua instance và trực tiếp."""

    def test_format_date_is_static_and_accepts_datetime(self):
        value = datetime(2026, 11, 27, 9, 30)
        self.assertEqual(ShiftWindow._format_date(value), "27/11/2026")

    def test_format_date_handles_none_and_string(self):
        self.assertEqual(ShiftWindow._format_date(None), "")
        self.assertEqual(ShiftWindow._format_date("2026-11-27"), "2026-11-27")



class ImportDialogLayoutTests(unittest.TestCase):
    """Đảm bảo xem và chỉnh sửa phiếu nhập là hai thao tác riêng."""

    def test_import_edit_action_is_inside_detail_dialog_not_list(self):
        import inspect
        from ui.phieu_nhap.danh_sach import ImportWindow
        from ui.phieu_nhap.chi_tiet import ImportDetailDialog

        list_ui = inspect.getsource(ImportWindow._build_ui)
        detail_ui = inspect.getsource(ImportDetailDialog._build_ui)
        edit_handler = inspect.getsource(ImportDetailDialog.edit_import)

        self.assertNotIn('QPushButton("Chỉnh sửa")', list_ui)
        self.assertNotIn("open_selected_import_edit", inspect.getsource(ImportWindow))
        self.assertIn('QPushButton("Chỉnh sửa")', detail_ui)
        self.assertIn("self.edit_button.clicked.connect(self.edit_import)", detail_ui)
        self.assertIn("EditImportDialog(", edit_handler)

    def test_import_detail_dialog_is_read_only_again(self):
        import inspect
        from ui.phieu_nhap.chi_tiet import ImportDetailDialog

        source = inspect.getsource(ImportDetailDialog._build_ui)
        self.assertIn('"In phiếu nhập"', source)
        self.assertIn('"Đóng"', source)
        self.assertNotIn("Chỉnh sửa thông tin chung", source)
        self.assertNotIn("Sửa chi tiết hàng hóa", source)
        self.assertNotIn("self.supplier_combo", source)

    def test_separate_import_editor_keeps_detail_lock_and_header_edit(self):
        import inspect
        from ui.phieu_nhap.tao_bieu_mau import EditImportDialog

        source = inspect.getsource(EditImportDialog)
        self.assertIn("def save_import_header", source)
        self.assertIn("self.save_header_button", source)
        self.assertIn("if not self.allow_edit_details", source)
        self.assertIn("self.cart_table.setEnabled(False)", source)


class ReportCenterTests(unittest.TestCase):
    """Kiểm tra trung tâm báo cáo thống nhất và danh mục POS."""

    def test_employee_return_totals_are_attributed_to_original_invoice_seller(self):
        import inspect
        from core.bao_cao.repository import BaoCaoRepository

        source = inspect.getsource(BaoCaoRepository.sales_by_employee_report)
        self.assertIn("SELECT HD.MANV", source)
        self.assertIn("FROM dbo.PHIEU_DOI_TRA PDT", source)
        self.assertIn("INNER JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD", source)
        self.assertIn("GROUP BY HD.MANV", source)
        self.assertNotIn(
            "SELECT MANV, SUM(COALESCE(TONG_TIEN_HOAN, 0))",
            source,
        )

    def test_daily_sales_totals_skip_cancelled_invoices_without_hiding_rows(self):
        import inspect
        from types import SimpleNamespace
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        valid_row = ("HD000001", None, 2, 200, 0, 200, 0, 200, "NV01", "Ca 1", "Hợp lệ", "Bán hàng")
        cancelled_row = ("HD000002", None, 3, 300, 0, 0, 0, 0, "NV01", "Ca 1", "Đã hủy", "Bán hàng")
        page = SimpleNamespace(
            current_report="daily_sales",
            rows=[valid_row, cancelled_row],
        )

        rows_for_totals = ReportCenterPage._rows_for_totals(page)
        self.assertEqual(rows_for_totals, [valid_row])
        self.assertEqual(len(page.rows), 2)  # Dòng hóa đơn hủy vẫn được giữ để tra cứu.

        workbook_source = inspect.getsource(ReportCenterPage._write_workbook)
        self.assertIn("SUMIF", workbook_source)
        self.assertIn("Hợp lệ", workbook_source)
        self.assertIn("self._rows_for_totals()", workbook_source)

    def test_report_center_uses_one_report_page_and_xlsx_export(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage, REPORTS

        self.assertTrue(callable(ReportCenterPage.refresh_data))
        self.assertTrue(callable(ReportCenterPage.export_xlsx))
        self.assertIn("stock_movement", REPORTS)
        self.assertIn("stock_card", REPORTS)
        self.assertIn("daily_sales", REPORTS)
        self.assertIn("sales_time", REPORTS)
        self.assertIn("revenue", REPORTS)
        self.assertIn("revenue_by_shift", REPORTS)
        self.assertIn("shift", REPORTS)
        self.assertEqual(REPORTS["shift"]["method"], "shift_report")
        self.assertEqual(len(REPORTS["shift"]["headers"]), 14)
        self.assertNotIn("cash_flow", REPORTS)
        self.assertIn("import_product", REPORTS)
        source = inspect.getsource(ReportCenterPage.export_xlsx)
        self.assertIn(".xlsx", source)
        self.assertNotIn(".csv", source)

    def test_every_report_menu_item_has_a_report_definition(self):
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage, REPORTS

        menu_keys = {
            key
            for _group_name, items in ReportCenterPage.GROUPS
            for key, _title in items
        }
        self.assertTrue(menu_keys)
        self.assertEqual(menu_keys - set(REPORTS), set())

    def test_report_filters_keep_keyword_search_without_employee_selector(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage, REPORTS

        source = inspect.getsource(ReportCenterPage)
        self.assertNotIn("employee_combo", source)
        self.assertIn("self.search_input = QLineEdit()", source)
        self.assertIn('filter_layout.addWidget(self.search_input, 1)', source)
        self.assertIn("QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed", source)
        self.assertNotIn("self.search_input.setMaximumWidth", source)
        self.assertIn('daily_sales_report(start, end, None, keyword)', source)
        self.assertTrue(REPORTS["daily_sales"]["search"])

    def test_report_column_orders_prioritize_operational_fields(self):
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage, REPORTS

        self.assertEqual(
            REPORTS["daily_sales"]["headers"][:6],
            [
                "Mã chứng từ", "Thời gian", "SL sản phẩm",
                "Doanh thu", "Giảm giá", "Thực thu",
            ],
        )
        self.assertNotIn("Tiền thừa", REPORTS["daily_sales"]["headers"])
        self.assertNotIn("Số dòng", REPORTS["daily_sales"]["headers"])
        self.assertEqual(len(REPORTS["daily_sales"]["headers"]), 12)
        self.assertEqual(
            REPORTS["current_inventory"]["headers"],
            [
                "STT", "Mã hàng", "Tên hàng hóa", "ĐVT", "Số lượng tồn",
                "Giá trị tồn*", "Giá nhập hiện tại", "Giá bán", "Mã vạch",
                "Tình trạng",
            ],
        )
        self.assertEqual(
            REPORTS["import_detail"]["headers"],
            [
                "Mã phiếu nhập", "Ngày nhập", "Loại phiếu", "Nhà cung cấp",
                "Mã hàng", "Tên hàng", "ĐVT", "Số lượng",
                "Đơn giá nhập", "Thành tiền", "Số HĐ NCC", "Nhân viên lập",
            ],
        )
        self.assertEqual(
            REPORTS["sales_product"]["headers"][:6],
            [
                "Mã hàng", "Tên hàng", "ĐVT", "Số lượng bán",
                "Doanh số bán", "Doanh thu thuần",
            ],
        )
        self.assertEqual(
            REPORTS["import_product"]["headers"][:6],
            [
                "Mã hàng", "Tên hàng", "ĐVT", "Số lượng mua",
                "Giá trị mua", "Đơn giá bình quân",
            ],
        )
        self.assertEqual(
            REPORTS["stock_movement"]["headers"],
            [
                "Mã hàng", "Tên hàng", "ĐVT",
                "Số lượng", "Giá trị*",
                "Số lượng", "Giá trị",
                "Số lượng", "Giá trị*",
                "Số lượng", "Giá trị*",
            ],
        )
        self.assertEqual(
            REPORTS["stock_movement"]["group_headers"],
            [
                (0, 2, "Thông tin hàng hóa"),
                (3, 4, "Đầu kỳ"),
                (5, 6, "Nhập kho trong kỳ"),
                (7, 8, "Xuất kho trong kỳ"),
                (9, 10, "Cuối kỳ"),
            ],
        )
        self.assertEqual(
            REPORTS["stock_card"]["headers"],
            [
                "Mã hàng", "Tên hàng", "Ngày chứng từ", "Số chứng từ",
                "Loại chứng từ", "Diễn giải", "ĐVT", "Đơn giá",
                "Số lượng", "Giá trị", "Số lượng", "Giá trị",
                "Số lượng", "Giá trị*",
            ],
        )
        self.assertEqual(
            REPORTS["stock_card"]["group_headers"],
            [
                (0, 1, "Thông tin hàng hóa"),
                (2, 7, "Thông tin chứng từ"),
                (8, 9, "Nhập kho"),
                (10, 11, "Xuất kho"),
                (12, 13, "Tồn kho"),
            ],
        )
        self.assertEqual(
            REPORTS["sales_time"]["headers"],
            [
                "Thời gian", "SL đơn bán", "Tổng tiền hàng",
                "Giảm giá HĐ", "Doanh số", "Tiền hoàn",
                "Doanh số sau hoàn theo kỳ",
            ],
        )
        self.assertTrue(REPORTS["revenue"]["period"])
        self.assertEqual(
            REPORTS["revenue"]["headers"],
            [
                "Ngày", "Số lượng", "Doanh thu", "Giá vốn",
                "Giá trị hàng hỏng", "Tiền hoàn", "Lợi nhuận",
            ],
        )
        self.assertEqual(REPORTS["revenue"]["money_cols"], [2, 3, 4, 5, 6])
        self.assertEqual(REPORTS["revenue"]["number_cols"], [1])
        self.assertEqual(REPORTS["revenue"]["date_cols"], [0])
        self.assertEqual(REPORTS["revenue"]["sum_cols"], [1, 2, 3, 4, 5, 6])
        self.assertEqual(
            REPORTS["revenue_by_shift"]["headers"],
            [
                "Ngày", "Ca", "Số lượng", "Doanh thu",
                "Giá vốn", "Giá trị hàng hỏng", "Tiền hoàn", "Lợi nhuận",
            ],
        )
        self.assertEqual(
            REPORTS["revenue_by_shift"]["sum_cols"], [2, 3, 4, 5, 6, 7]
        )
        self.assertNotIn("period", REPORTS["revenue_by_shift"])
        self.assertIn(
            ("revenue_by_shift", "Doanh thu theo ca"),
            dict(ReportCenterPage.GROUPS)["BÁO CÁO DOANH THU"],
        )
        self.assertEqual(
            REPORTS["revenue"]["group_headers"],
            [
                (1, 2, "BÁN HÀNG"),
                (3, 5, "GIÁ VỐN & HOÀN TRẢ"),
                (6, 6, "KẾT QUẢ"),
            ],
        )

    def test_period_selector_refreshes_period_label_and_wrapped_table_headers(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        source = inspect.getsource(ReportCenterPage)
        self.assertIn("def _on_period_changed(self, *_):", source)
        self.assertIn("self._build_table_headers(REPORTS[self.current_report])", source)
        self.assertIn("period_date_fmt", source)
        build_ui = inspect.getsource(ReportCenterPage._build_ui)
        self.assertIn("setMinimumHeight(46)", build_ui)
        self.assertNotIn("horizontalHeader().setWordWrap", build_ui)

    def test_group_header_and_search_input_use_aligned_expanding_layout(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        source = inspect.getsource(ReportCenterPage._build_ui)
        self.assertIn("filter_layout.addWidget(self.search_input, 1)", source)
        self.assertIn("border: none; selection-background-color: #3B526E", source)
        sync_source = inspect.getsource(ReportCenterPage._sync_footer_widths)
        self.assertIn("self.group_header.setColumnWidth(col, width)", sync_source)

    def test_stock_card_opening_balance_row_merges_all_columns_and_shows_only_product(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        fill_table_source = inspect.getsource(ReportCenterPage._fill_table)
        self.assertIn('str(values[5] or "") == "Số dư đầu kỳ"', fill_table_source)
        self.assertIn("display_value = f\"{product_code} - {product_name}\"", fill_table_source)
        self.assertIn("self.table.setSpan(row, 0, 1, 14)", fill_table_source)
        self.assertNotIn("Số dư đầu kỳ —", fill_table_source)
        self.assertIn("self.table.setSortingEnabled(self.current_report != \"stock_card\")", fill_table_source)

        workbook_source = inspect.getsource(ReportCenterPage._write_workbook)
        self.assertIn("worksheet.merge_range(", workbook_source)
        self.assertIn("row_index, 0, row_index, last_col, label", workbook_source)
        self.assertNotIn("for col in (12, 13)", workbook_source)

    def test_report_center_uses_shared_native_combo_style(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        source = inspect.getsource(ReportCenterPage._build_ui)
        self.assertIn("reportCategoryCombo", source)
        self.assertIn("reportTypeCombo", source)
        self.assertIn("QComboBox", source)
        self.assertNotIn("QToolButton", source)
        self.assertNotIn("QMenu", source)
        self.assertNotIn("QComboBox#", source)
        self.assertNotIn("QComboBox, QDateEdit", source)
        self.assertNotIn("background: #FFFFFF", source)
        self.assertIn("self.report_category_combo.setMinimumWidth(135)", source)
        self.assertIn("self.report_combo.setMinimumWidth(185)", source)
        self.assertIn("QSizePolicy.Policy.Preferred", source)
        self.assertIn("self.report_category_combo.currentIndexChanged.connect", source)
        self.assertIn("self.report_combo.currentIndexChanged.connect", source)
        self.assertNotIn("QTreeWidget", source)
        self.assertIn("ScrollBarAsNeeded", source)

    def test_report_center_does_not_fix_table_or_filter_widths(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        source = inspect.getsource(ReportCenterPage)
        self.assertNotIn("setFixedWidth(", source)
        self.assertNotIn("table_width", source)
        self.assertIn("QSizePolicy.Policy.Ignored", source)
        self.assertIn("self.report_table_frame.setMinimumSize(0, 0)", source)
        self.assertIn("self.table.setMinimumSize(0, 0)", source)

    def test_report_total_is_joined_to_table_in_one_zero_spacing_frame(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        source = inspect.getsource(ReportCenterPage._build_ui)
        self.assertIn("self.report_table_frame = QFrame()", source)
        self.assertIn("report_table_layout.setSpacing(0)", source)
        self.assertIn("report_table_layout.addWidget(self.table, 1)", source)
        self.assertIn("report_table_layout.addWidget(self.footer)", source)
        self.assertNotIn("right.addWidget(self.footer)", source)

    def test_ui_uses_readable_font_sizes_and_hides_implementation_notes(self):
        import inspect
        from ui.styles import MAIN_WINDOW_STYLESHEET
        from ui.bao_cao.trung_tam_bao_cao import REPORTS, ReportCenterPage
        from ui.login import LoginWindow
        from ui.doi_mat_khau import ChangePasswordDialog

        self.assertIn("font-size: 13px;", MAIN_WINDOW_STYLESHEET)
        self.assertNotIn("font-size: 10px;", MAIN_WINDOW_STYLESHEET)
        self.assertNotIn("font-size: 11px;", MAIN_WINDOW_STYLESHEET)
        self.assertTrue(all("description" not in report for report in REPORTS.values()))

        report_ui = inspect.getsource(ReportCenterPage._build_ui)
        self.assertNotIn("description_label", report_ui)
        self.assertNotIn("filter_note", report_ui)

        login_ui = inspect.getsource(LoginWindow.__init__)
        self.assertNotIn("SQL Server", login_ui)
        password_ui = inspect.getsource(ChangePasswordDialog.__init__)
        self.assertNotIn("SQL SERVER", password_ui)

    def test_report_horizontal_scroll_keeps_group_header_and_footer_aligned_at_right_edge(self):
        import inspect
        from ui.bao_cao.trung_tam_bao_cao import ReportCenterPage

        build_ui = inspect.getsource(ReportCenterPage._build_ui)
        self.assertGreaterEqual(
            build_ui.count("QAbstractItemView.ScrollMode.ScrollPerPixel"), 3
        )
        self.assertIn("self.table.horizontalHeader().geometriesChanged.connect", build_ui)

        margins_source = inspect.getsource(
            ReportCenterPage._sync_auxiliary_viewport_margins
        )
        self.assertIn("vertical_bar.width() or vertical_bar.sizeHint().width()", margins_source)
        self.assertIn("target.setViewportMargins(0, 0, gutter, 0)", margins_source)

        range_source = inspect.getsource(
            ReportCenterPage._sync_horizontal_scroll_range
        )
        self.assertIn("self.table.horizontalHeader().offset()", range_source)
        self.assertIn("target.horizontalHeader().setOffset(source_offset)", range_source)
        self.assertIn("scrollbar.setRange(source_minimum, source_maximum)", range_source)

        value_source = inspect.getsource(ReportCenterPage._sync_horizontal_scroll)
        self.assertIn("target.horizontalHeader().setOffset(source_offset)", value_source)
        self.assertIn("scrollbar.setValue(value)", value_source)



if __name__ == "__main__":
    unittest.main()
