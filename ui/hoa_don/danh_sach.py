"""InvoiceWindow: thành phần giao diện nghiệp vụ hóa đơn."""

from PySide6.QtCore import (
    Qt,
    QDate,
)
from PySide6.QtWidgets import (
    QWidget,
    QDialog,
    QLabel,
    QPushButton,
    QLineEdit,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QHeaderView,
    QAbstractItemView,
    QMessageBox,
    QDateEdit,
    QComboBox,
)
from ui.calendar_utils import configure_date_edit_calendar
from ui.table_links import (
    connect_detail_cell, connect_detail_cells, style_link_item,
    open_employee_detail, open_shift_detail,
)
from ui.permissions import can_view_reference
from ui.table_sort import (
    SortableTableWidgetItem as QTableWidgetItem,
    prepare_sortable_table,
    pause_table_sorting,
    resume_table_sorting,
    populate_table_in_batches,
)
from .dung_chung import money, date_text
from .tao_bieu_mau import CreateInvoiceDialog
from .chi_tiet import InvoiceDetailDialog
from core.hoa_don.repository import HoaDonRepository
from core.hoa_don.service import HoaDonService


def can_cancel_invoices(username, employee_role):
    """Chỉ Admin/Quản lý được hủy hóa đơn đã lập."""
    return (
        str(username or "").strip().casefold() == "admin"
        or str(employee_role or "").strip().casefold() == "quản lý"
    )


