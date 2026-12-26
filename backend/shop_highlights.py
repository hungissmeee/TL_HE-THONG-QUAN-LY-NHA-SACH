"""Nhãn Shop tự động theo thẻ sản phẩm. Chỉ ghi các ngoại lệ của quản lý."""
from contextlib import closing
import json

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
import pyodbc

from backend.ghn_orders import transaction


class LabelChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    code: str | None = Field(min_length=1, max_length=20)
    group_id: int | None = Field(gt=0, le=2147483647)
    revision: str | None = Field(pattern=r"^[0-9a-f]{16}$")
    trending: bool | None
    popular: bool | None

    @model_validator(mode="after")
    def validate_target(self):
        if (self.code is None) == (self.group_id is None):
            raise ValueError("Chọn một sản phẩm lẻ hoặc một nhóm.")
        if self.code is not None and (self.code.strip() != self.code or not self.code.isprintable()):
            raise ValueError("Mã sản phẩm không hợp lệ.")
        return self


class LabelChanges(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    changes: list[LabelChange] = Field(min_length=1)

    @model_validator(mode="after")
    def distinct_targets(self):
        if len({(c.code, c.group_id) for c in self.changes}) != len(self.changes):
            raise ValueError("Trùng sản phẩm hoặc nhóm.")
        return self


def catalog(db):
    # Đọc cả ngoại lệ tạm ngừng áp dụng (hàng bị ẩn hoặc vừa vào nhóm) để còn gỡ được.
    with closing(db.cursor()) as cursor:
        cursor.execute("""
            WITH Cards AS (
                SELECT V.*, P.TENSP, S.MASP AS SACH
                FROM dbo.vw_NhanShop V JOIN dbo.SAN_PHAM P ON P.MASP=V.MASP
                LEFT JOIN dbo.SACH S ON S.MASP=P.MASP
            )
            SELECT COALESCE(V.MASP,L.MASP), COALESCE(V.MANHOM,L.MANHOM),
                   COALESCE(G.TENNHOM,V.TENSP,P.TENSP), V.TENSP, V.SACH, V.NHAP_CUOI,
                   V.DA_BAN, V.HANG, V.MOI, V.BAN_NHIEU, L.XU_HUONG, L.PHO_BIEN, L.PHIEN_BAN
            FROM Cards V FULL JOIN dbo.NHAN_SAN_PHAM_SHOP L
              ON CASE WHEN V.MANHOM IS NULL THEN 'P'+V.MASP ELSE CONCAT('G',V.MANHOM) END
               = CASE WHEN L.MANHOM IS NULL THEN 'P'+L.MASP ELSE CONCAT('G',L.MANHOM) END
            LEFT JOIN dbo.NHOM_SAN_PHAM G ON G.MANHOM=COALESCE(V.MANHOM,L.MANHOM)
            LEFT JOIN dbo.SAN_PHAM P ON P.MASP=L.MASP
            ORDER BY V.HANG, V.MASP
        """)
        items = {}
        for code, group, name, member, book, received, sold, rank, new, top, trend, popular, revision in cursor.fetchall():
            key = (None if group is not None else code, group)
            if key not in items:
                items[key] = {
                    "code": key[0], "group_id": group, "name": name, "members": [],
                    "last_import": received, "sold": sold, "rank": rank,
                    "auto_trending": bool(new), "auto_popular": bool(top),
                    "trending": trend, "popular": popular,
                    "revision": revision.hex() if revision is not None else None,
                }
            if rank is not None:
                items[key]["members"].append({"code": code, "name": member, "book": book is not None})
    return {"items": list(items.values())}


def _save(cursor, changes):
    # Giữ khóa đến lúc commit. Chỉ so phiên bản của đúng thẻ mà quản lý vừa chỉnh.
    cursor.execute("""
        SELECT MA, MASP, MANHOM, PHIEN_BAN
        FROM dbo.NHAN_SAN_PHAM_SHOP WITH (UPDLOCK,HOLDLOCK)
    """)
    current = {(code, group): (id_, version.hex()) for id_, code, group, version in cursor.fetchall()}
    cursor.execute("""
        SELECT DISTINCT CASE WHEN M.MANHOM IS NULL THEN P.MASP END, M.MANHOM
        FROM dbo.SAN_PHAM P WITH (HOLDLOCK)
        LEFT JOIN dbo.THANH_VIEN_NHOM M WITH (HOLDLOCK) ON M.MASP=P.MASP
        WHERE P.IS_DELETED=0 AND P.HIEN_THI_ONLINE=1 AND P.GIABAN>0
          AND (P.MASP IN (SELECT value FROM OPENJSON(?))
               OR M.MANHOM IN (SELECT CONVERT(int,value) FROM OPENJSON(?)))
    """, json.dumps([c.code for c in changes if c.code]), json.dumps([c.group_id for c in changes if c.group_id]))
    visible = set(map(tuple, cursor.fetchall()))
    for change in changes:
        key = change.code, change.group_id
        id_, version = current.get(key, (None, None))
        if change.revision != version:
            raise HTTPException(409, "Nhãn vừa được người khác cập nhật. Hãy tải lại danh sách.")
        if change.trending is None and change.popular is None:
            if id_ is None:
                raise HTTPException(409, "Ngoại lệ không còn tồn tại. Hãy tải lại danh sách.")
            cursor.execute("DELETE FROM dbo.NHAN_SAN_PHAM_SHOP WHERE MA=?", id_)
        elif key not in visible:
            raise HTTPException(409, "Sản phẩm hoặc nhóm đã thay đổi. Hãy tải lại danh sách.")
        elif id_ is not None:
            cursor.execute("UPDATE dbo.NHAN_SAN_PHAM_SHOP SET XU_HUONG=?, PHO_BIEN=? WHERE MA=?",
                           change.trending, change.popular, id_)
        else:
            cursor.execute("""
                INSERT dbo.NHAN_SAN_PHAM_SHOP(MASP,MANHOM,XU_HUONG,PHO_BIEN) VALUES (?,?,?,?)
            """, change.code, change.group_id, change.trending, change.popular)


def save(db, data: LabelChanges):
    try:
        with transaction(db) as cursor:
            _save(cursor, data.changes)
    except pyodbc.IntegrityError as exc:
        raise HTTPException(409, "Sản phẩm hoặc nhóm đã thay đổi. Hãy tải lại danh sách.") from exc
    return {"updated": len(data.changes)}
