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
        """Kiểm tra thời gian, tài khoản gốc, trùng ca và ghi đăng ký nguyên tử."""
        conn = self._connection()
        cursor = conn.cursor()
        sql = """
            SET XACT_ABORT ON;
            DECLARE @Maca INT = ?;
            DECLARE @Manv VARCHAR(20) = ?;
            DECLARE @Now DATETIME2 = SYSDATETIME();
            DECLARE @WorkDate DATE;
            DECLARE @StartTime TIME;
            DECLARE @EndTime TIME;
            DECLARE @StartAt DATETIME2;
            DECLARE @EndAt DATETIME2;
            DECLARE @ClosingCash DECIMAL(15,2);

            IF LOWER(ORIGINAL_LOGIN()) <> LOWER(@Manv)
                THROW 51100, N'Tài khoản SQL Server không khớp với mã nhân viên.', 1;

            SELECT
                @WorkDate = CAST(NGAYLAM AS DATE),
                @StartTime = TGMO,
                @EndTime = TGDONG,
                @ClosingCash = TMCUOICA
            FROM dbo.CA_LAM_VIEC WITH (UPDLOCK, HOLDLOCK)
            WHERE MACA = @Maca;

            IF @WorkDate IS NULL OR @StartTime IS NULL OR @EndTime IS NULL
                THROW 51101, N'Không tìm thấy ca hoặc ca chưa được cấu hình giờ làm.', 1;

            SET @StartAt = DATEADD(
                SECOND,
                DATEDIFF(SECOND, CAST('00:00:00' AS TIME), @StartTime),
                CAST(@WorkDate AS DATETIME2)
            );

            SET @EndAt = DATEADD(
                SECOND,
                DATEDIFF(SECOND, CAST('00:00:00' AS TIME), @EndTime),
                DATEADD(
                    DAY,
                    CASE WHEN @EndTime <= @StartTime THEN 1 ELSE 0 END,
                    CAST(@WorkDate AS DATETIME2)
                )
            );

            IF NOT (@Now >= @StartAt AND @Now < @EndAt)
                THROW 51102, N'Chỉ được đăng ký ca đang diễn ra tại thời điểm hiện tại.', 1;

            IF @ClosingCash IS NOT NULL
                THROW 51103, N'Ca này đã được chốt, không thể đăng ký thêm.', 1;

            IF EXISTS (
                SELECT 1 FROM dbo.LAMCA
                WHERE MANV = @Manv AND MACA = @Maca
            )
                THROW 51104, N'Bạn đã đăng ký ca này rồi.', 1;

            IF EXISTS (
                SELECT 1
                FROM dbo.LAMCA L
                INNER JOIN dbo.CA_LAM_VIEC C ON C.MACA = L.MACA
                CROSS APPLY (
                    SELECT
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGMO),
                            CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                        ) AS ExistingStartAt,
                        DATEADD(
                            SECOND,
                            DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGDONG),
                            DATEADD(
                                DAY,
                                CASE WHEN C.TGDONG <= C.TGMO THEN 1 ELSE 0 END,
                                CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)
                            )
                        ) AS ExistingEndAt
                ) ExistingShift
                WHERE L.MANV = @Manv
                  AND C.MACA <> @Maca
                  AND C.TGMO IS NOT NULL
                  AND C.TGDONG IS NOT NULL
                  AND @StartAt < ExistingShift.ExistingEndAt
                  AND @EndAt > ExistingShift.ExistingStartAt
            )
                THROW 51105, N'Ca này bị trùng thời gian với ca bạn đã đăng ký.', 1;

            INSERT INTO dbo.LAMCA (MANV, MACA)
            VALUES (@Manv, @Maca);
        """
        try:
            cursor.execute(sql, int(shift_id), str(username or "").strip())
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def record_closing_cash(self, shift_id, username, closing_cash):
        """Kế toán chốt tiền cuối ca sau giờ kết thúc; mỗi ca chỉ chốt một lần."""
        username = str(username or "").strip()
        try:
            cash = Decimal(str(closing_cash))
        except (InvalidOperation, TypeError, ValueError):
            raise ValueError("Tiền cuối ca phải là số hợp lệ.")
        if not cash.is_finite() or cash < 0:
            raise ValueError("Tiền cuối ca phải là số không âm.")

        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    CASE
                        WHEN LOWER(USER_NAME()) = N'admin' THEN 1
                        WHEN LOWER(USER_NAME()) = LOWER(?)
                         AND LOWER(ORIGINAL_LOGIN()) = LOWER(?)
                         AND IS_ROLEMEMBER(N'rl_KeToan') = 1
                         AND EXISTS (
                             SELECT 1 FROM dbo.NHAN_VIEN
                             WHERE MANV = ? AND LTRIM(RTRIM(VAITRO)) = N'Kế toán'
                         )
                        THEN 1 ELSE 0
                    END,
                    SYSDATETIME()
            """, username, username, username)
            auth = cursor.fetchone()
            if auth is None or int(auth[0] or 0) != 1:
                raise PermissionError("Chỉ Kế toán hoặc Admin được chốt tiền cuối ca.")
            server_now = auth[1]

            cursor.execute("""
                SELECT NGAYLAM, TGMO, TGDONG, TMCUOICA
                FROM dbo.CA_LAM_VIEC WITH (UPDLOCK, HOLDLOCK)
                WHERE MACA = ?
            """, int(shift_id))
            shift = cursor.fetchone()
            if shift is None:
                raise LookupError("Ca làm việc không còn tồn tại.")
            work_date, start_time, end_time, existing_cash = shift
            if work_date is None or start_time is None or end_time is None:
                raise ValueError("Ca làm việc chưa có ngày hoặc giờ làm hợp lệ.")

            work_day = work_date.date() if isinstance(work_date, datetime) else work_date
            end_at = datetime.combine(work_day, end_time)
            if end_time <= start_time:
                end_at += timedelta(days=1)
            if server_now < end_at:
                raise ValueError("Chỉ được ghi tiền sau khi ca đã kết thúc.")
            if existing_cash is not None:
                raise ValueError("Tiền cuối ca đã được ghi. Mỗi ca chỉ được chốt một lần.")

            cursor.execute("""
                UPDATE dbo.CA_LAM_VIEC
                SET TMCUOICA = ?
                WHERE MACA = ? AND TMCUOICA IS NULL
            """, cash, int(shift_id))
            if cursor.rowcount != 1:
                raise RuntimeError("Không thể chốt ca. Vui lòng tải lại dữ liệu.")

            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def create_shift(self, values):
        """Tạo một trong ba ca cố định; UNIQUE(NGAYLAM, SOCA) chặn race condition."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT COUNT(*)
                FROM dbo.CA_LAM_VIEC WITH (UPDLOCK, HOLDLOCK)
                WHERE CONVERT(date, NGAYLAM) = ? AND SOCA = ?
            """, values["ngaylam"], values["soca"])
            if int(cursor.fetchone()[0] or 0) > 0:
                raise ValueError(
                    f"Ca {values['soca']} đã tồn tại trong ngày {values['ngaylam']}."
                )
            cursor.execute("""
                INSERT INTO dbo.CA_LAM_VIEC
                    (SOCA, TGMO, TGDONG, NGAYLAM, TMDAUCA, TMCUOICA)
                OUTPUT INSERTED.MACA
                VALUES (?, ?, ?, ?, ?, NULL)
            """, values["soca"], values["tgmo"], values["tgdong"],
                 values["ngaylam"], values["tmdauca"])
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("SQL Server không trả về mã ca vừa tạo.")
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
        """Chỉ xóa ca chưa bắt đầu, chưa chốt và chưa phát sinh hóa đơn."""
        conn = self._connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                SELECT
                    CASE
                        WHEN TGMO IS NOT NULL
                         AND DATEADD(
                                SECOND,
                                DATEDIFF(SECOND, CAST('00:00:00' AS TIME), TGMO),
                                CAST(CAST(NGAYLAM AS DATE) AS DATETIME2)
                             ) > SYSDATETIME()
                         AND TMCUOICA IS NULL
                        THEN 1 ELSE 0
                    END
                FROM dbo.CA_LAM_VIEC WITH (UPDLOCK, HOLDLOCK)
                WHERE MACA = ?
            """, int(shift_id))
            row = cursor.fetchone()
            if row is None:
                raise LookupError("Ca làm việc không còn tồn tại.")
            if not bool(row[0]):
                raise ValueError(
                    "Chỉ được xóa ca chưa bắt đầu và chưa chốt tiền cuối ca."
                )

            cursor.execute("""
                SELECT TOP 1 MAHD
                FROM dbo.HOA_DON WITH (UPDLOCK, HOLDLOCK)
                WHERE MACA = ?
            """, int(shift_id))
            if cursor.fetchone() is not None:
                raise ValueError(
                    "Không thể xóa ca vì đã có hóa đơn liên kết với ca này."
                )

            # LAMCA tu dong duoc xoa boi FK ON DELETE CASCADE khi xoa ca.
            # Quan ly khong can va khong duoc cap quyen DELETE truc tiep tren LAMCA.
            cursor.execute("DELETE FROM dbo.CA_LAM_VIEC WHERE MACA = ?", int(shift_id))
            if cursor.rowcount != 1:
                raise RuntimeError("Không thể xóa ca làm việc đã chọn.")
            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
