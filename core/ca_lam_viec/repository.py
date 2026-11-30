"""Repository SQL và transaction cho ca làm việc."""

from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from core.sql_support import resolve_connection


class CaLamViecRepository:
    """Đọc lịch ca và thực hiện đăng ký, tạo, chốt tiền, xóa ca."""

    def __init__(self, connection_source):
        self.connection_source = connection_source

    def _connection(self):
        return resolve_connection(self.connection_source)

    def get_employee_role(self, username):
        if str(username or "").strip().casefold() == "admin":
            return "Quản trị hệ thống"
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT VAITRO FROM dbo.NHAN_VIEN WHERE MANV = ?",
                str(username or "").strip(),
            )
            row = cursor.fetchone()
            if row is None:
                raise LookupError("Không tìm thấy hồ sơ nhân viên đang đăng nhập.")
            return str(row[0] or "").strip()
        finally:
            cursor.close()

    def get_server_time(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT SYSDATETIME()")
            return cursor.fetchone()[0]
        finally:
            cursor.close()

    def list_employee_shifts(self, username, is_accountant=False):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    C.MACA,
                    C.SOCA,
                    CAST(C.NGAYLAM AS DATE) AS NGAYLAM,
                    C.TGMO,
                    C.TGDONG,
                    COUNT(DISTINCT L.MANV) AS EmployeeCount,
                    CASE
                        WHEN MAX(CASE WHEN L.MANV = ? THEN 1 ELSE 0 END) = 1
                        THEN 1 ELSE 0
                    END AS IsRegistered,
                    C.TMCUOICA,
                    CASE WHEN SYSDATETIME() >= T.EndAt THEN 1 ELSE 0 END AS IsEnded
                FROM dbo.CA_LAM_VIEC C
                CROSS APPLY (
                    SELECT
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGMO),
                            CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                        ) AS StartAt,
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGDONG),
                            DATEADD(
                                DAY,
                                CASE WHEN C.TGDONG <= C.TGMO THEN 1 ELSE 0 END,
                                CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                            )
                        ) AS EndAt
                ) T
                LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
                WHERE C.TGMO IS NOT NULL
                  AND C.TGDONG IS NOT NULL
                  AND (
                        (SYSDATETIME() >= T.StartAt AND SYSDATETIME() < T.EndAt)
                        OR
                        (? = 1 AND SYSDATETIME() >= T.EndAt AND C.TMCUOICA IS NULL)
                  )
                GROUP BY C.MACA, C.SOCA, C.NGAYLAM, C.TGMO, C.TGDONG,
                         C.TMCUOICA, T.EndAt
                ORDER BY C.NGAYLAM DESC, C.SOCA;
            """, str(username or ""), int(bool(is_accountant)))
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def register_current_shift(self, shift_id, username):
        """Gọi Stored Procedure đăng ký ca với kiểm tra thời gian và ca trùng."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "EXEC dbo.sp_DangKyCa @MACA = ?, @MANV = ?",
                int(shift_id), str(username or "").strip(),
            )
            row = cursor.fetchone()
            if row is None or not bool(row[0]):
                raise RuntimeError("Stored Procedure không xác nhận đăng ký ca.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def record_closing_cash(self, shift_id, username, closing_cash):
        """Gọi Stored Procedure xác thực quyền, thời gian và chốt tiền cuối ca."""
        cash = Decimal(str(closing_cash))
        if not cash.is_finite() or cash < 0:
            raise ValueError("Tiền cuối ca phải là số không âm.")
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @ShiftId INT = ?;
                DECLARE @EmployeeCode VARCHAR(20) = ?;
                DECLARE @Cash DECIMAL(15,2) = ?;
                EXEC dbo.sp_ChotCa
                    @MACA = @ShiftId,
                    @MANV = @EmployeeCode,
                    @TMCUOICA = @Cash;
            """, int(shift_id), str(username or "").strip(), cash)
            row = cursor.fetchone()
            if row is None or not bool(row[0]):
                raise RuntimeError("Stored Procedure không xác nhận chốt ca.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def create_shift(self, values):
        """Gọi Stored Procedure tạo ca và nhận MACA từ SQL Server."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE @ShiftNumber INT = ?;
                DECLARE @OpenTime TIME(7) = ?;
                DECLARE @CloseTime TIME(7) = ?;
                DECLARE @WorkDate DATE = ?;
                DECLARE @OpeningCash DECIMAL(15,2) = ?;
                DECLARE @EmployeeCode VARCHAR(20) = ?;
                EXEC dbo.sp_TaoCa
                    @SOCA = @ShiftNumber,
                    @TGMO = @OpenTime,
                    @TGDONG = @CloseTime,
                    @NGAYLAM = @WorkDate,
                    @TMDAUCA = @OpeningCash,
                    @MANV = @EmployeeCode;
            """,
                values["soca"], values["tgmo"], values["tgdong"],
                values["ngaylam"], values["tmdauca"],
                str(getattr(self.connection_source, "username", "") or "").strip(),
            )
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("Stored Procedure không trả về mã ca vừa tạo.")
            shift_id = int(row[0])
            conn.commit()
            return shift_id
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def get_manager_summary(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT SYSDATETIME()")
            server_now = cursor.fetchone()[0]
            cursor.execute("""
                SELECT
                    COUNT(DISTINCT C.MACA),
                    COUNT(DISTINCT L.MANV)
                FROM dbo.CA_LAM_VIEC C
                CROSS APPLY (
                    SELECT
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGMO),
                            CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                        ) AS StartAt,
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGDONG),
                            DATEADD(
                                DAY, CASE WHEN C.TGDONG <= C.TGMO THEN 1 ELSE 0 END,
                                CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                            )
                        ) AS EndAt
                ) T
                LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
                WHERE SYSDATETIME() >= T.StartAt AND SYSDATETIME() < T.EndAt
            """)
            active = cursor.fetchone()
            cursor.execute("""
                SELECT COUNT(*)
                FROM dbo.CA_LAM_VIEC
                WHERE NGAYLAM >= CONVERT(date, SYSDATETIME())
                  AND NGAYLAM < DATEADD(day, 1, CONVERT(date, SYSDATETIME()))
            """)
            today_count = int(cursor.fetchone()[0] or 0)
            return {
                "server_time": server_now,
                "active_shifts": int(active[0] or 0),
                "active_employees": int(active[1] or 0),
                "today_shifts": today_count,
            }
        finally:
            cursor.close()

    def list_current_shifts(self):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG,
                    COUNT(DISTINCT L.MANV), C.TMCUOICA
                FROM dbo.CA_LAM_VIEC C
                CROSS APPLY (
                    SELECT
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGMO),
                            CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                        ) AS StartAt,
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGDONG),
                            DATEADD(
                                DAY, CASE WHEN C.TGDONG <= C.TGMO THEN 1 ELSE 0 END,
                                CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                            )
                        ) AS EndAt
                ) T
                LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
                WHERE SYSDATETIME() >= T.StartAt AND SYSDATETIME() < T.EndAt
                GROUP BY C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG, C.TMCUOICA
                ORDER BY C.SOCA
            """)
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def list_shift_history(
        self, period="all", start_date=None, end_date=None, keyword=""
    ):
        if period not in {
            "all", "today", "yesterday", "7days", "30days",
            "this_week", "this_month", "last_month", "this_year", "custom",
        }:
            raise ValueError("Khoảng thời gian lịch sử ca không hợp lệ.")

        keyword = str(keyword or "").strip()
        if period == "custom":
            from datetime import date

            try:
                start = date.fromisoformat(str(start_date or "").strip())
                end = date.fromisoformat(str(end_date or "").strip())
            except (TypeError, ValueError):
                raise ValueError("Ngày bắt đầu và ngày kết thúc không hợp lệ.")
            if start > end:
                raise ValueError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")
            start_date, end_date = start.isoformat(), end.isoformat()
        else:
            # Câu SQL luôn có đủ bốn tham số cố định cho mọi mốc lọc.
            # Hai ngày này chỉ được sử dụng khi @Period = 'custom'.
            from datetime import date
            today = date.today().isoformat()
            start_date = end_date = today
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                DECLARE
                    @Period VARCHAR(10) = ?,
                    @StartDate DATE = ?,
                    @EndDate DATE = ?,
                    @Keyword NVARCHAR(200) = ?;
                SELECT
                    C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG,
                    COUNT(DISTINCT L.MANV), C.TMDAUCA, C.TMCUOICA,
                    CASE
                        WHEN SYSDATETIME() >= T.StartAt AND SYSDATETIME() < T.EndAt
                            THEN N'Đang diễn ra'
                        WHEN SYSDATETIME() < T.StartAt
                            THEN N'Sắp bắt đầu'
                        ELSE N'Đã kết thúc'
                    END AS ShiftStatus
                FROM dbo.CA_LAM_VIEC C
                CROSS APPLY (
                    SELECT
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGMO),
                            CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                        ) AS StartAt,
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGDONG),
                            DATEADD(
                                DAY, CASE WHEN C.TGDONG <= C.TGMO THEN 1 ELSE 0 END,
                                CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                            )
                        ) AS EndAt
                ) T
                LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
                WHERE (
                    @Period = 'all'
                    OR (
                        @Period = 'today'
                        AND C.NGAYLAM >= CONVERT(date, SYSDATETIME())
                        AND C.NGAYLAM < DATEADD(day, 1, CONVERT(date, SYSDATETIME()))
                    )
                    OR (
                        @Period = 'yesterday'
                        AND C.NGAYLAM >= DATEADD(day, -1, CONVERT(date, SYSDATETIME()))
                        AND C.NGAYLAM < CONVERT(date, SYSDATETIME())
                    )
                    OR (
                        @Period = '7days'
                        AND C.NGAYLAM >= DATEADD(day, -6, CONVERT(date, SYSDATETIME()))
                        AND C.NGAYLAM < DATEADD(day, 1, CONVERT(date, SYSDATETIME()))
                    )
                    OR (
                        @Period = '30days'
                        AND C.NGAYLAM >= DATEADD(day, -29, CONVERT(date, SYSDATETIME()))
                        AND C.NGAYLAM < DATEADD(day, 1, CONVERT(date, SYSDATETIME()))
                    )
                    OR (
                        @Period = 'this_week'
                        AND C.NGAYLAM >= DATEADD(
                            day,
                            -(DATEDIFF(
                                day, DATEFROMPARTS(1900, 1, 1),
                                CONVERT(date, SYSDATETIME())
                            ) % 7),
                            CONVERT(date, SYSDATETIME())
                        )
                        AND C.NGAYLAM < DATEADD(day, 1, CONVERT(date, SYSDATETIME()))
                    )
                    OR (
                        @Period = 'this_month'
                        AND C.NGAYLAM >= DATEFROMPARTS(
                            YEAR(SYSDATETIME()), MONTH(SYSDATETIME()), 1
                        )
                        AND C.NGAYLAM < DATEADD(day, 1, CONVERT(date, SYSDATETIME()))
                    )
                    OR (
                        @Period = 'last_month'
                        AND C.NGAYLAM >= DATEADD(
                            month, -1,
                            DATEFROMPARTS(YEAR(SYSDATETIME()), MONTH(SYSDATETIME()), 1)
                        )
                        AND C.NGAYLAM < DATEFROMPARTS(
                            YEAR(SYSDATETIME()), MONTH(SYSDATETIME()), 1
                        )
                    )
                    OR (
                        @Period = 'this_year'
                        AND C.NGAYLAM >= DATEFROMPARTS(YEAR(SYSDATETIME()), 1, 1)
                        AND C.NGAYLAM < DATEADD(day, 1, CONVERT(date, SYSDATETIME()))
                    )
                    OR (
                        @Period = 'custom'
                        AND C.NGAYLAM >= @StartDate
                        AND C.NGAYLAM < DATEADD(day, 1, @EndDate)
                    )
                ) AND (
                    @Keyword = N''
                    OR CAST(C.MACA AS NVARCHAR(50)) LIKE N'%' + @Keyword + N'%'
                    OR CAST(C.SOCA AS NVARCHAR(10)) LIKE N'%' + @Keyword + N'%'
                    OR EXISTS (
                        SELECT 1
                        FROM dbo.LAMCA LS
                        INNER JOIN dbo.NHAN_VIEN NV ON NV.MANV = LS.MANV
                        WHERE LS.MACA = C.MACA
                          AND (
                              CAST(NV.MANV AS NVARCHAR(50)) LIKE N'%' + @Keyword + N'%'
                              OR COALESCE(NV.TENNV, N'') LIKE N'%' + @Keyword + N'%'
                          )
                    )
                )
                GROUP BY C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG,
                         C.TMDAUCA, C.TMCUOICA, T.StartAt, T.EndAt
                ORDER BY C.NGAYLAM DESC, C.SOCA DESC
            """, (period, start_date, end_date, keyword))
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def get_shift_detail(self, shift_id):
        """Lấy thông tin gốc của một ca để mở từ các mã ca liên kết."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    C.MACA, C.SOCA, CAST(C.NGAYLAM AS DATE),
                    C.TGMO, C.TGDONG,
                    COUNT(DISTINCT L.MANV),
                    C.TMDAUCA, C.TMCUOICA,
                    CASE
                        WHEN C.TMCUOICA IS NOT NULL THEN N'Đã chốt'
                        WHEN SYSDATETIME() < T.StartAt THEN N'Sắp bắt đầu'
                        WHEN SYSDATETIME() < T.EndAt THEN N'Đang diễn ra'
                        ELSE N'Đã kết thúc'
                    END
                FROM dbo.CA_LAM_VIEC C
                CROSS APPLY (
                    SELECT
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGMO),
                            CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                        ) AS StartAt,
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGDONG),
                            DATEADD(
                                DAY,
                                CASE WHEN C.TGDONG <= C.TGMO THEN 1 ELSE 0 END,
                                CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                            )
                        ) AS EndAt
                ) T
                LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
                WHERE C.MACA = ?
                GROUP BY C.MACA, C.SOCA, C.NGAYLAM, C.TGMO, C.TGDONG,
                         C.TMDAUCA, C.TMCUOICA, T.StartAt, T.EndAt
            """, int(shift_id))
            row = cursor.fetchone()
            if row is None:
                return None
            return {
                "maca": row[0], "soca": row[1], "ngaylam": row[2],
                "tgmo": row[3], "tgdong": row[4],
                "so_nhan_vien": row[5], "tien_dau_ca": row[6],
                "tien_cuoi_ca": row[7], "trang_thai": row[8],
            }
        finally:
            cursor.close()

    def get_shift_roster(self, shift_id):
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT NV.MANV, NV.TENNV, NV.VAITRO, NV.SDT
                FROM dbo.LAMCA LC
                INNER JOIN dbo.NHAN_VIEN NV ON NV.MANV = LC.MANV
                WHERE LC.MACA = ?
                ORDER BY NV.MANV
            """, int(shift_id))
            return [tuple(row) for row in cursor.fetchall()]
        finally:
            cursor.close()

    def delete_shift(self, shift_id):
        """Gọi Stored Procedure kiểm tra điều kiện và xóa ca làm việc."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "EXEC dbo.sp_XoaCa @MACA = ?, @MANV = ?",
                int(shift_id),
                str(getattr(self.connection_source, "username", "") or "").strip(),
            )
            row = cursor.fetchone()
            if row is None or not bool(row[0]):
                raise RuntimeError("Stored Procedure không xác nhận xóa ca.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
