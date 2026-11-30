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
            "giaban", "slton", "vat", "barcode",
        )
        return dict(zip(keys, row))

    def list_products(self, keyword=""):
        """Tìm sản phẩm qua View chung; EXISTS giữ tìm kiếm tác giả/thể loại."""
        conn = self._connection()
        cursor = conn.cursor()
        query = """
            SELECT
                V.MASP, V.TENSP, V.LOAI_SAN_PHAM,
                V.DVT, V.GIANHAP, V.GIABAN, V.SLTON, V.VAT, V.BARCODE
            FROM dbo.vw_ThongTinSanPham V
            WHERE V.IS_DELETED = 0
        """
        try:
            keyword = str(keyword or "").strip()
            if keyword:
                pattern = f"%{keyword}%"
                query += """
                    AND (
                        V.MASP LIKE ? OR V.TENSP LIKE ?
                        OR V.BARCODE LIKE ? OR V.DVT LIKE ?
                        OR V.LOAI_SAN_PHAM LIKE ?
                        OR V.ISBN LIKE ? OR V.MANXB LIKE ? OR V.TENNXB LIKE ?
                        OR EXISTS (
                            SELECT 1
                            FROM dbo.THUOC_TG TTG
                            JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                            WHERE TTG.MASP = V.MASP
                              AND (TG.MATG LIKE ? OR TG.TENTG LIKE ?)
                        )
                        OR EXISTS (
                            SELECT 1
                            FROM dbo.THUOC_TL TTL
                            JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                            WHERE TTL.MASP = V.MASP
                              AND (TL.MATL LIKE ? OR TL.TENTL LIKE ?)
                        )
                        OR V.MATH LIKE ? OR V.TENTH LIKE ? OR V.XUATXU LIKE ?
                    )
                """
                cursor.execute(query + " ORDER BY V.MASP", *([pattern] * 15))
            else:
                cursor.execute(query + " ORDER BY V.MASP")
            return [self._product_dict(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_product(self, product_code):
        """Lấy thông tin chung sản phẩm đang hoạt động từ View."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT MASP, TENSP, LOAI_SAN_PHAM, DVT,
                       GIANHAP, GIABAN, SLTON, VAT, BARCODE
                FROM dbo.vw_ThongTinSanPham
                WHERE MASP = ? AND IS_DELETED = 0
            """, product_code)
            row = cursor.fetchone()
            return self._product_dict(row) if row else None
        finally:
            cursor.close()

    def get_product_for_edit(self, product_code):
        """Lấy dữ liệu biểu mẫu từ View cùng các mã tác giả/thể loại liên kết."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    MASP, TENSP, DVT, GIANHAP, GIABAN, SLTON, VAT,
                    LOAI_SAN_PHAM, ISBN, NAMXB, MANXB,
                    NGAYSX, MATH, BARCODE
                FROM dbo.vw_ThongTinSanPham
                WHERE MASP = ? AND IS_DELETED = 0
            """, product_code)
            row = cursor.fetchone()
            if row is None:
                raise LookupError("Không tìm thấy sản phẩm cần chỉnh sửa!")
            if row[7] == "Chưa phân loại":
                raise ValueError(
                    "Sản phẩm chưa được phân loại thành sách hoặc sản phẩm khác, "
                    "không thể chỉnh sửa bằng form này."
                )
            product = {
                "masp": row[0], "tensp": row[1], "dvt": row[2],
                "gianhap": row[3], "giaban": row[4], "slton": row[5],
                "vat": row[6], "loai": row[7], "isbn": row[8],
                "namxb": row[9], "manxb": row[10], "ngaysx": row[11],
                "math": row[12], "barcode": row[13],
            }
            cursor.execute("SELECT MATG FROM dbo.THUOC_TG WHERE MASP = ?", product_code)
            product["selected_author_codes"] = {item[0] for item in cursor.fetchall()}
            cursor.execute("SELECT MATL FROM dbo.THUOC_TL WHERE MASP = ?", product_code)
            product["selected_genre_codes"] = {item[0] for item in cursor.fetchall()}
            return product
        finally:
            cursor.close()

    def get_lookup_data(self, selected_publisher=None, selected_brand=None,
                        selected_authors=None, selected_genres=None):
        """Lấy danh mục hoạt động và giữ các liên kết đã xóa mềm của sản phẩm cũ."""
        conn = self._connection()
        cursor = conn.cursor()
        selected_authors = set(selected_authors or ())
        selected_genres = set(selected_genres or ())
        try:
            if selected_publisher is None:
                cursor.execute("""
                    SELECT MANXB, TENNXB, ISNULL(IS_DELETED, 0)
                    FROM dbo.NHA_XUAT_BAN
                    WHERE ISNULL(IS_DELETED, 0) = 0 ORDER BY TENNXB
                """)
            else:
                cursor.execute("""
                    SELECT MANXB, TENNXB, ISNULL(IS_DELETED, 0)
                    FROM dbo.NHA_XUAT_BAN
                    WHERE ISNULL(IS_DELETED, 0) = 0 OR MANXB = ?
                    ORDER BY TENNXB
                """, selected_publisher)
            publishers = cursor.fetchall()

            if selected_authors:
                marks = ",".join("?" for _ in selected_authors)
                cursor.execute(f"""
                    SELECT MATG, TENTG, ISNULL(IS_DELETED, 0)
                    FROM dbo.TAC_GIA
                    WHERE ISNULL(IS_DELETED, 0) = 0 OR MATG IN ({marks})
                    ORDER BY TENTG
                """, tuple(selected_authors))
            else:
                cursor.execute("""
                    SELECT MATG, TENTG, ISNULL(IS_DELETED, 0)
                    FROM dbo.TAC_GIA
                    WHERE ISNULL(IS_DELETED, 0) = 0 ORDER BY TENTG
                """)
            authors = cursor.fetchall()

            if selected_genres:
                marks = ",".join("?" for _ in selected_genres)
                cursor.execute(f"""
                    SELECT MATL, TENTL, ISNULL(IS_DELETED, 0)
                    FROM dbo.THE_LOAI
                    WHERE ISNULL(IS_DELETED, 0) = 0 OR MATL IN ({marks})
                    ORDER BY TENTL
                """, tuple(selected_genres))
            else:
                cursor.execute("""
                    SELECT MATL, TENTL, ISNULL(IS_DELETED, 0)
                    FROM dbo.THE_LOAI
                    WHERE ISNULL(IS_DELETED, 0) = 0 ORDER BY TENTL
                """)
            genres = cursor.fetchall()

            if selected_brand is None:
                cursor.execute("""
                    SELECT MATH, TENTH, ISNULL(IS_DELETED, 0)
                    FROM dbo.THUONG_HIEU
                    WHERE ISNULL(IS_DELETED, 0) = 0 ORDER BY TENTH
                """)
            else:
                cursor.execute("""
                    SELECT MATH, TENTH, ISNULL(IS_DELETED, 0)
                    FROM dbo.THUONG_HIEU
                    WHERE ISNULL(IS_DELETED, 0) = 0 OR MATH = ?
                    ORDER BY TENTH
                """, selected_brand)
            brands = cursor.fetchall()

            return {
                "publishers": publishers, "authors": authors,
                "genres": genres, "brands": brands,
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
            if product["loai"] == "Sách":
                cursor.execute("""
                    SELECT S.ISBN, S.NAMXB, NXB.TENNXB
                    FROM dbo.SACH S
                    LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
                    WHERE S.MASP = ?
                """, product_code)
                book = cursor.fetchone()
                product["isbn"] = book[0] if book else None
                product["namxb"] = book[1] if book else None
                product["ten_nxb"] = book[2] if book else None
                cursor.execute("""
                    SELECT TG.TENTG
                    FROM dbo.THUOC_TG TTG
                    JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                    WHERE TTG.MASP = ? ORDER BY TG.TENTG
                """, product_code)
                product["authors"] = [row[0] for row in cursor.fetchall()]
                cursor.execute("""
                    SELECT TL.TENTL
                    FROM dbo.THUOC_TL TTL
                    JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                    WHERE TTL.MASP = ? ORDER BY TL.TENTL
                """, product_code)
                product["genres"] = [row[0] for row in cursor.fetchall()]
            else:
                cursor.execute("""
                    SELECT SPK.NGAYSX, TH.TENTH, TH.XUATXU
                    FROM dbo.SAN_PHAM_KHAC SPK
                    LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
                    WHERE SPK.MASP = ?
                """, product_code)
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
            cursor.execute("""
                SELECT
                    CASE WHEN HAS_PERMS_BY_NAME(
                        'dbo.sp_LuuSanPham', 'OBJECT', 'EXECUTE'
                    ) = 1 THEN 1 ELSE 0 END,
                    CASE WHEN HAS_PERMS_BY_NAME(
                        'dbo.sp_LuuSanPham', 'OBJECT', 'EXECUTE'
                    ) = 1 THEN 1 ELSE 0 END,
                    CASE WHEN HAS_PERMS_BY_NAME(
                        'dbo.sp_XoaMemSanPham', 'OBJECT', 'EXECUTE'
                    ) = 1 THEN 1 ELSE 0 END,
                    CASE
                        WHEN LOWER(ORIGINAL_LOGIN()) = N'admin'
                          OR (
                              IS_ROLEMEMBER(N'rl_QuanLy') = 1
                              AND EXISTS (
                                  SELECT 1
                                  FROM dbo.NHAN_VIEN
                                  WHERE LOWER(MANV) = LOWER(ORIGINAL_LOGIN())
                                    AND VAITRO = N'Quản lý'
                              )
                          )
                        THEN 1 ELSE 0
                    END
            """)
            row = cursor.fetchone()
            return {
                "can_add": bool(row[0]),
                "can_edit": bool(row[1]),
                "can_delete": bool(row[2]),
                "can_edit_sale_price": bool(row[3]),
            }
        finally:
            cursor.close()

    @staticmethod
    def _next_product_code(cursor, lock_table=False):
        """Sinh mã SP theo hậu tố lớn nhất, tính cả sản phẩm đã xóa mềm."""
        table_hint = " WITH (TABLOCKX, HOLDLOCK)" if lock_table else ""
        cursor.execute(f"""
            SELECT COALESCE(
                MAX(TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18))),
                0
            )
            FROM dbo.SAN_PHAM{table_hint}
            WHERE UPPER(LEFT(MASP, 2)) = 'SP'
              AND TRY_CONVERT(BIGINT, SUBSTRING(MASP, 3, 18)) IS NOT NULL
        """)
        code = f"SP{int(cursor.fetchone()[0] or 0) + 1:03d}"
        if len(code) > 20:
            raise ValueError("Đã vượt giới hạn độ dài mã sản phẩm (20 ký tự).")
        return code

    def preview_next_product_code(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            code = self._next_product_code(cursor)
            conn.commit()
            return code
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
