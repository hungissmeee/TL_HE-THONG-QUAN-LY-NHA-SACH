"""Repository SQL/transaction cho nghiệp vụ đổi trả."""

import json
from decimal import Decimal

from core.sql_support import resolve_connection, restore_and_activate_product
from core.doi_tra.calculation import calculate_invoice_refund


class ReturnRepository:
    """Đọc/ghi phiếu đổi trả và đảo kho trong transaction."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def _connection(self):
        return resolve_connection(self.connection_source)

    @staticmethod
    def ensure_manager(cursor, username, is_admin=False):
        """Xác nhận quyền từ SQL role và hồ sơ nhân viên; Admin được miễn hồ sơ."""
        cursor.execute("""
            SELECT CASE
                WHEN USER_NAME() = N'admin' THEN 1
                WHEN IS_ROLEMEMBER(N'rl_QuanLy') = 1
                 AND EXISTS (
                     SELECT 1 FROM dbo.NHAN_VIEN
                     WHERE MANV = USER_NAME()
                       AND MANV = ? AND VAITRO = N'Quản lý'
                 )
                THEN 1 ELSE 0
            END
        """, str(username or "").strip())
        row = cursor.fetchone()
        if row is None or int(row[0] or 0) != 1:
            raise PermissionError(
                "Chỉ tài khoản Quản lý/Admin được xử lý đổi trả."
            )
        return "admin" if str(username or "").strip().casefold() == "admin" else str(username or "").strip()

    def get_employee_role(self, username):
        if str(username or "").strip().casefold() == "admin":
            return ""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT VAITRO FROM dbo.NHAN_VIEN WHERE MANV = ?",
                username,
            )
            row = cursor.fetchone()
            return str(row[0] or "").strip() if row else ""
        finally:
            cursor.close()

    def list_eligible_invoices(self):
        """Chỉ hóa đơn có hiệu lực phát sinh trong ngày hiện tại."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT MAHD, NGAYLAP
                FROM dbo.HOA_DON
                WHERE ISNULL(TRANGTHAI, 0) = 1
                  AND NGAYLAP >= CONVERT(date, SYSDATETIME())
                  AND NGAYLAP < DATEADD(day, 1, CONVERT(date, SYSDATETIME()))
                ORDER BY NGAYLAP DESC, MAHD DESC
            """)
            return [(str(row[0]), row[1]) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_invoice_items(self, invoice_code):
        """Lấy dòng hàng gốc, số lượng đã xử lý và số lượng đã hoàn tiền."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT HD.NGAYLAP, ISNULL(KM.TYLEGIAM, 0)
                FROM dbo.HOA_DON HD
                LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
                WHERE HD.MAHD = ?
                  AND ISNULL(HD.TRANGTHAI, 0) = 1
                  AND CAST(HD.NGAYLAP AS date) = CAST(SYSDATETIME() AS date)
            """, invoice_code)
            header = cursor.fetchone()
            if header is None:
                raise ValueError("Hóa đơn không còn đủ điều kiện đổi trả.")

            discount_rate = Decimal(str(header[1] or 0))
            cursor.execute("""
                SELECT
                    CT.MASP,
                    COALESCE(SP.TENSP, N'(Sản phẩm không còn trong danh mục)'),
                    COALESCE(SP.DVT, N''),
                    COALESCE(CT.SOLUONG, 0),
                    COALESCE(R.DA_XU_LY, 0),
                    COALESCE(R.DA_HOAN_TIEN, 0),
                    COALESCE(CT.DONGIA, 0)
                FROM dbo.CHI_TIET_HOA_DON CT
                LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
                OUTER APPLY (
                    SELECT
                        SUM(COALESCE(CTDT.SOLUONG, 0)) AS DA_XU_LY,
                        SUM(
                            CASE WHEN ISNULL(CTDT.HINH_THUC_XU_LY, 0) = 0
                                 THEN COALESCE(CTDT.SOLUONG, 0)
                                 ELSE 0 END
                        ) AS DA_HOAN_TIEN
                    FROM dbo.PHIEU_DOI_TRA PDT
                    INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT
                        ON CTDT.MAPDT = PDT.MAPDT
                    WHERE PDT.MAHD = CT.MAHD
                      AND CTDT.MASP = CT.MASP
                ) R
                WHERE CT.MAHD = ?
                ORDER BY CT.MASP
            """, invoice_code)

            items = []
            for row in cursor.fetchall():
                purchased = int(row[3] or 0)
                processed = int(row[4] or 0)
                refunded = int(row[5] or 0)
                items.append({
                    "product_code": str(row[0]),
                    "product_name": str(row[1] or ""),
                    "unit": str(row[2] or ""),
                    "purchased": purchased,
                    "processed": processed,
                    "refunded": refunded,
                    "remaining": max(purchased - processed, 0),
                    "original_price": Decimal(str(row[6] or 0)),
                })
            return {
                "invoice_code": invoice_code,
                "invoice_date": header[0],
                "discount_rate": discount_rate,
                "items": items,
            }
        finally:
            cursor.close()

    def list_returns(self, start_date, end_date, keyword=""):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            sql = """
                SELECT
                    PDT.MAPDT, PDT.NGAY_DOI_TRA, COALESCE(PDT.MAHD, ''),
                    COALESCE(NV.TENNV, PDT.MANV, ''), COALESCE(PDT.LY_DO, ''),
                    COALESCE(CT.TONG_SOLUONG, 0), COALESCE(PDT.TONG_TIEN_HOAN, 0)
                FROM dbo.PHIEU_DOI_TRA PDT
                LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PDT.MANV
                OUTER APPLY (
                    SELECT SUM(COALESCE(CTDT.SOLUONG, 0)) AS TONG_SOLUONG
                    FROM dbo.CHI_TIET_DOI_TRA CTDT
                    WHERE CTDT.MAPDT = PDT.MAPDT
                ) CT
                WHERE PDT.NGAY_DOI_TRA >= CONVERT(date, ?)
                  AND PDT.NGAY_DOI_TRA < DATEADD(day, 1, CONVERT(date, ?))
            """
            params = [start_date, end_date]
            keyword = str(keyword or "").strip()
            if keyword:
                like = f"%{keyword}%"
                sql += """
                    AND (
                        PDT.MAPDT LIKE ? OR PDT.MAHD LIKE ?
                        OR PDT.MANV LIKE ? OR NV.TENNV LIKE ?
                        OR PDT.LY_DO LIKE ?
                    )
                """
                params.extend([like] * 5)
            sql += " ORDER BY PDT.NGAY_DOI_TRA DESC, PDT.MAPDT DESC"
            cursor.execute(sql, *params)
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_return_detail(self, return_code):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT PDT.MAPDT, PDT.NGAY_DOI_TRA, PDT.LY_DO,
                       PDT.TONG_TIEN_HOAN, PDT.MAHD, PDT.MANV,
                       COALESCE(NV.TENNV, N''), HD.NGAYLAP
                FROM dbo.PHIEU_DOI_TRA PDT
                LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PDT.MANV
                LEFT JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
                WHERE PDT.MAPDT = ?
            """, return_code)
            row = cursor.fetchone()
            if row is None:
                raise LookupError("Không tìm thấy phiếu đổi trả.")
            header = {
                "mapdt": row[0], "ngay": row[1], "reason": row[2] or "",
                "refund": row[3] or 0, "mahd": row[4] or "",
                "manv": row[5] or "", "tennv": row[6] or "",
                "ngay_hd": row[7],
            }
            cursor.execute("""
                SELECT CT.MASP,
                       COALESCE(SP.TENSP, N'(Sản phẩm không còn trong danh mục)'),
                       CT.SOLUONG, CT.TINHTRANGHANG, CT.HINH_THUC_XU_LY
                FROM dbo.CHI_TIET_DOI_TRA CT
                LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
                WHERE CT.MAPDT = ?
                ORDER BY CT.MASP
            """, return_code)
            items = []
            for item in cursor.fetchall():
                condition, action = item[3], item[4]
                items.append({
                    "masp": item[0],
                    "tensp": item[1] or "",
                    "quantity": int(item[2] or 0),
                    "condition": (
                        "Còn nguyên vẹn" if condition is not None and int(condition) == 1
                        else "Đã hỏng" if condition is not None else "Chưa ghi nhận"
                    ),
                    "action": (
                        "Đổi sản phẩm cùng mã" if action is not None and int(action) == 1
                        else "Hoàn tiền" if action is not None else "Chưa ghi nhận"
                    ),
                })
            return {"header": header, "items": items}
        finally:
            cursor.close()

    @staticmethod
    def build_inventory_reversal_actions(details):
        """Lập các biến động kho cần đảo khi xóa phiếu đổi trả."""
        actions = []
        for detail in details:
            product_code = str(detail[0] or "").strip()
            quantity = int(detail[1] or 0)
            condition = detail[2]
            action = detail[3]
            if not product_code or quantity <= 0:
                raise ValueError(
                    "Chi tiết đổi trả có mã sản phẩm hoặc số lượng không hợp lệ."
                )
            if condition not in (0, 1) or action not in (0, 1):
                raise ValueError(
                    f"Chi tiết sản phẩm {product_code} thiếu tình trạng hàng hoặc hình thức xử lý hợp lệ."
                )
            if action == 1:
                if condition != 0:
                    raise ValueError(
                        f"Sản phẩm {product_code}: dữ liệu đổi hàng không hợp lệ vì hàng trả không bị hỏng."
                    )
                actions.append((product_code, quantity, "ADD"))
            elif condition == 1:
                actions.append((product_code, quantity, "SUBTRACT"))
        return actions

    @staticmethod
    def get_stock_in_product_codes(items):
        """Lấy mã sản phẩm sẽ được cộng tồn khi lập phiếu đổi trả."""
        codes = {
            str(item.get("product_code") or "").strip()
            for item in (items or [])
            if isinstance(item, dict)
            and item.get("condition") == 1
            and item.get("action") == 0
            and str(item.get("product_code") or "").strip()
        }
        return sorted(codes, key=str.casefold)

    def get_deleted_products_to_restore(self, items):
        """Liệt kê sản phẩm xóa mềm sẽ được nhập lại kho khi hoàn hàng nguyên vẹn."""
        product_codes = self.get_stock_in_product_codes(items)
        if not product_codes:
            return []

        conn = self._connection()
        cursor = conn.cursor()
        try:
            placeholders = ", ".join("?" for _ in product_codes)
            cursor.execute(f"""
                SELECT MASP, TENSP
                FROM dbo.SAN_PHAM
                WHERE MASP IN ({placeholders})
                  AND ISNULL(IS_DELETED, 0) = 1
                ORDER BY TENSP, MASP
            """, *product_codes)
            return [
                {
                    "product_code": str(row[0]),
                    "product_name": str(row[1] or ""),
                }
                for row in cursor.fetchall()
            ]
        finally:
            cursor.close()

    @staticmethod
    def _next_return_code(cursor):
        cursor.execute("""
            SELECT COALESCE(
                MAX(TRY_CONVERT(BIGINT, SUBSTRING(MAPDT, 4, 18))), 0
            )
            FROM dbo.PHIEU_DOI_TRA WITH (TABLOCKX, HOLDLOCK)
            WHERE UPPER(LEFT(MAPDT, 3)) = 'PDT'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MAPDT, 4, 18)) IS NOT NULL
        """)
        code = f"PDT{int(cursor.fetchone()[0] or 0) + 1:06d}"
        if len(code) > 20:
            raise ValueError("Đã vượt giới hạn độ dài mã phiếu đổi trả.")
        return code

    def create_return(
        self, payload, username, is_admin=False, confirmed_restore_codes=None
    ):
        """Gọi Stored Procedure lập phiếu, tính tiền hoàn và cập nhật tồn kho."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            items = [
                {
                    "product_code": str(line["product_code"]),
                    "quantity": int(line["quantity"]),
                    "condition": int(line["condition"]),
                    "action": int(line["action"]),
                }
                for line in payload["items"]
            ]
            restore_codes = sorted({
                str(code or "").strip()
                for code in (confirmed_restore_codes or [])
                if str(code or "").strip()
            }, key=str.casefold)
            details_json = json.dumps(items, ensure_ascii=False, separators=(",", ":"))
            restore_json = json.dumps(restore_codes, ensure_ascii=False, separators=(",", ":"))

            cursor.execute("""
                DECLARE @InvoiceCode VARCHAR(20) = ?;
                DECLARE @Reason NVARCHAR(255) = ?;
                DECLARE @EmployeeCode VARCHAR(20) = ?;
                DECLARE @Details NVARCHAR(MAX) = ?;
                DECLARE @RestoreCodes NVARCHAR(MAX) = ?;

                EXEC dbo.sp_TaoPhieuDoiTra
                    @MAHD = @InvoiceCode,
                    @LY_DO = @Reason,
                    @MANV = @EmployeeCode,
                    @ChiTietJson = @Details,
                    @RestoreJson = @RestoreCodes;
            """,
                payload["invoice_code"],
                payload["reason"],
                str(username or "").strip(),
                details_json,
                restore_json,
            )
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("Stored Procedure không trả về thông tin phiếu đổi trả.")

            restored_json = row[3] or "[]"
            restored_products = [
                str(item.get("MASP") or "")
                for item in json.loads(restored_json)
                if item.get("MASP")
            ]
            result = {
                "return_code": str(row[0]),
                "invoice_code": str(row[1]),
                "total_refund": Decimal(str(row[2] or 0)),
                "restored_products": restored_products,
            }
            conn.commit()
            return result
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def delete_return(self, return_code, username, is_admin=False):
        """Gọi Stored Procedure chỉ Admin được xóa và đảo biến động kho."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "EXEC dbo.sp_XoaPhieuDoiTra @MAPDT = ?",
                str(return_code),
            )
            row = cursor.fetchone()
            if row is None or not bool(row[0]):
                raise RuntimeError("Stored Procedure không xác nhận xóa phiếu đổi trả.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
