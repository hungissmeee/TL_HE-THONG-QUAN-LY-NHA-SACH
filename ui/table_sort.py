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

    # Đánh dấu đây là bảng được cấu hình sắp xếp. Trạng thái này vẫn được giữ
    # sau mỗi lần lọc, kể cả khi một lượt nạp dữ liệu trước đó bị hủy giữa chừng.
    table._sortable_table_configured = True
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
    """Tạm dừng sắp xếp chỉ trong lúc thêm một lô dữ liệu."""

    if hasattr(table, "_sort_restore_state"):
        return

    header = table.horizontalHeader()
    configured = bool(getattr(table, "_sortable_table_configured", False))

    table._sort_restore_state = {
        # Nếu bảng đã được cấu hình sort thì luôn khôi phục nó về trạng thái bật.
        # Điều này tránh việc một lần nạp bị hủy để lại bảng ở trạng thái tắt.
        "enabled": table.isSortingEnabled() or configured,
        "column": header.sortIndicatorSection(),
        "order": header.sortIndicatorOrder(),
    }

    table.setSortingEnabled(False)


def resume_table_sorting(table: QTableWidget):
    """Khôi phục khả năng bấm tiêu đề và chỉ báo sắp xếp sau khi thêm dữ liệu."""

    state = getattr(table, "_sort_restore_state", None)
    if state is None:
        return

    del table._sort_restore_state

    header = table.horizontalHeader()
    column = state["column"]
    order = state["order"]
    should_enable = (
        state["enabled"]
        or bool(getattr(table, "_sortable_table_configured", False))
    )

    if not should_enable:
        return

    # setSortingEnabled(False) có thể làm mất trạng thái tương tác/hiển thị
    # của header trên một số vòng đời cập nhật bảng. Khôi phục tường minh.
    header.setSectionsClickable(True)
    header.setSortIndicatorShown(True)
    table.setSortingEnabled(True)

    if 0 <= column < table.columnCount():
        header.setSortIndicator(column, order)
        table.sortItems(column, order)


def populate_table_in_batches(
    table,
    rows,
    append_row,
    batch_size=50,
    on_finished=None,
):
    """Nạp dữ liệu theo lô, vẫn giữ sort hoạt động giữa các lần nạp."""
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

        # Nếu lượt tải cũ bị thay thế khi đang tạm dừng sort, phải khôi phục
        # trước khi bắt đầu lượt lọc mới.
        resume_table_sorting(table)

    data = list(rows or [])
    # Lưu trạng thái ngay cả khi kết quả lọc rỗng; nếu không, finish() có thể
    # không có trạng thái để khôi phục sort sau một lần tải trước đó bị dừng.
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
        """Nạp nốt dữ liệu để sort áp dụng cho toàn bộ kết quả."""
        if state["finished"] or state["cancelled"]:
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

        # Chỉ tắt sort trong khoảng thời gian thực sự thêm dòng.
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

        # Mở lại sort ngay sau mỗi lô, không chờ người dùng tải hết dữ liệu.
        resume_table_sorting(table)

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
    # Không tắt sort ở đây. Bảng vẫn giữ header sort có thể bấm cho đến
    # khi timer bắt đầu thêm lô dữ liệu đầu tiên.
    timer.start(0)



