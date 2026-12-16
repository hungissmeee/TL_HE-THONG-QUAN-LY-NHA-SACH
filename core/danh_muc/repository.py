"""Repository SQL cho tác giả, thể loại, nhà xuất bản và thương hiệu."""

from core.catalog_config import CATALOGS
from core.sql_support import resolve_connection


class CatalogRepository:
    """Thực hiện truy vấn CRUD cho một loại danh mục được cấu hình sẵn."""

    def __init__(self, connection_source, catalog_type):
        if catalog_type not in CATALOGS:
            raise ValueError(f"Loại danh mục không hợp lệ: {catalog_type}")
        self.connection_source = connection_source
        self.catalog_type = catalog_type
        self.config = CATALOGS[catalog_type]

    def can_soft_delete(self):
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute("EXEC dbo.sp_QuyenXoaMemDanhMuc")
            row = cursor.fetchone()
            return bool(row and row[0])
        finally:
            cursor.close()

    def list_records(self, keyword=""):
        """Lấy danh sách theo loại danh mục đã cấu hình."""
        config_by_type = {
            "authors": ("TAC_GIA", ("MATG", "TENTG")),
            "genres": ("THE_LOAI", ("MATL", "TENTL")),
            "publishers": ("NHA_XUAT_BAN", ("MANXB", "TENNXB", "DIACHI")),
            "brands": ("THUONG_HIEU", ("MATH", "TENTH", "XUATXU")),
            "book_categories": ("DANH_MUC_SACH", ("MADMS", "TENDMS")),
        }
        table, columns = config_by_type[self.catalog_type]
        keyword = str(keyword or "").strip() or None
        search_columns = columns

        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            where = " OR ".join(
                f"{column} LIKE N'%' + @Keyword + N'%'" for column in search_columns
            )
            cursor.execute(f"""
                DECLARE @Keyword NVARCHAR(200) = ?;
                SET @Keyword = NULLIF(LTRIM(RTRIM(@Keyword)), N'');

                SELECT {", ".join(columns)}
                FROM dbo.{table}
                WHERE ISNULL(IS_DELETED, 0) = 0
                  AND (@Keyword IS NULL OR {where})
                ORDER BY {columns[0]};
            """, keyword)
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def preview_next_code(self):
        """Sinh mã dự kiến cho loại danh mục đã cấu hình."""
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            code_config = {
                "authors": ("TAC_GIA", "MATG", "TG", 3),
                "genres": ("THE_LOAI", "MATL", "TL", 3),
                "publishers": ("NHA_XUAT_BAN", "MANXB", "NXB", 4),
                "brands": ("THUONG_HIEU", "MATH", "TH", 3),
                "book_categories": ("DANH_MUC_SACH", "MADMS", "DMS", 4),
            }
            table, column, prefix, number_start = code_config[self.catalog_type]
            cursor.execute(f"""
                IF USER_NAME() <> N'admin'
                   AND ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'), 0) <> 1
                   AND ISNULL(IS_ROLEMEMBER(N'rl_NhanVienKho'), 0) <> 1
                    THROW 53704, N'Không có quyền xem mã danh mục dự kiến.', 1;

                DECLARE @LastNumber BIGINT;
                SELECT @LastNumber = COALESCE(
                    MAX(TRY_CONVERT(BIGINT, SUBSTRING({column}, {number_start}, 18))), 0
                )
                FROM dbo.{table}
                WHERE UPPER(LEFT({column}, {number_start - 1})) = ?
                  AND TRY_CONVERT(BIGINT, SUBSTRING({column}, {number_start}, 18)) IS NOT NULL;

                DECLARE @Number VARCHAR(18) = CONVERT(VARCHAR(18), @LastNumber + 1);
                SELECT ? + CASE WHEN LEN(@Number) < 3
                    THEN REPLICATE('0', 3 - LEN(@Number)) + @Number
                    ELSE @Number END;
            """, prefix, prefix)
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("SQL Server không trả về mã danh mục dự kiến.")
            conn.commit()
            return str(row[0])
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def create_record(self, values):
        """Kiểm tra cấu trúc đầu vào rồi gọi Stored Procedure tạo danh mục."""
        config = self.config
        values = list(values or [])
        if len(values) != len(config["fields"]):
            raise ValueError("Dữ liệu danh mục không đúng cấu trúc.")

        normalized = []
        missing = []
        id_index = None
        for index, (column, label, _placeholder, max_length, required) in enumerate(config["fields"]):
            if column == config["id_column"]:
                id_index = index
            value = str(values[index] or "").strip()
            if len(value) > max_length:
                raise ValueError(f"{label.replace(':', '')} vượt quá {max_length} ký tự.")
            if required and column != config["id_column"] and not value:
                missing.append(label.replace(":", ""))
            normalized.append(value or None)
        if missing:
            raise ValueError("Vui lòng nhập: " + ", ".join(missing))
        if id_index is None:
            raise RuntimeError("Cấu hình danh mục thiếu cột mã.")

        name = normalized[1]
        extra = normalized[2] if len(normalized) > 2 else None
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @CategoryType VARCHAR(20) = ?;
                DECLARE @CategoryName NVARCHAR(100) = ?;
                DECLARE @Extra NVARCHAR(255) = ?;
                EXEC dbo.sp_ThemDanhMuc
                    @Loai = @CategoryType,
                    @Ten = @CategoryName,
                    @ThongTin = @Extra;
            """, self.catalog_type, name, extra)
            row = cursor.fetchone()
            if row is None or not row[0]:
                raise RuntimeError("Stored Procedure không trả về mã danh mục.")
            code = str(row[0])
            conn.commit()
            return code
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def update_record(self, record_id, values):
        """Gọi Stored Procedure cập nhật danh mục theo loại đã cấu hình."""
        config = self.config
        values = list(values or [])
        editable_fields = [
            field for field in config["fields"]
            if field[0] != config["id_column"]
        ]
        if len(values) != len(editable_fields):
            raise ValueError("Dữ liệu cập nhật danh mục không đúng cấu trúc.")

        normalized = []
        missing = []
        for value, field in zip(values, editable_fields):
            _column, label, _placeholder, max_length, required = field
            value = str(value or "").strip()
            if len(value) > max_length:
                raise ValueError(f"{label.replace(':', '')} vượt quá {max_length} ký tự.")
            if required and not value:
                missing.append(label.replace(":", ""))
            normalized.append(value or None)
        if missing:
            raise ValueError("Vui lòng nhập: " + ", ".join(missing))

        name = normalized[0]
        extra = normalized[1] if len(normalized) > 1 else None
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @CategoryType VARCHAR(20) = ?;
                DECLARE @CategoryCode VARCHAR(20) = ?;
                DECLARE @CategoryName NVARCHAR(100) = ?;
                DECLARE @Extra NVARCHAR(255) = ?;
                EXEC dbo.sp_SuaDanhMuc
                    @Loai = @CategoryType,
                    @Ma = @CategoryCode,
                    @Ten = @CategoryName,
                    @ThongTin = @Extra;
            """, self.catalog_type, str(record_id), name, extra)
            row = cursor.fetchone()
            if row is None or not bool(row[0]):
                raise RuntimeError("Stored Procedure không xác nhận cập nhật danh mục.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def soft_delete(self, record_id):
        """Gọi Stored Procedure xóa mềm danh mục."""
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute(
                "EXEC dbo.sp_XoaMemDanhMuc @Loai = ?, @Ma = ?",
                self.catalog_type, str(record_id),
            )
            row = cursor.fetchone()
            if row is None or not bool(row[0]):
                raise RuntimeError("Stored Procedure không xác nhận xóa mềm danh mục.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
