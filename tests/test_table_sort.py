"""Regression tests for cached QTableWidget sorting."""

import os
import unittest
from pathlib import Path

if not (Path(__file__).resolve().parents[1] / "ui").is_dir():
    raise unittest.SkipTest("Desktop UI is absent on the web branch")

from decimal import Decimal

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QTableWidget

from ui.table_sort import (
    SORT_ROLE,
    SortableTableWidgetItem,
    pause_table_sorting,
    prepare_sortable_table,
    resume_table_sorting,
)


_APP = QApplication.instance() or QApplication([])


class CountingSortableItem(SortableTableWidgetItem):
    """Sortable item that counts expensive key calculations."""

    def __init__(self, text=""):
        self.key_calculations = 0
        super().__init__(text)

    def _calculate_sort_key(self):
        self.key_calculations += 1
        return super()._calculate_sort_key()


class SortKeyCacheTests(unittest.TestCase):
    def test_sort_key_is_calculated_once_until_text_changes(self):
        item = CountingSortableItem("1.250.000,50")

        first = item._sort_key()
        second = item._sort_key()

        self.assertEqual(first, second)
        self.assertEqual(item.key_calculations, 1)

        item.setText("2.500.000,75")
        updated = item._sort_key()

        self.assertNotEqual(first, updated)
        self.assertEqual(item.key_calculations, 2)

    def test_sort_role_change_invalidates_cached_key(self):
        item = CountingSortableItem("Giá")

        item._sort_key()
        self.assertEqual(item.key_calculations, 1)

        item.setData(SORT_ROLE, Decimal("125000.50"))
        self.assertEqual(item._sort_key(), (0, Decimal("125000.50")))
        self.assertEqual(item.key_calculations, 2)

        # The role value remains authoritative over the display text.
        item.setText("Giá đã đổi")
        self.assertEqual(item._sort_key(), (0, Decimal("125000.50")))
        self.assertEqual(item.key_calculations, 3)

    def test_dates_numbers_and_natural_codes_keep_existing_order(self):
        self.assertLess(
            SortableTableWidgetItem("31/01/2026")._sort_key(),
            SortableTableWidgetItem("01/02/2026")._sort_key(),
        )
        self.assertLess(
            SortableTableWidgetItem("900.000,00")._sort_key(),
            SortableTableWidgetItem("1.250.000,50")._sort_key(),
        )
        self.assertLess(
            SortableTableWidgetItem("HD9")._sort_key(),
            SortableTableWidgetItem("HD10")._sort_key(),
        )


class TableSortRestoreTests(unittest.TestCase):
    def test_restore_keeps_selected_column_direction_and_whole_rows(self):
        table = QTableWidget(0, 2)
        table.setHorizontalHeaderLabels(["Mã", "Số lượng"])
        prepare_sortable_table(table, default_column=0)

        header = table.horizontalHeader()
        header.setSortIndicator(1, Qt.SortOrder.DescendingOrder)
        table.sortItems(1, Qt.SortOrder.DescendingOrder)

        pause_table_sorting(table)
        self.assertFalse(table.isSortingEnabled())

        table.setRowCount(0)
        rows = [("A", "10"), ("B", "2"), ("C", "30")]
        for row_index, (code, quantity) in enumerate(rows):
            table.insertRow(row_index)
            table.setItem(row_index, 0, SortableTableWidgetItem(code))
            table.setItem(row_index, 1, SortableTableWidgetItem(quantity))

        resume_table_sorting(table)

        self.assertTrue(table.isSortingEnabled())
        self.assertEqual(header.sortIndicatorSection(), 1)
        self.assertEqual(
            header.sortIndicatorOrder(),
            Qt.SortOrder.DescendingOrder,
        )
        self.assertEqual(
            [
                (table.item(row, 0).text(), table.item(row, 1).text())
                for row in range(table.rowCount())
            ],
            [("C", "30"), ("A", "10"), ("B", "2")],
        )
        table.close()

    def test_resume_preserves_disabled_sorting_state(self):
        table = QTableWidget(0, 1)
        table.setSortingEnabled(False)

        pause_table_sorting(table)
        resume_table_sorting(table)

        self.assertFalse(table.isSortingEnabled())
        table.close()


if __name__ == "__main__":
    unittest.main()
