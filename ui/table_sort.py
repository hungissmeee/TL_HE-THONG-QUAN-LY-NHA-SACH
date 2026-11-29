"""Các tiện ích sắp xếp dữ liệu trong QTableWidget theo kiểu dữ liệu phù hợp."""


import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from PySide6.QtCore import QTimer

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
)


SORT_ROLE = Qt.ItemDataRole.UserRole + 100

# Ngưỡng tối thiểu dùng chung để cột không bị ép quá hẹp khi thu nhỏ cửa sổ.
DEFAULT_MIN_SECTION_SIZE = 90


class SortableTableWidgetItem(QTableWidgetItem):
    """Thành phần này phụ trách chức năng SortableTableWidgetItem trong hệ thống."""

    def _sort_key(self):
        explicit_value = self.data(SORT_ROLE)

        if explicit_value is not None:
            return (0, explicit_value)

        text = self.text().strip()

        if not text:
            return (4, "")

        # Sắp xếp ngày tháng
        date_formats = [
            "%d/%m/%Y %H:%M:%S",
            "%d/%m/%Y %H:%M",
            "%d/%m/%Y",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
        ]

        for date_format in date_formats:
            try:
                value = datetime.strptime(text, date_format)
                return (0, value)
            except ValueError:
                pass

        # Sắp xếp giờ
        for time_format in ("%H:%M:%S", "%H:%M"):
            try:
                value = datetime.strptime(text, time_format)
                return (1, value)
            except ValueError:
                pass

        # Sắp xếp số và tiền tệ theo giá trị thật
        number = (
            text.replace("VNĐ", "")
            .replace("VND", "")
            .replace("đ", "")
            .replace("₫", "")
            .replace("%", "")
            .replace(" ", "")
        )

        try:
            if "," in number and "." in number:
                if number.rfind(",") > number.rfind("."):
                    # Ví dụ: 1.250.000,50
                    number = number.replace(".", "").replace(",", ".")
                else:
                    # Ví dụ: 1,250,000.50
                    number = number.replace(",", "")

            elif "," in number:
                number = number.replace(",", ".")

            value = Decimal(number)

            if value.is_finite():
                return (2, value)

        except (InvalidOperation, ValueError):
            pass

        # Sắp xếp văn bản và mã có chứa số tự nhiên
        parts = re.split(r"(\d+)", text.casefold())

        natural_key = tuple(
            (0, int(part)) if part.isdigit()
            else (1, part)
            for part in parts if part
        )

        return (3, natural_key)

    def __lt__(self, other):
        if not isinstance(other, QTableWidgetItem):
            return super().__lt__(other)

        left = self._sort_key()

        if isinstance(other, SortableTableWidgetItem):
            right = other._sort_key()
        else:
            right = (3, other.text().casefold())

        return left < right


def set_table_minimum_section_size(
    table,
    minimum_section_size=DEFAULT_MIN_SECTION_SIZE
):
    """Đặt chiều rộng tối thiểu cho mọi cột của bảng."""
    if minimum_section_size is None:
        return
    table.horizontalHeader().setMinimumSectionSize(
        max(0, int(minimum_section_size))
    )


def prepare_sortable_table(
    table,
    default_column=0,
    default_order=Qt.SortOrder.AscendingOrder,
    minimum_section_size=DEFAULT_MIN_SECTION_SIZE
):
    """Bật sắp xếp và hiển thị mũi tên ở cột mặc định."""

    if table.columnCount() <= 0:
        return

    column = max(0, min(default_column, table.columnCount() - 1))

    header = table.horizontalHeader()
    set_table_minimum_section_size(table, minimum_section_size)
    header.setSectionsClickable(True)
    header.setSortIndicatorShown(True)

    header.setSortIndicator(column, default_order)

    table.setSortingEnabled(True)


def create_table_action_panel(message, parent=None):
    """Tạo vùng thông tin và nút thao tác thống nhất bên dưới bảng dữ liệu."""
    panel = QFrame(parent)
    panel.setObjectName("tableActionPanel")

    layout = QHBoxLayout(panel)
    layout.setContentsMargins(14, 10, 14, 10)
    layout.setSpacing(10)

    hint_label = QLabel(message, panel)
    hint_label.setObjectName("tableActionHint")
    hint_label.setWordWrap(True)
    layout.addWidget(hint_label, 1)

    return panel, layout, hint_label


def pause_table_sorting(table: QTableWidget):
    """Tạm dừng sắp xếp trong lúc thêm một lô dữ liệu vào bảng."""

    if hasattr(table, "_sort_restore_state"):
        return

    header = table.horizontalHeader()

    table._sort_restore_state = {
        "enabled": table.isSortingEnabled(),
        "column": header.sortIndicatorSection(),
        "order": header.sortIndicatorOrder(),
    }

    table.setSortingEnabled(False)


