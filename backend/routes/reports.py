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
from backend.online_time import VIETNAM_TIMEZONE, as_vietnam_time
from backend.routes.common import require_page
from core.bao_cao.repository import BaoCaoRepository, ReportPage
from core.bao_cao.service import DEFAULT_COVERAGE_DAYS, DEFAULT_RESERVE, DEFAULT_SALES_DAYS, BaoCaoService

logger = logging.getLogger("bookstore.web.reports")
router = APIRouter(prefix="/api/v1/reports", tags=["reports"])

DELIVERY_RULE = (
    "Mỗi mã đơn Đã giao hoặc Đã hoàn tất được tính một lần khi vận đơn mới nhất giao thành công "
    "và có thời điểm giao. Không cộng theo số sản phẩm, giao dịch hay lần giao."
)

BOTH_CHANNELS = (
    "Quầy theo ngày lập hóa đơn hợp lệ. Shop theo ngày giao thành công (giờ Việt Nam). "
    + DELIVERY_RULE + " Doanh số bằng tiền hàng sau giảm, không cộng phí giao hoặc COD lần nữa. "
)
REFUNDS = "Trừ tiền hàng hoàn theo ngày lập phiếu tại quầy hoặc ngày hoàn tiền Shop, kể cả đơn bán kỳ trước."

