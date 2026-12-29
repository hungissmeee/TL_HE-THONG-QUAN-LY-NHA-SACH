"""Repository truy cập dữ liệu sản phẩm và các liên kết sách/sản phẩm khác."""

import json

from core.sql_support import resolve_connection
from core.san_pham.packing import packing_spec


_PRODUCT_COLUMNS = """
    V.MASP, V.TENSP, V.LOAI_SAN_PHAM, V.DVT,
    V.GIANHAP, V.GIABAN, V.SLTON, V.VAT, V.BARCODE
"""
_PRODUCT_WEB_COLUMNS = """
    V.MO_TA, V.HIEN_THI_ONLINE, V.NGAY_CAP_NHAT_WEB, A.URL_ANH,
    V.KHOI_LUONG_G, V.DAI_MM, V.RONG_MM, V.CAO_MM
"""
_PRODUCT_SOURCE = """
    FROM dbo.vw_ThongTinSanPham V
    OUTER APPLY (
        SELECT TOP (1) URL_ANH
        FROM dbo.ANH_SAN_PHAM
        WHERE MASP = V.MASP
        ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
    ) A
"""


def _codes_json(codes):
    return json.dumps(list(codes or ()), ensure_ascii=False, separators=(",", ":"))


class ProductHasStockError(RuntimeError):
    """Sản phẩm không thể xóa mềm vì vẫn còn số lượng tồn."""

    def __init__(self, product_code, stock_quantity):
        self.product_code = product_code
        self.stock_quantity = int(stock_quantity)
        super().__init__(
            f"Sản phẩm {product_code} vẫn còn {self.stock_quantity} sản phẩm trong kho. "
            "Vui lòng xử lý hết tồn kho trước khi xóa."
        )