def resume_table_sorting(table: QTableWidget):
    """Khôi phục đúng cột và chiều sắp xếp sau khi thêm dữ liệu."""

    state = getattr(table, "_sort_restore_state", None)

    if state is None:
        return

    del table._sort_restore_state

    if not state["enabled"]:
        return

    column = state["column"]
    order = state["order"]
    header = table.horizontalHeader()

    if 0 <= column < table.columnCount():
        # Đặt chỉ báo trước khi bật lại để tránh sắp xếp nhầm theo cột cũ.
        header.setSortIndicator(column, order)

    table.setSortingEnabled(True)

    if 0 <= column < table.columnCount():
        table.sortItems(column, order)


def populate_table_in_batches(
    table,
    rows,
    append_row,
    batch_size=50,
    on_finished=None,
):
    """Nạp bảng theo lô; cho phép sắp xếp và nạp hết khi người dùng yêu cầu sắp xếp."""
    previous = getattr(table, "_lazy_population_state", None)
    if previous is not None:
        previous["cancelled"] = True
        previous["timer"].stop()
        try:
            table.verticalScrollBar().valueChanged.disconnect(
                previous["scroll_callback"]
            )
        except (RuntimeError, TypeError):
            pass
        try:
            previous["header"].sectionClicked.disconnect(
                previous["header_click_callback"]
            )
        except (RuntimeError, TypeError):
            pass
        previous["timer"].deleteLater()

    data = list(rows or [])
    pause_table_sorting(table)

    state = {
        "index": 0,
        "loading": False,
        "load_all": False,
        "finished": False,
        "cancelled": False,
    }
    timer = QTimer(table)
    timer.setSingleShot(True)
    state["timer"] = timer

    header = table.horizontalHeader()
    state["header"] = header

    def finish():
        if state["finished"] or state["cancelled"]:
            return

        state["finished"] = True
        try:
            table.verticalScrollBar().valueChanged.disconnect(
                state["scroll_callback"]
            )
        except (RuntimeError, TypeError):
            pass
        try:
            header.sectionClicked.disconnect(
                state["header_click_callback"]
            )
        except (RuntimeError, TypeError):
            pass

        if getattr(table, "_lazy_population_state", None) is state:
            delattr(table, "_lazy_population_state")

        timer.stop()
        timer.deleteLater()
        resume_table_sorting(table)

        if on_finished is not None:
            on_finished()

    def request_full_load(_column):
        """Nạp phần dữ liệu còn lại để thao tác sắp xếp áp dụng cho toàn bộ kết quả."""
        if state["finished"] or state["cancelled"]:
            return
        if not table.isSortingEnabled():
            return

        state["load_all"] = True
        if not state["loading"] and not timer.isActive():
            timer.start(0)

    def load_batch():
        if state["finished"] or state["cancelled"] or state["loading"]:
            return

        if state["index"] >= len(data):
            finish()
            return

        # Mỗi lô chỉ tạm tắt sắp xếp trong lúc thêm dòng; giữa các lô,
        # người dùng vẫn có thể bấm tiêu đề để sắp xếp bảng.
        pause_table_sorting(table)
        state["loading"] = True
        end = min(state["index"] + max(1, int(batch_size)), len(data))
        try:
            while state["index"] < end:
                index = state["index"]
                append_row(index, data[index])
                state["index"] += 1
        except Exception:
            finish()
            raise
        finally:
            state["loading"] = False

        if state["index"] >= len(data):
            finish()
            return

        resume_table_sorting(table)

        # Khi người dùng yêu cầu sắp xếp, nạp tiếp tất cả các lô còn lại
        # để kết quả cuối cùng được sắp xếp trên toàn bộ tập dữ liệu.
        if state["load_all"]:
            timer.start(0)
            return

        scrollbar = table.verticalScrollBar()
        if scrollbar.value() >= scrollbar.maximum() - 4:
            timer.start(0)

    def load_when_near_bottom(value):
        if state["finished"] or state["cancelled"] or state["load_all"]:
            return
        scrollbar = table.verticalScrollBar()
        if value >= scrollbar.maximum() - 4 and not timer.isActive():
            timer.start(0)

    state["scroll_callback"] = load_when_near_bottom
    state["header_click_callback"] = request_full_load
    table._lazy_population_state = state

    header.sectionClicked.connect(request_full_load)
    timer.timeout.connect(load_batch)
    table.verticalScrollBar().valueChanged.connect(load_when_near_bottom)
    timer.start(0)
