"""Shared imports and Qt setup for the ten role-based unit test modules."""

import os
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from database.connection import Database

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
from core.nhan_vien.repository import NhanVienRepository, ROLE_MAP
from core.nhan_vien.service import NhanVienService
from core.ca_lam_viec.repository import CaLamViecRepository
from core.ca_lam_viec.service import CaLamViecService
from core.khuyen_mai.repository import KhuyenMaiRepository
from core.khuyen_mai.service import KhuyenMaiService
from core.bao_cao.repository import BaoCaoRepository
from core.bao_cao.service import BaoCaoService

from ui.login import LoginWindow
from ui.main_windows import MainWindow
from ui.permissions import is_admin_account, allowed_pages_for_user
from ui.san_pham.bieu_mau import ProductFormDialog
from ui.san_pham.tim_kiem import find_matching_product_codes
from ui.danh_muc import CatalogPage, CATALOGS
from ui.nha_cung_cap.danh_sach import can_view_suppliers
from ui.phieu_nhap.danh_sach import can_view_imports, can_cancel_imports
from ui.hoa_don.danh_sach import InvoiceWindow, can_cancel_invoices
from ui.hoa_don.tao_bieu_mau import CreateInvoiceDialog
from ui.doi_tra.danh_sach import ReturnWindow
from ui.doi_tra.tao_bieu_mau import CreateReturnDialog
from ui.ca_lam_viec.tao_bieu_mau import ShiftCreateDialog
from ui.ca_lam_viec.danh_sach import ShiftWindow

_APP = QApplication.instance() or QApplication([])

__all__ = [name for name in globals() if not name.startswith("_")] + ["_APP"]
