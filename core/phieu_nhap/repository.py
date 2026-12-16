"""Repository SQL cho nghiệp vụ phiếu nhập kho."""

import json
from core.sql_support import resolve_connection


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
                DECLARE @EmployeeCode VARCHAR(20) = ?;
                DECLARE @IsAdmin BIT = ?;

                IF @IsAdmin = 1
                BEGIN
                    SELECT
                        NV.MANV,
                        CASE
                            WHEN NV.MANV IS NULL THEN N'Admin'
                            ELSE COALESCE(NV.TENNV, NV.MANV)
                        END AS TENNV,
                        CASE
                            WHEN NV.MANV IS NULL THEN N'Quản lý'
                            ELSE COALESCE(NV.VAITRO, N'')
                        END AS VAITRO
                    FROM (VALUES (1)) AS V(N)
                    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = @EmployeeCode;
                END
                ELSE
                BEGIN
                    SELECT MANV, TENNV, VAITRO
                    FROM dbo.NHAN_VIEN
                    WHERE MANV = @EmployeeCode;
                END;
            """, str(username or "").strip(), int(bool(is_admin)))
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
            cursor.execute("EXEC dbo.sp_DanhSachNhaCungCap @ChiChoPhieuNhap = 1")
            return [
                (str(row[0]), str(row[1] or ""))
                for row in cursor.fetchall()
            ]
        finally:
            cursor.close()

    def list_products_for_import(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    V.MASP, V.TENSP, V.DVT, V.GIANHAP,
                    V.SLTON, V.VAT, V.BARCODE, V.ISBN, V.NAMXB,
                    V.TENNXB, V.NGAYSX, V.TENTH, V.XUATXU,
                    (SELECT STRING_AGG(TG.TENTG, N', ')
                     FROM dbo.THUOC_TG TTG
                     INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                     WHERE TTG.MASP = V.MASP) AS AUTHORS,
                    (SELECT STRING_AGG(TL.TENTL, N', ')
                     FROM dbo.THUOC_TL TTL
                     INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                     WHERE TTL.MASP = V.MASP) AS GENRES,
                    A.URL_ANH
                FROM dbo.vw_ThongTinSanPham V
                OUTER APPLY (
                    SELECT TOP (1) URL_ANH
                    FROM dbo.ANH_SAN_PHAM
                    WHERE MASP = V.MASP
                    ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
                ) A
                WHERE V.IS_DELETED = 0
                ORDER BY V.TENSP, V.MASP
            """)
            keys = (
                "masp", "tensp", "dvt", "price", "stock", "vat", "barcode", "isbn",
                "publication_year", "publisher", "manufactured_at", "brand",
                "brand_origin", "authors", "genres", "image_url",
            )
            return [dict(zip(keys, row)) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def list_imports(self, start_date, end_date, keyword=""):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @TuNgay DATE = ?;
                DECLARE @DenNgay DATE = ?;
                DECLARE @TuKhoa NVARCHAR(100) = ?;
                IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
                    THROW 51430, N'Khoảng ngày lọc phiếu nhập không hợp lệ.', 1;
                SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');
                SELECT V.MAPN, V.NGAYNHAP, V.MANV, V.TENNV,
                       V.MANCC, V.TENNCC, V.LOAIPHIEUNHAP,
                       V.SHDNCC, V.TONGTRIGIA, ISNULL(V.TRANGTHAI, 1)
                FROM dbo.vw_DanhSachPhieuNhap V
                WHERE V.NGAYNHAP >= @TuNgay
                  AND V.NGAYNHAP < DATEADD(DAY, 1, @DenNgay)
                  AND (
                    @TuKhoa IS NULL OR V.MAPN LIKE N'%' + @TuKhoa + N'%'
                    OR V.SHDNCC LIKE N'%' + @TuKhoa + N'%'
                    OR V.MANV LIKE N'%' + @TuKhoa + N'%'
                    OR V.TENNV LIKE N'%' + @TuKhoa + N'%'
                    OR V.MANCC LIKE N'%' + @TuKhoa + N'%'
                    OR V.TENNCC LIKE N'%' + @TuKhoa + N'%'
                  )
                ORDER BY V.NGAYNHAP DESC, V.MAPN DESC;
            """, start_date, end_date, str(keyword or "").strip() or None)
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_import_detail(self, import_code, include_return_history=True):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    PN.MAPN, PN.NGAYNHAP, PN.LOAIPHIEUNHAP, PN.SHDNCC,
                    T.TONGTRIGIA, PN.MANV, NV.TENNV, PN.MANCC,
                    NCC.TENNCC, NCC.SDT, NCC.DIACHI, NCC.MST, PN.TRANGTHAI
                FROM dbo.PHIEU_NHAP PN
                LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PN.MANV
                LEFT JOIN dbo.NHA_CUNG_CAP NCC ON NCC.MANCC = PN.MANCC
                OUTER APPLY (
                    SELECT SUM(CAST(CT.SOLUONG * CT.DONGIA AS DECIMAL(28,2))) AS TONGTRIGIA
                    FROM dbo.CHI_TIET_PHIEU_NHAP CT WHERE CT.MAPN = PN.MAPN
                ) T
                WHERE PN.MAPN = ?;
            """, str(import_code))
            row = cursor.fetchone()
            if row is None:
                raise LookupError("Không tìm thấy phiếu nhập.")

            header = dict(zip(
                ("mapn", "ngaynhap", "loai", "shdncc", "total", "manv",
                 "tennv", "mancc", "tenncc", "sdt", "diachi", "mst", "status"),
                row,
            ))

            cursor.execute("""
                SELECT
                    CT.MASP, CT.TENSP, CT.DVT, CT.SOLUONG, CT.DONGIA, CT.VAT,
                    V.ISBN, V.NAMXB, V.TENNXB, V.NGAYSX, V.TENTH, V.XUATXU,
                    (SELECT STRING_AGG(TG.TENTG, N', ')
                     FROM dbo.THUOC_TG TTG
                     INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                     WHERE TTG.MASP = CT.MASP) AS AUTHORS,
                    (SELECT STRING_AGG(TL.TENTL, N', ')
                     FROM dbo.THUOC_TL TTL
                     INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                     WHERE TTL.MASP = CT.MASP) AS GENRES,
                    A.URL_ANH
                FROM dbo.vw_ChiTietPhieuNhap CT
                LEFT JOIN dbo.vw_ThongTinSanPham V ON V.MASP = CT.MASP
                OUTER APPLY (
                    SELECT TOP (1) URL_ANH
                    FROM dbo.ANH_SAN_PHAM
                    WHERE MASP = CT.MASP
                    ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
                ) A
                WHERE CT.MAPN = ?
                ORDER BY CT.TENSP, CT.MASP;
            """, str(import_code))
            keys = (
                "masp", "tensp", "dvt", "quantity", "price", "vat",
                "isbn", "publication_year", "publisher", "manufactured_at",
                "brand", "brand_origin", "authors", "genres", "image_url",
            )
            items = [dict(zip(keys, detail)) for detail in cursor.fetchall()]

            header["has_later_stock_movement"] = False
            if int(header.get("status") or 0) == 1 and items:
                cursor.execute(
                    "EXEC dbo.sp_KiemTraLichSuKhoSauPhieuNhap ?, ?",
                    str(import_code),
                    int(bool(include_return_history)),
                )
                later_movements = {
                    str(history[0]): bool(history[1])
                    for history in cursor.fetchall()
                }
                for item in items:
                    item["has_later_movement"] = later_movements.get(
                        str(item["masp"]), False
                    )
                    header["has_later_stock_movement"] = (
                        header["has_later_stock_movement"]
                        or item["has_later_movement"]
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