REPORTS = {
    "aging": {
        "title": "TUỔI TỒN KHO", "method": "aging_report", "no_date": True, "search": True,
        "headers": ["Mã hàng", "Tên hàng", "Tồn thực tế", "Lô cũ nhất", "1 đến dưới 2 năm", "Từ 2 năm",
                    "Chưa rõ tuổi", "SL cần xử lý", "Giá vốn cần xử lý", "MAKM gắn với hàng", "Shop"],
        "number_cols": [2, 4, 5, 6, 7], "money_cols": [8], "date_cols": [3], "sum_cols": [2, 4, 5, 6, 7, 8],
        "note": "Ước tính nhập trước, xuất trước từ phiếu nhập hợp lệ. Tồn chưa rõ tuổi không tính vào lượng cần xử lý. Giá vốn theo giá nhập hiện tại. Để giảm giá, vào Khuyến mãi → Giảm tự động theo % và chọn cùng ngưỡng tuổi tồn.",
    },
    "members": {
        "title": "HỘI VIÊN SHOP VÀ TẠI QUẦY", "method": "member_report", "no_date": True, "search": True,
        "headers": ["Mã hội viên", "Họ tên", "Hạng", "Đơn trong năm", "Chi tiêu trong năm", "Đơn còn thiếu", "Tiền còn thiếu", "Lần mua gần nhất"],
        "number_cols": [3, 5], "date_cols": [7], "money_cols": [4, 6], "sum_cols": [3, 4],
        "note": "Tính từ ngày 01/01 theo giờ Việt Nam. Gồm đơn Shop giao thành công đã thu tiền và hóa đơn tại quầy có hội viên. Trừ tiền hoàn, loại đơn hủy và trả toàn bộ. Bạc cần 5 đơn và 1.000.000 đ, Vàng cần 15 đơn và 3.000.000 đ, Kim cương cần 75 đơn và 15.000.000 đ.",
    },
    "flash": {
        "title": "GIẢM THEO % VÀ FLASH SALE", "method": "flash_report", "search": True,
        "headers": ["MAKM sản phẩm", "Mã hàng", "Tên hàng", "SL bán", "Tiền theo giá gốc", "Tiền giảm trên sản phẩm",
                    "Giảm voucher", "Tiền hàng sau giảm", "Hình thức"],
        "number_cols": [3], "money_cols": [4, 5, 6, 7], "sum_cols": [3, 4, 5, 6, 7],
        "note": "Theo ngày giao thành công tại Shop, loại hàng đã kiểm nhận trả. Chỉ tính sản phẩm giảm theo % hoặc Flash Sale, chưa tính phí vận chuyển.",
    },
    "restock": {
        "title": "ĐỀ XUẤT NHẬP HÀNG", "method": "restock_report", "no_date": True, "search": True,
        "headers": ["Mã hàng", "Tên hàng", "ĐVT", "Đề xuất nhập", "Chi phí dự kiến", "Tồn thực tế", "Đang giữ",
                    "Khả dụng", "SL bán ròng", "Tồn mục tiêu", "Giá nhập hiện tại", "Lý do"],
        "money_cols": [4, 10], "number_cols": [3, 5, 6, 7, 8, 9], "sum_cols": list(range(3, 10)),
        "note": "Bán tại quầy và giao thành công trên Shop trừ hàng hoàn tại quầy và kiểm nhận trả trên Shop. Lấy mức bán ròng bình quân ngày cao nhất giữa kỳ đã chọn và 3, 7 ngày gần nhất trong kỳ (thêm kỳ từ lần nhập đầu nếu đủ lịch sử) × số ngày dự trữ, làm tròn lên và cộng dự phòng. Trừ tồn khả dụng sau khi giữ hàng cho đơn Shop và giao dịch VNPAY tại quầy. Chỉ hiện mặt hàng cần nhập. Chi phí tính theo giá nhập hiện tại.",
    },
    "actual_profit": {
        "title": "LỢI NHUẬN THỰC TẾ THEO KÊNH", "method": "actual_profit_report", "period": True,
        "headers": ["Ngày", "Kênh", "Tiền hàng", "Giảm giá", "Hoàn tiền", "Doanh thu sau hoàn", "Giá vốn",
                    "Hàng hỏng", "Lợi nhuận gộp", "Biên gộp", "Dòng thiếu giá vốn"],
        "date_cols": [0], "money_cols": list(range(2, 9)), "number_cols": [10], "percent_cols": [9],
        "sum_cols": [*range(2, 9), 10],
        "note": "Lãi gộp hàng hóa theo giá vốn đã ghi khi bán hoặc xuất kho, trừ giảm giá, hoàn và tổn thất hàng hỏng. Shop ghi nhận khi giao thành công. Chưa trừ chi phí vận hành, vận chuyển hay tách VAT.",
    },
    "voucher": {
        "title": "HIỆU QUẢ VOUCHER SHOP", "method": "voucher_report", "search": True,
        "headers": ["Mã voucher", "Chương trình", "Phạm vi", "Lượt đặt", "Đã giao", "Đã hủy", "Tỷ lệ giao",
                    "Tiền hàng", "Tiền giảm", "Doanh số sau giảm", "Bình quân mỗi đơn", "Chênh lệch với đơn không mã",
                    "Giảm thực tế", "Giá vốn", "Lợi nhuận gộp", "Biên gộp", "Dòng thiếu giá vốn", "Giảm phí giao"],
        "money_cols": [*range(7, 12), 13, 14, 17], "number_cols": [3, 4, 5, 16], "percent_cols": [6, 12, 15],
        "sum_cols": [3, 4, 5, 7, 8, 9, 13, 14, 16, 17],
        "group_headers": [(3, 6, "ĐƠN ĐẶT TRONG KỲ"), (7, 12, "KẾT QUẢ ĐƠN ĐÃ GIAO"),
                          (13, 16, "LÃI GỘP ĐƠN ĐÃ GIAO")],
        "note": "Theo ngày đặt và trạng thái hiện tại. " + DELIVERY_RULE + " Tỷ lệ giao = số đơn đã giao / lượt đặt × 100%. Lãi gộp bằng tiền hàng sau giảm của đơn đã giao trừ giá vốn lúc xuất kho. Giảm phí giao tính riêng. Chưa trừ phí vận hành, vận chuyển hay tách VAT. So sánh bình quân với đơn đã giao không dùng mã cùng kỳ.",
    },
    "daily_sales": {
        "title": "BÁO CÁO CUỐI NGÀY BÁN HÀNG",
        "method": "daily_sales_report", "today_only": True,
        "note": BOTH_CHANNELS + REFUNDS + " Hóa đơn hủy chỉ để tra cứu. Mỗi phiếu hoàn là một chứng từ riêng.",
        "headers": ["Mã chứng từ", "Thời gian", "SL bán", "Tiền hàng", "Giảm giá", "Doanh số", "Tiền hoàn", "Sau hoàn", "Nhân viên", "Ca", "Trạng thái", "Loại chứng từ",
                    "Hình thức thanh toán", "Mã VNPAY", "Thu tiền mặt", "Thu chuyển khoản"],
        "money_cols": [3, 4, 5, 6, 7, 14, 15], "number_cols": [2], "date_cols": [1],
        "sum_cols": [2, 3, 4, 5, 6, 7, 14, 15], "search": True,
    },
    "sales_time": {
        "title": "BÁO CÁO BÁN HÀNG THEO THỜI GIAN",
        "method": "sales_by_period_report",
        "note": BOTH_CHANNELS + REFUNDS + " Số đơn = hóa đơn hợp lệ + đơn Shop đã giao. Phiếu hoàn không tăng số đơn.",
        "headers": ["Thời gian", "SL đơn bán", "Tổng tiền hàng", "Giảm giá", "Doanh số", "Tiền hoàn", "Doanh số sau hoàn theo kỳ", "Thu tiền mặt", "Thu chuyển khoản"],
        "money_cols": [2, 3, 4, 5, 6, 7, 8], "number_cols": [1], "date_cols": [0],
        "sum_cols": [1, 2, 3, 4, 5, 6, 7, 8], "period": True,
        "group_headers": [
            (1, 4, "BÁN HÀNG"),
            (5, 6, "HOÀN TRẢ & KẾT QUẢ"),
            (7, 8, "THU TẠI QUẦY"),
        ],
    },
    "sales_employee": {
        "title": "BÁO CÁO BÁN HÀNG THEO NHÂN VIÊN",
        "method": "sales_by_employee_report",
        "note": BOTH_CHANNELS + REFUNDS + " Hoàn tại quầy quy về nhân viên bán trên hóa đơn gốc. Đơn trực tuyến gộp vào dòng Shop.",
        "headers": ["Mã NV", "Tên nhân viên", "SL đơn bán", "Tiền hàng", "Giảm giá", "Doanh số", "Tiền hoàn", "Thu tiền mặt", "Thu chuyển khoản"],
        "money_cols": [3, 4, 5, 6, 7, 8], "number_cols": [2],
        "sum_cols": [2, 3, 4, 5, 6, 7, 8], "search": True,
    },
    "sales_product": {
        "title": "BÁO CÁO BÁN HÀNG THEO SẢN PHẨM",
        "method": "sales_by_product_report",
        "headers": ["Mã hàng", "Tên hàng", "ĐVT", "Số lượng bán", "Tiền hàng", "Sau giảm giá", "Mã vạch", "ISBN", "SL đơn bán", "SL hoàn tiền", "SL đổi hàng", "Tồn hiện tại"],
        "money_cols": [4, 5], "number_cols": [3, 8, 9, 10, 11],
        "sum_cols": [3, 4, 5, 9, 10], "search": True,
        "note": BOTH_CHANNELS + " Giảm tại quầy phân bổ theo tiền hàng, Shop theo mức giảm đã lưu trên dòng. SL hoàn theo ngày hoàn. Không cộng số đơn giữa các mặt hàng vì một đơn có thể mua nhiều mã.",
    },
    "promotion": {
        "title": "BÁO CÁO HIỆU QUẢ KHUYẾN MÃI",
        "method": "promotion_report",
        "note": BOTH_CHANNELS + " Nhóm theo mã cấp đơn. Tiền hoàn lũy kế của các đơn này tính đến cuối kỳ. Giảm trực tiếp đã nằm trong đơn giá Shop. Mã giảm phí giao không giảm tiền hàng.",
        "headers": ["Mã khuyến mãi", "Tên chương trình", "Tỷ lệ giảm", "SL đơn bán", "Tiền hàng", "Tiền giảm", "Doanh số", "Tiền hoàn lũy kế", "Còn lại sau hoàn"],
        "money_cols": [4, 5, 6, 7, 8], "number_cols": [3], "percent_cols": [2],
        "sum_cols": [3, 4, 5, 6, 7, 8], "search": True,
    },
    "counter_vnpay": {
        "title": "ĐỐI SOÁT VNPAY TẠI QUẦY",
        "method": "counter_vnpay_report", "search": True,
        "note": "Theo ngày tạo yêu cầu (giờ Việt Nam). VNPAY đã thu tính trước hoàn tiền và phí. Đối chiếu riêng các khoản đã thu thiếu hóa đơn hợp lệ, kể cả hóa đơn hủy.",
        "headers": ["Tạo yêu cầu", "Mã VNPAY", "Mã hóa đơn", "Trạng thái", "Tài khoản", "Mã ca",
                    "Mã tham chiếu", "Nhận thông báo", "Số tiền yêu cầu", "Đang chờ", "VNPAY đã thu",
                    "Hóa đơn hợp lệ", "Cần đối soát"],
        "date_cols": [0, 7], "money_cols": [8, 9, 10, 11, 12], "sum_cols": [9, 10, 11, 12],
    },
    "cash_flow": {
        "title": "THU CHI THEO CHỨNG TỪ",
        "method": "cash_flow_report",
        "headers": ["Ngày", "Thu bán hai kênh", "Chi nhập hàng", "Hoàn hai kênh", "Tổng chi", "Thu trừ chi", "Thu tiền mặt", "Thu chuyển khoản"],
        "money_cols": [1, 2, 3, 4, 5, 6, 7], "sum_cols": [1, 2, 3, 4, 5, 6, 7],
        "period": True, "date_cols": [0],
        "note": BOTH_CHANNELS + " Chỉ cộng tiền hàng Shop đã thu theo trạng thái hiện tại, loại COD chờ đối soát. Trừ chi nhập theo ngày nhập. " + REFUNDS,
    },
    "channel_sales": {
        "title": "DOANH SỐ THEO KÊNH",
        "method": "channel_sales_report",
        "headers": ["Ngày", "Kênh", "Số đơn", "Tiền hàng", "Giảm giá", "Doanh số", "Hoàn tiền", "Sau hoàn", "Phí giao hàng", "COD chờ đối soát", "COD đã đối soát"],
        "date_cols": [0], "period": True, "number_cols": [2],
        "money_cols": list(range(3, 11)), "sum_cols": list(range(2, 11)),
        "group_headers": [(2, 7, "BÁN HÀNG"), (8, 10, "VẬN CHUYỂN & THU HỘ")],
        "note": "Quầy theo ngày bán và ngày hoàn. Shop theo ngày giao thành công. " + DELIVERY_RULE + " Phí giao và COD tách riêng, không cộng vào doanh số. COD theo trạng thái đối soát hiện tại.",
    },
    "online_sales": {
        "title": "CHI TIẾT ĐƠN SHOP ĐÃ GIAO",
        "method": "online_sales_report",
        "headers": ["Mã đơn", "Giao thành công", "SL bán", "Tiền hàng", "Giảm giá", "Doanh số", "Phí giao hàng", "COD chờ đối soát", "COD đã đối soát", "Mã KM"],
        "search": True, "date_cols": [1], "number_cols": [2],
        "money_cols": list(range(3, 9)), "sum_cols": list(range(2, 9)),
        "note": "Theo ngày giao tại Việt Nam. " + DELIVERY_RULE + " COD gồm cả phí giao.",
    },
    "best_sellers": {
        "title": "SẢN PHẨM BÁN CHẠY HAI KÊNH",
        "method": "best_sellers_report",
        "headers": ["Mã hàng", "Tên hàng", "ĐVT", "SL tại quầy", "SL Shop", "Tổng SL bán", "Tiền hàng tại quầy", "Tiền hàng Shop", "Tổng tiền hàng",
                    "Khả dụng", "Cảnh báo tồn kho"],
        "search": True, "stock_filter": True, "number_cols": [3, 4, 5, 9], "money_cols": [6, 7, 8],
        "sum_cols": list(range(3, 9)),
        "note": "Xếp theo số lượng bán trên hóa đơn hợp lệ và đơn Shop đã giao. Tiền hàng trước giảm giá, chưa trừ trả hàng và không gồm phí giao. Cảnh báo theo tồn hiện tại trừ lượng đang giữ, kể cả khi xem kỳ cũ.",
    },
    "online_cancellations": {
        "title": "ĐƠN SHOP ĐÃ HỦY VÀ HOÀN TIỀN",
        "method": "online_cancellations_report",
        "headers": ["Mã đơn", "Ngày hủy", "Trị giá đơn", "Hàng hoàn", "Ngày nhập lại", "Chờ hoàn tiền", "Đã hoàn tiền"],
        "search": True, "date_cols": [1, 4], "money_cols": [2, 5, 6], "sum_cols": [2, 5, 6],
        "note": "Theo ngày hủy. Trị giá gồm phí giao. Tình trạng nhập lại và hoàn tiền được cập nhật đến hiện tại. Đơn hủy không tính vào doanh số.",
    },
    "online_returns": {
        "title": "YÊU CẦU TRẢ HÀNG SHOP",
        "method": "online_returns_report",
        "headers": ["Mã phiếu", "Mã đơn", "Ngày yêu cầu", "Kênh tiếp nhận", "Số mặt hàng", "SL yêu cầu", "Trạng thái", "Ngày xét duyệt"],
        "search": True, "date_cols": [2, 7], "number_cols": [4, 5], "sum_cols": [4, 5],
        "note": "Theo ngày lập phiếu. Số lượng yêu cầu gồm cả phiếu bị từ chối. Duyệt yêu cầu chưa làm thay đổi tồn kho hay doanh số.",
    },
    "revenue": {
        "title": "BÁO CÁO DOANH THU",
        "method": "revenue_report",
        "note": BOTH_CHANNELS + REFUNDS + " Lợi nhuận bằng doanh số trừ hoàn tiền, giá vốn đã điều chỉnh và hàng hỏng. Shop điều chỉnh giá vốn khi kiểm nhận trả. Chưa trừ chi phí vận hành.",
        "headers": ["Ngày", "Số lượng", "Doanh thu", "Giá vốn", "Giá trị hàng hỏng", "Tiền hoàn", "Lợi nhuận", "Thu tiền mặt", "Thu chuyển khoản"],
        "money_cols": [2, 3, 4, 5, 6, 7, 8], "number_cols": [1], "date_cols": [0],
        "sum_cols": [1, 2, 3, 4, 5, 6, 7, 8], "period": True,
        "group_headers": [
            (1, 2, "BÁN HÀNG"),
            (3, 5, "GIÁ VỐN & HOÀN TRẢ"),
            (6, 6, "KẾT QUẢ"),
            (7, 8, "THU TẠI QUẦY"),
        ],
    },
    "revenue_by_shift": {
        "title": "BÁO CÁO DOANH THU THEO CA",
        "method": "revenue_by_shift_report",
        "note": "Theo ngày phát sinh tại quầy. Phiếu đổi trả theo ca của người xử lý tại thời điểm lập phiếu. Nếu thiếu phân công, phiếu thuộc nhóm Chưa xác định.",
        "headers": ["Ngày", "Ca", "Số lượng", "Doanh thu", "Giá vốn", "Giá trị hàng hỏng", "Tiền hoàn", "Lợi nhuận", "Thu tiền mặt", "Thu chuyển khoản"],
        "money_cols": [3, 4, 5, 6, 7, 8, 9], "number_cols": [2], "date_cols": [0],
        "sum_cols": [2, 3, 4, 5, 6, 7, 8, 9],
        "group_headers": [
            (0, 1, "CA LÀM VIỆC"),
            (2, 4, "BÁN HÀNG & GIÁ VỐN"),
            (5, 6, "HOÀN TRẢ"),
            (7, 7, "KẾT QUẢ"),
            (8, 9, "THU TẠI QUẦY"),
        ],
    },
    "stock_movement": {
        "title": "BÁO CÁO NHẬP – XUẤT – TỒN KHO",
        "method": "stock_movement_report",
        "note": "Các giá trị đánh dấu * được ước tính theo giá nhập hiện tại.",
        "headers": ["Mã hàng", "Tên hàng", "ĐVT", "Số lượng", "Giá trị*", "Số lượng", "Giá trị", "Số lượng", "Giá trị", "Số lượng", "Giá trị*"],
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
        "note": "Giá trị tồn ước tính theo giá nhập hiện tại. Các dòng được sắp theo thứ tự phát sinh của từng mặt hàng.",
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
        "note": "Khả dụng bằng tồn thực tế trừ lượng đang giữ cho đơn Shop và giao dịch VNPAY tại quầy còn hiệu lực. Bộ lọc tình trạng áp dụng cho lượng khả dụng. Giá trị tồn tính theo giá nhập hiện tại.",
        "headers": ["STT", "Mã hàng", "Tên hàng hóa", "ĐVT", "Tồn thực tế", "Giá trị tồn", "Giá nhập hiện tại", "Giá bán", "Mã vạch", "Đang giữ", "Khả dụng", "Cảnh báo tồn kho"],
        "money_cols": [5, 6, 7], "number_cols": [0, 4, 9, 10],
        "sum_cols": [4, 5, 9, 10], "search": True, "stock_filter": True, "no_date": True,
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
        "note": "Quầy theo ngày lập phiếu đổi trả. Shop theo ngày kiểm nhận hàng trả, gồm cả hàng lỗi. Tiền hàng hoàn cho các phiếu này tính đến cuối kỳ, không gồm phí giao. Yêu cầu chưa kiểm nhận nằm ở báo cáo trả hàng Shop.",
        "headers": ["Mã phiếu đổi trả", "Ngày xử lý", "Đơn gốc", "Nhân viên xử lý", "Lý do / ghi chú", "Số dòng", "SL trả", "SL đổi hàng", "SL hàng nguyên vẹn", "SL hàng hỏng", "Tổng tiền hoàn"],
        "money_cols": [10], "number_cols": [5, 6, 7, 8, 9],
        "date_cols": [1], "sum_cols": [5, 6, 7, 8, 9, 10], "search": True,
    },
    "shift": {
        "title": "BÁO CÁO CUỐI CA", "today_only": True,
        "note": "Chỉ tại quầy. Ca đã chốt tính theo ngày kết thúc. Cột Ngày làm ghi ngày mở ca, kể cả ca qua đêm.",
        "method": "closed_shift_report",
        "headers": ["Mã ca", "Ngày làm", "Ca", "Giờ bắt đầu", "Giờ kết thúc", "Lượt nhân viên đăng ký", "Số hóa đơn", "Số lượng bán", "Doanh số", "Số phiếu đổi trả", "Tiền hoàn", "Tiền đầu ca", "Tiền cuối ca", "Trạng thái", "Thu tiền mặt", "Thu chuyển khoản"],
        "number_cols": [5, 6, 7, 9], "money_cols": [8, 10, 11, 12, 14, 15],
        "date_cols": [1], "sum_cols": [5, 6, 7, 8, 9, 10, 14, 15],
    },
}

