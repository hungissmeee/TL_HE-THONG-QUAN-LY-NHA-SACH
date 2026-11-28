"""Unit tests for ung dung."""

import unittest

from tests._test_support import *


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


if __name__ == "__main__":
    unittest.main()
