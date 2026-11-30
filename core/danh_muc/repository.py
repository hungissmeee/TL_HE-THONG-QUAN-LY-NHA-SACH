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
        """Kiểm tra quyền gọi Stored Procedure xóa mềm danh mục."""
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT HAS_PERMS_BY_NAME(
                    'dbo.sp_XoaMemDanhMuc', 'OBJECT', 'EXECUTE'
                )
            """)
            row = cursor.fetchone()
            return bool(row and row[0] == 1)
        finally:
            cursor.close()

    def list_records(self, keyword=""):
        """Lấy các bản ghi chưa xóa mềm, hỗ trợ tìm trên các cột đã cấu hình."""
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            base_sql, order_by = self.config["select_sql"].rsplit(" ORDER BY ", 1)
            keyword = str(keyword or "").strip()
            params = []
            if keyword:
                conditions = []
                for column in self.config["search_columns"]:
                    conditions.append(
                        f"CONVERT(NVARCHAR(4000), {column}) LIKE ?"
                    )
                    params.append(f"%{keyword}%")
                sql = base_sql + " AND (" + " OR ".join(conditions) + ") ORDER BY " + order_by
                cursor.execute(sql, *params)
            else:
                cursor.execute(self.config["select_sql"])
            columns = [field[0] for field in self.config["fields"]]
            return [
                {column: value for column, value in zip(columns, row)}
                for row in cursor.fetchall()
            ]
        finally:
            cursor.close()

    def _next_code(self, cursor, lock_table=False):
        """Sinh mã từ hậu tố lớn nhất, tính cả bản ghi đã xóa mềm."""
        config = self.config
        prefix = config["code_prefix"]
        id_column = config["id_column"]
        table = config["table"]
        table_hint = " WITH (TABLOCKX, HOLDLOCK)" if lock_table else ""
        prefix_len = len(prefix)
        sql = f"""
            SELECT COALESCE(
                MAX(TRY_CONVERT(BIGINT, SUBSTRING({id_column}, {prefix_len + 1}, 20))),
                0
            )
            FROM dbo.{table}{table_hint}
            WHERE UPPER(LEFT({id_column}, {prefix_len})) = ?
              AND TRY_CONVERT(BIGINT, SUBSTRING({id_column}, {prefix_len + 1}, 20)) IS NOT NULL
        """
        cursor.execute(sql, prefix)
        number = int(cursor.fetchone()[0] or 0) + 1
        code = f"{prefix}{number:03d}"
        if len(code) > 20:
            raise ValueError(f"Mã {id_column} vượt quá 20 ký tự.")
        return code

    def preview_next_code(self):
        """Đọc mã dự kiến để hiển thị; mã thật được sinh lại trong transaction thêm."""
        conn = resolve_connection(self.connection_source)
        cursor = conn.cursor()
        try:
            code = self._next_code(cursor)
            conn.commit()
            return code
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
