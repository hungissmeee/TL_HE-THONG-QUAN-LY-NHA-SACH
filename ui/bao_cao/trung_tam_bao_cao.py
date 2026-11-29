"""Trung tâm báo cáo POS theo dạng bảng chứng từ."""

from datetime import date, datetime
from decimal import Decimal

import xlsxwriter
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem, QHeaderView, QSizePolicy,
    QAbstractItemView, QDateEdit, QComboBox, QLineEdit, QSpinBox,
    QFrame, QFileDialog, QMessageBox,
)

from core.bao_cao.repository import BaoCaoRepository
from core.bao_cao.service import BaoCaoService
from ui.calendar_utils import configure_date_edit_calendar
from ui.formatters import (
    format_report_money as money_text,
    format_number as number_text,
    format_report_date as date_text,
)
from ui.table_sort import (
    SORT_ROLE, SortableTableWidgetItem, populate_table_in_batches,
)
from ui.table_links import (
    style_link_item, open_invoice_detail, open_employee_detail,
    open_product_detail, open_promotion_detail, open_import_detail,
    open_supplier_detail, open_return_detail, open_shift_detail,
)
from ui.permissions import (
    can_view_reference, can_access_page, current_employee_role,
    ROLE_PAGE_ACCESS, ALL_PAGE_KEYS,
)


REPORTS = {
    "daily_sales": {
        "title": "BÁO CÁO CUỐI NGÀY BÁN HÀNG",
        "method": "daily_sales_report",
        "headers": [
            "Mã chứng từ", "Thời gian", "SL sản phẩm", "Doanh thu",
            "Giảm giá", "Thực thu", "Tiền hoàn", "Doanh thu sau hoàn",
            "Nhân viên", "Ca", "Trạng thái", "Loại chứng từ",
        ],
        "money_cols": [3, 4, 5, 6, 7],
        "number_cols": [2],
        "date_cols": [1],
        "sum_cols": [2, 3, 4, 5, 6, 7],
        "search": True,
    },



    "sales_time": {
        "title": "BÁO CÁO BÁN HÀNG THEO THỜI GIAN",
        "method": "sales_by_period_report",
        "headers": [
            "Thời gian", "SL đơn bán", "Tổng tiền hàng",
            "Giảm giá HĐ", "Doanh số", "Tiền hoàn",
            "Doanh số sau hoàn theo kỳ",
        ],
        "money_cols": [2, 3, 4, 5, 6],
        "number_cols": [1],
        "date_cols": [0],
        "sum_cols": [1, 2, 3, 4, 5, 6],
        "period": True,
    },

    "sales_employee": {
        "title": "BÁO CÁO BÁN HÀNG THEO NHÂN VIÊN",
        "method": "sales_by_employee_report",
        "headers": [
            "Mã NV", "Tên nhân viên", "SL hóa đơn",
            "Tiền hàng", "Giảm giá", "Doanh số", "Tiền hoàn",
        ],
        "money_cols": [3, 4, 5, 6],
        "number_cols": [2],
        "sum_cols": [2, 3, 4, 5, 6],
        "search": True,
    },

    "sales_product": {
        "title": "BÁO CÁO BÁN HÀNG THEO SẢN PHẨM",
        "method": "sales_by_product_report",
        "headers": [
            "Mã hàng", "Tên hàng", "ĐVT", "Số lượng bán",
            "Doanh số bán", "Doanh thu thuần", "Mã vạch", "ISBN",
            "SL hóa đơn", "SL hoàn tiền", "SL đổi hàng", "Tồn hiện tại",
        ],
        "money_cols": [4, 5],
        "number_cols": [3, 8, 9, 10, 11],
        "sum_cols": [3, 4, 5, 8, 9, 10],
        "search": True,
    },
    "promotion": {
        "title": "BÁO CÁO HIỆU QUẢ KHUYẾN MÃI",
        "method": "promotion_report",
        "headers": [
            "Mã khuyến mãi", "Tên chương trình", "Tỷ lệ giảm",
            "SL hóa đơn", "Tiền hàng", "Tiền giảm", "Doanh số",
            "Tiền hoàn lũy kế", "Còn lại sau hoàn",
        ],
        "money_cols": [4, 5, 6, 7, 8],
        "number_cols": [3],
        "percent_cols": [2],
        "sum_cols": [3, 4, 5, 6, 7, 8],
        "search": True,
    },

    "import_detail": {
        "title": "BÁO CÁO CHI TIẾT NHẬP HÀNG",
        "method": "import_detail_report",
        "headers": [
            "Mã phiếu nhập", "Ngày nhập", "Loại phiếu", "Nhà cung cấp",
            "Mã hàng", "Tên hàng", "ĐVT", "Số lượng",
            "Đơn giá nhập", "Thành tiền", "Số HĐ NCC", "Nhân viên lập",
        ],
        "money_cols": [8, 9],
        "number_cols": [7],
        "date_cols": [1],
        "sum_cols": [7, 9],
        "search": True,
    },
    "import_product": {
        "title": "TỔNG HỢP MUA HÀNG THEO MẶT HÀNG",
        "method": "import_product_report",
        "headers": [
            "Mã hàng", "Tên hàng", "ĐVT", "Số lượng mua",
            "Giá trị mua", "Đơn giá bình quân", "Số phiếu nhập",
            "Mã vạch", "ISBN",
        ],
        "money_cols": [4, 5],
        "number_cols": [3, 6],
        "sum_cols": [3, 4],
        "search": True,
    },
    "import_supplier": {
        "title": "BÁO CÁO NHẬP HÀNG THEO NHÀ CUNG CẤP",
        "method": "import_supplier_report",
        "headers": [
            "Mã NCC", "Nhà cung cấp", "Số điện thoại",
            "Số phiếu nhập", "Số lượng nhập", "Tổng trị giá nhập",
        ],
        "money_cols": [5],
        "number_cols": [3, 4],
        "sum_cols": [3, 4, 5],
        "search": True,
    },
    "return_detail": {
        "title": "BÁO CÁO CHI TIẾT ĐỔI TRẢ",
        "method": "return_detail_report",
        "headers": [
            "Mã phiếu đổi trả", "Ngày xử lý", "Hóa đơn gốc", "Nhân viên xử lý",
            "Lý do", "Số dòng", "SL hoàn tiền", "SL đổi hàng",
            "SL hàng nguyên vẹn", "SL hàng hỏng", "Tổng tiền hoàn",
        ],
        "money_cols": [10],
        "number_cols": [5, 6, 7, 8, 9],
        "date_cols": [1],
        "sum_cols": [5, 6, 7, 8, 9, 10],
        "search": True,
    },
    "shift": {
        "title": "BÁO CÁO CA LÀM VIỆC",
        "method": "shift_report",
        "headers": [
            "Mã ca", "Ngày làm", "Ca", "Giờ bắt đầu", "Giờ kết thúc",
            "Lượt nhân viên đăng ký", "Số hóa đơn", "Số lượng bán",
            "Doanh số", "Số phiếu đổi trả", "Tiền hoàn",
            "Tiền đầu ca", "Tiền cuối ca", "Trạng thái",
        ],
        "number_cols": [5, 6, 7, 9],
        "money_cols": [8, 10, 11, 12],
        "date_cols": [1],
        "sum_cols": [5, 6, 7, 8, 9, 10],
    },
    "current_inventory": {
        "title": "BÁO CÁO TỒN KHO HIỆN TẠI",
        "method": "current_inventory_report",
        "headers": [
            "STT", "Mã hàng", "Tên hàng hóa", "ĐVT", "Số lượng tồn",
            "Giá trị tồn*", "Giá nhập hiện tại", "Giá bán", "Mã vạch",
            "Tình trạng",
        ],
        "money_cols": [5, 6, 7],
        "number_cols": [0, 4],
        "sum_cols": [4, 5],
        "search": True,
        "stock_filter": True,
        "no_date": True,
    },
    "stock_movement": {
        "title": "BÁO CÁO NHẬP – XUẤT – TỒN KHO",
        "method": "stock_movement_report",
        "headers": [
            "Mã hàng", "Tên hàng", "ĐVT",
            "Số lượng", "Giá trị*",
            "Số lượng", "Giá trị",
            "Số lượng", "Giá trị*",
            "Số lượng", "Giá trị*",
        ],
        "number_cols": [3, 5, 7, 9],
        "money_cols": [4, 6, 8, 10],
        "sum_cols": list(range(3, 11)),
        "group_headers": [
            (0, 2, "Thông tin hàng hóa"),
            (3, 4, "Đầu kỳ"),
            (5, 6, "Nhập kho trong kỳ"),
            (7, 8, "Xuất kho trong kỳ"),
            (9, 10, "Cuối kỳ"),
        ],
        "search": True,
    },

    "stock_card": {
        "title": "BÁO CÁO XUẤT NHẬP TỒN CHI TIẾT (THẺ KHO)",
        "method": "stock_card_report",
        "headers": [
            "Mã hàng", "Tên hàng", "Ngày chứng từ", "Số chứng từ",
            "Loại chứng từ", "Diễn giải", "ĐVT", "Đơn giá",
            "Số lượng", "Giá trị", "Số lượng", "Giá trị",
            "Số lượng", "Giá trị*",
        ],
        "number_cols": [8, 10, 12],
        "money_cols": [7, 9, 11, 13],
        "date_cols": [2],
        "sum_cols": [8, 9, 10, 11],
        "group_headers": [
            (0, 1, "Thông tin hàng hóa"),
            (2, 7, "Thông tin chứng từ"),
            (8, 9, "Nhập kho"),
            (10, 11, "Xuất kho"),
            (12, 13, "Tồn kho"),
        ],
        "search": True,
    },

    "revenue": {
        "title": "BÁO CÁO DOANH THU",
        "method": "revenue_report",
        "headers": [
            "Ngày", "Số lượng", "Doanh thu", "Giá vốn",
            "Giá trị hàng hỏng", "Tiền hoàn", "Lợi nhuận",
        ],
        "number_cols": [1],
        "money_cols": [2, 3, 4, 5, 6],
        "date_cols": [0],
        "sum_cols": [1, 2, 3, 4, 5, 6],
        "group_headers": [
            (1, 2, "BÁN HÀNG"),
            (3, 5, "GIÁ VỐN & HOÀN TRẢ"),
            (6, 6, "KẾT QUẢ"),
        ],
        "period": True,
    },
    "revenue_by_shift": {
        "title": "BÁO CÁO DOANH THU THEO CA",
        "method": "revenue_by_shift_report",
        "headers": [
            "Ngày", "Ca", "Số lượng", "Doanh thu",
            "Giá vốn", "Giá trị hàng hỏng", "Tiền hoàn", "Lợi nhuận",
        ],
        "number_cols": [2],
        "money_cols": [3, 4, 5, 6, 7],
        "date_cols": [0],
        "sum_cols": [2, 3, 4, 5, 6, 7],
        "group_headers": [
            (0, 1, "CA LÀM VIỆC"),
            (2, 4, "BÁN HÀNG & GIÁ VỐN"),
            (5, 6, "HOÀN TRẢ"),
            (7, 7, "KẾT QUẢ"),
        ],
    },



}


