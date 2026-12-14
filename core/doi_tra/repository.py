"""Repository SQL/transaction cho nghiệp vụ đổi trả."""

import json
from decimal import Decimal

from core.sql_support import resolve_connection
from core.doi_tra.calculation import calculate_invoice_refund


class ReturnRepository:
    """Đọc/ghi phiếu đổi trả và đảo kho trong transaction."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def _connection(self):
        return resolve_connection(self.connection_source)

    def _fetch_all(self, sql, params=()):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(sql, params)
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def _fetch_one(self, sql, params=()):
        rows = self._fetch_all(sql, params)
        return rows[0] if rows else None

    def ensure_manager(self, username, is_admin=False):
        """Xác nhận quyền Quản lý/Admin thông qua Stored Procedure."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "EXEC dbo.sp_KiemTraQuyenQuanLyDoiTra ?",
                str(username or "").strip(),
            )
            row = cursor.fetchone()
            if row is None or int(row[0] or 0) != 1:
                raise PermissionError(
                    "Chỉ tài khoản Quản lý/Admin được xử lý đổi trả."
                )
            return (
                "admin"
                if str(username or "").strip().casefold() == "admin"
                else str(username or "").strip()
            )
        finally:
            cursor.close()

    def get_employee_role(self, username):
        if str(username or "").strip().casefold() == "admin":
            return ""
        row = self._fetch_one(
            "SELECT VAITRO FROM dbo.NHAN_VIEN WHERE MANV = ?",
            (str(username or "").strip(),),
        )
        return str(row[0] or "").strip() if row else ""

    def list_eligible_invoices(self):
        """Chỉ hóa đơn còn hiệu lực phát sinh trong ngày hiện tại."""
        return [
            (str(row[0]), row[1])
            for row in self._fetch_all("""
                DECLARE @Today DATE = CONVERT(DATE, SYSDATETIME());

                SELECT MAHD, NGAYLAP
                FROM dbo.HOA_DON
                WHERE ISNULL(TRANGTHAI, 0) = 1
                  AND NGAYLAP >= @Today
                  AND NGAYLAP < DATEADD(DAY, 1, @Today)
                ORDER BY NGAYLAP DESC, MAHD DESC;
            """)
        ]

    def get_invoice_items(self, invoice_code):
        """Lấy dòng hàng gốc, số lượng đã xử lý và số lượng đã hoàn tiền."""
        header = self._fetch_one("""
            DECLARE @Today DATE = CONVERT(DATE, SYSDATETIME());

            SELECT HD.NGAYLAP, COALESCE(KM.TYLEGIAM, 0)
            FROM dbo.HOA_DON HD
            LEFT JOIN dbo.CHUONG_TRINH_KM KM ON KM.MAKM = HD.MAKM
            WHERE HD.MAHD = ?
              AND ISNULL(HD.TRANGTHAI, 0) = 1
              AND HD.NGAYLAP >= @Today
              AND HD.NGAYLAP < DATEADD(DAY, 1, @Today);
        """, (str(invoice_code),))
        if header is None:
            raise ValueError("Hóa đơn không còn đủ điều kiện đổi trả.")

        discount_rate = Decimal(str(header[1] or 0))
        items = []
        for row in self._fetch_all("""
            IF USER_NAME() <> N'admin'
               AND ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'), 0) <> 1
                THROW 51832, N'Chỉ quản lý được phép tra cứu dòng hàng đổi trả.', 1;

            SELECT CT.MASP,
                   COALESCE(SP.TENSP, N'(Sản phẩm không còn trong danh mục)'),
                   COALESCE(SP.DVT, N''), COALESCE(CT.SOLUONG, 0),
                   COALESCE(R.DA_XU_LY, 0), COALESCE(R.DA_HOAN_TIEN, 0),
                   COALESCE(CT.DONGIA, 0),
                   S.ISBN, S.NAMXB, NXB.TENNXB,
                   (SELECT STRING_AGG(TG.TENTG, N', ')
                    FROM dbo.THUOC_TG TTG
                    INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                    WHERE TTG.MASP = CT.MASP) AS AUTHORS,
                   (SELECT STRING_AGG(TL.TENTL, N', ')
                    FROM dbo.THUOC_TL TTL
                    INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                    WHERE TTL.MASP = CT.MASP) AS GENRES,
                   TH.TENTH, TH.XUATXU, SPK.NGAYSX, A.URL_ANH
            FROM dbo.CHI_TIET_HOA_DON CT
            LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
            LEFT JOIN dbo.SACH S ON S.MASP = CT.MASP
            LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
            LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = CT.MASP
            LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
            OUTER APPLY (
                SELECT TOP (1) URL_ANH
                FROM dbo.ANH_SAN_PHAM
                WHERE MASP = CT.MASP
                ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
            ) A
            OUTER APPLY (
                SELECT SUM(COALESCE(CTDT.SOLUONG, 0)) AS DA_XU_LY,
                       SUM(CASE WHEN ISNULL(CTDT.HINH_THUC_XU_LY, 0) = 0
                                THEN COALESCE(CTDT.SOLUONG, 0) ELSE 0 END) AS DA_HOAN_TIEN
                FROM dbo.PHIEU_DOI_TRA PDT
                INNER JOIN dbo.CHI_TIET_DOI_TRA CTDT ON CTDT.MAPDT = PDT.MAPDT
                WHERE PDT.MAHD = CT.MAHD AND CTDT.MASP = CT.MASP
            ) R
            WHERE CT.MAHD = ?
            ORDER BY CT.MASP;
        """, (str(invoice_code),)):
            purchased = int(row[3] or 0)
            processed = int(row[4] or 0)
            refunded = int(row[5] or 0)
            extra = lambda index: row[index] if len(row) > index else None
            items.append({
                "product_code": str(row[0]),
                "product_name": str(row[1] or ""),
                "unit": str(row[2] or ""),
                "purchased": purchased,
                "processed": processed,
                "refunded": refunded,
                "remaining": max(purchased - processed, 0),
                "original_price": Decimal(str(row[6] or 0)),
                "isbn": extra(7), "publication_year": extra(8),
                "publisher": extra(9), "authors": extra(10), "genres": extra(11),
                "brand": extra(12), "brand_origin": extra(13),
                "manufactured_at": extra(14), "image_url": extra(15),
            })
        return {
            "invoice_code": str(invoice_code),
            "invoice_date": header[0],
            "discount_rate": discount_rate,
            "items": items,
        }

    def list_returns(self, start_date, end_date, keyword=""):
        return self._fetch_all("""
            IF USER_NAME() <> N'admin'
               AND ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'), 0) <> 1
               AND ISNULL(IS_ROLEMEMBER(N'rl_KeToan'), 0) <> 1
                THROW 51833, N'Không có quyền xem danh sách phiếu đổi trả.', 1;

            DECLARE @TuNgay DATE = ?;
            DECLARE @DenNgay DATE = ?;
            DECLARE @TuKhoa NVARCHAR(100) = ?;
            IF @TuNgay IS NULL OR @DenNgay IS NULL OR @TuNgay > @DenNgay
                THROW 51830, N'Khoảng ngày lọc phiếu đổi trả không hợp lệ.', 1;
            SET @TuKhoa = NULLIF(LTRIM(RTRIM(@TuKhoa)), N'');
            SELECT PDT.MAPDT, PDT.NGAY_DOI_TRA, COALESCE(PDT.MAHD, ''),
                   COALESCE(NV.TENNV, PDT.MANV, ''), COALESCE(PDT.LY_DO, ''),
                   COALESCE(CT.TONG_SOLUONG, 0), COALESCE(PDT.TONG_TIEN_HOAN, 0)
            FROM dbo.PHIEU_DOI_TRA PDT
            LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PDT.MANV
            OUTER APPLY (
                SELECT SUM(COALESCE(CTDT.SOLUONG, 0)) AS TONG_SOLUONG
                FROM dbo.CHI_TIET_DOI_TRA CTDT WHERE CTDT.MAPDT = PDT.MAPDT
            ) CT
            WHERE PDT.NGAY_DOI_TRA >= @TuNgay
              AND PDT.NGAY_DOI_TRA < DATEADD(DAY, 1, @DenNgay)
              AND (
                @TuKhoa IS NULL OR PDT.MAPDT LIKE N'%' + @TuKhoa + N'%'
                OR PDT.MAHD LIKE N'%' + @TuKhoa + N'%'
                OR PDT.MANV LIKE N'%' + @TuKhoa + N'%'
                OR NV.TENNV LIKE N'%' + @TuKhoa + N'%'
                OR PDT.LY_DO LIKE N'%' + @TuKhoa + N'%'
              )
            ORDER BY PDT.NGAY_DOI_TRA DESC, PDT.MAPDT DESC;
        """, (start_date, end_date, str(keyword or "").strip() or None))

    def get_return_detail(self, return_code):
        row = self._fetch_one("""
            SELECT
                PDT.MAPDT, PDT.NGAY_DOI_TRA, PDT.LY_DO,
                PDT.TONG_TIEN_HOAN, PDT.MAHD, PDT.MANV,
                COALESCE(NV.TENNV, N''), HD.NGAYLAP
            FROM dbo.PHIEU_DOI_TRA PDT
            LEFT JOIN dbo.NHAN_VIEN NV ON NV.MANV = PDT.MANV
            LEFT JOIN dbo.HOA_DON HD ON HD.MAHD = PDT.MAHD
            WHERE PDT.MAPDT = ?;
        """, (str(return_code),))
        if row is None:
            raise LookupError("Không tìm thấy phiếu đổi trả.")
        header = {
            "mapdt": row[0], "ngay": row[1], "reason": row[2] or "",
            "refund": row[3] or 0, "mahd": row[4] or "",
            "manv": row[5] or "", "tennv": row[6] or "",
            "ngay_hd": row[7],
        }
        items = []
        for item in self._fetch_all("""
            SELECT
                CT.MASP,
                COALESCE(CT.TENSP, N'(Sản phẩm không còn trong danh mục)'),
                CT.SOLUONG, CT.TINHTRANGHANG, CT.HINH_THUC_XU_LY,
                S.ISBN, S.NAMXB, NXB.TENNXB,
                (SELECT STRING_AGG(TG.TENTG, N', ')
                 FROM dbo.THUOC_TG TTG
                 INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                 WHERE TTG.MASP = CT.MASP) AS AUTHORS,
                (SELECT STRING_AGG(TL.TENTL, N', ')
                 FROM dbo.THUOC_TL TTL
                 INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                 WHERE TTL.MASP = CT.MASP) AS GENRES,
                TH.TENTH, TH.XUATXU, SPK.NGAYSX, A.URL_ANH
            FROM dbo.vw_ChiTietDoiTra CT
            LEFT JOIN dbo.SACH S ON S.MASP = CT.MASP
            LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
            LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = CT.MASP
            LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
            OUTER APPLY (
                SELECT TOP (1) URL_ANH
                FROM dbo.ANH_SAN_PHAM
                WHERE MASP = CT.MASP
                ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
            ) A
            WHERE CT.MAPDT = ?
            ORDER BY CT.MASP;
        """, (str(return_code),)):
            condition, action = item[3], item[4]
            extra = lambda index: item[index] if len(item) > index else None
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
                "isbn": extra(5), "publication_year": extra(6),
                "publisher": extra(7), "authors": extra(8), "genres": extra(9),
                "brand": extra(10), "brand_origin": extra(11),
                "manufactured_at": extra(12), "image_url": extra(13),
            })
        return {"header": header, "items": items}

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
        """Liệt kê sản phẩm xóa mềm sẽ được khôi phục khi hoàn hàng nguyên vẹn."""
        product_codes = self.get_stock_in_product_codes(items)
        if not product_codes:
            return []

        codes_json = json.dumps(
            product_codes, ensure_ascii=False, separators=(",", ":")
        )
        rows = self._fetch_all("""
            DECLARE @MaSanPhamJson NVARCHAR(MAX) = ?;
            IF ISJSON(@MaSanPhamJson) <> 1
                THROW 51831, N'Danh sách mã sản phẩm không phải JSON hợp lệ.', 1;

            DECLARE @Codes TABLE (MASP VARCHAR(20) NOT NULL PRIMARY KEY);
            INSERT INTO @Codes (MASP)
            SELECT DISTINCT CONVERT(VARCHAR(20), [value])
            FROM OPENJSON(@MaSanPhamJson)
            WHERE NULLIF(LTRIM(RTRIM([value])), N'') IS NOT NULL;

            SELECT SP.MASP, SP.TENSP
            FROM dbo.SAN_PHAM SP
            INNER JOIN @Codes C ON C.MASP = SP.MASP
            WHERE ISNULL(SP.IS_DELETED, 0) = 1
            ORDER BY SP.TENSP, SP.MASP;
        """, (codes_json,))
        return [
            {
                "product_code": str(row[0]),
                "product_name": str(row[1] or ""),
            }
            for row in rows
        ]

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
