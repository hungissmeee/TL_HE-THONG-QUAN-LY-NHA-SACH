"""Repository hồ sơ nhân viên và tài khoản SQL Server.

Các thao tác quản trị Login/User chỉ dành cho phiên Desktop đăng nhập bằng
tài khoản admin. Không expose trực tiếp các thao tác này thành API Web.
"""

from core.sql_support import resolve_connection


ROLE_MAP = {
    "Quản lý": "rl_QuanLy",
    "Thu ngân": "rl_ThuNgan",
    "Nhân viên kho": "rl_NhanVienKho",
    "Kế toán": "rl_KeToan",
}
ROLE_DISPLAY_MAP = {sql_role: display for display, sql_role in ROLE_MAP.items()}


class NhanVienRepository:
    """SQL access cho NHAN_VIEN và SQL Server Login/Database User."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def _connection(self):
        return resolve_connection(self.connection_source)

    def _require_admin(self):
        username = str(getattr(self.connection_source, "username", "") or "")
        if username.strip().casefold() != "admin":
            raise PermissionError("Chỉ tài khoản admin được thực hiện chức năng này!")
        return self._connection()

    @staticmethod

    def quote_identifier(value):
        """Escape SQL Server identifier trước khi đưa vào DDL động."""
        return "[" + str(value).replace("]", "]]") + "]"

    @staticmethod

    def quote_literal(value):
        """Escape chuỗi literal T-SQL, dùng cho mật khẩu CREATE LOGIN."""
        return "N'" + str(value).replace("'", "''") + "'"

    def preview_next_employee_code(self):
        conn = self._require_admin()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @LastNumber BIGINT;
                SELECT @LastNumber = COALESCE(
                    MAX(TRY_CONVERT(BIGINT, SUBSTRING(MANV, 3, 18))), 0
                )
                FROM dbo.NHAN_VIEN
                WHERE UPPER(LEFT(MANV, 2)) = 'NV'
                  AND TRY_CONVERT(BIGINT, SUBSTRING(MANV, 3, 18)) IS NOT NULL;

                DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
                SELECT 'NV' + CASE WHEN LEN(@Number) < 3
                    THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
                    ELSE @Number END;
            """)
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("SQL Server không trả về mã nhân viên dự kiến.")
            conn.commit()
            return str(row[0])
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def list_employees(self, keyword=""):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @Keyword NVARCHAR(200) = ?;
                SET @Keyword = NULLIF(LTRIM(RTRIM(@Keyword)), N'');

                SELECT MANV, TENNV, VAITRO, SDT
                FROM dbo.NHAN_VIEN
                WHERE @Keyword IS NULL
                   OR MANV LIKE N'%' + @Keyword + N'%'
                   OR TENNV LIKE N'%' + @Keyword + N'%'
                ORDER BY MANV;
            """, str(keyword or "").strip() or None)
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_employee(self, employee_code):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT MANV, TENNV, VAITRO, SDT
                FROM dbo.NHAN_VIEN
                WHERE MANV = ?;
            """, str(employee_code or "").strip())
            row = cursor.fetchone()
            return tuple(row) if row else None
        finally:
            cursor.close()

    def get_employee_permissions(self, employee_code):
        conn = self._require_admin()
        cursor = conn.cursor()
        try:
            code = str(employee_code or "").strip()
            cursor.execute(
                "EXEC dbo.sp_ThongTinQuyenTaiKhoanNhanVien ?",
                code,
            )
            employee = cursor.fetchone()
            if employee is None:
                raise LookupError("Không tìm thấy nhân viên.")

            cursor.execute(
                "EXEC dbo.sp_DanhSachVaiTroCSDLNhanVien ?",
                code,
            )
            roles = {row[0] for row in cursor.fetchall()}

            current_role = employee[2]
            for sql_role, display_role in ROLE_DISPLAY_MAP.items():
                if sql_role in roles:
                    current_role = display_role
                    break

            return {
                "manv": employee[0],
                "tennv": employee[1],
                "vaitro": current_role,
                "sdt": employee[3],
                "account_exists": bool(employee[4]),
                "account_enabled": bool(employee[5]),
            }
        finally:
            cursor.close()

    def create_employee(self, data):
        """Sinh mã, tạo Login/User/role và lưu hồ sơ trong một transaction."""
        conn = self._require_admin()
        cursor = conn.cursor()
        try:
            cursor.execute("EXEC dbo.sp_DuKienMaNhanVien ?", 1)
            code_row = cursor.fetchone()
            if code_row is None or not code_row[0]:
                raise RuntimeError("Stored Procedure không trả về mã nhân viên dự kiến.")
            employee_code = str(code_row[0])
            self._create_account_with_cursor(
                cursor,
                employee_code,
                data["name"],
                data["role"],
                data.get("phone"),
                data["password"],
            )
            conn.commit()
            return employee_code
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def _resolve_database_name(self, cursor):
        """Lấy database đang cấu hình; fallback bằng hàm hệ thống SQL Server."""
        database_name = str(
            getattr(self.connection_source, "database", "") or ""
        ).strip()
        if database_name:
            return database_name

        cursor.execute("SELECT DB_NAME()")
        row = cursor.fetchone()
        database_name = str(row[0] or "").strip() if row else ""
        if not database_name:
            raise RuntimeError(
                "Không xác định được database hiện tại để tạo tài khoản nhân viên."
            )
        return database_name

    def _create_account_with_cursor(self, cursor, employee_code, name, role, phone, password):
        if role not in ROLE_MAP:
            raise ValueError("Vai trò không hợp lệ!")
        code = str(employee_code or "").strip()
        if not code:
            raise ValueError("Mã nhân viên không hợp lệ.")
        if code.casefold() == "admin":
            raise PermissionError("Không thể tạo hoặc thay đổi hồ sơ tài khoản admin.")

        cursor.execute(
            "EXEC dbo.sp_KiemTraTaiKhoanSQLNhanVien ?",
            code,
        )
        account = cursor.fetchone()
        if account is None:
            raise RuntimeError("Không thể kiểm tra trạng thái tài khoản SQL.")
        if bool(account[0]):
            raise ValueError("Tài khoản SQL đã tồn tại!")
        if bool(account[1]):
            raise ValueError("Database User đã tồn tại. Cần kiểm tra tài khoản cũ!")

        login = self.quote_identifier(code)
        password_literal = self.quote_literal(password)
        role_identifier = self.quote_identifier(ROLE_MAP[role])
        database_name = self.quote_identifier(
            self._resolve_database_name(cursor)
        )

        cursor.execute(f"""
            CREATE LOGIN {login}
            WITH PASSWORD = {password_literal},
                 CHECK_POLICY = ON,
                 CHECK_EXPIRATION = OFF,
                 DEFAULT_DATABASE = {database_name};
        """)
        cursor.execute(f"CREATE USER {login} FOR LOGIN {login};")
        cursor.execute(f"ALTER ROLE {role_identifier} ADD MEMBER {login};")

        cursor.execute("""
            EXEC dbo.sp_LuuHoSoNhanVien
                @MANV = ?,
                @TENNV = ?,
                @VAITRO = ?,
                @SDT = ?;
        """, code, name, role, phone)
        if cursor.fetchone() is None:
            raise RuntimeError("Stored Procedure không xác nhận lưu hồ sơ nhân viên.")

    def update_employee_role(self, employee_code, role):
        conn = self._require_admin()
        code = str(employee_code or "").strip()
        if not code or code.casefold() == "admin":
            raise PermissionError("Không được thay đổi vai trò tài khoản admin!")
        if role not in ROLE_MAP:
            raise ValueError("Vai trò không hợp lệ!")

        cursor = conn.cursor()
        member = self.quote_identifier(code)
        target_role = self.quote_identifier(ROLE_MAP[role])
        try:
            cursor.execute("EXEC dbo.sp_KiemTraTaiKhoanSQLNhanVien ?", code)
            account = cursor.fetchone()
            if account is None or not bool(account[1]):
                raise LookupError("Nhân viên chưa có tài khoản SQL Server!")

            cursor.execute(
                "EXEC dbo.sp_DanhSachVaiTroCSDLNhanVien ?",
                code,
            )
            for row in cursor.fetchall():
                old_role = self.quote_identifier(row[0])
                if str(row[0]).casefold() == "public":
                    continue
                cursor.execute(
                    f"ALTER ROLE {old_role} DROP MEMBER {member}"
                )

            cursor.execute(
                f"ALTER ROLE {target_role} ADD MEMBER {member}"
            )
            cursor.execute("""
                EXEC dbo.sp_CapNhatVaiTroNhanVien
                    @MANV = ?,
                    @VAITRO = ?;
            """, code, role)
            if cursor.fetchone() is None:
                raise RuntimeError("Stored Procedure không xác nhận cập nhật vai trò nhân viên.")
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def set_account_enabled(self, employee_code, enabled):
        conn = self._require_admin()
        code = str(employee_code or "").strip()
        if not code or code.casefold() == "admin":
            raise PermissionError(
                "Không thể ngưng hoạt động hoặc thay đổi tài khoản admin!"
            )
        if not isinstance(enabled, bool):
            raise ValueError("Trạng thái tài khoản phải là True hoặc False!")

        cursor = conn.cursor()
        login = self.quote_identifier(code)
        try:
            cursor.execute("EXEC dbo.sp_KiemTraTaiKhoanSQLNhanVien ?", code)
            account = cursor.fetchone()
            if account is None or not bool(account[2]):
                raise LookupError("Tài khoản SQL Server không tồn tại!")

            currently_enabled = not bool(account[3])
            if currently_enabled == enabled:
                return False

            action = "ENABLE" if enabled else "DISABLE"
            cursor.execute(f"ALTER LOGIN {login} {action}")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def delete_account(self, employee_code):
        """Xóa SQL User/Login nhưng giữ lại hồ sơ và lịch sử nhân viên."""
        conn = self._require_admin()
        code = str(employee_code or "").strip()
        if not code or code.casefold() == "admin":
            raise PermissionError("Không thể xóa tài khoản admin!")

        cursor = conn.cursor()
        login = self.quote_identifier(code)
        try:
            cursor.execute("EXEC dbo.sp_KiemTraTaiKhoanSQLNhanVien ?", code)
            account = cursor.fetchone()
            if account is None or not bool(account[2]):
                raise LookupError("Tài khoản SQL không tồn tại!")

            if bool(account[1]):
                cursor.execute(f"DROP USER {login}")

            cursor.execute(f"DROP LOGIN {login}")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