REPORTS["sales_detail"] = {
    **REPORTS["daily_sales"], "today_only": False, "title": "CHI TIẾT BÁN HÀNG VÀ ĐỔI TRẢ HAI KÊNH",
}
REPORTS["shift_history"] = {
    **REPORTS["shift"], "method": "shift_report", "today_only": False, "title": "LỊCH SỬ CA LÀM VIỆC",
    "note": "Chỉ tại quầy. Gồm cả ca chưa chốt. Ca qua đêm được tính theo ngày mở ca.",
}

REPORT_GROUPS = [
    {"title": "BÁO CÁO BÁN HÀNG", "items": [
        {"key": "daily_sales", "title": "Báo cáo cuối ngày"},
        {"key": "sales_detail", "title": "Chi tiết theo chứng từ"},
        {"key": "sales_time", "title": "Bán hàng theo thời gian"},
        {"key": "sales_employee", "title": "Bán hàng theo nhân viên"},
        {"key": "sales_product", "title": "Bán hàng theo sản phẩm"},
        {"key": "promotion", "title": "Hiệu quả khuyến mãi"},
    ]},
    {"title": "SHOP VÀ TẠI QUẦY", "items": [
        {"key": "channel_sales", "title": "Doanh số theo kênh"},
        {"key": "best_sellers", "title": "Sản phẩm bán chạy"},
        {"key": "members", "title": "Hội viên Shop và tại quầy"},
        {"key": "flash", "title": "Giảm theo % và Flash Sale"},
        {"key": "voucher", "title": "Hiệu quả voucher Shop"},
        {"key": "online_sales", "title": "Chi tiết đơn Shop đã giao"},
        {"key": "online_cancellations", "title": "Đơn hủy và hoàn tiền"},
        {"key": "online_returns", "title": "Yêu cầu trả hàng Shop"},
    ]},
    {"title": "BÁO CÁO DOANH THU", "items": [
        {"key": "revenue", "title": "Doanh thu theo thời gian"},
        {"key": "revenue_by_shift", "title": "Doanh thu theo ca"},
        {"key": "actual_profit", "title": "Lợi nhuận thực tế theo kênh"},
        {"key": "cash_flow", "title": "Thu chi theo chứng từ"},
        {"key": "counter_vnpay", "title": "Đối soát VNPAY tại quầy"},
    ]},
    {"title": "BÁO CÁO HÀNG HÓA / KHO", "items": [
        {"key": "stock_movement", "title": "Báo cáo nhập xuất tồn"},
        {"key": "stock_card", "title": "Xuất nhập tồn chi tiết"},
        {"key": "aging", "title": "Tuổi tồn kho"},
        {"key": "current_inventory", "title": "Tồn kho hiện tại"},
    ]},
    {"title": "BÁO CÁO NHẬP HÀNG", "items": [
        {"key": "restock", "title": "Đề xuất nhập hàng"},
        {"key": "import_detail", "title": "Chi tiết nhập hàng"},
        {"key": "import_product", "title": "Tổng hợp mua hàng theo mặt hàng"},
        {"key": "import_supplier", "title": "Nhập hàng theo nhà cung cấp"},
    ]},
    {"title": "BÁO CÁO ĐỔI TRẢ", "items": [
        {"key": "return_detail", "title": "Chi tiết đổi trả"},
    ]},
    {"title": "BÁO CÁO CA LÀM VIỆC", "items": [
        {"key": "shift", "title": "Báo cáo cuối ca"},
        {"key": "shift_history", "title": "Lịch sử ca làm việc"},
    ]},
]

