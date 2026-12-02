"""Repository SQL cho phân hệ nhà cung cấp."""

from core.sql_support import resolve_connection


class NhaCungCapRepository:
    """Truy cập dữ liệu nhà cung cấp; không phụ thuộc giao diện Desktop."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def get_employee_role(self, username):
        username = str(username or "").strip()
        if username.casefold() == "admin":
            return "Quản lý"
        if not username:
            return ""
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT VAITRO FROM dbo.NHAN_VIEN WHERE MANV = ?",
                username,
            )
            row = cursor.fetchone()
            return str(row[0] or "") if row else ""
        finally:
            cursor.close()

    def list_suppliers(self, keyword="", show_inactive=False):
        """Tìm nhà cung cấp trực tiếp bằng SELECT có tham số."""
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @Keyword NVARCHAR(200) = ?;
                DECLARE @ShowInactive BIT = ?;
                SET @Keyword = NULLIF(LTRIM(RTRIM(@Keyword)), N'');
                SELECT MANCC, TENNCC, SDT, DIACHI, MST, IS_DELETED
                FROM dbo.NHA_CUNG_CAP
                WHERE (@ShowInactive = 1 OR ISNULL(IS_DELETED, 0) = 0)
                  AND (
                    @Keyword IS NULL OR MANCC LIKE N'%' + @Keyword + N'%'
                    OR TENNCC LIKE N'%' + @Keyword + N'%'
                    OR SDT LIKE N'%' + @Keyword + N'%'
                    OR DIACHI LIKE N'%' + @Keyword + N'%'
                    OR MST LIKE N'%' + @Keyword + N'%'
                  )
                ORDER BY CASE WHEN ISNULL(IS_DELETED, 0) = 0 THEN 0 ELSE 1 END,
                         TENNCC, MANCC;
            """, str(keyword or "").strip() or None, int(bool(show_inactive)))
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_supplier(self, supplier_code):
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT MANCC, TENNCC, SDT, DIACHI, MST,
                       ISNULL(IS_DELETED, 0)
                FROM dbo.NHA_CUNG_CAP
                WHERE MANCC = ?;
            """, str(supplier_code))
            row = cursor.fetchone()
            return tuple(row) if row else None
        finally:
            cursor.close()

    def preview_next_code(self):
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute("""
                IF USER_NAME() <> N'admin'
                   AND ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'), 0) <> 1
                    THROW 52553, N'Chỉ quản lý được xem mã nhà cung cấp dự kiến.', 1;

                DECLARE @LastNumber BIGINT;
                SELECT @LastNumber = COALESCE(
                    MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANCC, 4, 17))), 0
                )
                FROM dbo.NHA_CUNG_CAP
                WHERE UPPER(LEFT(MANCC, 3)) = 'NCC'
                  AND TRY_CONVERT(BIGINT, SUBSTRING(MANCC, 4, 17)) IS NOT NULL;

                DECLARE @Number VARCHAR(17) = CONVERT(VARCHAR(17), @LastNumber + 1);
                SELECT 'NCC' + CASE WHEN LEN(@Number) < 3
                    THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
                    ELSE @Number END;
            """)
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("SQL Server không trả về mã nhà cung cấp dự kiến.")
            conn.commit()
            return str(row[0])
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def save_supplier(self, data, supplier_code=None):
        """Gọi Stored Procedure thêm/cập nhật nhà cung cấp."""
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @SupplierCode VARCHAR(20) = ?;
                DECLARE @Name NVARCHAR(100) = ?;
                DECLARE @Phone VARCHAR(15) = ?;
                DECLARE @Address NVARCHAR(255) = ?;
                DECLARE @TaxCode VARCHAR(20) = ?;
                EXEC dbo.sp_LuuNhaCungCap
                    @MANCC = @SupplierCode,
                    @TENNCC = @Name,
                    @SDT = @Phone,
                    @DIACHI = @Address,
                    @MST = @TaxCode;
            """,
                str(supplier_code).strip() if supplier_code else None,
                data["name"], data.get("phone"), data.get("address"), data.get("tax"),
            )
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("Stored Procedure không trả về mã nhà cung cấp.")
            code = str(row[0])
            conn.commit()
            return code
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def set_supplier_status(self, supplier_code, inactive):
        """Gọi Stored Procedure bật/tắt trạng thái nhà cung cấp."""
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute(
                "EXEC dbo.sp_DoiTrangThaiNhaCungCap @MANCC = ?, @IS_DELETED = ?",
                str(supplier_code), 1 if inactive else 0,
            )
            row = cursor.fetchone()
            changed = bool(row and row[0])
            conn.commit()
            return changed
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
