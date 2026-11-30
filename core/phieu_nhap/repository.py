"""Repository SQL cho nghiệp vụ phiếu nhập kho."""

import json
from decimal import Decimal, ROUND_HALF_UP

from core.sql_support import assert_employee_identity, resolve_connection


class PhieuNhapRepository:
    """Truy vấn và giao dịch phiếu nhập, không phụ thuộc PySide6."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def _connection(self):
        return resolve_connection(self.connection_source)

    def get_employee(self, username, is_admin=False):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT MANV, TENNV, VAITRO
                FROM dbo.NHAN_VIEN WHERE MANV = ?
            """, username)
            row = cursor.fetchone()
            if row is None and not is_admin:
                raise LookupError(
                    "Tài khoản đăng nhập chưa có hồ sơ tương ứng trong NHAN_VIEN."
                )
            return {
                "manv": row[0] if row else None,
                "tennv": (row[1] or row[0]) if row else "Admin",
                "vaitro": (row[2] or "") if row else "Quản lý",
            }
        finally:
            cursor.close()

    def list_suppliers_for_import(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT MANCC, TENNCC FROM dbo.NHA_CUNG_CAP
                WHERE ISNULL(IS_DELETED, 0) = 0
                ORDER BY TENNCC, MANCC
            """)
            return [(str(r[0]), str(r[1] or "")) for r in cursor.fetchall()]
        finally:
            cursor.close()

    def list_products_for_import(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT MASP, TENSP, DVT, GIANHAP,
                       SLTON, VAT, BARCODE, ISBN
                FROM dbo.vw_ThongTinSanPham
                WHERE IS_DELETED = 0
                ORDER BY TENSP, MASP
            """)
            keys = ("masp", "tensp", "dvt", "price", "stock", "vat", "barcode", "isbn")
            return [dict(zip(keys, row)) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def list_imports(self, start_date, end_date, keyword=""):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            sql = """
                SELECT V.MAPN, V.NGAYNHAP, V.MANV, V.TENNV,
                       V.MANCC, V.TENNCC, V.LOAIPHIEUNHAP,
                       V.SHDNCC, V.TONGTRIGIA, ISNULL(V.TRANGTHAI, 1)
                FROM dbo.vw_DanhSachPhieuNhap V
                WHERE V.NGAYNHAP >= ?
                  AND V.NGAYNHAP < DATEADD(DAY, 1, CAST(? AS date))
            """
            params = [start_date, end_date]
            keyword = str(keyword or "").strip()
            if keyword:
                like = f"%{keyword}%"
                sql += """
                    AND (V.MAPN LIKE ? OR V.SHDNCC LIKE ? OR V.MANV LIKE ?
                         OR V.TENNV LIKE ? OR V.MANCC LIKE ? OR V.TENNCC LIKE ?)
                """
                params.extend([like] * 6)
            sql += " ORDER BY V.NGAYNHAP DESC, V.MAPN DESC"
            cursor.execute(sql, *params)
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_import_detail(self, import_code, include_return_history=True):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT PN.MAPN, PN.NGAYNHAP, PN.LOAIPHIEUNHAP, PN.SHDNCC,
                       PN.TONGTRIGIA, PN.MANV, NV.TENNV, PN.MANCC,
                       NCC.TENNCC, NCC.SDT, NCC.DIACHI, NCC.MST, PN.TRANGTHAI
                FROM dbo.PHIEU_NHAP PN
                LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PN.MANV
                LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC
                WHERE PN.MAPN = ?
            """, import_code)
            row = cursor.fetchone()
            if row is None:
                raise LookupError("Không tìm thấy phiếu nhập.")
            header = dict(zip(
                ("mapn", "ngaynhap", "loai", "shdncc", "total", "manv",
                 "tennv", "mancc", "tenncc", "sdt", "diachi", "mst", "status"),
                row
            ))
            cursor.execute("""
                SELECT MASP, TENSP, DVT, SOLUONG, DONGIA, VAT
                FROM dbo.vw_ChiTietPhieuNhap
                WHERE MAPN = ?
                ORDER BY TENSP, MASP
            """, import_code)
            items = [
                dict(zip(("masp", "tensp", "dvt", "quantity", "price", "vat"), detail))
                for detail in cursor.fetchall()
            ]
            header["has_later_stock_movement"] = False
            if int(header.get("status") or 0) == 1:
                for item in items:
                    item["has_later_movement"] = self._has_later_stock_movement(
                        cursor, import_code, item["masp"], header["ngaynhap"],
                        include_return_history=include_return_history,
                    )
                    header["has_later_stock_movement"] = (
                        header["has_later_stock_movement"] or item["has_later_movement"]
                    )
                if not include_return_history:
                    # Không thể xác minh lịch sử đổi trả bằng quyền hiện tại:
                    # khóa an toàn chi tiết và hủy, nhưng vẫn cho sửa thông tin chung.
                    header["history_check_incomplete"] = True
                    header["has_later_stock_movement"] = True
            else:
                for item in items:
                    item["has_later_movement"] = False
            return {"header": header, "items": items}
        finally:
            cursor.close()

    @staticmethod
    def _has_later_stock_movement(
        cursor, import_code, product_code, import_date,
        include_return_history=True
    ):
        """Kiểm tra phát sinh kho sau phiếu theo từng sản phẩm."""
        if import_date is None:
            return False
        return_sql = ""
        params = [
            import_code, product_code, import_date,
            product_code, import_date,
        ]
        if include_return_history:
            return_sql = """
                UNION ALL
                SELECT PDT.NGAY_DOI_TRA AS NGAY_GIAO_DICH
                FROM dbo.PHIEU_DOI_TRA PDT
                INNER JOIN dbo.CHI_TIET_DOI_TRA CT ON CT.MAPDT = PDT.MAPDT
                WHERE CT.MASP = ?
                  AND PDT.NGAY_DOI_TRA > ?
                  AND (
                      ISNULL(CT.TINHTRANGHANG, 0) = 1
                      OR ISNULL(CT.HINH_THUC_XU_LY, 0) = 1
                  )
            """
            params.extend([product_code, import_date])
        cursor.execute(f"""
            SELECT TOP (1) 1
            FROM (
                SELECT PN.NGAYNHAP AS NGAY_GIAO_DICH
                FROM dbo.PHIEU_NHAP PN
                INNER JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MAPN = PN.MAPN
                WHERE PN.MAPN <> ?
                  AND ISNULL(PN.TRANGTHAI, 1) = 1
                  AND CT.MASP = ?
                  AND PN.NGAYNHAP > ?

                UNION ALL
                SELECT HD.NGAYLAP AS NGAY_GIAO_DICH
                FROM dbo.HOA_DON HD
                INNER JOIN dbo.CHI_TIET_HOA_DON CT ON CT.MAHD = HD.MAHD
                WHERE ISNULL(HD.TRANGTHAI, 0) = 1
                  AND CT.MASP = ?
                  AND HD.NGAYLAP > ?
                {return_sql}
            ) AS GIAO_DICH
            WHERE NGAY_GIAO_DICH IS NOT NULL
        """, *params)
        return cursor.fetchone() is not None

    @staticmethod
    def _assert_header_edit_permission(status, username, role, is_admin=False):
        """Quản lý/nhân viên kho được sửa thông tin chung trên phiếu còn hiệu lực."""
        if int(status or 0) != 1:
            raise ValueError("Phiếu nhập đã bị hủy, không được chỉnh sửa nữa.")
        role = str(role or "").strip().casefold()
        username = str(username or "").strip()
        admin = bool(is_admin) or username.casefold() == "admin"
        if not (admin or role in {"quản lý", "nhân viên kho"}):
            raise PermissionError(
                "Chỉ Quản lý, Nhân viên kho hoặc Admin được sửa thông tin chung phiếu nhập."
            )

    @staticmethod
    def _assert_modify_permission(header, username, role, is_admin=False):
        """Sửa chi tiết theo quyền SQL hiện tại; thời hạn 5 phút chỉ áp dụng cho hủy phiếu."""
        status, _owner, _within_five_minutes = header
        if int(status or 0) != 1:
            raise ValueError("Phiếu nhập đã bị hủy, không được chỉnh sửa nữa.")
        role = str(role or "").strip().casefold()
        username = str(username or "").strip()
        admin = bool(is_admin) or username.casefold() == "admin"
        manager = role == "quản lý"
        warehouse = role == "nhân viên kho"
        if not (admin or manager or warehouse):
            raise PermissionError("Tài khoản không có quyền chỉnh sửa chi tiết phiếu nhập.")

    def update_import_header(
        self, import_code, supplier_code, supplier_invoice,
        username, role, is_admin=False
    ):
        """Gọi Stored Procedure cập nhật nhà cung cấp và số hóa đơn NCC."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @ImportCode VARCHAR(20) = ?;
                DECLARE @SupplierCode VARCHAR(20) = ?;
                DECLARE @SupplierInvoice VARCHAR(50) = ?;
                DECLARE @EmployeeCode VARCHAR(20) = ?;

                EXEC dbo.sp_SuaThongTinPhieuNhap
                    @MAPN = @ImportCode,
                    @MANCC = @SupplierCode,
                    @SHDNCC = @SupplierInvoice,
                    @MANV = @EmployeeCode;
            """,
                str(import_code), str(supplier_code),
                supplier_invoice, str(username or "").strip(),
            )
            row = cursor.fetchone()
            if row is None or not bool(row[0]):
                raise RuntimeError("Stored Procedure không xác nhận cập nhật phiếu nhập.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def update_import_details(
        self, import_code, items, total, username, role, is_admin=False
    ):
        """Gọi Stored Procedure đồng bộ chi tiết, tồn kho và giá nhập bình quân."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            details = [
                {
                    "product_code": str(item["product_code"]),
                    "quantity": int(item["quantity"]),
                    "price": str(item["price"]),
                    "vat": str(item["vat"]),
                }
                for item in items
            ]
            details_json = json.dumps(details, ensure_ascii=False, separators=(",", ":"))
            cursor.execute("""
                DECLARE @ImportCode VARCHAR(20) = ?;
                DECLARE @EmployeeCode VARCHAR(20) = ?;
                DECLARE @Details NVARCHAR(MAX) = ?;

                EXEC dbo.sp_SuaChiTietPhieuNhap
                    @MAPN = @ImportCode,
                    @MANV = @EmployeeCode,
                    @ChiTietJson = @Details;
            """, str(import_code), str(username or "").strip(), details_json)
            row = cursor.fetchone()
            if row is None or not bool(row[0]):
                raise RuntimeError("Stored Procedure không xác nhận sửa chi tiết phiếu nhập.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    @staticmethod
    def _next_import_code(cursor):
        cursor.execute("""
            SELECT COALESCE(MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAPN, 3, 18))), 0)
            FROM dbo.PHIEU_NHAP WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MAPN, 2)) = 'PN'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MAPN, 3, 18)) IS NOT NULL
        """)
        code = f"PN{int(cursor.fetchone()[0] or 0) + 1:06d}"
        if len(code) > 20:
            raise ValueError("Đã vượt giới hạn độ dài mã phiếu nhập.")
        return code

    def create_import(self, payload):
        """Gọi Stored Procedure tạo phiếu nhập và cập nhật tồn/giá nhập bình quân."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            items = [
                {
                    "product_code": str(item["product_code"]),
                    "quantity": int(item["quantity"]),
                    "price": str(item["price"]),
                    "vat": str(item["vat"]),
                }
                for item in payload["items"]
            ]
            details_json = json.dumps(items, ensure_ascii=False, separators=(",", ":"))
            employee_code = str(payload.get("employee_code") or "").strip() or None

            cursor.execute("""
                DECLARE @SupplierCode VARCHAR(20) = ?;
                DECLARE @SupplierInvoice VARCHAR(50) = ?;
                DECLARE @ImportType NVARCHAR(50) = ?;
                DECLARE @EmployeeCode VARCHAR(20) = ?;
                DECLARE @Details NVARCHAR(MAX) = ?;

                EXEC dbo.sp_TaoPhieuNhap
                    @MANCC = @SupplierCode,
                    @SHDNCC = @SupplierInvoice,
                    @LOAIPHIEUNHAP = @ImportType,
                    @MANV = @EmployeeCode,
                    @ChiTietJson = @Details;
            """,
                payload["supplier_code"],
                payload.get("supplier_invoice"),
                payload["import_type"],
                employee_code,
                details_json,
            )
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("Stored Procedure không trả về mã phiếu nhập.")
            import_code = str(row[0])
            conn.commit()
            return import_code
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def cancel_import(self, import_code, username, role, is_admin=False):
        """Gọi Stored Procedure kiểm tra lịch sử và hoàn tác nhập kho/giá vốn."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @ImportCode VARCHAR(20) = ?;
                DECLARE @EmployeeCode VARCHAR(20) = ?;
                EXEC dbo.sp_HuyPhieuNhap
                    @MAPN = @ImportCode,
                    @MANV = @EmployeeCode;
            """, str(import_code), str(username or "").strip())
            row = cursor.fetchone()
            if row is None or not bool(row[0]):
                raise RuntimeError("Stored Procedure không xác nhận hủy phiếu nhập.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