class InvoiceWindow(QWidget):
    """Trang danh sách hóa đơn, tìm kiếm, lập hóa đơn, xem chi tiết và xử lý hủy theo quyền."""

    @staticmethod
    def _assert_no_return_vouchers(has_return_vouchers):
        """Không cho hủy hóa đơn đã phát sinh đổi trả để tránh hoàn kho hai lần."""
        if has_return_vouchers:
            raise RuntimeError(
                "Không thể hủy hóa đơn đã phát sinh phiếu đổi trả. "
                "Hãy xử lý chứng từ đổi trả trước."
            )

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.service = HoaDonService(HoaDonRepository(db))
        self.username = (getattr(db, "username", "") or "").strip()
        self.employee_role = self._get_employee_role()
        self.can_create = (
            self.username.casefold() == "admin"
            or self.employee_role.casefold() in {"quản lý", "thu ngân"}
        )
        # Hủy hóa đơn chỉ dành cho Admin/Quản lý; Thu ngân chỉ được lập và xem.
        self.is_admin = self.username.casefold() == "admin"
        self.is_manager = self.employee_role.casefold() == "quản lý"
        self.can_cancel = can_cancel_invoices(self.username, self.employee_role)
        self._build_ui()
        self.load_invoices()

    def _get_employee_role(self):
        try:
            return self.service.get_employee_role(self.username)
        except Exception:
            return ""

    def _build_ui(self):
        """Tạo bộ lọc, bảng hóa đơn và các nút thao tác theo quyền."""
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(12)

        top = QHBoxLayout()
        title = QLabel("QUẢN LÝ HÓA ĐƠN")
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        top.addWidget(title)
        top.addStretch()

        self.create_button = QPushButton("+ Tạo hóa đơn")
        self.create_button.setProperty("buttonRole", "primary")
        self.create_button.setObjectName("primaryButton")
        self.create_button.setVisible(self.can_create)
        self.create_button.clicked.connect(self.open_create_invoice)
        top.addWidget(self.create_button)

        refresh_button = QPushButton("Làm mới")
        refresh_button.clicked.connect(self.load_invoices)
        top.addWidget(refresh_button)
        root.addLayout(top)

        # Bộ lọc tương tự trang Phiếu nhập: từ khóa + khoảng ngày.
        filters = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Tìm mã hóa đơn, nhân viên, ca, khuyến mãi hoặc sản phẩm..."
        )
        self.search_input.returnPressed.connect(self.load_invoices)

        today = QDate.currentDate()
        self.from_date = QDateEdit()
        configure_date_edit_calendar(self.from_date)
        self.from_date.setDisplayFormat("dd/MM/yyyy")
        self.from_date.setDate(QDate(today.year(), today.month(), 1))

        self.to_date = QDateEdit()
        configure_date_edit_calendar(self.to_date)
        self.to_date.setDisplayFormat("dd/MM/yyyy")
        self.to_date.setDate(QDate.currentDate())

        # Bộ lọc nhanh theo các khoảng thời gian thường dùng.
        self._updating_quick_date = False
        self.quick_date_filter = QComboBox()
        self.quick_date_filter.addItem("Tùy chỉnh", "custom")
        self.quick_date_filter.addItem("Hôm nay", "today")
        self.quick_date_filter.addItem("Hôm qua", "yesterday")
        self.quick_date_filter.addItem("7 ngày qua", "last_7_days")
        self.quick_date_filter.addItem("30 ngày qua", "last_30_days")
        self.quick_date_filter.addItem("Tuần này", "this_week")
        self.quick_date_filter.addItem("Tháng này", "this_month")
        self.quick_date_filter.addItem("Tháng trước", "last_month")
        self.quick_date_filter.addItem("Năm nay", "this_year")
        self.quick_date_filter.addItem("Toàn bộ", "all")
        self.quick_date_filter.setCurrentIndex(6)  # Mặc định: tháng này
        self.quick_date_filter.setMinimumWidth(125)
        self.quick_date_filter.setToolTip(
            "Chọn khoảng thời gian để lọc hóa đơn ngay lập tức."
        )
        self.quick_date_filter.currentIndexChanged.connect(
            self.apply_quick_date_filter
        )
        self.from_date.dateChanged.connect(self._on_manual_date_change)
        self.to_date.dateChanged.connect(self._on_manual_date_change)

        search_button = QPushButton("Tìm kiếm")
        search_button.clicked.connect(self.load_invoices)
        clear_button = QPushButton("Xóa lọc")
        clear_button.clicked.connect(self.clear_search)

        filters.addWidget(self.search_input, 2)
        filters.addWidget(QLabel("Lọc nhanh:"))
        filters.addWidget(self.quick_date_filter)
        filters.addWidget(QLabel("Từ ngày:"))
        filters.addWidget(self.from_date)
        filters.addWidget(QLabel("Đến ngày:"))
        filters.addWidget(self.to_date)
        filters.addWidget(search_button)
        filters.addWidget(clear_button)
        root.addLayout(filters)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels([
            "Mã hóa đơn", "Ngày lập", "Nhân viên", "Mã ca",
            "Số ca", "Tổng thanh toán", "Tiền khách đưa", "Trạng thái"
        ])

        prepare_sortable_table(
            self.table,
            default_column=1,
            default_order=Qt.SortOrder.DescendingOrder
        )

        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        connect_detail_cell(self.table, self.open_invoice_detail)
        reference_callbacks = {3: self.open_shift_reference}
        if self.is_admin:
            reference_callbacks[2] = self.open_employee_reference
        connect_detail_cells(self.table, reference_callbacks)
        self.table.itemSelectionChanged.connect(self.update_action_buttons)
        root.addWidget(self.table, 1)

        self.total_label = QLabel("Tổng số hóa đơn: 0")
        root.addWidget(self.total_label)


    def _on_manual_date_change(self, _date):
        """Đánh dấu khoảng ngày là tùy chỉnh khi người dùng sửa lịch thủ công."""
        if self._updating_quick_date:
            return
        self.quick_date_filter.setCurrentIndex(0)

    def apply_quick_date_filter(self, _index=None):
        """Áp dụng nhanh một khoảng ngày và tải lại danh sách hóa đơn."""
        preset = self.quick_date_filter.currentData()
        if preset == "custom":
            return

        today = QDate.currentDate()
        if preset == "today":
            start_date = end_date = today
        elif preset == "yesterday":
            start_date = end_date = today.addDays(-1)
        elif preset == "last_7_days":
            start_date, end_date = today.addDays(-6), today
        elif preset == "last_30_days":
            start_date, end_date = today.addDays(-29), today
        elif preset == "this_week":
            start_date, end_date = today.addDays(1 - today.dayOfWeek()), today
        elif preset == "this_month":
            start_date, end_date = QDate(today.year(), today.month(), 1), today
        elif preset == "last_month":
            end_date = QDate(today.year(), today.month(), 1).addDays(-1)
            start_date = QDate(end_date.year(), end_date.month(), 1)
        elif preset == "this_year":
            start_date, end_date = QDate(today.year(), 1, 1), today
        elif preset == "all":
            start_date, end_date = QDate(1753, 1, 1), today
        else:
            return

        self._updating_quick_date = True
        try:
            self.from_date.setDate(start_date)
            self.to_date.setDate(end_date)
        finally:
            self._updating_quick_date = False

        self.load_invoices()

    def clear_search(self):
        """Xóa từ khóa và hiển thị toàn bộ hóa đơn."""
        self.search_input.clear()
        all_index = self.quick_date_filter.findData("all")
        if all_index == self.quick_date_filter.currentIndex():
            self.apply_quick_date_filter()
        else:
            self.quick_date_filter.setCurrentIndex(all_index)

    def load_invoices(self):
        if self.from_date.date() > self.to_date.date():
            QMessageBox.warning(
                self, "Khoảng ngày không hợp lệ",
                "Ngày bắt đầu không được lớn hơn ngày kết thúc."
            )
            return
        try:
            rows = self.service.list_invoices(
                self.from_date.date().toString("yyyy-MM-dd"),
                self.to_date.date().toString("yyyy-MM-dd"),
                self.search_input.text().strip(),
            )
            self.total_label.setText(f"Tổng số hóa đơn: {len(rows)}")
            self.table.setRowCount(0)

            def append_row(i, row):
                self.table.insertRow(i)
                values = [
                    row[0], date_text(row[1]),
                    f"{row[3] or ''} ({row[2] or ''})",
                    row[4], row[5], money(row[7]), money(row[6]),
                    "Đã hủy" if row[8] == 0 else (
                        "Đã thanh toán" if row[8] == 1 else "Không xác định"
                    ),
                ]
                for col, value in enumerate(values):
                    item = QTableWidgetItem(str(value or ""))
                    if col == 0:
                        style_link_item(item, "Nhấn để xem chi tiết hóa đơn.")
                    elif col == 2 and row[2]:
                        item.setData(Qt.ItemDataRole.UserRole, str(row[2]).strip())
                        if self.is_admin:
                            style_link_item(item, "Nhấn để xem hồ sơ nhân viên.")
                    elif col == 3 and row[4] is not None:
                        item.setData(Qt.ItemDataRole.UserRole, int(row[4]))
                        if self._can_open_shift_reference(row[4]):
                            style_link_item(item, "Nhấn để xem chi tiết ca làm việc.")
                    self.table.setItem(i, col, item)

            def on_finished():
                self.update_action_buttons()

            populate_table_in_batches(
                self.table, rows, append_row, batch_size=50,
                on_finished=on_finished,
            )
        except Exception as error:
            QMessageBox.critical(self, "Lỗi tải hóa đơn", str(error))

    def _can_open_shift_reference(self, shift_id):
        if shift_id is None:
            return False
        if self.is_admin or self.is_manager:
            return True
        if not hasattr(self, "_accessible_shift_ids"):
            try:
                from core.ca_lam_viec.repository import CaLamViecRepository

                rows = CaLamViecRepository(self.db).list_employee_shifts(
                    self.username,
                    is_accountant=(self.employee_role.casefold() == "kế toán"),
                )
                self._accessible_shift_ids = {int(row[0]) for row in rows}
            except Exception:
                self._accessible_shift_ids = set()
        try:
            return int(shift_id) in self._accessible_shift_ids
        except (TypeError, ValueError):
            return False

    def open_employee_reference(self, row, _column=2):
        if not self.is_admin:
            return
        item = self.table.item(row, 2)
        if item is not None:
            open_employee_detail(
                self.db, item.data(Qt.ItemDataRole.UserRole), self
            )

    def open_shift_reference(self, row, _column=3):
        item = self.table.item(row, 3)
        if item is None or not self._can_open_shift_reference(
            item.data(Qt.ItemDataRole.UserRole)
        ):
            return
        if item is not None:
            open_shift_detail(
                self.db, item.data(Qt.ItemDataRole.UserRole), self
            )

    def update_action_buttons(self):
        """Chỉ Admin/Quản lý được hủy hóa đơn đang có hiệu lực."""
        row = self.table.currentRow()
        self._selected_can_cancel = False
        if not self.can_cancel or row < 0:
            return

        status_item = self.table.item(row, 7)
        invoice_item = self.table.item(row, 0)
        is_active = (
            status_item is not None
            and status_item.text() == "Đã thanh toán"
        )
        invoice_code = invoice_item.text().strip() if invoice_item else ""
        self._selected_can_cancel = bool(is_active and invoice_code)

    def cancel_selected_invoice(self):
        if not self.can_cancel:
            QMessageBox.warning(self, "Không có quyền", "Tài khoản của bạn không có quyền hủy hóa đơn.")
            return
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Chưa chọn hóa đơn", "Vui lòng chọn hóa đơn cần hủy.")
            return
        item = self.table.item(row, 0)
        status = self.table.item(row, 7)
        if item is None or status is None:
            return
        invoice_code = item.text().strip()
        if status.text() != "Đã thanh toán":
            QMessageBox.information(self, "Không thể hủy", "Hóa đơn đã bị hủy hoặc không có trạng thái hợp lệ.")
            self.update_action_buttons()
            return
        answer = QMessageBox.question(
            self, "Xác nhận hủy hóa đơn",
            f"Bạn có chắc chắn muốn hủy hóa đơn {invoice_code}?\n\n"
            "Toàn bộ số lượng sản phẩm sẽ được hoàn lại kho. "
            "Sản phẩm đã xóa mềm (nếu có) sẽ được khôi phục về trạng thái hoạt động. "
            "Hóa đơn đã phát sinh đổi trả không thể hủy.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.service.cancel_invoice(
                invoice_code, self.username, self.employee_role,
                is_admin=self.is_admin,
            )
            QMessageBox.information(
                self, "Hủy hóa đơn thành công",
                f"Đã hủy hóa đơn {invoice_code} và hoàn toàn bộ sản phẩm về kho. "
                "Sản phẩm đã xóa mềm được khôi phục trạng thái hoạt động."
            )
            self.load_invoices()
        except Exception as error:
            QMessageBox.critical(
                self, "Không thể hủy hóa đơn",
                f"{error}\n\nKhông có thay đổi nào được lưu; tồn kho và trạng thái hóa đơn đã được hoàn tác."
            )
            self.load_invoices()

    def open_selected_invoice(self):
        """Mở hóa đơn đang được chọn trong danh sách."""
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(
                self, "Thông báo", "Vui lòng chọn hóa đơn."
            )
            return
        item = self.table.item(row, 0)
        if item:
            self.open_invoice_detail(row, 0)

    def open_invoice_detail(self, row, column):
        """Hiển thị cửa sổ chi tiết hóa đơn và nội dung in."""
        item = self.table.item(row, 0)
        if item is None:
            return

        invoice_code = item.text()
        try:
            self.update_action_buttons()
            dialog = InvoiceDetailDialog(
                self.db,
                invoice_code,
                self,
                on_cancel=self.cancel_selected_invoice if self._selected_can_cancel else None,
            )
            dialog.exec()
            self.load_invoices()
        except Exception as error:
            QMessageBox.critical(
                self, "Lỗi xem hóa đơn", str(error)
            )

    def open_create_invoice(self):
        """Mở hộp thoại lập hóa đơn mới."""
        if not self.can_create:
            QMessageBox.warning(
                self, "Từ chối truy cập",
                "Tài khoản không có quyền lập hóa đơn."
            )
            return

        try:
            dialog = CreateInvoiceDialog(self.db, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.load_invoices()
                if dialog.saved_invoice_code:
                    ask = QMessageBox.question(
                        self,
                        "In hóa đơn",
                        f"Đã tạo hóa đơn {dialog.saved_invoice_code}. "
                        "Bạn có muốn in ngay không?",
                        QMessageBox.StandardButton.Yes |
                        QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes
                    )
                    if ask == QMessageBox.StandardButton.Yes:
                        try:
                            detail = InvoiceDetailDialog(
                                self.db, dialog.saved_invoice_code, self
                            )
                            detail.print_invoice()
                        except Exception as error:
                            QMessageBox.critical(
                                self, "Lỗi in hóa đơn", str(error)
                            )
        except Exception as error:
            QMessageBox.critical(
                self, "Không thể lập hóa đơn", str(error)
            )




