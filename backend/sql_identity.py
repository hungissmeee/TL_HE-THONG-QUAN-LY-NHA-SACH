"""Xác thực và đọc danh tính/role SQL Server bằng đúng SQL Login của nhân viên."""

from __future__ import annotations

from database.connection import Database
from backend.permissions import SQL_ROLE_TO_DISPLAY, permissions_for


class IdentityError(PermissionError):
    pass


def connect_as_sql_login(username: str, password: str) -> Database:
    db = Database()
    db.connect(username, password)
    return db


def read_sql_principal(db: Database, expected_username: str) -> dict:
    connection = db.get_connection()
    if connection is None:
        raise IdentityError("Phiên SQL Server chưa được kết nối.")

    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT
                LTRIM(RTRIM(ORIGINAL_LOGIN())) AS ORIGINAL_LOGIN,
                IS_ROLEMEMBER(N'db_owner') AS IS_DB_OWNER,
                IS_ROLEMEMBER(N'rl_QuanLy') AS IS_MANAGER,
                IS_ROLEMEMBER(N'rl_ThuNgan') AS IS_CASHIER,
                IS_ROLEMEMBER(N'rl_NhanVienKho') AS IS_STOCK,
                IS_ROLEMEMBER(N'rl_KeToan') AS IS_ACCOUNTANT,
                E.MANV, E.TENNV, E.VAITRO, E.SDT
            FROM (VALUES (LTRIM(RTRIM(ORIGINAL_LOGIN())))) L(USERNAME)
            LEFT JOIN dbo.NHAN_VIEN E ON E.MANV = L.USERNAME;
        """)
        identity = cursor.fetchone()
        if identity is None:
            raise IdentityError("Không xác định được danh tính SQL Server.")

        actual_login = str(identity[0] or "").strip()
        if actual_login.casefold() != str(expected_username or "").strip().casefold():
            raise IdentityError("Danh tính SQL Server không khớp phiên đăng nhập.")

        if actual_login.casefold() == "admin":
            if int(identity[1] or 0) != 1:
                raise IdentityError("Tài khoản admin không có quyền db_owner.")
            role = "Quản trị hệ thống"
        else:
            memberships = [
                role_name
                for role_name, value in zip(
                    ("rl_QuanLy", "rl_ThuNgan", "rl_NhanVienKho", "rl_KeToan"),
                    identity[2:6],
                )
                if value is not None and int(value) == 1
            ]
            if len(memberships) != 1:
                raise IdentityError("Tài khoản không có đúng một vai trò ứng dụng hợp lệ.")
            role = SQL_ROLE_TO_DISPLAY[memberships[0]]

        employee = identity[6:10]
        if employee[0] is None:
            raise IdentityError("Tài khoản SQL chưa được liên kết với hồ sơ nhân viên.")
        if str(employee[0] or "").strip().casefold() != actual_login.casefold():
            raise IdentityError("Mã nhân viên không khớp SQL Login.")

        employee_role = str(employee[2] or "").strip()
        if employee_role.casefold() != role.casefold():
            raise IdentityError("Vai trò trong hồ sơ nhân viên không khớp vai trò SQL Server.")

        user = {
            "username": actual_login,
            "employee_code": str(employee[0]),
            "employee_name": str(employee[1]),
            "role": role,
            "phone": str(employee[3]) if employee[3] is not None else None,
        }
        return {"user": user, "permissions": permissions_for(actual_login, role)}
    finally:
        cursor.close()
