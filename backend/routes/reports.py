"""API trung tâm báo cáo; giữ nguyên truy vấn và quy tắc của core.bao_cao."""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

import xlsxwriter
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page
from core.bao_cao.repository import BaoCaoRepository
from core.bao_cao.service import BaoCaoService

logger = logging.getLogger("bookstore.web.reports")
router = APIRouter(prefix="/api/v1/reports", tags=["reports"])

REPORTS = {
    "daily_sales": {
        "title": "BÁO CÁO CUỐI NGÀY BÁN HÀNG",
        "method": "daily_sales_report",
        "headers": ["Mã chứng từ", "Thời gian", "SL sản phẩm", "Doanh thu", "Giảm giá", "Thực thu", "Tiền hoàn", "Doanh thu sau hoàn", "Nhân viên", "Ca", "Trạng thái", "Loại chứng từ"],
        "money_cols": [3, 4, 5, 6, 7], "number_cols": [2], "date_cols": [1],
        "sum_cols": [2, 3, 4, 5, 6, 7], "search": True,
    },
    "sales_time": {
        "title": "BÁO CÁO BÁN HÀNG THEO THỜI GIAN",
        "method": "sales_by_period_report",
        "headers": ["Thời gian", "SL đơn bán", "Tổng tiền hàng", "Giảm giá HĐ", "Doanh số", "Tiền hoàn", "Doanh số sau hoàn theo kỳ"],
        "money_cols": [2, 3, 4, 5, 6], "number_cols": [1], "date_cols": [0],
        "sum_cols": [1, 2, 3, 4, 5, 6], "period": True,
        "group_headers": [
            (1, 2, "BÁN HÀNG"),
            (3, 5, "GIÁ VỐN & HOÀN TRẢ"),
            (6, 6, "KẾT QUẢ"),
        ],
    },
    "sales_employee": {
        "title": "BÁO CÁO BÁN HÀNG THEO NHÂN VIÊN",
        "method": "sales_by_employee_report",
        "headers": ["Mã NV", "Tên nhân viên", "SL hóa đơn", "Tiền hàng", "Giảm giá", "Doanh số", "Tiền hoàn"],
        "money_cols": [3, 4, 5, 6], "number_cols": [2],
        "sum_cols": [2, 3, 4, 5, 6], "search": True,
    },
    "sales_product": {
        "title": "BÁO CÁO BÁN HÀNG THEO SẢN PHẨM",
        "method": "sales_by_product_report",
        "headers": ["Mã hàng", "Tên hàng", "ĐVT", "Số lượng bán", "Doanh số bán", "Doanh thu thuần", "Mã vạch", "ISBN", "SL hóa đơn", "SL hoàn tiền", "SL đổi hàng", "Tồn hiện tại"],
        "money_cols": [4, 5], "number_cols": [3, 8, 9, 10, 11],
        "sum_cols": [3, 4, 5, 8, 9, 10], "search": True,
    },
    "promotion": {
        "title": "BÁO CÁO HIỆU QUẢ KHUYẾN MÃI",
        "method": "promotion_report",
        "headers": ["Mã khuyến mãi", "Tên chương trình", "Tỷ lệ giảm", "SL hóa đơn", "Tiền hàng", "Tiền giảm", "Doanh số", "Tiền hoàn lũy kế", "Còn lại sau hoàn"],
        "money_cols": [4, 5, 6, 7, 8], "number_cols": [3], "percent_cols": [2],
        "sum_cols": [3, 4, 5, 6, 7, 8], "search": True,
    },
    "revenue": {
        "title": "BÁO CÁO DOANH THU",
        "method": "revenue_report",
        "headers": ["Ngày", "Số lượng", "Doanh thu", "Giá vốn", "Giá trị hàng hỏng", "Tiền hoàn", "Lợi nhuận"],
        "money_cols": [2, 3, 4, 5, 6], "number_cols": [1], "date_cols": [0],
        "sum_cols": [1, 2, 3, 4, 5, 6], "period": True,
        "group_headers": [
            (1, 2, "BÁN HÀNG"),
            (3, 5, "GIÁ VỐN & HOÀN TRẢ"),
            (6, 6, "KẾT QUẢ"),
        ],
    },
    "revenue_by_shift": {
        "title": "BÁO CÁO DOANH THU THEO CA",
        "method": "revenue_by_shift_report",
        "headers": ["Ngày", "Ca", "Số lượng", "Doanh thu", "Giá vốn", "Giá trị hàng hỏng", "Tiền hoàn", "Lợi nhuận"],
        "money_cols": [3, 4, 5, 6, 7], "number_cols": [2], "date_cols": [0],
        "sum_cols": [2, 3, 4, 5, 6, 7],
        "group_headers": [
            (0, 1, "CA LÀM VIỆC"),
            (2, 4, "BÁN HÀNG & GIÁ VỐN"),
            (5, 6, "HOÀN TRẢ"),
            (7, 7, "KẾT QUẢ"),
        ],
    },
    "stock_movement": {
        "title": "BÁO CÁO NHẬP – XUẤT – TỒN KHO",
        "method": "stock_movement_report",
        "headers": ["Mã hàng", "Tên hàng", "ĐVT", "Số lượng", "Giá trị*", "Số lượng", "Giá trị", "Số lượng", "Giá trị*", "Số lượng", "Giá trị*"],
        "number_cols": [3, 5, 7, 9], "money_cols": [4, 6, 8, 10],
        "sum_cols": list(range(3, 11)), "search": True,
        "group_headers": [
            (0, 2, "Thông tin hàng hóa"),
            (3, 4, "Tồn đầu kỳ"),
            (5, 6, "Nhập trong kỳ"),
            (7, 8, "Xuất trong kỳ"),
            (9, 10, "Tồn cuối kỳ"),
        ],
    },
    "stock_card": {
        "title": "BÁO CÁO XUẤT NHẬP TỒN CHI TIẾT (THẺ KHO)",
        "method": "stock_card_report",
        "headers": ["Mã hàng", "Tên hàng", "Ngày chứng từ", "Số chứng từ", "Loại chứng từ", "Diễn giải", "ĐVT", "Đơn giá", "Số lượng", "Giá trị", "Số lượng", "Giá trị", "Số lượng", "Giá trị*"],
        "number_cols": [8, 10, 12], "money_cols": [7, 9, 11, 13],
        "date_cols": [2], "sum_cols": [8, 9, 10, 11], "search": True,
        "group_headers": [
            (0, 1, "Thông tin hàng hóa"),
            (2, 7, "Thông tin chứng từ"),
            (8, 9, "Nhập kho"),
            (10, 11, "Xuất kho"),
            (12, 13, "Tồn kho"),
        ],
    },
    "current_inventory": {
        "title": "BÁO CÁO TỒN KHO HIỆN TẠI",
        "method": "current_inventory_report",
        "headers": ["STT", "Mã hàng", "Tên hàng hóa", "ĐVT", "Số lượng tồn", "Giá trị tồn*", "Giá nhập hiện tại", "Giá bán", "Mã vạch", "Tình trạng"],
        "money_cols": [5, 6, 7], "number_cols": [0, 4],
        "sum_cols": [4, 5], "search": True, "stock_filter": True, "no_date": True,
    },
    "import_detail": {
        "title": "BÁO CÁO CHI TIẾT NHẬP HÀNG",
        "method": "import_detail_report",
        "headers": ["Mã phiếu nhập", "Ngày nhập", "Loại phiếu", "Nhà cung cấp", "Mã hàng", "Tên hàng", "ĐVT", "Số lượng", "Đơn giá nhập", "Thành tiền", "Số HĐ NCC", "Nhân viên lập"],
        "money_cols": [8, 9], "number_cols": [7], "date_cols": [1],
        "sum_cols": [7, 9], "search": True,
    },
    "import_product": {
        "title": "TỔNG HỢP MUA HÀNG THEO MẶT HÀNG",
        "method": "import_product_report",
        "headers": ["Mã hàng", "Tên hàng", "ĐVT", "Số lượng mua", "Giá trị mua", "Đơn giá bình quân", "Số phiếu nhập", "Mã vạch", "ISBN"],
        "money_cols": [4, 5], "number_cols": [3, 6],
        "sum_cols": [3, 4], "search": True,
    },
    "import_supplier": {
        "title": "BÁO CÁO NHẬP HÀNG THEO NHÀ CUNG CẤP",
        "method": "import_supplier_report",
        "headers": ["Mã NCC", "Nhà cung cấp", "Số điện thoại", "Số phiếu nhập", "Số lượng nhập", "Tổng trị giá nhập"],
        "money_cols": [5], "number_cols": [3, 4],
        "sum_cols": [3, 4, 5], "search": True,
    },
    "return_detail": {
        "title": "BÁO CÁO CHI TIẾT ĐỔI TRẢ",
        "method": "return_detail_report",
        "headers": ["Mã phiếu đổi trả", "Ngày xử lý", "Hóa đơn gốc", "Nhân viên xử lý", "Lý do", "Số dòng", "SL hoàn tiền", "SL đổi hàng", "SL hàng nguyên vẹn", "SL hàng hỏng", "Tổng tiền hoàn"],
        "money_cols": [10], "number_cols": [5, 6, 7, 8, 9],
        "date_cols": [1], "sum_cols": [5, 6, 7, 8, 9, 10], "search": True,
    },
    "shift": {
        "title": "BÁO CÁO CA LÀM VIỆC",
        "method": "shift_report",
        "headers": ["Mã ca", "Ngày làm", "Ca", "Giờ bắt đầu", "Giờ kết thúc", "Lượt nhân viên đăng ký", "Số hóa đơn", "Số lượng bán", "Doanh số", "Số phiếu đổi trả", "Tiền hoàn", "Tiền đầu ca", "Tiền cuối ca", "Trạng thái"],
        "number_cols": [5, 6, 7, 9], "money_cols": [8, 10, 11, 12],
        "date_cols": [1], "sum_cols": [5, 6, 7, 8, 9, 10],
    },
}