class PagedTableController:
    """Phân trang và sắp xếp QTableWidget bằng truy vấn từ máy chủ SQL."""

    def __init__(
        self,
        table,
        fetch_page,
        append_row,
        sort_columns,
        default_column=0,
        default_order=Qt.SortOrder.AscendingOrder,
        page_size=50,
        on_total_changed=None,
        on_page_loaded=None,
        on_error=None,
    ):
        self.table = table
        self.fetch_page = fetch_page
        self.append_row = append_row
        self.sort_columns = dict(sort_columns or {})
        self.page_size = max(1, min(int(page_size), 200))
        self.on_total_changed = on_total_changed
        self.on_page_loaded = on_page_loaded
        self.on_error = on_error

        if not self.sort_columns:
            raise ValueError("PagedTableController cần ít nhất một cột sắp xếp.")
        if default_column not in self.sort_columns:
            raise ValueError("Cột sắp xếp mặc định không có trong sort_columns.")

        self.sort_column = int(default_column)
        self.sort_order = (
            "DESC"
            if default_order == Qt.SortOrder.DescendingOrder
            else "ASC"
        )
        self.loaded_rows = 0
        self.page_cursor = None
        self.total_rows = None
        self.has_more = False
        self.loading = False

        self.table.setSortingEnabled(False)
        header = self.table.horizontalHeader()
        header.setSectionsClickable(True)
        # Dùng mũi tên ngay trong nhãn cột để trạng thái sắp xếp luôn nhìn thấy,
        # kể cả khi QTableWidget phải tắt sorting nội bộ để giữ thứ tự keyset.
        self._base_header_labels = []
        for column in range(self.table.columnCount()):
            item = self.table.horizontalHeaderItem(column)
            self._base_header_labels.append(
                item.text() if item is not None else str(
                    self.table.model().headerData(
                        column, Qt.Orientation.Horizontal
                    ) or ""
                )
            )
        header.setSortIndicatorShown(False)
        header.sectionClicked.connect(self._on_header_clicked)
        self._sync_sort_indicator()

        self._prefetch_timer = QTimer(self.table)
        self._prefetch_timer.setSingleShot(True)
        self._prefetch_timer.timeout.connect(self._maybe_prefetch)
        self.table.verticalScrollBar().valueChanged.connect(
            self._on_scroll_changed
        )

    def _qt_sort_order(self):
        return (
            Qt.SortOrder.DescendingOrder
            if self.sort_order == "DESC"
            else Qt.SortOrder.AscendingOrder
        )

    def _sync_sort_indicator(self):
        """Đánh dấu rõ cột sort và chiều sort ngay trên nhãn tiêu đề."""
        header = self.table.horizontalHeader()
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(False)

        arrow = "▴" if self.sort_order == "ASC" else "▾"
        for column, label in enumerate(self._base_header_labels):
            item = self.table.horizontalHeaderItem(column)
            if item is None:
                continue
            suffix = f"  {arrow}" if column == self.sort_column else ""
            item.setText(f"{label}{suffix}")

        header.viewport().update()
        self.table.viewport().update()

    def _on_header_clicked(self, column):
        if column not in self.sort_columns:
            return

        if column == self.sort_column:
            self.sort_order = "ASC" if self.sort_order == "DESC" else "DESC"
        else:
            self.sort_column = column
            self.sort_order = "ASC"

        self._sync_sort_indicator()
        # Cập nhật lần nữa sau khi Qt kết thúc xử lý sự kiện click của header.
        QTimer.singleShot(0, self._sync_sort_indicator)
        self.reload()

    def reload(self):
        """Đặt lại về trang đầu, giữ nguyên cột và chiều sắp xếp hiện tại."""
        self._prefetch_timer.stop()
        self.loading = False
        self.loaded_rows = 0
        self.page_cursor = None
        self.total_rows = None
        self.has_more = True
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self._sync_sort_indicator()
        self._load_next_page()

    def _load_next_page(self):
        if self.loading or not self.has_more:
            return

        self.loading = True
        try:
            sort_by = self.sort_columns[self.sort_column]
            rows, total, next_cursor, has_more = self.fetch_page(
                self.page_cursor,
                self.page_size,
                sort_by,
                self.sort_order,
            )
            rows = list(rows or [])
            if total is not None:
                self.total_rows = max(0, int(total))
                if self.on_total_changed is not None:
                    self.on_total_changed(self.total_rows)

            for row in rows:
                self.append_row(self.loaded_rows, row)
                self.loaded_rows += 1

            self.page_cursor = next_cursor
            self.has_more = bool(rows) and bool(has_more) and next_cursor is not None


            if self.on_page_loaded is not None:
                self.on_page_loaded()
        except Exception as error:
            self.has_more = False
            if self.on_error is not None:
                self.on_error(error)
            else:
                raise
        finally:
            self.loading = False

        # Nạp tiếp nếu bảng chưa đủ dòng để tạo vùng cuộn, hoặc người dùng
        # đang ở gần cuối. Timer tránh gọi lồng trực tiếp trong lúc Qt cập nhật.
        if self.has_more:
            self._prefetch_timer.start(0)

    def _on_scroll_changed(self, value):
        if not self.has_more or self.loading:
            return
        scrollbar = self.table.verticalScrollBar()
        if value >= scrollbar.maximum() - 4:
            if not self._prefetch_timer.isActive():
                self._prefetch_timer.start(0)

    def _maybe_prefetch(self):
        if not self.has_more or self.loading:
            return
        scrollbar = self.table.verticalScrollBar()
        if (
            scrollbar.maximum() <= 4
            or scrollbar.value() >= scrollbar.maximum() - 4
        ):
            self._load_next_page()
