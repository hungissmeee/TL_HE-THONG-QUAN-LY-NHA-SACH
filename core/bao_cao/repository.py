"""Read-model truy vấn cho trung tâm báo cáo POS nhà sách."""

import json
import logging
import time
from dataclasses import dataclass

from core.sql_support import resolve_connection


@dataclass(frozen=True)
class ReportPage:
    count: int
    included: int
    sums: tuple
    rows: list


class BaoCaoRepository:
    """Chỉ truy vấn dữ liệu báo cáo; không chứa logic giao diện."""

    page = None

    def __init__(self, connection_source, *, stream=False, page=None):
        self.page = page
        self.connection_source = connection_source
        self.stream = stream

    @staticmethod
    def _stream(cursor):
        try:
            while batch := cursor.fetchmany(256):
                yield from batch
        finally:
            cursor.close()

    def _details(self, sql, params):
        if self.page is None:
            return self._fetch_all(sql, params)
        page, size = self.page
        # SQL clamps to the last page before computing an offset.
        params = (*params, min(page, 2**63 - 1), size)
        return self._fetch_all(sql + ", ?, ?", params, page_size=size)

    def _fetch_all(self, sql, params=(), *, page_size=None):
        connection = resolve_connection(self.connection_source)
        cursor = connection.cursor()
        try:
            started = time.perf_counter()
            try:
                cursor.execute(sql, params)
            finally:
                logging.getLogger("bookstore.sql").info(
                    "operation=report_execute duration_ms=%.1f",
                    (time.perf_counter() - started) * 1000,
                )
            if page_size is not None:
                # Drain the one-row summary before advancing the ODBC cursor.
                # Bound the read even if a mismatched procedure returned details.
                summary = cursor.fetchmany(2)
                if len(summary) != 1 or not cursor.nextset():
                    raise RuntimeError("Thiếu kết quả phân trang báo cáo.")
                count, included, *sums = summary[0]
                rows = cursor.fetchmany(page_size + 1)
                if len(rows) > page_size or not 0 <= included <= count:
                    raise RuntimeError("Tổng và trang báo cáo không khớp.")
                return ReportPage(count, included, tuple(sums), rows)
            if self.stream:
                rows = self._stream(cursor)
                cursor = None  # the iterator now owns it
                return rows
            return cursor.fetchall()
        finally:
            if cursor is not None:
                cursor.close()

    def _fetch_one(self, sql, params=()):
        rows = self._fetch_all(sql, params)
        return rows[0] if rows else None

    def employees(self):
        return self._fetch_all("""
            IF USER_NAME() <> N'admin'
               AND ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'), 0) <> 1
               AND ISNULL(IS_ROLEMEMBER(N'rl_KeToan'), 0) <> 1
                THROW 52001, N'Không có quyền xem danh sách nhân viên trong báo cáo.', 1;

            SELECT MANV, COALESCE(TENNV, N'')
            FROM dbo.NHAN_VIEN
            ORDER BY TENNV, MANV;
        """)

    def daily_sales_report(self, start_date, end_date, employee_code=None, keyword=""):
        return self._details(
            "EXEC dbo.sp_BaoCaoBanHangNgay ?, ?, ?, ?",
            (start_date, end_date, employee_code, keyword or None),
        )

    def hourly_sales(self, day):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoBanHangNgay ?, ?, @TheoGio = 1", (day, day)
        )

    def sales_by_period_report(self, start_date, end_date, period="day"):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoDoanhSoTheoKy ?, ?, ?",
            (start_date, end_date, period),
        )

    def counter_vnpay_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoVnpayQuay ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def cash_flow_report(self, start_date, end_date, period="day"):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoDongTien ?, ?, ?",
            (start_date, end_date, period),
        )

    def revenue_report(self, start_date, end_date, period="day"):
        """Đọc báo cáo doanh thu đã được SQL Server tổng hợp."""
        return self._fetch_all(
            "EXEC dbo.sp_ThongKeDoanhThu ?, ?, ?",
            (start_date, end_date, period),
        )

    def revenue_by_shift_report(self, start_date, end_date):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoDoanhThuTheoCa ?, ?",
            (start_date, end_date),
        )

    def sales_by_employee_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoDoanhSoNhanVien ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def sales_by_product_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoDoanhSoSanPham ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def promotion_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoKhuyenMai ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def return_detail_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoChiTietDoiTra ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def import_detail_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoChiTietNhap ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def import_product_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoNhapTheoSanPham ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def import_supplier_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoNhapTheoNhaCungCap ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def aging_report(self, years, keyword):
        return self._fetch_all("EXEC dbo.sp_BaoCaoTuoiTon ?, ?", (years, keyword or None))

    def member_report(self, tier, keyword):
        return self._fetch_all("EXEC dbo.sp_BaoCaoHoiVien ?, ?", (tier, keyword or None))

    def flash_report(self, start, end, keyword):
        return self._fetch_all("EXEC dbo.sp_BaoCaoFlashSale ?, ?, ?", (start, end, keyword or None))

    def current_inventory_report(self, threshold=5, status="all", keyword=""):
        return self._details(
            "EXEC dbo.sp_BaoCaoTonKho ?, ?, ?",
            (threshold, status, keyword or None),
        )


    def stock_movement_report(self, start_date, end_date, keyword=""):
        return self._details(
            "EXEC dbo.sp_BaoCaoBienDongKho ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def stock_card_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoTheKho ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def shift_report(self, start_date, end_date):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoCaLamViec ?, ?",
            (start_date, end_date),
        )

    def closed_shift_report(self, start_date, end_date):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoCaLamViec ?, ?, @CuoiCa = 1",
            (start_date, end_date),
        )

    def channel_sales_report(self, start_date, end_date, period="day"):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoBanTheoKenh ?, ?, ?",
            (start_date, end_date, period),
        )

    def online_sales_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoDonDaGiao ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def best_sellers_report(self, start_date, end_date, keyword="", threshold=5, status="all"):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoHangBanChay ?, ?, ?, ?, ?",
            (start_date, end_date, keyword or None, threshold, status),
        )

    def overview_best_sellers(self, start_date, end_date, *, include_groups):
        # Aggregate all SKUs before ranking. Only catalog managers can read
        # the two group tables, so do not reference them for other roles.
        groups = """
            UNION ALL
            SELECT 'group', CONVERT(VARCHAR(20), G.MANHOM), G.TENNHOM,
                   SUM(B.QUAY), SUM(B.SHOP), SUM(B.SL), MIN(B.KHA_DUNG)
            FROM @Ban B
            JOIN dbo.THANH_VIEN_NHOM M ON M.MASP = B.MASP
            JOIN dbo.NHOM_SAN_PHAM G ON G.MANHOM = M.MANHOM
            GROUP BY G.MANHOM, G.TENNHOM
        """ if include_groups else ""
        return self._fetch_all(f"""
            SET NOCOUNT ON;
            DECLARE @Ban TABLE (
                MASP VARCHAR(20) PRIMARY KEY, TENSP NVARCHAR(150), DVT NVARCHAR(30),
                QUAY BIGINT, SHOP BIGINT, SL BIGINT,
                TIEN_QUAY DECIMAL(38,2), TIEN_SHOP DECIMAL(38,2), TONG DECIMAL(38,2),
                KHA_DUNG BIGINT, TINH_TRANG NVARCHAR(30)
            );
            INSERT INTO @Ban EXEC dbo.sp_BaoCaoHangBanChay ?, ?;
            WITH Tong AS (
                SELECT 'product' AS LOAI, MASP AS MA, TENSP AS TEN, QUAY, SHOP, SL, KHA_DUNG FROM @Ban
                {groups}
            ), XepHang AS (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY LOAI ORDER BY SL DESC, TEN, MA) AS STT
                FROM Tong
            )
            SELECT LOAI, MA, TEN, QUAY, SHOP, SL, KHA_DUNG FROM XepHang
            WHERE STT <= 6 ORDER BY LOAI, STT;
        """, (start_date, end_date))

    def online_cancellations_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoDonHuyOnline ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def online_returns_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoTraHangOnline ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

    def restock_report(self, through, history, coverage, reserve, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_DeXuatNhapHang ?, ?, ?, ?, ?",
            (through, history, coverage, reserve, keyword or None),
        )

    def stock_alerts(self, through, history, coverage, reserve, age):
        return self._fetch_all(
            "EXEC dbo.sp_CanhBaoTonKho ?, ?, ?, ?, ?",
            (through, history, coverage, reserve, age),
        )

    def stock_sales_by_hour(self, start, through, codes):
        return self._fetch_all(
            "EXEC dbo.sp_BanRongTheoGio ?, ?, ?",
            (start, through, json.dumps(codes)),
        )

    def actual_profit_report(self, start_date, end_date, period="day"):
        return self._fetch_all("EXEC dbo.sp_BaoCaoLoiNhuanThucTe ?, ?, ?", (start_date, end_date, period))

    def voucher_report(self, start_date, end_date, keyword=""):
        return self._fetch_all("EXEC dbo.sp_BaoCaoHieuQuaVoucher ?, ?, ?", (start_date, end_date, keyword or None))
