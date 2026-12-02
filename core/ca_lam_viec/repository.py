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

    def get_employee_role(self, username):
        if str(username or "").strip().casefold() == "admin":
            return "Quản trị hệ thống"
        row = self._fetch_one(
            "SELECT VAITRO FROM dbo.NHAN_VIEN WHERE MANV = ?",
            (str(username or "").strip(),),
        )
        if row is None:
            raise LookupError("Không tìm thấy hồ sơ nhân viên đang đăng nhập.")
        return str(row[0] or "").strip()

    def get_server_time(self):
        row = self._fetch_one("SELECT SYSDATETIME()")
        if row is None:
            raise RuntimeError("SQL Server không trả về thời gian máy chủ.")
        return row[0]

    def list_employee_shifts(self, username, is_accountant=False):
        return self._fetch_all("""
            DECLARE @Now DATETIME2(7) = SYSDATETIME();
            DECLARE @EmployeeCode VARCHAR(20) = ?;
            DECLARE @IsAccountant BIT = ?;

            SELECT
                C.MACA,
                C.SOCA,
                CAST(C.NGAYLAM AS DATE) AS NGAYLAM_NGAY,
                C.TGMO,
                C.TGDONG,
                COUNT(DISTINCT L.MANV) AS EmployeeCount,
                CASE
                    WHEN MAX(CASE WHEN L.MANV = @EmployeeCode THEN 1 ELSE 0 END) = 1
                    THEN 1 ELSE 0
                END AS IsRegistered,
                C.TMCUOICA,
                CASE WHEN @Now >= ShiftTime.EndAt THEN 1 ELSE 0 END AS IsEnded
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
            ) ShiftTime
            LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
            WHERE C.TGMO IS NOT NULL
              AND C.TGDONG IS NOT NULL
              AND (
                    (@Now >= ShiftTime.StartAt AND @Now < ShiftTime.EndAt)
                    OR (
                        @IsAccountant = 1
                        AND @Now >= ShiftTime.EndAt
                        AND C.TMCUOICA IS NULL
                    )
              )
            GROUP BY C.MACA, C.SOCA, CAST(C.NGAYLAM AS DATE),
                     C.TGMO, C.TGDONG, C.TMCUOICA, ShiftTime.EndAt
            ORDER BY CAST(C.NGAYLAM AS DATE) DESC, C.SOCA;
        """, (
            str(username or "").strip(),
            int(bool(is_accountant)),
        ))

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
        row = self._fetch_one("""
            DECLARE @Now DATETIME2(7) = SYSDATETIME();
            DECLARE @Today DATE = CONVERT(DATE, @Now);

            SELECT
                @Now AS SERVER_TIME,
                COUNT(DISTINCT C.MACA) AS ACTIVE_SHIFTS,
                COUNT(DISTINCT L.MANV) AS ACTIVE_EMPLOYEES,
                (
                    SELECT COUNT(*)
                    FROM dbo.CA_LAM_VIEC
                    WHERE NGAYLAM >= @Today
                      AND NGAYLAM < DATEADD(DAY, 1, @Today)
                ) AS TODAY_SHIFTS
            FROM dbo.vw_ThongTinCaLamViec C
            LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
            WHERE @Now >= C.StartAt AND @Now < C.EndAt;
        """)
        if row is None:
            raise RuntimeError("SQL Server không trả về tổng quan ca làm việc.")
        return {
            "server_time": row[0],
            "active_shifts": int(row[1] or 0),
            "active_employees": int(row[2] or 0),
            "today_shifts": int(row[3] or 0),
        }

    def list_current_shifts(self):
        return self._fetch_all("""
            DECLARE @Now DATETIME2(7) = SYSDATETIME();

            SELECT
                C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG,
                COUNT(DISTINCT L.MANV), C.TMCUOICA
            FROM dbo.vw_ThongTinCaLamViec C
            LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
            WHERE @Now >= C.StartAt AND @Now < C.EndAt
            GROUP BY
                C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG, C.TMCUOICA
            ORDER BY C.SOCA;
        """)

    def list_shift_history(
        self, period="all", start_date=None, end_date=None, keyword=""
    ):
        if period not in {
            "all", "today", "yesterday", "7days", "30days",
            "this_week", "this_month", "last_month", "this_year", "custom",
        }:
            raise ValueError("Khoảng thời gian lịch sử ca không hợp lệ.")

        keyword = str(keyword or "").strip()
        if len(keyword) > 200:
            raise ValueError("Từ khóa tìm kiếm lịch sử ca không được vượt quá 200 ký tự.")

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
            from datetime import date
            start_date = end_date = date.today().isoformat()

        return self._fetch_all("""
            IF USER_NAME() <> N'admin'
               AND ISNULL(IS_ROLEMEMBER(N'rl_QuanLy'), 0) <> 1
                THROW 52301, N'Chỉ quản lý được phép xem lịch sử ca.', 1;

            DECLARE @Now DATETIME2(7) = SYSDATETIME();
            DECLARE @Today DATE = CONVERT(DATE, @Now);
            DECLARE @Period VARCHAR(10) = ?;
            DECLARE @StartDate DATE = ?;
            DECLARE @EndDate DATE = ?;
            DECLARE @Keyword NVARCHAR(200) = ?;

            SELECT
                C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG,
                COUNT(DISTINCT L.MANV), C.TMDAUCA, C.TMCUOICA,
                CASE
                    WHEN @Now >= ShiftTime.StartAt AND @Now < ShiftTime.EndAt
                        THEN N'Đang diễn ra'
                    WHEN @Now < ShiftTime.StartAt THEN N'Sắp bắt đầu'
                    ELSE N'Đã kết thúc'
                END AS ShiftStatus
            FROM dbo.CA_LAM_VIEC C
            CROSS APPLY (
                SELECT
                    DATEADD(SECOND,
                        DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGMO),
                        CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2)) AS StartAt,
                    DATEADD(SECOND,
                        DATEDIFF(SECOND, CAST('00:00:00' AS TIME), C.TGDONG),
                        DATEADD(DAY, CASE WHEN C.TGDONG <= C.TGMO THEN 1 ELSE 0 END,
                            CAST(CAST(C.NGAYLAM AS DATE) AS DATETIME2))) AS EndAt
            ) ShiftTime
            LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
            WHERE (
                @Period = 'all'
                OR (@Period = 'today' AND C.NGAYLAM >= @Today
                    AND C.NGAYLAM < DATEADD(DAY, 1, @Today))
                OR (@Period = 'yesterday' AND C.NGAYLAM >= DATEADD(DAY, -1, @Today)
                    AND C.NGAYLAM < @Today)
                OR (@Period = '7days' AND C.NGAYLAM >= DATEADD(DAY, -6, @Today)
                    AND C.NGAYLAM < DATEADD(DAY, 1, @Today))
                OR (@Period = '30days' AND C.NGAYLAM >= DATEADD(DAY, -29, @Today)
                    AND C.NGAYLAM < DATEADD(DAY, 1, @Today))
                OR (@Period = 'this_week' AND C.NGAYLAM >= DATEADD(
                    DAY, -(DATEDIFF(DAY, DATEFROMPARTS(1900, 1, 1), @Today) % 7), @Today)
                    AND C.NGAYLAM < DATEADD(DAY, 1, @Today))
                OR (@Period = 'this_month'
                    AND C.NGAYLAM >= DATEFROMPARTS(YEAR(@Now), MONTH(@Now), 1)
                    AND C.NGAYLAM < DATEADD(DAY, 1, @Today))
                OR (@Period = 'last_month'
                    AND C.NGAYLAM >= DATEADD(MONTH, -1, DATEFROMPARTS(YEAR(@Now), MONTH(@Now), 1))
                    AND C.NGAYLAM < DATEFROMPARTS(YEAR(@Now), MONTH(@Now), 1))
                OR (@Period = 'this_year'
                    AND C.NGAYLAM >= DATEFROMPARTS(YEAR(@Now), 1, 1)
                    AND C.NGAYLAM < DATEADD(DAY, 1, @Today))
                OR (@Period = 'custom' AND C.NGAYLAM >= @StartDate
                    AND C.NGAYLAM < DATEADD(DAY, 1, @EndDate))
            )
            AND (
                @Keyword = N''
                OR CAST(C.MACA AS NVARCHAR(50)) LIKE N'%' + @Keyword + N'%'
                OR CAST(C.SOCA AS NVARCHAR(10)) LIKE N'%' + @Keyword + N'%'
                OR EXISTS (
                    SELECT 1
                    FROM dbo.LAMCA LS
                    INNER JOIN dbo.NHAN_VIEN NV ON NV.MANV = LS.MANV
                    WHERE LS.MACA = C.MACA
                      AND (CAST(NV.MANV AS NVARCHAR(50)) LIKE N'%' + @Keyword + N'%'
                           OR COALESCE(NV.TENNV, N'') LIKE N'%' + @Keyword + N'%')
                )
            )
            GROUP BY C.MACA, C.NGAYLAM, C.SOCA, C.TGMO, C.TGDONG,
                     C.TMDAUCA, C.TMCUOICA, ShiftTime.StartAt, ShiftTime.EndAt
            ORDER BY C.NGAYLAM DESC, C.SOCA DESC;
        """, (period, start_date, end_date, keyword))

    def get_shift_detail(self, shift_id):
        """Lấy thông tin gốc của một ca để mở từ các mã ca liên kết."""
        row = self._fetch_one("""
            DECLARE @Now DATETIME2(7) = SYSDATETIME();

            SELECT
                C.MACA, C.SOCA, C.NGAYLAM_NGAY,
                C.TGMO, C.TGDONG,
                COUNT(DISTINCT L.MANV),
                C.TMDAUCA, C.TMCUOICA,
                CASE
                    WHEN C.TMCUOICA IS NOT NULL THEN N'Đã chốt'
                    WHEN @Now < C.StartAt THEN N'Sắp bắt đầu'
                    WHEN @Now < C.EndAt THEN N'Đang diễn ra'
                    ELSE N'Đã kết thúc'
                END
            FROM dbo.vw_ThongTinCaLamViec C
            LEFT JOIN dbo.LAMCA L ON L.MACA = C.MACA
            WHERE C.MACA = ?
            GROUP BY
                C.MACA, C.SOCA, C.NGAYLAM_NGAY, C.TGMO, C.TGDONG,
                C.TMDAUCA, C.TMCUOICA, C.StartAt, C.EndAt;
        """, (int(shift_id),))
        if row is None:
            return None
        return {
            "maca": row[0], "soca": row[1], "ngaylam": row[2],
            "tgmo": row[3], "tgdong": row[4],
            "so_nhan_vien": row[5], "tien_dau_ca": row[6],
            "tien_cuoi_ca": row[7], "trang_thai": row[8],
        }

    def get_shift_roster(self, shift_id):
        return self._fetch_all("""
            SELECT NV.MANV, NV.TENNV, NV.VAITRO, NV.SDT
            FROM dbo.LAMCA LC
            INNER JOIN dbo.NHAN_VIEN NV ON NV.MANV = LC.MANV
            WHERE LC.MACA = ?
            ORDER BY NV.MANV;
        """, (int(shift_id),))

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
