"""Repository SQL cho chương trình khuyến mãi."""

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
                SELECT MAKM, TENKM, TYLEGIAM, NGAYBD, NGAYKT, IS_DELETED, TRANGTHAI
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
                    IS_DELETED, TRANGTHAI
                FROM dbo.vw_DanhSachKhuyenMai
                WHERE MAKM = ?;
            """, str(promotion_code))
            row = cursor.fetchone()
            return tuple(row) if row else None
        finally:
            cursor.close()

    def preview_next_code(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            self._require_manager(cursor)
            cursor.execute("""
                DECLARE @LastNumber BIGINT;
                SELECT @LastNumber = COALESCE(
                    MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAKM, 3, 18))), 0
                )
                FROM dbo.CHUONG_TRINH_KM
                WHERE UPPER(LEFT(MAKM, 2)) = 'KM'
                  AND TRY_CONVERT(BIGINT, SUBSTRING(MAKM, 3, 18)) IS NOT NULL;

                DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
                SELECT 'KM' + CASE WHEN LEN(@Number) < 6
                    THEN REPLICATE('0', 6 - LEN(@Number)) + @Number
                    ELSE @Number END;
            """)
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("SQL Server không trả về mã khuyến mãi dự kiến.")
            conn.commit()
            return str(row[0])
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def create_promotion(self, data):
        """Gọi Stored Procedure tạo chương trình khuyến mãi."""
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
                    @NGAYKT = @EndAt;
            """, data["name"], data["discount_rate"], data["start_at"], data["end_at"])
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