class ReportCenterPage(QWidget):
    """Trung tâm báo cáo POS với menu xổ xuống, bộ lọc và bảng chứng từ."""

    GROUPS = [
        ("BÁO CÁO BÁN HÀNG", [
            ("daily_sales", "Báo cáo cuối ngày"),
            ("sales_time", "Bán hàng theo thời gian"),
            ("sales_employee", "Bán hàng theo nhân viên"),
            ("sales_product", "Bán hàng theo sản phẩm"),
            ("promotion", "Hiệu quả khuyến mãi"),
        ]),
        ("BÁO CÁO DOANH THU", [
            ("revenue", "Doanh thu theo thời gian"),
            ("revenue_by_shift", "Doanh thu theo ca"),
        ]),
        ("BÁO CÁO HÀNG HÓA / KHO", [
            ("stock_movement", "Báo cáo nhập xuất tồn"),
            ("stock_card", "Xuất nhập tồn chi tiết"),
            ("current_inventory", "Tồn kho hiện tại"),
        ]),
        ("BÁO CÁO NHẬP HÀNG", [
            ("import_detail", "Chi tiết nhập hàng"),
            ("import_product", "Tổng hợp mua hàng theo mặt hàng"),
            ("import_supplier", "Nhập hàng theo nhà cung cấp"),
        ]),
        ("BÁO CÁO ĐỔI TRẢ", [
            ("return_detail", "Chi tiết đổi trả"),
        ]),
        ("BÁO CÁO CA LÀM VIỆC", [
            ("shift", "Báo cáo cuối ca"),
        ]),
    ]

    def __init__(self, db, parent=None):
        super().__init__(parent)
        self.db = db
        self.service = BaoCaoService(BaoCaoRepository(db))
        self.username = str(getattr(db, "username", "") or "").strip()
        self.employee_role = current_employee_role(db)
        self.allowed_pages = (
            ALL_PAGE_KEYS if self.username.casefold() == "admin"
            else next(
                (
                    pages for role_name, pages in ROLE_PAGE_ACCESS.items()
                    if role_name.casefold() == self.employee_role.casefold()
                ),
                ("home",),
            )
        )
        self._accessible_shift_ids = None
        self.current_report = "daily_sales"
        self.rows = []
        self._build_ui()
        self._configure_report()

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.right_panel = QWidget()
        self.right_panel.setObjectName("reportPaper")
        self.right_panel.setMinimumSize(0, 0)
        self.right_panel.setStyleSheet("""
            QWidget#reportPaper { background: #171B24; }
            QLabel { color: #D6DEE9; background: transparent; }
            QLabel#reportTitle { color: #F3F4F6; font-size: 18px; font-weight: 800; }
            QLabel#reportPeriod { color: #D6DEE9; font-size: 13px; font-weight: 600; }
            QFrame#reportFilters {
                background: #202938; border: 1px solid #39465A; border-radius: 5px;
            }
            QTableWidget#reportTable {
                background: #202938; alternate-background-color: #263448;
                color: #E5E7EB; gridline-color: #344256;
                border: none; selection-background-color: #3B526E;
                selection-color: #FFFFFF; font-size: 13px;
            }
            QTableWidget#reportGroupHeader {
                background: #29374B; color: #E5E7EB;
                border: none; font-weight: 700;
            }
            QTableWidget#reportFooter {
                background: #29374B; color: #F3F4F6;
                border: none; font-weight: 800;
            }
            QHeaderView { background: #202938; color: #E5E7EB; }
            QHeaderView::section {
                background: #29374B; color: #E5E7EB; font-weight: 700;
                border: 1px solid #39465A; padding: 7px 6px;
            }
            QToolTip {
                color: #F3F4F6; background: #29374B;
                border: 1px solid #536174;
            }
        """)
        right = QVBoxLayout(self.right_panel)
        right.setContentsMargins(12, 10, 12, 8)
        right.setSpacing(8)

        # Chọn nhóm và loại báo cáo bằng QComboBox giống form hóa đơn.
        selection_frame = QFrame()
        selection_frame.setObjectName("reportSelection")
        selection_layout = QHBoxLayout(selection_frame)
        selection_layout.setContentsMargins(0, 0, 0, 0)
        selection_layout.setSpacing(8)

        self.report_category_combo = QComboBox()
        self.report_category_combo.setObjectName("reportCategoryCombo")
        self.report_category_combo.setMinimumWidth(135)
        self.report_category_combo.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
        )
        self.report_category_combo.addItem("Bán hàng", "BÁO CÁO BÁN HÀNG")
        for group_name, _ in self.GROUPS[1:]:
            label = group_name.replace("BÁO CÁO ", "").title()
            self.report_category_combo.addItem(label, group_name)

        self.report_combo = QComboBox()
        self.report_combo.setObjectName("reportTypeCombo")
        self.report_combo.setMinimumWidth(185)
        self.report_combo.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
        )
        for report_key, report_title in self.GROUPS[0][1]:
            self.report_combo.addItem(report_title, report_key)

        self.report_category_combo.currentIndexChanged.connect(
            self._on_report_category_changed
        )
        self.report_combo.currentIndexChanged.connect(
            self._on_report_combo_changed
        )

        selection_layout.addWidget(QLabel("Nhóm báo cáo:"))
        selection_layout.addWidget(self.report_category_combo)
        selection_layout.addWidget(QLabel("Loại báo cáo:"))
        selection_layout.addWidget(self.report_combo)
        selection_layout.addStretch(1)
        right.addWidget(selection_frame)

        self.title_label = QLabel("BÁO CÁO CUỐI NGÀY BÁN HÀNG")
        self.title_label.setObjectName("reportTitle")
        right.addWidget(self.title_label)

        self.period_label = QLabel("")
        self.period_label.setObjectName("reportPeriod")
        self.period_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        right.addWidget(self.period_label)

        filter_frame = QFrame()
        filter_frame.setObjectName("reportFilters")
        filter_layout = QHBoxLayout(filter_frame)
        filter_layout.setContentsMargins(8, 7, 8, 7)
        filter_layout.setSpacing(6)

        self._updating_date_preset = False
        self.preset_combo = QComboBox()
        self.preset_combo.addItem("Tháng này", "this_month")
        self.preset_combo.addItem("Hôm nay", "today")
        self.preset_combo.addItem("Hôm qua", "yesterday")
        self.preset_combo.addItem("7 ngày qua", "last_7_days")
        self.preset_combo.addItem("30 ngày qua", "last_30_days")
        self.preset_combo.addItem("Tuần này", "this_week")
        self.preset_combo.addItem("Tháng trước", "last_month")
        self.preset_combo.addItem("Năm nay", "this_year")
        self.preset_combo.addItem("Toàn bộ", "all")
        self.preset_combo.addItem("Tùy chọn", "custom")
        self.preset_combo.currentIndexChanged.connect(self._apply_date_preset)
        filter_layout.addWidget(self.preset_combo)

        today = QDate.currentDate()
        self.date_from = QDateEdit()
        configure_date_edit_calendar(self.date_from)
        self.date_from.setDisplayFormat("dd/MM/yyyy")
        self.date_from.setDate(QDate(today.year(), today.month(), 1))
        self.date_from.dateChanged.connect(self._on_manual_report_date_change)
        self.date_from_label = QLabel("Từ")
        filter_layout.addWidget(self.date_from_label)
        filter_layout.addWidget(self.date_from)

        self.date_to = QDateEdit()
        configure_date_edit_calendar(self.date_to)
        self.date_to.setDisplayFormat("dd/MM/yyyy")
        self.date_to.setDate(today)
        self.date_to.dateChanged.connect(self._on_manual_report_date_change)
        self.date_to_label = QLabel("Đến")
        filter_layout.addWidget(self.date_to_label)
        filter_layout.addWidget(self.date_to)

        self.period_combo = QComboBox()
        self.period_combo.addItem("Theo ngày", "day")
        self.period_combo.addItem("Theo tháng", "month")
        self.period_combo.addItem("Theo năm", "year")
        self.period_combo.currentIndexChanged.connect(self._on_period_changed)
        filter_layout.addWidget(self.period_combo)

        self.stock_status_combo = QComboBox()
        self.stock_status_combo.addItem("Tất cả hàng hóa", "all")
        self.stock_status_combo.addItem("Sắp hết hàng", "low")
        self.stock_status_combo.addItem("Hết hàng", "out")
        filter_layout.addWidget(self.stock_status_combo)

        self.threshold_spin = QSpinBox()
        self.threshold_spin.setRange(1, 100000)
        self.threshold_spin.setValue(5)
        self.threshold_spin.setPrefix("Ngưỡng: ")
        self.threshold_spin.setMaximumWidth(120)
        filter_layout.addWidget(self.threshold_spin)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Tìm mã / tên / chứng từ...")
        self.search_input.setMinimumWidth(100)
        self.search_input.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        filter_layout.addWidget(self.search_input, 1)

        self.view_button = QPushButton("Xem báo cáo")
        self.view_button.clicked.connect(self.refresh_data)
        filter_layout.addWidget(self.view_button)

        self.export_button = QPushButton("Xuất Excel")
        self.export_button.clicked.connect(self.export_xlsx)
        filter_layout.addWidget(self.export_button)

        right.addWidget(filter_frame)

        # Một khung bảng duy nhất: tiêu đề nhóm cột, dữ liệu và hàng tổng cộng
        # nối liền nhau, không có khoảng cách như ba bảng độc lập.
        self.report_table_frame = QFrame()
        self.report_table_frame.setObjectName("reportTableFrame")
        self.report_table_frame.setMinimumSize(0, 0)
        self.report_table_frame.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.report_table_frame.setStyleSheet(
            "QFrame#reportTableFrame { border: 1px solid #39465A; "
            "border-radius: 5px; background: #202938; }"
        )
        report_table_layout = QVBoxLayout(self.report_table_frame)
        report_table_layout.setContentsMargins(0, 0, 0, 0)
        report_table_layout.setSpacing(0)

        self.group_header = QTableWidget(1, 0)
        self.group_header.setObjectName("reportGroupHeader")
        self.group_header.setMinimumSize(0, 30)
        self.group_header.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        self.group_header.setFixedHeight(30)
        self.group_header.setFrameShape(QFrame.Shape.NoFrame)
        self.group_header.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        self.group_header.verticalHeader().setVisible(False)
        self.group_header.horizontalHeader().setVisible(False)
        self.group_header.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.group_header.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.group_header.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.group_header.setStyleSheet(
            "QTableWidget { background: #29374B; color: #E5E7EB; "
            "border: none; border-bottom: 1px solid #39465A; font-weight: 700; }"
        )
        self.group_header.hide()
        report_table_layout.addWidget(self.group_header)

        self.table = QTableWidget(0, 0)
        self.table.setObjectName("reportTable")
        self.table.setMinimumSize(0, 0)
        self.table.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding
        )
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setMinimumSectionSize(78)
        self.table.horizontalHeader().setMinimumHeight(46)
        # QHeaderView của PySide6 không hỗ trợ setWordWrap; chiều rộng cột
        # đã được tính theo tiêu đề và tooltip giữ nội dung đầy đủ khi cần.
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setFrameShape(QFrame.Shape.NoFrame)
        self.table.setSortingEnabled(True)
        self.table.cellClicked.connect(self.open_report_reference)
        report_table_layout.addWidget(self.table, 1)

        self.footer = QTableWidget(1, 0)
        self.footer.setObjectName("reportFooter")
        self.footer.setMinimumSize(0, 32)
        self.footer.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        self.footer.setFixedHeight(32)
        self.footer.setFrameShape(QFrame.Shape.NoFrame)
        self.footer.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        self.footer.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.footer.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.footer.verticalHeader().setVisible(False)
        self.footer.horizontalHeader().setVisible(False)
        self.footer.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.footer.setStyleSheet("""
            QTableWidget {
                background: #29374B; color: #F3F4F6;
                border: none; border-top: 1px solid #536174;
                font-weight: 800;
            }
        """)
        report_table_layout.addWidget(self.footer)
        right.addWidget(self.report_table_frame, 1)
        self.table.horizontalHeader().sectionResized.connect(self._sync_footer_widths)
        self.table.horizontalScrollBar().valueChanged.connect(
            self._sync_horizontal_scroll
        )
        self.table.horizontalScrollBar().rangeChanged.connect(
            self._sync_horizontal_scroll_range
        )
        self.table.verticalScrollBar().rangeChanged.connect(
            self._sync_auxiliary_viewport_margins
        )
        self.table.horizontalHeader().geometriesChanged.connect(
            self._sync_footer_widths
        )

        self.status_label = QLabel("Chọn nhóm báo cáo ở thanh phía trên.")
        self.status_label.setStyleSheet("color: #AAB7C8; font-size: 13px;")
        right.addWidget(self.status_label)
        root.addWidget(self.right_panel, 1)

    def _on_manual_report_date_change(self, _date):
        """Đánh dấu tùy chọn khi người dùng tự sửa ngày báo cáo."""
        if self._updating_date_preset:
            return
        custom_index = self.preset_combo.findData("custom")
        if custom_index >= 0 and self.preset_combo.currentIndex() != custom_index:
            self.preset_combo.setCurrentIndex(custom_index)

    def _apply_date_preset(self, *_):
        preset = self.preset_combo.currentData()
        if preset == "custom":
            return

        today = QDate.currentDate()
        if preset == "today":
            start = end = today
        elif preset == "yesterday":
            start = end = today.addDays(-1)
        elif preset == "last_7_days":
            start, end = today.addDays(-6), today
        elif preset == "last_30_days":
            start, end = today.addDays(-29), today
        elif preset == "this_week":
            start, end = today.addDays(1 - today.dayOfWeek()), today
        elif preset == "last_month":
            first_this_month = QDate(today.year(), today.month(), 1)
            end = first_this_month.addDays(-1)
            start = QDate(end.year(), end.month(), 1)
        elif preset == "this_month":
            start, end = QDate(today.year(), today.month(), 1), today
        elif preset == "this_year":
            start, end = QDate(today.year(), 1, 1), today
        elif preset == "all":
            start, end = QDate(1753, 1, 1), today
        else:
            return

        self._updating_date_preset = True
        try:
            self.date_from.setDate(start)
            self.date_to.setDate(end)
        finally:
            self._updating_date_preset = False

    def _on_report_category_changed(self, *_):
        group_name = self.report_category_combo.currentData()
        group = next(
            (children for name, children in self.GROUPS if name == group_name),
            [],
        )
        self.report_combo.blockSignals(True)
        self.report_combo.clear()
        for report_key, report_title in group:
            self.report_combo.addItem(report_title, report_key)
        self.report_combo.blockSignals(False)
        if group:
            self._select_report(group[0][0])

    def _on_report_combo_changed(self, *_):
        report_key = self.report_combo.currentData()
        if report_key:
            self._select_report(report_key)

    def _select_report(self, key):
        if key not in REPORTS:
            return
        if key == self.current_report:
            return
        self.current_report = key
        self._configure_report()

    def _configure_report(self):
        definition = REPORTS[self.current_report]
        self.title_label.setText(definition["title"])

        selected_group = next(
            (
                (group_name, children)
                for group_name, children in self.GROUPS
                if any(key == self.current_report for key, _ in children)
            ),
            self.GROUPS[0],
        )
        self.report_category_combo.blockSignals(True)
        category_index = self.report_category_combo.findData(selected_group[0])
        self.report_category_combo.setCurrentIndex(max(0, category_index))
        self.report_category_combo.blockSignals(False)

        self.report_combo.blockSignals(True)
        self.report_combo.clear()
        selected_index = 0
        for index, (report_key, report_title) in enumerate(selected_group[1]):
            self.report_combo.addItem(report_title, report_key)
            if report_key == self.current_report:
                selected_index = index
        self.report_combo.setCurrentIndex(selected_index)
        self.report_combo.blockSignals(False)

        is_no_date = definition.get("no_date", False)
        for widget in (
            self.preset_combo, self.date_from_label, self.date_from,
            self.date_to_label, self.date_to,
        ):
            widget.setVisible(not is_no_date)
        self.period_combo.setVisible(bool(definition.get("period")))
        self.stock_status_combo.setVisible(bool(definition.get("stock_filter")))
        self.threshold_spin.setVisible(bool(definition.get("stock_filter")))
        self.search_input.setVisible(bool(definition.get("search")))
        self.search_input.clear()
        self._build_table_headers(definition)
        self.refresh_data()

    def _on_period_changed(self, *_):
        if not REPORTS[self.current_report].get("period"):
            return
        self._build_table_headers(REPORTS[self.current_report])
        self.refresh_data()

    def _active_headers(self, definition):
        headers = list(definition["headers"])
        if definition.get("period"):
            period_headers = {
                "day": "Ngày",
                "month": "Tháng",
                "year": "Năm",
            }
            headers[0] = period_headers.get(
                self.period_combo.currentData(), "Thời gian"
            )
        return headers

    def _build_table_headers(self, definition):
        headers = self._active_headers(definition)
        self.table.setSortingEnabled(False)
        self.table.clear()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.footer.setColumnCount(len(headers))
        self.footer.setRowCount(1)

        money_cols = set(definition.get("money_cols", []))
        number_cols = set(definition.get("number_cols", []))
        date_cols = set(definition.get("date_cols", []))
        self._column_min_widths = []
        metrics = self.table.fontMetrics()
        for col, header in enumerate(headers):
            if col in money_cols:
                width = 132
            elif col in number_cols:
                width = 88
            elif col in date_cols:
                width = 132
            elif any(token in header.lower() for token in ("tên", "nhà cung cấp", "lý do")):
                width = 168
            elif "mã" in header.lower():
                width = 112
            else:
                width = 122
            width = max(width, metrics.horizontalAdvance(header) + 28)
            width = min(width, 320)
            self._column_min_widths.append(width)
            self.table.setColumnWidth(col, width)
            header_item = self.table.horizontalHeaderItem(col)
            if header_item is not None:
                header_item.setToolTip(header)

        groups = definition.get("group_headers", [])
        self.group_header.clear()
        self.group_header.clearSpans()
        self.group_header.setColumnCount(len(headers))
        self.group_header.setRowCount(1)
        self.group_header.setHorizontalHeaderLabels([""] * len(headers))
        if groups:
            self.group_header.show()
            for start_col, end_col, label in groups:
                if end_col > start_col:
                    self.group_header.setSpan(0, start_col, 1, end_col - start_col + 1)
                item = QTableWidgetItem(label)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.group_header.setItem(0, start_col, item)
        else:
            self.group_header.hide()

        self.table.setSortingEnabled(True)
        self._sync_footer_widths()

    def _date_values(self):
        start, end = self.date_from.date(), self.date_to.date()
        if start > end:
            raise ValueError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")
        return start.toString("yyyy-MM-dd"), end.toString("yyyy-MM-dd")

    def _load_rows(self):
        definition = REPORTS[self.current_report]
        method = definition["method"]
        keyword = self.search_input.text().strip() if definition.get("search") else ""
        if definition.get("no_date"):
            return self.service.current_inventory_report(
                self.threshold_spin.value(),
                self.stock_status_combo.currentData(),
                keyword,
            )

        start, end = self._date_values()
        if self.current_report == "daily_sales":
            return self.service.daily_sales_report(start, end, None, keyword)
        if definition.get("period"):
            return getattr(self.service, method)(
                start, end, self.period_combo.currentData()
            )
        if method in {
            "sales_by_employee_report", "sales_by_product_report",
            "promotion_report", "return_detail_report",
            "import_detail_report", "import_product_report", "import_supplier_report",
            "stock_movement_report", "stock_card_report",
        }:
            return getattr(self.service, method)(start, end, keyword)
        return getattr(self.service, method)(start, end)

    def refresh_data(self):
        try:
            self.view_button.setEnabled(False)
            self.status_label.setText("Đang tải dữ liệu báo cáo...")
            self.rows = list(self._load_rows() or [])
            self._fill_table()
            definition = REPORTS[self.current_report]
            self.period_label.setText(
                "TỒN KHO TẠI THỜI ĐIỂM HIỆN TẠI"
                if definition.get("no_date")
                else (
                    "KỲ BÁO CÁO: TOÀN BỘ THỜI GIAN"
                    if self.preset_combo.currentData() == "all"
                    else f"KỲ BÁO CÁO: {self.date_from.date().toString('dd/MM/yyyy')} "
                         f"– {self.date_to.date().toString('dd/MM/yyyy')}"
                )
            )
            self.status_label.setText(f"Có {len(self.rows):,} dòng dữ liệu.")
        except Exception as exc:
            self.rows = []
            self._fill_table()
            self.status_label.setText("Không thể tải báo cáo.")
            QMessageBox.critical(self, "Lỗi báo cáo", str(exc))
        finally:
            self.view_button.setEnabled(True)

    def _format_value(self, value, column, definition):
        if value is None:
            return ""
        if definition.get("period") and column == 0:
            if hasattr(value, "strftime"):
                formats = {"day": "%d/%m/%Y", "month": "%m/%Y", "year": "%Y"}
                return value.strftime(
                    formats.get(self.period_combo.currentData(), "%d/%m/%Y")
                )
            return str(value)
        if column in definition.get("date_cols", []):
            return date_text(value)
        if column in definition.get("money_cols", []):
            return money_text(value)
        if column in definition.get("percent_cols", []):
            return f"{float(value):.2f}%"
        if column in definition.get("number_cols", []):
            return number_text(value)
        return str(value)

    def _report_reference(self, report_key, column, values):
        """Trả về (trang đích, mã gốc) cho từng cột mã của báo cáo."""
        if column < 0 or column >= len(values):
            return None, None
        code = str(values[column] or "").strip()
        if not code:
            return None, None

        direct = {
            ("daily_sales", 0): "invoices",
            ("sales_employee", 0): "employees",
            ("sales_product", 0): "products",
            ("promotion", 0): "promotions",
            ("import_detail", 0): "imports",
            ("import_detail", 4): "products",
            ("import_product", 0): "products",
            ("import_supplier", 0): "suppliers",
            ("return_detail", 0): "returns",
            ("return_detail", 2): "invoices",
            ("shift", 0): "shifts",
            ("current_inventory", 1): "products",
            ("stock_movement", 0): "products",
        }
        page_key = direct.get((report_key, column))
        if report_key == "stock_card":
            if column == 0:
                page_key = "products"
            elif column == 3 and len(values) > 4:
                page_key = {
                    "Phiếu nhập": "imports",
                    "Hóa đơn": "invoices",
                    "Phiếu đổi trả": "returns",
                }.get(str(values[4] or "").strip())
        return page_key, code

    def _can_open_report_reference(self, page_key, record_id=None):
        if page_key not in self.allowed_pages:
            return False
        if page_key != "shifts" or record_id is None:
            return True
        role = self.employee_role.strip().casefold()
        if self.username.casefold() == "admin" or role == "quản lý":
            return True
        if self._accessible_shift_ids is None:
            try:
                from core.ca_lam_viec.repository import CaLamViecRepository

                rows = CaLamViecRepository(self.db).list_employee_shifts(
                    self.username, is_accountant=(role == "kế toán")
                )
                self._accessible_shift_ids = {
                    int(row[0]) for row in rows
                }
            except Exception:
                self._accessible_shift_ids = set()
        try:
            return int(record_id) in self._accessible_shift_ids
        except (TypeError, ValueError):
            return False

    def open_report_reference(self, row, column):
        """Mở bản ghi gốc khi nhấn mã và tài khoản có quyền vào trang đích."""
        if row < 0 or row >= len(self.rows):
            return
        item = self.table.item(row, column)
        if item is None or not item.font().underline():
            return
        values = self.rows[row]
        page_key, code = self._report_reference(
            self.current_report, column, values
        )
        if not page_key or not self._can_open_report_reference(page_key, code):
            return

        if page_key == "invoices":
            open_invoice_detail(self.db, code, self)
        elif page_key == "employees":
            open_employee_detail(self.db, code, self)
        elif page_key == "products":
            open_product_detail(self.db, code, self)
        elif page_key == "promotions":
            open_promotion_detail(self.db, code, self)
        elif page_key == "imports":
            open_import_detail(self.db, code, self)
        elif page_key == "suppliers":
            open_supplier_detail(self.db, code, self)
        elif page_key == "returns":
            open_return_detail(self.db, code, self)
        elif page_key == "shifts":
            open_shift_detail(self.db, code, self)

    def _fill_table(self):
        definition = REPORTS[self.current_report]
        self.table.setRowCount(0)

        def append_row(row, values):
            self.table.insertRow(row)
            is_opening_balance = (
                self.current_report == "stock_card"
                and len(values) >= 14
                and str(values[5] or "") == "Số dư đầu kỳ"
            )
            for col, value in enumerate(values):
                display_value = value
                if is_opening_balance and col == 0:
                    product_code = str(values[0] or "").strip()
                    product_name = str(values[1] or "").strip()
                    display_value = f"{product_code} - {product_name}"
                item = SortableTableWidgetItem(
                    self._format_value(display_value, col, definition)
                )
                item.setData(Qt.ItemDataRole.UserRole, value)
                item.setData(SORT_ROLE, value)
                item.setToolTip(str(value) if value is not None else "")
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                target_page, target_code = self._report_reference(
                    self.current_report, col, values
                )
                if (
                    not is_opening_balance
                    and target_page
                    and target_code
                    and self._can_open_report_reference(target_page, target_code)
                ):
                    style_link_item(
                        item, "Nhấn để mở bản ghi gốc liên quan."
                    )
                if col in definition.get("money_cols", []) or col in definition.get("number_cols", []):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                elif is_opening_balance and col == 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, col, item)
            if is_opening_balance:
                self.table.setSpan(row, 0, 1, 14)

        # Tổng cộng được tính trên toàn bộ kết quả truy vấn, không phụ thuộc
        # số dòng hiện đang được dựng trong bảng.
        self._fill_footer()
        self._sync_footer_widths()

        def on_finished():
            # Sorting can detach spans from their opening-balance rows.
            # The stock card is already ordered by its SQL query.
            self.table.setSortingEnabled(self.current_report != "stock_card")
            self._sync_auxiliary_viewport_margins()
            self._fit_columns_to_content()
            self._sync_footer_widths()

        populate_table_in_batches(
            self.table, self.rows, append_row, batch_size=50,
            on_finished=on_finished,
        )


    def _fit_columns_to_content(self):
        """Nới cột theo tiêu đề và nội dung, có giới hạn để vẫn cuộn ngang được."""
        metrics = self.table.fontMetrics()
        minimums = getattr(self, "_column_min_widths", [])
        for column in range(self.table.columnCount()):
            width = minimums[column] if column < len(minimums) else 100
            for row in range(min(self.table.rowCount(), 100)):
                item = self.table.item(row, column)
                if item is not None:
                    width = max(width, metrics.horizontalAdvance(item.text()) + 24)
            self.table.setColumnWidth(column, min(width, 320))

    def _rows_for_totals(self):
        """Lấy các dòng được phép cộng vào tổng của báo cáo hiện tại."""
        if self.current_report != "daily_sales":
            return self.rows
        # Vẫn hiển thị hóa đơn đã hủy để tra cứu, nhưng không cộng vào doanh thu.
        return [
            row for row in self.rows
            if len(row) > 10 and str(row[10] or "").strip().casefold() == "hợp lệ"
        ]

    def _fill_footer(self):
        definition = REPORTS[self.current_report]
        cols = self.table.columnCount()
        self.footer.setColumnCount(cols)
        self.footer.setRowCount(1)
        totals = {}
        for col in definition.get("sum_cols", []):
            total = Decimal("0")
            for row in self._rows_for_totals():
                try:
                    total += Decimal(str(row[col] or 0))
                except Exception:
                    continue
            totals[col] = total
        for col in range(cols):
            value = "TỔNG CỘNG" if col == 0 else ""
            if col in totals:
                value = self._format_value(totals[col], col, definition)
            item = QTableWidgetItem(value)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            if col in definition.get("money_cols", []) or col in definition.get("number_cols", []):
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.footer.setItem(0, col, item)
        self.footer.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def _sync_footer_widths(self, *_):
        column_count = self.table.columnCount()
        self.footer.setColumnCount(column_count)
        self.group_header.setColumnCount(column_count)
        for col in range(column_count):
            width = self.table.columnWidth(col)
            self.footer.setColumnWidth(col, width)
            self.group_header.setColumnWidth(col, width)

        self._sync_auxiliary_viewport_margins()
        self._sync_horizontal_scroll_range()

    def _sync_auxiliary_viewport_margins(self, *_):
        """
        Reserve exactly the width occupied by the data table's visible vertical
        scrollbar, so all three tables have the same horizontal viewport.
        """
        if not hasattr(self, "table"):
            return
        vertical_bar = self.table.verticalScrollBar()
        gutter = 0
        if vertical_bar.maximum() > vertical_bar.minimum():
            gutter = vertical_bar.width() or vertical_bar.sizeHint().width()

        for target in (self.footer, self.group_header):
            margins = target.viewportMargins()
            if margins.right() != gutter or margins.left() or margins.top() or margins.bottom():
                target.setViewportMargins(0, 0, gutter, 0)

    def _sync_horizontal_scroll_range(self, minimum=None, maximum=None):
        source = self.table.horizontalScrollBar()
        source_minimum = source.minimum()
        source_maximum = source.maximum()
        source_page_step = source.pageStep()
        source_single_step = source.singleStep()
        source_value = source.value()
        source_offset = self.table.horizontalHeader().offset()

        for target in (self.footer, self.group_header):
            scrollbar = target.horizontalScrollBar()
            scrollbar.setRange(source_minimum, source_maximum)
            scrollbar.setPageStep(source_page_step)
            scrollbar.setSingleStep(source_single_step)
            scrollbar.setValue(source_value)
            target.horizontalHeader().setOffset(source_offset)

    def _sync_horizontal_scroll(self, value):
        source = self.table.horizontalScrollBar()
        source_offset = self.table.horizontalHeader().offset()
        for target in (self.footer, self.group_header):
            scrollbar = target.horizontalScrollBar()
            scrollbar.setRange(source.minimum(), source.maximum())
            scrollbar.setPageStep(source.pageStep())
            scrollbar.setSingleStep(source.singleStep())
            scrollbar.setValue(value)
            # Synchronize actual column offset as well as scrollbar value.
            target.horizontalHeader().setOffset(source_offset)

    def export_xlsx(self):
        if not self.rows:
            QMessageBox.information(self, "Xuất Excel", "Báo cáo hiện không có dữ liệu.")
            return
        definition = REPORTS[self.current_report]
        safe_name = self.current_report.replace("-", "_")
        default_name = f"{safe_name}_{date.today():%Y%m%d}.xlsx"
        path, _ = QFileDialog.getSaveFileName(
            self, "Xuất báo cáo Excel", default_name, "Excel Workbook (*.xlsx)"
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"

        try:
            self._write_workbook(path, definition)
            QMessageBox.information(self, "Xuất Excel", f"Đã xuất báo cáo:\\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi xuất Excel", str(exc))

    def _write_workbook(self, path, definition):
        workbook = xlsxwriter.Workbook(path)
        worksheet = workbook.add_worksheet("Bao cao")
        worksheet.hide_gridlines(2)
        worksheet.set_landscape()
        worksheet.fit_to_pages(1, 0)
        worksheet.repeat_rows(0, 5)

        title_fmt = workbook.add_format({
            "bold": True, "font_size": 16, "align": "center",
            "valign": "vcenter", "font_color": "#17324D",
        })
        subtitle_fmt = workbook.add_format({
            "font_size": 10, "align": "center", "font_color": "#526477",
        })
        group_fmt = workbook.add_format({
            "bold": True, "align": "center", "valign": "vcenter",
            "bg_color": "#DCE7F0", "border": 1, "border_color": "#AEBCCB",
            "text_wrap": True,
        })
        header_fmt = workbook.add_format({
            "bold": True, "align": "center", "valign": "vcenter",
            "bg_color": "#EAF0F5", "border": 1, "border_color": "#BAC7D3",
            "text_wrap": True,
        })
        text_fmt = workbook.add_format({"border": 1, "border_color": "#E0E6EC"})
        opening_balance_fmt = workbook.add_format({
            "bold": True, "border": 1, "border_color": "#E0E6EC",
            "bg_color": "#EAF0F5", "valign": "vcenter",
        })
        number_fmt = workbook.add_format({
            "border": 1, "border_color": "#E0E6EC", "num_format": "#,##0",
        })
        money_fmt = workbook.add_format({
            "border": 1, "border_color": "#E0E6EC", "num_format": "#,##0.00",
        })
        date_fmt = workbook.add_format({
            "border": 1, "border_color": "#E0E6EC", "num_format": "dd/mm/yyyy hh:mm",
        })
        period_formats = {
            "day": "dd/mm/yyyy",
            "month": "mm/yyyy",
            "year": "yyyy",
        }
        period_date_fmt = workbook.add_format({
            "border": 1, "border_color": "#E0E6EC",
            "num_format": period_formats.get(
                self.period_combo.currentData(), "dd/mm/yyyy"
            ),
        })
        percent_fmt = workbook.add_format({
            "border": 1, "border_color": "#E0E6EC", "num_format": "0.00%",
        })
        total_text_fmt = workbook.add_format({
            "bold": True, "bg_color": "#E6EDF3", "top": 1, "bottom": 1,
        })
        total_number_fmt = workbook.add_format({
            "bold": True, "bg_color": "#E6EDF3", "top": 1, "bottom": 1,
            "num_format": "#,##0",
        })
        total_money_fmt = workbook.add_format({
            "bold": True, "bg_color": "#E6EDF3", "top": 1, "bottom": 1,
            "num_format": "#,##0.00",
        })

        headers = self._active_headers(definition)
        last_col = len(headers) - 1
        worksheet.merge_range(0, 0, 0, last_col, definition["title"], title_fmt)
        worksheet.set_row(0, 28)
        worksheet.merge_range(1, 0, 1, last_col, "HỆ THỐNG QUẢN LÝ NHÀ SÁCH", subtitle_fmt)
        period_text = (
            "Tồn kho tại thời điểm xuất báo cáo"
            if definition.get("no_date")
            else (
                "Kỳ báo cáo: Toàn bộ thời gian"
                if self.preset_combo.currentData() == "all"
                else f"Kỳ báo cáo: {self.date_from.date().toString('dd/MM/yyyy')} – "
                     f"{self.date_to.date().toString('dd/MM/yyyy')}"
            )
        )
        worksheet.merge_range(2, 0, 2, last_col, period_text, subtitle_fmt)
        worksheet.merge_range(
            3, 0, 3, last_col,
            f"Ngày xuất: {datetime.now():%d/%m/%Y %H:%M:%S}",
            subtitle_fmt,
        )

        group_row, header_row, data_row = 4, 5, 6
        group_headers = definition.get("group_headers")
        if group_headers:
            for start_col, end_col, label in group_headers:
                if start_col == end_col:
                    worksheet.merge_range(group_row, start_col, header_row, end_col, label, group_fmt)
                else:
                    worksheet.merge_range(group_row, start_col, group_row, end_col, label, group_fmt)
            for col, header in enumerate(headers):
                if not any(a <= col <= b for a, b, _ in group_headers):
                    worksheet.merge_range(group_row, col, header_row, col, header, group_fmt)
                else:
                    worksheet.write(header_row, col, header, header_fmt)
        else:
            worksheet.merge_range(group_row, 0, group_row, last_col, "CHI TIẾT BÁO CÁO", group_fmt)
            for col, header in enumerate(headers):
                worksheet.write(header_row, col, header, header_fmt)

        for col, header in enumerate(headers):
            longest_value = max(
                (len(str(row[col])) for row in self.rows if col < len(row) and row[col] is not None),
                default=0,
            )
            width = max(12, len(header) + 3, min(42, longest_value + 2))
            if col in definition.get("money_cols", []):
                width = max(width, 17)
            worksheet.set_column(col, col, min(width, 42))

        for row_index, row in enumerate(self.rows, start=data_row):
            is_opening_balance = (
                self.current_report == "stock_card"
                and len(row) >= 14
                and str(row[5] or "") == "Số dư đầu kỳ"
            )
            if is_opening_balance:
                label = f"{str(row[0] or '').strip()} - {str(row[1] or '').strip()}"
                worksheet.merge_range(
                    row_index, 0, row_index, last_col, label, opening_balance_fmt
                )
                continue

            for col, value in enumerate(row):
                if value is None:
                    worksheet.write_blank(row_index, col, None, text_fmt)
                elif col in definition.get("date_cols", []) and isinstance(value, (datetime, date)):
                    if isinstance(value, date) and not isinstance(value, datetime):
                        value = datetime.combine(value, datetime.min.time())
                    fmt = (
                        period_date_fmt
                        if definition.get("period") and col == 0
                        else date_fmt
                    )
                    worksheet.write_datetime(row_index, col, value, fmt)
                elif isinstance(value, (int, float, Decimal)):
                    number = float(value)
                    if col in definition.get("money_cols", []):
                        fmt = money_fmt
                    elif col in definition.get("number_cols", []):
                        fmt = number_fmt
                    elif col in definition.get("percent_cols", []):
                        fmt = percent_fmt
                        number = number / 100.0
                    else:
                        fmt = text_fmt
                    worksheet.write_number(row_index, col, number, fmt)
                else:
                    worksheet.write(row_index, col, str(value), text_fmt)

        total_row = data_row + len(self.rows)
        sum_cols = set(definition.get("sum_cols", []))
        worksheet.write(total_row, 0, "TỔNG CỘNG", total_text_fmt)
        for col in range(1, len(headers)):
            if col in sum_cols:
                col_letter = xlsxwriter.utility.xl_col_to_name(col)
                if definition.get("method") == "daily_sales_report":
                    status_col = xlsxwriter.utility.xl_col_to_name(10)
                    formula = (
                        f'=SUMIF(${status_col}${data_row + 1}:${status_col}${total_row},'
                        f'"Hợp lệ",{col_letter}{data_row + 1}:{col_letter}{total_row})'
                    )
                else:
                    formula = f"=SUM({col_letter}{data_row + 1}:{col_letter}{total_row})"
                cached = sum(
                    (Decimal(str(row[col] or 0)) for row in self._rows_for_totals()),
                    Decimal("0"),
                )
                fmt = total_money_fmt if col in definition.get("money_cols", []) else total_number_fmt
                worksheet.write_formula(total_row, col, formula, fmt, float(cached))
            else:
                worksheet.write_blank(total_row, col, None, total_text_fmt)

        worksheet.autofilter(header_row, 0, max(header_row, total_row - 1), last_col)
        worksheet.freeze_panes(data_row, 1)
        worksheet.set_margins(0.25, 0.25, 0.5, 0.5)
        worksheet.fit_to_pages(1, 0)
        worksheet.set_footer("&LBookHub - Báo cáo nội bộ&CTrang &P / &N")
        workbook.close()