REPORT_GROUPS = [
    {"title": "BÁO CÁO BÁN HÀNG", "items": [
        {"key": "daily_sales", "title": "Báo cáo cuối ngày"},
        {"key": "sales_time", "title": "Bán hàng theo thời gian"},
        {"key": "sales_employee", "title": "Bán hàng theo nhân viên"},
        {"key": "sales_product", "title": "Bán hàng theo sản phẩm"},
        {"key": "promotion", "title": "Hiệu quả khuyến mãi"},
    ]},
    {"title": "BÁO CÁO DOANH THU", "items": [
        {"key": "revenue", "title": "Doanh thu theo thời gian"},
        {"key": "revenue_by_shift", "title": "Doanh thu theo ca"},
    ]},
    {"title": "BÁO CÁO HÀNG HÓA / KHO", "items": [
        {"key": "stock_movement", "title": "Báo cáo nhập xuất tồn"},
        {"key": "stock_card", "title": "Xuất nhập tồn chi tiết"},
        {"key": "current_inventory", "title": "Tồn kho hiện tại"},
    ]},
    {"title": "BÁO CÁO NHẬP HÀNG", "items": [
        {"key": "import_detail", "title": "Chi tiết nhập hàng"},
        {"key": "import_product", "title": "Tổng hợp mua hàng theo mặt hàng"},
        {"key": "import_supplier", "title": "Nhập hàng theo nhà cung cấp"},
    ]},
    {"title": "BÁO CÁO ĐỔI TRẢ", "items": [
        {"key": "return_detail", "title": "Chi tiết đổi trả"},
    ]},
    {"title": "BÁO CÁO CA LÀM VIỆC", "items": [
        {"key": "shift", "title": "Báo cáo cuối ca"},
    ]},
]