PERIOD_LABELS = {"day": "Ngày", "month": "Tháng", "quarter": "Quý", "year": "Năm"}


def _json_value(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return as_vietnam_time(value).isoformat()
    if isinstance(value, date):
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
    plan: tuple[date, int, int, int],
    years: int, tier: int, *, pagination=None,
):
    definition = _get_report(report_key)
    service = BaoCaoService(BaoCaoRepository(context.db, stream=True, page=pagination)) if pagination else _service(context)
    method = definition["method"]

    try:
        if report_key == "restock":
            return service.restock_report(*plan, keyword)
        if report_key == "aging":
            return service.aging_report(years, keyword)
        if report_key == "members":
            return service.member_report(tier, keyword)
        if definition.get("no_date"):
            return service.current_inventory_report(threshold, status, keyword)
        if start_date is None or end_date is None:
            raise HTTPException(status_code=422, detail="Vui lòng chọn ngày bắt đầu và ngày kết thúc.")
        start, end = start_date.isoformat(), end_date.isoformat()
        if method == "daily_sales_report":
            return service.daily_sales_report(start, end, None, keyword)
        if definition.get("period"):
            return getattr(service, method)(start, end, period)
        if report_key == "best_sellers":
            return service.best_sellers_report(start, end, keyword, threshold, status)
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


