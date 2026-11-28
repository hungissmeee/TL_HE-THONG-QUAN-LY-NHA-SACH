"""Shared imports for unit tests."""

from datetime import date, datetime
from decimal import Decimal

from core.san_pham.repository import SanPhamRepository
from core.san_pham.service import SanPhamService
from core.nha_cung_cap.repository import NhaCungCapRepository
from core.nha_cung_cap.service import NhaCungCapService
from core.phieu_nhap.repository import PhieuNhapRepository
from core.phieu_nhap.service import PhieuNhapService
from core.hoa_don.repository import HoaDonRepository
from core.hoa_don.service import HoaDonService
from core.doi_tra.repository import ReturnRepository
from core.doi_tra.service import ReturnService
from core.nhan_vien.repository import NhanVienRepository
from core.nhan_vien.service import NhanVienService
from core.ca_lam_viec.repository import CaLamViecRepository
from core.ca_lam_viec.service import CaLamViecService
from core.khuyen_mai.repository import KhuyenMaiRepository
from core.khuyen_mai.service import KhuyenMaiService
from core.bao_cao.repository import BaoCaoRepository
from core.bao_cao.service import BaoCaoService




# Imports required by presentation and isolated database-rule tests.
import os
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


class FakeCursor:
    """Cursor giả cho các test sinh mã định danh."""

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


_APP = QApplication.instance() or QApplication([])


__all__ = [name for name in globals() if not name.startswith("_")] + ["_APP"]