PERIOD_LABELS = {"day": "Ngày", "month": "Tháng", "year": "Năm"}


def _json_value(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _service(context: AuthenticatedContext) -> BaoCaoService:
    return BaoCaoService(BaoCaoRepository(context.db))


def _get_report(report_key: str) -> dict:
    definition = REPORTS.get(report_key)
    if definition is None:
        raise HTTPException(status_code=404, detail="Loại báo cáo không tồn tại.")
    return definition


def _run_report(
    report_key: str,
    context: AuthenticatedContext,
    start_date: date | None,
    end_date: date | None,
    period: str,
    keyword: str,
    threshold: int,
    status: str,
):
    require_page(context, "report_center")
    definition = _get_report(report_key)
    service = _service(context)
    method = definition["method"]

    try:
        if definition.get("no_date"):
            return service.current_inventory_report(threshold, status, keyword)
        if start_date is None or end_date is None:
            raise HTTPException(status_code=422, detail="Vui lòng chọn ngày bắt đầu và ngày kết thúc.")
        start, end = start_date.isoformat(), end_date.isoformat()
        if report_key == "daily_sales":
            return service.daily_sales_report(start, end, None, keyword)
        if definition.get("period"):
            return getattr(service, method)(start, end, period)
        if definition.get("search"):
            return getattr(service, method)(start, end, keyword)
        return getattr(service, method)(start, end)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Không thể tải báo cáo %s", report_key)
        raise HTTPException(status_code=400, detail="Không thể tải dữ liệu báo cáo. Hãy kiểm tra tham số và quyền SQL Server.") from exc


def _payload(report_key: str, definition: dict, rows, period: str) -> dict:
    headers = list(definition["headers"])
    if definition.get("period"):
        headers[0] = PERIOD_LABELS[period]
    return {
        "key": report_key,
        "title": definition["title"],
        "headers": headers,
        "rows": [[_json_value(value) for value in row] for row in (rows or [])],
        "money_cols": definition.get("money_cols", []),
        "number_cols": definition.get("number_cols", []),
        "date_cols": definition.get("date_cols", []),
        "percent_cols": definition.get("percent_cols", []),
        "sum_cols": definition.get("sum_cols", []),
        "period": bool(definition.get("period")),
        "period_value": period,
        "no_date": bool(definition.get("no_date")),
        "search": bool(definition.get("search")),
        "stock_filter": bool(definition.get("stock_filter")),
        "group_headers": [
            {"start": start, "end": end, "label": label}
            for start, end, label in definition.get("group_headers", [])
        ],
    }



def _build_workbook(report_key: str, payload: dict) -> BytesIO:
    output = BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True})
    worksheet = workbook.add_worksheet("Bao cao")
    title_format = workbook.add_format({"bold": True, "font_size": 14})
    header_format = workbook.add_format({"bold": True, "bg_color": "#D9E2F3", "border": 1, "text_wrap": True})
    money_format = workbook.add_format({"num_format": "#,##0;[Red]-#,##0"})
    number_format = workbook.add_format({"num_format": "#,##0.##"})
    percent_format = workbook.add_format({"num_format": '0.00"%"'})
    date_format = workbook.add_format({"num_format": "dd/mm/yyyy"})
    datetime_format = workbook.add_format({"num_format": "dd/mm/yyyy hh:mm"})
    total_format = workbook.add_format({"bold": True, "top": 1, "num_format": "#,##0;[Red]-#,##0"})

    worksheet.merge_range(0, 0, 0, max(0, len(payload["headers"]) - 1), payload["title"], title_format)
    for col, header in enumerate(payload["headers"]):
        worksheet.write(2, col, header, header_format)
        width = 18 if col in payload["money_cols"] else min(max(len(str(header)) + 3, 13), 32)
        worksheet.set_column(col, col, width)

    rows = payload["rows"]
    for row_index, row in enumerate(rows, start=3):
        for col, value in enumerate(row):
            fmt = None
            if col in payload["money_cols"]:
                fmt = money_format
            elif col in payload["percent_cols"]:
                fmt = percent_format
            elif col in payload["number_cols"]:
                fmt = number_format
            elif col in payload["date_cols"]:
                fmt = date_format
            if value is None:
                worksheet.write_blank(row_index, col, None, fmt)
            elif col in payload["date_cols"] and isinstance(value, str):
                # Date cells are stored as Excel dates, not formula-capable text.
                try:
                    parsed_date = datetime.fromisoformat(value)
                except ValueError:
                    worksheet.write_string(row_index, col, value, fmt)
                else:
                    date_cell_format = datetime_format if "T" in value or " " in value else date_format
                    worksheet.write_datetime(row_index, col, parsed_date, date_cell_format)
            elif isinstance(value, bool):
                worksheet.write_boolean(row_index, col, value, fmt)
            elif isinstance(value, (int, float)):
                worksheet.write_number(row_index, col, value, fmt)
            else:
                # Explicit write_string prevents spreadsheet formula injection
                # from product names, suppliers, or other user-managed text.
                worksheet.write_string(row_index, col, str(value), fmt)

    total_row = len(rows) + 3
    if payload["sum_cols"]:
        total_rows = rows
        if report_key == "daily_sales":
            total_rows = [row for row in rows if len(row) > 10 and str(row[10] or "").strip().casefold() == "hợp lệ"]
        worksheet.write(total_row, 0, "TỔNG CỘNG", total_format)
        for col in payload["sum_cols"]:
            total = sum((Decimal(str(row[col] or 0)) for row in total_rows if len(row) > col), Decimal("0"))
            worksheet.write_number(total_row, col, float(total), total_format)
    worksheet.freeze_panes(3, 0)
    worksheet.autofilter(2, 0, max(2, len(rows) + 2), max(0, len(payload["headers"]) - 1))
    workbook.close()
    output.seek(0)
    return output