def _payload(report_key: str, definition: dict, rows, period: str, page=1, page_size=None) -> dict:
    headers = list(definition["headers"])
    if definition.get("period"):
        headers[0] = PERIOD_LABELS[period]
    if report_key in {"daily_sales", "sales_detail", "sales_time", "sales_employee", "revenue", "cash_flow"}:
        headers[-2:] = ["Thu tiền mặt tại quầy", "Thu chuyển khoản tại quầy"]
    # Aggregate original values once (before flash formatting or JSON conversion).
    # Retain at most the requested and last pages when streaming an ODBC cursor.
    sums = {col: Decimal(0) for col in definition.get("sum_cols", [])}
    missing_revenue = False
    if isinstance(rows, ReportPage):
        count, included_count = rows.count, rows.included
        sums = dict(zip(sums, rows.sums, strict=True))
        rows = rows.rows
        offset = min(page - 1, max(0, (count - 1) // page_size)) * page_size
        if len(rows) != min(page_size, count - offset) or any(len(row) != len(headers) for row in rows):
            raise HTTPException(500, "Cấu trúc trang báo cáo không khớp.")
    else:
        selected, last = [], []
        count = included_count = 0
        daily = definition["method"] == "daily_sales_report"
        try:
            for row in rows or ():
                if len(row) != len(headers):
                    raise HTTPException(status_code=500, detail="Cấu trúc báo cáo chưa khớp. Hãy đối chiếu với database/script.sql. Không chạy lại bộ cài trên dữ liệu hiện có.")
                if page_size and count % page_size == 0:
                    last = []
                if page_size:
                    last.append(row)
                if not page_size or count // page_size == page - 1:
                    selected.append(row)
                count += 1
                if daily and str(row[10]).strip().casefold() != "hợp lệ":
                    continue
                if report_key != "stock_card" or str(row[5]).strip() != "Số dư đầu kỳ":
                    included_count += 1
                if report_key == "revenue" and row[3] is None:
                    missing_revenue = True
                for col in sums:
                    sums[col] += Decimal(str(row[col] or 0))
        finally:
            if hasattr(rows, "close"):
                rows.close()
        rows = selected or last
    totals = {col: _json_value(value) for col, value in sums.items()}
    if report_key == "flash":
        # Cùng cách hiển thị cho bảng và Excel, dùng tiền giảm trước voucher trên từng dòng.
        rows = [list(row) for row in rows]
        for row in rows:
            if row[8] == "Giảm trực tiếp":
                row[8] = "Giảm theo %"
                if row[4] and row[5]:
                    rate = Decimal(str(row[5])) * 100 / Decimal(str(row[4]))
                    row[8] = "Giảm " + f"{rate:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"
    note = definition.get("note", "")
    if report_key in ("daily_sales", "sales_detail", "sales_time", "sales_employee", "cash_flow",
                      "revenue", "revenue_by_shift", "shift", "shift_history"):
        note += " Hai cột tiền mặt và chuyển khoản chỉ tính tại quầy sau giảm, trước hoàn. Chuyển khoản gồm cả VNPAY tại quầy."
    if missing_revenue:
        totals[3] = totals[6] = None
        note = "Thiếu giá vốn Shop nên để trống giá vốn và lợi nhuận của kỳ liên quan và tổng cộng. " + note
    if report_key in ("actual_profit", "voucher"):
        cost, profit, missing = (6, 8, 10) if report_key == "actual_profit" else (13, 14, 16)
        if totals[missing]:
            totals[cost] = totals[profit] = None
            note = f"Thiếu giá vốn cho {int(totals[missing])} dòng Shop. Để trống giá vốn và lợi nhuận chưa đủ dữ liệu. " + note
    return {
        "key": report_key,
        **({"page": min(page, max(1, (count + page_size - 1) // page_size)), "page_size": page_size,
            "row_count": count, "included_count": included_count} if page_size else {}),
        "totals": totals,
        "note": note,
        "today_only": bool(definition.get("today_only")),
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
    title_format = workbook.add_format({"bold": True, "font_size": 14, "font_color": "#164363"})
    caption_format = workbook.add_format({"font_color": "#34495E", "text_wrap": True, "valign": "vcenter"})
    group_format = workbook.add_format({"bold": True, "bg_color": "#164363", "font_color": "white", "align": "center"})
    header_format = workbook.add_format({"bold": True, "bg_color": "#D9E2F3", "border": 1, "text_wrap": True})
    money_format = workbook.add_format({"num_format": "#,##0;[Red]-#,##0"})
    number_format = workbook.add_format({"num_format": "#,##0"})
    percent_format = workbook.add_format({"num_format": '0.00"%"'})
    period = payload.get("period_value") if payload.get("period") else "day"
    date_format = workbook.add_format({"num_format": {"month": "mm/yyyy", "year": "yyyy"}.get(period, "dd/mm/yyyy")})
    quarter_formats = [workbook.add_format({"num_format": f'"Quý {q}/"yyyy'})
                       for q in range(1, 5)] if period == "quarter" else []
    datetime_format = workbook.add_format({"num_format": "dd/mm/yyyy hh:mm"})
    total_format = workbook.add_format({"bold": True, "top": 1, "num_format": "#,##0;[Red]-#,##0"})

    last = len(payload["headers"]) - 1
    worksheet.merge_range(0, 0, 0, last, payload["title"], title_format)
    worksheet.set_row(0, 24)
    worksheet.merge_range(1, 0, 1, last, payload.get("caption", ""), caption_format)
    worksheet.set_row(1, 32)
    groups = payload.get("group_headers", [])
    header_row = 3 if groups else 2
    for group in groups:
        start, end = group["start"], group["end"]
        if start == end:
            worksheet.write_string(2, start, group["label"], group_format)
        else:
            worksheet.merge_range(2, start, 2, end, group["label"], group_format)
    worksheet.set_row(header_row, 30)
    for col, header in enumerate(payload["headers"]):
        worksheet.write_string(header_row, col, header, header_format)
        width = 21 if col in payload["money_cols"] or col in payload["date_cols"] else min(max(len(header) + 4, 15), 32)
        if header.startswith(("Mã đơn", "Mã tham chiếu", "Mã VNPAY", "Hình thức thanh toán", "Tên ", "Loại chứng từ", "Mã chứng từ")):
            width = max(width, 30)
        worksheet.set_column(col, col, width)

    rows = payload["rows"]
    for row_index, row in enumerate(rows, start=header_row + 1):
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
                    # Excel dates have no timezone. Keep the Vietnam wall clock.
                    parsed_date = as_vietnam_time(value).replace(tzinfo=None)
                except ValueError:
                    worksheet.write_string(row_index, col, value, fmt)
                else:
                    date_cell_format = datetime_format if "T" in value or " " in value else date_format
                    if quarter_formats and col == 0:
                        date_cell_format = quarter_formats[(parsed_date.month - 1) // 3]
                    worksheet.write_datetime(row_index, col, parsed_date, date_cell_format)
            elif isinstance(value, bool):
                worksheet.write_boolean(row_index, col, value, fmt)
            elif isinstance(value, (int, float)):
                worksheet.write_number(row_index, col, value, fmt)
            else:
                # Explicit write_string prevents spreadsheet formula injection
                # from product names, suppliers, or other user-managed text.
                worksheet.write_string(row_index, col, str(value), fmt)

    total_row = len(rows) + header_row + 1
    if payload["sum_cols"]:
        worksheet.write_string(total_row, 0, "TỔNG CỘNG", total_format)
        for col in payload["sum_cols"]:
            worksheet.write(total_row, col, payload["totals"][col], total_format)
    if payload.get("note"):
        worksheet.merge_range(total_row + 2, 0, total_row + 2, last, payload["note"], caption_format)
        worksheet.set_row(total_row + 2, 84 if len(payload["note"]) > 300 else 48)
    worksheet.freeze_panes(header_row + 1, 1)
    if report_key != "stock_card":
        worksheet.autofilter(header_row, 0, len(rows) + header_row, last)
    worksheet.set_landscape()
    worksheet.fit_to_pages(1, 0)
    worksheet.repeat_rows(0, header_row)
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
    history=DEFAULT_SALES_DAYS, coverage=DEFAULT_COVERAGE_DAYS, reserve=DEFAULT_RESERVE, years=1, tier=0, page=1, page_size=None,
):
    require_page(context, "report_center")
    definition = _get_report(report_key)
    now = datetime.now(VIETNAM_TIMEZONE)
    today = now.date()
    if definition.get("today_only"):
        if period != "day" or (start_date, end_date) not in ((None, None), (today, today)):
            raise HTTPException(status_code=422, detail="Báo cáo chỉ áp dụng cho hôm nay theo giờ Việt Nam. Hãy tải lại báo cáo.")
        start_date = end_date = today
    elif definition.get("no_date"):
        start_date = end_date = None
    elif start_date and end_date and (start_date < date(1753, 1, 1) or end_date == date.max):
        raise HTTPException(status_code=422, detail="Ngày báo cáo nằm ngoài phạm vi hỗ trợ.")

    rows = _run_report(report_key, context, start_date, end_date, period, keyword, threshold, status,
                       (today, history, coverage, reserve), years, tier, pagination=(page, page_size) if page_size else None)
    try:
        payload = _payload(report_key, definition, rows, period, page, page_size)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể đọc kết quả báo cáo %s", report_key)
        raise HTTPException(400, "Không thể đọc kết quả báo cáo.") from exc
    payload["start_date"] = start_date.isoformat() if start_date else None
    payload["end_date"] = end_date.isoformat() if end_date else None
    if start_date and end_date:
        caption = start_date.strftime("%d/%m/%Y")
        if end_date != start_date:
            caption += " – " + end_date.strftime("%d/%m/%Y")
    else:
        caption = now.strftime("Tồn kho lúc %H:%M ngày %d/%m/%Y")
    if report_key == "restock":
        caption += (f" · {history} ngày bán đến {today:%d/%m/%Y}"
                    f" · Dự trữ {coverage} ngày · Dự phòng {reserve} mỗi mặt hàng")
    if report_key == "aging":
        caption += " · " + ("Tất cả, xử lý từ 1 năm", "Từ 1 năm", "Từ 2 năm")[years]
    if report_key == "members":
        caption = now.strftime("Hội viên lúc %H:%M ngày %d/%m/%Y")
        caption += " · " + ("Tất cả hạng", "Đồng", "Bạc", "Vàng", "Kim cương")[tier]
    if report_key in {"daily_sales", "sales_detail", "sales_time", "sales_employee", "sales_product",
                      "promotion", "revenue", "return_detail", "cash_flow"}:
        caption += " · Tại quầy + Shop"
    if report_key == "online_sales":
        caption += f" · {payload.get('row_count', len(payload['rows']))} đơn giao thành công"
    if definition.get("period"):
        caption += " · Theo " + PERIOD_LABELS[period].lower()
    if definition.get("stock_filter"):
        label = {"all": "Tất cả", "low": "Sắp hết", "out": "Hết hàng"}[status]
        caption += f" · {label} · Ngưỡng sắp hết {threshold}"
    if definition.get("search") and keyword.strip():
        caption += f" · Từ khóa “{keyword.strip()}”"
    payload["caption"] = caption + " · Giờ Việt Nam"
    return payload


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
                "today_only": bool(definition.get("today_only")),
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
    period: str = Query(default="day", pattern="^(day|month|quarter|year)$"),
    keyword: str = Query(default="", max_length=100),
    threshold: int = Query(default=5, ge=1, le=100000),
    status: str = Query(default="all", pattern="^(all|low|out)$"),
    years: int = Query(default=1, ge=0, le=2),
    tier: int = Query(default=0, ge=0, le=4),
    history: int = Query(default=DEFAULT_SALES_DAYS, ge=1, le=365),
    coverage: int = Query(default=DEFAULT_COVERAGE_DAYS, ge=1, le=365),
    reserve: int = Query(default=DEFAULT_RESERVE, ge=0, le=100000),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    payload = _report_parameters(report_key, context, start_date, end_date, period, keyword, threshold, status, history, coverage, reserve, years, tier)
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
    period: str = Query(default="day", pattern="^(day|month|quarter|year)$"),
    keyword: str = Query(default="", max_length=100),
    threshold: int = Query(default=5, ge=1, le=100000),
    status: str = Query(default="all", pattern="^(all|low|out)$"),
    years: int = Query(default=1, ge=0, le=2),
    tier: int = Query(default=0, ge=0, le=4),
    history: int = Query(default=DEFAULT_SALES_DAYS, ge=1, le=365),
    coverage: int = Query(default=DEFAULT_COVERAGE_DAYS, ge=1, le=365),
    reserve: int = Query(default=DEFAULT_RESERVE, ge=0, le=100000),
    page: int = Query(default=1, ge=1),
    page_size: int | None = Query(default=None, ge=1, le=100),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    return _report_parameters(report_key, context, start_date, end_date, period, keyword, threshold, status, history, coverage, reserve, years, tier, page, page_size)
