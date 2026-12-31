"""Repository SQL cho chương trình khuyến mãi."""

import json

from core.sql_support import resolve_connection


class KhuyenMaiRepository:
    """Đọc và ghi chương trình khuyến mãi."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def _connection(self):
        return resolve_connection(self.connection_source)

    def get_employee_role(self, username):
        if str(username or "").strip().casefold() == "admin":
            return "Quản lý"
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT VAITRO FROM dbo.NHAN_VIEN WHERE MANV = ?",
                str(username or "").strip(),
            )
            row = cursor.fetchone()
            return str(row[0] or "").strip() if row else ""
        finally:
            cursor.close()

    @staticmethod
    def _require_manager(cursor):
        """Kiểm tra quyền ở database qua Stored Procedure."""
        cursor.execute("EXEC dbo.sp_KiemTraQuyenQuanLy")
        row = cursor.fetchone()
        if row is None or int(row[0] or 0) != 1:
            raise PermissionError(
                "Chỉ tài khoản Admin/Quản lý được quản lý chương trình khuyến mãi."
            )

    def list_promotions(self, keyword="", show_deleted=False):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            self._require_manager(cursor)
            cursor.execute("""
                DECLARE @Keyword NVARCHAR(200) = ?;
                DECLARE @ShowDeleted BIT = ?;
                SET @Keyword = NULLIF(LTRIM(RTRIM(@Keyword)), N'');
                SELECT MAKM, TENKM, TYLEGIAM, NGAYBD, NGAYKT, IS_DELETED, TRANGTHAI, PHAM_VI, DON_TOI_THIEU, DA_SU_DUNG, GIAM_TOI_DA,
                    GIOI_HAN_LUOT, NGAN_SACH, LUOT_DUNG, DA_GIAM,
                    GIOI_HAN_TAI_KHOAN, CONG_KHAI, SL_TOI_THIEU, DU_BO, HANG_TOI_THIEU, HANG_AP_DUNG
                FROM dbo.vw_DanhSachKhuyenMai
                WHERE (@ShowDeleted = 1 OR IS_DELETED = 0)
                  AND (@Keyword IS NULL OR MAKM LIKE N'%' + @Keyword + N'%'
                       OR TENKM LIKE N'%' + @Keyword + N'%')
                ORDER BY CASE WHEN IS_DELETED = 0 THEN 0 ELSE 1 END,
                         NGAYBD DESC, MAKM DESC;
            """, str(keyword or "").strip() or None, int(bool(show_deleted)))
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_promotion(self, promotion_code):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    MAKM, TENKM, TYLEGIAM, NGAYBD, NGAYKT,
                    IS_DELETED, TRANGTHAI, PHAM_VI, DON_TOI_THIEU, DA_SU_DUNG, GIAM_TOI_DA,
                    GIOI_HAN_LUOT, NGAN_SACH, LUOT_DUNG, DA_GIAM,
                    GIOI_HAN_TAI_KHOAN, CONG_KHAI, SL_TOI_THIEU, DU_BO, HANG_TOI_THIEU, HANG_AP_DUNG
                FROM dbo.vw_DanhSachKhuyenMai
                WHERE MAKM = ?;
            """, str(promotion_code))
            row = cursor.fetchone()
            return tuple(row) if row else None
        finally:
            cursor.close()

    def create_promotion(self, data, *, edit_code=None):
        """Lưu toàn bộ chương trình mới hoặc chưa có chứng từ."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @Name NVARCHAR(100) = ?;
                DECLARE @Rate DECIMAL(5,2) = ?;
                DECLARE @StartAt DATETIME = ?;
                DECLARE @EndAt DATETIME = ?;
                EXEC dbo.sp_TaoKhuyenMai
                    @TENKM = @Name,
                    @TYLEGIAM = @Rate,
                    @NGAYBD = @StartAt,
                    @NGAYKT = @EndAt, @MAKM = ?, @PhamVi = ?, @MatHang = ?, @DonToiThieu = ?,
                    @MaCanSua = ?, @GiamToiDa = ?, @GioiHanLuot = ?, @NganSach = ?,
                    @GioiHanTaiKhoan = ?, @CongKhai = ?, @SlToiThieu = ?, @DuBo = ?, @HangToiThieu = ?, @HangApDung = ?;
            """, data["name"], data["discount_rate"], data["start_at"], data["end_at"],
                data["voucher_code"], data["scope"], json.dumps(data["items"], default=str), data["minimum_subtotal"],
                edit_code, data["max_discount"], data["usage_limit"], data["budget"],
                data["per_account_limit"], data["is_public"], data["minimum_quantity"], data["require_bundle"],
                data.get("minimum_tier", 0), sum(1 << (t-1) for t in data.get("member_tiers", [])))
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("Stored Procedure không trả về mã khuyến mãi.")
            code = str(row[0])
            conn.commit()
            return code
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def rename_promotion(self, promotion_code, name):
        """Gọi Stored Procedure đổi tên, không thay đổi tỷ lệ/hiệu lực khuyến mãi."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "EXEC dbo.sp_DoiTenKhuyenMai @MAKM = ?, @TENKM = ?",
                promotion_code, name,
            )
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("Stored Procedure không trả về mã khuyến mãi.")
            conn.commit()
            return str(row[0])
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def soft_delete_promotion(self, promotion_code):
        """Gọi Stored Procedure ngừng áp dụng chương trình khuyến mãi."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "EXEC dbo.sp_XoaMemKhuyenMai @MAKM = ?",
                promotion_code,
            )
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("Stored Procedure không trả về mã khuyến mãi.")
            conn.commit()
            return str(row[0])
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def voucher_products(self):
        cursor = self._connection().cursor()
        try:
            self._require_manager(cursor)
            cursor.execute("""
                SELECT V.MASP, V.TENSP, V.GIABAN, V.GIANHAP, V.BARCODE, V.ISBN, V.TENNXB, V.TENTH,
                    (SELECT D.TENDMS AS name FROM dbo.THUOC_DMS T JOIN dbo.DANH_MUC_SACH D ON D.MADMS=T.MADMS
                     WHERE T.MASP=V.MASP FOR JSON PATH),
                    (SELECT G.TENTL AS name FROM dbo.THUOC_TL T JOIN dbo.THE_LOAI G ON G.MATL=T.MATL
                     WHERE T.MASP=V.MASP FOR JSON PATH),
                    (SELECT A.TENTG AS name FROM dbo.THUOC_TG T JOIN dbo.TAC_GIA A ON A.MATG=T.MATG
                     WHERE T.MASP=V.MASP FOR JSON PATH),
                    V.SLTON, T.MOT_NAM, T.HAI_NAM, K.MAKM
                FROM dbo.vw_ThongTinSanPham V
                LEFT JOIN dbo.vw_TuoiTonKho T ON T.MASP=V.MASP
                LEFT JOIN dbo.CHUONG_TRINH_KM K ON K.MAKM=V.MAKM AND K.IS_DELETED=0
                    AND K.NGAYKT>=DATEADD(HOUR, 7, SYSUTCDATETIME())
                WHERE V.IS_DELETED=0 AND V.HIEN_THI_ONLINE=1 AND V.GIABAN>0
                ORDER BY dbo.fn_KhoaSapXepTuNhien(V.TENSP) COLLATE Vietnamese_CI_AS,V.MASP;
            """)
            return [{
                "code": r[0], "name": r[1], "price": r[2], "cost": r[3], "barcode": r[4], "isbn": r[5],
                "publisher": r[6], "brand": r[7],
                "stock": r[11], "age_one": r[12] or 0, "age_two": r[13] or 0, "makm": r[14],
                **{field: [v["name"] for v in json.loads(r[i] or "[]")]
                   for i, field in enumerate(("categories", "genres", "authors"), 8)},
            } for r in cursor.fetchall()]
        finally:
            cursor.close()

    def product_offers(self, code):
        cursor = self._connection().cursor()
        try:
            cursor.execute("""
                SELECT S.MASP, S.TENSP, K.TYLEGIAM
                FROM dbo.SAN_PHAM S JOIN dbo.CHUONG_TRINH_KM K ON K.MAKM=S.MAKM
                WHERE S.MAKM=? ORDER BY S.MASP;
            """, code)
            return [{"product_code": r[0], "name": r[1], "kind": "percent", "value": r[2]}
                    for r in cursor.fetchall()]
        finally:
            cursor.close()

    def voucher_items(self, code):
        cursor = self._connection().cursor()
        try:
            cursor.execute("""
                SELECT MASP, LOAI, GIA_TRI, TENSP, DA_SU_DUNG
                FROM dbo.vw_MatHangVoucher WHERE MAKM=? ORDER BY MASP;
            """, code)
            return [dict(zip(("product_code", "kind", "value", "name", "locked"), r)) for r in cursor.fetchall()]
        finally:
            cursor.close()

    def update_voucher_items(self, code, items):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("EXEC dbo.sp_LuuMatHangVoucher ?, ?", code, json.dumps(items, default=str))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