def _report_parameters(
    report_key: str,
    context: AuthenticatedContext,
    start_date: date | None,
    end_date: date | None,
    period: str,
    keyword: str,
    threshold: int,
    status: str,
):
    rows = _run_report(report_key, context, start_date, end_date, period, keyword, threshold, status)
    definition = _get_report(report_key)
    return _payload(report_key, definition, rows, period)


@router.get("")
def list_reports(context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "report_center")
    groups = []
    for group in REPORT_GROUPS:
        items = []
        for item in group["items"]:
            definition = _get_report(item["key"])
            items.append({
                **item,
                "search": bool(definition.get("search")),
                "period": bool(definition.get("period")),
                "no_date": bool(definition.get("no_date")),
                "stock_filter": bool(definition.get("stock_filter")),
            })
        groups.append({"title": group["title"], "items": items})
    return {"groups": groups}


@router.get("/{report_key}/export.xlsx")
def export_report(
    report_key: str,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period: str = Query(default="day", pattern="^(day|month|year)$"),
    keyword: str = Query(default="", max_length=100),
    threshold: int = Query(default=5, ge=1, le=100000),
    status: str = Query(default="all", pattern="^(all|low|out)$"),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    payload = _report_parameters(report_key, context, start_date, end_date, period, keyword, threshold, status)
    stream = _build_workbook(report_key, payload)
    filename = f"bookstore_{report_key}.xlsx"
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{report_key}")
def get_report(
    report_key: str,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period: str = Query(default="day", pattern="^(day|month|year)$"),
    keyword: str = Query(default="", max_length=100),
    threshold: int = Query(default=5, ge=1, le=100000),
    status: str = Query(default="all", pattern="^(all|low|out)$"),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    return _report_parameters(report_key, context, start_date, end_date, period, keyword, threshold, status)
