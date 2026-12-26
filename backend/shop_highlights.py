"""Nhãn Shop dùng dữ liệu có sẵn, không thay đổi lược đồ hay quyền SQL."""
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

logger = logging.getLogger("bookstore.web.highlights")
DIRECTORY = Path(__file__).resolve().parents[1] / "runtime" / "shop"


@contextmanager
def _writer(name):
    """Serialize read/modify/write across API workers. Closing releases the file lock."""
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    with (DIRECTORY / (name + ".lock")).open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _read(name, default):
    try:
        return json.loads((DIRECTORY / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def _write(name, value):
    f = NamedTemporaryFile(mode="w", dir=DIRECTORY, encoding="utf-8", delete=False)
    tmp = Path(f.name)
    try:
        with f:
            json.dump(value, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, DIRECTORY / name)
    finally:
        tmp.unlink(missing_ok=True)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: str = Field(max_length=32)
    codes: list[str]

    @field_validator("codes")
    @classmethod
    def check_codes(cls, codes):
        if any(not code.strip() or len(code) > 20 or not code.isprintable() for code in codes):
            raise ValueError("Mã sản phẩm không hợp lệ.")
        if len(set(codes)) != len(codes):
            raise ValueError("Mã sản phẩm bị trùng.")
        return codes


def selection():
    try:
        return Selection.model_validate(_read("trending.json", {"revision": "", "codes": []}))
    except (OSError, ValueError) as exc:
        logger.exception("Không đọc được danh sách Xu hướng")
        raise HTTPException(503, "Không đọc được danh sách Xu hướng. Hãy kiểm tra tệp cấu hình Shop.") from exc


def catalog(db):
    current = selection()
    with closing(db.cursor()) as cursor:
        cursor.execute("""
            SELECT P.MASP, P.TENSP, S.MASP,
                   CASE WHEN S.MASP IS NOT NULL THEN NULLIF(S.NAMXB,0) ELSE YEAR(K.NGAYSX) END AS NAM,
                   N.TENNHOM,
                   CASE WHEN P.IS_DELETED=0 AND P.HIEN_THI_ONLINE=1 AND P.GIABAN>0 THEN 1 ELSE 0 END AS VISIBLE
            FROM dbo.SAN_PHAM P
            LEFT JOIN dbo.SACH S ON S.MASP=P.MASP
            LEFT JOIN dbo.SAN_PHAM_KHAC K ON K.MASP=P.MASP
            LEFT JOIN dbo.THANH_VIEN_NHOM M ON M.MASP=P.MASP
            LEFT JOIN dbo.NHOM_SAN_PHAM N ON N.MANHOM=M.MANHOM
            WHERE (P.IS_DELETED=0 AND P.HIEN_THI_ONLINE=1 AND P.GIABAN>0)
                OR P.MASP IN (SELECT value FROM OPENJSON(?))
            ORDER BY NAM DESC, P.TENSP COLLATE Vietnamese_CI_AS, P.MASP
        """, json.dumps(current.codes))
        items = [{"code": code, "name": name, "book": book is not None, "year": year,
                  "group": group, "visible": bool(visible)}
                 for code, name, book, year, group, visible in cursor.fetchall()]
    found = {item["code"] for item in items}
    items.extend({"code": code, "name": "Sản phẩm không còn trong danh mục", "book": False,
                  "year": None, "group": None, "visible": False}
                 for code in current.codes if code not in found)
    return {**current.model_dump(), "items": items}


def save(db, data: Selection):
    try:
        with _writer("trending"):
            return _save_selection(db, data)
    except OSError as exc:
        logger.exception("Không lưu được danh sách Xu hướng")
        raise HTTPException(503, "Không lưu được Xu hướng. Hãy kiểm tra quyền ghi trên máy chủ.") from exc


def _save_selection(db, data):
    current = selection()
    if data.revision != current.revision:
        raise HTTPException(409, "Danh sách đã được người khác cập nhật. Hãy tải lại trước khi chọn.")
    added = set(data.codes) - set(current.codes)
    if added:
        with closing(db.cursor()) as cursor:
            cursor.execute("""
                SELECT MASP FROM dbo.SAN_PHAM
                WHERE IS_DELETED=0 AND HIEN_THI_ONLINE=1 AND GIABAN>0
                  AND MASP IN (SELECT value FROM OPENJSON(?))
            """, json.dumps(sorted(added)))
            if {r[0] for r in cursor.fetchall()} != added:
                raise HTTPException(409, "Có sản phẩm không còn hiển thị trên Shop. Hãy tải lại danh sách.")
    updated = {"revision": uuid4().hex, "codes": sorted(data.codes)}
    _write("trending.json", updated)
    return updated


# Shop không có quyền đọc hóa đơn tại quầy. Chỉ lưu thời điểm, mã hàng và số lượng.
# Thu ngân đọc được mã hóa đơn có đổi trả nhưng không đọc được chi tiết trả hàng.
_COUNTER = """
    SELECT DATEADD(HOUR,-7,H.NGAYLAP), C.MASP, SUM(CONVERT(bigint,C.SOLUONG))
    FROM dbo.HOA_DON H JOIN dbo.CHI_TIET_HOA_DON C ON C.MAHD=H.MAHD
    WHERE H.TRANGTHAI=1 AND H.NGAYLAP>DATEADD(DAY,-30,DATEADD(HOUR,7,SYSUTCDATETIME()))
      AND NOT EXISTS (SELECT 1 FROM dbo.PHIEU_DOI_TRA R WHERE R.MAHD=H.MAHD)
    GROUP BY H.NGAYLAP, C.MASP
"""
_ADJUSTED = """
    SELECT DATEADD(HOUR,-7,H.NGAYLAP), C.MASP, SUM(CONVERT(bigint,C.SOLUONG)-COALESCE(R.SL,0))
    FROM dbo.HOA_DON H JOIN dbo.CHI_TIET_HOA_DON C ON C.MAHD=H.MAHD
    OUTER APPLY (
        SELECT SUM(CONVERT(bigint,T.SOLUONG)) AS SL
        FROM dbo.PHIEU_DOI_TRA P JOIN dbo.CHI_TIET_DOI_TRA T ON T.MAPDT=P.MAPDT
        WHERE P.MAHD=H.MAHD AND T.MASP=C.MASP AND T.HINH_THUC_XU_LY=0
    ) R
    WHERE H.TRANGTHAI=1 AND H.NGAYLAP>DATEADD(DAY,-30,DATEADD(HOUR,7,SYSUTCDATETIME()))
      AND EXISTS (SELECT 1 FROM dbo.PHIEU_DOI_TRA P WHERE P.MAHD=H.MAHD)
    GROUP BY H.NGAYLAP, C.MASP
"""


def refresh_counter(context):
    """Chỉ đọc sau khi nghiệp vụ hoàn tất. Lỗi bộ đệm không làm thất bại giao dịch."""
    try:
        with _writer("counter"), closing(context.db.get_connection().cursor()) as cursor:
            def rows(sql):
                cursor.execute(sql)
                return [(when.isoformat(), code, qty) for when, code, qty in cursor.fetchall() if qty > 0]

            plain = rows(_COUNTER)
            if "returns" in context.principal["permissions"] or "online_orders" in context.principal["permissions"]:
                adjusted = rows(_ADJUSTED)
            else:
                adjusted = _read("counter.json", {}).get("adjusted", [])
            _write("counter.json", {"plain": plain, "adjusted": adjusted})
    except Exception:
        logger.warning("Chưa cập nhật được số lượng bán tại quầy cho Shop", exc_info=True)


def parameters():
    """Gộp số lượng theo mã trước khi truyền sang truy vấn danh mục và chi tiết."""
    try:
        codes = selection().codes
    except HTTPException:
        codes = []
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    cutoff = (now - timedelta(days=30)).isoformat()
    end = now.isoformat()
    counter = Counter()
    try:
        sales = _read("counter.json", {})
        for key in ("plain", "adjusted"):
            for when, code, quantity in sales.get(key, []):
                if cutoff < when <= end:
                    counter[code] += quantity
    except (OSError, ValueError, AttributeError, TypeError):
        logger.warning("Không đọc được bộ đệm bán tại quầy", exc_info=True)
        counter.clear()
    return json.dumps(codes), json.dumps(counter)


# Xếp hạng trên toàn Shop trước khi lọc và phân trang, mỗi nhóm tham gia một lần.
HIGHLIGHTS = """
    SelectedCodes AS (SELECT value AS MASP FROM OPENJSON(?)),
    Sales AS (
        SELECT [key] COLLATE DATABASE_DEFAULT AS MASP, CONVERT(bigint,value) AS SL FROM OPENJSON(?)
        UNION ALL
        SELECT C.MASP, CONVERT(bigint,C.SOLUONG)
        FROM dbo.DON_HANG_ONLINE D
        CROSS APPLY (
            SELECT TOP (1) TRANGTHAI, NGAY_GIAO_THANH_CONG
            FROM dbo.VAN_DON WHERE MADH=D.MADH ORDER BY NGAYTAO DESC, MAVD DESC
        ) V
        JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=D.MADH
        WHERE D.TRANGTHAI IN ('DA_GIAO','DA_HOAN_TAT') AND V.TRANGTHAI='GIAO_THANH_CONG'
          AND V.NGAY_GIAO_THANH_CONG>DATEADD(DAY,-30,SYSUTCDATETIME())
          AND V.NGAY_GIAO_THANH_CONG<=SYSUTCDATETIME()
          AND D.TRANGTHAI_THANH_TOAN IN ('THANH_CONG','COD_DA_THU')
          AND NOT EXISTS (SELECT 1 FROM dbo.BIEN_BAN_TRA_ONLINE B WHERE B.MADH=D.MADH)
          AND NOT EXISTS (SELECT 1 FROM dbo.HOAN_TIEN_ONLINE H WHERE H.MADH=D.MADH)
    ), Members AS (
        SELECT P.MASP, COALESCE(B.DAI_DIEN,P.MASP) AS DAI_DIEN
        FROM dbo.SAN_PHAM P LEFT JOIN ProductGroups B ON B.MASP=P.MASP
        WHERE P.IS_DELETED=0 AND P.HIEN_THI_ONLINE=1 AND P.GIABAN>0
    ), Totals AS (
        SELECT M.DAI_DIEN, SUM(COALESCE(S.SL,0)) AS DA_BAN,
               MAX(CASE WHEN T.MASP IS NOT NULL THEN 1 ELSE 0 END) AS XU_HUONG
        FROM Members M LEFT JOIN Sales S ON S.MASP=M.MASP
        LEFT JOIN SelectedCodes T ON T.MASP=M.MASP
        GROUP BY M.DAI_DIEN
    ), Ranked AS (
        SELECT DAI_DIEN, XU_HUONG, DA_BAN, ROW_NUMBER() OVER (ORDER BY DA_BAN DESC, DAI_DIEN) AS HANG
        FROM Totals
    ), Highlights AS (
        SELECT M.MASP, R.XU_HUONG, CASE WHEN R.DA_BAN>=5 AND R.HANG<=10 THEN 1 ELSE 0 END AS BAN_CHAY
        FROM Members M JOIN Ranked R ON R.DAI_DIEN=M.DAI_DIEN
    )
"""
