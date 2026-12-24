"""Read-model truy vấn cho trung tâm báo cáo POS nhà sách."""

from core.sql_support import resolve_connection


class BaoCaoRepository:
    """Chỉ truy vấn dữ liệu báo cáo; không chứa logic giao diện."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def _fetch_all(self, sql, params=()):
        connection = resolve_connection(self.connection_source)
        cursor = connection.cursor()
        try:
            cursor.execute(sql, params)
            return cursor.fetchall()
        finally:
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
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoBanHangNgay ?, ?, ?, ?",
            (start_date, end_date, employee_code, keyword or None),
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
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoTonKho ?, ?, ?",
            (threshold, status, keyword or None),
        )


    def stock_movement_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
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

    def best_sellers_report(self, start_date, end_date, keyword=""):
        return self._fetch_all(
            "EXEC dbo.sp_BaoCaoHangBanChay ?, ?, ?",
            (start_date, end_date, keyword or None),
        )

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

    def actual_profit_report(self, start_date, end_date, period="day"):
        return self._fetch_all("EXEC dbo.sp_BaoCaoLoiNhuanThucTe ?, ?, ?", (start_date, end_date, period))

    def voucher_report(self, start_date, end_date, keyword=""):
        return self._fetch_all("EXEC dbo.sp_BaoCaoHieuQuaVoucher ?, ?, ?", (start_date, end_date, keyword or None))
