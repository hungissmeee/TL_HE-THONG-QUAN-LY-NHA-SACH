"""Tiện ích hiển thị và xử lý mã định danh có thể mở chi tiết."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication, QLabel


def style_link_item(item, tooltip="Nhấn vào mã để xem chi tiết."):
    """Định dạng một ô mã như liên kết có thể nhấn."""
    font = item.font()
    font.setUnderline(True)
    item.setFont(font)
    # Dùng đúng màu chữ bình thường của ứng dụng, không dùng màu liên kết.
    item.setForeground(QApplication.palette().color(QPalette.ColorRole.Text))
    item.setToolTip(tooltip)
    return item


class ClickableLabel(QLabel):
    """QLabel gạch chân có thể nhấn, không mang hình thức nút."""

    clicked = Signal()

    def __init__(self, text, callback, tooltip="Nhấn để xem chi tiết."):
        super().__init__("" if text is None else str(text))
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "color: palette(text); background: transparent; "
            "border: none; padding: 0;"
        )
        font = self.font()
        font.setUnderline(True)
        self.setFont(font)
        self.clicked.connect(callback)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


def make_clickable_label(text, callback, tooltip="Nhấn để xem chi tiết."):
    """Tạo QLabel gạch chân có hành động nhấn."""
    return ClickableLabel(text, callback, tooltip)


def connect_detail_cell(table, callback, column=0):
    """Mở chi tiết bằng một lần nhấn ở cột mã; giữ double-click ở cột khác."""
    table.cellClicked.connect(
        lambda row, clicked_column: (
            callback(row, clicked_column) if clicked_column == column else None
        )
    )
    table.cellDoubleClicked.connect(
        lambda row, clicked_column: (
            callback(row, clicked_column) if clicked_column != column else None
        )
    )


def open_product_detail(db, product_code, parent=None):
    """Mở popup sản phẩm ở chế độ chỉ xem từ một mã sản phẩm bất kỳ."""
    from core.san_pham.repository import SanPhamRepository
    from core.san_pham.service import SanPhamService
    from ui.san_pham.chi_tiet import ProductDetailDialog
    from PySide6.QtWidgets import QMessageBox

    code = str(product_code or "").strip()
    if not code:
        return

    try:
        service = SanPhamService(SanPhamRepository(db))
        product = service.get_product_detail(code)
        if product is None:
            QMessageBox.warning(parent, "Không tìm thấy sản phẩm", f"Sản phẩm {code} không còn tồn tại.")
            return
        ProductDetailDialog(
            db, product, parent, can_edit=False, can_delete=False
        ).exec()
    except Exception as error:
        QMessageBox.critical(
            parent, "Lỗi xem sản phẩm",
            f"Không thể mở chi tiết sản phẩm {code}.\\n{error}",
        )


def open_employee_detail(db, employee_code, parent=None):
    """Mở hồ sơ nhân viên ở chế độ chỉ xem từ một mã nhân viên."""
    from PySide6.QtWidgets import QMessageBox
    from core.nhan_vien.repository import NhanVienRepository
    from core.nhan_vien.service import NhanVienService
    from ui.nhan_vien.chi_tiet import EmployeeDetailDialog

    code = str(employee_code or "").strip()
    if not code:
        return
    try:
        service = NhanVienService(NhanVienRepository(db))
        employee = service.get_employee(code)
        EmployeeDetailDialog(employee, can_manage=False, parent=parent).exec()
    except Exception as error:
        QMessageBox.critical(
            parent, "Lỗi xem nhân viên",
            f"Không thể mở hồ sơ nhân viên {code}.\\n{error}",
        )


def open_supplier_detail(db, supplier_code, parent=None):
    """Mở hồ sơ nhà cung cấp ở chế độ chỉ xem từ một mã nhà cung cấp."""
    from PySide6.QtWidgets import QMessageBox
    from core.nha_cung_cap.repository import NhaCungCapRepository
    from core.nha_cung_cap.service import NhaCungCapService
    from ui.nha_cung_cap.chi_tiet import SupplierDetailDialog

    code = str(supplier_code or "").strip()
    if not code:
        return
    try:
        service = NhaCungCapService(NhaCungCapRepository(db))
        supplier = service.get_supplier(code)
        if supplier is None:
            QMessageBox.warning(
                parent, "Không tìm thấy nhà cung cấp",
                f"Nhà cung cấp {code} không còn tồn tại.",
            )
            return
        SupplierDetailDialog(supplier, parent, can_manage=False).exec()
    except Exception as error:
        QMessageBox.critical(
            parent, "Lỗi xem nhà cung cấp",
            f"Không thể mở hồ sơ nhà cung cấp {code}.\\n{error}",
        )
