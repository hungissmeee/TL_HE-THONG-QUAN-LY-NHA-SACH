"""Repository SQL và transaction cho nghiệp vụ hóa đơn bán hàng."""

import json

from core.sql_support import resolve_connection


class HoaDonRepository:
    """Truy vấn, xác thực và ghi nhận hóa đơn."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def _connection(self):
        return resolve_connection(self.connection_source)

    def get_employee_and_active_shift(self, username, is_admin=False):
        """Lấy hồ sơ nhân viên và ca hiện tại bằng SELECT có tham số."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            if is_admin:
                cursor.execute("""
                    SELECT
                        NV.MANV,
                        CASE WHEN NV.MANV IS NULL THEN N'Admin'
                             ELSE COALESCE(NV.TENNV, NV.MANV) END,
                        COALESCE(NV.VAITRO, N'Quản trị hệ thống'),
                        CAST(NULL AS INT), CAST(NULL AS INT),
                        CAST(NULL AS DATETIME), CAST(NULL AS TIME), CAST(NULL AS TIME)
                    FROM (VALUES (1)) AS V(N)
                    LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = ?;
                """, str(username or "").strip())
            else:
                cursor.execute("""
                    DECLARE @Now DATETIME2(7) = DATEADD(HOUR, 7, SYSUTCDATETIME());
                    DECLARE @EmployeeCode VARCHAR(20) = ?;
                    SELECT TOP (1)
                        NV.MANV, NV.TENNV, NV.VAITRO,
                        C.MACA, C.SOCA, C.NGAYLAM, C.TGMO, C.TGDONG
                    FROM dbo.NHAN_VIEN NV
                    INNER JOIN dbo.LAMCA L ON L.MANV = NV.MANV
                    INNER JOIN dbo.vw_ThongTinCaLamViec C ON C.MACA = L.MACA
                    WHERE NV.MANV = @EmployeeCode
                      AND @Now >= C.StartAt
                      AND @Now < C.EndAt
                      AND C.TMCUOICA IS NULL
                    ORDER BY C.SOCA;
                """, str(username or "").strip())
            row = cursor.fetchone()
            if row is None:
                raise PermissionError(
                    "Bạn chưa đăng ký ca đang diễn ra. Chỉ nhân viên thuộc ca hiện tại mới được lập hóa đơn."
                )
            employee = {
                "manv": row[0],
                "tennv": (row[1] or row[0]) if row[0] else (row[1] or "Admin"),
                "vaitro": row[2] or "",
            }
            active_shift = None
            if row[3] is not None:
                active_shift = {
                    "maca": row[3], "soca": row[4], "ngaylam": row[5],
                    "tgmo": row[6], "tgdong": row[7],
                }
            return {"employee": employee, "active_shift": active_shift}
        finally:
            cursor.close()

    def get_employee_role(self, username):
        if str(username or "").strip().casefold() == "admin":
            return ""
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

    def list_active_promotions(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                IF USER_NAME() <> N'admin'
                   AND ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'), 0) <> 1
                   AND ISNULL(IS_ROLEMEMBER(N'rl_ThuNgan'), 0) <> 1
                    THROW 51129, N'Không có quyền xem khuyến mãi áp dụng cho hóa đơn.', 1;

                SELECT MAKM, TENKM, TYLEGIAM, DON_TOI_THIEU
                FROM dbo.CHUONG_TRINH_KM
                WHERE PHAM_VI IN ('pos','both')
                  AND DATEADD(HOUR, 7, SYSUTCDATETIME()) BETWEEN NGAYBD AND NGAYKT
                  AND IS_DELETED = 0
                ORDER BY TENKM;
            """)
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def sale_terms(self, codes):
        """Read authoritative price, tax and availability only for this basket."""
        cursor = self._connection().cursor()
        try:
            cursor.execute("""
                SELECT V.MASP, V.GIABAN, V.SL_KHA_DUNG, V.VAT
                FROM dbo.vw_ThongTinSanPham V
                WHERE V.IS_DELETED = 0 AND V.SL_KHA_DUNG > 0 AND V.GIABAN > 0
                  AND V.MASP IN (SELECT MASP FROM OPENJSON(?)
                                 WITH (MASP VARCHAR(20) '$'))
            """, json.dumps(list(dict.fromkeys(codes))))
            return {str(code): {"price": price, "stock": stock, "vat": vat}
                    for code, price, stock, vat in cursor.fetchall()}
        finally:
            cursor.close()

    def list_available_products(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    V.MASP, V.TENSP, V.DVT, V.GIABAN,
                    V.SL_KHA_DUNG, V.VAT, V.BARCODE, V.ISBN, V.NAMXB,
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
                WHERE V.IS_DELETED = 0 AND V.SL_KHA_DUNG > 0 AND V.GIABAN > 0
                ORDER BY dbo.fn_KhoaSapXepTuNhien(V.TENSP) COLLATE Vietnamese_CI_AS, V.MASP
            """)
            keys = (
                "masp", "tensp", "dvt", "price", "stock", "vat", "barcode", "isbn",
                "publication_year", "publisher", "manufactured_at", "brand",
                "brand_origin", "authors", "genres", "image_url",
            )
            return [dict(zip(keys, row)) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def list_invoices(self, start_date, end_date, keyword=""):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @TuNgay DATE = ?;
                DECLARE @DenNgay DATE = ?;
                DECLARE @TuKhoa NVARCHAR(100) = ?;
                IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
                    THROW 51128, N'Khoảng ngày lọc hóa đơn không hợp lệ.', 1;
                SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');
                SELECT V.MAHD, V.NGAYLAP, V.MANV, V.TENNV,
                       V.MACA, V.SOCA, V.TIENKHACHDUA,
                       V.TONG_THANH_TOAN, V.TRANGTHAI, V.PHUONG_THUC, V.MA_GIAO_DICH
                FROM dbo.vw_DanhSachHoaDon V
                WHERE V.NGAYLAP >= @TuNgay
                  AND V.NGAYLAP < DATEADD(DAY, 1, @DenNgay)
                  AND (
                    @TuKhoa IS NULL OR V.MAHD LIKE N'%' + @TuKhoa + N'%'
                    OR V.MANV LIKE N'%' + @TuKhoa + N'%'
                    OR V.MAKH LIKE N'%' + @TuKhoa + N'%' OR V.TENKH LIKE N'%' + @TuKhoa + N'%'
                    OR V.TENNV LIKE N'%' + @TuKhoa + N'%'
                    OR CONVERT(NVARCHAR(20), V.MACA) LIKE N'%' + @TuKhoa + N'%'
                    OR CONVERT(NVARCHAR(20), V.SOCA) LIKE N'%' + @TuKhoa + N'%'
                    OR V.THAM_CHIEU LIKE N'%' + @TuKhoa + N'%'
                    OR V.MA_GIAO_DICH LIKE N'%' + @TuKhoa + N'%'
                    OR V.MAKM LIKE N'%' + @TuKhoa + N'%'
                    OR V.TENKM LIKE N'%' + @TuKhoa + N'%'
                    OR EXISTS (
                        SELECT 1 FROM dbo.CHI_TIET_HOA_DON CT
                        INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
                        WHERE CT.MAHD = V.MAHD
                          AND (CT.MASP LIKE N'%' + @TuKhoa + N'%'
                               OR SP.TENSP LIKE N'%' + @TuKhoa + N'%')
                    )
                  )
                ORDER BY V.NGAYLAP DESC, V.MAHD DESC;
            """, start_date, end_date, str(keyword or "").strip() or None)
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_invoice_detail(self, invoice_code):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    HD.MAHD, HD.NGAYLAP, HD.TIENKHACHDUA,
                    HD.TRANGTHAI, HD.MANV, NV.TENNV, NV.VAITRO,
                    HD.MACA, C.SOCA, C.NGAYLAM, C.TGMO, C.TGDONG,
                    HD.MAKM, HD.TENKM, HD.TYLEGIAM,
                    HD.PHUONG_THUC, HD.THAM_CHIEU, HD.MA_GIAO_DICH, HD.MAKH, HD.TENKH
                FROM dbo.vw_DanhSachHoaDon HD
                LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = HD.MANV
                LEFT JOIN dbo.CA_LAM_VIEC C ON C.MACA = HD.MACA
                WHERE HD.MAHD = ?;
            """, str(invoice_code))
            row = cursor.fetchone()
            if row is None:
                raise LookupError("Không tìm thấy hóa đơn.")
            header = dict(zip(
                ("mahd", "ngaylap", "cash", "status", "manv", "tennv", "vaitro",
                 "maca", "soca", "ngaylam", "tgmo", "tgdong", "makm", "tenkm",
                 "discount_rate", "payment_method", "payment_ref", "transaction_no", "customer_code", "customer_name"),
                row,
            ))

            cursor.execute("""
                SELECT
                    CT.MASP, CT.TENSP, CT.DVT, CT.DONGIA, CT.SOLUONG, CT.VAT,
                    V.ISBN, V.NAMXB, V.TENNXB, V.NGAYSX, V.TENTH, V.XUATXU,
                    (SELECT STRING_AGG(TG.TENTG, N', ')
                     FROM dbo.THUOC_TG TTG
                     INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                     WHERE TTG.MASP = CT.MASP) AS AUTHORS,
                    (SELECT STRING_AGG(TL.TENTL, N', ')
                     FROM dbo.THUOC_TL TTL
                     INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                     WHERE TTL.MASP = CT.MASP) AS GENRES,
                    A.URL_ANH, V.BARCODE
                FROM dbo.vw_ChiTietHoaDon CT
                LEFT JOIN dbo.vw_ThongTinSanPham V ON V.MASP = CT.MASP
                OUTER APPLY (
                    SELECT TOP (1) URL_ANH
                    FROM dbo.ANH_SAN_PHAM
                    WHERE MASP = CT.MASP
                    ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
                ) A
                WHERE CT.MAHD = ?
                ORDER BY CT.MASP;
            """, str(invoice_code))
            items = []
            for item in cursor.fetchall():
                extra = lambda index: item[index] if len(item) > index else None
                items.append({
                    "masp": item[0],
                    "tensp": item[1] or "(Sản phẩm đã ngừng lưu thông)",
                    "dvt": item[2],
                    "price": item[3],
                    "quantity": item[4],
                    "vat": item[5],
                    "isbn": extra(6),
                    "publication_year": extra(7),
                    "publisher": extra(8),
                    "manufactured_at": extra(9),
                    "brand": extra(10),
                    "brand_origin": extra(11),
                    "authors": extra(12),
                    "genres": extra(13),
                    "image_url": extra(14),
                    "barcode": extra(15),
                })
            return {"header": header, "items": items}
        finally:
            cursor.close()

    def member_phone_suggestions(self, prefix):
        cursor = self._connection().cursor()
        try:
            cursor.execute("EXEC dbo.sp_GoiYSoDienThoaiTaiQuay ?", prefix)
            return [{"phone": row[0], "name": row[1]} for row in cursor.fetchall()]
        finally:
            cursor.close()

    def counter_member(self, email, phone, full_name):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("EXEC dbo.sp_HoiVienTaiQuay @Email=?, @SDT=?, @HoTen=?", email, phone, full_name)
            row = cursor.fetchone()
            conn.commit()
            return dict(zip(("code", "name", "tier", "orders", "spend"), row)) if row else None
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def create_invoice(self, payload, is_admin=False):
        """Gọi Stored Procedure tạo hóa đơn; Trigger chịu trách nhiệm trừ tồn kho."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            employee = payload.get("employee") or {}
            shift = payload.get("active_shift") or {}
            employee_code = str(employee.get("manv") or "").strip() or None
            shift_code = shift.get("maca")

            details = [
                {
                    "product_code": str(product_code),
                    "quantity": int(item["quantity"]),
                    "price": str(item["price"]),
                    "vat": str(item["vat"]),
                }
                for product_code, item in payload["cart"].items()
            ]
            details_json = json.dumps(details, ensure_ascii=False, separators=(",", ":"))

            cursor.execute("""
                DECLARE @EmployeeCode VARCHAR(20) = ?;
                DECLARE @ShiftCode INT = ?;
                DECLARE @Cash DECIMAL(15,2) = ?;
                DECLARE @PromotionCode VARCHAR(32) = ?;
                DECLARE @Details NVARCHAR(MAX) = ?;
                DECLARE @Method VARCHAR(20) = ?;

                EXEC dbo.sp_TaoHoaDon
                    @MANV = @EmployeeCode,
                    @MACA = @ShiftCode,
                    @TIENKHACHDUA = @Cash,
                    @MAKM = @PromotionCode,
                    @ChiTietJson = @Details,
                    @PhuongThuc = @Method, @MAKH = ?;
            """,
                employee_code,
                int(shift_code) if shift_code is not None else None,
                payload["cash"],
                payload.get("promotion_code"),
                details_json,
                payload.get("payment_method", "TIEN_MAT"),
                payload.get("customer_code"),
            )
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("Stored Procedure không trả về mã hóa đơn.")
            if payload.get("payment_method") in ("VNPAY", "VNPAY_TEST"):
                payment = dict(zip(("reference", "amount", "created_at", "expires_at"), row))
                conn.commit()
                return payment
            conn.commit()
            return str(row[0])
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def payments(self, reference=None, *, cancel=False):
        """SQL giới hạn giao dịch theo tài khoản đăng nhập tại quầy."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("EXEC dbo.sp_GiaoDichVnpayQuay @Ref=?, @Huy=?;", reference, cancel)
            keys = ("reference", "amount", "created_at", "expires_at", "status",
                    "mahd", "transaction_no", "username")
            rows = [dict(zip(keys, row)) for row in cursor.fetchall()]
            if cancel:
                conn.commit()
            return rows
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def cancel_invoice(self, invoice_code, username, role, is_admin=False):
        """Gọi Stored Procedure kiểm tra quyền, hủy hóa đơn và hoàn kho nguyên tử."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @InvoiceCode VARCHAR(20) = ?;
                DECLARE @EmployeeCode VARCHAR(20) = ?;
                EXEC dbo.sp_HuyHoaDon
                    @MAHD = @InvoiceCode,
                    @MANV = @EmployeeCode;
            """, str(invoice_code), str(username or "").strip())
            row = cursor.fetchone()
            if row is None or not bool(row[0]):
                raise RuntimeError("Stored Procedure không xác nhận hủy hóa đơn.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
