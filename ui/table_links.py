"""Tiện ích hiển thị và xử lý mã định danh có thể mở chi tiết."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QMessageBox

from ui.permissions import can_view_reference, current_employee_role


LINK_COLOR = QColor("#3B82F6")
LINK_COLOR_HEX = "#3B82F6"


def style_link_item(item, tooltip="Nhấn vào mã để xem chi tiết."):
    """Định dạng một ô mã như liên kết có thể nhấn."""
    font = item.font()
    font.setUnderline(True)
    item.setFont(font)
    item.setForeground(LINK_COLOR)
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
            f"color: {LINK_COLOR_HEX}; background: transparent; "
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


def make_authorized_label(
    db, page_key, text, callback, tooltip="Nhấn để xem chi tiết.",
    record_id=None,
):
    """Chỉ hiển thị liên kết khi người dùng có quyền xem trang đích."""
    if can_view_reference(db, page_key, record_id):
        return make_clickable_label(text, callback, tooltip)
    label = QLabel("" if text is None else str(text))
    label.setWordWrap(True)
    return label


def _deny_reference(parent, page_title):
    QMessageBox.warning(
        parent, "Không có quyền xem",
        f"Tài khoản hiện tại không có quyền truy cập {page_title}.",
    )


def connect_detail_cell(table, callback, column=0):
    """Mở mã chính bằng một lần nhấn; nhấp đúp vùng thường vẫn mở chi tiết."""
    def handle_double_click(row, clicked_column):
        if clicked_column == column:
            return
        item = table.item(row, clicked_column)
        # Nếu ô đã được gắn liên kết riêng, không mở nhầm chứng từ chứa nó.
        if item is not None and item.font().underline():
            return
        callback(row, clicked_column)

    table.cellClicked.connect(
        lambda row, clicked_column: (
            callback(row, clicked_column) if clicked_column == column else None
        )
    )
    table.cellDoubleClicked.connect(handle_double_click)


def connect_detail_cells(table, callbacks):
    """Mở các bản ghi liên quan khi nhấn vào từng cột mã đã chỉ định."""
    column_callbacks = {
        int(column): callback
        for column, callback in dict(callbacks or {}).items()
        if callable(callback)
    }

    def handle_click(row, column):
        callback = column_callbacks.get(column)
        if callback is not None:
            callback(row, column)

    table.cellClicked.connect(handle_click)


def open_product_detail(db, product_code, parent=None):
    """Mở popup sản phẩm ở chế độ chỉ xem từ một mã sản phẩm bất kỳ."""
    from core.san_pham.repository import SanPhamRepository
    from core.san_pham.service import SanPhamService
    from ui.san_pham.chi_tiet import ProductDetailDialog
    from PySide6.QtWidgets import QMessageBox

    code = str(product_code or "").strip()
    if not code:
        return
    if not can_view_reference(db, "products"):
        _deny_reference(parent, "sản phẩm")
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
    if not can_view_reference(db, "employees"):
        _deny_reference(parent, "hồ sơ nhân viên")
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
    if not can_view_reference(db, "suppliers"):
        _deny_reference(parent, "nhà cung cấp")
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



def open_shift_detail(db, shift_id, parent=None):
    """Mở chi tiết ca nếu tài khoản được phép xem chính ca đó."""
    from core.ca_lam_viec.repository import CaLamViecRepository
    from core.ca_lam_viec.service import CaLamViecService
    from ui.ca_lam_viec.chi_tiet import ShiftDetailDialog

    if not can_view_reference(db, "shifts", shift_id):
        _deny_reference(parent, "ca làm việc này")
        return

    try:
        service = CaLamViecService(CaLamViecRepository(db))
        shift = service.get_shift_detail(shift_id)
        if shift is None:
            QMessageBox.warning(
                parent, "Không tìm thấy ca làm việc",
                f"Ca làm việc {shift_id} không còn tồn tại.",
            )
            return
        role = current_employee_role(db).strip().casefold()
        is_manager = role in {"quản trị hệ thống", "quản lý"}
        employees = service.get_shift_roster(shift_id) if is_manager else None
        ShiftDetailDialog(
            shift, parent=parent, employees=employees, db=db
        ).exec()
    except Exception as error:
        QMessageBox.critical(
            parent, "Lỗi xem ca làm việc",
            f"Không thể mở chi tiết ca {shift_id}.\\n{error}",
        )


def open_invoice_detail(db, invoice_code, parent=None):
    if not can_view_reference(db, "invoices"):
        _deny_reference(parent, "hóa đơn")
        return
    """Mở hóa đơn gốc ở chế độ chỉ xem từ một mã hóa đơn liên kết."""
    from PySide6.QtWidgets import QMessageBox
    from ui.hoa_don.chi_tiet import InvoiceDetailDialog

    code = str(invoice_code or "").strip()
    if not code:
        return
    try:
        InvoiceDetailDialog(db, code, parent).exec()
    except Exception as error:
        QMessageBox.critical(
            parent, "Lỗi xem hóa đơn",
            f"Không thể mở chi tiết hóa đơn {code}.\\n{error}",
        )





def open_return_detail(db, return_code, parent=None):
    if not can_view_reference(db, "returns"):
        _deny_reference(parent, "phiếu đổi trả")
        return
    """Mở chi tiết phiếu đổi trả từ mã tham chiếu."""
    from PySide6.QtWidgets import QMessageBox
    from ui.doi_tra.chi_tiet import ReturnDetailDialog

    code = str(return_code or "").strip()
    if not code:
        return
    try:
        ReturnDetailDialog(db, code, parent).exec()
    except Exception as error:
        QMessageBox.critical(
            parent, "Lỗi xem phiếu đổi trả",
            f"Không thể mở chi tiết phiếu {code}.\\n{error}",
        )


def open_import_detail(db, import_code, parent=None):
    if not can_view_reference(db, "imports"):
        _deny_reference(parent, "phiếu nhập")
        return
    """Mở phiếu nhập ở chế độ chỉ xem từ mã tham chiếu."""
    from PySide6.QtWidgets import QMessageBox
    from ui.phieu_nhap.chi_tiet import ImportDetailDialog

    code = str(import_code or "").strip()
    if not code:
        return
    try:
        ImportDetailDialog(
            db, code, parent, on_cancel=None, can_edit=False
        ).exec()
    except Exception as error:
        QMessageBox.critical(
            parent, "Lỗi xem phiếu nhập",
            f"Không thể mở chi tiết phiếu nhập {code}.\\n{error}",
        )


def open_promotion_detail(db, promotion_code, parent=None):
    if not can_view_reference(db, "promotions"):
        _deny_reference(parent, "chương trình khuyến mãi")
        return
    """Mở chương trình khuyến mãi ở chế độ chỉ xem từ mã tham chiếu."""
    from PySide6.QtWidgets import QMessageBox
    from core.khuyen_mai.repository import KhuyenMaiRepository
    from core.khuyen_mai.service import KhuyenMaiService
    from ui.khuyen_mai.danh_sach import PromotionDetailDialog

    code = str(promotion_code or "").strip()
    if not code:
        return
    try:
        service = KhuyenMaiService(KhuyenMaiRepository(db))
        promotion = service.get_promotion(code)
        labels = (
            "Mã khuyến mãi:", "Tên chương trình:", "Tỷ lệ giảm:",
            "Thời gian bắt đầu:", "Thời gian kết thúc:", "Trạng thái:",
        )
        values = [
            (label, "" if value is None else str(value))
            for label, value in zip(labels, promotion[:5] + (promotion[6],))
        ]
        PromotionDetailDialog(values, can_manage=False, parent=parent).exec()
    except Exception as error:
        QMessageBox.critical(
            parent, "Lỗi xem khuyến mãi",
            f"Không thể mở chi tiết chương trình {code}.\\n{error}",
        )