class SanPhamRepository:
    """Chứa SQL và transaction cho phân hệ sản phẩm."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def _connection(self):
        return resolve_connection(self.connection_source)

    @staticmethod
    def _product_dict(row):
        keys = (
            "masp", "tensp", "loai", "dvt", "gianhap",
            "giaban", "slton", "vat", "barcode",
            "description", "show_online",
            "web_updated_at", "image_url",
        )
        product = dict(zip(keys, row))
        product["packing"] = packing_spec(*row[len(keys):len(keys) + 4])
        return product

    def list_products(self, keyword=""):
        """Tìm sản phẩm trực tiếp qua View dùng chung làm read model."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(f"""
                DECLARE @Keyword NVARCHAR(200) = ?;
                SET @Keyword = NULLIF(LTRIM(RTRIM(@Keyword)), N'');
                SELECT {_PRODUCT_COLUMNS}, {_PRODUCT_WEB_COLUMNS}, F.MAKM, F.GIA, F.PHAM_VI,
                       V.TENNXB, V.TENTH,
                       (SELECT D.TENDMS AS name FROM dbo.THUOC_DMS T
                        JOIN dbo.DANH_MUC_SACH D ON D.MADMS=T.MADMS
                        WHERE T.MASP=V.MASP FOR JSON PATH),
                       DATEDIFF_BIG(MILLISECOND, DATEADD(HOUR, 7, SYSUTCDATETIME()), F.NGAYKT)
                {_PRODUCT_SOURCE}
                LEFT JOIN dbo.vw_GiaKhuyenMaiShop F ON F.MASP=V.MASP
                WHERE V.IS_DELETED = 0
                  AND (
                    @Keyword IS NULL OR V.MASP LIKE N'%' + @Keyword + N'%'
                    OR V.TENSP LIKE N'%' + @Keyword + N'%'
                    OR V.BARCODE LIKE N'%' + @Keyword + N'%'
                    OR V.DVT LIKE N'%' + @Keyword + N'%'
                    OR V.LOAI_SAN_PHAM LIKE N'%' + @Keyword + N'%'
                    OR V.ISBN LIKE N'%' + @Keyword + N'%'
                    OR V.MANXB LIKE N'%' + @Keyword + N'%'
                    OR V.TENNXB LIKE N'%' + @Keyword + N'%'
                    OR EXISTS (
                        SELECT 1 FROM dbo.THUOC_TG TTG
                        INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                        WHERE TTG.MASP = V.MASP
                          AND (TG.MATG LIKE N'%' + @Keyword + N'%'
                               OR TG.TENTG LIKE N'%' + @Keyword + N'%')
                    )
                    OR EXISTS (
                        SELECT 1 FROM dbo.THUOC_TL TTL
                        INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                        WHERE TTL.MASP = V.MASP
                          AND (TL.MATL LIKE N'%' + @Keyword + N'%'
                               OR TL.TENTL LIKE N'%' + @Keyword + N'%')
                    )
                    OR V.MATH LIKE N'%' + @Keyword + N'%'
                    OR V.TENTH LIKE N'%' + @Keyword + N'%'
                    OR V.XUATXU LIKE N'%' + @Keyword + N'%'
                    OR F.MAKM LIKE N'%' + @Keyword + N'%'
                    OR V.MO_TA LIKE N'%' + @Keyword + N'%'
                  )
                ORDER BY V.MASP;
            """, str(keyword or "").strip() or None)
            items = []
            for row in cursor.fetchall():
                item = self._product_dict(row)
                item.update(zip(("makm", "offer_price", "offer_scope", "publisher", "brand"), row[17:22]))
                item["categories"] = [v["name"] for v in json.loads(row[22] or "[]")] if len(row) > 22 else []
                if len(row) > 23 and row[23] is not None:
                    item["offer_remaining_ms"] = row[23]
                items.append(item)
            return items
        finally:
            cursor.close()

    @staticmethod
    def _product_row(cursor, code):
        cursor.execute(f"""
            SELECT {_PRODUCT_COLUMNS}, {_PRODUCT_WEB_COLUMNS},
                   V.ISBN, V.NAMXB, V.TENNXB, V.NGAYSX, V.TENTH, V.XUATXU
            {_PRODUCT_SOURCE}
            WHERE V.MASP = ? AND V.IS_DELETED = 0;
        """, code)
        return cursor.fetchone()

    def get_product(self, product_code):
        """Lấy thông tin chung sản phẩm đang hoạt động."""
        cursor = self._connection().cursor()
        try:
            row = self._product_row(cursor, str(product_code or "").strip())
            return self._product_dict(row) if row else None
        finally:
            cursor.close()

    def get_product_for_edit(self, product_code):
        """Lấy dữ liệu biểu mẫu cùng các mã tác giả/thể loại liên kết."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            code = str(product_code or "").strip()
            cursor.execute(f"""
                SELECT
                    V.MASP, V.TENSP, V.DVT, V.GIANHAP, V.GIABAN, V.SLTON, V.VAT,
                    V.LOAI_SAN_PHAM, V.ISBN, V.NAMXB, V.MANXB,
                    V.NGAYSX, V.MATH, V.BARCODE,
                    {_PRODUCT_WEB_COLUMNS}
                {_PRODUCT_SOURCE}
                WHERE V.MASP = ? AND V.IS_DELETED = 0;
            """, code)
            row = cursor.fetchone()
            if row is None:
                raise LookupError("Không tìm thấy sản phẩm cần chỉnh sửa!")
            if row[7] == "Chưa phân loại":
                raise ValueError(
                    "Sản phẩm chưa được phân loại thành sách hoặc sản phẩm khác, "
                    "không thể chỉnh sửa bằng form này."
                )
            extra = lambda index: row[index] if len(row) > index else None
            product = {
                "masp": row[0], "tensp": row[1], "dvt": row[2],
                "gianhap": row[3], "giaban": row[4], "slton": row[5],
                "vat": row[6], "loai": row[7], "isbn": row[8],
                "namxb": row[9], "manxb": row[10], "ngaysx": row[11],
                "math": row[12], "barcode": row[13],
                "description": extra(14), "show_online": bool(extra(15)),
                "web_updated_at": extra(16), "image_url": extra(17),
                "packing": packing_spec(extra(18), extra(19), extra(20), extra(21)),
            }
            cursor.execute(
                "SELECT MATG FROM dbo.THUOC_TG WHERE MASP = ? ORDER BY MATG",
                code,
            )
            product["selected_author_codes"] = {
                item[0] for item in cursor.fetchall()
            }
            cursor.execute(
                "SELECT MATL FROM dbo.THUOC_TL WHERE MASP = ? ORDER BY MATL",
                code,
            )
            product["selected_genre_codes"] = {
                item[0] for item in cursor.fetchall()
            }
            cursor.execute(
                "SELECT MADMS FROM dbo.THUOC_DMS WHERE MASP = ? ORDER BY MADMS",
                code,
            )
            product["selected_book_category_codes"] = {
                item[0] for item in cursor.fetchall()
            }
            return product
        finally:
            cursor.close()

    def get_lookup_data(
        self,
        selected_publisher=None,
        selected_brand=None,
        selected_author_codes=None,
        selected_genre_codes=None,
        selected_authors=None,
        selected_genres=None,
        selected_book_categories=None,
    ):
        """Lấy lookup đang hoạt động và giữ lựa chọn đã xóa mềm."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            authors = selected_authors if selected_authors is not None else selected_author_codes
            genres = selected_genres if selected_genres is not None else selected_genre_codes
            authors_json = _codes_json(sorted(set(authors or ())))
            genres_json = _codes_json(sorted(set(genres or ())))
            book_categories_json = _codes_json(sorted(set(selected_book_categories or ())))

            cursor.execute("""
                SELECT MANXB, TENNXB, ISNULL(IS_DELETED, 0)
                FROM dbo.NHA_XUAT_BAN
                WHERE ISNULL(IS_DELETED, 0) = 0
                   OR (? IS NOT NULL AND MANXB = ?)
                ORDER BY TENNXB;
            """, selected_publisher, selected_publisher)
            publishers = [tuple(row) for row in cursor.fetchall()]

            cursor.execute("""
                DECLARE @SelectedAuthorsJson NVARCHAR(MAX) = ?;
                IF ISJSON(@SelectedAuthorsJson) <> 1
                    THROW 53230, N'Danh sách tác giả đã chọn không phải JSON hợp lệ.', 1;

                SELECT TG.MATG, TG.TENTG, ISNULL(TG.IS_DELETED, 0)
                FROM dbo.TAC_GIA TG
                WHERE ISNULL(TG.IS_DELETED, 0) = 0
                   OR EXISTS (
                        SELECT 1
                        FROM OPENJSON(@SelectedAuthorsJson) J
                        WHERE TRY_CONVERT(VARCHAR(20), J.[value]) = TG.MATG
                   )
                ORDER BY TG.TENTG;
            """, authors_json)
            authors = [tuple(row) for row in cursor.fetchall()]

            cursor.execute("""
                DECLARE @SelectedGenresJson NVARCHAR(MAX) = ?;
                IF ISJSON(@SelectedGenresJson) <> 1
                    THROW 53231, N'Danh sách thể loại đã chọn không phải JSON hợp lệ.', 1;

                SELECT TL.MATL, TL.TENTL, ISNULL(TL.IS_DELETED, 0)
                FROM dbo.THE_LOAI TL
                WHERE ISNULL(TL.IS_DELETED, 0) = 0
                   OR EXISTS (
                        SELECT 1
                        FROM OPENJSON(@SelectedGenresJson) J
                        WHERE TRY_CONVERT(VARCHAR(20), J.[value]) = TL.MATL
                   )
                ORDER BY TL.TENTL;
            """, genres_json)
            genres = [tuple(row) for row in cursor.fetchall()]

            cursor.execute("""
                DECLARE @SelectedBookCategoriesJson NVARCHAR(MAX) = ?;
                IF ISJSON(@SelectedBookCategoriesJson) <> 1
                    THROW 53232, N'Danh sách danh mục sách đã chọn không phải JSON hợp lệ.', 1;

                SELECT D.MADMS, D.TENDMS, ISNULL(D.IS_DELETED, 0)
                FROM dbo.DANH_MUC_SACH D
                WHERE ISNULL(D.IS_DELETED, 0) = 0
                   OR EXISTS (
                        SELECT 1 FROM OPENJSON(@SelectedBookCategoriesJson) J
                        WHERE TRY_CONVERT(VARCHAR(20), J.[value]) = D.MADMS
                   )
                ORDER BY D.TENDMS;
            """, book_categories_json)
            book_categories = [tuple(row) for row in cursor.fetchall()]

            cursor.execute("""
                SELECT MATH, TENTH, ISNULL(IS_DELETED, 0)
                FROM dbo.THUONG_HIEU
                WHERE ISNULL(IS_DELETED, 0) = 0
                   OR (? IS NOT NULL AND MATH = ?)
                ORDER BY TENTH;
            """, selected_brand, selected_brand)
            brands = [tuple(row) for row in cursor.fetchall()]

            return {
                "publishers": publishers,
                "authors": authors,
                "genres": genres,
                "book_categories": book_categories,
                "brands": brands,
            }
        finally:
            cursor.close()

    def get_product_detail(self, product_code):
        """Lấy thông tin chung và phần chi tiết sách hoặc sản phẩm khác."""
        code = str(product_code or "").strip()
        cursor = self._connection().cursor()
        try:
            row = self._product_row(cursor, code)
            if row is None:
                return None
            product = self._product_dict(row)
            isbn, year, publisher, manufactured_at, brand, origin = row[-6:]
            if product["loai"] == "Sách":
                product.update(isbn=isbn, namxb=year, ten_nxb=publisher)

                cursor.execute("""
                    SELECT TG.TENTG
                    FROM dbo.THUOC_TG TTG
                    INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                    WHERE TTG.MASP = ?
                    ORDER BY TG.TENTG;
                """, code)
                product["authors"] = [row[0] for row in cursor.fetchall()]

                cursor.execute("""
                    SELECT TL.TENTL
                    FROM dbo.THUOC_TL TTL
                    INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                    WHERE TTL.MASP = ?
                    ORDER BY TL.TENTL;
                """, code)
                product["genres"] = [row[0] for row in cursor.fetchall()]
            else:
                product.update(ngaysx=manufactured_at, brand_name=brand, brand_origin=origin)
            return product
        finally:
            cursor.close()

    def get_permissions(self):
        """Đọc quyền EXECUTE của phiên cho Stored Procedure sản phẩm."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("EXEC dbo.sp_QuyenSanPhamHienTai")
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("Stored Procedure không trả về quyền sản phẩm.")
            return {
                "can_add": bool(row[0]),
                "can_edit": bool(row[1]),
                "can_delete": bool(row[2]),
                "can_edit_sale_price": bool(row[3]),
            }
        finally:
            cursor.close()

    def preview_next_product_code(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                IF USER_NAME() <> N'admin'
                   AND ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'), 0) <> 1
                   AND ISNULL(IS_ROLEMEMBER(N'rl_NhanVienKho'), 0) <> 1
                    THROW 53233, N'Không có quyền xem mã sản phẩm dự kiến.', 1;

                DECLARE @LastNumber BIGINT;
                SELECT @LastNumber = COALESCE(
                    MAX(TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18))), 0
                )
                FROM dbo.SAN_PHAM
                WHERE UPPER(LEFT(MASP, 2)) = 'SP'
                  AND TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18)) IS NOT NULL;

                DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
                SELECT 'SP' + CASE WHEN LEN(@Number) < 3
                    THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
                    ELSE @Number END;
            """)
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("SQL Server không trả về mã sản phẩm dự kiến.")
            conn.commit()
            return str(row[0])
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def save_product(self, data, product_code=None):
        """Gọi Stored Procedure lưu sản phẩm, subtype và liên kết tác giả/thể loại."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            # NULL giữ nguyên nội dung web. False lưu mô tả và ẩn sản phẩm.
            show_online = data.get("show_online")
            extra_sql, extra_values = "", ()
            packing = data.get("packing")
            if packing is not None:
                extra_sql = ", @LuuDongGoi=1, @KhoiLuongG=?, @DaiMM=?, @RongMM=?, @CaoMM=?"
                extra_values = (packing["weight_g"], packing["length_mm"], packing["width_mm"], packing["height_mm"])
            cursor.execute(f"""
                EXEC dbo.sp_LuuSanPham
                    @MASP = ?, @LOAI = ?, @TENSP = ?, @DVT = ?, @BARCODE = ?,
                    @GIABAN = ?, @VAT = ?, @ISBN = ?, @NAMXB = ?, @MANXB = ?,
                    @NGAYSX = ?, @MATH = ?, @AuthorsJson = ?, @GenresJson = ?,
                    @BookCategoriesJson = ?, @MO_TA = ?,
                    @HIEN_THI_ONLINE = ?{extra_sql};
            """,
                str(product_code).strip() if product_code else None,
                data["product_type"], data["tensp"], data["dvt"], data.get("barcode"),
                data["giaban"], data["vat"], data.get("isbn"), data.get("namxb"),
                data.get("manxb"), data.get("ngaysx"), data.get("math"),
                _codes_json(data.get("authors")), _codes_json(data.get("genres")),
                _codes_json(data.get("book_categories")),
                data.get("description"), show_online, *extra_values,
            )
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("Stored Procedure không trả về mã sản phẩm.")
            code = str(row[0])
            conn.commit()
            return code
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def soft_delete_product(self, product_code):
        """Gọi Stored Procedure xóa mềm và bảo toàn kiểm tra tồn kho."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "EXEC dbo.sp_XoaMemSanPham @MASP = ?",
                str(product_code),
            )
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("Stored Procedure không trả về trạng thái xóa sản phẩm.")
            if not bool(row[0]):
                raise ProductHasStockError(product_code, int(row[2] or 0))
            product_name = str(row[1] or product_code)
            conn.commit()
            return product_name
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
