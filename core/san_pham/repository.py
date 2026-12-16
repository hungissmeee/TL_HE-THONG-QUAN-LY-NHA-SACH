"""Repository truy cập dữ liệu sản phẩm và các liên kết sách/sản phẩm khác."""

import json

from core.sql_support import resolve_connection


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
    """Chứa SQL và transaction cho phân hệ sản phẩm; không phụ thuộc PySide6."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def _connection(self):
        return resolve_connection(self.connection_source)

    @staticmethod

    def _product_dict(row):
        keys = (
            "masp", "tensp", "loai", "dvt", "gianhap",
            "giaban", "slton", "vat", "barcode", "slug",
            "short_description", "description", "show_online",
            "web_updated_at", "image_url",
        )
        return dict(zip(keys, row))

    def list_products(self, keyword=""):
        """Tìm sản phẩm trực tiếp qua View dùng chung làm read model."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @Keyword NVARCHAR(200) = ?;
                SET @Keyword = NULLIF(LTRIM(RTRIM(@Keyword)), N'');
                SELECT V.MASP, V.TENSP, V.LOAI_SAN_PHAM, V.DVT,
                       V.GIANHAP, V.GIABAN, V.SLTON, V.VAT, V.BARCODE,
                       SP.SLUG, SP.MO_TA_NGAN, SP.MO_TA_CHI_TIET,
                       SP.HIEN_THI_ONLINE, SP.NGAY_CAP_NHAT_WEB, A.URL_ANH
                FROM dbo.vw_ThongTinSanPham V
                INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = V.MASP
                OUTER APPLY (
                    SELECT TOP (1) URL_ANH
                    FROM dbo.ANH_SAN_PHAM
                    WHERE MASP = V.MASP
                    ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
                ) A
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
                    OR SP.SLUG LIKE N'%' + @Keyword + N'%'
                    OR SP.MO_TA_NGAN LIKE N'%' + @Keyword + N'%'
                    OR SP.MO_TA_CHI_TIET LIKE N'%' + @Keyword + N'%'
                  )
                ORDER BY V.MASP;
            """, str(keyword or "").strip() or None)
            return [self._product_dict(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_product(self, product_code):
        """Lấy thông tin chung sản phẩm đang hoạt động."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    V.MASP, V.TENSP, V.LOAI_SAN_PHAM, V.DVT,
                    V.GIANHAP, V.GIABAN, V.SLTON, V.VAT, V.BARCODE,
                    SP.SLUG, SP.MO_TA_NGAN, SP.MO_TA_CHI_TIET,
                    SP.HIEN_THI_ONLINE, SP.NGAY_CAP_NHAT_WEB, A.URL_ANH
                FROM dbo.vw_ThongTinSanPham V
                INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = V.MASP
                OUTER APPLY (
                    SELECT TOP (1) URL_ANH
                    FROM dbo.ANH_SAN_PHAM
                    WHERE MASP = V.MASP
                    ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
                ) A
                WHERE V.MASP = ? AND V.IS_DELETED = 0;
            """, str(product_code or "").strip())
            row = cursor.fetchone()
            return self._product_dict(row) if row else None
        finally:
            cursor.close()

    def get_product_for_edit(self, product_code):
        """Lấy dữ liệu biểu mẫu cùng các mã tác giả/thể loại liên kết."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            code = str(product_code or "").strip()
            cursor.execute("""
                SELECT
                    V.MASP, V.TENSP, V.DVT, V.GIANHAP, V.GIABAN, V.SLTON, V.VAT,
                    V.LOAI_SAN_PHAM, V.ISBN, V.NAMXB, V.MANXB,
                    V.NGAYSX, V.MATH, V.BARCODE,
                    SP.SLUG, SP.MO_TA_NGAN, SP.MO_TA_CHI_TIET,
                    SP.HIEN_THI_ONLINE, SP.NGAY_CAP_NHAT_WEB, A.URL_ANH
                FROM dbo.vw_ThongTinSanPham V
                INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = V.MASP
                OUTER APPLY (
                    SELECT TOP (1) URL_ANH
                    FROM dbo.ANH_SAN_PHAM
                    WHERE MASP = V.MASP
                    ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
                ) A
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
                "slug": extra(14), "short_description": extra(15),
                "description": extra(16), "show_online": bool(extra(17)),
                "web_updated_at": extra(18), "image_url": extra(19),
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
            authors_json = json.dumps(
                sorted(set(
                    selected_authors
                    if selected_authors is not None
                    else selected_author_codes or ()
                )),
                ensure_ascii=False,
                separators=(",", ":"),
            )
            genres_json = json.dumps(
                sorted(set(
                    selected_genres
                    if selected_genres is not None
                    else selected_genre_codes or ()
                )),
                ensure_ascii=False,
                separators=(",", ":"),
            )
            book_categories_json = json.dumps(
                sorted(set(selected_book_categories or ())),
                ensure_ascii=False,
                separators=(",", ":"),
            )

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
        product = self.get_product(product_code)
        if product is None:
            return None

        conn = self._connection()
        cursor = conn.cursor()
        try:
            code = str(product_code or "").strip()
            if product["loai"] == "Sách":
                cursor.execute("""
                    SELECT ISBN, NAMXB, TENNXB
                    FROM dbo.vw_ThongTinSanPham
                    WHERE MASP = ? AND IS_DELETED = 0;
                """, code)
                book = cursor.fetchone()
                product["isbn"] = book[0] if book else None
                product["namxb"] = book[1] if book else None
                product["ten_nxb"] = book[2] if book else None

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
                cursor.execute("""
                    SELECT NGAYSX, TENTH, XUATXU
                    FROM dbo.vw_ThongTinSanPham
                    WHERE MASP = ? AND IS_DELETED = 0;
                """, code)
                other = cursor.fetchone()
                product["ngaysx"] = other[0] if other else None
                product["brand_name"] = other[1] if other else None
                product["brand_origin"] = other[2] if other else None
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
            authors_json = json.dumps(
                list(data.get("authors") or []), ensure_ascii=False, separators=(",", ":")
            )
            genres_json = json.dumps(
                list(data.get("genres") or []), ensure_ascii=False, separators=(",", ":")
            )
            book_categories_json = json.dumps(
                list(data.get("book_categories") or []), ensure_ascii=False, separators=(",", ":")
            )
            cursor.execute("""
                DECLARE @ProductCode VARCHAR(20) = ?;
                DECLARE @ProductType VARCHAR(10) = ?;
                DECLARE @ProductName NVARCHAR(150) = ?;
                DECLARE @Unit NVARCHAR(30) = ?;
                DECLARE @Barcode VARCHAR(50) = ?;
                DECLARE @SalePrice DECIMAL(15,2) = ?;
                DECLARE @Vat DECIMAL(5,2) = ?;
                DECLARE @Isbn VARCHAR(20) = ?;
                DECLARE @PublishYear INT = ?;
                DECLARE @PublisherCode VARCHAR(20) = ?;
                DECLARE @ManufacturedAt DATETIME = ?;
                DECLARE @BrandCode VARCHAR(20) = ?;
                DECLARE @Authors NVARCHAR(MAX) = ?;
                DECLARE @Genres NVARCHAR(MAX) = ?;
                DECLARE @BookCategories NVARCHAR(MAX) = ?;

                EXEC dbo.sp_LuuSanPham
                    @MASP = @ProductCode,
                    @LOAI = @ProductType,
                    @TENSP = @ProductName,
                    @DVT = @Unit,
                    @BARCODE = @Barcode,
                    @GIABAN = @SalePrice,
                    @VAT = @Vat,
                    @ISBN = @Isbn,
                    @NAMXB = @PublishYear,
                    @MANXB = @PublisherCode,
                    @BookCategoriesJson = @BookCategories,
                    @NGAYSX = @ManufacturedAt,
                    @MATH = @BrandCode,
                    @AuthorsJson = @Authors,
                    @GenresJson = @Genres;
            """,
                str(product_code).strip() if product_code else None,
                data["product_type"],
                data["tensp"], data["dvt"], data.get("barcode"),
                data["giaban"], data["vat"],
                data.get("isbn"), data.get("namxb"), data.get("manxb"),
                data.get("ngaysx"), data.get("math"), authors_json, genres_json,
                book_categories_json,
            )
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("Stored Procedure không trả về mã sản phẩm.")
            code = str(row[0])
            web_fields = (
                "short_description", "description", "slug", "show_online",
            )
            if any(field in data for field in web_fields):
                short_description = str(data.get("short_description") or "").strip() or None
                description = str(data.get("description") or "").strip() or None
                slug = str(data.get("slug") or "").strip() or None
                show_online = int(bool(data.get("show_online", False)))
                cursor.execute("""
                    UPDATE dbo.SAN_PHAM
                    SET MO_TA_NGAN = ?,
                        MO_TA_CHI_TIET = ?,
                        SLUG = ?,
                        HIEN_THI_ONLINE = ?,
                        NGAY_CAP_NHAT_WEB = SYSUTCDATETIME()
                    WHERE MASP = ?;
                """, short_description, description, slug, show_online, code)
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
