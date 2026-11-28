"""ImportDetailDialog: thành phần giao diện nghiệp vụ phiếu nhập."""

from html import escape
from PySide6.QtCore import (
    Qt,
    QMarginsF,
)
from PySide6.QtGui import (
    QTextDocument,
    QPageSize,
    QPageLayout,
)
from PySide6.QtPrintSupport import (
    QPrinter,
    QPrintDialog,
)
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QTableWidget,
    QHeaderView,
    QAbstractItemView,
    QGroupBox,
    QMessageBox,
)
from ui.table_links import (
    connect_detail_cell, style_link_item,
    open_product_detail as show_product_detail,
    open_supplier_detail, open_employee_detail,
)
from ui.table_sort import (
    SortableTableWidgetItem as QTableWidgetItem,
    prepare_sortable_table,
)
from .dung_chung import Decimal, money, as_decimal, date_text
from core.phieu_nhap.repository import PhieuNhapRepository
from core.phieu_nhap.service import PhieuNhapService


class ImportDetailDialog(QDialog):
    """Hiển thị thông tin chung, hàng hóa và nội dung in của phiếu nhập."""
    """Chi tiết và in phiếu nhập khổ A4."""

    def __init__(
        self, db, import_code, parent=None, on_cancel=None, can_edit=False
    ):
        super().__init__(parent)
        self.db = db
        self.service = PhieuNhapService(PhieuNhapRepository(db))
        self.import_code = import_code
        self.on_cancel = on_cancel
        self.can_edit = bool(can_edit)
        self.username = (getattr(db, "username", "") or "").strip()
        self.is_admin = self.username.casefold() == "admin"
        self.has_later_stock_movement = False
        self.header = None
        self.items = []
        self._load_import()
        self.setWindowTitle(f"Chi tiết phiếu nhập {import_code}")
        self.resize(900, 650)
        self._build_ui()

    def _load_import(self):
        data = self.service.get_import_detail(
            self.import_code, self.username, self.is_admin
        )
        self.header = data["header"]
        self.has_later_stock_movement = bool(
            self.header.get("has_later_stock_movement")
        )
        self.header["total"] = as_decimal(self.header.get("total"))
        self.header["status"] = int(self.header.get("status") or 0)
        for detail in data["items"]:
            quantity = int(detail.get("quantity") or 0)
            price = as_decimal(detail.get("price"))
            self.items.append({
                "masp": detail.get("masp"),
                "tensp": detail.get("tensp") or "",
                "dvt": detail.get("dvt") or "",
                "quantity": quantity,
                "price": price,
                "vat": as_decimal(detail.get("vat")),
                "amount": price * quantity,
            })

    def _build_ui(self):
        root = QVBoxLayout(self)
        title = QLabel("CHI TIẾT PHIẾU NHẬP")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        root.addWidget(title)

        info = QGroupBox("Thông tin phiếu nhập")
        form = QFormLayout(info)
        h = self.header
        status_text = "Đã hủy" if h["status"] == 0 else "Có hiệu lực"
        form.addRow("Mã phiếu nhập:", QLabel(str(h["mapn"])))
        form.addRow("Ngày nhập:", QLabel(date_text(h["ngaynhap"])))
        form.addRow("Loại phiếu:", QLabel(str(h["loai"] or "")))
        supplier_link = QPushButton(
            f"{h['tenncc'] or ''} ({h['mancc'] or ''})"
        )
        self._style_reference_link(supplier_link, "Nhấn để xem chi tiết nhà cung cấp.")
        supplier_link.clicked.connect(
            lambda: open_supplier_detail(self.db, h["mancc"], self)
        )
        form.addRow("Nhà cung cấp:", supplier_link)
        form.addRow("Số HĐ nhà cung cấp:", QLabel(str(h["shdncc"] or "Không có")))
        employee_link = QPushButton(
            f"{h['tennv'] or ''} ({h['manv'] or ''})"
        )
        self._style_reference_link(employee_link, "Nhấn để xem hồ sơ nhân viên.")
        employee_link.clicked.connect(
            lambda: open_employee_detail(self.db, h["manv"], self)
        )
        form.addRow("Nhân viên lập:", employee_link)
        form.addRow("Trạng thái:", QLabel(status_text))
        root.addWidget(info)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "Mã SP", "Tên sản phẩm", "ĐVT", "Số lượng",
            "Đơn giá (đã gồm VAT)", "VAT (%)", "Thành tiền"
        ])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        for index, item in enumerate(self.items):
            self.table.insertRow(index)
            values = [
                item["masp"], item["tensp"], item["dvt"],
                item["quantity"], money(item["price"]),
                money(item["vat"]), money(item["amount"])
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value or ""))
                if column == 0:
                    style_link_item(cell, "Nhấn để xem chi tiết sản phẩm.")
                self.table.setItem(index, column, cell)
        connect_detail_cell(self.table, self.open_product_detail)
        prepare_sortable_table(self.table)
        root.addWidget(self.table, 1)

        total = sum((item["amount"] for item in self.items), Decimal("0.00"))
        total_label = QLabel(money(total))
        total_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #16A34A;")
        summary = QGroupBox("Tổng giá trị")
        summary_form = QFormLayout(summary)
        summary_form.addRow("Tổng tiền hàng (đã gồm VAT):", total_label)
        root.addWidget(summary)

        buttons = QHBoxLayout()
        buttons.addStretch()
        if self.can_edit and self.header["status"] == 1:
            self.edit_button = QPushButton("Chỉnh sửa")
            self.edit_button.clicked.connect(self.edit_import)
            buttons.addWidget(self.edit_button)
        if self.on_cancel is not None and self.header["status"] == 1:
            cancel_button = QPushButton("Hủy phiếu nhập")
            cancel_button.setObjectName("dangerButton")
            cancel_button.clicked.connect(self.cancel_import)
            buttons.addWidget(cancel_button)

        print_button = QPushButton("In phiếu nhập")
        print_button.clicked.connect(self.print_import)
        close_button = QPushButton("Đóng")
        close_button.clicked.connect(self.reject)
        buttons.addWidget(print_button)
        buttons.addWidget(close_button)
        root.addLayout(buttons)

    @staticmethod
    def _style_reference_link(button, tooltip):
        button.setFlat(True)
        button.setToolTip(tooltip)
        button.setStyleSheet(
            "QPushButton { color: #3B82F6; text-decoration: underline; text-align: left; padding: 0; }"
            "QPushButton:hover { color: #2563EB; }"
        )

    def open_product_detail(self, row, _column=0):
        """Mở thông tin sản phẩm từ mã trong chi tiết phiếu nhập."""
        item = self.table.item(row, 0)
        if item is not None:
            show_product_detail(self.db, item.text(), self)

    def edit_import(self):
        """Mở biểu mẫu chỉnh sửa riêng từ cửa sổ chi tiết phiếu nhập."""
        if not self.can_edit or self.header["status"] != 1:
            return
        from .tao_bieu_mau import EditImportDialog

        try:
            # Đọc lại dữ liệu và lịch sử kho ngay trước khi mở biểu mẫu sửa.
            import_data = self.service.get_import_detail(
                self.import_code, self.username, self.is_admin
            )
            if int(import_data["header"].get("status") or 0) != 1:
                QMessageBox.warning(
                    self, "Không thể chỉnh sửa",
                    "Phiếu nhập đã bị hủy nên không thể chỉnh sửa."
                )
                return
            has_later = bool(
                import_data["header"].get("has_later_stock_movement")
            )
            editor = EditImportDialog(
                self.db,
                import_data,
                self,
                allow_edit_details=not has_later,
            )
            editor.exec()
            if getattr(editor, "saved_changes", False):
                self.accept()
        except (ValueError, LookupError, PermissionError) as error:
            QMessageBox.warning(self, "Không thể chỉnh sửa phiếu nhập", str(error))
        except Exception as error:
            QMessageBox.critical(
                self, "Lỗi chỉnh sửa phiếu nhập", str(error)
            )

    def cancel_import(self):
        """Gọi quy trình hủy phiếu nhập có kiểm tra quyền và cập nhật tồn kho."""
        if self.on_cancel is None:
            return
        callback = self.on_cancel
        self.accept()
        callback()

    def _build_print_html(self):
        h = self.header
        total = sum((item["amount"] for item in self.items), Decimal("0.00"))
        status = "ĐÃ HỦY" if h["status"] == 0 else "CÓ HIỆU LỰC"
        item_rows = []
        for index, item in enumerate(self.items, 1):
            item_rows.append(
                "<tr>"
                f"<td>{index}</td>"
                f"<td>{escape(str(item['masp'] or ''))}</td>"
                f"<td>{escape(str(item['tensp'] or ''))}</td>"
                f"<td class='right'>{item['quantity']}</td>"
                f"<td class='right'>{money(item['price'])}</td>"
                f"<td class='right'>{money(item['vat'])}%</td>"
                f"<td class='right'>{money(item['amount'])}</td>"
                "</tr>"
            )
        rows_html = "".join(item_rows) or "<tr><td colspan='7'>Không có chi tiết</td></tr>"
        return f"""
        <!DOCTYPE html><html><head><meta charset='utf-8'>
        <style>
          body {{ font-family: Arial, sans-serif; color: #111; font-size: 10pt; }}
          h1 {{ text-align: center; font-size: 20pt; margin-bottom: 2px; }}
          h2 {{ text-align: center; font-size: 14pt; margin-top: 8px; }}
          .center {{ text-align: center; }}
          .meta {{ line-height: 1.55; margin: 18px 0; }}
          table {{ width: 100%; border-collapse: collapse; margin-top: 14px; }}
          th, td {{ border: 1px solid #555; padding: 6px; }}
          th {{ background: #eee; }}
          .right {{ text-align: right; }}
          .total {{ text-align: right; font-weight: bold; font-size: 13pt; margin-top: 14px; }}
          .sign {{ margin-top: 55px; display: flex; justify-content: space-between; }}
        </style></head><body>
          <h1>HỆ THỐNG QUẢN LÝ NHÀ SÁCH</h1>
          <h2>PHIẾU NHẬP KHO</h2>
          <div class='meta'>
            <b>Mã phiếu:</b> {escape(str(h['mapn']))}<br>
            <b>Ngày nhập:</b> {escape(date_text(h['ngaynhap']))}<br>
            <b>Loại phiếu:</b> {escape(str(h['loai'] or ''))}<br>
            <b>Nhà cung cấp:</b> {escape(str(h['tenncc'] or ''))} ({escape(str(h['mancc'] or ''))})<br>
            <b>Địa chỉ NCC:</b> {escape(str(h['diachi'] or ''))}<br>
            <b>MST:</b> {escape(str(h['mst'] or ''))}<br>
            <b>Số HĐ NCC:</b> {escape(str(h['shdncc'] or 'Không có'))}<br>
            <b>Nhân viên lập:</b> {escape(str(h['tennv'] or ''))} ({escape(str(h['manv'] or ''))})<br>
            <b>Trạng thái:</b> {status}
          </div>
          <p><b>CHI TIẾT SẢN PHẨM</b> — Đơn giá đã bao gồm VAT.</p>
          <table><thead><tr><th>STT</th><th>Mã SP</th><th>Sản phẩm</th><th>SL</th><th>Đơn giá</th><th>VAT</th><th>Thành tiền</th></tr></thead>
          <tbody>{rows_html}</tbody></table>
          <p class='total'>TỔNG GIÁ TRỊ: {money(total)} đồng</p>
          <div class='sign'><span>Người giao hàng</span><span>Người nhận hàng</span><span>Người lập phiếu</span></div>
        </body></html>
        """

    def print_import(self):
        document = QTextDocument()
        document.setHtml(self._build_print_html())
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter)
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle("In phiếu nhập")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        document.print_(printer)





